"""Tests de preflight y flags CLI (sin Ollama real)."""

from __future__ import annotations

from pathlib import Path

import pytest

from abitacora.cli import main, make_settings, validate_flag_combos
from abitacora.config import Settings, fixtures_dir, use_demo_fixtures
from abitacora.preflight import check_ollama, check_paths, model_available, run_preflight


def test_use_demo_fixtures_paths():
    s = Settings()
    use_demo_fixtures(s)
    root = fixtures_dir()
    assert s.todo_path == root / "demo_todo.txt"
    assert s.done_path == root / "demo_done.txt"
    assert s.todo_path.exists()


def test_model_available_exact_and_untagged():
    installed = {"qwen3.5:9b", "gpt-oss:20b"}
    assert model_available("qwen3.5:9b", installed)
    assert model_available("qwen3.5", installed)
    assert not model_available("mistral-small3.2:24b", installed)


def test_check_paths_missing_todo(tmp_path: Path):
    s = Settings()
    s.todo_path = tmp_path / "no-existe.txt"
    s.done_path = tmp_path / "done.txt"
    errs = check_paths(s)
    assert errs
    assert "No existe todo.txt" in errs[0]


def test_check_paths_ok_without_done(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    todo.write_text("(A) x\n", encoding="utf-8")
    s = Settings()
    s.todo_path = todo
    s.done_path = tmp_path / "done-missing.txt"
    assert check_paths(s) == []


def test_check_ollama_down():
    s = Settings()

    def boom():
        raise ConnectionError("connection refused")

    errs = check_ollama(s, list_fn=boom)
    assert errs
    assert "Ollama" in errs[0]


def test_check_ollama_missing_model():
    s = Settings()
    s.model = "modelo-inexistente:1b"

    class FakeModel:
        model = "otro:1b"

    class FakeList:
        models = [FakeModel()]

    errs = check_ollama(s, list_fn=lambda: FakeList())
    assert errs
    assert "Modelo no encontrado" in errs[0]
    assert "ollama pull" in errs[0]


def test_run_preflight_ok(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    todo.write_text("(A) x\n", encoding="utf-8")
    s = Settings()
    s.todo_path = todo
    s.done_path = tmp_path / "done.txt"
    s.model = "qwen3.5:9b"

    class FakeModel:
        model = "qwen3.5:9b"

    class FakeList:
        models = [FakeModel()]

    assert run_preflight(s, list_fn=lambda: FakeList()) == []


def _ns(**kwargs):
    """Namespace mínimo para validate_flag_combos / make_settings."""
    from argparse import Namespace

    base = dict(
        yes=False,
        write=False,
        demo=False,
        fixtures=False,
        todo=None,
        done=None,
        model=None,
    )
    base.update(kwargs)
    return Namespace(**base)


def test_validate_write_demo_blocked():
    with pytest.raises(SystemExit) as ei:
        validate_flag_combos(_ns(write=True, demo=True))
    assert ei.value.code == 2


def test_validate_write_fixtures_blocked():
    with pytest.raises(SystemExit) as ei:
        validate_flag_combos(_ns(write=True, fixtures=True))
    assert ei.value.code == 2


def test_validate_demo_fixtures_blocked():
    with pytest.raises(SystemExit) as ei:
        validate_flag_combos(_ns(demo=True, fixtures=True))
    assert ei.value.code == 2


def test_validate_demo_with_todo_blocked():
    with pytest.raises(SystemExit) as ei:
        validate_flag_combos(_ns(demo=True, todo="/tmp/x"))
    assert ei.value.code == 2


def test_make_settings_demo():
    args = _ns(demo=True)
    s = make_settings(args)
    assert s.todo_path.name == "demo_todo.txt"
    assert s.dry_run is True


def test_main_write_demo_exit_2():
    with pytest.raises(SystemExit) as ei:
        main(["--write", "--demo", "hola"])
    assert ei.value.code == 2


def test_main_preflight_missing_todo(tmp_path: Path, monkeypatch):
    missing = tmp_path / "ausente.txt"
    with pytest.raises(SystemExit) as ei:
        main(["--todo", str(missing), "--done", str(tmp_path / "d.txt"), "hola"])
    assert ei.value.code == 1
