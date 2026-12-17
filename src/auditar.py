"""Revisión local de las trazas y de la integridad de cada frase en el top-k."""
import json
from pathlib import Path

from src.ingesta import DATA, DOCUMENTS, chunks
from src.medir import QUESTIONS
from src.rag import SalidaRAG, Selection


def audit(folder: Path):
    traces = json.loads((folder / "respuestas.json").read_text(encoding="utf-8"))
    results = json.loads((folder / "medicion.json").read_text(encoding="utf-8"))
    cases = {q["id"]: q for q in QUESTIONS}
    required = {(q["id"], q["rol"]) for q in QUESTIONS}
    required.update((q["id"], "comercial") for q in QUESTIONS if q["tipo"] == "restringida")
    assert len(traces) == len(required) == 12
    assert {(t["id"], t["rol"]) for t in traces} == required
    quotes = {}
    original = {key: (text, meta) for key, text, meta in chunks(DOCUMENTS, "B")}
    for trace in traces:
        case = cases[trace["id"]]
        role = trace["rol"]
        answer = SalidaRAG.model_validate(trace["salida"])
        payload = trace["solicitud"]
        assert payload["consulta"] == case["consulta"]
        selected = Selection.model_validate_json(trace["proveedor"]["text"])
        for hit in payload["fragmentos"]:
            body, meta = original[hit["fragmento_id"]]
            assert body == hit["texto"] and meta["documento"] == hit["documento"]
            assert meta["rol_" + role] is True
        if role == "comercial":
            for marker in ("34 %", "3.260", "margen.md", "cobros.md", "margen:", "cobros:"):
                assert marker not in json.dumps(trace, ensure_ascii=False)
        if not case["documento"] or case["rol"] != role:
            assert selected.cita is None and selected.fragmento_id is None
            assert answer.requiere_humano and not answer.fuentes and not answer.respuesta
        else:
            source, = answer.fuentes
            assert source.documento == case["documento"] and not answer.requiere_humano
            assert source.fragmento_id == selected.fragmento_id
            assert selected.cita == answer.respuesta
            assert any(answer.respuesta in h["texto"] and h["fragmento_id"] == source.fragmento_id
                       for h in payload["fragmentos"])
            quotes[case["id"]] = answer.respuesta
        print(trace["id"], role, "→", answer.estado, "OK")
    print(f"{len(quotes)} citas verificadas | 2 sin respuesta | 2 denegaciones | 0 filtraciones detectadas")
    for config, rows in results["resultados"].items():
        blocks = {key: text for key, text, _ in chunks(DOCUMENTS, config)}
        assert [r["id"] for r in rows] == list(cases)
        complete = []
        for row in rows:
            expected = cases[row["id"]]["documento"]
            assert expected == row["documento"]
            for ranking in row["ranks"].values():
                names = [key.split(":")[0] + ".md" for key in ranking["top"]]
                assert ranking["hit"] == (expected in names if expected else None)
            if row["id"] in quotes:
                if any(quotes[row["id"]] in blocks[key] for key in row["ranks"]["hibrida"]["top"]):
                    complete.append(row["id"])
        print(f"{config} | cita íntegra en top-{results['k']}: {len(complete)}/{len(quotes)}", *complete)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--carpeta", type=Path, default=DATA)
    if not __debug__:
        raise RuntimeError("Ejecuta sin -O para habilitar las comprobaciones.")
    audit(parser.parse_args().carpeta)
