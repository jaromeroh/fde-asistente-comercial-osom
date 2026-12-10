# Asistente Comercial de Osom · Proyecto académico FDE

Motor de la preentrega 2 de Coderhouse. Recibe una consulta comercial, valida la entrada y la respuesta de un modelo y entrega un borrador para revisión humana. Los ejemplos son ficticios. El motor no crea tareas ni se conecta al CRM real.

## Requisitos y ejecución

Python 3.10 o superior, una clave de OpenAI con acceso al modelo y conexión a internet.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

En `.env` configura la clave en `OPENAI_API_KEY`. No compartas ese archivo. El modelo predeterminado es `gpt-6.1-terra`; se puede cambiar con `OPENAI_MODEL`, aunque el cálculo incluido está fijado a las tarifas de referencia de ese modelo.

```bash
python src/motor.py --lote casos/consultas.json
python -m unittest discover -s tests -v
python tests/demo_error.py
```

Para una consulta individual, usa `python src/motor.py --entrada ruta/al/archivo.json` con un objeto del mismo formato que los elementos del lote. La salida es JSON y contiene el resultado, métricas y errores de validación por intento. Si una llamada al proveedor falla, se informa un error estructurado; la implementación no vuelve a intentar errores de API.

`demo_error.py` usa un proveedor simulado para reproducir dos respuestas inválidas y mostrar el reintento y el error final. Los tokens y el costo de esa demostración son simulados y no forman parte de las mediciones reales.

## Contrato y seguridad

`Entrada` valida la consulta, el identificador opcional, el contexto y la fecha de referencia. `Salida` valida estado, tarea, motivo, fuentes y revisión humana. La fecha sugerida solo se acepta si aparece explícitamente en la consulta o el contexto; el identificador debe coincidir con el proporcionado. Una validación correcta no demuestra que el contenido sea verdadero ni otorga permisos. La aprobación y la ejecución se incorporarán en etapas posteriores.

El prompt está en `src/prompts/seguimiento.txt`. Para evitar exponer entradas sensibles en un repositorio público, utiliza exclusivamente ejemplos ficticios o anonimizados. Los errores de API se muestran sin detalle interno ni credenciales.

## Medición

Se contabilizan los tokens de `usage` en todas las respuestas recibidas y la latencia total, incluidos los reintentos de validación. Si falta el consumo de un intento, el costo queda sin calcular. El costo es una estimación usando las tarifas estándar de referencia de GPT-6.1 Terra consultadas el 9 de diciembre de 2026: USD 1 por millón de tokens de entrada, USD 0,05 por millón de entrada desde caché y USD 5 por millón de salida. No incluye posibles cargos de escritura de caché u otros cargos y debe contrastarse con la factura del proveedor. [Fuente de tarifas](https://developers.openai.com/api/docs/models/gpt-6.1-terra).

El KPI técnico de la PE1 es la cobertura de proyección de tres meses; este motor aún no la implementa. Costo y latencia son indicadores complementarios, no valores comparables con ese KPI.
