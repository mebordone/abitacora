"""Fecha/hora del sistema para el agente.

Los LLM no tienen un reloj confiable: "hoy" o "la semana pasada" deben
resolverse con una herramienta, no con conocimiento del entrenamiento.
Esta es esa herramienta.

Además de ISO, se expone la fecha en español (`fecha_texto`) para inyectarla
en el system prompt sin depender de ``locale``.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo


TZ = ZoneInfo("America/Argentina/Cordoba")

_DIAS = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def fecha_en_texto(d: date) -> str:
    """``2026-07-30`` → ``jueves 30 de julio de 2026`` (sin locale)."""
    return f"{_DIAS[d.weekday()]} {d.day} de {_MESES[d.month - 1]} de {d.year}"


def hoy() -> dict:
    """Fecha y hora actuales en America/Argentina/Cordoba."""
    now = datetime.now(TZ)
    d = now.date()
    return {
        "fecha": d.isoformat(),
        "fecha_texto": fecha_en_texto(d),
        "hora": now.strftime("%H:%M:%S"),
        "zona": "America/Argentina/Cordoba",
        "iso": now.isoformat(timespec="seconds"),
        "weekday": _DIAS[d.weekday()],
        "anio": d.year,
    }


def hoy_date() -> date:
    """Fecha de hoy en la zona del agente, no la del reloj del sistema."""
    return datetime.now(TZ).date()


def parse_iso_date(value: str) -> date:
    """Acepta ``YYYY-MM-DD`` o un ISO más largo; usa solo la parte fecha."""
    return date.fromisoformat(value[:10])
