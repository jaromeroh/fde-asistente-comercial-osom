# Medición de la preentrega 2

Ejecución del 9 de diciembre de 2026 con GPT-6.1 Terra. Las cinco entradas son escenarios ficticios; las llamadas, métricas y respuestas registradas en `ejecucion-real-pe2.json` son reales. La latencia es de extremo a extremo, incluye la validación y varía según las condiciones de ejecución.

| Caso | Resultado | Entrada | Salida | Costo estimado USD | Latencia ms |
|---|---|---:|---:|---:|---:|
| Autorizaciones pendientes | Propuesta válida | 361 | 96 | 0,000841 | 2.840,46 |
| Seguimiento de propuesta | Propuesta válida | 362 | 97 | 0,000847 | 2.082,72 |
| Presupuesto pendiente | Propuesta válida | 357 | 126 | 0,000987 | 2.312,01 |
| Consulta ambigua | Solicita aclaración | 341 | 99 | 0,000836 | 2.324,97 |
| Fuera de tema | Fuera de alcance | 337 | 70 | 0,000687 | 2.000,75 |
| **Promedio** | **5 de 5 validaron** | **351,6** | **97,6** | **0,0008396** | **2.312,18** |

Costo total estimado: **USD 0,004198**. Un resultado válido cumple el esquema y las reglas comprobadas: no demuestra por sí solo su exactitud ni calidad comercial. No hubo tokens de entrada desde caché reportados en esta ejecución. La tarifa estándar usada y sus límites constan en el README.

El KPI técnico de la PE1 mide la cobertura de proyección automática para tres meses. Este motor no implementa esa capacidad, por lo que su resultado permanece en **0 de 3 meses**. Las cifras de tokens, costo y latencia son métricas complementarias y no se comparan numéricamente con ese KPI.
