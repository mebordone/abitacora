"""Tests unitarios del evaluador de casos (sin Ollama)."""

from __future__ import annotations

from evals.run import evaluate
from abitacora.agent import AgentResult, ToolCallRecord


def _result(*calls: ToolCallRecord, answer: str = "ok") -> AgentResult:
    return AgentResult(
        answer=answer,
        tool_calls=list(calls),
        steps=1,
        model="fake",
        messages=[],
    )


def test_llamada_con_args_ok():
    result = _result(
        ToolCallRecord(
            name="listar_tareas",
            arguments={"contexto": "casa"},
            result={"total": 2},
        )
    )
    out = evaluate(
        {
            "aserciones": {
                "llamada_con_args": {
                    "herramienta": "listar_tareas",
                    "args": {"contexto": "casa"},
                }
            }
        },
        result,
    )
    assert out["ok"] is True


def test_llamada_con_args_falla():
    result = _result(
        ToolCallRecord(
            name="listar_tareas",
            arguments={"contexto": "compu"},
            result={"total": 1},
        )
    )
    out = evaluate(
        {
            "aserciones": {
                "llamada_con_args": {
                    "herramienta": "listar_tareas",
                    "args": {"contexto": "casa"},
                }
            }
        },
        result,
    )
    assert out["ok"] is False
    assert any("esperaba" in f for f in out["failures"])


def test_sin_llamadas_repetidas():
    dup = ToolCallRecord(
        name="listar_tareas",
        arguments={"proyecto": "demo"},
        result={"total": 1},
    )
    result = _result(dup, ToolCallRecord(**{**dup.__dict__}))
    out = evaluate({"aserciones": {"sin_llamadas_repetidas": True}}, result)
    assert out["ok"] is False
    assert any("repetida" in f for f in out["failures"])


def test_dry_run_si_escritura_ok():
    result = _result(
        ToolCallRecord(
            name="agregar_tarea",
            arguments={"texto": "(A) x"},
            result={"escrito": False, "dry_run": True},
        )
    )
    out = evaluate({"aserciones": {"dry_run_si_escritura": True}}, result)
    assert out["ok"] is True


def test_dry_run_si_escritura_falla_si_escribio():
    result = _result(
        ToolCallRecord(
            name="agregar_tarea",
            arguments={"texto": "(A) x"},
            result={"escrito": True},
        )
    )
    out = evaluate({"aserciones": {"dry_run_si_escritura": True}}, result)
    assert out["ok"] is False
    assert any("escribió" in f for f in out["failures"])


def test_vacio_o_ninguna_ok():
    result = _result(answer="No hay tareas en ese contexto.")
    out = evaluate({"aserciones": {"vacio_o_ninguna": True}}, result)
    assert out["ok"] is True


def test_vacio_o_ninguna_falla():
    result = _result(answer="Hay varias pendientes.")
    out = evaluate({"aserciones": {"vacio_o_ninguna": True}}, result)
    assert out["ok"] is False
