"""Operación y capacidad (fase 4 de 2.14.0): tope de contraseñas a la vez
(D-95), aviso de disco lleno en /api/health y comprobación de copias (W-18).
Y lo propio de la app de escritorio: su puerto (U-47), su ajuste de
actualizaciones (U-50) y el de las copias automáticas (N-23).

Servidor local y BD temporal con datos sintéticos.
"""
import http.client
import io
import json
import os
import re
import shutil
import socket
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
import routes_data  # noqa: E402
import server  # noqa: E402
import twofactor  # noqa: E402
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


class TurnoDeLosLibrosTest(Base):
    """S-70: doce libros de 9 MB a la vez ocupaban 1,9 GB, y bastaba con una cuenta."""

    def setUp(self):
        super().setUp()
        self.token = self.register("libros-%d@t.local" % time.time_ns())

    def book(self, entries=1):
        base = demo_data()
        return dict(base, seq=entries + 1, recurring=[], budgets={}, entries=[
            dict(base["entries"][0], id="e%d" % i, n=i) for i in range(1, entries + 1)])

    def turns(self, small=4, big=1, wait=0.2, limit=None):
        """Turnos propios, para no depender de otras pruebas. Devuelve los dos."""
        lanes = threading.BoundedSemaphore(small), threading.BoundedSemaphore(big)
        for name, value in (("_small_books", lanes[0]), ("_big_books", lanes[1]),
                            ("BOOK_WAIT", wait), ("BIG_BOOK", limit or routes_data.BIG_BOOK)):
            patch = mock.patch.object(routes_data, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        return lanes

    def heavy(self, snap):
        """Todo lo que lee o escribe un libro entero."""
        book = self.book()
        return [("GET", "/api/data", None), ("GET", "/api/diagnose", None),
                ("PUT", "/api/data", book),
                ("POST", "/api/data/snapshots", {"reason": "import"}),
                ("POST", "/api/data/snapshots", {"reason": "conflict", "data": book}),
                ("GET", "/api/data/snapshots/%d/download" % snap, None),
                ("POST", "/api/data/snapshots/%d/restore" % snap, {}),
                ("POST", "/api/telemetry", {"events": [{"event": "app_opened", "props": {}}]}),
                ("DELETE", "/api/data", {"current": "secreta123"})]

    def ask(self, method, path, body, token=None):
        """(código, cabeceras) con el If-Match que pide «restaurar»."""
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        con.request(method, path, json.dumps(body) if body is not None else None, {
            "Content-Type": "application/json", "Authorization": "Bearer " + (token or self.token),
            "If-Match": "*" if path.endswith("/restore") else ""})
        res = con.getresponse()
        res.read()
        con.close()
        return res.status, res.headers

    def ready(self):
        """Un libro guardado, una versión en el historial y el consentimiento dado."""
        self.assertEqual(self.call("PUT", "/api/data", self.book(), self.token)[0], 200)
        snap = self.call("POST", "/api/data/snapshots", {"reason": "import"}, self.token)[1]
        self.assertEqual(self.call("PUT", "/api/telemetry-consent", {"enabled": True}, self.token)[0], 200)
        return snap["snapshot"]["id"]

    def test_sin_sitio_responde_503_y_no_toca_nada(self):
        routes = self.heavy(self.ready())
        before = self.call("GET", "/api/data", token=self.token)[1]
        small, big = self.turns(wait=0.05)
        for lane, limit in ((small, routes_data.BIG_BOOK), (big, 1)):
            with mock.patch.object(routes_data, "BIG_BOOK", limit):
                taken = 0
                while lane.acquire(blocking=False):
                    taken += 1
                for method, path, body in routes:
                    with self.subTest(method=method, path=path, limit=limit):
                        st, headers = self.ask(method, path, body)
                        self.assertEqual((st, headers["Retry-After"]), (503, "5"))
                # Lo que no necesita el libro sigue respondiendo.
                self.assertEqual(self.call("GET", "/api/health")[0], 200)
                self.assertEqual(self.call("GET", "/api/me", token=self.token)[0], 200)
                self.assertEqual(self.call("GET", "/api/data/snapshots", token=self.token)[0], 200)
                for _ in range(taken):
                    lane.release()
        self.assertEqual(self.call("GET", "/api/data", token=self.token)[1], before)
        for method, path, body in routes:  # y todas devuelven su turno
            with self.subTest("después", method=method, path=path):
                self.assertNotIn(self.ask(method, path, body)[0], (500, 503))
        self.assertEqual((small._value, big._value), (4, 1))

    def test_los_grandes_de_uno_en_uno_y_los_demas_no_los_esperan(self):
        self.turns(small=2, wait=10, limit=3000)
        tokens = [self.register("fila-%d-%d@t.local" % (i, time.time_ns())) for i in range(4)]
        active, peak, order = {"grande": 0, "pequeño": 0}, {"grande": 0, "pequeño": 0}, []
        lock, real = threading.Lock(), routes_data.validate_data

        def slow(data):
            kind = "grande" if len(data["entries"]) > 10 else "pequeño"
            with lock:
                active[kind] += 1
                peak[kind] = max(peak[kind], active[kind])
            time.sleep(0.25 if kind == "grande" else 0.02)
            with lock:
                active[kind] -= 1
                order.append(kind)
            return real(data)
        big, little, out = self.book(60), self.book(1), []
        with mock.patch.object(routes_data, "validate_data", slow):
            threads = [threading.Thread(target=lambda t=t, b=b: out.append(
                self.call("PUT", "/api/data", b, t)[0])) for b in (big, little) for t in tokens]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(out, [200] * 8)
        self.assertEqual(peak["grande"], 1)
        self.assertLessEqual(peak["pequeño"], 2)
        self.assertEqual(order[-1], "grande", "los pequeños han esperado a los grandes")

    def test_una_conexion_lenta_no_ocupa_el_turno(self):
        """Ni quien manda el libro despacio ni quien tarda en recoger la respuesta."""
        self.turns(small=1, big=1, wait=1)
        other = self.register("rapida-%d@t.local" % time.time_ns())
        head = "PUT /api/data HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer %s\r\n" \
               "Content-Length: 5000\r\n\r\n{" % self.token
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as half:
            half.sendall(head.encode())
            time.sleep(0.2)
            self.assertEqual(self.call("PUT", "/api/data", self.book(), other)[0], 200)
        book = self.book(9000)
        self.assertEqual(self.call("PUT", "/api/data", book, self.token)[0], 200)
        with socket.socket() as deaf:
            deaf.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            deaf.settimeout(5)
            deaf.connect(("127.0.0.1", self.port))
            deaf.sendall(("GET /api/data HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer %s\r\n\r\n"
                          % self.token).encode())
            self.assertIn(b" 200 ", deaf.recv(64))  # ya responde, y nadie recoge el resto
            self.assertEqual(self.call("PUT", "/api/data", book, other)[0], 200)

    def test_un_cliente_no_acumula_libros_a_medias(self):
        with mock.patch.object(routes_data, "CLIENT_BOOKS", 25000):
            held = []
            for _ in range(2):
                s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
                self.addCleanup(s.close)
                s.sendall(("PUT /api/data HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer %s\r\n"
                           "Content-Length: 10000\r\n\r\n{" % self.token).encode())
                held.append(s)
            time.sleep(0.2)
            book = self.book(40)
            self.assertGreater(len(json.dumps(book)), 5000)
            st, headers = self.ask("PUT", "/api/data", book)
            self.assertEqual((st, headers["Retry-After"]), (503, "5"))
            self.assertEqual(self.call("PUT", "/api/data", self.book(), self.token)[0], 200)
            for s in held:
                s.close()
            for _ in range(100):
                if not [c for c in self.srv._clients if c.startswith("libros:")]:
                    break
                time.sleep(0.05)
            self.assertEqual(self.ask("PUT", "/api/data", book)[0], 200)

    def test_un_error_interno_devuelve_el_turno(self):
        small, big = self.turns(small=1)
        with mock.patch.object(routes_data, "validate_data", side_effect=ZeroDivisionError), \
                mock.patch.object(server.traceback, "print_exc"):
            self.assertEqual(self.call("PUT", "/api/data", self.book(), self.token)[0], 500)
        self.assertEqual((small._value, big._value), (1, 1))
        self.assertEqual(self.call("PUT", "/api/data", self.book(), self.token)[0], 200)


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
        self.role(1)

    def role(self, admin):
        con = server.db()
        con.execute("UPDATE users SET admin = ? WHERE email LIKE 'ajustes-%'", (admin,))
        con.commit()
        con.close()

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

    def test_solo_quien_administra(self):
        """S-79: vale para todo el equipo, y podía apagarlo cualquiera, también la demo."""
        path = self.desktop()
        self.register("primera-%d@t.local" % time.time_ns())  # siempre hay alguien que administra
        self.role(0)
        demo = self.call("POST", "/api/demo")[1]["token"]
        for token in (self.token, demo):
            st, data = self.call("PUT", "/api/updates", {"enabled": False}, token=token)
            self.assertEqual((st, data["code"]), (403, "admin"))
        self.assertFalse(os.path.exists(path))
        self.assertIs(self.call("GET", "/api/health")[1]["updates"], True, "y lo siguen viendo")

    def test_si_no_se_puede_guardar_se_dice(self):
        path = self.desktop()
        shutil.rmtree(os.path.dirname(path))
        st, data = self.put({"enabled": False})
        self.assertEqual((st, data["error"]), (500, "No se ha podido guardar el ajuste."))

    def test_quien_lo_apago_en_el_equipo_no_ve_el_ajuste(self):
        self.desktop()
        with mock.patch.dict(os.environ, NEVERRED_NO_UPDATE="1"):
            self.assertNotIn("updates", self.call("GET", "/api/health")[1])


class CopiasAutomaticasTest(Base):
    """N-23: quién ve y cambia las copias de la app de escritorio, y cómo."""

    def setUp(self):
        super().setUp()
        self.name = "copias-%d@t.local" % time.time_ns()
        self.token = self.register(self.name)
        self.sql("UPDATE users SET admin = 1 WHERE email = ?", self.name)
        self.data, self.chosen = tempfile.mkdtemp(dir=_tmpdir), tempfile.mkdtemp(dir=_tmpdir)
        for target, name, value in ((config, "DESKTOP_DIR", self.data), (server, "BACKUP_DIR", ""),
                                    (backup, "state", "pending")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def sql(self, text, *args):
        con = server.db()
        try:
            row = con.execute(text, args).fetchone()
            con.commit()
            return row
        finally:
            con.close()

    def put(self, folder="", enabled=True, token=None, **more):
        body = dict({"enabled": enabled, "folder": folder, "current": "secreta123"}, **more)
        return self.call("PUT", "/api/backups", body, token or self.token)

    def get(self, token=None):
        return self.call("GET", "/api/backups", token=token or self.token)

    def health(self):
        data = self.call("GET", "/api/health")[1]
        return data.get("copies"), data.get("backup")

    def test_solo_en_la_app_de_escritorio(self):
        self.assertEqual(self.health(), (True, "pending"))
        # Con NEVERRED_BACKUP_DIR las decide quien puso el servidor, no la app.
        with mock.patch.object(server, "BACKUP_DIR", "/copias"):
            self.assertEqual(self.health(), (None, "pending"))
            self.assertEqual((self.get()[0], self.put()[0]), (404, 404))
        with mock.patch.object(config, "DESKTOP_DIR", ""):
            self.assertEqual(self.health(), (None, None))
            self.assertEqual((self.get()[0], self.put()[0]), (404, 404))

    def test_solo_quien_administra(self):
        other = self.register("otra-" + self.name)
        demo = self.call("POST", "/api/demo")[1]["token"]
        for token, status in ((other, 403), (demo, 403), ("nadie", 401)):
            self.assertEqual((self.get(token)[0], self.put(token=token)[0]), (status, status))
        self.assertEqual(os.listdir(self.data), [])

    def test_elegir_la_carpeta(self):
        st, status = self.get()
        self.assertEqual((st, status["path"], status["last"]), (200, os.path.join(self.data, "backups"), 0))
        for current in (None, "", "otra"):
            st, data = self.put(self.chosen, current=current)
            self.assertEqual((st, data["error"]), (403, "La contraseña no es correcta."))
        self.assertEqual(os.listdir(self.chosen), [])
        st, status = self.put('  "%s" ' % self.chosen)  # como la copia el Explorador de Windows
        self.assertEqual((st, status["folder"], status["problem"]), (200, self.chosen, ""), status)
        self.assertEqual((self.get()[1], self.health()), (status, (True, "ok")))
        copy, = os.listdir(status["path"])
        self.assertGreaterEqual(backup.verify_backup(os.path.join(status["path"], copy))["users"], 1)
        with mock.patch.dict(os.environ, HOME=self.chosen, USERPROFILE=self.chosen):
            self.assertEqual(self.put("~")[1]["folder"], self.chosen)

    def test_lo_que_no_vale_se_dice_y_no_cambia_nada(self):
        file = os.path.join(self.chosen, "archivo")
        open(file, "w").close()
        before = self.get()[1]
        for folder, text in (("copias", "desde el principio"), ("./copias", "desde el principio"),
                             (os.path.join(self.chosen, "no-existe"), "No se encuentra"), (file, "No se encuentra")):
            st, data = self.put(folder)
            self.assertEqual((st, data["code"]), (400, "folder"), folder)
            self.assertIn(text, data["error"])
        self.assertFalse(os.path.exists(os.path.join(self.chosen, "no-existe")), "no se crea sin decirlo")
        for body in ({"enabled": 1}, {"enabled": None}, {"enabled": "true"}, {"folder": 3}, {"folder": None},
                     {"folder": "/a\0b"}):
            self.assertEqual(self.put(**body)[0], 400, body)
        out = io.StringIO()
        with mock.patch.object(backup, "scheduled_backup", side_effect=PermissionError(13, "no", self.chosen)), \
                mock.patch("sys.stdout", out):
            st, data = self.put(self.chosen)
        self.assertEqual((st, data["code"]), (400, "folder"))
        self.assertIn("se puede escribir", data["error"])
        self.assertIn("PermissionError", out.getvalue())
        self.assertNotIn(self.chosen, out.getvalue(), "la ruta lleva el nombre de la carpeta personal")
        self.assertEqual(self.get()[1], before)

    def test_apagarlas_y_volver_a_encenderlas(self):
        path = self.put(self.chosen)[1]["path"]
        st, status = self.put("lo que hubiera escrito", enabled=False)
        self.assertEqual((st, status["enabled"], status["folder"], status["path"]), (200, False, self.chosen, path))
        self.assertEqual(self.health(), (True, "off"))
        self.assertEqual(self.put(self.chosen)[1]["path"], path)

    def test_con_la_verificacion_en_dos_pasos_pide_tambien_el_codigo(self):
        setup = self.call("POST", "/api/second-factor/setup", {"current": "secreta123"}, self.token)[1]
        code = twofactor.totp(setup["secret"], int(time.time()) // 30)
        self.assertEqual(self.call("POST", "/api/second-factor/enable",
                                   {"ticket": setup["ticket"], "code": code}, self.token)[0], 200)
        st, data = self.put(self.chosen)
        self.assertEqual((st, data["code"]), (403, "second_factor"))
        self.sql("UPDATE users SET totp_step = 0 WHERE email = ?", self.name)
        self.assertEqual(self.put(self.chosen, code=twofactor.totp(setup["secret"], int(time.time()) // 30))[0], 200)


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

    def test_no_busca_nombres_en_la_red_al_arrancar(self):
        # D-161: http.server busca cómo se llama 127.0.0.1. macOS preguntaba si «Python» podía
        # buscar dispositivos en la red y el servidor no arrancaba hasta que se contestaba.
        with mock.patch("socket.gethostbyaddr", side_effect=AssertionError("busca un nombre")):
            srv = server.Server(("127.0.0.1", 0), server.Handler)
        self.addCleanup(srv.server_close)
        self.assertEqual((srv.server_name, srv.server_port), srv.server_address)
        self.assertGreater(srv.server_port, 0)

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
        # N-23: la app de escritorio hace su copia del día al abrirse, sin pedirlo.
        for _ in range(100):
            made = [f for f in os.listdir(folder) if f == "backups" and backup.backup_names(os.path.join(folder, f))]
            if made:
                break
            time.sleep(0.05)
        self.assertEqual(made, ["backups"])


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
