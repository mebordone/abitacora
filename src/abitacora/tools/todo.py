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

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable

from abitacora.tools.tiempo import hoy_date, parse_iso_date

PRIORITY_RE = re.compile(r"^\(([A-Z])\)\s+")
PROJECT_RE = re.compile(r"(?:^|\s)(\+[^\s]+)")
CONTEXT_RE = re.compile(r"(?:^|\s)(@[^\s]+)")
DUE_RE = re.compile(r"(?:^|\s)due:(\d{4}-\d{2}-\d{2})\b")
CREATED_RE = re.compile(r"^(?:\([A-Z]\)\s+)?(\d{4}-\d{2}-\d{2})(?=\s)")
DONE_RE = re.compile(
    r"^x\s+(?P<completed>\d{4}-\d{2}-\d{2})(?:\s+(?P<created>\d{4}-\d{2}-\d{2}))?\s+(?P<body>.+)$"
)
TOKEN_RE = re.compile(r"[a-z0-9+#]+", re.IGNORECASE)
# Palabras vacías del español que no aportan a una búsqueda de tarea.
STOPWORDS = frozenset(
    {
        "a",
        "al",
        "con",
        "de",
        "del",
        "el",
        "en",
        "la",
        "las",
        "lo",
        "los",
        "mi",
        "mis",
        "para",
        "por",
        "que",
        "se",
        "su",
        "sus",
        "un",
        "una",
        "y",
    }
)
ConfirmFn = Callable[[str], bool]


@dataclass
class TodoStore:
    """Lectura/escritura de un par todo.txt + done.txt."""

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

        ``vencidas`` deja solo las que tienen ``due:`` ya pasado; ``vence_hasta``
        recorta por fecha de vencimiento (inclusive). ``solo_resumen`` omite la
        lista y devuelve únicamente los conteos, para preguntas de "cuántas".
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
        """Exige callback de confirmación cuando allow_write está activo.

        Returns None si se puede continuar; un dict de error/cancelación si no.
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

        El ``id`` es el número de línea física del archivo (1-based), igual que
        el campo ``id`` de ``listar_tareas``. Líneas vacías y comentarios ``#``
        no son tareas válidas. Si el texto coincide con más de una línea,
        pide precisión en vez de tomar la primera.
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


def _as_bool(value: Any) -> bool:
    """Los modelos mandan booleanos como ``true``, ``"true"`` o ``"sí"`` indistintamente."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"true", "1", "si", "sí", "yes", "y"}


def _fold(text: str) -> str:
    """Minúsculas sin acentos, para comparar sin depender del locale."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def _tokens_significativos(texto: str) -> list[str]:
    """Tokens de búsqueda sin artículos/preposiciones cortas."""
    return [
        tok
        for tok in TOKEN_RE.findall(_fold(texto))
        if tok and tok not in STOPWORDS and len(tok) > 1
    ]


def _texto_coincide(haystack: str, needle: str) -> bool:
    """True si la frase completa está, o si todos los tokens significativos están."""
    h = _fold(haystack)
    n = _fold(needle).strip()
    if not n:
        return True
    if n in h:
        return True
    tokens = _tokens_significativos(needle)
    if not tokens:
        return False
    return all(tok in h for tok in tokens)


def _filtrar_por_texto(items: list[dict], texto: str | None) -> list[dict]:
    """Filtra por frase exacta; si no hay hits, por AND de tokens significativos."""
    if not texto or not str(texto).strip():
        return items
    phrase = str(texto).strip()
    folded = _fold(phrase)
    exactos = [it for it in items if folded in _fold(it.get("texto") or "")]
    if exactos:
        return exactos
    tokens = _tokens_significativos(phrase)
    if not tokens:
        return []
    return [
        it
        for it in items
        if all(tok in _fold(it.get("texto") or "") for tok in tokens)
    ]


def _normalize_priority(prioridad: str | None) -> str | None:
    """Acepta ``A`` o ``(A)`` → ``A``."""
    if prioridad is None or not str(prioridad).strip():
        return None
    return str(prioridad).strip().strip("()").upper()[:1] or None


def _compact_open(item: dict) -> dict:
    """Payload magro para el modelo: el resto ya está en ``texto`` o en ``resumen``."""
    out = {"id": item["id"], "texto": item["texto"]}
    if item.get("vencimiento"):
        out["vencimiento"] = item["vencimiento"]
        out["vencida"] = item.get("vencida", False)
    return out


def _compact_done(item: dict) -> dict:
    """Payload magro de una tarea completada."""
    return {
        "id": item["id"],
        "texto": item["texto"],
        "fecha_completada": item.get("fecha_completada"),
    }


def _resumir(tareas: list[dict]) -> dict:
    """Conteos ya calculados sobre el conjunto filtrado."""
    por_prioridad: dict[str, int] = {}
    por_proyecto: dict[str, int] = {}
    por_contexto: dict[str, int] = {}
    for t in tareas:
        clave = t.get("prioridad") or "sin_prioridad"
        por_prioridad[clave] = por_prioridad.get(clave, 0) + 1
        for proyecto in set(t.get("proyectos") or []):
            por_proyecto[proyecto] = por_proyecto.get(proyecto, 0) + 1
        for contexto in set(t.get("contextos") or []):
            por_contexto[contexto] = por_contexto.get(contexto, 0) + 1
    return {
        "por_prioridad": dict(sorted(por_prioridad.items())),
        "por_proyecto": dict(
            sorted(por_proyecto.items(), key=lambda kv: (-kv[1], kv[0]))
        ),
        "por_contexto": dict(
            sorted(por_contexto.items(), key=lambda kv: (-kv[1], kv[0]))
        ),
        "proyectos_distintos": len(por_proyecto),
        "contextos_distintos": len(por_contexto),
        "con_vencimiento": sum(1 for t in tareas if t.get("vencimiento")),
        "vencidas": sum(1 for t in tareas if t.get("vencida")),
    }


def _normalize_priorities(value: str | list[str] | None) -> set[str]:
    if not value:
        return set()
    if isinstance(value, str):
        partes = re.split(r"[,\s]+", value)
    else:
        partes = [str(v) for v in value]
    return {p.strip().strip("()").upper() for p in partes if p.strip()}


def _normalize_project(proyecto: str | None) -> str | None:
    """Acepta 'famaf' o '+famaf' → '+famaf' en minúsculas."""
    if not proyecto:
        return None
    proyecto = proyecto.strip()
    if not proyecto.startswith("+"):
        proyecto = "+" + proyecto
    return proyecto.lower()


def _normalize_context(contexto: str | None) -> str | None:
    """Acepta 'casa' o '@casa' → '@casa' en minúsculas."""
    if not contexto:
        return None
    contexto = contexto.strip()
    if not contexto.startswith("@"):
        contexto = "@" + contexto
    return contexto.lower()


def _aplicar_parches(
    linea: str,
    *,
    prioridad: str | None = None,
    due: str | None = None,
    proyecto_add: str | None = None,
    proyecto_del: str | None = None,
    contexto_add: str | None = None,
    contexto_del: str | None = None,
) -> str:
    """Aplica parches sobre una línea todo.txt sin tocar el resto del texto."""
    out = linea.strip()

    if prioridad is not None:
        out = PRIORITY_RE.sub("", out)
        letra = str(prioridad).strip().strip("()").upper()
        if letra:
            out = f"({letra[0]}) {out}"

    if due is not None:
        out = DUE_RE.sub("", out).rstrip()
        fecha = str(due).strip()
        if fecha:
            out = f"{out} due:{fecha[:10]}"

    proj_del = _normalize_project(proyecto_del) if proyecto_del is not None else None
    if proj_del:
        out = _quitar_tag(out, proj_del)

    proj_add = _normalize_project(proyecto_add) if proyecto_add is not None else None
    if proj_add and proj_add.lower() not in {p.lower() for p in _projects(out)}:
        out = f"{out} {proj_add}"

    ctx_del = _normalize_context(contexto_del) if contexto_del is not None else None
    if ctx_del:
        out = _quitar_tag(out, ctx_del)

    ctx_add = _normalize_context(contexto_add) if contexto_add is not None else None
    if ctx_add and ctx_add.lower() not in {c.lower() for c in _contexts(out)}:
        out = f"{out} {ctx_add}"

    return out.strip()


def _quitar_tag(text: str, tag: str) -> str:
    """Quita un tag +proyecto o @contexto de la línea, normalizando espacios."""
    text = re.sub(
        rf"(?:^|\s){re.escape(tag)}\b",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", text).strip()


def _projects(text: str) -> list[str]:
    return [m.group(1).lower() for m in PROJECT_RE.finditer(text)]


def _contexts(text: str) -> list[str]:
    return [m.group(1).lower() for m in CONTEXT_RE.finditer(text)]


def _parse_open_task(idx: int, raw: str, hoy: date) -> dict:
    prioridad = None
    m = PRIORITY_RE.match(raw)
    if m:
        prioridad = m.group(1)
    due = DUE_RE.search(raw)
    vencimiento = due.group(1) if due else None
    creada = CREATED_RE.match(raw)
    return {
        "id": idx,
        "texto": raw,
        "prioridad": prioridad,
        "proyectos": _projects(raw),
        "contextos": _contexts(raw),
        "fecha_creada": creada.group(1) if creada else None,
        "vencimiento": vencimiento,
        "vencida": bool(vencimiento) and parse_iso_date(vencimiento) < hoy,
    }


def _parse_done_task(idx: int, raw: str) -> dict:
    m = DONE_RE.match(raw)
    if not m:
        return {
            "id": idx,
            "texto": raw,
            "fecha_completada": "1970-01-01",
            "proyectos": _projects(raw),
            "contextos": _contexts(raw),
            "prioridad": None,
        }
    body = m.group("body")
    prioridad = None
    pm = PRIORITY_RE.match(body)
    if pm:
        prioridad = pm.group(1)
    return {
        "id": idx,
        "texto": raw,
        "cuerpo": body,
        "fecha_completada": m.group("completed"),
        "fecha_creada": m.group("created"),
        "prioridad": prioridad,
        "proyectos": _projects(body),
        "contextos": _contexts(body),
    }
