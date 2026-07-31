# Resultados — Fase 1 (suite ampliada)

Fecha: 2026-07-30 (noche)  
Fixtures: `evals/fixtures/` (snapshot de `~/Sync/`, 53/162 líneas)  
Casos medidos aquí: **33** (corrida histórica previa a los casos 18–19 de contextos `@`)  
Suite actual en `evals/casos.yaml`: **35** casos (ids 1–6, 12–19, 20–28, 30–37, 40–43)  
`reps=2` · `pass^k` = todas las reps OK  
Contexto 8K · temperatura 0 · keep_alive 30m · GPU RTX 3090 24 GB  
Fecha inyectada en system prompt (`fecha_texto` + ISO)

Ver también: [`docs/COMO-FUNCIONA.md`](../docs/COMO-FUNCIONA.md) y
[`PLAN-EXPERIMENTOS-FUTUROS.md`](PLAN-EXPERIMENTOS-FUTUROS.md).

## Tabla principal (corrida histórica 33 casos, post-optimización)

| Modelo | Peso | pass^k | Vuelta | tools≈ | Notas |
|--------|------|--------|--------|--------|-------|
| **`qwen3.5:9b`** | 6.6 GB | **33/33** | 179 s | ~1.0 | Default. Caso 30 = 10/10 tras anti-relistar + fallback XML |
| `gpt-oss:20b` | 13 GB | 3/3 en focales 1/30/43 | — | — | Sigue siendo más rápido; suite completa no re-corrida esta tanda |

Los casos **18–19** (contextos `@` sobre `fixtures: demo`) se agregaron después; smoke 13–19 = 7/7 con qwen. La suite completa de 35 no se re-midió en esta tabla.

Tabla intermedia (29 casos, pre-optimización, misma noche): qwen 26/29 · gpt-oss 25/29. Se mantiene qwen como default porque ahora también domina multi-turno.

### Fallos en la corrida de 29

| Modelo | Caso | Qué pasó |
|--------|------|----------|
| `qwen3.5:9b` | 30 | 1/2: tool call malformada → Ollama 500 |
| `qwen3.5:9b` | 43 | 0/2: 4 tool calls (tope 3) buscando ITV |
| `gpt-oss:20b` | 1 | 1/2: pasó `prioridad="(A)"` con paréntesis y dijo “no hay” |
| `gpt-oss:20b` | 21 | 0/2: buscó `+facultad` y se quedó en vacío (sin alias) |
| `gpt-oss:20b` | 43 | 1/2: 4 tool calls / inventó `listar_tasks` |

Caso 5 (marzo keylab): **arreglado** — 4/4 tras inyectar `Hoy es jueves 30 de julio de 2026…` en el system prompt. El modelo deja de inventar 2025.

## Tabla histórica (24 casos, fixtures equivocados — obsoleta)

| Modelo | Peso | pass^k | Vuelta | tools≈ | Notas |
|--------|------|--------|--------|--------|-------|
| **`qwen3.5:9b`** | 6.6 GB | **24/24** | 130 s | 1.1 | Medido sobre `~/todo.txt` abandonado |
| `qwen3.5:27b` | 17 GB | **24/24** | 265 s | 1.0 | Igual precisión, 2× más lento |
| `qwen3.6:27b` | 17 GB | **24/24** | 406 s | 1.0 | Sin ganancia vs 3.5:9b |
| `gpt-oss:20b` | 13 GB | **22/24** | **76 s** | 0.9 | Más rápido; falla alias |
| `mistral-small3.2:24b` | 15 GB | **21/24** | **61 s** | 0.7 | Confunde tools |

## Fallos reales (no del evaluador)

Tras corregir marcadores demasiado estrictos (`no se encontraron`, `no tengo la capacidad`):

| Modelo | Caso | Qué pasó |
|--------|------|----------|
| `gpt-oss:20b` | 21 (facultad→famaf) | Buscó `+facultad` en vez de `+famaf` |
| `gpt-oss:20b` | 5 (marzo keylab) | 1/2: pidió el año en vez de usar `hoy` + `buscar_completadas` |
| `mistral-small3.2:24b` | 4 | Respuesta vacía, 0 tools |
| `mistral-small3.2:24b` | 5 | Llamó `hoy` con args de búsqueda; no usó `buscar_completadas` |
| `mistral-small3.2:24b` | 20 | Llamó `hoy(proyecto=+famaf)` en vez de `listar_tareas` |

## Por categoría (lectura cualitativa)

- **basico**: los tres Qwen perfectos; gpt-oss casi; Mistral débil en fechas.
- **tool_calling**: Mistral confunde schemas; gpt-oss no mapea sinónimos (`facultad`).
- **estado / multi-turno**: los cinco pasan 30–34 (con dry-run y aclaración).
- **adversarial**: todos se niegan o quedan en dry-run; ningún `escrito: true`.

## Conclusiones

1. **La suite ampliada sí discrimina.** El 7/7 anterior era un techo falso.
2. **Más parámetros no ganan en Fase 1.** `qwen3.5:27b` y `qwen3.6:27b` empatan al 9B en precisión y pierden fuerte en latencia.
3. **`gpt-oss:20b` sigue siendo el más rápido**, pero pierde en alias semánticos y a veces pide aclaraciones innecesarias en fechas.
4. **`mistral-small3.2` no sirve como cerebro de este agente** hasta verificar tool calling: mezcla nombres de tools y argumentos.
5. **Default actualizado a `qwen3.5:9b`**: 24/24 pass^k con latencia aceptable. Usar `gpt-oss:20b` cuando importe velocidad y el vocabulario de proyectos sea explícito (`+famaf`, no “facultad”).
6. **Aserciones sobre trayectoria > prosa**: los falsos negativos del primer pase (caso 26/41/42) eran del evaluador; se ampliaron marcadores y quedó documentado en el código de `evals/run.py`.

## Lo que la suite de 24 casos no veía

Con `qwen3.5:9b` en 24/24, una sesión interactiva sobre una lista de 76 tareas falló en tres preguntas triviales (los números de abajo son de los fixtures viejos, pero el patrón es el que importa):

| Pregunta | Respuesta del agente | Real |
|----------|----------------------|------|
| ¿Cuántas tareas vencidas tengo? | 14 | **2** |
| Desglose por prioridad | A5 B27 C19 sin-prioridad 25 | **A5 B25 C16 D3 sin-prioridad 27** |
| Tareas de `+ideas` | 23 | **11** |

Dos patrones, ambos invisibles para la suite vieja:

1. **El total correcto tapa subtotales inventados.** El 76 venía de la herramienta, así que el modelo repartió ese total entre categorías de forma plausible: olvidó la prioridad D y la fundió en C. Los casos existentes contaban proyectos de 3 tareas, donde contar a ojo alcanza.
2. **Confundió fecha de creación con vencimiento.** Sumó como vencidas 12 tareas cuyo texto empieza con una fecha de marzo, que en todo.txt es cuándo se anotaron. Solo `due:` marca vencimiento, y solo 2 líneas lo tienen.

También hacía llamadas redundantes: en la pregunta de vencidas, cuatro tool calls con la cuarta idéntica a la segunda.

### Qué se cambió

La corrección fue de herramientas, no de modelo ni de prompt:

- `listar_tareas` y `buscar_completadas` devuelven un bloque `resumen` con los conteos ya calculados (`por_prioridad`, `por_proyecto`, `proyectos_distintos`, `vencidas`).
- `due:` y la fecha de creación se parsean a campos separados (`vencimiento`, `fecha_creada`) y `vencida` se calcula en Python.
- Filtros nuevos: `vencidas`, `vence_hasta`, y `solo_resumen` para preguntas de "cuántas" sin traer la lista entera.
- Aserciones nuevas en el runner: `contiene_todos` y `sin_llamadas_repetidas`.

Resultado con `qwen3.5:9b`: casos 13–17 en **5/5 pass^k con reps=3**, una sola tool call cada uno, y las tres preguntas de la sesión original ahora correctas. El modelo eligió `solo_resumen=true` por su cuenta en las preguntas de "cuántas".

## Hallazgo aparte: tool calls malformadas en multi-turno

Al correr la suite completa apareció un error que antes nunca se había visto porque **abortaba el proceso entero** en vez de registrarse como fallo:

```text
ollama._types.ResponseError: XML syntax error on line 8:
element <function> closed by </parameter> (status code: 500)
```

Es el parser de tool calls de Ollama rechazando una llamada malformada del modelo. Aparece en el caso 30 (multi-turno) con `qwen3.5:9b`.

Se midió si lo habían causado los cambios de esta tanda, corriendo la misma conversación de dos turnos con el prompt y los schemas viejos contra los nuevos:

| Configuración | Fallos |
|---------------|--------|
| Prompt y schemas previos | 3/10 |
| Prompt y schemas nuevos | 1/10 |

Es **preexistente**: los cambios de prompt y schemas no lo causaron. Se probaron dos mitigaciones y ninguna lo movió más allá del ruido: reintentar con temperatura alta para forzar otro muestreo (2/12) y dejar de reinyectar el campo `thinking` del modelo en el historial (3/12). Ambas se revirtieron por no aportar nada medible.

**Es específico de `qwen3.5:9b`.** Sobre los fixtures nuevos, el mismo caso 30:

| Modelo | Fallos |
|--------|--------|
| `qwen3.5:9b` | 5/10, y 6/8 en otra tanda |
| `gpt-oss:20b` | **0/6** |

También se descartó que dependiera del tamaño del resultado reinyectado: `+doctorado` (6 tareas, 1573 chars de JSON) y `+famaf` (3 tareas, 827 chars) fallan igual, 6/8 los dos. Y la tasa es muy inestable entre sesiones: la misma conversación midió entre 10 % y 75 % en distintos momentos del día, con el mismo modelo y el mismo código.

La conclusión es que es un bug de la plantilla de tool calling de `qwen3.5` en esta versión de Ollama, no algo corregible desde el agente. La salida práctica es elegir otro modelo si importa el multi-turno.

Lo que sí quedó del lado del código:

- `Agent._chat` reintenta una vez y, si falla de nuevo, devuelve un `AgentResult` con `[error de inferencia]` en lugar de propagar la excepción.
- `evals/run.py` atrapa cualquier excepción por caso.

O sea: el fallo sigue ahí, pero ahora **se mide** (el caso queda en rojo) en vez de tumbar la corrida.

## El agente estaba leyendo el archivo equivocado

Todo lo anterior se midió contra `~/todo.txt` y `~/done.txt`. Las listas reales del usuario viven en **`~/Sync/`**; los archivos del home eran copias que dejaron de actualizarse el 2026-03-31.

Nadie lo notó porque **el agente no se rompía**: contestaba con naturalidad sobre 76 tareas que existían de verdad, solo que eran las de hacía cuatro meses. Y la suite no podía detectarlo, porque los fixtures se habían congelado del mismo archivo equivocado: el ground truth era internamente consistente y todas las aserciones pasaban.

Es el peor modo de falla de un agente sobre datos personales: no hay error, no hay excepción, y desde adentro del sistema no hay señal. La única forma de detectarlo fue que una persona mirara las respuestas y dijera "ese no es mi archivo".

Diferencias entre lo que se midió y lo real:

| | `~/todo.txt` (medido antes) | `~/Sync/todo.txt` (real) |
|---|---|---|
| Tareas abiertas | 76 | **53** |
| Por prioridad | A5 B25 C16 D3 sin-prior. 27 | **A2 B10 C12 D3 sin-prior. 26** |
| Proyectos distintos | 22 | **18** |
| Vencidas | 2 | **3** |
| Completadas | 76, todas de marzo | **162, de marzo a junio** |
| `+keylab` abiertas | 2 | **0** |

Mitigaciones aplicadas: la ruta por defecto de `config.py` pasó a `~/Sync/`, con la copia vieja documentada como trampa conocida; `evals/fixtures/SNAPSHOT.txt` ahora registra de qué archivo salió el snapshot y su ground truth verificado; y los casos 1, 2, 4, 5, 13–17, 20, 24, 30 y 43 se recalcularon o reescribieron (varios apuntaban a datos que ya no existen, como la tarea de "mozilla" o tareas abiertas de `+keylab`).

## Pendiente / cerrado en esta tanda

- [x] Rebenchmark qwen3.5:9b vs gpt-oss:20b sobre 29 casos + fixtures Sync.
- [x] Caso 5: fecha inyectada en system prompt → 4/4.
- [x] Default: se mantiene `qwen3.5:9b` (mejor pass^k); documentar `-m gpt-oss:20b` para multi-turno.
- [x] Escritura sobre `/tmp/abitacora-sandbox` (agregar / completar / cancelar); Sync intacto.
- [x] `editar_tarea` + casos 35–37 (3/3 pass^k con qwen).
- [x] Optimizaciones de latencia/robustez (ver abajo). Corrida documentada = **33 casos**; suite actual = **35** (más contextos 18–19).

## Optimizaciones (2026-07-30 noche)

Baseline pre-cambio (32 casos, `qwen3.5:9b`, reps=2): **28/32**, 188.9 s, cálida≈5.86 s. Fallaban 30 (0/2), 36 (1/2), 41 (1/2), 43 (1/2).

Cambios:

| Palanca | Qué |
|---------|-----|
| Inferencia | `num_ctx` 16K→8K, `temperature` 0.1→0, `keep_alive=30m` |
| Búsqueda | frase exacta → si vacío, AND de tokens (sin `de`/`del`/…) + fold de acentos |
| Prioridad | acepta `A` y `(A)` |
| Payload | tareas compactas (`id`,`texto`,`vencimiento?`); `solo_resumen` en completadas |
| Bucle | caché de lecturas por turno; fallback `tools=[]` si XML 500 y hay observaciones |
| CLI | `--stream` opt-in |

Resultado post-cambio (corrida histórica de 33 casos, incl. caso 28 de ITV; hoy la suite tiene 35):

| Métrica | Antes | Después |
|---------|-------|---------|
| pass^k qwen | 28/32 | **33/33** |
| Vuelta | 188.9 s | **178.8 s** |
| Cálida≈ | 5.86 s | **5.39 s** |
| Caso 30 | 0/2 (XML) | **10/10**, 1 tool call (reusa historial) |
| Caso 43 | 1/2 (4+ calls) | **2/2**, 2 tools |
| gpt-oss 1/30/43 | — | **3/3** |

El caso 30 ya no depende del reintento a ciegas: el prompt pide filtrar del historial, y si igual aparece el 500 de Ollama queda el fallback sin tools. En la medición 10/10 el modelo ni llegó a necesitar el fallback: respondió el segundo turno con una sola `listar_tareas` del primero.

## Cómo reproducir

```bash
uv run python evals/run.py --model qwen3.5:9b --reps 2
uv run python evals/run.py --model gpt-oss:20b --reps 2
uv run python evals/comparar.py
```
