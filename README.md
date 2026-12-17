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

## Preentrega 3 · RAG con permisos y búsqueda híbrida

Los 11 documentos de `documentos/` son ficticios. Recrean el seguimiento de tres oportunidades anonimizadas, las reglas comerciales y fichas de aceptación con códigos parecidos. Las condiciones económicas solo sirven para probar permisos. Ningún dato constituye una oferta de Osom.

Con las dependencias instaladas, estos comandos se ejecutan desde la raíz **sin clave ni conexión**. El segundo revisa la evidencia guardada del 17 de diciembre de 2026.

```bash
python -m unittest discover -s tests -v
python -m src.auditar --carpeta docs/pe3
```

Para volver a medir, exporta `OPENAI_API_KEY` en la sesión o configura el archivo local `.env` como arriba. Usa Python 3.13 como en las pruebas. Estas operaciones consumen API. Todas las salidas nuevas se guardan en `resultados/`, excluido de Git.

```bash
python -m src.ingesta
python -m src.medir
python -m src.demostrar
python -m src.auditar
python -m src.rag --rol comercial --consulta "¿Qué documento de aceptación exige el piloto OS-731?"
```

- `ingestar(carpeta)` limpia espacios y respeta secciones Markdown. Cada carpeta tiene una lista de roles. Un directorio desconocido impide la ingesta. La colección se identifica por el contenido, los permisos y la configuración. La CLI prepara las dos variantes en ChromaDB. Los embeddings de 512 dimensiones de `text-embedding-3-small` se reutilizan desde una caché local. La base histórica y la caché son privadas de esta prueba. No uses el directorio para datos reales.
- `Retriever.buscar(consulta, usuario, k)` filtra tanto `get` como `query` mediante el mismo predicado antes de puntuar. BM25 usa solo texto autorizado. La comparación vectorial utiliza coseno. El puntaje híbrido de cada fragmento es `1/(60 + rango_vector) + peso/(60 + rango_BM25)`, con posiciones desde 1 y aporte léxico cero para coincidencias ausentes. Un identificador de letras y dígitos separado por guion eleva el peso de 1,25 a 3. Con 1,25 fijo P6 quedaba tercera. Es un ajuste sobre el conjunto de desarrollo que debe probarse con consultas nuevas en PE6.
- `Assistant.responder(entrada)` toma la Entrada de PE2. El rol queda ligado al servicio, fuera del prompt. La CLI simula una sesión de cada rol y no autentica personas. En producción el servicio debe obtener el rol de la identidad autenticada. El campo contexto libre de PE2 se excluye. El modelo elige una frase de un fragmento autorizado o se abstiene. Se verifica la coincidencia literal, el código y la procedencia. Esta validación no garantiza por sí sola la pertinencia semántica.
- `SalidaRAG` extiende la Salida de PE2 con respuesta extractiva y fuentes tipadas. La lectura con evidencia no requiere aprobación. Si faltan datos o la cita no se valida, responde con `requiere_humano=true` y fuentes vacías. El motor de propuestas de PE2 conserva la revisión humana obligatoria. La recuperación nunca crea tareas.
- Los tests locales usan ChromaDB en memoria, vectores de prueba y un proveedor controlado que intenta devolver una fuente privada. La prueba integral usa el proveedor real para diez consultas y dos controles de denegación. La auditoría contrasta cada fragmento enviado con su texto y permisos originales, las citas devueltas con el documento esperado y los dos casos negativos con la abstención. No es una garantía de seguridad fuera de la muestra.

### Evidencias y lectura de resultados

[Preguntas](casos/preguntas.json) · [Ingesta](docs/pe3/ingesta.txt) · [Tests](docs/pe3/tests.txt) · [Rankings](docs/pe3/medicion.json) · [Solicitudes, respuestas y tokens](docs/pe3/respuestas.json) · [Auditoría](docs/pe3/auditoria.txt).

La unidad de recuperación es el fragmento. Se cuenta un acierto cuando uno de los dos primeros pertenece al documento esperado. En [rankings.txt](docs/pe3/rankings.txt) las tres posiciones corresponden a vector, BM25 e híbrida, seguidas de las dos listas de fragmentos de vector e híbrida. Los identificadores indican documento, sección y ventana desde 1. P7 y P8 carecen de documento y se evalúan por separado. P9 y P10 se miden con el responsable y se repiten con el colaborador fuera del denominador.

| Variante | Ventana y solape en palabras | Fragmentos | Vector | BM25 | Híbrida | Cita íntegra en top 2 |
|---|---|---:|---:|---:|---:|---:|
| A | 32 y 6 | 33 | 6/8 | 8/8 | 8/8 | 7/8 |
| B | 96 y 12 | 15 | 6/8 | 8/8 | 8/8 | 8/8 |

Ambas variantes recuperan 8 documentos en 10 preguntas. El criterio de desempate es retrospectivo. Se buscó cada cita verificada de B en los dos fragmentos recuperados por cada variante. A corta la frase de P2. En B todas las secciones caben en una ventana, por lo que el solape configurado no se activa. La muestra favorece las coincidencias literales. No demuestra que la combinación supere a BM25 en general.

Para el volumen actual es viable puntuar todos los fragmentos permitidos en memoria. Con varias empresas y mayor concurrencia, medir latencia, costo y aislamiento antes de migrar a [Pinecone con un espacio por cliente](https://docs.pinecone.io/guides/data/implement-multitenancy). Conservar los permisos por rol en cada espacio y reemplazar el barrido léxico por un índice filtrable.
