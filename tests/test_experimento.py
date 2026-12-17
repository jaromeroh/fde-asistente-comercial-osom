"""Controles sin red de los resultados registrados y del costo por consulta."""
import unittest

from src.comparar import compare, read, replay, usage
from src.experimento import CONTROLS
from src.ingesta import DOCUMENTS, ROOT, chunks

FOLDER = ROOT / "docs/pe3/ab"


class ComparisonTests(unittest.TestCase):
    def test_reproduccion_de_las_24_consultas(self):
        stats = compare(FOLDER)
        self.assertEqual(stats, read(FOLDER / "resumen.json"))
        for group in stats.values():
            self.assertEqual(len(group["preguntas"]), 10)
            self.assertEqual(len(group["controles"]), 2)
            self.assertTrue(all(r["acierto"] for r in group["controles"]))
            self.assertEqual(group["oficial"]["hibrida"]["hit2"], 8)
            self.assertEqual(group["oficial"]["vector"]["hit2"], 6)

    def test_auditoria_falla_si_se_inyecta_un_documento_restringido(self):
        blocks = {key: (body, meta) for key, body, meta in chunks(DOCUMENTS, "B")}
        for case in CONTROLS:
            record = read(FOLDER / f"B-{case['id']}-comercial.json")
            record["llamadas"][0]["entrada"]["fragmentos"][0]["texto"] = "Dato ajeno a la fuente"
            with self.assertRaisesRegex(ValueError, "Contexto"):
                replay(record, case, blocks)
            record = read(FOLDER / f"B-{case['id']}-comercial.json")
            record["rankings"]["vector"].append("margen:1:1")
            with self.assertRaisesRegex(ValueError, "Corpus vectorial"):
                replay(record, case, blocks)

    def test_consumo_sin_doble_conteo_de_cache(self):
        calls = [{"respuesta": {"input_tokens": 100, "cached_tokens": 20, "output_tokens": 10}}]
        self.assertAlmostEqual(usage(calls)["usd"], 131 / 1e6)
        calls[0]["respuesta"]["cached_tokens"] = None
        with self.assertRaises(ValueError):
            usage(calls)
