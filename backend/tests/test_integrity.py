"""Diagnóstico de integridad: duplicados, subcéntimos, descuadres y reparación."""
import copy
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation import validate_data  # noqa: E402
from integrity import (  # noqa: E402
    analyze_data,
    fix_entry_balance,
    has_blocking_findings,
    repair_duplicate_ids,
)

CLEAN_V1 = {
    "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
    "entries": [{"id": "e1", "date": "2026-01-15", "desc": "Apertura",
                 "lines": [{"accountId": "a1", "debit": 100.5, "credit": 0},
                           {"accountId": "a1", "debit": 0, "credit": 100.5}]}],
    "seq": 2,
    "budgets": {"a1": 1000},
    "recurring": [],
}


def v1(**changes):
    data = copy.deepcopy(CLEAN_V1)
    data.update(changes)
    return data


class LoQueElServidorRechazaTest(unittest.TestCase):
    """D-71: el diagnóstico no puede dar por bueno lo que no se guarda."""

    def _casos(self):
        def entry(**changes):
            e = copy.deepcopy(CLEAN_V1["entries"][0])
            e.update(changes)
            return v1(entries=[e])

        def recurring(**changes):
            r = {"id": "r1", "desc": "Alquiler", "day": 5,
                 "lines": copy.deepcopy(CLEAN_V1["entries"][0]["lines"])}
            r.update(changes)
            return v1(recurring=[r])
        one = [{"accountId": "a1", "debit": 1, "credit": 0}]
        skew = one + [{"accountId": "a1", "debit": 0, "credit": 2}]
        other = [{"accountId": "zz", "debit": 1, "credit": 0},
                 {"accountId": "a1", "debit": 0, "credit": 1}]
        account = CLEAN_V1["accounts"][0]
        return {
            "recurrente descuadrado": (recurring(lines=skew), "recurring", "r1"),
            "recurrente con día 31": (recurring(day=31), "recurring", "r1"),
            "recurrente con céntimos de más": (recurring(lines=[
                {"accountId": "a1", "debit": 1.005, "credit": 0},
                {"accountId": "a1", "debit": 0, "credit": 1.005}]), "recurring", "r1"),
            "cuenta inexistente": (entry(lines=other), "entries", "e1"),
            "fecha imposible": (entry(date="2026-02-30"), "entries", "e1"),
            "sin líneas": (entry(lines=[]), "entries", "e1"),
            "una línea": (entry(lines=one + [dict(one[0], debit=0)]), "entries", "e1"),
            "tipo de cuenta": (v1(accounts=[dict(account, type="Otro")]), "accounts", "a1"),
            "cuenta sin nombre": (v1(accounts=[dict(account, name=" ")]), "accounts", "a1"),
            "divisa": (v1(currency="euros"), None, None),
            "secuencia": (v1(seq=0), None, None),
        }

    def test_todo_lo_rechazado_aparece_y_dice_donde(self):
        for name, (data, field, item_id) in self._casos().items():
            with self.subTest(name):
                self.assertIsNotNone(validate_data(copy.deepcopy(data)))
                before = copy.deepcopy(data)
                report = analyze_data(data)
                self.assertEqual(data, before, "el diagnóstico es de solo lectura")
                self.assertFalse(report["ok"])
                found = report["invalid_content"] or report["unbalanced_entries"]
                self.assertEqual(len(found), 1, found)
                if field:
                    self.assertEqual(found[0].get("field", "entries"), field)
                    self.assertEqual(found[0]["id"], item_id)

    def test_formato_interno_en_centimos(self):
        blob = v1(schema_version=2)
        for line in blob["entries"][0]["lines"]:
            line["debit"], line["credit"] = int(line["debit"] * 100), int(line["credit"] * 100)
        self.assertTrue(analyze_data(blob)["ok"])
        blob["entries"][0]["date"] = "2026-13-01"
        self.assertEqual(analyze_data(blob)["invalid_content"][0]["id"], "e1")

    def test_una_exportacion_se_lee_en_decimales(self):
        self.assertTrue(analyze_data(v1(schema_version=2, amount_unit="decimal"))["ok"])

    def test_lo_que_se_corrige_al_entrar_no_alarma(self):
        data = v1()
        del data["entries"][0]["desc"]
        self.assertTrue(analyze_data(data)["ok"])


class AnalyzeTest(unittest.TestCase):
    def test_datos_limpios(self):
        report = analyze_data(copy.deepcopy(CLEAN_V1))
        self.assertTrue(report["ok"])
        self.assertEqual(report["schema_version"], 1)
        self.assertFalse(report["unsupported_schema"])

    def test_datos_vacios_no_son_invalidos(self):
        report = analyze_data({})
        self.assertTrue(report["ok"])
        self.assertEqual(report["invalid_structure"], [])

    def test_duplicados_de_cuentas_asientos_y_recurrentes(self):
        data = v1()
        data["accounts"].append(dict(data["accounts"][0]))
        data["entries"].append(copy.deepcopy(data["entries"][0]))
        rec = {"id": "r1", "desc": "Alquiler", "day": 5,
               "lines": [{"accountId": "a1", "debit": 10, "credit": 0},
                         {"accountId": "a1", "debit": 0, "credit": 10}]}
        data["recurring"] = [rec, copy.deepcopy(rec)]
        report = analyze_data(data)
        kinds = sorted(item["kind"] for item in report["duplicate_ids"])
        self.assertEqual(kinds, ["account", "entry", "recurring"])
        entry = [i for i in report["duplicate_ids"] if i["kind"] == "entry"][0]
        self.assertEqual(entry["id"], "e1")
        self.assertEqual(entry["indexes"], [0, 1])
        self.assertFalse(report["ok"])

    def test_subcentimos_sin_redondeo_silencioso(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = 1.005
        data["entries"][0]["lines"][1]["credit"] = 1.005
        report = analyze_data(data)
        self.assertFalse(report["ok"])
        subcent = report["subcent_amounts"]
        self.assertEqual(len(subcent), 2)
        self.assertEqual(subcent[0]["amount"], "1.005")
        self.assertEqual(subcent[0]["cents_down"], 100)
        self.assertEqual(subcent[0]["cents_up"], 101)
        self.assertEqual(subcent[0]["entry_index"], 0)
        self.assertEqual(subcent[0]["line"], 0)
        self.assertEqual(subcent[0]["field"], "debit")

    def test_subcentimo_en_presupuesto(self):
        report = analyze_data(v1(budgets={"a1": 10.0001}))
        self.assertFalse(report["ok"])
        self.assertEqual(report["subcent_amounts"][0]["kind"], "budget")

    def test_descuadre_con_comparacion_exacta(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = 0.1
        data["entries"][0]["lines"][1]["credit"] = 0.3
        data["entries"][0]["lines"].append(
            {"accountId": "a1", "debit": 0.2, "credit": 0})
        report = analyze_data(data)
        self.assertEqual(report["unbalanced_entries"], [])
        self.assertTrue(report["ok"])

    def test_descuadre_real(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = 1.10
        data["entries"][0]["lines"][1]["credit"] = 1.00
        report = analyze_data(data)
        self.assertEqual(len(report["unbalanced_entries"]), 1)
        finding = report["unbalanced_entries"][0]
        self.assertEqual(finding["id"], "e1")
        self.assertEqual(finding["debit"], "1.1")
        self.assertEqual(finding["credit"], "1")
        self.assertEqual(finding["difference"], "0.1")

    def test_importes_negativos(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = -1
        data["budgets"] = {"a1": -5}
        report = analyze_data(data)
        self.assertEqual(len(report["invalid_amounts"]), 2)
        self.assertTrue(has_blocking_findings(report))

    def test_version_v2_requiere_enteros(self):
        blob = {
            "schema_version": 2,
            "accounts": [{"id": "a1", "name": "Banco", "type": "Activo"}],
            "entries": [{"id": "e1", "date": "2026-01-15", "desc": "x",
                         "lines": [{"accountId": "a1", "debit": 100, "credit": 0},
                                   {"accountId": "a1", "debit": 0, "credit": 100}]}],
            "budgets": {"a1": 1000},
            "seq": 2,
        }
        report = analyze_data(blob)
        self.assertTrue(report["ok"])
        self.assertEqual(report["schema_version"], 2)
        blob["entries"][0]["lines"][0]["debit"] = 1.5
        report = analyze_data(blob)
        self.assertFalse(report["ok"])
        self.assertEqual(len(report["invalid_amounts"]), 1)
        self.assertIn("céntimos", report["invalid_amounts"][0]["error"])

    def test_version_desconocida(self):
        for version in (3, 0, -1, "2", 2.0, True):
            data = v1(schema_version=version)
            report = analyze_data(data)
            self.assertTrue(report["unsupported_schema"], version)
            self.assertFalse(report["ok"])
            self.assertTrue(has_blocking_findings(report))

    def test_estructura_invalida(self):
        report = analyze_data(v1(entries="no-es-lista"))
        self.assertEqual(len(report["invalid_structure"]), 1)
        self.assertTrue(has_blocking_findings(report))

    def test_no_es_objeto(self):
        report = analyze_data([1, 2])
        self.assertFalse(report["ok"])
        self.assertEqual(report["invalid_structure"][0]["reason"],
                         "El dato no es un objeto.")

    def test_has_blocking_excluye_subcentimos_y_descuadres(self):
        data = v1()
        data["budgets"] = {"a1": 1.001}
        self.assertFalse(has_blocking_findings(analyze_data(data)))
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = 9
        data["entries"][0]["lines"][1]["credit"] = 8
        self.assertFalse(has_blocking_findings(analyze_data(data)))

    def test_numeros_como_texto(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = "10.50"
        data["entries"][0]["lines"][1]["credit"] = "10.50"
        self.assertTrue(analyze_data(data)["ok"])


class RepairTest(unittest.TestCase):
    def test_repara_asientos_con_sufijo_determinista(self):
        data = v1()
        data["entries"].append(copy.deepcopy(data["entries"][0]))
        fixed, changes = repair_duplicate_ids(data)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["old"], "e1")
        self.assertEqual(changes[0]["new"], "e1-r2")
        self.assertEqual(fixed["entries"][0]["id"], "e1")
        self.assertEqual(fixed["entries"][1]["id"], "e1-r2")
        self.assertEqual(data["entries"][1]["id"], "e1")  # no muta la entrada
        self.assertTrue(analyze_data(fixed)["ok"])

    def test_sufijo_libre_si_ya_existe(self):
        data = v1()
        data["entries"].append(copy.deepcopy(data["entries"][0]))
        data["entries"].append(copy.deepcopy(data["entries"][0]))
        data["entries"].append({"id": "e1-r2", "date": "2026-01-17",
                                "desc": "x",
                                "lines": [{"accountId": "a1", "debit": 1,
                                           "credit": 0},
                                          {"accountId": "a1", "debit": 0,
                                           "credit": 1}]})
        fixed, changes = repair_duplicate_ids(data)
        ids = [item["id"] for item in fixed["entries"]]
        self.assertEqual(len(set(ids)), len(ids))
        # e1-r2 ya existía: se reserva y los duplicados usan e1-r3 y e1-r4.
        self.assertIn("e1-r2", ids)
        self.assertEqual(sorted(c["new"] for c in changes),
                         ["e1-r3", "e1-r4"])

    def test_no_toca_cuentas_ni_recurrentes_sin_id(self):
        data = v1()
        data["accounts"].append(dict(data["accounts"][0]))
        data["recurring"] = [{"desc": "sin id", "day": 1, "lines": []}]
        fixed, changes = repair_duplicate_ids(data)
        self.assertEqual(changes, [])
        self.assertEqual(len(fixed["accounts"]), 2)
        self.assertNotIn("id", fixed["recurring"][0])

    def test_fix_entry_balance(self):
        data = v1()
        self.assertTrue(fix_entry_balance(data))
        data["entries"][0]["lines"][0]["debit"] = 200
        self.assertFalse(fix_entry_balance(data))
        data["entries"][0]["lines"][0]["debit"] = float("nan")
        self.assertFalse(fix_entry_balance(data))

    def test_importes_decimales_no_pasan_por_float(self):
        data = v1()
        data["entries"][0]["lines"][0]["debit"] = Decimal("0.1")
        data["entries"][0]["lines"][1]["credit"] = Decimal("0.1")
        self.assertTrue(analyze_data(data)["ok"])


class MaximoTest(unittest.TestCase):
    def test_senala_importes_por_encima_del_maximo(self):
        """D-62: lo ya guardado se señala; no se convierte ni se oculta."""
        for version, amount in ((2, 10 ** 15), (1, 10 ** 13)):
            data = {"schema_version": version, "entries": [{"id": "e1", "lines": [
                {"accountId": "a", "debit": amount, "credit": 0},
                {"accountId": "b", "debit": 0, "credit": amount}]}]}
            report = analyze_data(data)
            self.assertFalse(report["ok"])
            self.assertIn("máximo", report["invalid_amounts"][0]["error"])


if __name__ == "__main__":
    unittest.main()
