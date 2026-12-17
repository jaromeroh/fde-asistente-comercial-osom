"""Hit@k por documento esperado entre los k primeros fragmentos."""
import json
from src.busqueda import Retriever, Usuario
from src.embeddings import Embedder
from src.ingesta import ROOT, DATA, CONFIGS, ingestar

QUESTIONS = json.loads((ROOT / "casos/preguntas.json").read_text(encoding="utf-8"))
K = 2


def measure():
    embed = Embedder(DATA / "vectores")
    embed([q["consulta"] for q in QUESTIONS])
    report = {}
    for config in CONFIGS:
        search = Retriever(ingestar(config=config), embed)
        rows = []
        for case in QUESTIONS:
            ranks = search.rankings(case["consulta"], Usuario(case["rol"]))
            expected = case["documento"]
            row = dict(case, ranks={})
            for method, items in ranks.items():
                pos = next((i for i, r in enumerate(items, 1) if r["documento"] == expected), None)
                row["ranks"][method] = {"posicion": pos,
                    "top": [r["fragmento_id"] for r in items[:K]],
                    "hit": (pos is not None and pos <= K) if expected else None}
            rows.append(row)
            print(config, case["id"], *(r["posicion"] for r in row["ranks"].values()),
                  row["ranks"]["vector"]["top"], row["ranks"]["hibrida"]["top"])
        report[config] = rows
        for method in ("vector", "bm25", "hibrida"):
            hits = sum(row["ranks"][method]["hit"] is True for row in rows)
            eligible = sum(row["documento"] is not None for row in rows)
            print(f"{config} {method} Hit@{K}: {hits}/{eligible} con fuente, {hits}/{len(rows)} del total")
    return {"k": K, "configuraciones": CONFIGS, "resultados": report}


if __name__ == "__main__":
    results = measure()
    (DATA / "medicion.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
