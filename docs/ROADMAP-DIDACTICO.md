# Roadmap didáctico y técnico

## Propósito

Convertir `abitacora` en un repositorio autocontenido que una persona con
Python intermedio pueda clonar, ejecutar y estudiar para aprender:

- qué diferencia a un agente de un chat;
- cómo se definen y ejecutan herramientas;
- cómo se reinyectan observaciones al modelo;
- qué conviene resolver con Python y qué delegar al LLM;
- cómo proteger escrituras;
- cómo evaluar precisión, trayectoria, latencia y robustez;
- qué problemas aparecen al trabajar con modelos locales.

El alcance funcional se mantiene en **todo.txt / done.txt**. Este roadmap no
agrega correo, calendario, notas, interfaz web ni múltiples agentes.

## Público objetivo

El recorrido principal asume:

- Python intermedio;
- uso básico de terminal;
- nociones elementales de JSON;
- ninguna experiencia previa desarrollando agentes;
- Ollama disponible localmente, con o sin GPU dedicada.

## Principios

1. **Primero reproducibilidad, después funcionalidad.**
2. **El primer ejemplo siempre usa datos sintéticos**, nunca archivos personales.
3. **Toda afirmación importante de la documentación debe poder verificarse.**
4. **Los tests unitarios no dependen de Ollama ni de una GPU.**
5. **Los evals con modelos son una capa adicional**, no el único mecanismo de prueba.
6. **Los errores reales se conservan como material de aprendizaje**, claramente
   separados del estado actual.
7. **No ocultar el bucle con frameworks** mientras el objetivo sea comprenderlo.

## Estado actual

El repositorio ya ofrece una base sólida:

- bucle agente → herramienta → observación visible en `agent.py`;
- schemas y handlers explícitos;
- lectura y escritura de todo.txt con dry-run;
- filtros, fechas, proyectos `+`, contextos `@` y resúmenes deterministas;
- suite de evals con aserciones de trayectoria;
- documentación de fallos reales y decisiones de diseño.

Las brechas principales son onboarding, datos personales en fixtures, pruebas
del bucle, reproducibilidad temporal de evals, seguridad como contrato de API,
CI y una ruta guiada de aprendizaje.

---

## Etapa 0 — Coherencia y seguridad del estado actual

**Objetivo:** que la documentación describa exactamente lo que hace el código y
que ningún camino accidental pueda escribir sin confirmación.

### Trabajo

- Corregir ejemplos y cifras desactualizadas:
  - caso `+doctorado` (`total: 1`, no 4);
  - suite actual de 35 casos;
  - separar claramente incidentes históricos de los fixtures actuales.
- Reemplazar en el README el ejemplo `@casa` que usa `--fixtures`: el fixture
  principal tiene cero contextos; debe apuntar al fixture demo.
- Hacer de la confirmación una invariante de `TodoStore`:
  - `allow_write=True` con `confirm=None` debe rechazarse;
  - si se desea ejecución no interactiva, debe existir una opción explícita y
    separada, no un `None` implícito.
- Impedir `--write --fixtures`, para proteger los datos de evaluación.
- Resolver o documentar el comportamiento de IDs:
  - hoy son números de línea física;
  - no deben permitir operar sobre comentarios o líneas vacías;
  - una búsqueda textual ambigua debe pedir precisión en vez de tomar el primer resultado.
- Documentar que completar una tarea modifica dos archivos y todavía no es una
  transacción atómica. Evaluar escritura temporal + `replace`.
- Eliminar comentarios obsoletos y código sin uso (`Settings.can_write`, si no
  se integra realmente).

### Criterio de finalización

- La documentación no contradice fixtures, tests ni código.
- No existe un camino de escritura sin una autorización explícita.
- Los fixtures no pueden modificarse accidentalmente desde la CLI.
- IDs y coincidencias ambiguas tienen comportamiento probado y documentado.

---

## Etapa 1 — Primer uso reproducible en menos de 10 minutos

**Objetivo:** que una persona ajena al proyecto pueda ejecutarlo sin conocer la
máquina ni los archivos del autor.

### Trabajo

- Expandir el README con un quickstart completo:
  1. instalar Python 3.12 y `uv`;
  2. instalar e iniciar Ollama;
  3. descargar un modelo (`ollama pull ...`);
  4. ejecutar `uv sync`;
  5. correr tests;
  6. ejecutar una consulta sobre datos demo;
  7. observar la tool call y su resultado.
- Incluir salida esperada del primer comando y una sección de diagnóstico:
  - Ollama apagado;
  - modelo ausente;
  - memoria insuficiente;
  - archivo todo.txt inexistente.
- Agregar un preflight que compruebe:
  - conexión con Ollama;
  - disponibilidad del modelo seleccionado;
  - existencia y legibilidad de los archivos.
- Ofrecer una entrada didáctica inequívoca:
  - `--demo`, o
  - un comando documentado con `--todo demo_todo.txt --done demo_done.txt`.
- Documentar todas las variables:
  - `AGENTE_MODELO`;
  - `AGENTE_TODO`;
  - `AGENTE_DONE`;
  - `AGENTE_KEEP_ALIVE`;
  - `OLLAMA_HOST`;
  - futura zona horaria / fecha fija de evals.
- Sustituir los fixtures personales por datos sintéticos para la distribución
  pública. Si se conservan internamente, no deben formar parte del recorrido.
- Agregar una licencia compatible con uso educativo y forks.

### Criterio de finalización

En un clon limpio, una persona puede seguir únicamente el README y obtener:

1. tests verdes sin Ollama;
2. una respuesta del agente sobre el fixture demo;
3. una traza visible de herramienta;
4. ninguna dependencia de `~/Sync` ni de datos personales.

---

## Etapa 2 — Recorrido guiado de aprendizaje

**Objetivo:** transformar el código documentado en una experiencia de aprendizaje
activa.

### Trabajo

Crear `docs/APRENDER.md` con un recorrido incremental:

1. **Chat vs. agente**
   - seguir una respuesta sin tools;
   - identificar cuándo comienza el bucle.
2. **Schemas y selección de herramientas**
   - leer un schema;
   - relacionarlo con su handler Python.
3. **Observaciones**
   - seguir el mensaje `role=tool`;
   - comprobar qué información ve el modelo.
4. **Lógica determinista**
   - entender por qué filtros, fechas y conteos viven en Python.
5. **Escrituras seguras**
   - comparar dry-run, confirmación y escritura real sobre una copia.
6. **Evaluación**
   - agregar un caso;
   - distinguir aserciones de texto y de trayectoria.
7. **Modelos locales**
   - comparar precisión, latencia y tool calling.
8. **Fallos reales**
   - subtotales inventados;
   - archivo equivocado;
   - tool calls malformadas;
   - llamadas repetidas.

Agregar ejercicios verificables, por ejemplo:

- crear un filtro nuevo en una rama de práctica;
- agregar una herramienta y registrarla en schema + handler;
- escribir un test que verifique la reinyección de una observación;
- crear un caso que detecte una llamada redundante;
- cambiar una variable de inferencia y explicar el efecto medido;
- decidir cuándo una consulta debería resolverse sin agente.

Cada módulo debe incluir:

- objetivo;
- archivos y funciones a leer;
- comando para ejecutar;
- salida esperada;
- ejercicio;
- preguntas de reflexión;
- criterio de verificación.

### Criterio de finalización

Una persona puede recorrer el material en orden sin asistencia del autor y
terminar implementando una herramienta pequeña con test y caso de evaluación.

---

## Etapa 3 — Tests, modularización y contratos del núcleo

**Objetivo:** poder estudiar y modificar el bucle sin descargar un modelo ni
depender de respuestas probabilísticas, y reducir la carga cognitiva de los
archivos centrales sin ocultar el flujo agentic.

### Decisiones de diseño

La modularización se hace **después** de agregar tests de caracterización. Mover
el bucle, los schemas o la inferencia antes de probarlos aumentaría el riesgo de
cambiar comportamiento sin detectarlo.

La separación será moderada:

```text
src/abitacora/
├── agent.py              # orquestación y bucle agentic
├── prompts.py            # SYSTEM_PROMPT + system_prompt()
├── schemas.py            # TOOL_SCHEMAS
├── models.py             # AgentResult + ToolCallRecord
├── inference.py          # Ollama, retry, streaming y fallback
└── tools/
    ├── todo.py           # TodoStore y operaciones de archivo
    ├── todo_format.py    # regex, parsing, normalización y resumen
    └── tiempo.py
```

No se agregan capas genéricas, contenedores de dependencias ni frameworks. El
registro `nombre de tool → handler Python` sigue siendo explícito y visible. El
objetivo es que cada archivo tenga una responsabilidad clara, no producir
muchos archivos pequeños.

Política de docstrings:

- documentar API pública y funciones privadas con invariantes importantes;
- usar formato consistente: resumen, `Args`, `Returns`, `Raises` y
  `Safety`/`Notes` cuando corresponda;
- explicar **contratos y decisiones**, no repetir línea por línea el código;
- priorizar `_loop`, `_chat`/inferencia, `run_turn`, `listar_tareas`,
  `_find_open`, `_gate_escritura`, `run_preflight` y `evaluate`;
- helpers evidentes y regex simples no necesitan docstrings extensos.

Después de mover código se actualizan `COMO-FUNCIONA.md` y `APRENDER.md`. Las
guías deben enlazar nombres de módulos, clases y funciones; evitar depender de
rangos de línea que cambian con cada refactor.

### Trabajo

#### 3.1 Tests de caracterización antes del refactor

- Inyectar el cliente de chat en `Agent` mediante una interfaz mínima o fake.
- Agregar tests del bucle:
  - respuesta directa sin herramientas;
  - una tool call seguida de respuesta final;
  - múltiples tools en un paso;
  - reinyección correcta de `role=tool`;
  - herramienta desconocida;
  - argumentos JSON inválidos;
  - excepción del handler convertida en observación;
  - caché de lecturas;
  - tope de pasos;
  - reintento y fallback sin tools.
- Completar tests de `TodoStore`:
  - `vencidas`, `vence_hasta`, `solo_resumen`;
  - completar y editar en dry-run;
  - confirmación aceptada y rechazada;
  - escrituras reales solo sobre `tmp_path`;
  - comentarios, líneas vacías e IDs;
  - coincidencias textuales ambiguas.
- Agregar tests de CLI:
  - combinación de flags;
  - bloqueo `--write --fixtures`;
  - códigos de salida ante configuración inválida.
- Testear el evaluador para evitar regresiones en sus marcadores y aserciones.

#### 3.2 Modularización preservando comportamiento

- Extraer prompt dinámico a `prompts.py`.
- Extraer schemas a `schemas.py`, manteniendo el formato OpenAI/Ollama visible.
- Extraer dataclasses de resultados y trazas a `models.py`.
- Encapsular llamadas Ollama, streaming, reintentos y fallback en
  `inference.py`; `Agent` conserva la decisión de cuándo llamar tools y cuándo
  terminar.
- Mover parsing puro de todo.txt a `tools/todo_format.py`:
  - regex;
  - normalización;
  - parseo de abiertas/completadas;
  - filtrado textual;
  - agregación de `resumen`.
- Mantener en `tools/todo.py`:
  - `TodoStore`;
  - lectura y escritura;
  - dry-run y confirmación;
  - búsqueda de una tarea;
  - operaciones agregar/completar/editar.
- Verificar después de cada extracción que los tests de caracterización siguen
  verdes; no mezclar cambios de comportamiento con movimientos.

#### 3.3 Docstrings y material docente

- Aplicar la política de docstrings a las interfaces y puntos críticos.
- Agregar docstrings de módulo que expliquen responsabilidad y dependencias.
- Documentar explícitamente:
  - qué ve el modelo y qué queda en Python;
  - forma de mensajes y observaciones;
  - política de errores/fallback;
  - idempotencia y caché;
  - garantías de escritura y no-atomicidad actual.
- Actualizar el mapa de archivos y diagramas de `COMO-FUNCIONA.md`.
- Actualizar lecturas y ejercicios de `APRENDER.md` a los módulos nuevos.
- Agregar CI mínima para ejecutar tests en cada push.

### Criterio de finalización

- El bucle completo puede probarse offline con respuestas simuladas.
- Un cambio en schema, handler, caché, fallback o seguridad rompe un test si
  deja el sistema inconsistente.
- `agent.py` contiene principalmente orquestación: no contiene el prompt
  completo, schemas, dataclasses ni detalles del cliente Ollama.
- `todo.py` contiene persistencia y operaciones; el parsing puro vive en
  `todo_format.py`.
- El registro schema/handler sigue siendo fácil de encontrar y explicar.
- Las funciones críticas tienen contratos, efectos y garantías documentados.
- `APRENDER.md` y `COMO-FUNCIONA.md` reflejan la estructura real.
- CI ejecuta la suite determinista sin Ollama.

---

## Etapa 4 — Evals reproducibles y auditables

**Objetivo:** que dos personas puedan comparar modelos bajo las mismas
condiciones.

### Trabajo

- Congelar la fecha de referencia durante evals:
  - opción `--fecha`;
  - o variable `AGENTE_FECHA_FIJA`;
  - registrar valor y zona horaria en resultados.
- Hacer configurable la zona horaria, manteniendo Córdoba como default local.
- Incorporar `seed` si el backend/modelo lo soporta; no documentarlo como
  aplicado mientras no lo esté.
- Registrar metadatos suficientes:
  - modelo y digest/tag;
  - versión de Ollama;
  - versión del proyecto;
  - parámetros de inferencia;
  - fecha fija;
  - hardware relevante;
  - fixture usado.
- Agregar un validador de ground truth que recalcule conteos desde los fixtures.
- Crear una corrida rápida (`--quick`) de pocos casos para comprobar setup.
- Versionar un `summary.json` sintético de ejemplo para enseñar `comparar.py`
  sin correr 35 casos.
- Distinguir claramente:
  - tests unitarios deterministas;
  - smoke tests con modelo;
  - benchmark completo con repeticiones.
- Actualizar `RESULTADOS-FASE1.md` cuando cambie la suite o marcarlo como
  resultado histórico inmutable.

### Criterio de finalización

Dos corridas con igual modelo, parámetros, seed y fecha producen resultados
comparables, y cada reporte permite reconstruir las condiciones del experimento.

---

## Etapa 5 — Módulos avanzados opcionales

**Objetivo:** enseñar problemas posteriores sin aumentar el alcance del dominio.

### Módulo concreto: historial y memoria conversacional

El producto inicial conserva el diseño actual: el REPL ejecuta cada línea con
`Agent.run()` como un turno independiente. El núcleo sí ofrece
`run_turn(..., prior_messages=...)` y `run_conversation(...)` porque los evals
necesitan casos multi-turno.

[`APRENDER.md`](APRENDER.md#ejercicio-avanzado-opcional--memoria-conversacional-en-el-cli)
propone dos niveles **solo en la rama de práctica**:

- **Avanzado A:** observar la pérdida de contexto, conservar
  `AgentResult.messages`, continuar con `run_turn()`, agregar `/reset` y probar
  continuidad/reset sin Ollama;
- **Avanzado B:** elegir un límite de la versión mínima y construir una prueba:
  crecimiento/recorte de contexto, fecha del system prompt, observaciones
  obsoletas, referencias ambiguas, caché, streaming o seguridad de escritura.

El resultado docente no es incorporar persistencia al producto, sino distinguir
**historial conversacional** de **estado confiable** y hacer visibles los
contratos que una memoria real necesitaría.

### Posibles módulos

- Escrituras atómicas y file locking para carpetas sincronizadas.
- Logging estructurado y correlación por turno/sesión.
- Validación estricta de argumentos (`enum`, `additionalProperties`, formato fecha).
- Generación o validación automática de schema ↔ handler.
- Matriz de modelos según CPU, RAM y VRAM.
- Presupuesto de contexto y medición de tokens.
- Análisis de prompt injection mediante contenido de tareas.

Cada módulo avanzado debe introducir un problema observable, una medición y una
discusión de tradeoffs; no solo agregar infraestructura.

---

## Orden recomendado

1. Coherencia y seguridad.
2. Quickstart y datos demo.
3. Ruta guiada y ejercicios.
4. Tests offline, modularización y contratos del núcleo.
5. Evals reproducibles.
6. Módulos avanzados opcionales.

No conviene agregar nuevas herramientas de negocio antes de completar al menos
las etapas 0–3: el objetivo actual no es ampliar capacidades, sino convertir el
agente existente en un ejemplo confiable, explicable y reutilizable.

## Definición de “repositorio didáctico autocontenido”

El objetivo se considera cumplido cuando una persona que no conoce al autor:

- clona el repositorio;
- instala las dependencias siguiendo una sola guía;
- corre tests sin Ollama;
- ejecuta el agente sobre datos sintéticos;
- sigue visualmente una tool call completa;
- modifica una herramienta;
- valida el cambio con test y eval;
- comprende las garantías y limitaciones de escritura;
- puede comparar dos configuraciones sin depender del reloj o archivos del autor;
- sabe explicar cuándo este problema necesita un agente y cuándo no.
