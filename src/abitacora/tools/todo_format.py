"""Parseo, normalización y formato de líneas todo.txt / done.txt.

Sin I/O: solo regexes, filtros de texto, resúmenes y parches sobre strings.
``TodoStore`` vive en ``todo.py`` y usa estas helpers.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any

from abitacora.tools.tiempo import parse_iso_date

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
