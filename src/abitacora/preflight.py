"""Comprobaciones previas al arranque de la CLI (archivos + Ollama)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import ollama

from abitacora.config import Settings


def check_paths(settings: Settings) -> list[str]:
    """Errores de rutas. ``todo.txt`` debe existir; ``done.txt`` puede faltar."""
    errors: list[str] = []
    todo = Path(settings.todo_path)
    if not todo.exists():
        errors.append(
            f"No existe todo.txt: {todo}\n"
            "  Usá --demo para el fixture didáctico, --fixtures para el "
            "benchmark Sync, o --todo RUTA."
        )
    elif not todo.is_file():
        errors.append(f"todo.txt no es un archivo: {todo}")
    else:
        try:
            todo.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"No se puede leer todo.txt ({todo}): {exc}")

    done = Path(settings.done_path)
    if done.exists():
        if not done.is_file():
            errors.append(f"done.txt no es un archivo: {done}")
        else:
            try:
                done.read_text(encoding="utf-8")
            except OSError as exc:
                errors.append(f"No se puede leer done.txt ({done}): {exc}")
    return errors


def _model_names(list_response: Any) -> set[str]:
    """Nombres de modelos desde ``Client.list()`` (objeto o dict)."""
    models = getattr(list_response, "models", None)
    if models is None and isinstance(list_response, dict):
        models = list_response.get("models") or []
    names: set[str] = set()
    for m in models or []:
        name = getattr(m, "model", None) or getattr(m, "name", None)
        if name is None and isinstance(m, dict):
            name = m.get("model") or m.get("name")
        if name:
            names.add(str(name))
    return names


def model_available(wanted: str, installed: set[str]) -> bool:
    """True si ``wanted`` está instalado (exacto o mismo nombre sin tag)."""
    if wanted in installed:
        return True
    if ":" not in wanted:
        return any(n == wanted or n.startswith(wanted + ":") for n in installed)
    return False


def check_ollama(
    settings: Settings,
    *,
    list_fn: Callable[[], Any] | None = None,
) -> list[str]:
    """Errores de conexión Ollama / modelo ausente."""
    errors: list[str] = []

    def _default_list() -> Any:
        return ollama.Client(host=settings.ollama_host).list()

    try:
        response = (list_fn or _default_list)()
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de red/servidor
        errors.append(
            f"No se pudo conectar a Ollama en {settings.ollama_host}: {exc}\n"
            "  ¿Está corriendo? Probá: ollama serve\n"
            "  O cambiá OLLAMA_HOST."
        )
        return errors

    installed = _model_names(response)
    if not model_available(settings.model, installed):
        sample = ", ".join(sorted(installed)[:8]) or "(ninguno)"
        errors.append(
            f"Modelo no encontrado: {settings.model}\n"
            f"  Instalados (muestra): {sample}\n"
            f"  Probá: ollama pull {settings.model}"
        )
    return errors


def run_preflight(
    settings: Settings,
    *,
    list_fn: Callable[[], Any] | None = None,
) -> list[str]:
    """Comprueba rutas de archivos y disponibilidad de Ollama/modelo.

    Args:
        settings: Rutas y modelo a validar.
        list_fn: Sustituto de ``ollama.list`` (tests offline).

    Returns:
        Lista de mensajes de error; vacía significa que se puede arrancar.

    Notes:
        No muta nada. La CLI puede saltarlo con ``--skip-preflight``.
    """
    return check_paths(settings) + check_ollama(settings, list_fn=list_fn)
