"""Tests offline del bucle agentic con cliente Ollama falso."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import ollama
import pytest

from abitacora.agent import Agent
from abitacora.config import Settings, use_demo_fixtures


def _msg(content: str = "", tool_calls: list[Any] | None = None) -> SimpleNamespace:
    return SimpleNamespace(content=content, tool_calls=tool_calls or [])


def _tool_call(name: str, arguments: Any) -> SimpleNamespace:
    return SimpleNamespace(function=SimpleNamespace(name=name, arguments=arguments))


def _response(content: str = "", tool_calls: list[Any] | None = None) -> SimpleNamespace:
    return SimpleNamespace(message=_msg(content, tool_calls))


class ScriptedClient:
    """Cliente que consume respuestas predefinidas; puede lanzar errores."""

    def __init__(self, script: list[Any]):
        self.script = list(script)
        self.calls = 0
        self.kwargs_log: list[dict[str, Any]] = []

    def chat(self, **kwargs: Any) -> Any:
        self.calls += 1
        self.kwargs_log.append(kwargs)
        if not self.script:
            raise AssertionError("ScriptedClient: no quedan respuestas")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def _demo_agent(client: Any, **settings_kw: Any) -> Agent:
    settings = use_demo_fixtures(Settings())
    for k, v in settings_kw.items():
        setattr(settings, k, v)
    return Agent(settings, client=client)


def test_respuesta_sin_tools():
    client = ScriptedClient([_response("Soy abitacora.")])
    agent = _demo_agent(client)
    result = agent.run("¿Qué sos?", verbose=False)
    assert result.answer == "Soy abitacora."
    assert result.tool_calls == []
    assert result.steps == 1


def test_una_tool_y_reinyeccion():
    client = ScriptedClient(
        [
            _response(
                tool_calls=[_tool_call("listar_tareas", {"contexto": "casa"})]
            ),
            _response("Hay dos tareas en @casa."),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("¿Qué hay en @casa?", verbose=False)

    assert result.answer.startswith("Hay dos")
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "listar_tareas"
    assert result.tool_calls[0].result["total"] == 2

    observaciones = [
        m for m in result.messages if isinstance(m, dict) and m.get("role") == "tool"
    ]
    assert len(observaciones) == 1
    assert '"total": 2' in observaciones[0]["content"]


def test_multiples_tools_en_un_paso():
    client = ScriptedClient(
        [
            _response(
                tool_calls=[
                    _tool_call("listar_tareas", {"contexto": "casa"}),
                    _tool_call("listar_tareas", {"contexto": "compu"}),
                ]
            ),
            _response("Listo."),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("casa y compu", verbose=False)
    assert len(result.tool_calls) == 2
    assert result.tool_calls[0].result["total"] == 2
    assert result.tool_calls[1].result["total"] == 3


def test_herramienta_desconocida():
    client = ScriptedClient(
        [
            _response(tool_calls=[_tool_call("listar_tasks", {})]),
            _response("No pude."),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("x", verbose=False)
    assert result.tool_calls[0].result == {
        "error": "herramienta desconocida: listar_tasks"
    }


def test_args_json_string_invalido():
    client = ScriptedClient(
        [
            _response(tool_calls=[_tool_call("listar_tareas", "{no-json")]),
            _response("ok"),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("x", verbose=False)
    # JSON inválido → args {} → lista completa del demo
    assert result.tool_calls[0].arguments == {}
    assert result.tool_calls[0].result["total"] >= 1


def test_excepcion_handler_como_observacion():
    client = ScriptedClient(
        [
            _response(tool_calls=[_tool_call("listar_tareas", {"contexto": "casa"})]),
            _response("falló"),
        ]
    )
    agent = _demo_agent(client)

    def boom(**_kwargs: Any) -> dict:
        raise RuntimeError("disco roto")

    agent.handlers["listar_tareas"] = boom
    result = agent.run("x", verbose=False)
    assert result.tool_calls[0].result == {"error": "disco roto"}


def test_cache_lecturas():
    client = ScriptedClient(
        [
            _response(
                tool_calls=[
                    _tool_call("listar_tareas", {"contexto": "casa"}),
                    _tool_call("listar_tareas", {"contexto": "casa"}),
                ]
            ),
            _response("cacheado"),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("x", verbose=False)
    assert len(result.tool_calls) == 2
    assert result.tool_calls[0].from_cache is False
    assert result.tool_calls[1].from_cache is True
    assert result.cache_hits == 1


def test_tope_max_steps():
    forever = _response(
        tool_calls=[_tool_call("listar_tareas", {"contexto": "casa"})]
    )
    client = ScriptedClient([forever] * 5)
    agent = _demo_agent(client, max_steps=3)
    result = agent.run("loop", verbose=False)
    assert result.steps == 3
    assert "tope de pasos" in result.answer.lower()
    assert len(result.tool_calls) == 3


def test_fallback_sin_tools_tras_error():
    client = ScriptedClient(
        [
            _response(
                tool_calls=[_tool_call("listar_tareas", {"contexto": "casa"})]
            ),
            ollama.ResponseError("xml parse", status_code=500),
            ollama.ResponseError("xml parse", status_code=500),
            _response("Respuesta con datos ya observados."),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("x", verbose=False)
    assert result.used_plain_fallback is True
    assert "observados" in result.answer.lower() or "datos" in result.answer.lower()
    # Tras 2 fallos con tools, el 4º script item es chat sin tools
    assert any(not kw.get("tools") for kw in client.kwargs_log[1:])


def test_error_inferencia_sin_observaciones():
    client = ScriptedClient(
        [
            ollama.ResponseError("down", status_code=500),
            ollama.ResponseError("down", status_code=500),
        ]
    )
    agent = _demo_agent(client)
    result = agent.run("hola", verbose=False)
    assert result.answer.startswith("[error de inferencia]")
    assert result.tool_calls == []
