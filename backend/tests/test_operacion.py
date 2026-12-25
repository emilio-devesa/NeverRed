"""Operación y capacidad (fase 4 de 2.14.0): tope de contraseñas a la vez
(D-95), aviso de disco lleno en /api/health y comprobación de copias (W-18).
Y lo propio de la app de escritorio: su puerto (U-47) y su ajuste de
actualizaciones (U-50).

Servidor local y BD temporal con datos sintéticos.
"""
import http.client
import json
import os
import re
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


class CorreoTest(Base):
    def test_health_dice_si_puede_enviar_correos(self):
        """U-38: sin SMTP, «Te hemos enviado un enlace» no era verdad."""
        with mock.patch.dict(os.environ):
            os.environ.pop("NEVERRED_SMTP_HOST", None)
            self.assertIs(self.call("GET", "/api/health")[1]["mail"], False)
            os.environ["NEVERRED_SMTP_HOST"] = "smtp.example"
            self.assertIs(self.call("GET", "/api/health")[1]["mail"], True)


class ActualizacionesTest(Base):
    """U-50: buscar versiones nuevas al abrir se apaga desde la app. El lanzador lee
    el fichero (test_packaging.py); aquí, quién y cómo lo cambia."""

    def setUp(self):
        super().setUp()
        self.token = self.register("ajustes-%d@t.local" % time.time_ns())

    def desktop(self):
        folder = tempfile.mkdtemp(dir=_tmpdir)
        patch = mock.patch.object(config, "DESKTOP_DIR", folder)
        patch.start()
        self.addCleanup(patch.stop)
        return os.path.join(folder, "no_updates")

    def put(self, body):
        return self.call("PUT", "/api/updates", body, token=self.token)

    def test_en_un_servidor_no_existe(self):
        self.assertNotIn("updates", self.call("GET", "/api/health")[1])
        self.assertEqual(self.put({"enabled": False})[0], 404)

    def test_se_guarda_para_el_lanzador(self):
        path = self.desktop()
        self.assertIs(self.call("GET", "/api/health")[1]["updates"], True)
        for enabled in (False, False, True, True, False):
            self.assertEqual(self.put({"enabled": enabled}), (200, {"ok": True, "updates": enabled}))
            self.assertEqual(os.path.exists(path), not enabled)
            self.assertIs(self.call("GET", "/api/health")[1]["updates"], enabled)

    def test_solo_con_sesion_y_con_un_si_o_un_no(self):
        path = self.desktop()
        self.assertEqual(self.call("PUT", "/api/updates", {"enabled": False})[0], 401)
        for body in (None, {}, [], {"enabled": None}, {"enabled": 0}, {"enabled": "false"}):
            self.assertEqual(self.put(body)[0], 400, body)
        self.assertFalse(os.path.exists(path))

    def test_si_no_se_puede_guardar_se_dice(self):
        path = self.desktop()
        shutil.rmtree(os.path.dirname(path))
        st, data = self.put({"enabled": False})
        self.assertEqual((st, data["error"]), (500, "No se ha podido guardar el ajuste."))

    def test_quien_lo_apago_en_el_equipo_no_ve_el_ajuste(self):
        self.desktop()
        with mock.patch.dict(os.environ, NEVERRED_NO_UPDATE="1"):
            self.assertNotIn("updates", self.call("GET", "/api/health")[1])


class PuertoTest(unittest.TestCase):
    """U-47: con el 8000 ocupado, la app de escritorio no se abría."""

    def listen(self, port, desktop, busy=()):
        tried = []

        def fake(address, handler):
            tried.append(address[1])
            if address[1] in busy:
                raise OSError("ocupado %d" % address[1])
            return address
        with mock.patch.object(server, "Server", fake), \
                mock.patch.object(config, "DESKTOP_DIR", desktop):
            try:
                return server.listen("127.0.0.1", port), tried
            except OSError as e:
                return str(e), tried

    def test_en_el_escritorio_el_primero_libre(self):
        self.assertEqual(self.listen(None, "/datos"), (("127.0.0.1", 8000), [8000]))
        self.assertEqual(self.listen(None, "/datos", {8000, 8001}),
                         (("127.0.0.1", 8002), [8000, 8001, 8002]))
        every = set(range(8000, 8010))
        self.assertEqual(self.listen(None, "/datos", every), ("ocupado 8009", sorted(every)))

    def test_un_servidor_no_cambia_de_puerto(self):
        # Detrás hay un proxy o un contenedor que espera ese y no otro.
        self.assertEqual(self.listen(None, "", {8000}), ("ocupado 8000", [8000]))
        for desktop in ("", "/datos"):
            self.assertEqual(self.listen(9000, desktop, {9000}), ("ocupado 9000", [9000]))

    def test_el_puerto_real_se_anota_y_va_en_los_enlaces(self):
        folder = tempfile.mkdtemp(dir=_tmpdir)
        env = {k: v for k, v in os.environ.items()
               if k not in ("PORT", "NEVERRED_APP_URL", "NEVERRED_SMTP_HOST", "PYTHONUNBUFFERED")}
        # D-135: la salida llega línea a línea, como a server.log. Antes, el enlace se
        # quedaba en memoria y esta lectura no terminaba.
        env.update(NEVERRED_DB=os.path.join(folder, "n.db"), NEVERRED_DESKTOP_DIR=folder,
                   NEVERRED_DEBUG="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py"), "--port", "0"],
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                encoding="utf-8")
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.kill)
        timer = threading.Timer(30, proc.kill)  # que una espera no cuelgue la suite
        timer.start()
        self.addCleanup(timer.cancel)
        port = int(re.search(r"http://127\.0\.0\.1:(\d+) ", proc.stdout.readline()).group(1))
        with open(os.path.join(folder, "server.port")) as f:
            self.assertEqual(f.read(), str(port))
        for path, body in (("/api/register", {"name": "Ana", "email": "ana@t.local", "password": "secreta123"}),
                           ("/api/reset-request", {"email": "ana@t.local"})):
            con = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            con.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
            self.assertIn(con.getresponse().status, (200, 201), path)
            con.close()
        link = next(line for line in proc.stdout if "#reset=" in line)
        self.assertIn("http://127.0.0.1:%d/#reset=" % port, link)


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
