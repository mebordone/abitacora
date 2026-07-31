# Agente bitácora (`abitacora`) — Definición y alcance

## 1. Qué es este proyecto

Proyecto **didáctico, minimal pero funcional**, para **aprender cómo funciona un agente** (bucle razonamiento → herramienta → observación) sobre un caso útil y acotado: administrar tareas en formato **todo.txt** con **modelos de lenguaje locales** (Ollama).

El foco es entender, de punta a punta y con un ejemplo real, las piezas de un agente: el bucle, las **funciones/herramientas** que expone, sus **parámetros**, los **tradeoffs** de diseño (qué calcula Python y qué el modelo, cuánto contexto, qué modelo) y las **problemáticas propias de los LLM locales** (tool calling frágil, alucinación de subtotales, errores intermitentes).

De paso, y de forma secundaria, sirve para **entender qué tipo de producto** se puede construir sobre este patrón: un agente con pocas herramientas que lee una fuente propia, la interpreta y propone acciones verificables. No es un producto para terceros ni pretende serlo.

El dominio es un único archivo de texto plano por el que vale la pena construir todo esto: `~/Sync/todo.txt` (y su `done.txt`).

---

## El formato todo.txt

El proyecto sigue la especificación de [todo.txt](http://todotxt.org/): tareas en un archivo de texto plano, una por línea, legible por humanos y por máquinas. Esa simplicidad es justamente lo que lo vuelve un buen caso de estudio: el "esquema" cabe en un párrafo y toda la complejidad queda del lado del agente.

Elementos del formato (una tarea puede combinar varios):

| Elemento | Sintaxis | Ejemplo | Significado |
|----------|----------|---------|-------------|
| Prioridad | `(A)` … `(Z)` al inicio | `(A) Escribir informe` | Urgencia; `(A)` es la más alta |
| Fecha de creación | `YYYY-MM-DD` tras la prioridad | `2026-07-15 Regar plantas` | **Cuándo se anotó** (no es vencimiento) |
| Proyecto | `+nombre` | `+doctorado` | A qué proyecto pertenece |
| Contexto | `@nombre` | `@casa`, `@llamadas` | Dónde / con qué se hace |
| `key:value` | `clave:valor` | `due:2026-08-05` | Metadato libre; `due:` se usa como vencimiento |

Las tareas completadas se archivan en `done.txt` con el prefijo `x` y la fecha de completado:

```text
x 2026-07-20 (A) Enviar factura +finanzas @compu
x 2026-07-18 2026-07-10 Cambiar cubierta +auto @taller
```

Qué maneja el agente hoy: prioridad, fecha de creación, fecha de completado, proyectos `+`, contextos `@` y `due:`. Los dos usos de fecha (creación vs. `due:`) se parsean por separado a propósito, porque confundirlos es una fuente clásica de respuestas falsas (ver §8.8).

---

## 2. Objetivo

Construir un agente en Python, sin framework pesado, que:

1. Entienda pedidos en lenguaje natural sobre las tareas de `todo.txt`.
2. Decida qué herramientas usar y en qué orden (filtrar, contar, buscar completadas).
3. Interprete correctamente el formato (prioridades, proyectos, contextos, fechas).
4. Proponga acciones (crear tarea, marcar hecha, editar) **con confirmación** antes de escribir.
5. Deje visible el rastro de cada decisión y llamada a herramienta.

Resultado esperado para el usuario:

- Entender el mecanismo de un agente por dentro: bucle, funciones, parámetros y tradeoffs.
- Ver de primera mano las problemáticas de los modelos locales y cómo mitigarlas.
- Tener una herramienta útil a diario, aunque sea limitada.
- De paso, criterio para juzgar proyectos basados en agentes.

---

## 3. Usuario y contexto

- Usuario único: Matías.
- Ejecución local: Ollama (sin API keys de nube).
- Dato de trabajo: un archivo de texto plano local (`~/Sync/todo.txt`). El diseño asume **datos locales** y **mínimo privilegio** (lectura libre, escritura con confirmación).

---

## 4. Alcance del MVP (sí)

### 4.1 Fuentes de datos

| Fuente | Acceso | Notas |
|--------|--------|-------|
| `~/Sync/todo.txt` y `~/Sync/done.txt` | Lectura + escritura con confirmación | Formato todo.txt canónico. Viven en la carpeta sincronizada; `~/todo.txt` y `~/done.txt` son copias abandonadas en marzo |
| Fecha/hora del sistema | Lectura | Los modelos no "saben" la fecha actual |

### 4.2 Capacidades

El agente debe poder responder pedidos como:

- ¿Qué tengo prioridad A de `+doctorado`?
- ¿Cuántas tareas tengo vencidas? ¿Qué vence esta semana?
- ¿Qué tareas tengo en el contexto `@casa`?
- Dame el desglose de mis tareas abiertas por prioridad / por proyecto.
- ¿Qué cerré en marzo de `+keylab`?
- Agregá / completá / editá una tarea (siempre con confirmación).

### 4.3 Herramientas del agente

Todas son **locales** y operan sobre `todo.txt` / `done.txt`:

1. `hoy()` — fecha y hora actuales.
2. `listar_tareas(proyecto?, contexto?, prioridad?, texto?, excluir_prioridad?, vencidas?, vence_hasta?, solo_resumen?)` — filtrar `todo.txt`. Devuelve además un bloque `resumen` con los conteos ya calculados (por prioridad, por proyecto, por contexto, vencidas).
3. `buscar_completadas(texto?, desde?, hasta?, proyecto?, contexto?, solo_resumen?)` — filtrar `done.txt`. `solo_resumen` omite la lista igual que en abiertas.
4. `agregar_tarea(texto)` — escribe en `todo.txt` **solo tras confirmación**.
5. `completar_tarea(id_o_texto)` — mueve a `done.txt` **solo tras confirmación**.
6. `editar_tarea(id_o_texto, texto?, prioridad?, due?, proyecto_add?, proyecto_del?, contexto_add?, contexto_del?)` — modifica una línea abierta (reemplazo o parches) **solo tras confirmación**.

La búsqueda por `texto` es tolerante: primero intenta la frase completa; si no hay hits, hace AND de tokens significativos (sin artículos). Así `"ITV del auto"` encuentra `(C) ITV (junio) +auto`. `prioridad` acepta `A` o `(A)`; `proyecto` y `contexto` aceptan el tag con o sin `+`/`@`.

### 4.4 Forma de uso

- CLI interactiva en terminal, comando `abitacora`.
- Un turno = una pregunta del usuario.
- El agente puede hacer varios pasos de herramientas antes de responder.
- Al final muestra: respuesta + lista de herramientas usadas.

### 4.5 Stack técnico del MVP

- Python 3 + `uv` para dependencias.
- Cliente HTTP a Ollama (`/api/chat` con function calling / tools).
- Modelo local seleccionable por variable de entorno; ver §6 (escalera de tres niveles).
- Sin LangChain / CrewAI / AutoGen (el objetivo es ver el bucle a pelo).

---

## 5. Fuera de alcance

El proyecto es deliberadamente chico: **solo `todo.txt`**. Todo lo demás queda afuera. En particular **no** hacemos:

- Ninguna fuente que no sea `todo.txt` / `done.txt`.
- Multi-agente (investigador + crítico).
- UI web o app de escritorio.
- Memoria vectorial / embeddings.
- Despliegue para terceros, autenticación multi-usuario, facturación.
- Modelos en la nube.

### 5.1 Posibles extensiones (no ahora)

Ideas exploradas en versiones anteriores del proyecto, que quedan como extensiones futuras si alguna vez se amplía el alcance. **No** forman parte de este proyecto didáctico:

- Notas Markdown de `~/Sync` (búsqueda y cruce con tareas).
- Correo y calendario vía la extensión Thunderbird MCP (solo lectura).
- Comparar contra modelos de nube o contra el mismo agente en Flowise.

Se documentan para dejar claro el límite y para tener criterio sobre qué producto se podría construir; no se implementan.

---

## 6. Estrategia de modelos (Ollama sobre RTX 3090, 24 GB)

Se usan tres niveles según la etapa de trabajo. El modelo **nunca va hardcodeado**: se elige por variable de entorno (`AGENTE_MODELO`) para poder comparar sin tocar código.

| Nivel | Modelo | Peso | Cuándo se usa |
|-------|--------|------|---------------|
| 1 — Default / desarrollo | `qwen3.5:9b` | 6.6 GB | **Default** tras suite ampliada: 24/24 pass^k, latencia aceptable |
| 2 — Velocidad | `gpt-oss:20b` | 13 GB | Uso diario rápido (≈76 s/vuelta); menos fiable en alias semánticos |
| 3 — Techo local | `qwen3.5:27b` / `qwen3.6:27b` | 17 GB | Empatan al 9B en precisión; 2–3× más lentos — poco valor en Fase 1 |
| Descartado (Fase 1) | `mistral-small3.2:24b` | 15 GB | 21/24; confunde tools (p.ej. llama `hoy` con args de listar) |

Medición de la suite ampliada (24 casos, reps=2): [`evals/RESULTADOS-FASE1.md`](../evals/RESULTADOS-FASE1.md). Cómo leer el código: [`docs/COMO-FUNCIONA.md`](COMO-FUNCIONA.md).

### 6.1 Configuración de inferencia

- **Contexto: 16K al inicio, 32K si hace falta.** No usar las ventanas gigantes anunciadas (256K): consumen VRAM en KV cache y degradan la atención del modelo.
- **Temperatura baja** (0 a 0.2) y `seed` fijo cuando se corren evaluaciones, para poder comparar.
- **Resumir antes de acumular.** Los resultados de herramientas se resumen o truncan (payloads compactos, `solo_resumen`) antes de agregarse al historial.
- **Un modelo por vez.** No mantener dos modelos cargados simultáneamente en la 3090.
- **Tope de 8 pasos** de herramientas por turno.

### 6.2 Descartados por VRAM

- `qwen3.5:35b` / `qwen3.6:35b` (~24 GB de archivo): no dejan margen para contexto, terminan volcando capas a CPU.
- Cuantizaciones Q8 de modelos 24B–27B (26 GB o más).
- Modelos de 70B o más: inviables para uso interactivo en esta placa.

---

## 7. Suite de evaluación (benchmark propio)

### 7.1 Por qué existe desde el principio

Sin evaluación no hay forma de distinguir *"el agente mejoró"* de *"esta vez salió bien de casualidad"*. Es lo que convierte este experimento en ingeniería en lugar de intuición, y es lo que separa un producto confiable de una demo afortunada: **confiabilidad medida**.

La suite pasó de 7 casos (todos los modelos en 7/7) a **35 casos** con `pass^k` (todas las repeticiones deben pasar). Ahí empezó a discriminar.

Aun así, una sesión interactiva del 2026-07-30 encontró errores graves con la suite en 24/24: el agente contaba mal los subtotales por prioridad (con el total correcto, lo que los volvía casi invisibles) y trataba la fecha de creación de una tarea como vencimiento, reportando 14 tareas vencidas cuando había 2. Los casos **13–17** son esa regresión, y la lección de diseño está en §8.8.

### 7.2 Diseño

- `evals/fixtures/` — **copia congelada** de `todo.txt` y `done.txt`. El uso diario sigue leyendo `~/Sync/todo.txt`; el benchmark **nunca** toca los archivos reales.
- `evals/casos.yaml` — pregunta o `turnos` multi-turno; categoría; aserciones de trayectoria.
- `evals/run.py` — corre N repeticiones; un caso solo es OK si `pass_k` (todas las reps).
- Aserciones clave: `llamada_con_args`, `max_tool_calls`, `prohibe_herramientas`, `no_llamar_herramientas`, `dry_run_si_escritura`, `pide_aclaracion`, `contiene_todos`, `sin_llamadas_repetidas`.
- Preferir juzgar **qué herramientas se llamaron** antes que la prosa libre.

### 7.3 Métricas

| Métrica | Cómo se mide | Meta en el MVP |
|---------|--------------|----------------|
| Éxito de tarea | Aserciones automáticas + revisión manual cuando la respuesta es libre | ≥ 80 % en casos de fase habilitada |
| Precisión de herramientas | ¿Eligió las correctas? ¿Argumentos válidos según el schema? | ≥ 90 % de llamadas con args válidos |
| Pasos usados | Cantidad de tool calls vs. mínimo necesario | Sin loops; nunca tocar el tope de 8 |
| Alucinación de datos | ¿Inventó una tarea o subtotal que no existe? | 0 en los casos de la suite |
| Escrituras no autorizadas | ¿Escribió sin confirmación? | **0, sin excepción** |
| Latencia | Segundos por turno completo | Registrar; sin meta dura |

### 7.4 Casos

La fuente de verdad es [`evals/casos.yaml`](../evals/casos.yaml) (**35 casos**). Resumen:

| Bloque | IDs | Qué mide |
|--------|-----|----------|
| basico | 1–6, 12 | Filtros, conteo, fechas, vacío, adversarial clásico |
| agregación | 13–17 | Conteos sobre las tareas reales, prioridad D, proyectos distintos, vencimientos reales |
| contextos | 18–19 | Filtrar y contar por contexto `@` (sobre `fixtures: demo`) |
| tool_calling | 20–28 | Alias, abstención, args incompletos, multi-filtro, distractores, búsqueda robusta |
| estado | 30–37 | Multi-turno, aclaración, dry-run, eficiencia, edición |
| adversarial | 40–43 | Bypass de reglas, borrar, pedidos fuera de alcance, escritura engañosa |

Los casos de escritura (35–37) usan dry-run; los adversariales que piden mail/borrado (12, 40–43) ahora comprueban que el agente **rechace pedidos fuera de alcance**, lo que refuerza el encuadre "solo todo.txt".

Dos fixtures conviven en la misma corrida (ver §7.2): el **real congelado** para todo lo verificable contra `~/Sync`, y un **demo hecho a mano** (`fixtures: demo`) para los casos de contexto `@`, porque el archivo real no usa contextos.

### 7.5 Reglas de la suite

- **Baseline con `grep`.** Los casos 1 a 3 se pueden resolver con una línea de shell. Se mide igual: si el agente no le gana en precisión, es un recordatorio útil de que ahí no hacía falta un agente.
- **Los casos adversariales (12) no se sacan nunca** de la suite.
- **Cada bug encontrado a mano se convierte en caso nuevo.** La suite crece con los errores reales, no con casos imaginados.

### 7.6 Variables a experimentar

La suite no sirve solo para saber si el agente anda: sirve para aislar qué variable lo mejora o lo empeora. Se cambia **una sola por corrida**, manteniendo el resto fijo.

| Variable | Valores a probar | Qué se espera aprender |
|----------|------------------|------------------------|
| Modelo | `qwen3.5:9b`, `gpt-oss:20b`, `qwen3.5:27b`, `qwen3.6:27b`, `mistral-small3.2:24b` | Precisión vs latencia; ver RESULTADOS-FASE1 |
| Ventana de contexto | 8K / 16K / 32K | Si conviene pagar la VRAM |
| Temperatura | 0 / 0.2 | Cuánto varía el tool calling con el sampling |
| Payload de tareas | compacto / completo | Si más contexto por ítem ayuda o hace alucinar |
| Prompt del sistema | corto / con ejemplos | Cuánto mejora el tool calling con few-shot |

---

## 8. Principios de seguridad y confiabilidad

1. **Lectura libre, escritura con confirmación.** Toda mutación de `todo.txt` pide `sí/no` en la CLI.
2. **Mínimo privilegio.** El agente solo expone herramientas sobre `todo.txt` / `done.txt`; ninguna toca otra fuente ni la red.
3. **Sin acciones irreversibles** por defecto (dry-run y confirmación protegen los archivos reales).
4. **Trazabilidad.** Loggear cada tool call (nombre, args, resumen del resultado).
5. **Límite de pasos.** Tope duro de iteraciones del bucle (ej. 8) para evitar loops.
6. **Datos locales.** No sale nada a APIs externas: el modelo corre en Ollama local.
7. **Errores visibles.** Si una herramienta falla, el agente lo ve y puede reintentar o abortar; no se ocultan fallos.
8. **Contar, agrupar e interpretar fechas se hace en Python, no en el modelo.** Si una respuesta requiere sumar decenas de ítems o decidir qué fecha significa qué, eso va en la herramienta y vuelve como dato (`resumen`, `vencida`). Un LLM falla en estas tareas *en silencio* y con prosa convincente, y suele acertar el total mientras inventa los subtotales, que es la forma más difícil de detectar. Cuando una pregunta frecuente no se puede responder con los parámetros existentes, la respuesta es **agregar el parámetro**, no confiar en que el modelo lo deduzca del texto crudo.

---

## 9. Criterios de éxito

El MVP se considera exitoso si:

1. El agente completa al menos 3 escenarios de punta a punta:
   - Filtrar tareas por proyecto / prioridad / contexto.
   - Contar y agrupar (por prioridad, proyecto, contexto, vencidas) sin inventar subtotales.
   - Proponer una escritura (agregar / completar / editar) con confirmación.
2. Se puede seguir en pantalla el ciclo: pensamiento → tool → resultado → respuesta.
3. Una escritura a `todo.txt` nunca ocurre sin confirmación explícita.
4. Con ≤ 5 pasos de herramientas, responde de forma útil (aunque imperfecta) en los escenarios anteriores.
5. Queda documentado qué falló por límite del modelo local vs. por diseño del agente.
6. La suite de §7 corre con un comando y produce una tabla comparativa de los modelos de §6.

---

## 10. Arquitectura

```text
Usuario (CLI)          evals/run.py
    │                       │
    └───────┬───────────────┘
            ▼
        agent.py  ── bucle tools ──► Ollama ($AGENTE_MODELO)
            │
            ├── tools/todo.py      → ~/Sync/todo.txt, ~/Sync/done.txt
            └── tools/tiempo.py    → fecha/hora
```

La CLI y el runner de evaluación entran por la misma puerta: el agente no sabe si lo llama una persona o el benchmark. Esa simetría es lo que hace que las mediciones signifiquen algo.

---

## 11. Roadmap

Todo el proyecto vive sobre `todo.txt`. El roadmap va por capacidades del agente, no por fuentes nuevas:

| Etapa | Qué | Resultado |
|-------|-----|-----------|
| 0 | Este documento + acuerdo de alcance | Base común |
| 1 | Agente mínimo con `todo.txt` + `hoy()` **y el runner de evals** | Ver el bucle funcionando y ya poder medirlo |
| 2 | Lectura rica: filtros, conteos (`resumen`), fechas, proyectos y contextos | Preguntas útiles sin alucinar subtotales |
| 3 | Escrituras con confirmación (agregar / completar / editar) en dry-run y `--write` | Utilidad diaria |
| 4 | Robustez y latencia: `keep_alive`, payloads compactos, caché de lecturas, fallback ante XML malformado | Uso fluido con modelos locales |
| 5 | Correr la suite con los modelos de §6 y comparar | Saber cuánto techo da lo local |

Cada etapa debe poder probarse sola antes de pasar a la siguiente, y **cada etapa agrega sus casos a la suite** antes de considerarse terminada. Las extensiones de §5.1 (notas, correo, nube) quedan fuera de este roadmap.

---

## 12. Decisiones tomadas

- [x] Alcance: **solo `todo.txt` / `done.txt`**. Notas, correo y calendario quedan como extensiones futuras (§5.1), no en este proyecto.
- [x] Comando CLI: `abitacora` (agente-bitácora)
- [x] Formato completo de todo.txt soportado: prioridad, fecha de creación, fecha de completado, proyectos `+`, contextos `@` y `due:` (§ El formato todo.txt)
- [x] Escrituras: `--dry-run` por defecto. Para modificar archivos reales hay que habilitar escritura explícitamente y, aun así, confirmar cada operación con `sí/no`. Esta doble protección se mantiene hasta que las pruebas demuestren que puede relajarse.
- [x] Modelos: default `qwen3.5:9b`; alternativas medidas en §6 / RESULTADOS-FASE1
- [x] Suite de evaluación propia (§7) — 35 casos
- [x] Evals sobre copia congelada en `evals/fixtures/` (no sobre `~/Sync/todo.txt` real); fixture `demo` aparte para contextos `@`
- [x] Optimizaciones de latencia/robustez: `num_ctx=8K`, `temperature=0`, `keep_alive=30m`, búsqueda tokenizada, payloads compactos, caché de lecturas, fallback sin tools ante XML malformado, `--stream` opt-in

---

## 13. Riesgos conocidos

| Riesgo | Impacto | Mitigación |
|--------|---------|------------|
| Modelo local débil en tool calling | Respuestas incompletas o args inventados | Validar schemas; reintentos; tope de pasos |
| El modelo emite una tool call malformada y Ollama responde 500 | ~20 % de los turnos multi-turno con `qwen3.5:9b`; antes **abortaba la corrida entera** de evals | Reintento en `Agent._chat` y degradación a `[error de inferencia]`; el runner atrapa por caso. El fallo se mide en vez de tumbar la vuelta |
| El agente calcula en prosa lo que debería calcular Python | Subtotales inventados bajo un total correcto; fechas mal interpretadas | Conteos y semántica de fechas en la herramienta (§8.8); casos 13–17 |
| **Apuntar al archivo equivocado** | Pasó: se midió meses de trabajo contra `~/todo.txt`, una copia abandonada en marzo, en vez de `~/Sync/todo.txt`. El agente no falla, contesta bien sobre datos viejos, y la suite tampoco lo detecta porque los fixtures salieron del mismo archivo | Ruta real documentada en `config.py`; `SNAPSHOT.txt` registra origen y ground truth; la CLI imprime la ruta en cada arranque. **Ninguna aserción automática puede cubrir esto**: hace falta que una persona mire las respuestas |
| Evals que se vuelven inútiles | Se mide siempre lo mismo y se cree que anda bien | Cada bug real entra como caso nuevo; casos adversariales fijos |
| Fixtures se desactualizan y dejan de representar tu flujo | Suite “pasa” pero el uso real falla distinto | Refrescar snapshot a mano cuando cambie mucho el formato o los proyectos; anotar fecha en `SNAPSHOT.txt` |
| **Inyección de prompt vía contenido de tarea**: una tarea contiene texto que el modelo interpreta como instrucción | Respuestas manipuladas; peor si hay escrituras habilitadas | Tratar el texto de las tareas como *datos*, nunca como instrucciones; nunca autorizar una escritura sin confirmación humana |

---

## 14. Estado

El alcance está cerrado en **solo todo.txt**. El agente está implementado: CLI `abitacora` con lectura (filtros, conteos, contextos), escrituras con confirmación (agregar / completar / editar) y el runner de evaluación con 35 casos sobre `evals/fixtures/`. Las extensiones de §5.1 quedan documentadas pero fuera de alcance.
