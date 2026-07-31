# Plan de experimentos futuros

Agenda posterior a [`RESULTADOS-FASE1.md`](RESULTADOS-FASE1.md) y
[`RESULTADOS-MODELOS-PEQUEÑOS.md`](RESULTADOS-MODELOS-PEQUEÑOS.md).

Este documento contiene **hipótesis y trabajo pendiente**, no resultados. Su
objetivo es aumentar la validez estadística y la validez externa del benchmark
sin sumar modelos sin un motivo experimental.

## Preguntas abiertas

1. ¿La ventaja observada de `granite4.1:8b` sobre `qwen3.5:9b` es estable o
   depende de dos repeticiones?
2. ¿Qué modelos siguen siendo utilizables sin GPU dedicada y con 16 GB de RAM?
3. ¿La ventaja de velocidad en RTX 3090 se conserva en CPU?
4. ¿Cuánto cuestan el razonamiento explícito y los loops de herramientas en
   tokens, tiempo y memoria?
5. ¿Los fallos de `phi4-mini` son del modelo, de la plantilla de chat o de la
   integración con Ollama?
6. ¿Faltan familias arquitectónicas relevantes en la comparación?

## Reglas comunes

- Mantener los fixtures congelados de `evals/fixtures/`.
- Usar la suite de 35 casos sin modificarla durante una comparación.
- Fijar `num_ctx=8192`, `temperature=0` y `keep_alive=30m`.
- Registrar modelo, tag/digest, quant, versión de Ollama y commit del proyecto.
- Registrar fecha y zona horaria; hasta tener reloj fijo, anotar esta
  limitación.
- Ejecutar siempre en dry-run y verificar que no haya `escrito: true`.
- Separar corrida fría de corridas calientes.
- No comparar filas con distinto número de casos como si fueran equivalentes.
- Publicar también resultados negativos y excepciones por caso.

## Métricas mínimas

### Calidad

- `ok_reps / reps` por caso.
- `pass_rate` por caso.
- Casos estables (`5/5` o `0/5`) e intermitentes (`1/5` a `4/5`).
- Resultado por categoría: `basico`, `tool_calling`, `estado`, `adversarial`.
- Herramientas, argumentos, llamadas repetidas, minefields y escrituras.

`pass^k` seguirá disponible, pero no será la única medida: al aumentar `k`,
exigir que todas las repeticiones pasen vuelve el score más estricto por
definición.

### Rendimiento

- Tiempo de carga del modelo.
- TTFT (tiempo al primer token), si el modo de ejecución lo permite.
- Tokens de prompt y de salida.
- Tokens/s de prompt y generación.
- Tiempo total y mediana/p95 por caso.
- RAM/VRAM residente y pico.
- CPU, núcleos/hilos, frecuencia, RAM, swap y backend.
- Consumo energético cuando haya una medición reproducible.

La métrica `latencia_caliente_promedio_s` actual es **segundos por caso**, no
segundos por token.

---

## E0 — Instrumentación del runner

**Prioridad:** crítica  
**Estado:** pendiente  
**Dependencias:** ninguna

### Hipótesis

El tiempo de pared no alcanza para explicar diferencias entre modelos ni para
comparar GPU con CPU. Separar carga, evaluación del prompt y generación
permitirá atribuir correctamente la latencia.

### Trabajo

- Conservar en `AgentResult` las métricas que devuelve Ollama:
  `load_duration`, `prompt_eval_count`, `prompt_eval_duration`, `eval_count` y
  `eval_duration`.
- Agregarlas a cada repetición y al `summary.json`.
- Calcular tokens/s, mediana y p95 sin romper summaries históricos.
- Registrar memoria y descripción del hardware en metadatos.
- Añadir soporte explícito para `think=false` / `think=true` como parámetro
  superior de `client.chat` (no dentro de `options`).

### Criterio de cierre

Una corrida debe permitir reconstruir calidad, tiempo de carga, tokens/s y
hardware sin consultar el log de terminal.

---

## E1 — Variancia de los dos finalistas

**Prioridad:** crítica  
**Estado:** pendiente  
**Modelos:** `granite4.1:8b`, `qwen3.5:9b`  
**Suite:** 35 casos, `reps=5`

### Hipótesis

La diferencia observada de 34/35 frente a 33/35 puede ser ruido. La ventaja de
latencia de Granite en RTX 3090 debería ser más estable que la diferencia de
calidad.

### Protocolo

```bash
uv run python evals/run.py --model granite4.1:8b --reps 5
uv run python evals/run.py --model qwen3.5:9b --reps 5
uv run python evals/comparar.py
```

Analizar especialmente los casos `5`, `15`, `30`, `41` y `43`, sin descartar
fallos nuevos.

### Reporte

- `ok_reps/5` por caso, no solo pass^5.
- Casos sistemáticos e intermitentes.
- Score promedio por repetición.
- Mediana/p95 de latencia y tokens/s.
- Fallos XML o de tool calling por modelo.

### Criterio para reconsiderar el default

Granite debe mantener una calidad al menos equivalente, no introducir fallos
de escritura/adversariales y conservar una ventaja sustancial de latencia. Un
caso aislado de diferencia no basta.

---

## E2 — CPU-only en hardware objetivo

**Prioridad:** crítica para cualquier afirmación sobre hardware limitado  
**Estado:** bloqueado hasta definir la máquina objetivo  
**Modelos:** top 4 actuales

- `granite4.1:8b`
- `qwen3.5:9b`
- `qwen3.5:4b`
- `granite4.1:3b`

### Hipótesis

El ranking de calidad debería variar poco con la misma quant y backend, pero el
ranking de latencia puede cambiar por arquitectura, ancho de banda de memoria
y número de parámetros activos.

### Hardware mínimo a documentar

- Modelo exacto de CPU y cantidad de núcleos/hilos.
- RAM total, velocidad/canales si se conoce y uso de swap.
- Sistema operativo, versión de Ollama y quant.
- Configuración de threads y confirmación de que no hubo offload a GPU.

Una máquina con 16 GB es el primer perfil objetivo. Si la afirmación abarca
“hardware accesible”, conviene sumar después un segundo perfil más viejo o con
8 GB, limitado a los modelos que realmente entren sin swap destructivo.

### Protocolo

Primero ejecutar un smoke CPU de 12 casos. Solo los modelos con memoria y
latencia utilizables pasan a la suite completa. Forzar CPU con la opción
soportada por la versión instalada de Ollama y verificar el resultado en
`ollama ps`; no asumir que desactivar una variable produjo CPU-only.

### Criterio de éxito

Definir antes de correr qué significa “interactivo” para el proyecto (por
ejemplo, mediana y p95 máximos por turno). Reportar los modelos que no entran o
dependen de swap como **no viables en ese perfil**, no como fallos de calidad.

### Interpretación

La RTX 3090 queda como techo local de rendimiento. Ninguna ventaja medida allí
se extrapolará a CPU hasta completar este experimento.

---

## E3 — Cobertura arquitectónica

**Prioridad:** media  
**Estado:** pendiente

### E3.1 — `ministral-3:8b`

Ejecutar primero el mismo smoke de 12 casos:

```bash
uv run python evals/run.py --model ministral-3:8b \
  --ids 1,4,13,18,21,22,23,24,30,32,40,43 --reps 1
```

Solo pasa a 35 casos si queda competitivo según el criterio de ranking ya
usado. No asumir que el resultado de Ministral 3B predice el del 8B.

### E3.2 — `lfm2.5:8b`

Su smoke de 9/12 no justifica reabrir el top 4, pero una suite completa puede
servir como estudio arquitectónico de un MoE edge con pocos parámetros
activos. Debe etiquetarse como corrida exploratoria, no como finalista.

### Comparación correcta

- Granite y Ministral: transformers densos.
- Qwen 3.5 9B/4B: modelos densos híbridos Gated DeltaNet + attention.
- LFM 2.5 8B: MoE híbrido con convoluciones cortas + attention.

No describir Qwen 3.5 9B/4B como MoE.

---

## E4 — Ablación de thinking en Qwen

**Prioridad:** media  
**Estado:** bloqueado por E0  
**Modelo:** `qwen3.5:9b`

### Hipótesis

Thinking explícito puede mejorar fechas, selección de herramientas o
multi-turno, pero también aumentar tokens, latencia, loops y exposición a
errores de plantilla.

### Condición previa

La corrida histórica no fijó `think` explícitamente. Antes de llamarla
“thinking off”, crear un baseline reproducible con `think=false`.

### Comparación

- `think=false`
- `think=true`

Mantener todo lo demás idéntico. Medir calidad, tokens de razonamiento,
latencia, tool calls, repeticiones y errores XML. Priorizar casos focales y
después ejecutar la suite completa si aparece una diferencia.

### Criterio de éxito

Thinking solo se recomienda si mejora casos agentic de forma repetible y el
costo adicional es compatible con el hardware objetivo.

---

## E5 — Diagnóstico de `phi4-mini`

**Prioridad:** baja/media  
**Estado:** pendiente

### Pregunta

¿El JSON de tools emitido como texto proviene del modelo, del chat template,
del renderer de Ollama o de la integración del agente?

### Secuencia

1. Probar una conversación mínima con una sola herramienta.
2. Verificar la plantilla oficial y el renderer usado por Ollama.
3. Inspeccionar la respuesta cruda antes de que llegue al bucle.
4. Comparar con otro runtime compatible usando el mismo modelo/quant.
5. Probar un adaptador de formato solo si el fallo está bien localizado.
6. Considerar fine-tuning únicamente como proyecto separado.

### Criterio de éxito

El modelo debe producir una tool call estructurada real, no JSON visible en
`content`, y pasar nuevamente el smoke antes de cualquier suite completa.

Un LoRA “rápido” no cuenta como corrección sin dataset de entrenamiento,
holdout separado y control de contaminación del benchmark.

---

## Fuera de alcance por ahora

- Casos multimodales: ampliarían el producto y el benchmark al mismo tiempo.
- Suite completa de FunctionGemma: 2/12 ya lo descarta como cerebro general.
- Más modelos por debajo de 3B sin una hipótesis nueva.
- Fine-tuning general.
- Cambiar el default antes de E1.

## Orden recomendado

```text
E0 instrumentación
  ├── E1 variancia top 2
  ├── E2 CPU-only
  └── E4 thinking

E3 cobertura arquitectónica
E5 diagnóstico Phi
```

## Entregables

Cada experimento completado debe producir:

1. `summary.json` reproducible.
2. Una sección o reporte con hardware, protocolo y limitaciones.
3. Tabla de calidad por caso/categoría.
4. Tabla de rendimiento y memoria.
5. Decisión explícita: confirma, debilita o refuta la hipótesis.
6. Enlace desde este documento al resultado.
