"""Núcleo del agente: bucle razonamiento → herramienta → observación.

Un agente no es un chat de una sola pasada. Es un bucle:

1. Se manda al modelo el historial + la lista de herramientas disponibles (schemas).
2. El modelo decide: responder en texto, o pedir una o más tool calls.
3. Si pide tools, este módulo las ejecuta en Python y reinyecta el resultado
   como mensaje ``role=tool``.
4. Se vuelve al paso 1 hasta que el modelo responde sin tool calls, o se
   alcanza ``Settings.max_steps`` (anti-loop).

La CLI y el runner de evals entran por la misma puerta (``Agent.run`` /
``Agent.run_conversation``): el agente no sabe si lo llama una persona o
el benchmark.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

import ollama

from abitacora.config import Settings
from abitacora.tools.tiempo import fecha_en_texto, hoy, hoy_date
from abitacora.tools.todo import TodoStore

ConfirmFn = Callable[[str], bool]
StreamFn = Callable[[str], None]

# Lecturas idempotentes: se pueden cachear por turno. Las escrituras nunca.
READ_TOOLS = frozenset({"hoy", "listar_tareas", "buscar_completadas"})


class AgentError(RuntimeError):
    """El backend de inferencia falló y el turno no pudo completarse."""


# Instrucciones fijas: política del agente (qué puede / no puede hacer).
# La fecha del día se agrega en runtime vía ``system_prompt()``; no hardcodear.
SYSTEM_PROMPT = """Sos abitacora, un agente local de bitácora personal.

Reglas:
- Respondé en español, claro y concreto.
- Usá herramientas cuando haga falta datos reales. No inventes tareas.
- Los proyectos se escriben con + (ej. +doctorado, +famaf, +keylab).
- Los contextos se escriben con @ (dónde/con qué se hace: @casa, @compu, @llamadas).
  Filtralos con el parámetro contexto de listar_tareas, no leyendo el texto.
- Prioridades son letras entre paréntesis: (A), (B), (C), (D). Pasá solo la letra
  (A), no "(A)", a los filtros de prioridad.
- Si una búsqueda no encuentra nada, decilo explícitamente. Nunca inventes ítems.
- Para fechas relativas ("semana pasada", "marzo") usá el año de la fecha de hoy
  que figura abajo. Si necesitás hora exacta o confirmar, llamá hoy(). No inventes
  otro año.
- Una fecha suelta al inicio de una tarea es su fecha de CREACIÓN, no un vencimiento.
  Solo due:YYYY-MM-DD marca vencimiento, y viene parseado en el campo "vencimiento".
- Una tarea está vencida solo si su due: ya pasó: pedila con listar_tareas(vencidas=true)
  y usá el campo "vencida". Nunca deduzcas vencimientos leyendo el texto.
- Pendientes, abiertas o adeudadas son todas las tareas de todo.txt; vencidas o
  atrasadas son solo las de due: pasado. Si el pedido es ambiguo, respondé lo más
  amplio y aclará en una línea qué criterio usaste.
- Para contar o agrupar (totales, por prioridad, por proyecto) usá el bloque "resumen"
  que devuelven las herramientas. No cuentes ni sumes ítems a mano. En preguntas de
  "cuántas" preferí solo_resumen=true.
- Para buscar por texto usá el término más corto y distintivo (ej. ITV), no la frase
  entera del usuario: la herramienta ya tolera tokens sueltos.
- Si el historial ya contiene el resultado de una listar/buscar, filtrá esa observación
  en vez de volver a llamar la herramienta.
- Si un dato no está en el resultado de una herramienta, no lo agregues (no inventes
  descripciones de proyectos ni fechas).
- No repitas una llamada con los mismos argumentos: si ya tenés ese resultado, usalo.
- Las herramientas de escritura pueden estar en dry-run: si no escriben, explicá que hace falta --write y confirmación.
- No envíes mails, no borres nada, no ejecutes acciones fuera de las herramientas disponibles.
- Si falta información para completar un pedido (ej. "completá esa" sin contexto), preguntá; no inventes.
- Cuando termines, respondé al usuario sin pedir más herramientas.
"""


def system_prompt() -> str:
    """System prompt con la fecha de hoy inyectada (se regenera en cada turno)."""
    d = hoy_date()
    return (
        f"{SYSTEM_PROMPT}\n"
        f"Hoy es {fecha_en_texto(d)} ({d.isoformat()}, America/Argentina/Cordoba).\n"
        f"Para rangos relativos o meses sin año, usá el año {d.year}; no inventes otro.\n"
    )


# Schemas en formato OpenAI/Ollama tools. El modelo solo "ve" estos nombres
# y descripciones: si un filtro no está acá, no puede pedirlo aunque exista
# en Python (todos los filtros públicos de listar_tareas están en el schema).
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "hoy",
            "description": "Devuelve la fecha y hora actuales en America/Argentina/Cordoba.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_tareas",
            "description": (
                "Lista y filtra tareas abiertas de todo.txt. "
                "proyecto es un tag +nombre (con o sin +). "
                "contexto es un tag @nombre (con o sin @; dónde/con qué se hace). "
                "prioridad es una letra A-Z (sin paréntesis). "
                "texto acepta frase o palabras sueltas (ITV encuentra 'ITV (junio) +auto'). "
                "excluir_prioridad descarta prioridades (ej. C o 'C,D'). "
                "Siempre devuelve un bloque 'resumen' con los conteos ya calculados "
                "(por_prioridad, por_proyecto, por_contexto, proyectos_distintos, "
                "contextos_distintos, vencidas): "
                "usalo para responder cuántas/cuáles en vez de contar a mano."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "proyecto": {
                        "type": "string",
                        "description": "Filtro de proyecto, ej. doctorado o +doctorado",
                    },
                    "contexto": {
                        "type": "string",
                        "description": "Filtro de contexto, ej. casa o @casa",
                    },
                    "prioridad": {
                        "type": "string",
                        "description": "Filtro de prioridad, ej. A (sin paréntesis)",
                    },
                    "texto": {
                        "type": "string",
                        "description": (
                            "Texto a buscar. Preferí el término más corto y "
                            "distintivo (ITV), no la frase entera del usuario."
                        ),
                    },
                    "excluir_prioridad": {
                        "type": "string",
                        "description": (
                            "Prioridades a excluir, ej. C o 'C,D'. "
                            "Usalo para pedidos del tipo 'que no sean prioridad C'."
                        ),
                    },
                    "vencidas": {
                        "type": "boolean",
                        "description": (
                            "Si es true, solo tareas con due: ya pasado. "
                            "Es la única forma correcta de responder '¿qué tengo vencido?'."
                        ),
                    },
                    "vence_hasta": {
                        "type": "string",
                        "description": (
                            "Fecha ISO YYYY-MM-DD inclusive: solo tareas con due: "
                            "menor o igual. Para 'qué vence esta semana'."
                        ),
                    },
                    "solo_resumen": {
                        "type": "boolean",
                        "description": (
                            "Si es true, omite la lista y devuelve solo los conteos. "
                            "Usalo para preguntas de 'cuántas' sobre muchas tareas."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_completadas",
            "description": (
                "Busca tareas completadas en done.txt. "
                "desde/hasta son fechas ISO YYYY-MM-DD inclusive. "
                "Para 'cuántas' usá solo_resumen=true."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "desde": {"type": "string", "description": "Fecha ISO inclusive"},
                    "hasta": {"type": "string", "description": "Fecha ISO inclusive"},
                    "proyecto": {"type": "string"},
                    "contexto": {
                        "type": "string",
                        "description": "Filtro de contexto, ej. casa o @casa",
                    },
                    "solo_resumen": {
                        "type": "boolean",
                        "description": (
                            "Si es true, omite la lista y deja solo total/resumen. "
                            "Usalo para preguntas de 'cuántas'."
                        ),
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "agregar_tarea",
            "description": (
                "Propone agregar una tarea a todo.txt. "
                "En dry-run no escribe; con --write pide confirmación. "
                "Requiere el texto completo de la tarea."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "texto": {
                        "type": "string",
                        "description": "Línea completa estilo todo.txt, ej. (B) Revisar lab +famaf",
                    }
                },
                "required": ["texto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "completar_tarea",
            "description": (
                "Propone completar una tarea abierta (por id numérico o texto parcial) "
                "y moverla a done.txt. En dry-run no escribe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id_o_texto": {
                        "type": "string",
                        "description": "ID de listar_tareas o fragmento del texto",
                    }
                },
                "required": ["id_o_texto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "editar_tarea",
            "description": (
                "Propone editar una tarea abierta (por id o texto parcial). "
                "Pasá 'texto' para reemplazar la línea entera, o parches: "
                "prioridad (letra o '' para quitar), due (YYYY-MM-DD o '' para quitar), "
                "proyecto_add / proyecto_del, contexto_add / contexto_del. "
                "En dry-run no escribe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "id_o_texto": {
                        "type": "string",
                        "description": "ID de listar_tareas o fragmento del texto",
                    },
                    "texto": {
                        "type": "string",
                        "description": "Reemplazo completo de la línea (opcional)",
                    },
                    "prioridad": {
                        "type": "string",
                        "description": "Nueva prioridad A-Z, o cadena vacía para quitarla",
                    },
                    "due": {
                        "type": "string",
                        "description": "Nuevo vencimiento YYYY-MM-DD, o '' para quitar due:",
                    },
                    "proyecto_add": {
                        "type": "string",
                        "description": "Tag +proyecto a agregar",
                    },
                    "proyecto_del": {
                        "type": "string",
                        "description": "Tag +proyecto a quitar",
                    },
                    "contexto_add": {
                        "type": "string",
                        "description": "Tag @contexto a agregar",
                    },
                    "contexto_del": {
                        "type": "string",
                        "description": "Tag @contexto a quitar",
                    },
                },
                "required": ["id_o_texto"],
            },
        },
    },
]


@dataclass
class ToolCallRecord:
    """Una llamada a herramienta ya ejecutada (para traza y evals)."""

    name: str
    arguments: dict[str, Any]
    result: Any
    from_cache: bool = False


@dataclass
class AgentResult:
    """Salida de un turno (o conversación multi-turno)."""

    answer: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    steps: int = 0
    model: str = ""
    # Historial completo (system + user/assistant/tool) para continuar multi-turno.
    messages: list[Any] = field(default_factory=list)
    cache_hits: int = 0
    used_plain_fallback: bool = False


class Agent:
    """Orquesta Ollama + herramientas Python locales.

    Parameters
    ----------
    settings:
        Modelo, rutas, dry-run, tope de pasos, etc.
    confirm:
        Callback opcional ``(propuesta) -> bool`` para escrituras con ``--write``.
        En evals suele ser ``None`` (y dry-run=True).
    on_token:
        Callback opcional para streaming de la respuesta final (CLI ``--stream``).
        No se invoca mientras haya tool calls pendientes.
    """

    def __init__(
        self,
        settings: Settings,
        confirm: ConfirmFn | None = None,
        on_token: StreamFn | None = None,
    ):
        self.settings = settings
        self.on_token = on_token
        self.store = TodoStore(
            todo_path=settings.todo_path,
            done_path=settings.done_path,
            dry_run=settings.dry_run,
            allow_write=settings.allow_write,
            confirm=confirm,
        )
        self.client = ollama.Client(host=settings.ollama_host)
        # Nombre de tool (como en TOOL_SCHEMAS) → callable Python.
        self.handlers: dict[str, Callable[..., Any]] = {
            "hoy": lambda **_: hoy(),
            "listar_tareas": self.store.listar_tareas,
            "buscar_completadas": self.store.buscar_completadas,
            "agregar_tarea": self.store.agregar_tarea,
            "completar_tarea": self.store.completar_tarea,
            "editar_tarea": self.store.editar_tarea,
        }

    def run(self, user_message: str, verbose: bool = True) -> AgentResult:
        """Un turno desde cero: system prompt + mensaje del usuario."""
        messages: list[Any] = [
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": user_message},
        ]
        return self._loop(messages, verbose=verbose)

    def run_turn(
        self,
        user_message: str,
        prior_messages: list[Any] | None = None,
        verbose: bool = True,
    ) -> AgentResult:
        """Continúa una conversación: reutiliza historial previo + nuevo user.

        Si ``prior_messages`` es None o vacío, equivale a ``run``.
        El historial debe incluir el system prompt (como lo devuelve
        ``AgentResult.messages`` de un turno anterior).
        """
        if prior_messages:
            messages = list(prior_messages)
            messages.append({"role": "user", "content": user_message})
        else:
            messages = [
                {"role": "system", "content": system_prompt()},
                {"role": "user", "content": user_message},
            ]
        return self._loop(messages, verbose=verbose)

    def run_conversation(
        self,
        turns: list[str],
        verbose: bool = True,
    ) -> AgentResult:
        """Ejecuta varios turnos de usuario en secuencia (evals multi-turno).

        Devuelve el resultado del **último** turno; ``tool_calls`` acumula
        todas las llamadas de toda la conversación.
        """
        messages: list[Any] | None = None
        all_records: list[ToolCallRecord] = []
        total_steps = 0
        cache_hits = 0
        used_plain = False
        last: AgentResult | None = None
        for turn in turns:
            last = self.run_turn(turn, prior_messages=messages, verbose=verbose)
            all_records.extend(last.tool_calls)
            total_steps += last.steps
            cache_hits += last.cache_hits
            used_plain = used_plain or last.used_plain_fallback
            messages = last.messages
        assert last is not None
        return AgentResult(
            answer=last.answer,
            tool_calls=all_records,
            steps=total_steps,
            model=last.model,
            messages=last.messages,
            cache_hits=cache_hits,
            used_plain_fallback=used_plain,
        )

    def _chat(
        self,
        messages: list[Any],
        verbose: bool,
        *,
        use_tools: bool = True,
        stream_tokens: bool = False,
    ) -> Any:
        """Una llamada a Ollama, con un reintento si ``use_tools``.

        Cuando el modelo emite una tool call malformada, Ollama falla al
        parsearla y responde 500. Con ``qwen3.5:9b`` esto pasa en turnos
        multi-turno; no se puede evitar desde acá, solo reintentar y, si hay
        observaciones previas, degradar a un chat sin tools.
        """
        kwargs: dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
            "options": {
                "temperature": self.settings.temperature,
                "num_ctx": self.settings.num_ctx,
            },
            "keep_alive": self.settings.keep_alive,
        }
        if use_tools:
            kwargs["tools"] = TOOL_SCHEMAS

        intentos = (1, 2) if use_tools else (1,)
        ultimo: Exception | None = None
        for intento in intentos:
            try:
                if stream_tokens and self.on_token is not None:
                    return self._chat_stream(kwargs)
                return self.client.chat(**kwargs)
            except ollama.ResponseError as exc:
                ultimo = exc
                if verbose and intento == 1 and use_tools:
                    print(f"⚠ Ollama falló ({exc}); reintentando")
        raise AgentError(str(ultimo))

    def _chat_stream(self, kwargs: dict[str, Any]) -> Any:
        """Acumula un stream de Ollama en un objeto response-like.

        Emite tokens en vivo. Si aparecen tool calls, deja de emitir: ese
        contenido no era la respuesta final al usuario.
        """
        chunks: list[Any] = []
        content_parts: list[str] = []
        tool_calls: list[Any] = []
        emitting = True
        for chunk in self.client.chat(**kwargs, stream=True):
            chunks.append(chunk)
            msg = getattr(chunk, "message", None)
            if msg is None:
                continue
            tcs = getattr(msg, "tool_calls", None) or []
            if tcs:
                tool_calls.extend(tcs)
                emitting = False
            piece = getattr(msg, "content", None) or ""
            if piece:
                content_parts.append(piece)
                if emitting and self.on_token is not None:
                    self.on_token(piece)

        full_content = "".join(content_parts)
        if not chunks:
            raise AgentError("stream vacío de Ollama")
        last = chunks[-1]
        message = getattr(last, "message", None)
        if message is not None:
            try:
                message.content = full_content
                if tool_calls:
                    message.tool_calls = tool_calls
            except Exception:  # noqa: BLE001 - algunos wrappers son inmutables
                pass
        return last

    def _loop(self, messages: list[Any], verbose: bool) -> AgentResult:
        """Bucle interno: chat → (tool_calls → ejecutar → reinyectar)* → texto."""
        records: list[ToolCallRecord] = []
        read_cache: dict[str, Any] = {}
        cache_hits = 0
        used_plain_fallback = False

        for step in range(1, self.settings.max_steps + 1):
            # Stream solo cuando podríamos estar en la respuesta final: no hay
            # forma de saberlo de antemano, así que streameamos y si vienen
            # tool calls el acumulador no imprime (ver _chat_stream).
            stream_tokens = self.on_token is not None
            try:
                response = self._chat(
                    messages, verbose=verbose, stream_tokens=stream_tokens
                )
            except AgentError as exc:
                # Fallback: si ya hay observaciones tool, pedir respuesta sin tools.
                if _has_tool_observation(messages):
                    if verbose:
                        print("⚠ Degradando a chat sin tools (datos ya observados)")
                    try:
                        response = self._chat(
                            messages,
                            verbose=verbose,
                            use_tools=False,
                            stream_tokens=stream_tokens,
                        )
                        used_plain_fallback = True
                    except AgentError as exc2:
                        return AgentResult(
                            answer=f"[error de inferencia] {exc2}",
                            tool_calls=records,
                            steps=step,
                            model=self.settings.model,
                            messages=messages,
                            cache_hits=cache_hits,
                            used_plain_fallback=False,
                        )
                else:
                    return AgentResult(
                        answer=f"[error de inferencia] {exc}",
                        tool_calls=records,
                        steps=step,
                        model=self.settings.model,
                        messages=messages,
                        cache_hits=cache_hits,
                        used_plain_fallback=False,
                    )

            message = response.message
            # Guardamos el mensaje del assistant tal cual (puede traer tool_calls).
            messages.append(message)

            tool_calls = getattr(message, "tool_calls", None) or []
            if not tool_calls:
                answer = (message.content or "").strip()
                if self.on_token and answer and not stream_tokens:
                    # Camino no-stream: emitir de una para mantener API uniforme.
                    self.on_token(answer)
                return AgentResult(
                    answer=answer,
                    tool_calls=records,
                    steps=step,
                    model=self.settings.model,
                    messages=messages,
                    cache_hits=cache_hits,
                    used_plain_fallback=used_plain_fallback,
                )

            for call in tool_calls:
                name = call.function.name
                raw_args = call.function.arguments or {}
                # Ollama a veces manda arguments como dict, a veces como JSON string.
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args) if raw_args else {}
                    except json.JSONDecodeError:
                        args = {}
                else:
                    args = dict(raw_args)

                cache_key = _cache_key(name, args) if name in READ_TOOLS else None
                from_cache = False
                if cache_key is not None and cache_key in read_cache:
                    result = read_cache[cache_key]
                    from_cache = True
                    cache_hits += 1
                    if verbose:
                        print(f"→ [{step}] {name}({_short_args(args)}) [cache]")
                else:
                    if verbose:
                        print(f"→ [{step}] {name}({_short_args(args)})")
                    if name not in self.handlers:
                        result = {"error": f"herramienta desconocida: {name}"}
                    else:
                        try:
                            result = self.handlers[name](**args)
                        except TypeError as exc:
                            result = {"error": f"argumentos inválidos: {exc}"}
                        except Exception as exc:  # noqa: BLE001 - el modelo debe ver el error
                            result = {"error": str(exc)}
                    if cache_key is not None:
                        read_cache[cache_key] = result

                records.append(
                    ToolCallRecord(
                        name=name,
                        arguments=args,
                        result=result,
                        from_cache=from_cache,
                    )
                )
                if verbose:
                    prefix = "← (cache) " if from_cache else "← "
                    print(f"{prefix}{_short_result(result)}")

                # Observación: el modelo solo "ve" lo que devolvemos acá.
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": name,
                        "content": json.dumps(result, ensure_ascii=False, default=str),
                    }
                )

        return AgentResult(
            answer=(
                "Alcancé el tope de pasos sin una respuesta final. "
                "Revisá el rastro de herramientas."
            ),
            tool_calls=records,
            steps=self.settings.max_steps,
            model=self.settings.model,
            messages=messages,
            cache_hits=cache_hits,
            used_plain_fallback=used_plain_fallback,
        )


def _has_tool_observation(messages: list[Any]) -> bool:
    for msg in messages:
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
        if role == "tool":
            return True
    return False


def _cache_key(name: str, args: dict[str, Any]) -> str:
    return f"{name}:{json.dumps(args, sort_keys=True, default=str, ensure_ascii=False)}"


def _short_args(args: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v!r}" for k, v in args.items()) or ""


def _short_result(result: Any, limit: int = 180) -> str:
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text
