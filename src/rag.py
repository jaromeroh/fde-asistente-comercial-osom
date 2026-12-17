"""Consulta documental. Nunca ejecuta operaciones en el CRM."""
import json
import re
import unicodedata
from pathlib import Path
from typing import Literal

from openai import APIError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from src.busqueda import Retriever, Usuario
from src.motor import Entrada, OpenAIProvider, Salida, State

PROMPT = (Path(__file__).parent / "prompts/evidencia.txt").read_text(encoding="utf-8")


CHECK_PROMPT = (Path(__file__).parent / "prompts/verificar.txt").read_text(encoding="utf-8")


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    suficiente: bool


def supports_type(question: str, quote: str) -> bool:
    """Descarta citas truncadas y datos de tipo incompatible antes de verificar su sentido."""
    def normalize(text):
        return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()

    ask, evidence = normalize(question), normalize(quote)
    if not quote.endswith((".", "!", "?")):
        return False
    if re.search(r"\b(penalidad|penalizacion|multa|sancion)\w*\b", ask):
        if not re.search(r"\b(penalidad|penalizacion|multa|sancion)\w*\b", evidence):
            return False
    if re.search(r"\b(cuantos|cuantas|importe|porcentaje|monto)\b", ask):
        if not re.search(r"\d|\b(cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b", evidence):
            return False
    return True


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fragmento_id: str | None
    cita: str | None = Field(max_length=600)


class Source(BaseModel):
    documento: str
    seccion: str
    fragmento_id: str


class SalidaRAG(Salida):
    estado: Literal["respuesta", "requiere_aclaracion"]
    fuentes: list[Source]
    requiere_humano: bool
    respuesta: str | None


def abstain(entry, reason):
    return SalidaRAG(estado=State.clarification, oportunidad_id=entry.oportunidad_id,
                     descripcion_tarea=None, fecha_sugerida=None, motivo=reason,
                     datos_faltantes=["Confirmación del responsable"], fuentes=[],
                     requiere_humano=True, respuesta=None)


class Assistant:
    def __init__(self, search: Retriever, usuario: Usuario, provider=None):
        self.search = search
        self.user = usuario
        self.provider = provider if provider is not None else OpenAIProvider()

    def responder(self, entrada: Entrada) -> SalidaRAG:
        try:
            hits = self.search.buscar(entrada.consulta, self.user, k=2)
        except APIError:
            return abstain(entrada, "No se pudo consultar la base documental.")
        missing = "Sin evidencia suficiente en las fuentes autorizadas."
        if not hits:
            return abstain(entrada, missing)
        # El contexto libre de PE2 no es una fuente autorizada en PE3.
        payload = json.dumps({"formato": "JSON", "consulta": entrada.consulta, "fragmentos": hits}, ensure_ascii=False)
        try:
            response = self.provider.complete(PROMPT, payload)
            selected = Selection.model_validate_json(response.text)
        except (APIError, ValidationError):
            return abstain(entrada, "No se pudo validar la respuesta del proveedor.")
        hit = next((r for r in hits if r["fragmento_id"] == selected.fragmento_id), None)
        if not hit or not selected.cita or selected.cita not in re.split(r"(?<=[.!?])\s+", hit["texto"]):
            return abstain(entrada, missing)
        codes = re.findall(r"\b[A-Z]+-\d+\b", entrada.consulta.upper())
        available = set(re.findall(r"\b[A-Z]+-\d+\b", hit["texto"].upper()))
        if not set(codes).issubset(available):
            return abstain(entrada, missing)
        if not supports_type(entrada.consulta, selected.cita):
            return abstain(entrada, missing)
        # Segunda llamada sin historial, sin las otras fuentes ni la decisión del selector.
        check = json.dumps({"formato": "JSON", "pregunta": entrada.consulta,
                            "cita": selected.cita}, ensure_ascii=False)
        try:
            verdict = Verdict.model_validate_json(self.provider.complete(CHECK_PROMPT, check).text)
        except (APIError, ValidationError):
            return abstain(entrada, "No se pudo comprobar la suficiencia de la cita.")
        if not verdict.suficiente:
            return abstain(entrada, missing)
        return SalidaRAG(estado="respuesta", oportunidad_id=entrada.oportunidad_id,
                         descripcion_tarea=None, fecha_sugerida=None,
                         respuesta=selected.cita, motivo="Cita literal verificada y pertinente según la segunda revisión.",
                         datos_faltantes=[], requiere_humano=False,
                         fuentes=[Source.model_validate(hit)])


def main():
    import argparse
    from datetime import date
    from src.ingesta import ACL, ingestar

    parser = argparse.ArgumentParser(description="Consulta local con rol de demostración")
    parser.add_argument("--rol", required=True, choices=sorted(ACL))
    parser.add_argument("--consulta", required=True)
    args = parser.parse_args()
    entry = Entrada(consulta=args.consulta, fecha_referencia=date.today())
    service = Assistant(Retriever(ingestar()), Usuario(args.rol))
    print(service.responder(entry).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
