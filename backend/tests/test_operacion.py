"""Operación y capacidad (fase 4 de 2.14.0): tope de contraseñas a la vez
(D-95), aviso de disco lleno en /api/health y comprobación de copias (W-18).

Servidor local y BD temporal con datos sintéticos.
"""
import http.client
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import namedtuple
from unittest import mock

_tmpdir = tempfile.mkdtemp()
os.environ["NEVERRED_DB"] = os.path.join(_tmpdir, "neverred.db")
os.environ["NEVERRED_FAST_HASH"] = "1"
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-pruebas-de-neverred-0123456789"

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import auth  # noqa: E402
import backup  # noqa: E402
import config  # noqa: E402
import ratelimit  # noqa: E402
import server  # noqa: E402
from demo import demo_data  # noqa: E402


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        ratelimit._rate.clear()

    def call(self, method, path, body=None, token=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        hdrs = {"Content-Type": "application/json"}
        if token:
            hdrs["Authorization"] = "Bearer " + token
        con.request(method, path, json.dumps(body) if body is not None else None, hdrs)
        res = con.getresponse()
        raw = res.read()
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, data

    def register(self, email):
        st, data = self.call("POST", "/api/register",
                             {"name": "Ana", "email": email, "password": "secreta123"})
        self.assertEqual(st, 201)
        return data["token"]


class TopeContrasenasTest(Base):
    def test_ocupado_responde_503_sin_abrir_sesion(self):
        self.register("ocupada@t.local")
        slots = threading.BoundedSemaphore(1)
        slots.acquire()  # otra contraseña ocupa el único hueco
        with mock.patch.object(auth, "_hash_slots", slots), \
                mock.patch.object(auth, "HASH_WAIT", 0.2):
            st, data = self.call("POST", "/api/login",
                                 {"email": "ocupada@t.local", "password": "secreta123"})
            self.assertEqual(st, 503)
            self.assertIn("ocupado", data["error"])
            self.assertNotIn("token", data)
            st, _ = self.call("POST", "/api/register",
                              {"name": "B", "email": "nueva@t.local", "password": "secreta123"})
            self.assertEqual(st, 503)
            slots.release()
            st, data = self.call("POST", "/api/login",
                                 {"email": "ocupada@t.local", "password": "secreta123"})
            self.assertEqual(st, 200)
        con = server.db()
        self.assertIsNone(con.execute("SELECT id FROM users WHERE email = 'nueva@t.local'"
                                      ).fetchone(), "el 503 dejó una cuenta a medias")
        con.close()

    def test_ocupado_no_es_contrasena_incorrecta(self):
        stored = auth.hash_password("secreta123")
        slots = threading.BoundedSemaphore(1)
        slots.acquire()
        with mock.patch.object(auth, "_hash_slots", slots), \
                mock.patch.object(auth, "HASH_WAIT", 0.05):
            with self.assertRaises(auth.ServerBusy):
                auth.verify_password("secreta123", stored)
        self.assertTrue(auth.verify_password("secreta123", stored))
        self.assertFalse(auth.verify_password("otra", stored))
        self.assertFalse(auth.verify_password("x", "basura"))
        self.assertFalse(auth.verify_password("x", "pbkdf2$1$00$ñ"))

    def test_como_mucho_un_calculo_por_hueco(self):
        active, peak, lock = [0], [0], threading.Lock()
        real = auth.hashlib.pbkdf2_hmac

        def slow(*args):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            with lock:
                active[0] -= 1
            return real(*args)
        with mock.patch.object(auth, "_hash_slots", threading.BoundedSemaphore(2)), \
                mock.patch.object(auth.hashlib, "pbkdf2_hmac", slow):
            threads = [threading.Thread(target=auth.hash_password, args=("x" * 8,))
                       for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(peak[0], 2)

    def test_un_hueco_por_nucleo(self):
        self.assertEqual(auth.HASH_SLOTS, max(2, os.cpu_count() or 2))


Usage = namedtuple("Usage", "total used free")


class DiscoTest(Base):
    def health(self, free=None, error=False):
        def fake(path):
            if error:
                raise OSError("sin acceso")
            return Usage(10 ** 12, 0, free)
        with mock.patch.object(server.shutil, "disk_usage", fake):
            return self.call("GET", "/api/health")

    def test_con_espacio(self):
        st, data = self.health(free=config.DISK_MIN_BYTES)
        self.assertEqual((st, data["ok"], data["disk"]), (200, True, "ok"))

    def test_disco_casi_lleno_en_el_servicio_publico(self):
        with mock.patch.object(config, "VERIFY_EMAIL", True):
            st, data = self.health(free=config.DISK_MIN_BYTES - 1)
        self.assertEqual((st, data["ok"], data["disk"]), (503, False, "low"))
        self.assertIn("version", data)

    def test_en_el_escritorio_sigue_respondiendo_200(self):
        # Los lanzadores usan /api/health para saber si el servidor arrancó.
        st, data = self.health(free=0)
        self.assertEqual((st, data["ok"], data["disk"]), (200, True, "low"))

    def test_sin_dato_de_disco_no_se_da_por_averiado(self):
        with mock.patch.object(config, "VERIFY_EMAIL", True):
            st, data = self.health(error=True)
        self.assertEqual((st, data["ok"], data["disk"]), (200, True, "ok"))


class EstadoDeLaCopiaTest(Base):
    def test_health_dice_como_fue_la_ultima_copia(self):
        """D-101: un fallo de la copia diaria solo se veía en el registro."""
        self.assertNotIn("backup", self.call("GET", "/api/health")[1], "sin copias automáticas")
        with mock.patch.object(server, "BACKUP_DIR", "/copias"):
            for state in ("pending", "ok", "failed"):
                with mock.patch.object(backup, "state", state):
                    st, data = self.call("GET", "/api/health")
                self.assertEqual((st, data["ok"], data["backup"]), (200, True, state))


class VerificarCopiaTest(Base):
    def make_copy(self):
        token = self.register("copia-%d@t.local" % time.time_ns())
        self.assertEqual(self.call("PUT", "/api/data", demo_data(), token=token)[0], 200)
        dest = tempfile.mkdtemp(dir=_tmpdir)
        return backup.create_backup(os.environ["NEVERRED_DB"], dest, keep=None)

    def run_cli(self, path):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, os.path.join(HERE, "backup.py"), "--verify", path],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_copia_buena(self):
        path = self.make_copy()
        with open(path, "rb") as f:
            before = f.read()
        report = backup.verify_backup(path)
        self.assertEqual(report["integrity"], "ok")
        self.assertGreaterEqual(report["users"], 1)
        self.assertGreaterEqual(report["ledgers"], 1)
        self.assertEqual((report["unreadable"], report["invalid"]), ([], []))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before, "--verify modificó la copia")
        res = self.run_cli(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Copia válida", res.stdout)
        self.assertNotIn("@t.local", res.stdout + res.stderr, "no imprime correos")

    def test_libro_ilegible_o_con_errores(self):
        path = self.make_copy()
        con = sqlite3.connect(path)
        ids = [r[0] for r in con.execute("SELECT user_id FROM user_data ORDER BY user_id")]
        bad = demo_data()
        bad["entries"][0]["lines"][0]["debit"] = 1  # descuadrado
        from money import api_data_to_blob, dump_blob
        con.execute("UPDATE user_data SET data = '{roto' WHERE user_id = ?", (ids[0],))
        con.execute("UPDATE user_data SET data = ? WHERE user_id = ?",
                    (dump_blob(api_data_to_blob(bad)), ids[-1]))
        con.commit()
        con.close()
        report = backup.verify_backup(path)
        self.assertEqual(report["unreadable"], [ids[0]])
        self.assertEqual(report["invalid"], [ids[-1]])
        res = self.run_cli(path)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("NO válida", res.stderr)

    def test_fichero_danado_o_inexistente(self):
        path = os.path.join(_tmpdir, "basura.db")
        with open(path, "wb") as f:
            f.write(b"esto no es SQLite" * 100)
        res = self.run_cli(path)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("NO válida", res.stderr)
        res = self.run_cli(os.path.join(_tmpdir, "no-existe.db"))
        self.assertNotEqual(res.returncode, 0)


if __name__ == "__main__":
    unittest.main()
