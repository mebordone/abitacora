# abitacora

Agente local de bitácora personal (todo.txt; notas y Thunderbird en fases posteriores).

- Alcance: [`docs/DEFINICION-Y-ALCANCE.md`](docs/DEFINICION-Y-ALCANCE.md)
- Cómo funciona el bucle: [`docs/COMO-FUNCIONA.md`](docs/COMO-FUNCIONA.md)
- Resultados Fase 1: [`evals/RESULTADOS-FASE1.md`](evals/RESULTADOS-FASE1.md)

## Requisitos

- Python 3.12+
- [Ollama](https://ollama.com) local
- Default: `qwen3.5:9b` (**33/33** pass^k en la suite actual). Alternativa rápida: `-m gpt-oss:20b`
- Inferencia: `num_ctx=8K`, `temperature=0`, `keep_alive=30m` (`AGENTE_KEEP_ALIVE`)

## Uso

```bash
uv sync
uv run abitacora --fixtures "¿Qué tareas prioridad A tengo de +doctorado?"
uv run abitacora   # interactivo (~/Sync/todo.txt, dry-run)
uv run abitacora --stream "¿Cuántas vencidas tengo?"  # respuesta en streaming
uv run abitacora --write "Agregá (B) Revisar lab +famaf"  # confirma sí/no

# Escrituras de prueba sin tocar Sync:
mkdir -p /tmp/abitacora-sandbox
cp ~/Sync/todo.txt ~/Sync/done.txt /tmp/abitacora-sandbox/
uv run abitacora --write \
  --todo /tmp/abitacora-sandbox/todo.txt \
  --done /tmp/abitacora-sandbox/done.txt
```

## Evaluación

```bash
uv run python evals/run.py --model qwen3.5:9b --reps 2
uv run python evals/run.py --model gpt-oss:20b --reps 2
uv run python evals/comparar.py
```

Los evals usan `evals/fixtures/` (copia congelada), nunca tus archivos reales.
