from datetime import date
from pathlib import Path

from abitacora.tools.todo import TodoStore, _contexts, _parse_open_task


def test_listar_prioridad_a_doctorado():
    fixtures = Path(__file__).resolve().parents[1] / "evals" / "fixtures"
    store = TodoStore(todo_path=fixtures / "todo.txt", done_path=fixtures / "done.txt")
    result = store.listar_tareas(proyecto="doctorado", prioridad="A")
    assert result["total"] == 1
    textos = " ".join(t["texto"] for t in result["tareas"]).lower()
    assert "transformers" in textos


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


def test_excluir_prioridad(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text(
        "(A) urgente +demo\n"
        "(B) media +demo\n"
        "(C) baja +demo\n"
        "sin prioridad +demo\n",
        encoding="utf-8",
    )
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done)
    todas = store.listar_tareas(proyecto="demo")
    sin_c = store.listar_tareas(proyecto="demo", excluir_prioridad="C")
    assert sin_c["total"] == todas["total"] - 1
    assert all(not t["texto"].startswith("(C)") for t in sin_c["tareas"])
    assert "C" not in sin_c["resumen"]["por_prioridad"]


def _store_con_contextos(tmp_path: Path) -> TodoStore:
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text(
        "(A) llamar al banco @llamadas +finanzas\n"
        "(B) comprar cafe @casa\n"
        "revisar backups @casa @compu +infra\n"
        "tarea sin contexto +infra\n",
        encoding="utf-8",
    )
    done.write_text(
        "x 2026-07-20 (A) pagar impuestos @llamadas +finanzas\n",
        encoding="utf-8",
    )
    return TodoStore(todo_path=todo, done_path=done)


def test_parseo_contextos():
    assert _contexts("revisar backups @casa @compu +infra") == ["@casa", "@compu"]
    assert _contexts("sin contexto +infra") == []
    item = _parse_open_task(1, "(B) revisar @casa @compu +infra", date(2026, 7, 31))
    assert item["contextos"] == ["@casa", "@compu"]
    assert item["proyectos"] == ["+infra"]


def test_filtrar_por_contexto(tmp_path: Path):
    store = _store_con_contextos(tmp_path)
    casa = store.listar_tareas(contexto="casa")
    assert casa["total"] == 2
    assert all("@casa" in t["texto"] for t in casa["tareas"])
    # Acepta con o sin @.
    casa2 = store.listar_tareas(contexto="@casa")
    assert casa2["total"] == 2


def test_resumen_por_contexto(tmp_path: Path):
    store = _store_con_contextos(tmp_path)
    resumen = store.listar_tareas()["resumen"]
    assert resumen["por_contexto"]["@casa"] == 2
    assert resumen["por_contexto"]["@llamadas"] == 1
    assert resumen["por_contexto"]["@compu"] == 1
    assert resumen["contextos_distintos"] == 3


def test_completadas_por_contexto(tmp_path: Path):
    store = _store_con_contextos(tmp_path)
    result = store.buscar_completadas(contexto="llamadas")
    assert result["total"] == 1
    assert "@llamadas" in result["tareas"][0]["texto"]


def test_editar_agrega_y_quita_contexto(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) mudanza @casa +hogar\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    add = store.editar_tarea("mudanza", contexto_add="pendientes")
    assert "@pendientes" in add["despues"]
    quita = store.editar_tarea("mudanza", contexto_del="casa")
    assert "@casa" not in quita["despues"]
    assert "+hogar" in quita["despues"]


def test_escritura_sin_confirm_rechazada(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) existente +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(
        todo_path=todo, done_path=done, dry_run=False, allow_write=True, confirm=None
    )
    result = store.agregar_tarea("(B) nueva +test")
    assert result["escrito"] is False
    assert "error" in result
    assert todo.read_text(encoding="utf-8") == "(A) existente +test\n"


def test_escritura_con_confirm_aceptada(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) existente +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(
        todo_path=todo,
        done_path=done,
        dry_run=False,
        allow_write=True,
        confirm=lambda _p: True,
    )
    result = store.agregar_tarea("(B) nueva +test")
    assert result["escrito"] is True
    assert "(B) nueva +test" in todo.read_text(encoding="utf-8")


def test_id_sobre_comentario_rechazado(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("# nota\n(A) real +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.completar_tarea("1")
    assert "error" in result
    assert "comentario" in result["error"].lower()


def test_id_sobre_linea_vacia_rechazado(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("\n(A) real +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.completar_tarea("1")
    assert "error" in result
    assert "vacía" in result["error"].lower()


def test_texto_ambiguo_pide_precision(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text(
        "(A) comprar cafe +casa\n"
        "(B) comprar filtros +casa\n",
        encoding="utf-8",
    )
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.completar_tarea("comprar")
    assert "error" in result
    assert "coinciden" in result["error"].lower()
    assert result["total_coincidencias"] == 2
    assert len(result["coincidencias"]) == 2


def _store_con_due(tmp_path: Path) -> TodoStore:
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text(
        "(A) vencida due:2020-01-01 +demo\n"
        "(B) cercana due:2099-01-15 +demo\n"
        "(C) sin due +demo\n",
        encoding="utf-8",
    )
    done.write_text("", encoding="utf-8")
    return TodoStore(todo_path=todo, done_path=done)


def test_listar_vencidas(tmp_path: Path):
    store = _store_con_due(tmp_path)
    result = store.listar_tareas(vencidas=True)
    assert result["total"] == 1
    assert "vencida" in result["tareas"][0]["texto"]


def test_listar_vence_hasta(tmp_path: Path):
    store = _store_con_due(tmp_path)
    result = store.listar_tareas(vence_hasta="2020-12-31")
    assert result["total"] == 1
    assert "due:2020-01-01" in result["tareas"][0]["texto"]


def test_solo_resumen_omite_tareas(tmp_path: Path):
    store = _store_con_due(tmp_path)
    result = store.listar_tareas(solo_resumen=True)
    assert result["total"] == 3
    assert "tareas" not in result
    assert "resumen" in result


def test_completar_dry_run(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) terminar esto +demo\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.completar_tarea("terminar")
    assert result["escrito"] is False
    assert result.get("dry_run") is True
    assert todo.read_text(encoding="utf-8") == "(A) terminar esto +demo\n"
    assert done.read_text(encoding="utf-8") == ""


def test_editar_dry_run(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) mudanza @casa +hogar\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(todo_path=todo, done_path=done, dry_run=True, allow_write=False)
    result = store.editar_tarea("mudanza", prioridad="B")
    assert result["escrito"] is False
    assert "(B)" in result["despues"]
    assert todo.read_text(encoding="utf-8") == "(A) mudanza @casa +hogar\n"


def test_confirm_rechazada_no_escribe(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) existente +test\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(
        todo_path=todo,
        done_path=done,
        dry_run=False,
        allow_write=True,
        confirm=lambda _p: False,
    )
    result = store.agregar_tarea("(B) rechazada +test")
    assert result["escrito"] is False
    assert result.get("ok") is False
    assert "cancelado" in result.get("mensaje", "").lower()
    assert "(B)" not in todo.read_text(encoding="utf-8")


def test_completar_escritura_real(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) cerrar ticket +demo\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(
        todo_path=todo,
        done_path=done,
        dry_run=False,
        allow_write=True,
        confirm=lambda _p: True,
    )
    result = store.completar_tarea("cerrar ticket")
    assert result["escrito"] is True
    assert "cerrar ticket" not in todo.read_text(encoding="utf-8")
    assert "cerrar ticket" in done.read_text(encoding="utf-8")


def test_editar_escritura_real(tmp_path: Path):
    todo = tmp_path / "todo.txt"
    done = tmp_path / "done.txt"
    todo.write_text("(A) mudanza @casa +hogar\n", encoding="utf-8")
    done.write_text("", encoding="utf-8")
    store = TodoStore(
        todo_path=todo,
        done_path=done,
        dry_run=False,
        allow_write=True,
        confirm=lambda _p: True,
    )
    result = store.editar_tarea("mudanza", prioridad="B")
    assert result["escrito"] is True
    assert "(B) mudanza" in todo.read_text(encoding="utf-8")

