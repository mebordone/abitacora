# abitacora

*A small, didactic local agent that manages todo.txt tasks with Ollama models. Built to understand how agents work inside. Spanish documentation below.*

Agente local **didáctico** para administrar tareas en formato [todo.txt](http://todotxt.org/), con modelos de lenguaje locales ([Ollama](https://ollama.com)). Proyecto minimal pero funcional para entender agentes por dentro: el bucle, las herramientas, sus parámetros, los tradeoffs y las problemáticas de los LLM locales.

Soporta el formato completo de todo.txt: prioridad `(A)`, fecha de creación, fecha de completado, proyectos `+`, contextos `@` y `due:`.

- Alcance: [`docs/DEFINICION-Y-ALCANCE.md`](docs/DEFINICION-Y-ALCANCE.md)
- Recorrido guiado: [`docs/APRENDER.md`](docs/APRENDER.md)
- Cómo funciona el bucle: [`docs/COMO-FUNCIONA.md`](docs/COMO-FUNCIONA.md)
- Roadmap didáctico: [`docs/ROADMAP-DIDACTICO.md`](docs/ROADMAP-DIDACTICO.md)
- Resultados de evaluación: [`evals/RESULTADOS-FASE1.md`](evals/RESULTADOS-FASE1.md) · modelos ≤9B: [`evals/RESULTADOS-MODELOS-PEQUEÑOS.md`](evals/RESULTADOS-MODELOS-PEQUEÑOS.md)

## Quickstart (menos de 10 minutos)

### 1. Python 3.12 y uv

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/): instalador de dependencias del proyecto

```bash
# ejemplo (Linux/macOS); ver docs de uv si preferís otro método
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Ollama y modelo

1. Instalá e iniciá [Ollama](https://ollama.com).
2. Descargá el modelo por defecto:

```bash
ollama pull qwen3.5:9b
```

Necesitás espacio en disco (~7 GB) y RAM/VRAM suficientes para cargar el modelo. En CPU funciona, pero más lento.

### 3. Clonar, instalar y tests (sin Ollama)

```bash
git clone https://github.com/mebordone/abitacora.git
cd abitacora
uv sync
uv run pytest -q
```

Deberías ver todos los tests en verde. Los unitarios **no** llaman a Ollama.

### 4. Primera consulta (fixture demo)

```bash
uv run abitacora --demo "¿Qué tareas tengo en el contexto @casa?"
```

Salida esperada (aprox.):

```text
→ [1] listar_tareas(contexto='casa')
← {"total": 2, "resumen": {...}, "tareas": [...]}

--- herramientas ---
1. listar_tareas {'contexto': 'casa'}
pasos: 1 | modelo: qwen3.5:9b

Tenés 2 tareas en @casa: ...
```

Las dos tareas del demo con `@casa` son *Revisar backups del NAS…* y *Regar las plantas…* (el conteo `total: 2` viene de la herramienta; la prosa del modelo puede variar).

`--demo` usa `evals/fixtures/demo_todo.txt` (sintético, con contextos `@`). **No** usa tus archivos de `~/Sync` ni el snapshot personal del benchmark.

Después del quickstart, seguí [`docs/APRENDER.md`](docs/APRENDER.md): ocho
módulos prácticos desde chat vs. agente hasta schemas, observaciones,
escrituras, evals y comparación de modelos.

## Variables de entorno

| Variable | Default | Uso |
|----------|---------|-----|
| `AGENTE_MODELO` | `qwen3.5:9b` | Modelo Ollama |
| `AGENTE_TODO` | `~/Sync/todo.txt` | Ruta a todo.txt (uso diario) |
| `AGENTE_DONE` | `~/Sync/done.txt` | Ruta a done.txt |
| `AGENTE_KEEP_ALIVE` | `30m` | Mantener el modelo en memoria entre turnos |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | URL del servidor Ollama |
| `AGENTE_TZ` | *(reservada, Etapa 4)* | Zona horaria configurable |
| `AGENTE_FECHA_FIJA` | *(reservada, Etapa 4)* | Congelar “hoy” en evals |

También: `--model`, `--todo`, `--done`, `num_ctx=8K`, `temperature=0`.

## Diagnóstico

| Síntoma | Qué hacer |
|---------|-----------|
| `No se pudo conectar a Ollama` | Arrancá el servicio (`ollama serve`) o revisá `OLLAMA_HOST` |
| `Modelo no encontrado` | `ollama pull qwen3.5:9b` (o el que pasaste con `-m`) |
| Muy lento / se cuelga al cargar | Modelo grande para tu RAM/VRAM; probá un modelo más chico o cerrá otras apps |
| `No existe todo.txt` | Usá `--demo`, o creá el archivo / pasá `--todo RUTA` |
| `--write --demo` / `--write --fixtures` | Están **bloqueados**: no se mutan fixtures versionados |
| Preflight molesta al depurar | `--skip-preflight` (solo desarrollo) |

## Uso diario (después del quickstart)

```bash
uv run abitacora   # ~/Sync/todo.txt, dry-run
uv run abitacora --stream "¿Cuántas vencidas tengo?"
uv run abitacora --write "Agregá (B) Revisar lab +famaf"       # confirma sí/no
uv run abitacora --write --yes "Agregá (B) Revisar lab +famaf" # sin preguntar

# Sandbox sin tocar Sync:
mkdir -p /tmp/abitacora-sandbox
cp ~/Sync/todo.txt ~/Sync/done.txt /tmp/abitacora-sandbox/
uv run abitacora --write \
  --todo /tmp/abitacora-sandbox/todo.txt \
  --done /tmp/abitacora-sandbox/done.txt
```

`--fixtures` apunta al **snapshot Sync congelado** del benchmark interno (`evals/fixtures/todo.txt`). No es el primer día de un tercero: es para reproducir evals.

## Evaluación

```bash
uv run python evals/run.py --model qwen3.5:9b --reps 2
uv run python evals/comparar.py
```

Los evals usan `evals/fixtures/` en dry-run; nunca escriben tus archivos reales.

## Licencia

MIT — ver [`LICENSE`](LICENSE).
