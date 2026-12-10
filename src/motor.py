"""Motor académico: prepara propuestas comerciales sin ejecutar acciones."""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Protocol

from dotenv import load_dotenv
from openai import APIError, APIConnectionError, APITimeoutError, OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

load_dotenv()
PROMPT_PATH = Path(__file__).parent / 'prompts' / 'seguimiento.txt'
MODEL = os.getenv('OPENAI_MODEL', 'gpt-6.1-terra')


class State(str, Enum):
    proposal = 'propuesta'
    clarification = 'requiere_aclaracion'
    out_of_scope = 'fuera_de_alcance'


class Entrada(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    consulta: str = Field(min_length=5, max_length=2000)
    oportunidad_id: str | None = Field(default=None, pattern=r'^OP-\d{3,6}$')
    contexto: str | None = Field(default=None, max_length=4000)
    fecha_referencia: date


class Salida(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    estado: State
    oportunidad_id: str | None = Field(pattern=r'^OP-\d{3,6}$')
    descripcion_tarea: str | None = Field(min_length=10, max_length=600)
    fecha_sugerida: date | None
    motivo: str = Field(min_length=10, max_length=600)
    datos_faltantes: list[str]
    fuentes: list[Literal['consulta', 'contexto']]
    requiere_humano: Literal[True]

    @model_validator(mode='after')
    def check_consistency(self) -> 'Salida':
        if self.estado == State.proposal and (not self.oportunidad_id or not self.descripcion_tarea):
            raise ValueError('Una propuesta necesita oportunidad y descripción de tarea.')
        if self.estado == State.clarification and not self.datos_faltantes:
            raise ValueError('La aclaración debe indicar los datos faltantes.')
        if self.estado != State.proposal and (self.descripcion_tarea is not None or self.fecha_sugerida is not None):
            raise ValueError('Solo una propuesta puede incluir tarea o fecha.')
        return self


class ProviderResponse(BaseModel):
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None


class Provider(Protocol):
    def complete(self, instructions: str, payload: str) -> ProviderResponse: ...


class OpenAIProvider:
    def __init__(self, model: str = MODEL):
        self.model = model
        self.client = OpenAI(max_retries=0, timeout=30.0)

    def complete(self, instructions: str, payload: str) -> ProviderResponse:
        response = self.client.responses.create(
            model=self.model, instructions=instructions, input=payload,
            text={'format': {'type': 'json_object'}},
            reasoning={'effort': 'none'}, max_output_tokens=1000, store=False,
        )
        usage = response.usage
        details = getattr(usage, 'input_tokens_details', None) if usage else None
        return ProviderResponse(
            text=response.output_text,
            input_tokens=usage.input_tokens if usage else None,
            output_tokens=usage.output_tokens if usage else None,
            cached_tokens=getattr(details, 'cached_tokens', None),
        )


def validation_errors(exc: ValidationError) -> list[dict[str, str]]:
    return [{'campo': '.'.join(map(str, item['loc'])) or '(raíz)',
             'tipo': item['type'], 'mensaje': item['msg']} for item in exc.errors()]


def validate_context(output: Salida, entry: Entrada) -> list[dict[str, str]]:
    errors = []
    if output.oportunidad_id != entry.oportunidad_id:
        errors.append({'campo': 'oportunidad_id', 'tipo': 'mismatch', 'mensaje': 'El identificador debe coincidir con la entrada.'})
    if 'contexto' in output.fuentes and not entry.contexto:
        errors.append({'campo': 'fuentes', 'tipo': 'missing_source', 'mensaje': 'No se proporcionó contexto.'})
    if output.fecha_sugerida and output.fecha_sugerida.isoformat() not in (entry.consulta + ' ' + (entry.contexto or '')):
        errors.append({'campo': 'fecha_sugerida', 'tipo': 'unsupported_date', 'mensaje': 'La fecha debe aparecer explícitamente en los datos de entrada.'})
    return errors


def process(raw_entry: dict[str, Any], provider: Provider) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        entry = Entrada.model_validate(raw_entry)
    except ValidationError as exc:
        return {'ok': False, 'error': {'codigo': 'ENTRADA_INVALIDA', 'errores': validation_errors(exc)}, 'metricas': None}

    instructions = PROMPT_PATH.read_text(encoding='utf-8')
    payload = 'Devuelve un objeto JSON para la siguiente entrada:\n' + entry.model_dump_json()
    token_in = token_out = cached = 0
    usage_complete = True
    attempts = 0
    errors: list[dict[str, str]] = []
    history: list[list[dict[str, str]]] = []
    output = None
    api_error = None
    for attempt in range(2):
        attempts = attempt + 1
        try:
            response = provider.complete(instructions, payload)
        except (APIConnectionError, APITimeoutError, APIError) as exc:
            api_error = {'codigo': 'ERROR_API', 'tipo': type(exc).__name__, 'mensaje': 'No se pudo completar la llamada al proveedor.'}
            usage_complete = False
            break
        if response.input_tokens is None or response.output_tokens is None:
            usage_complete = False
        else:
            token_in += response.input_tokens
            token_out += response.output_tokens
            cached += response.cached_tokens or 0
        try:
            output = Salida.model_validate_json(response.text)
            errors = validate_context(output, entry)
        except ValidationError as exc:
            errors = validation_errors(exc)
        if not errors:
            break
        history.append(errors)
        # Se envían solo la ubicación y tipo, sin reflejar la salida no confiable.
        feedback = [{'campo': e['campo'], 'tipo': e['tipo']} for e in errors]
        payload = 'Corrige el objeto JSON para esta entrada:\n' + json.dumps({'entrada': entry.model_dump(mode='json'), 'errores_a_corregir': feedback}, ensure_ascii=False)

    # Tarifa estándar de referencia: entrada USD 1, salida USD 5 y lectura en caché USD 0,05 por millón.
    # Sin información sobre posibles cargos adicionales por escritura de caché; estimación, no factura.
    priced_model = getattr(provider, 'model', None) == 'gpt-6.1-terra'
    estimated_cost = ((token_in - cached) * 1 + cached * 0.05 + token_out * 5) / 1_000_000 if usage_complete and priced_model else None
    metrics = {'modelo': getattr(provider, 'model', 'proveedor_de_prueba'), 'input_tokens': token_in if usage_complete else None,
               'output_tokens': token_out if usage_complete else None, 'cached_input_tokens': cached if usage_complete else None,
               'costo_estimado_usd': round(estimated_cost, 8) if estimated_cost is not None else None,
               'latencia_ms': round((time.perf_counter() - start) * 1000, 2), 'intentos': attempts}
    if api_error:
        return {'ok': False, 'error': api_error, 'metricas': metrics, 'errores_validacion': history}
    if errors:
        return {'ok': False, 'error': {'codigo': 'SALIDA_INVALIDA', 'errores': errors}, 'metricas': metrics, 'errores_validacion': history}
    return {'ok': True, 'salida': output.model_dump(mode='json'), 'metricas': metrics, 'errores_validacion': history}


def main() -> int:
    parser = argparse.ArgumentParser(description='Motor académico de seguimiento comercial de Osom')
    parser.add_argument('--entrada', help='Archivo JSON con una entrada')
    parser.add_argument('--lote', help='Archivo JSON con una lista de entradas')
    args = parser.parse_args()
    if bool(args.entrada) == bool(args.lote):
        parser.error('Indica exactamente uno de --entrada o --lote.')
    try:
        raw = json.loads(Path(args.entrada or args.lote).read_text(encoding='utf-8'))
        if args.lote and not isinstance(raw, list):
            parser.error('El lote debe ser una lista JSON.')
        if not os.getenv('OPENAI_API_KEY'):
            parser.error('Falta OPENAI_API_KEY en el entorno.')
        provider = OpenAIProvider()
        results = [process(item, provider) for item in raw] if args.lote else process(raw, provider)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all(x['ok'] for x in (results if isinstance(results, list) else [results])) else 1
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({'ok': False, 'error': {'codigo': 'ARCHIVO_INVALIDO', 'tipo': type(exc).__name__}}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
