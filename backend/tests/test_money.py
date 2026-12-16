"""Formato monetario: céntimos exactos, rechazo de subcéntimos y round-trip."""
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from money import (  # noqa: E402
    MAX_CENTS,
    SCHEMA_VERSION,
    AmountError,
    api_amount,
    api_data_to_blob,
    blob_to_api,
    cents_of,
    decimal_places,
    dump_blob,
    parse_json,
    parse_json_exact,
)

API_DATA = {
    "accounts": [{"id": "a1", "name": "Banco", "type": "Activo"}],
    "entries": [{"id": "e1", "date": "2026-01-15", "desc": "Apertura",
                 "lines": [{"accountId": "a1", "debit": 25.5, "credit": 0},
                           {"accountId": "a1", "debit": 0, "credit": 25.5}]}],
    "seq": 2,
    "currency": "EUR",
    "budgets": {"a1": 100.25},
    "recurring": [{"id": "r1", "desc": "Alquiler", "day": 5,
                   "lines": [{"accountId": "a1", "debit": 850, "credit": 0},
                             {"accountId": "a1", "debit": 0, "credit": 850}]}],
}


class CentsTest(unittest.TestCase):
    def test_conversion_exacta(self):
        self.assertEqual(cents_of(25.5), 2550)
        self.assertEqual(cents_of("7.50"), 750)
        self.assertEqual(cents_of(Decimal("0.01")), 1)
        self.assertEqual(cents_of(-1), -100)
        self.assertEqual(cents_of("0.00"), 0)

    def test_rechaza_mas_de_dos_decimales(self):
        for value in (1.005, 2.675, 0.004, "1.001", Decimal("0.0001")):
            with self.assertRaises(AmountError, msg=value):
                cents_of(value)

    def test_rechaza_invalidos(self):
        for value in (True, False, float("nan"), float("inf"), "-inf", "", None,
                      "abc", [1]):
            with self.assertRaises(AmountError, msg=value):
                cents_of(value)

    def test_rechaza_textos_que_nadie_escribiria(self):
        for value in ("1e3", "1E3", "1_000", "١٢", "+5", ".5", "5.", "0x10",
                      "1 000", "1,5", Decimal("1e300000"), 10 ** 5000, "9" * 100000):
            with self.assertRaises(AmountError):
                cents_of(value)

    def test_maximo_exacto_de_ida_y_vuelta(self):
        self.assertEqual(cents_of("9999999999999.99"), MAX_CENTS)
        self.assertEqual(cents_of(api_amount(MAX_CENTS)), MAX_CENTS)
        text = json.dumps({"x": api_amount(MAX_CENTS)})
        self.assertEqual(cents_of(parse_json_exact(text)["x"]), MAX_CENTS)
        for value in ("10000000000000", "10000000000000.00", 10 ** 13, -10 ** 13):
            with self.assertRaises(AmountError):
                cents_of(value)

    def test_json_acotado(self):
        for parse in (parse_json, parse_json_exact):
            self.assertEqual(parse('{"n": 12345678901234567890}')["n"],
                             12345678901234567890)
            for text in ("9" * 200000, "1e300000", "NaN", "Infinity", "-Infinity"):
                with self.assertRaises(ValueError):
                    parse('{"n": %s}' % text)

    def test_decimales_significativos(self):
        self.assertEqual(decimal_places("1.230"), 2)
        self.assertEqual(decimal_places("1.004"), 3)
        self.assertEqual(decimal_places("1000"), 0)
        self.assertEqual(decimal_places("1E+3"), 0)

    def test_parse_exacto_conserva_el_texto(self):
        data = parse_json_exact('{"x": 1.005, "y": 2.675}')
        self.assertEqual(data["x"], Decimal("1.005"))
        self.assertEqual(data["y"], Decimal("2.675"))


class BlobRoundTripTest(unittest.TestCase):
    def test_api_a_blob_y_vuelta(self):
        blob = api_data_to_blob(API_DATA)
        self.assertEqual(blob["schema_version"], SCHEMA_VERSION)
        self.assertEqual(blob["entries"][0]["lines"][0]["debit"], 2550)
        self.assertEqual(blob["budgets"]["a1"], 10025)
        self.assertEqual(blob["recurring"][0]["lines"][1]["credit"], 85000)
        self.assertNotIn("schema_version", blob_to_api(blob))
        api = blob_to_api(blob)
        self.assertEqual(api["entries"][0]["lines"][0]["debit"], 25.5)
        self.assertEqual(api["budgets"]["a1"], 100.25)
        self.assertEqual(api["recurring"][0]["lines"][0]["debit"], 850.0)

    def test_v1_pasa_sin_cambios(self):
        legacy = {"accounts": [], "entries": [], "seq": 1}
        self.assertEqual(blob_to_api(legacy), legacy)

    def test_dump_canonico(self):
        blob = api_data_to_blob(API_DATA)
        self.assertEqual(dump_blob(blob), dump_blob(api_data_to_blob(API_DATA)))
        parsed = json.loads(dump_blob(blob))
        self.assertEqual(parsed["entries"][0]["lines"][0]["debit"], 2550)

    def test_api_amount(self):
        self.assertEqual(api_amount(2550), 25.5)
        self.assertEqual(api_amount(1), 0.01)
        self.assertEqual(api_amount(0), 0.0)

    def test_blob_con_version_desconocida(self):
        with self.assertRaises(AmountError):
            blob_to_api({"schema_version": 3})


if __name__ == "__main__":
    unittest.main()
