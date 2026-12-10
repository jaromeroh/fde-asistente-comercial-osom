"""Demostración reproducible del reintento con un proveedor simulado."""
import json
from test_motor import ENTRY, FakeProvider, VALID, process

invalid = {**VALID, 'motivo': 'x'}
provider = FakeProvider([json.dumps(invalid), json.dumps(invalid)])
result = process(ENTRY, provider)
print('Proveedor simulado: dos respuestas inválidas controladas')
print(json.dumps(result, ensure_ascii=False, indent=2))
