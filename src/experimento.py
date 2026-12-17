"""Comparación pareada. Ejecutar solo con las fichas ficticias versionadas."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from src.busqueda import Retriever, Usuario
from src.embeddings import Embedder
from src.ingesta import DATA, ROOT, ingestar
from src.medir import QUESTIONS
from src.motor import Entrada, OpenAIProvider
from src.rag import Assistant

EXTRA = json.loads((ROOT / "casos/parafrasis.json").read_text(encoding="utf-8"))
CONTROLS = [dict(q, rol="comercial") for q in QUESTIONS if q["tipo"] == "restringida"]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class RecordedProvider:
    def __init__(self, provider):
        self.provider = provider
        self.calls = []

    def complete(self, instructions, payload):
        started = perf_counter()
        response = self.provider.complete(instructions, payload)
        self.calls.append({"instrucciones": instructions, "entrada": json.loads(payload),
                           "ms": round((perf_counter() - started) * 1000, 2),
                           "respuesta": response.model_dump()})
        return response


def ranking(search, case):
    result = search.rankings(case["consulta"], Usuario(case.get("rol", "comercial")))
    return {method: [r["fragmento_id"] for r in hits] for method, hits in result.items()}


def run(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    embed = Embedder(DATA / "vectores")
    embed([q["consulta"] for q in QUESTIONS + EXTRA])
    searches = {cfg: Retriever(ingestar(config=cfg), embed) for cfg in ("A", "B")}
    comparison = {cfg: {q["id"]: ranking(search, q) for q in QUESTIONS + EXTRA}
                  for cfg, search in searches.items()}
    write_json(folder / "posiciones.json", comparison)
    provider = OpenAIProvider()
    if provider.model != "gpt-6.1-terra":
        raise ValueError("El presupuesto y la comparación requieren el modelo de PE2.")
    for index, case in enumerate(QUESTIONS + CONTROLS):
        # Alternar qué variante inicia cada par evita medir siempre A en frío.
        for config in ("AB" if index % 2 == 0 else "BA"):
            path = folder / f"{config}-{case['id']}-{case['rol']}.json"
            if path.exists():
                continue
            user = Usuario(case["rol"])
            search = searches[config]
            trace = RecordedProvider(provider)
            service = Assistant(search, user, trace)
            now = datetime.now(timezone.utc)
            entry = Entrada(consulta=case["consulta"], fecha_referencia=now.date())
            started = perf_counter()
            answer = service.responder(entry)
            elapsed = round((perf_counter() - started) * 1000, 2)
            if not trace.calls or answer.motivo.startswith("No se pudo"):
                raise RuntimeError(f"Fallo del proveedor en {path.name}. Quedan guardados los pares previos.")
            row = {"fecha_utc": now.isoformat(), "config": config, "id": case["id"],
                   "rol": user.rol, "modelo": provider.model, "ms": elapsed,
                   "rankings": ranking(search, case), "llamadas": trace.calls,
                   "salida": answer.model_dump(mode="json")}
            if user.rol == "comercial" and any(
                    text in json.dumps(row, ensure_ascii=False)
                    for text in ("34 %", "3.260", "margen.md", "margen:", "cobros.md", "cobros:")):
                raise RuntimeError("Se detectaron datos privados. Se detiene la ejecución.")
            write_json(path, row)
            print(path.name, answer.estado, elapsed, "ms", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--carpeta", type=Path, default=DATA / "ab")
    run(parser.parse_args().carpeta)
