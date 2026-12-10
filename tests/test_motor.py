import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from motor import ProviderResponse, process

ENTRY = {'consulta': 'Prepara un seguimiento para 2026-12-15.', 'oportunidad_id': 'OP-001',
         'contexto': 'El cliente espera autorizaciones.', 'fecha_referencia': '2026-12-09'}
VALID = {'estado': 'propuesta', 'oportunidad_id': 'OP-001',
         'descripcion_tarea': 'Consultar avance de las autorizaciones.', 'fecha_sugerida': '2026-12-15',
         'motivo': 'La oportunidad espera las autorizaciones.', 'datos_faltantes': [],
         'fuentes': ['consulta', 'contexto'], 'requiere_humano': True}


class FakeProvider:
    model = 'gpt-6.1-terra'
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0
    def complete(self, instructions, payload):
        self.calls += 1
        return ProviderResponse(text=next(self.responses), input_tokens=100, output_tokens=20, cached_tokens=0)


class MotorTests(unittest.TestCase):
    def test_valid_proposal(self):
        provider = FakeProvider([json.dumps(VALID)])
        result = process(ENTRY, provider)
        self.assertTrue(result['ok'])
        self.assertEqual(result['salida']['fecha_sugerida'], '2026-12-15')
        self.assertEqual(result['metricas']['intentos'], 1)
        self.assertAlmostEqual(result['metricas']['costo_estimado_usd'], 0.0002)

    def test_invalid_input_avoids_provider(self):
        provider = FakeProvider([])
        result = process({**ENTRY, 'oportunidad_id': 'incorrecto'}, provider)
        self.assertEqual(result['error']['codigo'], 'ENTRADA_INVALIDA')
        self.assertEqual(provider.calls, 0)
        self.assertEqual(result['error']['errores'][0]['campo'], 'oportunidad_id')

    def test_invalid_output_retries_then_fails(self):
        invalid = {**VALID, 'motivo': 'x'}
        provider = FakeProvider([json.dumps(invalid), json.dumps(invalid)])
        result = process(ENTRY, provider)
        self.assertFalse(result['ok'])
        self.assertEqual(provider.calls, 2)
        self.assertEqual(result['error']['errores'][0]['campo'], 'motivo')
        self.assertEqual(len(result['errores_validacion']), 2)
        self.assertEqual(result['metricas']['input_tokens'], 200)

    def test_retry_then_succeeds(self):
        provider = FakeProvider(['{}', json.dumps(VALID)])
        result = process(ENTRY, provider)
        self.assertTrue(result['ok'])
        self.assertEqual(result['metricas']['intentos'], 2)
        self.assertEqual(len(result['errores_validacion']), 1)

    def test_unsupported_date_is_rejected(self):
        invalid = {**VALID, 'fecha_sugerida': '2026-12-16'}
        result = process(ENTRY, FakeProvider([json.dumps(invalid)] * 2))
        self.assertEqual(result['error']['errores'][0]['campo'], 'fecha_sugerida')

    def test_cannot_change_opportunity_or_claim_execution(self):
        invalid = {**VALID, 'oportunidad_id': 'OP-002', 'requiere_humano': False}
        result = process(ENTRY, FakeProvider([json.dumps(invalid)] * 2))
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['codigo'], 'SALIDA_INVALIDA')


if __name__ == '__main__':
    unittest.main()
