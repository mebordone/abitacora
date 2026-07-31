"""Interfaz de línea de comandos: ``abitacora`` / ``uv run abitacora``.

Por defecto:
- Lee ``~/Sync/todo.txt`` y ``~/Sync/done.txt``.
- Dry-run: no escribe a disco.
- Muestra el rastro de herramientas (desactivable con ``--quiet``).

Flags didácticos:
- ``--demo``: fixture sintético (``demo_todo.txt`` / ``demo_done.txt``).
- ``--fixtures``: snapshot Sync congelado (benchmark interno).

Con ``--write``: habilita mutaciones y pide confirmación ``sí/no`` (o ``--yes``).
``--write`` no se combina con ``--demo`` ni ``--fixtures``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from abitacora.agent import Agent
from abitacora.config import Settings, use_demo_fixtures, use_fixtures
from abitacora.preflight import run_preflight


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="abitacora",
        description="Agente local didáctico para administrar tareas en formato todo.txt.",
    )
    parser.add_argument(
        "pregunta",
        nargs="?",
        help="Pregunta en lenguaje natural. Si se omite, entra en modo interactivo.",
    )
    parser.add_argument(
        "--model",
        "-m",
        default=None,
        help="Modelo Ollama (default: $AGENTE_MODELO o qwen3.5:9b)",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Habilita escrituras reales. Sigue pidiendo confirmación sí/no (salvo --yes).",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Con --write: confirma todas las escrituras sin preguntar. Sin --write es error.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Usa evals/fixtures/demo_todo.txt y demo_done.txt (recorrido didáctico).",
    )
    parser.add_argument(
        "--fixtures",
        action="store_true",
        help="Usa evals/fixtures/todo.txt y done.txt (snapshot Sync; benchmark interno).",
    )
    parser.add_argument(
        "--todo",
        default=None,
        help="Ruta a todo.txt",
    )
    parser.add_argument(
        "--done",
        default=None,
        help="Ruta a done.txt",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="No muestra el rastro de herramientas",
    )
    parser.add_argument(
        "--stream",
        action="store_true",
        help="Imprime la respuesta final en streaming (solo CLI; evals no lo usan).",
    )
    parser.add_argument(
        "--skip-preflight",
        action="store_true",
        help="No comprueba Ollama ni archivos antes de arrancar (solo depuración).",
    )
    return parser


def confirm_cli(proposal: str) -> bool:
    """Confirmación humana antes de mutar archivos (solo con --write)."""
    print(f"\n¿Confirmar?\n  {proposal}")
    answer = input("[s/N] ").strip().lower()
    return answer in {"s", "si", "sí", "y", "yes"}


def validate_flag_combos(args: argparse.Namespace) -> None:
    """Sale con código 2 si la combinación de flags es inválida."""
    if args.yes and not args.write:
        print("Error: --yes solo tiene sentido con --write.", file=sys.stderr)
        raise SystemExit(2)
    if args.demo and args.fixtures:
        print("Error: no combines --demo y --fixtures.", file=sys.stderr)
        raise SystemExit(2)
    if args.write and args.fixtures:
        print(
            "Error: --write --fixtures está prohibido "
            "(no se mutan los fixtures de evaluación).",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if args.write and args.demo:
        print(
            "Error: --write --demo está prohibido "
            "(no se mutan los fixtures didácticos versionados).",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if (args.demo or args.fixtures) and (args.todo or args.done):
        print(
            "Error: no combines --demo/--fixtures con --todo/--done.",
            file=sys.stderr,
        )
        raise SystemExit(2)


def make_settings(args: argparse.Namespace) -> Settings:
    settings = Settings()
    if args.model:
        settings.model = args.model
    if args.demo:
        use_demo_fixtures(settings)
    elif args.fixtures:
        use_fixtures(settings)
    if args.todo:
        settings.todo_path = Path(args.todo).expanduser().resolve()
    if args.done:
        settings.done_path = Path(args.done).expanduser().resolve()

    if args.write:
        settings.allow_write = True
        settings.dry_run = False
    else:
        settings.allow_write = False
        settings.dry_run = True
    return settings


def run_once(agent: Agent, pregunta: str, verbose: bool, stream: bool) -> int:
    streamed = {"any": False}

    def on_token(piece: str) -> None:
        streamed["any"] = True
        print(piece, end="", flush=True)

    if stream:
        agent.on_token = on_token
    else:
        agent.on_token = None

    result = agent.run(pregunta, verbose=verbose)
    if stream and streamed["any"]:
        print()

    if verbose and result.tool_calls:
        print()
        print("--- herramientas ---")
        for i, call in enumerate(result.tool_calls, start=1):
            cache = " [cache]" if call.from_cache else ""
            print(f"{i}. {call.name} {call.arguments}{cache}")
        extra = []
        if result.cache_hits:
            extra.append(f"cache_hits={result.cache_hits}")
        if result.used_plain_fallback:
            extra.append("fallback_sin_tools")
        extras = f" | {' '.join(extra)}" if extra else ""
        print(f"pasos: {result.steps} | modelo: {result.model}{extras}")
        print()

    if not (stream and streamed["any"]):
        print(result.answer)
    return 0


def interactive(agent: Agent, verbose: bool, stream: bool) -> int:
    """REPL simple: cada línea es un turno independiente (sin memoria entre líneas)."""
    print(f"abitacora | modelo={agent.settings.model} | dry_run={agent.settings.dry_run}")
    print(f"todo={agent.settings.todo_path}")
    print("Escribí una pregunta (vacío o 'salir' para terminar).\n")
    while True:
        try:
            pregunta = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not pregunta or pregunta.lower() in {"salir", "exit", "quit"}:
            return 0
        run_once(agent, pregunta, verbose=verbose, stream=stream)
        print()


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    validate_flag_combos(args)

    settings = make_settings(args)

    if not args.skip_preflight:
        errors = run_preflight(settings)
        if errors:
            for msg in errors:
                print(f"Error: {msg}", file=sys.stderr)
                print(file=sys.stderr)
            raise SystemExit(1)

    if settings.allow_write:
        confirm = (lambda _proposal: True) if args.yes else confirm_cli
    else:
        confirm = None
    agent = Agent(settings, confirm=confirm)
    verbose = not args.quiet

    if args.pregunta:
        code = run_once(agent, args.pregunta, verbose=verbose, stream=args.stream)
    else:
        code = interactive(agent, verbose=verbose, stream=args.stream)
    raise SystemExit(code)


if __name__ == "__main__":
    main(sys.argv[1:])
