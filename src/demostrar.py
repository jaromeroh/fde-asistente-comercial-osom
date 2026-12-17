"""Evidencia de llamadas reales. Usar solo con el corpus ficticio del curso."""
import json
from datetime import date

from src.busqueda import Retriever, Usuario
from src.ingesta import DATA, ingestar
from src.medir import QUESTIONS
from src.motor import Entrada, OpenAIProvider
from src.rag import Assistant


class Trace:
    def __init__(self):
        self.provider = OpenAIProvider()

    def complete(self, instructions, payload):
        raw = self.provider.complete(instructions, payload)
        self.calls.append({"instrucciones": instructions, "entrada": json.loads(payload),
                           "respuesta": raw.model_dump()})
        if self.raw is None:
            self.instructions = instructions
            self.payload = payload
            self.raw = raw
        return raw


def demo():
    search = Retriever(ingestar(config="B"))
    trace = Trace()
    rows = []
    for case in QUESTIONS + [dict(c, rol="comercial") for c in QUESTIONS if c["tipo"] == "restringida"]:
        entry = Entrada(consulta=case["consulta"], fecha_referencia=date.today())
        trace.raw = None
        trace.calls = []
        answer = Assistant(search, Usuario(case["rol"]), trace).responder(entry)
        if trace.raw is None:
            raise RuntimeError("No se obtuvo respuesta del modelo. Revisa la conexión y el modelo.")
        if case["rol"] == "comercial":
            for forbidden in ("34 %", "3.260", "margen.md", "cobros.md", "margen:", "cobros:"):
                if forbidden in json.dumps(trace.calls, ensure_ascii=False) + answer.model_dump_json():
                    raise RuntimeError("Se detectó contenido restringido")
        rows.append({"id": case["id"], "rol": case["rol"], "fecha": entry.fecha_referencia.isoformat(),
                     "modelo": trace.provider.model, "instrucciones": trace.instructions,
                     "llamadas": trace.calls, "solicitud": json.loads(trace.payload), "proveedor": trace.raw.model_dump(),
                     "salida": answer.model_dump(mode="json")})
        print(case["id"], case["rol"], answer.respuesta, answer.requiere_humano, flush=True)
        (DATA / "respuestas.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    demo()
