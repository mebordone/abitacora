"""Llamadas a Ollama (chat y stream) desacopladas del bucle del agente."""

from __future__ import annotations

from typing import Any, Callable

import ollama

from abitacora.config import Settings
from abitacora.models import AgentError
from abitacora.schemas import TOOL_SCHEMAS

StreamFn = Callable[[str], None]


def chat(
    client: Any,
    settings: Settings,
    messages: list[Any],
    verbose: bool,
    *,
    use_tools: bool = True,
    stream_tokens: bool = False,
    on_token: StreamFn | None = None,
) -> Any:
    """Una llamada a Ollama, con un reintento si ``use_tools``.

    Cuando el modelo emite una tool call malformada, Ollama falla al
    parsearla y responde 500. Con ``qwen3.5:9b`` esto pasa en turnos
    multi-turno; no se puede evitar desde acá, solo reintentar y, si hay
    observaciones previas, degradar a un chat sin tools.

    Args:
        client: Objeto con ``.chat(**kwargs)`` (Ollama o fake de tests).
        settings: Modelo, temperatura, contexto, keep_alive.
        messages: Historial a enviar.
        verbose: Si True, imprime aviso en el primer reintento.
        use_tools: Si False, no adjunta TOOL_SCHEMAS (fallback).
        stream_tokens: Si True y hay ``on_token``, usa stream.
        on_token: Callback por token de la respuesta final.

    Returns:
        Respuesta tipo Ollama (con ``.message``).

    Raises:
        AgentError: Si fallan todos los intentos.
    """
    kwargs: dict[str, Any] = {
        "model": settings.model,
        "messages": messages,
        "options": {
            "temperature": settings.temperature,
            "num_ctx": settings.num_ctx,
        },
        "keep_alive": settings.keep_alive,
    }
    if use_tools:
        kwargs["tools"] = TOOL_SCHEMAS

    intentos = (1, 2) if use_tools else (1,)
    ultimo: Exception | None = None
    for intento in intentos:
        try:
            if stream_tokens and on_token is not None:
                return chat_stream(client, kwargs, on_token)
            return client.chat(**kwargs)
        except ollama.ResponseError as exc:
            ultimo = exc
            if verbose and intento == 1 and use_tools:
                print(f"⚠ Ollama falló ({exc}); reintentando")
    raise AgentError(str(ultimo))


def chat_stream(
    client: Any,
    kwargs: dict[str, Any],
    on_token: StreamFn,
) -> Any:
    """Acumula un stream de Ollama en un objeto response-like.

    Emite tokens en vivo. Si aparecen tool calls, deja de emitir: ese
    contenido no era la respuesta final al usuario.

    Args:
        client: Cliente Ollama (o compatible).
        kwargs: Argumentos de ``client.chat`` (sin ``stream``).
        on_token: Callback por fragmento de texto.

    Returns:
        Último chunk del stream, con ``message.content`` acumulado.

    Raises:
        AgentError: Si el stream viene vacío.
    """
    chunks: list[Any] = []
    content_parts: list[str] = []
    tool_calls: list[Any] = []
    emitting = True
    for chunk in client.chat(**kwargs, stream=True):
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
            if emitting:
                on_token(piece)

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
