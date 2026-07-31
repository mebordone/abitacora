"""Configuración del agente: modelo, rutas, dry-run y límites de inferencia.

El modelo **nunca** va hardcodeado en el bucle: se elige con ``AGENTE_MODELO``
o ``--model``. Eso permite comparar modelos sin tocar código.

Escrituras: por defecto ``dry_run=True`` y ``allow_write=False``. Solo con
``--write`` se habilita mutar disco, y aun así ``TodoStore`` exige un callback
de confirmación (o ``--yes`` en la CLI). Los evals usan fixtures + dry-run y
nunca tocan los archivos reales. ``--write --fixtures`` y ``--write --demo``
están prohibidos.

Las listas viven en ``~/Sync/`` (carpeta sincronizada), no en la raíz del home.
Hay copias viejas en ``~/todo.txt`` y ``~/done.txt`` que quedaron desactualizadas
en marzo: apuntar ahí da respuestas plausibles pero falsas. El primer contacto
didáctico usa ``--demo`` (``demo_todo.txt`` / ``demo_done.txt``), no Sync.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


# Mejor pass^k en la suite Fase 1. Para multi-turno estable usar gpt-oss:20b.
DEFAULT_MODEL = "qwen3.5:9b"
DEFAULT_NUM_CTX = 8192  # 8K alcanza para todo/done + prompt; 16K era sobredimensionado
DEFAULT_MAX_STEPS = 8  # tope del bucle anti-loop
DEFAULT_TEMPERATURE = 0.0  # tool calling más determinista
DEFAULT_KEEP_ALIVE = "30m"  # mantener el modelo en VRAM entre turnos de una sesión


def _expand(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


@dataclass
class Settings:
    """Parámetros que CLI y evals pasan al ``Agent``."""

    model: str = field(default_factory=lambda: os.getenv("AGENTE_MODELO", DEFAULT_MODEL))
    todo_path: Path = field(
        default_factory=lambda: _expand(os.getenv("AGENTE_TODO", "~/Sync/todo.txt"))
    )
    done_path: Path = field(
        default_factory=lambda: _expand(os.getenv("AGENTE_DONE", "~/Sync/done.txt"))
    )
    dry_run: bool = True
    allow_write: bool = False
    max_steps: int = DEFAULT_MAX_STEPS
    num_ctx: int = DEFAULT_NUM_CTX
    temperature: float = DEFAULT_TEMPERATURE
    keep_alive: str = field(
        default_factory=lambda: os.getenv("AGENTE_KEEP_ALIVE", DEFAULT_KEEP_ALIVE)
    )
    ollama_host: str = field(
        default_factory=lambda: os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    )


def fixtures_dir() -> Path:
    """Copia congelada de todo/done para el benchmark (evals/fixtures/)."""
    return Path(__file__).resolve().parents[2] / "evals" / "fixtures"


def use_fixtures(settings: Settings) -> Settings:
    """Apunta todo/done al snapshot Sync congelado. Mutates ``settings``."""
    root = fixtures_dir()
    settings.todo_path = root / "todo.txt"
    settings.done_path = root / "done.txt"
    return settings


def use_demo_fixtures(settings: Settings) -> Settings:
    """Apunta todo/done al fixture didáctico sintético. Mutates ``settings``."""
    root = fixtures_dir()
    settings.todo_path = root / "demo_todo.txt"
    settings.done_path = root / "demo_done.txt"
    return settings
