"""Herramientas sobre archivos estilo todo.txt / done.txt.

Formato abierto (todo.txt)::

    (A) describir la tarea +proyecto @contexto due:2026-03-01

Los proyectos se marcan con ``+`` y los contextos con ``@`` (dónde/con qué se
hace la tarea, ej. ``@casa``, ``@compu``). Ambos son ortogonales: una tarea
puede tener varios de cada uno, y se parsean a listas separadas.

Formato completado (done.txt)::

    x 2026-03-31 (B) tarea hecha +proyecto @contexto
    x 2026-03-31 2026-03-08 otra con fecha de creación +proyecto

Las dos fechas de una tarea abierta significan cosas distintas y confundirlas
da respuestas falsas: una fecha suelta al principio de la línea es la **fecha
de creación**, mientras que solo ``due:YYYY-MM-DD`` es un **vencimiento**. Por
eso ambas se parsean a campos separados (``fecha_creada`` y ``vencimiento``) y
``vencida`` se calcula acá, en vez de dejar que el modelo lo deduzca del texto.

``excluir_prioridad`` existe porque pedidos del tipo "que no sean C" no
se pueden expresar solo con ``prioridad=...`` (eso es inclusión). Sin este
parámetro el modelo trae todo y filtra en prosa, que es frágil y caro en tokens.

Por el mismo motivo las búsquedas devuelven un bloque ``resumen`` con los
conteos ya hechos: contar y agrupar decenas de ítems es justo lo que peor
hacen los LLM, y el total correcto suele tapar subtotales inventados.

Escrituras: si ``dry_run`` o no ``allow_write``, las mutaciones devuelven
``escrito: false`` y la propuesta, sin tocar disco. Con escritura habilitada,
hace falta un callback ``confirm`` (o ``--yes`` en la CLI); ``confirm=None``
rechaza la mutación. ``confirm`` también puede vetoar la operación.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from abitacora.tools.tiempo import hoy_date, parse_iso_date
from abitacora.tools.todo_format import (
    _aplicar_parches,
    _as_bool,
    _compact_done,
    _compact_open,
    _contexts,
    _filtrar_por_texto,
    _normalize_context,
    _normalize_priorities,
    _normalize_priority,
    _normalize_project,
    _parse_done_task,
    _parse_open_task,
    _resumir,
)

# Reexport para tests / exploraciones que importaban desde todo.
__all__ = ["TodoStore", "_contexts", "_parse_open_task"]

ConfirmFn = Callable[[str], bool]


@dataclass
class TodoStore:
    """Lectura/escritura de un par todo.txt + done.txt.

    El parsing puro vive en ``todo_format``; esta clase concentra I/O,
    filtros de negocio y la política dry-run / confirmación.

    Safety:
        Las mutaciones no son atómicas (completar reescribe todo y luego
        append a done). Con ``dry_run`` o sin ``allow_write`` no tocan disco.
    """

    todo_path: Path
    done_path: Path
    dry_run: bool = True
    allow_write: bool = False
    confirm: ConfirmFn | None = None

    def _read_lines(self, path: Path) -> list[str]:
        if not path.exists():
            return []
        return path.read_text(encoding="utf-8").splitlines()

    def listar_tareas(
        self,
        proyecto: str | None = None,
        contexto: str | None = None,
        prioridad: str | None = None,
        texto: str | None = None,
        excluir_prioridad: str | list[str] | None = None,
        vencidas: Any = False,
        vence_hasta: str | None = None,
        solo_resumen: Any = False,
    ) -> dict:
        """Filtra tareas abiertas. ``id`` es el número de línea 1-based en el archivo.

        Args:
            proyecto: Tag ``+nombre`` (con o sin ``+``).
            contexto: Tag ``@nombre`` (con o sin ``@``).
            prioridad: Letra ``A``–``Z`` (sin paréntesis).
            texto: Frase o tokens significativos a buscar.
            excluir_prioridad: Prioridades a descartar (ej. ``C`` o ``C,D``).
            vencidas: Si verdadero, solo ítems con ``due:`` ya pasado.
            vence_hasta: ISO inclusive; solo tareas con ``due:`` ≤ esa fecha.
            solo_resumen: Si verdadero, omite la lista y deja solo conteos.

        Returns:
            Dict con ``total``, ``resumen``, ``archivo``, ``hoy`` y opcionalmente
            ``tareas`` (payloads magros).

        Notes:
            Contar/agrupar/interpretar fechas ocurre en Python (``resumen``,
            ``vencida``). El modelo solo elige filtros vía el schema.
        """
        lines = self._read_lines(self.todo_path)
        matches: list[dict] = []
        proyecto_norm = _normalize_project(proyecto)
        contexto_norm = _normalize_context(contexto)
        prioridad_norm = _normalize_priority(prioridad)
        excluidas = _normalize_priorities(excluir_prioridad)
        solo_vencidas = _as_bool(vencidas)
        vence_hasta_d = parse_iso_date(vence_hasta) if vence_hasta else None
        hoy = hoy_date()

        for idx, line in enumerate(lines, start=1):
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            item = _parse_open_task(idx, raw, hoy)
            if proyecto_norm and proyecto_norm not in item["proyectos"]:
                continue
            if contexto_norm and contexto_norm not in item["contextos"]:
                continue
            if prioridad_norm and item["prioridad"] != prioridad_norm:
                continue
            if item["prioridad"] in excluidas:
                continue
            if solo_vencidas and not item["vencida"]:
                continue
            if vence_hasta_d and (
                not item["vencimiento"]
                or parse_iso_date(item["vencimiento"]) > vence_hasta_d
            ):
                continue
            matches.append(item)

        matches = _filtrar_por_texto(matches, texto)
        salida: dict = {
            "total": len(matches),
            "resumen": _resumir(matches),
            "archivo": str(self.todo_path),
            "hoy": hoy.isoformat(),
        }
        if not _as_bool(solo_resumen):
            salida["tareas"] = [_compact_open(t) for t in matches]
        return salida

    def buscar_completadas(
        self,
        texto: str | None = None,
        desde: str | None = None,
        hasta: str | None = None,
        proyecto: str | None = None,
        contexto: str | None = None,
        solo_resumen: Any = False,
    ) -> dict:
        """Filtra done.txt por texto, proyecto, contexto y rango de fecha de completado."""
        lines = self._read_lines(self.done_path)
        matches: list[dict] = []
        proyecto_norm = _normalize_project(proyecto)
        contexto_norm = _normalize_context(contexto)
        desde_d = parse_iso_date(desde) if desde else None
        hasta_d = parse_iso_date(hasta) if hasta else None

        for idx, line in enumerate(lines, start=1):
            raw = line.strip()
            if not raw.startswith("x "):
                continue
            item = _parse_done_task(idx, raw)
            completed = parse_iso_date(item["fecha_completada"])
            if desde_d and completed < desde_d:
                continue
            if hasta_d and completed > hasta_d:
                continue
            if proyecto_norm and proyecto_norm not in item["proyectos"]:
                continue
            if contexto_norm and contexto_norm not in item["contextos"]:
                continue
            matches.append(item)

        matches = _filtrar_por_texto(matches, texto)
        salida: dict = {
            "total": len(matches),
            "resumen": _resumir(matches),
            "archivo": str(self.done_path),
        }
        if not _as_bool(solo_resumen):
            salida["tareas"] = [_compact_done(t) for t in matches]
        return salida

    def agregar_tarea(self, texto: str) -> dict:
        """Append a todo.txt, o simula en dry-run."""
        texto = texto.strip()
        if not texto:
            return {"ok": False, "error": "texto vacío"}

        proposal = f"Agregar a {self.todo_path.name}: {texto}"
        if self.dry_run or not self.allow_write:
            return {
                "ok": False,
                "dry_run": True,
                "escrito": False,
                "propuesta": texto,
                "mensaje": (
                    "Modo dry-run / escritura deshabilitada. "
                    "Para escribir de verdad: --write y confirmar."
                ),
                "proposal": proposal,
            }

        blocked = self._gate_escritura(proposal)
        if blocked is not None:
            return blocked

        existing = ""
        if self.todo_path.exists():
            existing = self.todo_path.read_text(encoding="utf-8")
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        with self.todo_path.open("a", encoding="utf-8") as fh:
            fh.write(prefix + texto + "\n")

        return {"ok": True, "escrito": True, "tarea": texto, "archivo": str(self.todo_path)}

    def completar_tarea(self, id_o_texto: str) -> dict:
        """Mueve una línea de todo.txt a done.txt (o simula en dry-run).

        ``id_o_texto`` es el número de **línea 1-based** del archivo (igual que
        el ``id`` de ``listar_tareas``) o un fragmento de texto. No es atómico:
        primero reescribe ``todo.txt`` y después append a ``done.txt``.
        """
        found = self._find_open(id_o_texto)
        if "error" in found:
            return found
        match_idx = found["idx"]
        match_line = found["line"]
        lines = found["lines"]

        done_line = f"x {hoy_date().isoformat()} {match_line.strip()}"
        proposal = f"Completar y mover a {self.done_path.name}: {match_line.strip()}"

        if self.dry_run or not self.allow_write:
            return {
                "ok": False,
                "dry_run": True,
                "escrito": False,
                "propuesta": done_line,
                "mensaje": (
                    "Modo dry-run / escritura deshabilitada. "
                    "Para escribir de verdad: --write y confirmar."
                ),
                "proposal": proposal,
            }

        blocked = self._gate_escritura(proposal)
        if blocked is not None:
            return blocked

        new_todo = [ln for i, ln in enumerate(lines) if i != match_idx]
        self.todo_path.write_text(
            "\n".join(new_todo) + ("\n" if new_todo else ""), encoding="utf-8"
        )
        existing_done = ""
        if self.done_path.exists():
            existing_done = self.done_path.read_text(encoding="utf-8")
        prefix = "" if not existing_done or existing_done.endswith("\n") else "\n"
        with self.done_path.open("a", encoding="utf-8") as fh:
            fh.write(prefix + done_line + "\n")

        return {
            "ok": True,
            "escrito": True,
            "tarea": match_line.strip(),
            "done": done_line,
            "archivo_todo": str(self.todo_path),
            "archivo_done": str(self.done_path),
        }

    def editar_tarea(
        self,
        id_o_texto: str,
        texto: str | None = None,
        prioridad: str | None = None,
        due: str | None = None,
        proyecto_add: str | None = None,
        proyecto_del: str | None = None,
        contexto_add: str | None = None,
        contexto_del: str | None = None,
    ) -> dict:
        """Edita una línea abierta: reemplazo completo o parches (prioridad/due/tags).

        ``id_o_texto`` es el número de **línea 1-based** del archivo o un fragmento
        de texto. ``prioridad=""`` o ``due=""`` quitan ese campo. ``proyecto_*`` y
        ``contexto_*`` agregan/quitan tags ``+``/``@``. Misma política dry-run
        + confirmación que ``agregar_tarea`` / ``completar_tarea``.
        """
        found = self._find_open(id_o_texto)
        if "error" in found:
            return found
        match_idx = found["idx"]
        antes = found["line"].strip()
        lines = found["lines"]

        if texto is not None and str(texto).strip():
            despues = str(texto).strip()
        else:
            despues = _aplicar_parches(
                antes,
                prioridad=prioridad,
                due=due,
                proyecto_add=proyecto_add,
                proyecto_del=proyecto_del,
                contexto_add=contexto_add,
                contexto_del=contexto_del,
            )

        if despues == antes:
            return {
                "ok": False,
                "escrito": False,
                "antes": antes,
                "despues": despues,
                "mensaje": "Sin cambios: la línea ya tiene ese contenido",
            }

        proposal = f"Editar en {self.todo_path.name}:\n  - {antes}\n  + {despues}"

        if self.dry_run or not self.allow_write:
            return {
                "ok": False,
                "dry_run": True,
                "escrito": False,
                "antes": antes,
                "despues": despues,
                "propuesta": despues,
                "mensaje": (
                    "Modo dry-run / escritura deshabilitada. "
                    "Para escribir de verdad: --write y confirmar."
                ),
                "proposal": proposal,
            }

        blocked = self._gate_escritura(proposal)
        if blocked is not None:
            return {**blocked, "antes": antes, "despues": despues}

        lines[match_idx] = despues
        self.todo_path.write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )
        return {
            "ok": True,
            "escrito": True,
            "antes": antes,
            "despues": despues,
            "archivo": str(self.todo_path),
        }

    def _gate_escritura(self, proposal: str) -> dict | None:
        """Exige callback de confirmación cuando ``allow_write`` está activo.

        Args:
            proposal: Texto humano que vería el usuario al confirmar.

        Returns:
            ``None`` si se puede continuar; dict de error/cancelación si no.

        Safety:
            ``allow_write=True`` con ``confirm=None`` siempre rechaza. El
            callback puede vetoar aunque la escritura esté habilitada.
        """
        if self.confirm is None:
            return {
                "ok": False,
                "escrito": False,
                "error": (
                    "escritura requiere confirm callback o --yes "
                    "(allow_write=True con confirm=None está prohibido)"
                ),
            }
        if not self.confirm(proposal):
            return {"ok": False, "escrito": False, "mensaje": "Cancelado por el usuario"}
        return None

    def _find_open(self, id_o_texto: str) -> dict:
        """Localiza una tarea abierta por id de línea 1-based o texto.

        Args:
            id_o_texto: Número de línea física (1-based, igual que ``id`` de
                ``listar_tareas``) o fragmento de texto.

        Returns:
            ``{"idx", "line", "lines"}`` si hay un único match; dict con
            ``error`` (y opcionalmente coincidencias) si no.

        Notes:
            Líneas vacías y comentarios ``#`` no son tareas válidas. Texto
            ambiguo pide precisión en vez de tomar la primera coincidencia.
        """
        needle = (id_o_texto or "").strip()
        if not needle:
            return {"error": "id_o_texto vacío"}
        lines = self._read_lines(self.todo_path)

        if needle.isdigit():
            n = int(needle)
            if not (1 <= n <= len(lines)):
                return {"error": f"No encontré la tarea: {needle}"}
            match_line = lines[n - 1]
            stripped = match_line.strip()
            if not stripped:
                return {"error": f"La línea {n} está vacía; no es una tarea"}
            if stripped.startswith("#"):
                return {"error": f"La línea {n} es un comentario; no es una tarea"}
            return {"idx": n - 1, "line": match_line, "lines": lines}

        candidatos = [
            {"idx": idx, "texto": line, "line": line}
            for idx, line in enumerate(lines)
            if line.strip() and not line.strip().startswith("#")
        ]
        filtrados = _filtrar_por_texto(candidatos, needle)
        if not filtrados:
            return {"error": f"No encontré la tarea: {needle}"}
        if len(filtrados) > 1:
            preview = [
                {"id": it["idx"] + 1, "texto": (it["texto"] or "").strip()[:80]}
                for it in filtrados[:5]
            ]
            return {
                "error": (
                    f"Varias tareas coinciden con {needle!r}; "
                    "indicá el id de línea o un texto más específico"
                ),
                "coincidencias": preview,
                "total_coincidencias": len(filtrados),
            }
        match_idx = filtrados[0]["idx"]
        match_line = filtrados[0]["line"]
        return {"idx": match_idx, "line": match_line, "lines": lines}

