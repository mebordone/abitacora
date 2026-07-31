from pathlib import Path

from abitacora.tools.todo import TodoStore


def test_listar_prioridad_a_doctorado(tmp_path: Path):
    fixtures = Path(__file__).resolve().parents[1] / "evals" / "fixtures"
    store = TodoStore(todo_path=fixtures / "todo.txt", done_path=fixtures / "done.txt")
    result = store.listar_tareas(proyecto="doctorado", prioridad="A")
    assert result["total"] == 4
    textos = " ".join(t["texto"] for t in result["tareas"]).lower()
    assert "jaiio" in textos
    assert "mozilla" in textos


def test_count_famaf():
    fixtures = Path(__file__).resolve().parents[1] / "evals" / "fixtures"
    store = TodoStore(todo_path=fixtures / "todo.txt", done_path=fixtures / "done.txt")
    result = store.listar_tareas(proyecto="+famaf")
    assert result["total"] == 3


def test_agregar_dry_run(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) existente +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.agregar_tarea("(B) nueva +test")
    assert result["escrito"] is False
    assert todo.read_text(encoding="utf-8") == "(A) existente +test\n"


def test_excluir_prioridad():
    fixtures = Path(__file__).resolve().parents[1] / "evals" / "fixtures"
    store = TodoStore(todo_path=fixtures / "todo.txt", done_path=fixtures / "done.txt")
    todas = store.listar_tareas(proyecto="doctorado")
    sin_c = store.listar_tareas(proyecto="doctorado", excluir_prioridad="C")
    assert sin_c["total"] == todas["total"] - 1
    assert all(t["prioridad"] != "C" for t in sin_c["tareas"])
