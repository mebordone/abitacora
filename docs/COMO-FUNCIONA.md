# Cómo funciona abitacora

Guía para leer el código y entender el bucle del agente (Fase 1).

## Mapa de archivos

Para un recorrido práctico en orden, ver [`docs/APRENDER.md`](APRENDER.md).

| Ruta | Rol |
|------|-----|
| `docs/APRENDER.md` | Ocho módulos guiados + ejercicios + proyecto final |
| `src/abitacora/cli.py` | Entrada: parsea flags (`--demo`, `--fixtures`, `--write`), preflight, llama al agente |
| `src/abitacora/config.py` | Modelo, rutas, dry-run, `num_ctx`, tope de pasos; `use_demo_fixtures` / `use_fixtures` |
| `src/abitacora/preflight.py` | Comprueba archivos + Ollama + modelo antes de arrancar |
| `src/abitacora/agent.py` | **Bucle** agentic (orquesta handlers + reinyección) |
| `src/abitacora/prompts.py` | `SYSTEM_PROMPT` + `system_prompt()` (fecha de hoy) |
| `src/abitacora/schemas.py` | `TOOL_SCHEMAS` (lo que ve el modelo) |
| `src/abitacora/models.py` | `AgentResult`, `ToolCallRecord`, `AgentError` |
| `src/abitacora/inference.py` | Chat Ollama, streaming, reintentos |
| `src/abitacora/tools/todo.py` | `TodoStore`: I/O, dry-run, confirmación |
| `src/abitacora/tools/todo_format.py` | Parseo, filtros de texto, `resumen`, parches |
| `src/abitacora/tools/tiempo.py` | `hoy()` / `hoy_date()` / `fecha_en_texto()` — reloj del agente |
| `tests/` | Suite offline (bucle, TodoStore, CLI, evaluador) |
| `.github/workflows/test.yml` | CI: `pytest` sin Ollama |
| `evals/run.py` | Misma puerta al agente; juzga trayectoria |
| `evals/casos.yaml` | Preguntas + aserciones |
| `evals/fixtures/` | Copia congelada de tus listas (benchmark) |

## El bucle

```text
Usuario / evals
      │
      ▼
  Agent.run / run_conversation
      │
      ▼
  Ollama chat(messages, tools=TOOL_SCHEMAS)
      │
      ├─ sin tool_calls ──► respuesta final al usuario
      │
      └─ con tool_calls ──► ejecutar Python (hoy, listar_tareas, …)
                              │
                              ▼
                         messages += {role: tool, content: JSON}
                              │
                              └── vuelve a Ollama (hasta max_steps)
```

Idea clave: el modelo **elige** herramientas mirando los schemas; Python **ejecuta** y solo entonces el modelo ve datos reales. Sin esa reinyección (`role=tool`), no hay agente: hay un chat que inventa.

### Paso, turno y conversación

Un **paso** es una llamada a Ollama dentro del bucle. Un **turno** abarca desde
un mensaje del usuario hasta la respuesta final y puede consumir varios pasos.
Una **conversación** encadena varios turnos reutilizando su historial.

`Agent.run()` inicia un turno desde cero. `Agent.run_turn()` acepta
`prior_messages`, y `Agent.run_conversation()` lo usa para los casos
multi-turno de los evals. Durante cada turno, mensajes del modelo y
observaciones `role=tool` sí se conservan en `AgentResult.messages`.

El REPL actual ejecuta cada línea con `Agent.run()`: dos líneas consecutivas son
turnos independientes. No es memoria conversacional persistente. Esta
simplificación es deliberada y se convierte en un problema observable en el
[ejercicio avanzado de APRENDER](APRENDER.md#ejercicio-avanzado-opcional--memoria-conversacional-en-el-cli).

## Ejemplo (caso 1)

Pregunta: *¿Qué tareas prioridad A de +doctorado?*

1. System prompt + pregunta van a Ollama.
2. El modelo responde con `listar_tareas(proyecto="+doctorado", prioridad="A")`.
3. `TodoStore` filtra el fixture y devuelve JSON (`total: 1`, …).
4. Eso se agrega como observación.
5. El modelo redacta la respuesta final **sin** más tool calls.

En consola (verbose) se ve:

```text
→ [1] listar_tareas(proyecto='+doctorado', prioridad='A')
← {"total": 1, "tareas": [...]}
```

## Qué calcula Python y qué el modelo

Regla de diseño: **todo lo que sea contar, agrupar o interpretar fechas se hace en Python**. Son justo las tareas donde un LLM falla en silencio, y el error es difícil de ver porque suele venir envuelto en una respuesta bien redactada.

Concretamente, `listar_tareas` y `buscar_completadas` devuelven un bloque `resumen` ya calculado:

```json
{
  "total": 53,
  "resumen": {
    "por_prioridad": {"A": 2, "B": 10, "C": 12, "D": 3, "sin_prioridad": 26},
    "por_proyecto": {"+ideas": 11, "+viaLibre": 6, "…": 0},
    "por_contexto": {"@casa": 2, "@compu": 1},
    "proyectos_distintos": 18,
    "contextos_distintos": 2,
    "con_vencimiento": 3,
    "vencidas": 3
  }
}
```

Con `solo_resumen=true` se omite la lista y quedan solo los conteos, que es lo que conviene para preguntas de "cuántas" sobre decenas de tareas.

### Proyectos `+` y contextos `@`

Son los dos ejes de clasificación de todo.txt y se tratan igual: `_projects`/`_contexts` los extraen con una regex (`+algo` / `@algo`), `listar_tareas` los filtra con los parámetros `proyecto` y `contexto` (aceptan el tag con o sin prefijo), y `_resumir` los cuenta en `por_proyecto`/`por_contexto`. La lección de §"qué calcula Python" aplica también acá: el modelo pide el filtro, no separa contextos leyendo el texto.

### Las dos fechas de una tarea

En todo.txt una tarea puede llevar dos fechas con significados opuestos:

```text
(C) ITV (junio) +auto due:2026-06-01          ← vencimiento
2026-03-08 preguntar a lau sobre practicas    ← fecha de creación
```

La fecha suelta al principio es **cuándo la anotaste**, no cuándo vence. Un modelo que lee el texto crudo las confunde y reporta como vencidas tareas que solo son viejas. Por eso `_parse_open_task` las separa en `fecha_creada` y `vencimiento`, y calcula `vencida` comparando contra `hoy_date()`. La pregunta "¿qué tengo vencido?" se responde con `listar_tareas(vencidas=true)`, que es una consulta, no una inferencia.

### La fecha de hoy va en el system prompt

`system_prompt()` (en `prompts.py`) regenera en cada turno una línea del estilo:

```text
Hoy es jueves 30 de julio de 2026 (2026-07-30, America/Argentina/Cordoba).
Para rangos relativos o meses sin año, usá el año 2026; no inventes otro.
```

El texto lo arma `fecha_en_texto()` sin depender de `locale`. Así no hay que editar el prompt a mano, y el modelo deja de inventar años (el caso 5 pasaba de fallar a 4/4). La tool `hoy()` sigue disponible por si hace falta la hora o confirmar.

`editar_tarea` permite cambiar prioridad, `due:` o tags (o reemplazar la línea entera) con la misma política dry-run + confirmación que agregar/completar.

### Optimizaciones del bucle

- **Inferencia:** `num_ctx=8K`, `temperature=0`, `keep_alive=30m` (configurable con `AGENTE_KEEP_ALIVE`) para bajar cold-start y prefill.
- **Búsqueda tokenizada:** `texto="ITV del auto"` encuentra `(C) ITV (junio) +auto` sin tantear frases.
- **Payloads magros:** cada tarea reinyectada lleva `id` + `texto` (+ `vencimiento`/`vencida` si aplica). Prioridad, proyectos y contextos siguen en `texto` y en `resumen`.
- **Caché de lecturas** por turno: repetir `listar_tareas`/`buscar_completadas`/`hoy` con los mismos args no vuelve a leer disco.
- **Fallback sin tools:** si Ollama responde 500 por XML malformado *y* ya hay observaciones `role=tool`, se pide una respuesta de texto puro con esos datos. Evita tumbar multi-turno (caso 30: 10/10).
- **`--stream`:** la CLI puede imprimir la respuesta final en vivo; los evals no lo usan.

## Dry-run y --write

- Default: `dry_run=True`, `allow_write=False` → `agregar_tarea` / `completar_tarea` / `editar_tarea` no tocan disco; devuelven `escrito: false`.
- `--write`: habilita mutación. `TodoStore` **exige** un callback de confirmación: con `confirm=None` la escritura se rechaza (no es opcional).
- CLI: confirma con `sí/no`, o `--yes` para auto-confirmar. **`--write --fixtures` está bloqueado** (no se mutan los fixtures de evaluación).
- El `id` de una tarea es el número de **línea 1-based** del archivo (el mismo que devuelve `listar_tareas`). Comentarios `#` y líneas vacías no son tareas; si el texto coincide con varias, la tool pide precisión.
- `completar_tarea` no es atómico: primero reescribe `todo.txt` y después hace append a `done.txt`. Si el proceso muere a mitad, la tarea puede perderse del todo sin llegar a done. (Escritura atómica queda para Etapa 5 del roadmap.)
- Para probar escrituras sin tocar producción: copiá Sync a `/tmp/abitacora-sandbox` y pasá `--todo` / `--done`.
- Evals: siempre fixtures + dry-run. Si alguna tool devolviera `escrito: true`, el caso falla.

## Cómo leer un `summary.json` de evals

Cada corrida deja `evals/resultados/<fecha>-<modelo>/summary.json`:

- `ok_reps` / `reps` — cuántas repeticiones pasaron.
- `pass_rate == 1` — el caso cuenta como OK solo si pasaron **todas** (`pass^k`).
- `segundos_promedio`, `tool_calls_promedio` — eficiencia.
- `results[].failures` — motivos (trayectoria: args, minefields, etc.).
- `results[].tools` — qué llamó el modelo (lo más útil para depurar).

Comparar la última corrida de cada modelo:

```bash
uv run python evals/comparar.py
```

Tablas de corridas: [`evals/RESULTADOS-FASE1.md`](../evals/RESULTADOS-FASE1.md) (histórica) y [`evals/RESULTADOS-MODELOS-PEQUEÑOS.md`](../evals/RESULTADOS-MODELOS-PEQUEÑOS.md) (≤9B).

## Por qué asertar trayectoria y no solo texto

Si el modelo dice *“filtré la tarea C: proyectito…”*, una aserción `no_contiene: proyectito` falla aunque el filtro haya sido correcto. Por eso existen `llamada_con_args`, `max_tool_calls`, `prohibe_herramientas`, etc.: juzgan **qué hizo** el agente, no solo cómo lo redactó.

`sin_llamadas_repetidas` cubre un caso aparte: el modelo llama dos veces a la misma herramienta con los mismos argumentos y descarta el resultado que ya tenía. No cambia la respuesta, pero duplica latencia y tokens, así que no se detecta mirando el texto.

## Un fallo que la suite no veía (incidente histórico)

> **Nota:** los números de abajo (76 tareas, 14 vencidas, etc.) corresponden a un
> snapshot viejo de `~/todo.txt` (abandonado en marzo). El fixture actual de
> `evals/fixtures/` viene de `~/Sync/` (53 abiertas, 3 vencidas). El **patrón**
> del fallo sigue siendo el que importa.

La suite daba 24/24 con `qwen3.5:9b` mientras la sesión interactiva fallaba feo. Sobre una lista de 76 tareas, a "¿cuántas tareas vencidas tengo?" el agente respondía **14** cuando la respuesta era 2, y desglosaba las prioridades como A=5 B=27 C=19 sin-prioridad=25 cuando lo real era A=5 B=25 C=16 D=3 sin-prioridad=27: se olvidaba de la prioridad D y la fundía en C.

Lo llamativo es que el **total siempre cerraba en 76**, porque ese número sí venía de la herramienta. El modelo repartía el total entre categorías de forma plausible, y un total correcto vuelve casi invisibles los subtotales inventados.

No lo detectábamos porque los casos existentes contaban proyectos chicos (`+famaf`, 3 tareas), donde contar a ojo alcanza. Los casos 13–17 son la regresión: agregaciones sobre la lista completa y vencimientos reales, con ground truth verificable contra el fixture.

## Segunda lección: el agente leía el archivo equivocado

Todo lo anterior se midió contra `~/todo.txt`, que resultó ser una **copia abandonada en marzo de 2026**. Las listas reales viven en `~/Sync/`. Nadie lo notó porque el agente respondía con total naturalidad sobre 76 tareas que existían de verdad, solo que eran las de hace cuatro meses.

Es el modo de falla más incómodo de un agente: no se rompe, contesta bien, y no hay forma de darse cuenta desde adentro. Ninguna aserción de la suite podía detectarlo, porque los fixtures se habían congelado del mismo archivo equivocado y el ground truth era internamente consistente.

De ahí dos reglas que ahora están en el código: la ruta por defecto va documentada en `config.py` junto con la advertencia de que existe la copia vieja, y `evals/fixtures/SNAPSHOT.txt` anota de qué archivo salió el snapshot y con qué ground truth verificado.
