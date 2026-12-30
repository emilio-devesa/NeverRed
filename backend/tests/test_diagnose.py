"""CLI de diagnóstico (D-11a): solo lectura, códigos de salida y formatos."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diagnose_data  # noqa: E402

CLEAN = {
    "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
    "entries": [{"id": "e1", "date": "2026-01-15", "desc": "Apertura",
                 "lines": [{"accountId": "a1", "debit": 100.5, "credit": 0},
                           {"accountId": "a1", "debit": 0, "credit": 100.5}]}],
    "seq": 2,
    "budgets": {"a1": 1000},
    "recurring": [],
}

BROKEN = {
    "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
    "entries": [
        {"id": "e1", "date": "2026-01-15", "desc": "Uno",
         "lines": [{"accountId": "a1", "debit": 1.005, "credit": 0},
                   {"accountId": "a1", "debit": 0, "credit": 1.005}]},
        {"id": "e1", "date": "2026-01-16", "desc": "Dos",
         "lines": [{"accountId": "a1", "debit": 99.99, "credit": 0},
                   {"accountId": "a1", "debit": 0, "credit": 100}]},
    ],
    "seq": 3,
}


_tmpdir = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


def make_db(rows):
    tmp = tempfile.mkdtemp(dir=_tmpdir)
    path = os.path.join(tmp, "neverred.db")
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE user_data (user_id INTEGER PRIMARY KEY,"
        " data TEXT NOT NULL, updated_at INTEGER NOT NULL,"
        " etag TEXT NOT NULL DEFAULT '')")
    for user_id, data in rows.items():
        con.execute(
            "INSERT INTO user_data (user_id, data, updated_at, etag)"
            " VALUES (?,?,?,?)",
            (user_id, json.dumps(data), 0, "x"))
    con.commit()
    con.close()
    return tmp, path


def read_rows(path):
    con = sqlite3.connect(path)
    try:
        return {row[0]: row[1] for row in con.execute(
            "SELECT user_id, data FROM user_data")}
    finally:
        con.close()


def digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class DiagnoseCase(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["diagnose_data.py"] + list(argv)), \
                contextlib.redirect_stdout(out):
            code = diagnose_data.main()
        return code, out.getvalue()

    def test_datos_limpios(self):
        tmp, path = make_db({1: CLEAN})
        before = digest(path)
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 0)
        self.assertIn("usuario 1: schema=1", out)
        self.assertNotIn("requiere atención", out)
        self.assertEqual(digest(path), before)

    def test_con_hallazgos_devuelve_1(self):
        tmp, path = make_db({1: BROKEN})
        before = digest(path)
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 1)
        self.assertIn("ID duplicado entry 'e1'", out)
        self.assertIn("subcéntimo entry 'e1'", out)
        self.assertIn("descuadre asiento 'e1'", out)
        self.assertIn("Solo lectura", out)
        self.assertEqual(digest(path), before)
        self.assertEqual(sorted(os.listdir(tmp)), ["neverred.db"])

    def test_formato_json(self):
        tmp, path = make_db({1: BROKEN, 2: CLEAN})
        out = io.StringIO()
        with mock.patch.object(
                sys, "argv",
                ["diagnose_data.py", "--db", path, "--format", "json"]), \
                contextlib.redirect_stdout(out):
            code = diagnose_data.main()
        self.assertEqual(code, 1)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["source"], path)
        self.assertEqual([r["user_id"] for r in payload["results"]], [1, 2])
        self.assertFalse(payload["results"][0]["ok"])
        self.assertTrue(payload["results"][1]["ok"])

    def test_filtro_de_usuario(self):
        tmp, path = make_db({1: BROKEN, 2: CLEAN})
        code, out = self.run_cli("--db", path, "--user", "2")
        self.assertEqual(code, 0)
        self.assertIn("usuario 2", out)
        self.assertNotIn("usuario 1", out)

    def test_json_export(self):
        tmp, path = make_db({})
        export = os.path.join(tmp, "export.json")
        with open(export, "w", encoding="utf-8") as fh:
            json.dump(BROKEN, fh)
        before = digest(export)
        code, out = self.run_cli("--json", export)
        self.assertEqual(code, 1)
        self.assertIn("subcéntimo", out)
        self.assertEqual(digest(export), before)
        code, out = self.run_cli("--json", export, "--format", "json")
        payload = json.loads(out)
        self.assertEqual(payload["source"], export)
        self.assertFalse(payload["results"][0]["ok"])

    def test_db_inexistente(self):
        with mock.patch.object(
                sys, "argv", ["diagnose_data.py", "--db", "/no/existe.db"]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                diagnose_data.main()
        self.assertIn("No existe", str(ctx.exception))

    def test_json_inexistente(self):
        with mock.patch.object(
                sys, "argv",
                ["diagnose_data.py", "--json", "/no/existe.json"]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                diagnose_data.main()
        self.assertIn("No existe", str(ctx.exception))

    def test_json_ilegible_en_bd(self):
        tmp, path = make_db({1: CLEAN})
        con = sqlite3.connect(path)
        con.execute("UPDATE user_data SET data = ? WHERE user_id = 1",
                    ("{no es json",))
        con.commit()
        con.close()
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 1)
        self.assertIn("JSON ilegible", out)

    def test_sin_filas(self):
        tmp, path = make_db({})
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 0)
        self.assertIn("Sin filas de datos", out)

    def test_formato_v2_con_descuadre(self):
        blob = json.loads(json.dumps(CLEAN))
        blob["schema_version"] = 2
        blob["entries"][0]["lines"][0]["debit"] = 10050
        blob["entries"][0]["lines"][1]["credit"] = 10050
        blob["budgets"] = {"a1": 100000}
        tmp, path = make_db({1: blob})
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 0)
        self.assertIn("schema=2", out)


if __name__ == "__main__":
    unittest.main()
