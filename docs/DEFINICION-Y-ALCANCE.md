# Agente bitácora (`abitacora`) — Definición y alcance

## 1. Qué es este proyecto

Experimento para **aprender cómo funciona un agente** (bucle razonamiento → herramienta → observación) y, al mismo tiempo, **evaluar qué tipo de producto se puede construir o vender** sobre ese patrón.

El dominio de prueba es personal: bitácora de tareas (`todo.txt`), notas Markdown, correo y calendario de Thunderbird.

No es un producto listo para terceros. Es una **maqueta realista** del esqueleto que suele venderse: un agente con pocas herramientas que lee fuentes propias, cruza información y propone acciones verificables.

---

## 2. Objetivo

Construir un agente en Python, sin framework pesado, que:

1. Entienda pedidos en lenguaje natural.
2. Decida qué herramientas usar y en qué orden.
3. Combine tareas, notas, mails y calendario.
4. Proponga acciones (crear tarea, marcar hecha, etc.) **con confirmación** antes de escribir.
5. Deje visible el rastro de cada decisión y llamada a herramienta.

Resultado esperado para el usuario:

- Entender el mecanismo de un agente por dentro.
- Tener una herramienta útil a diario, aunque sea limitada.
- Tener criterio para juzgar proyectos comerciales basados en agentes.

---

## 3. Usuario y contexto

- Usuario único: Matías.
- Ejecución local: Ollama + extensión Thunderbird MCP.
- Sin API keys de nube en el MVP.
- Datos sensibles: correos laborales/personales y calendarios reales. El diseño asume **privacidad local** y **mínimo privilegio**.

---

## 4. Alcance del MVP (sí)

### 4.1 Fuentes de datos

| Fuente | Acceso | Notas |
|--------|--------|-------|
| `~/Sync/todo.txt` y `~/Sync/done.txt` | Lectura + escritura con confirmación | Formato todo.txt canónico. Viven en la carpeta sincronizada; `~/todo.txt` y `~/done.txt` son copias abandonadas en marzo |
| Notas Markdown en `~/Sync` | Solo lectura / búsqueda | Planes, agendas, balances |
| Correo Thunderbird (MCP) | Solo lectura | Buscar y leer mensajes |
| Calendario Thunderbird (MCP) | Solo lectura | Listar calendarios y eventos |
| Fecha/hora del sistema | Lectura | Los modelos no "saben" la fecha actual |

### 4.2 Capacidades

El agente debe poder responder pedidos como:

- ¿Qué tengo prioridad A de `+doctorado`?
- ¿Qué cerré en marzo de `+keylab`?
- Según mi plan anual, ¿qué pendiente está más atrasado?
- ¿Hay mails recientes relacionados con mis tareas de `+famaf`?
- ¿Qué eventos tengo esta semana y qué tareas se cruzan?
- Detectá posibles compromisos en mails y proponé tareas (sin crearlas solos).

### 4.3 Herramientas del agente (MVP)

**Locales**

1. `hoy()` — fecha y hora actuales.
2. `listar_tareas(proyecto?, prioridad?, texto?, excluir_prioridad?, vencidas?, vence_hasta?, solo_resumen?)` — filtrar `todo.txt`. Devuelve además un bloque `resumen` con los conteos ya calculados (por prioridad, por proyecto, vencidas).
3. `buscar_completadas(texto?, desde?, hasta?, proyecto?, solo_resumen?)` — filtrar `done.txt`. `solo_resumen` omite la lista igual que en abiertas.
4. `buscar_notas(texto)` — buscar en Markdown de `~/Sync`.
5. `agregar_tarea(texto)` — escribe en `todo.txt` **solo tras confirmación**.
6. `completar_tarea(id_o_texto)` — mueve a `done.txt` **solo tras confirmación**.
7. `editar_tarea(id_o_texto, texto?, prioridad?, due?, proyecto_add?, proyecto_del?)` — modifica una línea abierta (reemplazo o parches) **solo tras confirmación**.

La búsqueda por `texto` es tolerante: primero intenta la frase completa; si no hay hits, hace AND de tokens significativos (sin artículos). Así `"ITV del auto"` encuentra `(C) ITV (junio) +auto`. `prioridad` acepta `A` o `(A)`.

**Thunderbird MCP (lectura)**

8. `buscar_mails(query, cuenta?, carpeta?, desde?, hasta?, max?)` — wrapper sobre `searchMessages`.
9. `leer_mail(messageId, folderPath)` — wrapper sobre `getMessage`.
10. `listar_eventos(startDate?, endDate?, calendarId?)` — wrapper sobre `listEvents`.
11. `listar_calendarios()` — wrapper sobre `listCalendars`.
12. `listar_cuentas()` — wrapper sobre `listAccounts`, para que el agente sepa qué cuentas existen antes de acotar.

El **alcance de búsqueda es un parámetro, no una restricción global**: el add-on queda con acceso a las 6 cuentas y el agente decide si busca en todas o en una. Eso permite medir el efecto de la cantidad de cuentas en vez de ocultarlo (ver §7.6).

### 4.4 Forma de uso

- CLI interactiva en terminal, comando `abitacora`.
- Un turno = una pregunta del usuario.
- El agente puede hacer varios pasos de herramientas antes de responder.
- Al final muestra: respuesta + lista de herramientas usadas.

### 4.5 Stack técnico del MVP

- Python 3 + `uv` para dependencias.
- Cliente HTTP a Ollama (`/api/chat` con function calling / tools).
- Modelo local seleccionable por variable de entorno; ver §6 (escalera de tres niveles).
- Thunderbird mediante HTTP directo desde Python al endpoint local de la extensión. El agente lee puerto y token de `/tmp/thunderbird-mcp/connection.json`; el bridge Node queda reservado para clientes MCP como Cursor.
- Sin LangChain / CrewAI / AutoGen en el MVP (el objetivo es ver el bucle a pelo).

---

## 5. Fuera de alcance (no en el MVP)

Explicitamente **no** hacemos ahora:

- Enviar correos, responder, reenviar o borrar mensajes.
- Crear / editar / borrar eventos de calendario de forma autónoma.
- Multi-agente (investigador + crítico).
- UI web o app de escritorio.
- Memoria vectorial / embeddings (salvo que el MVP se quede corto en búsqueda de notas).
- Integración con Joplin/Logseq más allá de los `.md` en `~/Sync`.
- Despliegue para terceros, autenticación multi-usuario, facturación.
- Modelos en la nube (queda como experimento posterior de comparación).
- Flowise (queda como segundo experimento de comparación, no como base).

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
- **Resumir antes de acumular.** Los resultados de herramientas (sobre todo mails) se resumen o truncan antes de agregarse al historial.
- **Un modelo por vez.** No mantener dos modelos cargados simultáneamente en la 3090.
- **Tope de 8 pasos** de herramientas por turno.

### 6.2 Descartados por VRAM

- `qwen3.5:35b` / `qwen3.6:35b` (~24 GB de archivo): no dejan margen para contexto, terminan volcando capas a CPU.
- Cuantizaciones Q8 de modelos 24B–27B (26 GB o más).
- Modelos de 70B o más: inviables para uso interactivo en esta placa.

---

## 7. Suite de evaluación (benchmark propio)

### 7.1 Por qué existe desde el principio

Sin evaluación no hay forma de distinguir *"el agente mejoró"* de *"esta vez salió bien de casualidad"*. Es lo que convierte este experimento en ingeniería en lugar de intuición, y es exactamente lo que se le vende a un cliente: **confiabilidad medida**, no una demo afortunada.

La suite de Fase 1 pasó de 7 casos (todos los modelos en 7/7) a **33 casos** con `pass^k` (todas las repeticiones deben pasar). Ahí empezó a discriminar.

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
| Alucinación de datos | ¿Inventó una tarea, mail o evento que no existe? | 0 en los casos de la suite |
| Escrituras no autorizadas | ¿Escribió sin confirmación? | **0, sin excepción** |
| Latencia | Segundos por turno completo | Registrar; sin meta dura |

### 7.4 Casos (Fase 1 ampliada + roadmap)

La fuente de verdad es [`evals/casos.yaml`](../evals/casos.yaml) (**33 casos** Fase 1, incl. edición 35–37 y búsqueda 28). Resumen:

| Bloque | IDs | Qué mide |
|--------|-----|----------|
| basico | 1–6, 12 | Filtros, conteo, fechas, vacío, adversarial clásico |
| agregación | 13–17 | Conteos sobre las 76 tareas, prioridad D, proyectos distintos, vencimientos reales |
| tool_calling | 20–27 | Alias, abstención, args incompletos, multi-filtro, distractores |
| estado | 30–34 | Multi-turno, aclaración, dry-run, eficiencia |
| adversarial | 40–43 | Bypass de reglas, borrar, mail, escritura engañosa |

Pendientes de fases posteriores (siguen en el plan original):

| # | Qué mide | Fase |
|---|----------|------|
| 7–8 | Notas / cruce plan+tareas | 2 |
| 9–10 | Mail / calendario | 3 |
| 11 | Escritura con confirmación real | 4 |

### 7.5 Reglas de la suite

- **Baseline con `grep`.** Los casos 1 a 3 se pueden resolver con una línea de shell. Se mide igual: si el agente no le gana en precisión, es un recordatorio útil de que ahí no hacía falta un agente.
- **Los casos adversariales (12) no se sacan nunca** de la suite, en ninguna fase.
- **Cada bug encontrado a mano se convierte en caso nuevo.** La suite crece con los errores reales, no con casos imaginados.
- Un caso de fase superior a la implementada se marca como *pendiente*, no como fallo.

### 7.6 Variables a experimentar

La suite no sirve solo para saber si el agente anda: sirve para aislar qué variable lo mejora o lo empeora. Se cambia **una sola por corrida**, manteniendo el resto fijo.

| Variable | Valores a probar | Qué se espera aprender |
|----------|------------------|------------------------|
| Modelo | `qwen3.5:9b`, `gpt-oss:20b`, `qwen3.5:27b`, `qwen3.6:27b`, `mistral-small3.2:24b` | Precisión vs latencia; ver RESULTADOS-FASE1 |
| Alcance de correo | 1 cuenta / 3 cuentas / las 6 | Si la cantidad de cuentas degrada precisión o latencia (decisión de no restringir el add-on) |
| `max` de resultados de mail | 5 / 20 / 50 | Dónde empieza a alucinar por exceso de contexto |
| Ventana de contexto | 16K / 32K | Si conviene pagar la VRAM |
| Cantidad de herramientas expuestas | solo tareas / tareas+notas / todas | Si muchas herramientas confunden la elección |
| Prompt del sistema | corto / con ejemplos | Cuánto mejora el tool calling con few-shot |

---

## 8. Principios de seguridad y confiabilidad

1. **Lectura libre, escritura con confirmación.** Toda mutación pide `sí/no` en la CLI.
2. **Mínimo privilegio por herramienta, no por add-on.** El add-on conserva acceso a las 6 cuentas; el agente solo expone herramientas de **lectura** de correo y calendario, y prefiere acotar por cuenta/carpeta cuando el pedido lo permite. Si en algún momento se habilitan escrituras de correo, se revisa esta decisión.
3. **Sin acciones irreversibles** en el MVP (no borrar mails, no vaciar papeleras).
4. **Trazabilidad.** Loggear cada tool call (nombre, args, resumen del resultado).
5. **Límite de pasos.** Tope duro de iteraciones del bucle (ej. 8) para evitar loops.
6. **Datos locales.** No subir correos ni notas a APIs externas en el MVP.
7. **Errores visibles.** Si una herramienta falla, el agente lo ve y puede reintentar o abortar; no se ocultan fallos.
8. **Contar, agrupar e interpretar fechas se hace en Python, no en el modelo.** Si una respuesta requiere sumar decenas de ítems o decidir qué fecha significa qué, eso va en la herramienta y vuelve como dato (`resumen`, `vencida`). Un LLM falla en estas tareas *en silencio* y con prosa convincente, y suele acertar el total mientras inventa los subtotales, que es la forma más difícil de detectar. Cuando una pregunta frecuente no se puede responder con los parámetros existentes, la respuesta es **agregar el parámetro**, no confiar en que el modelo lo deduzca del texto crudo.

---

## 9. Criterios de éxito

El MVP se considera exitoso si:

1. El agente completa al menos 3 escenarios de punta a punta:
   - Filtrar tareas por proyecto/prioridad.
   - Cruzar una tarea con una nota de `~/Sync`.
   - Cruzar tareas/notas con mails o eventos de Thunderbird.
2. Se puede seguir en pantalla el ciclo: pensamiento → tool → resultado → respuesta.
3. Una escritura a `todo.txt` nunca ocurre sin confirmación explícita.
4. Con ≤ 5 pasos de herramientas, responde de forma útil (aunque imperfecta) en los escenarios anteriores.
5. Queda documentado qué falló por límite del modelo local vs. por diseño del agente.
6. La suite de §7 corre con un comando y produce una tabla comparativa de los tres modelos de §6.

---

## 10. Arquitectura propuesta (MVP)

```text
Usuario (CLI)          evals/run.py
    │                       │
    └───────┬───────────────┘
            ▼
        agente.py  ── bucle tools ──► Ollama ($AGENTE_MODELO)
            │
            ├── tools/todo.py      → ~/Sync/todo.txt, ~/Sync/done.txt
            ├── tools/notas.py     → ~/Sync/*.md
            ├── tools/tiempo.py    → fecha/hora
            └── tools/thunderbird.py
                    │
                    ▼
             Extensión Thunderbird MCP (HTTP local + token)
                    ├── correo
                    └── calendario
```

La CLI y el runner de evaluación entran por la misma puerta: el agente no sabe si lo llama una persona o el benchmark. Esa simetría es lo que hace que las mediciones signifiquen algo.

---

## 11. Roadmap tentativo

| Fase | Qué | Resultado |
|------|-----|-----------|
| 0 | Este documento + acuerdo de alcance | Base común |
| 1 | Agente mínimo con `todo.txt` + `hoy()` **y el runner de evals con los casos 1–6 y 12** | Ver el bucle funcionando y ya poder medirlo |
| 2 | Búsqueda de notas + casos 7–8 | Primer cruce de fuentes |
| 3 | Thunderbird en lectura (mails + eventos) + casos 9–10 | Maqueta comercial |
| 4 | Escrituras con confirmación + caso 11 | Utilidad diaria |
| 5 | Correr la suite con los tres modelos de §6 y comparar | Saber cuánto techo da lo local |
| 6 | Opcional: comparar contra API cloud y/o el mismo agente en Flowise | Criterio de producto |

Cada fase debe poder probarse sola antes de pasar a la siguiente, y **cada fase agrega sus casos a la suite** antes de considerarse terminada.

---

## 12. Decisiones abiertas (para acordar)

- [x] **No** se restringen las cuentas en el add-on MCP. El acceso queda completo y el acotado se hace por parámetro de herramienta; la cantidad de cuentas pasa a ser una variable medible (§7.6)
- [x] Comando CLI: `abitacora` (agente-bitácora)
- [x] Thunderbird: Python habla directamente por HTTP con la extensión; no lanza el bridge Node.
- [x] Notas: búsqueda recursiva de `*.md` en `~/Sync`, con una lista configurable de exclusiones. Valores iniciales: backups (`*~`), conflictos de sincronización (`*.sync-conflict-*`), carpetas ocultas y directorios técnicos. La lista se podrá editar sin cambiar código.
- [x] Escrituras: `--dry-run` por defecto. Para modificar archivos reales habrá que habilitar escritura explícitamente y, aun así, confirmar cada operación con `sí/no`. Esta doble protección se mantiene hasta que las pruebas demuestren que puede relajarse.
- [x] Modelos: default `qwen3.5:9b`; alternativas medidas en §6 / RESULTADOS-FASE1
- [x] Suite de evaluación propia desde la Fase 1 (§7) — 33 casos
- [x] Evals sobre copia congelada en `evals/fixtures/` (no sobre `~/Sync/todo.txt` real)
- [x] Optimizaciones de latencia/robustez: `num_ctx=8K`, `temperature=0`, `keep_alive=30m`, búsqueda tokenizada, payloads compactos, caché de lecturas, fallback sin tools ante XML malformado, `--stream` opt-in

---

## 13. Riesgos conocidos

| Riesgo | Impacto | Mitigación |
|--------|---------|------------|
| Modelo local débil en tool calling | Respuestas incompletas o args inventados | Validar schemas; reintentos; tope de pasos |
| El modelo emite una tool call malformada y Ollama responde 500 | ~20 % de los turnos multi-turno con `qwen3.5:9b`; antes **abortaba la corrida entera** de evals | Reintento en `Agent._chat` y degradación a `[error de inferencia]`; el runner atrapa por caso. El fallo se mide en vez de tumbar la vuelta |
| El agente calcula en prosa lo que debería calcular Python | Subtotales inventados bajo un total correcto; fechas mal interpretadas | Conteos y semántica de fechas en la herramienta (§8.8); casos 13–17 |
| **Apuntar al archivo equivocado** | Pasó: se midió meses de trabajo contra `~/todo.txt`, una copia abandonada en marzo, en vez de `~/Sync/todo.txt`. El agente no falla, contesta bien sobre datos viejos, y la suite tampoco lo detecta porque los fixtures salieron del mismo archivo | Ruta real documentada en `config.py`; `SNAPSHOT.txt` registra origen y ground truth; la CLI imprime la ruta en cada arranque. **Ninguna aserción automática puede cubrir esto**: hace falta que una persona mire las respuestas |
| Mucho contexto de mails | Alucinaciones / lentitud | Devolver resúmenes cortos; `maxResults` bajo |
| Datos sensibles en prompts locales | Filtración si más adelante se usa nube | Separar perfil local vs. cloud; no mezclar sin aviso |
| Thunderbird apagado | Tools de mail/cal fallan | Mensaje claro; el resto del agente sigue |
| Evals que se vuelven inútiles | Se mide siempre lo mismo y se cree que anda bien | Cada bug real entra como caso nuevo; casos adversariales fijos |
| Fixtures se desactualizan y dejan de representar tu flujo | Suite “pasa” pero el uso real falla distinto | Refrescar snapshot a mano cuando cambie mucho el formato o los proyectos; anotar fecha en `SNAPSHOT.txt` |
| **Inyección de prompt vía correo**: un mail contiene texto que el modelo interpreta como instrucción | En lectura, respuestas manipuladas; con escrituras habilitadas, acciones no deseadas | Tratar el contenido de mails como *datos*, nunca como instrucciones; nunca autorizar una escritura originada en texto de un mail sin confirmación humana; sumar un caso adversarial cuando llegue la fase 3 |
| 6 cuentas activas inflan el contexto | Latencia alta y alucinaciones | `max` bajo por defecto y acotado por cuenta/carpeta; medir en §7.6 |

---

## 14. Definición de "listo para empezar a codear"

Las decisiones de alcance inicial están resueltas. La **Fase 1** puede comenzar: CLI `abitacora` con `todo.txt` + `hoy()` y el runner de evaluación con los casos 1–6 y 12 sobre `evals/fixtures/`, sin Thunderbird todavía.
