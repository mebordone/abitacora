#!/usr/bin/env python3
"""Compara corridas de evals ya guardadas en evals/resultados/.

Soporta el formato nuevo ``{meta, casos}`` y el legado (lista de casos).

Uso::

  uv run python evals/comparar.py
  uv run python evals/comparar.py --todas
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTADOS = ROOT / "evals" / "resultados"


def _parse_summary(path: Path) -> tuple[dict | None, list[dict]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "casos" in raw:
        return raw.get("meta"), raw["casos"]
    return None, raw


def cargar_corridas(solo_ultima_por_modelo: bool) -> list[tuple[str, str, dict | None, list[dict]]]:
    corridas: list[tuple[str, str, dict | None, list[dict]]] = []
    if not RESULTADOS.is_dir():
        return []
    for d in sorted(RESULTADOS.iterdir()):
        summary = d / "summary.json"
        if not summary.is_file():
            continue
        partes = d.name.split("-", 2)
        stamp = "-".join(partes[:2]) if len(partes) >= 2 else d.name
        modelo = partes[2].replace("_", ":") if len(partes) == 3 else "?"
        meta, casos = _parse_summary(summary)
        corridas.append((stamp, modelo, meta, casos))

    if solo_ultima_por_modelo:
        ultimas: dict[str, tuple[str, str, dict | None, list[dict]]] = {}
        for item in corridas:
            ultimas[item[1]] = item
        corridas = sorted(ultimas.values(), key=lambda c: c[1])
    return corridas


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--todas", action="store_true")
    args = parser.parse_args()

    corridas = cargar_corridas(solo_ultima_por_modelo=not args.todas)
    if not corridas:
        print("No hay corridas en evals/resultados/")
        return

    ids = sorted({row["id"] for *_, data in corridas for row in data})
    ancho = max(len(m) for _, m, *_ in corridas) + 2

    encabezado = (
        "modelo".ljust(ancho)
        + "".join(f"c{i:<5}" for i in ids)
        + "pass^k     seg/vuelta  tools≈"
    )
    print(encabezado)
    print("-" * len(encabezado))

    for stamp, modelo, meta, data in corridas:
        por_id = {row["id"]: row for row in data}
        celdas = []
        for i in ids:
            row = por_id.get(i)
            if row is None:
                celdas.append("-".ljust(6))
                continue
            celdas.append(f"{row['ok_reps']}/{row['reps']}".ljust(6))
        total_ok = sum(1 for row in data if row.get("pass_k", row.get("pass_rate") == 1))
        segundos = (
            meta.get("segundos_vuelta")
            if meta
            else sum(row.get("segundos_promedio", 0) for row in data)
        )
        tools = (
            meta.get("tool_calls_promedio_global")
            if meta
            else (
                sum(row.get("tool_calls_promedio", 0) for row in data) / len(data)
                if data
                else 0
            )
        )
        print(
            modelo.ljust(ancho)
            + "".join(celdas)
            + f"{total_ok}/{len(data)}".ljust(11)
            + f"{float(segundos):.1f}s".ljust(12)
            + f"{float(tools):.1f}"
        )

    print()
    print("Fallos por caso (solo última corrida por modelo si no --todas):")
    for stamp, modelo, meta, data in corridas:
        for row in data:
            for rep_idx, res in enumerate(row["results"], start=1):
                if res["ok"]:
                    continue
                motivos = "; ".join(res["failures"])
                print(f"  {modelo} caso {row['id']} rep {rep_idx}: {motivos}")


if __name__ == "__main__":
    main()
