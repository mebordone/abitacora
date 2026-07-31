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
from typing import Any, Callable

import ollama

from abitacora.config import Settings
from abitacora.inference import chat as _chat_call
from abitacora.models import AgentError, AgentResult, ToolCallRecord
from abitacora.prompts import SYSTEM_PROMPT, system_prompt
from abitacora.schemas import TOOL_SCHEMAS
from abitacora.tools.tiempo import hoy
from abitacora.tools.todo import TodoStore

# Reexports para imports existentes (evals, tests, docs).
__all__ = [
    "Agent",
    "AgentError",
    "AgentResult",
    "SYSTEM_PROMPT",
    "TOOL_SCHEMAS",
    "ToolCallRecord",
    "system_prompt",
]

ConfirmFn = Callable[[str], bool]
StreamFn = Callable[[str], None]

# Lecturas idempotentes: se pueden cachear por turno. Las escrituras nunca.
READ_TOOLS = frozenset({"hoy", "listar_tareas", "buscar_completadas"})


class Agent:
    """Orquesta Ollama + herramientas Python locales.

    Args:
        settings: Modelo, rutas, dry-run, tope de pasos, etc.
        confirm: Callback ``(propuesta) -> bool`` para escrituras con ``--write``.
            En evals suele ser ``None`` (y dry-run=True).
        on_token: Callback para streaming de la respuesta final (CLI ``--stream``).
            No se invoca mientras haya tool calls pendientes.
        client: Cliente Ollama o fake con ``.chat(**kwargs)``. Si es ``None``,
            se crea ``ollama.Client(host=settings.ollama_host)``.
    """

    def __init__(
        self,
        settings: Settings,
        confirm: ConfirmFn | None = None,
        on_token: StreamFn | None = None,
        client: Any | None = None,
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
        self.client = client or ollama.Client(host=settings.ollama_host)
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
        """Un turno desde cero: system prompt + mensaje del usuario.
        Nota: Run crea un mensaje de cero y ejecuta el loop , no conserva el historial"""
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
        return _chat_call(
            self.client,
            self.settings,
            messages,
            verbose,
            use_tools=use_tools,
            stream_tokens=stream_tokens,
            on_token=self.on_token,
        )

    def _loop(self, messages: list[Any], verbose: bool) -> AgentResult:
        """Bucle interno: chat → (tool_calls → ejecutar → reinyectar)* → texto.

        Args:
            messages: Historial mutable (system/user/assistant/tool).
            verbose: Si True, imprime traza de tools en stdout.

        Returns:
            ``AgentResult`` con respuesta final, trayectoria y metadatos.

        Notes:
            - Lecturas idempotentes se cachean por turno (``READ_TOOLS``).
            - Errores de handler se reinyectan como ``{"error": ...}``.
            - Si Ollama falla y ya hay observaciones ``role=tool``, se degrada
              a chat sin tools (``used_plain_fallback``).
            - Al alcanzar ``max_steps`` se corta con mensaje de tope.
        """
        records: list[ToolCallRecord] = []
        read_cache: dict[str, Any] = {}
        cache_hits = 0
        used_plain_fallback = False

        for step in range(1, self.settings.max_steps + 1):
            # Stream solo cuando podríamos estar en la respuesta final: no hay
            # forma de saberlo de antemano, así que streameamos y si vienen
            # tool calls el acumulador no imprime (ver inference.chat_stream).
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
