"""Migración explícita al formato 2: dry-run, copia previa y resolución."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import migrate_data  # noqa: E402
from schema import etag_of  # noqa: E402

CLEAN = {
    "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
    "entries": [{"id": "e1", "date": "2026-01-15", "desc": "Apertura",
                 "lines": [{"accountId": "a1", "debit": 100.5, "credit": 0},
                           {"accountId": "a1", "debit": 0, "credit": 100.5}]}],
    "seq": 2,
    "budgets": {"a1": 1000},
    "recurring": [],
}


def copy_of(data):
    return json.loads(json.dumps(data))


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


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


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


class MigrateCase(unittest.TestCase):
    def run_cli(self, *argv, answers=None, tty=False):
        out = io.StringIO()
        stdin = FakeTTY("") if tty else io.StringIO("")
        args = ["migrate_data.py"] + list(argv)
        with mock.patch.object(sys, "argv", args), \
                mock.patch.object(sys, "stdin", stdin), \
                mock.patch("builtins.input",
                           side_effect=list(answers or [])), \
                contextlib.redirect_stdout(out):
            code = migrate_data.main()
        return code, out.getvalue()

    def test_dry_run_no_modifica_ni_crea_backup(self):
        tmp, path = make_db({1: CLEAN})
        before = digest(path)
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 0)
        self.assertIn("Dry-run de solo lectura", out)
        self.assertIn("Sin cambios", out)
        self.assertEqual(digest(path), before)
        self.assertEqual(sorted(os.listdir(tmp)), ["neverred.db"])

    def test_dry_run_detecta_subcentimos(self):
        data = copy_of(CLEAN)
        data["entries"][0]["lines"][0]["debit"] = 1.005
        data["entries"][0]["lines"][1]["credit"] = 1.005
        tmp, path = make_db({1: data})
        before = digest(path)
        code, out = self.run_cli("--db", path)
        self.assertEqual(code, 1)
        self.assertIn("subcéntimo", out)
        self.assertEqual(digest(path), before)

    def test_apply_migra_a_centimos_con_copia(self):
        tmp, path = make_db({1: CLEAN})
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("Copia previa", out)
        self.assertIn("migrado a formato 2", out)
        backups = os.path.join(tmp, "backups")
        names = os.listdir(backups)
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("neverred-"))
        self.assertTrue(names[0].endswith(".db"))
        self.assertEqual(
            stat.S_IMODE(os.stat(os.path.join(backups, names[0])).st_mode),
            0o600)
        blob = json.loads(read_rows(path)[1])
        self.assertEqual(blob["schema_version"], 2)
        self.assertEqual(blob["entries"][0]["lines"][0]["debit"], 10050)
        self.assertEqual(blob["entries"][0]["lines"][1]["credit"], 10050)
        self.assertEqual(blob["budgets"]["a1"], 100000)
        self.assertIsInstance(blob["entries"][0]["lines"][0]["debit"], int)
        con = sqlite3.connect(path)
        etag = con.execute("SELECT etag FROM user_data WHERE user_id = 1"
                           ).fetchone()[0]
        con.close()
        self.assertEqual(etag, etag_of(blob))
        self.assertNotEqual(etag, "x")

    def test_apply_es_idempotente(self):
        tmp, path = make_db({1: CLEAN})
        self.assertEqual(self.run_cli("--db", path, "--apply")[0], 0)
        migrated = read_rows(path)[1]
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("ya está en formato 2; no se toca", out)
        self.assertEqual(read_rows(path)[1], migrated)

    def test_subcentimos_sin_terminal_deja_intacto(self):
        data = copy_of(CLEAN)
        data["entries"][0]["lines"][0]["debit"] = 1.005
        data["entries"][0]["lines"][1]["credit"] = 1.005
        tmp, path = make_db({1: data})
        before = read_rows(path)[1]
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 1)
        self.assertIn("Sin terminal interactiva", out)
        self.assertIn("se deja intacto", out)
        self.assertEqual(read_rows(path)[1], before)

    def test_subcentimos_resueltos_por_terminal(self):
        data = copy_of(CLEAN)
        data["entries"][0]["lines"][0]["debit"] = 1.005
        data["entries"][0]["lines"][1]["credit"] = 1.005
        tmp, path = make_db({1: data})
        code, out = self.run_cli(
            "--db", path, "--apply", tty=True,
            answers=["e", "1.01", "e", "1.01"])
        self.assertEqual(code, 0, out)
        blob = json.loads(read_rows(path)[1])
        self.assertEqual(blob["entries"][0]["lines"][0]["debit"], 101)
        self.assertEqual(blob["entries"][0]["lines"][1]["credit"], 101)

    def test_subcentimo_se_puede_bajar_o_subir(self):
        data = copy_of(CLEAN)
        data["budgets"] = {"a1": 10.004}
        tmp, path = make_db({1: data})
        code, out = self.run_cli(
            "--db", path, "--apply", tty=True, answers=["d"])
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(read_rows(path)[1])["budgets"]["a1"], 1000)

    def test_subcentimo_invalido_reintenta(self):
        data = copy_of(CLEAN)
        data["budgets"] = {"a1": 10.004}
        tmp, path = make_db({1: data})
        code, out = self.run_cli(
            "--db", path, "--apply", tty=True,
            answers=["e", "10.0001", "e", "10.00"])
        self.assertEqual(code, 0, out)
        self.assertIn("máximo dos decimales", out)
        self.assertEqual(json.loads(read_rows(path)[1])["budgets"]["a1"], 1000)

    def test_cancelar_resolucion_deja_intacto(self):
        data = copy_of(CLEAN)
        data["budgets"] = {"a1": 10.004}
        tmp, path = make_db({1: data})
        before = read_rows(path)[1]
        code, out = self.run_cli(
            "--db", path, "--apply", tty=True, answers=["s"])
        self.assertEqual(code, 1)
        self.assertIn("resolución cancelada", out)
        self.assertEqual(read_rows(path)[1], before)

    def test_descuadre_se_ajusta_con_confirmacion(self):
        data = copy_of(CLEAN)
        data["entries"][0]["lines"][0]["debit"] = 100.5
        data["entries"][0]["lines"][1]["credit"] = 100
        tmp, path = make_db({1: data})
        code, out = self.run_cli(
            "--db", path, "--apply", tty=True, answers=["a"])
        self.assertEqual(code, 0, out)
        blob = json.loads(read_rows(path)[1])
        self.assertEqual(blob["entries"][0]["lines"][0]["debit"], 10050)
        self.assertEqual(blob["entries"][0]["lines"][1]["credit"], 10050)

    def test_duplicados_reparados_de_forma_determinista(self):
        data = copy_of(CLEAN)
        data["entries"].append(copy_of(data["entries"][0]))
        tmp, path = make_db({1: data})
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 0, out)
        self.assertIn("'e1' -> 'e1-r2'", out)
        blob = json.loads(read_rows(path)[1])
        self.assertEqual([e["id"] for e in blob["entries"]], ["e1", "e1-r2"])
        self.assertEqual(blob["entries"][1]["lines"][0]["debit"], 10050)

    def test_cuentas_duplicadas_bloquean_sin_tocar(self):
        data = copy_of(CLEAN)
        data["accounts"].append(copy_of(data["accounts"][0]))
        tmp, path = make_db({1: data})
        before = read_rows(path)[1]
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 1)
        self.assertIn("requiere revisión manual", out)
        self.assertEqual(read_rows(path)[1], before)

    def test_json_ilegible_no_se_toca(self):
        tmp, path = make_db({})
        con = sqlite3.connect(path)
        con.execute(
            "INSERT INTO user_data (user_id, data, updated_at, etag)"
            " VALUES (1, '{roto', 0, 'x')")
        con.commit()
        con.close()
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 1)
        self.assertIn("JSON ilegible", out)
        self.assertEqual(read_rows(path)[1], "{roto")

    def test_usuario_concreto(self):
        tmp, path = make_db({1: CLEAN, 2: copy_of(CLEAN)})
        original = read_rows(path)
        code, out = self.run_cli("--db", path, "--apply", "--user", "2")
        self.assertEqual(code, 0, out)
        rows = read_rows(path)
        self.assertEqual(rows[1], original[1])
        self.assertEqual(json.loads(rows[2])["schema_version"], 2)

    def test_informe_0600(self):
        tmp, path = make_db({1: CLEAN})
        report = os.path.join(tmp, "informe.txt")
        code, out = self.run_cli("--db", path, "--apply", "--report", report)
        self.assertEqual(code, 0, out)
        self.assertEqual(stat.S_IMODE(os.stat(report).st_mode), 0o600)
        with open(report, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("migrado a formato 2", text)
        self.assertIn("Integrity_check final: ok", text)

    def test_backup_dest_personalizado(self):
        tmp, path = make_db({1: CLEAN})
        dest = os.path.join(tmp, "copias")
        code, out = self.run_cli(
            "--db", path, "--apply", "--backup-dest", dest)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.isdir(dest))
        self.assertEqual(len(os.listdir(dest)), 1)
        self.assertFalse(os.path.isdir(os.path.join(tmp, "backups")))

    def test_v2_solo_repara_duplicados(self):
        blob = json.loads(json.dumps(CLEAN))
        blob["schema_version"] = 2
        blob["entries"] = [
            {"id": "e1", "date": "2026-01-15", "desc": "Uno",
             "lines": [{"accountId": "a1", "debit": 10050, "credit": 0},
                       {"accountId": "a1", "debit": 0, "credit": 10050}]},
            {"id": "e1", "date": "2026-01-16", "desc": "Dos",
             "lines": [{"accountId": "a1", "debit": 100, "credit": 0},
                       {"accountId": "a1", "debit": 0, "credit": 100}]},
        ]
        blob["budgets"] = {"a1": 100000}
        blob["seq"] = 2
        tmp, path = make_db({1: blob})
        code, out = self.run_cli("--db", path, "--apply")
        self.assertEqual(code, 0, out)
        result = json.loads(read_rows(path)[1])
        self.assertEqual(result["entries"][0]["lines"][0]["debit"], 10050)
        self.assertEqual(result["entries"][1]["lines"][0]["debit"], 100)
        self.assertEqual([e["id"] for e in result["entries"]], ["e1", "e1-r2"])

    def test_bd_danada_no_se_migra(self):
        """D-101: la copia previa se niega a dar por buena una BD dañada."""
        tmp, path = make_db({n: CLEAN for n in range(1, 400)})
        con = sqlite3.connect(path)
        page = con.execute("PRAGMA page_size").fetchone()[0]
        con.close()
        with open(path, "r+b") as f:
            f.seek(page * 5)
            f.write(b"\x55" * page)
        before = digest(path)
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli("--db", path, "--apply")
        self.assertIn("no se migra", str(ctx.exception))
        self.assertEqual(digest(path), before)
        self.assertEqual(os.listdir(os.path.join(tmp, "backups")), [])

    def test_bd_inexistente(self):
        with mock.patch.object(
                sys, "argv",
                ["migrate_data.py", "--db", "/no/existe.db", "--apply"]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                migrate_data.main()
        self.assertIn("No existe", str(ctx.exception))

    def test_sin_db(self):
        with mock.patch.dict(os.environ, {"NEVERRED_DB": ""}), \
                mock.patch.object(sys, "argv", ["migrate_data.py"]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                migrate_data.main()
        self.assertIn("Falta --db", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
