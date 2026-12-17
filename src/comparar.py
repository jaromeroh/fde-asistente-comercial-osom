"""Auditoría reproducible de trazas académicas. No requiere conexión ni credenciales."""
import argparse
import json
from pathlib import Path
from statistics import mean
from unittest.mock import Mock

from src.busqueda import Usuario, bm25
from src.experimento import CONTROLS, EXTRA
from src.ingesta import DATA, DOCUMENTS, ROOT, chunks
from src.medir import QUESTIONS
from src.motor import Entrada, ProviderResponse
from src.rag import Assistant

FACTS = json.loads((ROOT / "casos/criterios.json").read_text(encoding="utf-8"))
METHODS = ("vector", "bm25", "hibrida")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_ranks(ranks, case, blocks):
    """Reconstruye el orden léxico y la fusión a partir del ranking vectorial registrado."""
    allowed = {key: {"texto": body, "seccion": meta["seccion"]}
               for key, (body, meta) in blocks.items() if meta["rol_" + case.get("rol", "comercial")]}
    vector = ranks["vector"]
    check(set(vector) == set(allowed) and len(vector) == len(allowed), "Corpus vectorial incorrecto")
    lexical = bm25(case["consulta"], allowed)
    check(lexical == ranks["bm25"], "BM25 no reproducible")
    weight = 3 if "OS-" in case["consulta"] else 1.25
    scores = {key: 1 / (60 + i) for i, key in enumerate(vector, 1)}
    for i, key in enumerate(lexical, 1):
        scores[key] += weight / (60 + i)
    check(sorted(scores, key=lambda key: (-scores[key], key)) == ranks["hibrida"], "RRF distinto")
    return scores


def replay(row, case, blocks):
    """Comprueba ambas solicitudes, todos los rankings y la salida con el código actual."""
    calls = row["llamadas"]
    check(row["modelo"] == "gpt-6.1-terra", "Modelo sin tarifa")
    scores = verify_ranks(row["rankings"], case, blocks)
    expected = []
    for key in row["rankings"]["hibrida"][:2]:
        body, meta = blocks[key]
        expected.append(dict(fragmento_id=key, documento=meta["documento"], seccion=meta["seccion"],
                             texto=body, puntaje=round(scores[key], 9)))
    if case["rol"] == "comercial":
        for marker in ("34 %", "3.260", "margen.md", "cobros.md", "margen:", "cobros:"):
            check(marker not in json.dumps(row, ensure_ascii=False), "Dato económico restringido")
    search, provider = Mock(), Mock()
    search.buscar.return_value = expected
    provider.complete.side_effect = [ProviderResponse(**c["respuesta"]) for c in calls]
    entry = Entrada(consulta=case["consulta"], fecha_referencia=row["fecha_utc"][:10])
    answer = Assistant(search, Usuario(case["rol"]), provider).responder(entry)
    check(len(calls) == provider.complete.call_count, "Cantidad de solicitudes incorrecta")
    for actual, recorded in zip(provider.complete.call_args_list, calls):
        check(actual.args[0] == recorded["instrucciones"], "Cambio en las instrucciones")
        check(json.loads(actual.args[1]) == recorded["entrada"], "Contexto no reproducible")
    check(answer.model_dump(mode="json") == row["salida"], "Salida no reproducible")
    return answer


def usage(calls):
    # USD por millón de tokens de GPT-6.1 Terra. No se imputan escrituras no observadas.
    counts = {}
    for key in ("input_tokens", "cached_tokens", "output_tokens"):
        values = [item["respuesta"][key] for item in calls]
        check(all(isinstance(v, int) and v >= 0 for v in values), "Datos de consumo incompletos")
        counts[key] = sum(values)
    cached = counts["cached_tokens"]
    check(cached <= counts["input_tokens"], "Caché inconsistente")
    counts["usd"] = (counts["input_tokens"] - cached + cached * 0.05 + counts["output_tokens"] * 5) / 1e6
    counts["llamadas"] = len(calls)
    return counts


def rank_metrics(rows, cases):
    stats = {}
    for method in METHODS:
        positions = {}
        for case in cases:
            names = [key.split(":")[0] + ".md" for key in rows[case["id"]][method]]
            positions[case["id"]] = names.index(case["documento"]) + 1 if case["documento"] in names else None
        stats[method] = {"posicion": positions, "hit1": sum(p == 1 for p in positions.values()),
                         "hit2": sum(p in (1, 2) for p in positions.values())}
    return stats


def compare(folder):
    positions = read(folder / "posiciones.json")
    summary = {}
    for cfg in ("A", "B"):
        blocks = {key: (body, meta) for key, body, meta in chunks(DOCUMENTS, cfg)}
        for case in QUESTIONS + EXTRA:
            verify_ranks(positions[cfg][case["id"]], case, blocks)
        main, controls, calls, control_calls = [], [], [], []
        for case in QUESTIONS + CONTROLS:
            key, role = case["id"], case["rol"]
            row = read(folder / f"{cfg}-{key}-{role}.json")
            check((row["config"], row["id"], row["rol"]) == (cfg, key, role), "Traza equivocada")
            answer = replay(row, case, blocks)
            denied = role == "comercial" and case["tipo"] == "restringida"
            if not denied:
                check(row["rankings"] == positions[cfg][key], "El ranking del lote no coincide")
            if denied or FACTS[key] is None:
                correct = answer.requiere_humano and not answer.fuentes and answer.respuesta is None
            else:
                correct = (not answer.requiere_humano and len(answer.fuentes) == 1
                           and answer.fuentes[0].documento == case["documento"]
                           and all(w.casefold() in answer.respuesta.casefold() for w in FACTS[key]))
            hits = row["llamadas"][0]["entrada"]["fragmentos"]
            record = {"id": key, "rol": role, "acierto": correct, "ms": row["ms"],
                      "estado": answer.estado, "top": [h["fragmento_id"] for h in hits],
                      "palabras": sum(len(h["texto"].split()) for h in hits), **usage(row["llamadas"])}
            (controls if denied else main).append(record)
            (control_calls if denied else calls).extend(row["llamadas"])
        summary[cfg] = {
            "oficial": rank_metrics(positions[cfg], QUESTIONS),
            "adicional": rank_metrics(positions[cfg], EXTRA),
            "calidad": sum(r["acierto"] for r in main), "latencia_media_ms": round(mean(r["ms"] for r in main), 2),
            "palabras_media": mean(r["palabras"] for r in main), "consumo": usage(calls),
            "preguntas": main, "controles": controls, "consumo_controles": usage(control_calls)}
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--carpeta", type=Path, default=DATA / "ab")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = compare(args.carpeta)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for config, stats in data.items():
            print(config, "Hit@2 (vector, BM25, híbrida):",
                  [stats["oficial"][k]["hit2"] for k in METHODS],
                  "| calidad:", stats["calidad"], "/ 10 | controles:",
                  sum(c["acierto"] for c in stats["controles"]), "/ 2")
            print("Latencia media (ms):", stats["latencia_media_ms"], "| consumo:", stats["consumo"])
            print("Validación Hit@2:", [stats["adicional"][k]["hit2"] for k in METHODS])
