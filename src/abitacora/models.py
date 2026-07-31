"""Tipos de resultado del agente (traza y salida de un turno)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class AgentError(RuntimeError):
    """El backend de inferencia falló y el turno no pudo completarse."""


@dataclass
class ToolCallRecord:
    """Una llamada a herramienta ya ejecutada (para traza y evals).

    Attributes:
        name: Nombre de la tool (como en TOOL_SCHEMAS).
        arguments: Args ya parseados a dict.
        result: Valor devuelto por el handler (o ``{"error": ...}``).
        from_cache: True si se reutilizó el caché de lecturas del turno.
    """

    name: str
    arguments: dict[str, Any]
    result: Any
    from_cache: bool = False


@dataclass
class AgentResult:
    """Salida de un turno (o conversación multi-turno).

    Attributes:
        answer: Texto final al usuario (o mensaje de error/tope).
        tool_calls: Trayectoria de tools en orden de ejecución.
        steps: Pasos del bucle usados en este resultado.
        model: Identificador del modelo.
        messages: Historial completo para continuar multi-turno.
        cache_hits: Lecturas servidas desde caché en el turno.
        used_plain_fallback: True si se degradó a chat sin tools.
    """

    answer: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    steps: int = 0
    model: str = ""
    messages: list[Any] = field(default_factory=list)
    cache_hits: int = 0
    used_plain_fallback: bool = False
