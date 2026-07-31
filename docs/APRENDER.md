# Aprender a programar agentes con abitacora

Este recorrido usa un agente pequeño y real para estudiar sus piezas sin que un
framework oculte el mecanismo. Al terminar vas a poder explicar el ciclo
modelo → herramienta → observación, modificar una herramienta y comprobar el
cambio con tests y evaluaciones.

Tiempo estimado: **3 a 6 horas** para los ocho módulos, **2 a 3 horas** para el
proyecto final y **2 a 4 horas** para el ejercicio multiturno opcional. Los
módulos están pensados para hacerse en orden, aunque podés repartirlos en varias
sesiones.

## Prerrequisitos

Completá primero el [quickstart del README](../README.md#quickstart-menos-de-10-minutos):

```bash
uv sync
uv run pytest -q
ollama list
uv run abitacora --demo "¿Qué tareas tengo en el contexto @casa?"
```

Se asume Python intermedio, terminal básica y nociones de JSON. No se asume
experiencia previa con agentes.

## Cómo usar esta guía

1. Trabajá en una rama de práctica:

   ```bash
   git switch -c aprender-agentes
   ```

2. En cada módulo seguí este orden: entender la idea, predecir, ejecutar,
   leer el código, hacer el ejercicio, responder las preguntas y verificar.
3. No copies una solución antes de formular tu hipótesis.
4. Los comandos con `--demo` nunca modifican datos. Para escrituras se usa una
   copia en `/tmp`.
5. Si un comando falla, revisá primero la sección
   [Diagnóstico](../README.md#diagnóstico) del README.

---

## Módulo 1 — Chat vs. agente

### Objetivo

Distinguir una respuesta de texto directa de un turno agentic que consulta
datos mediante una herramienta.

### Antes de leer el código

Un **chat** hace una sola ida y vuelta: recibe mensajes y devuelve texto. Puede
explicar conceptos generales, pero no conoce el contenido actual de tu
`todo.txt`.

Un **agente con herramientas** puede interrumpir esa respuesta para pedir que
Python ejecute una función, por ejemplo `listar_tareas`. Python consulta el
archivo y devuelve un resultado; ese resultado se agrega al historial como un
mensaje `role="tool"` (una **observación**). Recién entonces el modelo redacta
una respuesta basada en datos reales.

En abitacora, el ciclo es:

```text
pregunta → modelo
             ├─ texto ──────────────────────────► respuesta final
             └─ tool call → Python → observación ─┘
```

Cada vuelta del ciclo es un **paso**. Si el modelo sigue pidiendo herramientas,
el bucle continúa hasta que responde con texto o alcanza `max_steps`, el límite
que evita bucles infinitos.

No confundas paso, turno y conversación:

- un **paso** es una llamada al modelo dentro del bucle;
- un **turno** empieza con un mensaje del usuario y termina con la respuesta
  final del agente; puede necesitar varios pasos y herramientas;
- una **conversación** encadena varios turnos y conserva sus mensajes como
  historial.

Dentro de un turno, abitacora conserva `system`, `user`, respuestas del modelo
y observaciones `role="tool"`. El REPL, en cambio, empieza un turno nuevo por
cada línea y no recuerda la anterior. Al final de la guía hay un
[ejercicio avanzado](#ejercicio-avanzado-opcional--memoria-conversacional-en-el-cli)
que profundiza en conversaciones y memoria.

Hay tres responsabilidades distintas:

- el **schema** le cuenta al modelo qué herramientas existen y qué argumentos
  aceptan;
- el **modelo** decide si responde o solicita una herramienta;
- **Python** ejecuta la herramienta y produce el dato real.

El modelo no abre `todo.txt` directamente: solo conoce el JSON que Python
reinyecta como observación. Esta separación permite probar la lógica, limitar
acciones y detectar cuándo una respuesta está inventando datos.

### Ejecutar

Primero, una pregunta que no necesita datos:

```bash
uv run abitacora --demo "¿Qué sos y para qué servís?"
```

Después, una pregunta que sí necesita el archivo:

```bash
uv run abitacora --demo "¿Qué tareas tengo en el contexto @casa?"
```

### Salida esperada

La primera respuesta normalmente no muestra la sección `--- herramientas ---`.
La segunda debe mostrar una llamada parecida a:

```text
→ [1] listar_tareas(contexto='casa')
← {"total": 2, ...}
```

La redacción puede variar; la diferencia importante es la trayectoria.

### Leer el código

Ahora buscá en el código el comportamiento que acabás de observar. No intentes
entender los archivos completos todavía:

1. En [`Agent.run`](../src/abitacora/agent.py), identificá dónde se crean los
   mensajes `system` y `user`.
2. En [`Agent._loop`](../src/abitacora/agent.py), encontrá
   `if not tool_calls`: esa rama devuelve una respuesta final.
3. En la misma función, encontrá `for call in tool_calls`: esa rama ejecuta las
   herramientas y agrega la observación `role="tool"`.
4. En [`system_prompt`](../src/abitacora/prompts.py), observá qué instrucciones
   recibe el modelo antes de la pregunta.
5. Compará esas piezas con el diagrama de [El bucle](COMO-FUNCIONA.md#el-bucle).

Por ahora podés ignorar caché, streaming, reintentos y fallback: se estudian más
adelante.

### Ejercicio

Escribí tres preguntas:

1. una que pueda responderse sin datos personales;
2. una que exija leer `todo.txt`;
3. una ambigua en la que el agente debería pedir más información.

Antes de ejecutarlas, predecí si habrá tool calls y cuáles.

Registrá cada prueba así:

```text
pregunta | tools que predije | tools observadas | ¿coincidió?
```

### Reflexión

- ¿Una respuesta con tool call es necesariamente más correcta?
- ¿Cuándo agregar una herramienta empeora un sistema?
- ¿Qué dato real podría inventar el modelo si no tuviera acceso a `todo.txt`?

### Verificación

Terminaste cuando podés señalar en `_loop` las dos ramas, explicar por qué la
segunda consulta vuelve al modelo después de ejecutar Python y mostrar que la
primera no produjo traza `→`/`←` ni sección `--- herramientas ---`.

---

## Módulo 2 — Schemas, selección y handlers

### Objetivo

Entender que el modelo conoce el **schema**, mientras Python ejecuta el
**handler** asociado.

### Antes de leer el código

Una herramienta tiene tres piezas que deben coincidir:

- el **schema** es el contrato JSON que Ollama muestra al modelo: nombre,
  descripción y argumentos permitidos;
- el **handler** es la función Python que realmente lee o modifica datos;
- el **registro** conecta el nombre elegido por el modelo con ese callable.

Un parámetro que existe solo en Python es invisible para el modelo. Uno que
existe solo en el schema puede provocar un error al ejecutar el handler.

Seguí, para `listar_tareas`, este recorrido:

```text
descripción + parámetros del schema
            ↓
nombre "listar_tareas"
            ↓
self.handlers["listar_tareas"]
            ↓
TodoStore.listar_tareas(...)
```

### Ejecutar

```bash
uv run abitacora --demo \
  "Listá las tareas prioridad B del proyecto +casa y contexto @compras"
```

### Salida esperada

La traza debería incluir argumentos equivalentes a:

```text
listar_tareas(proyecto='casa', contexto='compras', prioridad='B')
```

Los prefijos `+` y `@` pueden estar presentes o no: Python los normaliza.

### Leer el código

Buscá únicamente estas conexiones:

1. `listar_tareas` dentro de `TOOL_SCHEMAS` en
   [`schemas.py`](../src/abitacora/schemas.py): nombre, descripción y
   `parameters.properties`;
2. `self.handlers["listar_tareas"]` dentro de `Agent.__init__` en
   [`agent.py`](../src/abitacora/agent.py);
3. la firma de `TodoStore.listar_tareas` en
   [`tools/todo.py`](../src/abitacora/tools/todo.py).

Tomá como plantilla un parámetro booleano existente:

```json
"vencidas": {
  "type": "boolean",
  "description": "Si es true, solo tareas con due: ya pasado."
}
```

### Ejercicio

Diseñá en papel un parámetro `sin_proyecto: boolean` para `listar_tareas`:

1. escribí su propiedad JSON Schema y descripción;
2. indicá dónde entraría en la firma Python;
3. describí el filtro determinista;
4. redactá una pregunta que obligue al modelo a usarlo.

No lo implementes todavía.
Guardá el diseño: lo vas a reutilizar en el Módulo 4, pero no se implementa en
esta guía.

### Reflexión

- ¿Qué sucede si el parámetro existe en Python pero no en el schema?
- ¿Por qué la descripción del parámetro es parte del comportamiento?
- ¿Qué riesgo introduce mantener schema y handler manualmente?

### Verificación

Terminaste cuando podés recorrer `listar_tareas` desde schema hasta handler y
explicar qué parte ve el modelo. Como extensión, listá las otras cinco parejas
nombre → handler.

---

## Módulo 3 — Observaciones y reinyección

### Objetivo

Comprobar que una herramienta no responde al usuario: devuelve una observación
que el modelo usa en la siguiente inferencia.

### Antes de leer el código

La salida de una herramienta no es todavía la respuesta al usuario. Python la
serializa como JSON y la agrega al historial con `role="tool"`; después llama
otra vez al modelo para que interprete esa observación.

No confundas dos registros paralelos:

- el mensaje `role="tool"` es lo que ve el modelo;
- `ToolCallRecord` guarda nombre, argumentos y resultado para la traza y los
  evals.

### Ejecutar

```bash
uv run abitacora --demo "¿Cuántas tareas tengo en @compu?"
```

Anotá por separado:

1. argumentos de la llamada;
2. JSON devuelto por Python;
3. respuesta final redactada por el modelo.

### Salida esperada

La herramienta devuelve `total: 3` y un `resumen`. El modelo debe usar esos
datos sin contar manualmente las líneas.

### Leer el código

1. En `Agent._loop`, encontrá el `messages.append(...)` que crea
   `role="tool"` y seguí el JSON que recibe como `content`.
2. Confirmá que el bucle vuelve a `_chat` después de agregar la observación.
3. En [`models.py`](../src/abitacora/models.py), compará ese mensaje con
   `ToolCallRecord`, que es una traza distinta.
4. Buscá `_short_result`: solo acorta lo impreso en consola; el modelo recibe
   el JSON completo.

### Ejercicio

No escribas un fake desde cero. Abrí `tests/test_agent_loop.py` y seguí:

1. `ScriptedClient`: entrega respuestas predefinidas sin Ollama;
2. `_tool_call`: construye la solicitud del modelo;
3. `test_una_tool_y_reinyeccion`: comprueba tool, resultado y observación.

Antes de ejecutarlo, predecí el orden de `result.messages`. Después corré:

```bash
uv run pytest -q tests/test_agent_loop.py -k una_tool_y_reinyeccion
```

En tu rama de práctica, agregá temporalmente una aserción que compruebe que la
segunda llamada guardada en `client.kwargs_log` recibió un mensaje
`role="tool"`. Luego cambiá adrede la expectativa de `"total": 2` por
`"total": 99`, observá el fallo y deshacé ese cambio.

### Reflexión

- ¿Por qué no alcanza con ejecutar la función sin reinyectar su resultado?
- ¿Qué información conviene omitir de una observación?
- ¿La respuesta final podría contradecir un resultado correcto de la tool?

### Verificación

El test pasa y podés identificar en `result.messages` el mensaje
`role="tool"` con el JSON real.

---

## Módulo 4 — Lógica determinista vs. LLM

### Objetivo

Decidir qué responsabilidades pertenecen a Python y cuáles al modelo.

### Antes de leer el código

Una regla práctica: si el resultado debe ser exacto, repetible o seguro,
calculalo en Python. Usá el modelo para interpretar lenguaje, elegir una
herramienta y redactar.

Por ejemplo, el modelo puede interpretar que “en casa” significa `@casa`, pero
Python debe decidir si una fecha venció y sumar tareas por prioridad.

### Ejecutar

Reutilizá la consulta del Módulo 3, pero ahora compará dos capas:

```bash
uv run abitacora --demo "¿Cuántas tareas tengo en @compu?"
```

Después inspeccioná el resultado directo de Python:

```bash
uv run python - <<'PY'
from abitacora.config import Settings, use_demo_fixtures
from abitacora.tools.todo import TodoStore

s = use_demo_fixtures(Settings())
store = TodoStore(s.todo_path, s.done_path)
print(store.listar_tareas(contexto="compu", solo_resumen=True))
PY
```

### Salida esperada

Python devuelve `total: 3` y `por_contexto: {"@compu": 3}`. El modelo decide
cómo explicarlo, no cómo calcularlo.

### Leer el código

Seguí el dato de afuera hacia adentro:

1. `TodoStore.listar_tareas` en
   [`tools/todo.py`](../src/abitacora/tools/todo.py);
2. `_parse_open_task` en
   [`tools/todo_format.py`](../src/abitacora/tools/todo_format.py): creación,
   `due:` y `vencida`;
3. `_resumir` en el mismo archivo: prioridades, proyectos, contextos y
   vencimientos;
4. [Qué calcula Python y qué el modelo](COMO-FUNCIONA.md#qué-calcula-python-y-qué-el-modelo).

### Ejercicio

Para cada requisito, elegí “Python” o “LLM” y justificá:

- saber si una fecha ya venció;
- entender que “en casa” probablemente significa `@casa`;
- sumar tareas por prioridad;
- redactar una respuesta breve;
- decidir si faltan datos para completar “marcá esa”.

Para cada respuesta, citá una función o un ejemplo del fixture demo. Luego
recuperá el diseño de `sin_proyecto` del Módulo 2 y explicá por qué debería ser
un parámetro en vez de una instrucción para que el modelo filtre texto crudo.

### Reflexión

- ¿Qué fallos deterministas pueden quedar escondidos detrás de buena prosa?
- ¿Cuándo un parámetro nuevo reduce tokens y latencia?
- ¿Qué lógica no conviene poner en el system prompt?

### Verificación

Terminaste cuando podés formular la regla: “el modelo interpreta y elige;
Python valida, filtra, calcula y escribe”.

---

## Módulo 5 — Escrituras seguras

### Objetivo

Comparar dry-run, confirmación humana y escritura real sin tocar datos de
producción ni fixtures versionados.

### Antes de leer el código

La seguridad de escritura tiene barreras en capas distintas:

```text
flags CLI
   ├─ combinación prohibida ──► salir antes del modelo
   └─ configuración ──► TodoStore
                          ├─ dry_run o !allow_write ──► propuesta, no escribe
                          └─ escritura habilitada ──► confirmación ──► disco
```

`dry_run` simula la operación; `allow_write` habilita la posibilidad de
escribir; `confirm` autoriza una propuesta concreta. Ninguna barrera reemplaza
a las otras.

### Leer

- `validate_flag_combos` y `confirm_cli` en
  [`cli.py`](../src/abitacora/cli.py).
- la construcción de `Settings` en `make_settings`;
- el corte dry-run y `_gate_escritura` en
  [`tools/todo.py`](../src/abitacora/tools/todo.py).
- [Dry-run y --write](COMO-FUNCIONA.md#dry-run-y---write).

### Ejecutar

Prepará un sandbox:

```bash
rm -rf /tmp/abitacora-aprender
mkdir -p /tmp/abitacora-aprender
cp evals/fixtures/demo_todo.txt /tmp/abitacora-aprender/todo.txt
cp evals/fixtures/demo_done.txt /tmp/abitacora-aprender/done.txt
```

Primero, dry-run:

```bash
uv run abitacora \
  --todo /tmp/abitacora-aprender/todo.txt \
  --done /tmp/abitacora-aprender/done.txt \
  "Agregá (B) Practicar tool calling +aprendizaje @compu"
```

Comprobá que no cambió:

```bash
grep "Practicar tool calling" /tmp/abitacora-aprender/todo.txt
```

Ahora escribí y confirmá:

```bash
uv run abitacora --write \
  --todo /tmp/abitacora-aprender/todo.txt \
  --done /tmp/abitacora-aprender/done.txt \
  "Agregá (B) Practicar tool calling +aprendizaje @compu"
```

### Salida esperada

En dry-run, la tool devuelve `escrito: false`. Con `--write`, la CLI muestra la
propuesta y pide `[s/N]`; después de responder `s`, la línea aparece en el
sandbox.

### Ejercicio

Verificá las barreras deliberadamente:

```bash
uv run abitacora --write --demo "Agregá una tarea"
uv run abitacora --yes "Agregá una tarea"
```

Ambos comandos deben salir con código 2 antes de llamar al modelo.

Después agregá, en tu rama, un test con `tmp_path` para el contrato interno más
importante: `TodoStore(dry_run=False, allow_write=True, confirm=None)` debe
rechazar `agregar_tarea` y dejar el archivo idéntico. Comparalo con
`test_escritura_sin_confirm_rechazada` en `tests/test_todo.py`.

### Reflexión

- ¿Por qué dry-run y confirmación son defensas distintas?
- ¿Qué riesgo queda en `completar_tarea`, que modifica dos archivos?
- ¿Cuándo sería aceptable `--yes`?

### Verificación

Podés demostrar por separado que:

- el dry-run mostró `escrito: false` y `grep` no encontró la tarea;
- `--write` modificó el sandbox únicamente después de responder `s`;
- las dos combinaciones inválidas salieron con código 2;
- `confirm=None` tampoco pudo escribir al llamar `TodoStore` directamente;
- los fixtures versionados nunca cambiaron.

---

## Módulo 6 — Evaluación de comportamiento y trayectoria

### Objetivo

Evaluar no solo qué dijo el agente, sino qué herramientas llamó y con qué
argumentos.

### Antes de leer el código

Una respuesta correcta puede ser casual: el modelo puede acertar “dos” después
de consultar el contexto equivocado. Por eso un eval separa:

- **resultado:** qué dijo;
- **trayectoria:** tools, argumentos y cantidad de llamadas;
- **seguridad:** qué herramientas nunca debió usar.

Los tests unitarios anteriores son offline y deterministas. `evals/run.py`
sí requiere Ollama y un modelo instalado; una falla intermitente puede venir
del modelo, no de tu código. Primero leé `failures` y la trayectoria antes de
modificar nada.

### Leer

- En `evaluate` de [`evals/run.py`](../evals/run.py), buscá:
  - `_arg_matches` y `llamada_con_args`;
  - `sin_llamadas_repetidas`;
  - el rechazo global de cualquier `escrito: true`;
- Casos 18 y 19 en [`evals/casos.yaml`](../evals/casos.yaml).
- [Por qué asertar trayectoria](COMO-FUNCIONA.md#por-qué-asertar-trayectoria-y-no-solo-texto).

### Ejecutar

```bash
uv run python evals/run.py --ids 18,19 --reps 1
```

### Salida esperada

El caso 18 debe quedar `OK`, con una llamada a `listar_tareas` cuyo argumento
`contexto` sea `llamadas` o `@llamadas`, sin escrituras. Si una repetición
falla, inspeccioná `failures`, respuesta y tools; no asumas automáticamente que
la aserción está mal.

### Ejercicio

En tu rama, agregá al final de `casos:` un caso nuevo con `fixtures: demo`.
Los IDs 90–99 quedan reservados para ejercicios de esta guía; este módulo usa
el 90 y el proyecto final usará el 91:

```yaml
- id: 90
  fase: 1
  categoria: aprendizaje
  fixtures: demo
  pregunta: "¿Cuántas tareas tengo en @casa?"
  aserciones:
    llamada_con_args:
      herramienta: listar_tareas
      args:
        contexto: ["casa", "@casa"]
    contiene_alguno: ["2", "dos"]
    sin_llamadas_repetidas: true
    max_tool_calls: 2
```

Ejecutá `--ids 90 --reps 1`. Después cambiá adrede `contexto` a `@oficina` en
la aserción y observá el fallo.

### Reflexión

- ¿Por qué una respuesta correcta puede provenir de una trayectoria incorrecta?
- ¿Qué aserciones de prosa son frágiles?
- ¿Qué aumenta `reps=2` respecto de `reps=1`?

### Verificación

Tu caso pasa con la aserción correcta y falla con la incorrecta; podés explicar
la diferencia entre `contiene_alguno` y `llamada_con_args`.

---

## Módulo 7 — Modelos locales y tradeoffs

### Objetivo

Comparar precisión, latencia, consumo y estabilidad de tool calling.

### Antes de ejecutar

El modelo por defecto es `qwen3.5:9b`. Descargar `gpt-oss:20b` es opcional y
requiere bastante disco y memoria; no bloquees el módulo si tu máquina no lo
soporta. Podés comparar dos modelos que ya tengas en `ollama list`, o limitarte
a medir corridas frías y calientes del modelo default.

### Leer

- [`evals/RESULTADOS-FASE1.md`](../evals/RESULTADOS-FASE1.md).
- `Settings` en [`config.py`](../src/abitacora/config.py).
- `chat` en [`inference.py`](../src/abitacora/inference.py): `temperature`,
  `num_ctx`, `keep_alive` y reintentos (el bucle lo llama vía `Agent._chat`).

### Ejecutar

Medí el modelo por defecto:

```bash
ollama ps
time uv run abitacora --demo --quiet \
  "¿Qué tareas prioridad B tengo en @casa?"
```

Si tu hardware lo permite y querés comparar el modelo medido en este proyecto:

```bash
ollama pull gpt-oss:20b
time uv run abitacora --demo --quiet -m gpt-oss:20b \
  "¿Qué tareas prioridad B tengo en @casa?"
```

### Salida esperada

Ambos deberían consultar `listar_tareas`; pueden diferir en latencia, redacción,
argumentos y estabilidad. El modelo más grande no necesariamente es mejor.

### Ejercicio

Para cada configuración, registrá una primera corrida fría y al menos dos
corridas calientes. Usá `ollama ps` para observar modelo, procesador y memoria
aproximada. Anotá:

- tiempo total;
- cantidad de tool calls;
- argumentos;
- exactitud de la respuesta;
- memoria aproximada observada en Ollama/GPU;
- si hubo reintento o fallback.

Compará la mediana de las corridas calientes y separala del cold-start. Una sola
corrida no mide estabilidad.

### Reflexión

- ¿“más parámetros” mejoró la tarea?
- ¿Qué costo tiene mantener un modelo en memoria 30 minutos?
- ¿Temperatura 0 vuelve determinista todo el sistema?

### Verificación

Producís una comparación breve basada en mediciones, no en preferencia personal,
y distinguís latencia fría de cálida. Si no instalaste un segundo modelo,
explicá qué aprendiste comparando las corridas del default.

---

## Módulo 8 — Fallos reales y cuándo no usar un agente

### Objetivo

Usar incidentes del proyecto para reconocer modos de falla y decidir cuándo una
solución determinista es suficiente.

### Leer

- [Un fallo que la suite no veía](COMO-FUNCIONA.md#un-fallo-que-la-suite-no-veía-incidente-histórico).
- [El archivo equivocado](COMO-FUNCIONA.md#segunda-lección-el-agente-leía-el-archivo-equivocado).
- Sección sobre XML/tool calls malformadas en
  [`RESULTADOS-FASE1.md`](../evals/RESULTADOS-FASE1.md).
- Casos 13–17 de `evals/casos.yaml`.

### Ejecutar

```bash
uv run python evals/run.py --ids 13,14,15,16,17 --reps 1
```

Que un caso falle también es un resultado útil: distinguí si contradijo el
ground truth, eligió mal una tool o solo redactó una variante no contemplada
por la aserción.

En paralelo, comprobá el dato sin LLM:

```bash
uv run python - <<'PY'
from abitacora.config import Settings, use_fixtures
from abitacora.tools.todo import TodoStore

s = use_fixtures(Settings())
print(TodoStore(s.todo_path, s.done_path).listar_tareas(solo_resumen=True))
PY
```

### Salida esperada

Los evals deben usar el `resumen` calculado por Python. El segundo comando
produce el ground truth sin modelo.

### Ejercicio

Clasificá estos pedidos:

- “contá líneas con `+famaf`”;
- “¿qué tarea debería priorizar y por qué?”;
- “convertí todas las prioridades C en B”;
- “¿cuántas están vencidas?”;
- “resumí el estado de mis proyectos”.

Para cada uno elegí: script determinista, tool directa, agente o agente con
confirmación. Justificá costo, riesgo y valor.

En “convertí todas las prioridades C en B” no existe una operación batch:
aclará si propondrías un script determinista con una confirmación global o
varias ediciones confirmadas; no supongas que el agente ya tiene esa capacidad.

Armá además un checklist de fallos con al menos:

- fuente o archivo equivocado;
- fecha actual incorrecta;
- subtotal inventado;
- tool call repetida;
- argumentos malformados;
- escritura sin autorización;
- respuesta correcta por casualidad.

Vinculá cada ítem con una evidencia concreta: un caso de eval, una aserción o
uno de los incidentes enlazados al comienzo del módulo. Por ejemplo,
“subtotal inventado” corresponde al caso 17.

### Reflexión

- ¿Por qué el total correcto ocultó subtotales falsos?
- ¿Qué no puede detectar una suite que comparte la misma fuente equivocada?
- ¿Cuándo `grep` es mejor producto que un agente?

### Verificación

Podés explicar cada incidente en términos de causa, detección, mitigación y
regresión automatizada, y separar el ground truth determinista del resultado
probabilístico del modelo.

---

## Proyecto final — Agregar una herramienta completa

El objetivo es atravesar todas las capas en una rama de práctica. Implementá
una herramienta `validar_todo` que inspeccione el fixture demo y devuelva:

- total de líneas válidas;
- líneas vacías/comentarios;
- líneas sospechosas con motivo;
- `ok: true/false`;
- sin modificar archivos.

### Contrato mínimo

Antes de programar, fijá reglas observables. Como mínimo:

- línea vacía y comentario `#`: se informan, pero no son tareas inválidas;
- tarea sin texto útil: sospechosa;
- prioridad con formato distinto de `(A)`–`(Z)`: sospechosa;
- `due:` que no contiene una fecha ISO válida: sospechosa;
- la validación nunca modifica archivos.

Podés ampliar estas reglas, pero documentá cada decisión con un ejemplo. Una
salida posible:

```json
{
  "ok": false,
  "total_lineas": 5,
  "tareas_validas": 2,
  "vacias": 1,
  "comentarios": 1,
  "sospechosas": [
    {"linea": 5, "texto": "(AA) revisar", "motivo": "prioridad mal formada"}
  ]
}
```

### Hito 1 — Lógica determinista

1. Creá con `tmp_path` un `todo.txt` pequeño que incluya una tarea válida, un
   comentario, una línea vacía y dos errores deliberados.
2. Escribí primero los tests del contrato.
3. Implementá parsing puro en `todo_format.py` si hace falta y la operación de
   lectura en `TodoStore`.

Verificá solo esos tests antes de continuar. Tomá como referencia los tests con
`tmp_path` de `tests/test_todo.py`.

### Hito 2 — Tool completa

4. Agregá el schema en `TOOL_SCHEMAS`.
5. Registrá el handler en `Agent.__init__`.
6. Marcala como lectura idempotente en `READ_TOOLS`.
7. Agregá un test offline con `ScriptedClient` que compruebe selección,
   reinyección y caché sin Ollama.

Corré la suite completa:

```bash
uv run pytest -q
```

### Hito 3 — Evaluación con modelo

8. Agregá el caso `id: 91` con `fixtures: demo` y la pregunta:
   “¿Mi archivo todo.txt tiene líneas inválidas?”.
9. Exigí trayectoria (`llamada_con_args` o `requiere_herramientas`),
   `sin_llamadas_repetidas` y ausencia de herramientas de escritura.
10. Si el fixture demo no ejercita una regla importante, agregá un fixture
    didáctico específico y documentá su ground truth.

### Criterio de éxito

```bash
uv run pytest -q
uv run python evals/run.py --ids 91 --reps 1
```

Los tests deterministas pasan antes de depender del modelo; el eval selecciona
la nueva tool; el agente no valida en prosa ni escribe. Finalmente, redactá
cinco líneas sobre qué aprendiste del límite entre modelo, schema, handler,
observación y evaluación.

---

## Ejercicio avanzado opcional — Memoria conversacional en el CLI

Este ejercicio se hace **solo en tu rama de práctica**. El REPL del proyecto
mantiene cada línea independiente a propósito; no cambies esa decisión en la
rama principal como parte de los módulos anteriores.

### Objetivo

Convertir primero el REPL en una conversación mínima y luego mostrar por qué
conservar `messages` no basta para construir una memoria segura y confiable.

El ejercicio tiene dos niveles. **Avanzado A** alcanza para implementar una
sesión mínima y verificable. **Avanzado B** investiga límites de memoria; hacelo
después y elegí solo uno de sus problemas para profundizar.

### Avanzado A — Conversación mínima

#### A1. Observar el problema

Iniciá el REPL sin pasar una pregunta:

```bash
uv run abitacora --demo
```

Hacé dos consultas relacionadas:

```text
> ¿Qué tareas tengo en @casa?
> ¿Cuáles son prioridad B?
```

La segunda línea no recibe los mensajes de la primera. Confirmalo siguiendo
este recorrido:

1. `interactive()` llama a `run_once()` por cada línea;
2. `run_once()` llama a `Agent.run()`;
3. `Agent.run()` crea una lista nueva con `system` y `user`;
4. el `AgentResult.messages` que devuelve el turno no se guarda.

Comparalo con `Agent.run_turn(..., prior_messages=...)` y
`Agent.run_conversation(...)` en `agent.py`.

#### A2. Implementar la versión mínima

Modificá `interactive()` y/o `run_once()` para que el REPL:

- empiece con `prior_messages = None`;
- ejecute cada línea con `Agent.run_turn()`;
- guarde `result.messages` para el turno siguiente;
- mantenga la salida verbose y el streaming existentes.

No copies una solución cerrada: antes decidí qué función debe ser dueña del
historial y cómo devolverlo sin mezclar presentación con el bucle agentic.

Repetí las dos preguntas anteriores. Inspeccioná el segundo request con un
`FakeClient` o un test y comprobá que contiene mensajes del primer turno.

#### A3. Agregar control de sesión

Una conversación necesita una frontera explícita. Incorporá al REPL:

- `/reset` o `/nuevo` para descartar el historial y regenerar el system prompt;
- un mensaje que confirme el reinicio;
- sesiones aisladas: una nueva instancia del estado de sesión no debe recuperar
  la conversación anterior.

No persistas el historial en disco en este ejercicio. El objetivo es memoria de
sesión, no almacenamiento permanente.

#### A4. Escribir dos tests offline

Usá un cliente scripteado como el de `tests/test_agent_loop.py`; no dependas de
Ollama. Cubrí:

1. el segundo turno recibe mensajes y observaciones del primero;
2. `/reset` hace que el siguiente turno empiece solo con `system` + `user`.

Si `interactive()` es difícil de probar porque usa `input()` y `print()`,
extraé la mínima lógica de sesión necesaria. Evitá crear un framework genérico:
el estado esencial sigue siendo una lista de mensajes.

Dos sesiones significa dos instancias independientes de ese estado; no hace
falta lanzar subprocesos.

#### Criterio de éxito de A

- mantenés una referencia sencilla durante dos turnos;
- `/reset` tiene un test offline;
- una sesión nueva no comparte mensajes por construcción;
- el modo de una sola pregunta sigue funcionando.

### Avanzado B — Límites de “guardar mensajes”

La versión mínima funciona, pero deja problemas abiertos. Para cada uno,
describí un fallo observable, una política posible y un test:

- **crecimiento del contexto:** tool results y respuestas se acumulan hasta
  competir con `num_ctx`;
- **recorte seguro:** no se puede cortar cualquier mensaje sin separar una tool
  call de su observación ni eliminar el system prompt;
- **fecha del system prompt:** una sesión que cruza de día conserva la fecha
  original;
- **datos obsoletos:** una observación anterior puede dejar de coincidir con
  `todo.txt` después de una escritura o sincronización externa;
- **referencias ambiguas:** “completá la segunda” puede apuntar a una lista
  antigua o incompleta;
- **seguridad de escritura:** el historial nunca reemplaza `dry_run`,
  `allow_write` ni la confirmación;
- **caché vs. memoria:** el caché de lecturas vive durante un `_loop`; una
  observación histórica no demuestra que el archivo siga igual.
- **streaming:** conservar historial no debe duplicar tokens impresos ni perder
  la respuesta final;
- **confirmación:** una referencia conversacional nunca reemplaza la
  autorización explícita de una escritura.

Elegí uno de los problemas y construí una prueba que falle con tu primera
versión. Luego proponé una mitigación pequeña. No hace falta resolverlos todos:
la lección es reconocer qué contrato adicional necesitaría cada solución.

### Reflexión

- ¿Qué diferencia hay entre historial conversacional y estado verdadero?
- ¿Quién debería decidir cuándo una observación caducó?
- ¿Qué mensajes pueden resumirse y cuáles deben conservarse completos?
- ¿Cuándo conviene iniciar un turno sin memoria aunque exista historial?
- ¿Qué riesgo aparece al resolver referencias vagas en una escritura?

### Criterio de éxito de B

Terminaste cuando:

- identificaste con una prueba al menos un límite de la versión mínima;
- justificaste qué mensajes conservar, invalidar o resumir;
- las garantías de escritura no cambiaron;
- podés explicar por qué **historial** no equivale a **memoria confiable**.

## Siguiente paso

La suite offline del bucle ya está en `tests/test_agent_loop.py` (inyección con
`Agent(..., client=...)`). La [Etapa 4 del roadmap](ROADMAP-DIDACTICO.md#etapa-4--evals-reproducibles-y-auditables)
sigue con evals más reproducibles (fecha fija, seed, metadatos).
