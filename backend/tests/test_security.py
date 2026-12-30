#!/usr/bin/env python3
"""Regresiones de seguridad de la auditoría de 2.10.0 (S-22 a S-34).

Servidores locales, BD temporal y certificados generados al vuelo: nada sale
del equipo. Las del monitor (S-29, S-30) están en la rama `telemetry-monitor`.
"""
import ast
import collections
import contextlib
import email
import email.policy
import glob
import http.client
import io
import json
import os
import shutil
import smtplib
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
# Clave de secretbox fija: sin ella crearía secret.key en la carpeta temporal.
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-pruebas-de-neverred-0123456789"
os.environ["NEVERRED_FAST_HASH"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import schema  # noqa: E402
import server  # noqa: E402
import config  # noqa: E402
import demo  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402


def serve(srv):
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def make_cert(folder):
    """Un certificado de localhost firmado por él mismo y con todo lo que exige
    Python desde la 3.13; sin esta configuración, cada openssl pone lo suyo."""
    cert, key, conf = (os.path.join(folder, name) for name in ("c.pem", "k.pem", "c.cnf"))
    with open(conf, "w") as f:
        f.write("[req]\nprompt = no\ndistinguished_name = dn\nx509_extensions = ext\n"
                "[dn]\nCN = localhost\n"
                "[ext]\nsubjectAltName = DNS:localhost\nsubjectKeyIdentifier = hash\n"
                "basicConstraints = critical,CA:TRUE\n"
                "keyUsage = critical,digitalSignature,keyCertSign\n")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", cert, "-days", "2", "-config", conf],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return cert, key


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = serve(cls.srv)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        ratelimit._rate.clear()

    def call(self, method, path, body=None, token=None, port=None, **headers):
        body = json.dumps(body) if body is not None else None
        return self.raw(method, path, body, token, port, **headers)

    def raw(self, method, path, body=None, token=None, port=None, **headers):
        con = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        hdrs = {"Content-Type": "application/json"}
        if token:
            hdrs["Authorization"] = "Bearer " + token
        hdrs.update({k.replace("_", "-"): v for k, v in headers.items()})
        con.request(method, path, body, hdrs)
        res = con.getresponse()
        raw = res.read()
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, res.headers, data

    def register(self, name):
        st, _, data = self.call("POST", "/api/register", {
            "name": name, "email": name + "@t.local", "password": "secreta123"})
        self.assertEqual(st, 201, data)
        return data["token"]

    def login(self, name, password="secreta123", **kw):
        return self.call("POST", "/api/login",
                         {"email": name + "@t.local", "password": password}, **kw)[0]


class IntentosTest(Base):
    def test_entrar_en_otra_cuenta_no_borra_los_fallos(self):
        """S-22: alternar con una cuenta propia permitía probar sin límite."""
        self.register("victima")
        self.register("atacante")
        ratelimit._rate.clear()
        codes = []
        for i in range(ratelimit.RATE_MAX + 5):
            codes.append(self.login("victima", "fallo-%05d" % i))
            self.login("atacante")
        self.assertIn(429, codes)
        self.assertLessEqual(codes.count(401), ratelimit.RATE_MAX)

    def test_equivocarse_dos_veces_deja_entrar(self):
        self.register("despistado")
        ratelimit._rate.clear()
        for _ in range(2):
            self.assertEqual(self.login("despistado", "otra-clave"), 401)
        for _ in range(ratelimit.RATE_MAX + 5):   # acertar no consume cupo
            self.assertEqual(self.login("despistado"), 200)

    def test_limite_por_cuenta_desde_muchas_ip(self):
        self.register("repartida")
        ratelimit._rate.clear()
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            codes = [self.login("repartida", "fallo-0000", X_Forwarded_For="10.0.0.%d" % i)
                     for i in range(ratelimit.RATE_MAX * ratelimit.ACCOUNT_FACTOR + 2)]
        self.assertEqual(codes[-2:], [429, 429])
        self.assertEqual(codes[0], 401)

    def test_proxy_vale_la_ultima_ip(self):
        """S-40: el cliente elegía su IP si el proxy añadía a la cabecera."""
        self.register("cadena")
        ratelimit._rate.clear()
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            codes = [self.login("cadena", "fallo-0000",
                                X_Forwarded_For="10.9.9.%d, 192.0.2.7" % i)
                     for i in range(ratelimit.RATE_MAX + 1)]
        self.assertEqual(codes[-1], 429)
        self.assertIn("entrar:192.0.2.7", ratelimit._rate)

    def test_cada_accion_lleva_su_cuenta(self):
        """S-63: todas gastaban el mismo cupo por IP. En una oficina o tras un
        CGNAT, agotar una bloqueaba las demás a toda la red."""
        actions = {
            "/api/login": {"email": "nadie@t.local", "password": "fallo-0000"},
            "/api/register": {"email": "no-es-un-correo"},
            "/api/verify": {"token": "x"},
            "/api/reset-request": {"email": "nadie@t.local"},
            "/api/reset-confirm": {"token": "x", "new": "nueva-clave-1"},
            "/api/demo": {},
        }
        for spent, body in actions.items():
            with self.subTest(spent):
                ratelimit._rate.clear()
                codes = [self.call("POST", spent, body)[0] for _ in range(ratelimit.RATE_MAX + 1)]
                self.assertNotIn(429, codes[:-1])
                self.assertEqual(codes[-1], 429)
                for path, other in actions.items():
                    if path != spent:
                        self.assertNotEqual(self.call("POST", path, other)[0], 429, path)

    def test_ipv6_se_agrupa_por_red(self):
        """S-39: con direcciones IPv6 sueltas se llenaba la tabla de límites."""
        key = ratelimit.client_key
        self.assertEqual(key("2001:db8:1:2::1"), key("2001:db8:1:2:ffff::9"))
        self.assertEqual(key("2001:db8:1:2::1"), "2001:db8:1:2::/64")
        self.assertNotEqual(key("2001:db8:1:2::1"), key("2001:db8:1:3::1"))
        self.assertEqual(key("::ffff:192.0.2.7"), "192.0.2.7")
        self.assertEqual(key("192.0.2.7"), "192.0.2.7")
        self.assertEqual(key("no-es-ip"), "no-es-ip")

    def test_la_contrasena_no_se_adivina_con_la_sesion(self):
        """S-31: cambiar la contraseña o borrar la cuenta no tenían límite."""
        token = self.register("robada")
        for method, path, extra in (("POST", "/api/password", {"new": "nueva-clave-1"}),
                                    ("DELETE", "/api/account", {})):
            ratelimit._rate.clear()
            codes = [self.call(method, path, dict(extra, current="mal-%04d" % i), token)[0]
                     for i in range(ratelimit.RATE_MAX + 1)]
            self.assertEqual(codes[0], 403)
            self.assertEqual(codes[-1], 429)
        ratelimit._rate.clear()
        self.assertEqual(self.call("POST", "/api/password", {
            "current": "secreta123", "new": "nueva-clave-1"}, token)[0], 200)


class DemoYRegistroTest(Base):
    def test_la_demo_no_hereda_nada_del_anterior(self):
        """S-24: historial y sesiones de un visitante llegaban al siguiente."""
        first = self.call("POST", "/api/demo")[2]["token"]
        st, headers, data = self.call("GET", "/api/data", token=first)
        private = data["data"]
        private["entries"][0]["desc"] = "Dato privado"
        st, headers, _ = self.call("PUT", "/api/data", private, first,
                                   If_Match=headers["ETag"])
        self.assertEqual(st, 200)
        self.assertEqual(self.call("POST", "/api/data/snapshots", {}, first)[0], 200)
        second = self.call("POST", "/api/demo")[2]["token"]
        self.assertEqual(self.call("GET", "/api/data/snapshots", token=second)[2]["snapshots"], [])
        self.assertNotIn("Dato privado", json.dumps(
            self.call("GET", "/api/data", token=second)[2]))
        # S-48: cada visitante tiene su cuenta; el anterior sigue dentro y con
        # lo suyo, en lugar de ser expulsado.
        me1 = self.call("GET", "/api/me", token=first)
        me2 = self.call("GET", "/api/me", token=second)[2]["user"]
        self.assertEqual(me1[0], 200)
        self.assertNotEqual(me1[2]["user"]["id"], me2["id"])
        self.assertIn("Dato privado", json.dumps(self.call("GET", "/api/data", token=first)[2]))

    def test_la_demo_no_hereda_la_telemetria(self):
        """S-36: el siguiente visitante heredaba el consentimiento y los eventos."""
        first = self.call("POST", "/api/demo")[2]["token"]
        self.assertEqual(self.call("PUT", "/api/telemetry-consent",
                                   {"enabled": True}, first)[0], 200)
        self.assertEqual(self.call("POST", "/api/telemetry", {
            "events": [{"event": "vista_diario", "props": {}}]}, first)[0], 200)
        second = self.call("POST", "/api/demo")[2]["token"]
        self.assertEqual(self.call("GET", "/api/telemetry-consent", token=second)[2],
                         {"enabled": False, "asked": False})
        self.assertEqual(self.call("GET", "/api/telemetry-summary",
                                   token=second)[2]["summary"], [])
        self.call("POST", "/api/telemetry", {
            "events": [{"event": "vista_diario", "props": {}}]}, second)
        demo = self.call("GET", "/api/me", token=second)[2]["user"]["id"]
        con = server.db()
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM telemetry_events"
                                         " WHERE user_id = ?", (demo,)).fetchone()[0], 0)
        finally:
            con.close()

    def test_tablas_de_usuario_clasificadas(self):
        """Toda tabla con user_id está en el inventario de schema.py (S-36)."""
        con = server.db()
        try:
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")]
            with_user = {t for t in tables if "user_id" in [
                c[1] for c in con.execute("PRAGMA table_info(%s)" % t)]}
        finally:
            con.close()
        known = set(schema.USER_TABLES) | set(schema.USER_TABLES_KEPT)
        self.assertEqual(with_user, known)

    def test_demo_y_registro_se_pueden_cerrar(self):
        self.assertEqual(self.call("POST", "/api/demo")[0], 200)
        with mock.patch.object(config, "DEMO_ENABLED", False), \
                mock.patch.object(config, "REGISTRATION_ENABLED", False):
            self.assertEqual(self.call("POST", "/api/demo")[0], 403)
            self.assertEqual(self.call("POST", "/api/login", {
                "email": server.DEMO_EMAIL, "password": "DemoNeverRed2026"})[0], 403)
            self.assertEqual(self.call("POST", "/api/register", {
                "name": "x", "email": "cerrado@t.local", "password": "secreta123"})[0], 403)
            health = self.call("GET", "/api/health")[2]
            self.assertEqual((health["demo"], health["registration"]), (False, False))
        health = self.call("GET", "/api/health")[2]
        self.assertEqual((health["demo"], health["registration"]), (True, True))


class CuerpoTest(Base):
    def test_json_que_no_es_un_objeto(self):
        """D-74: una lista o un texto provocaban un error interno."""
        token = self.register("cuerpo")
        for body in ([1, 2], "hola", 7):
            for method, path in (("POST", "/api/login"), ("POST", "/api/register"),
                                 ("POST", "/api/password"), ("POST", "/api/ping"),
                                 ("POST", "/api/market/tickers"), ("POST", "/api/market/key"),
                                 ("DELETE", "/api/account"), ("PUT", "/api/data"),
                                 ("POST", "/api/reset-confirm")):
                with self.subTest(path=path, body=body):
                    ratelimit._rate.clear()
                    self.assertEqual(
                        self.call(method, path, body, token, If_Match='"x"')[0], 400)

    def test_un_documento_con_demasiados_niveles(self):
        """D-146: Python se quedaba sin pila y era un error interno (500). Cada versión
        aguanta una profundidad distinta: lo que sí se guarda se tiene que poder leer."""
        token = self.register("niveles")
        book = {"accounts": [{"id": "a", "name": "Caja", "type": "Activo"}], "entries": []}
        etag = self.call("GET", "/api/data", token=token)[1]["ETag"]
        seen = set()
        for levels in (5, 100, 300, 450, 480, 700, 900, 2000, 20000, 200000):
            extra = "[" * levels + "]" * levels
            raw = json.dumps(book)[:-1] + ', "extra": ' + extra + "}"
            with self.subTest(levels):
                st, headers, data = self.raw("PUT", "/api/data", raw, token, If_Match=etag)
                self.assertIn(st, (200, 400), data)
                seen.add(st)
                if st == 200:
                    etag = headers["ETag"]
                    self.assertEqual(self.call("GET", "/api/data", token=token)[0], 200)
                    self.assertEqual(self.call("GET", "/api/diagnose", token=token)[0], 200)
                elif levels < 2000:
                    self.assertIn("niveles", data["error"])
                # Lo mismo al guardar esa copia en el historial (D-103). Una ilegible se
                # tomaba por «sin copia»: se guardaba la del servidor y decía que sí (D-152).
                copy = '{"reason": "conflict", "data": ' + raw + "}"
                self.assertEqual(self.raw("POST", "/api/data/snapshots", copy, token)[0], st)
        self.assertEqual(seen, {200, 400})
        self.assertEqual(self.call("GET", "/api/data", token=token)[2]["etag"], etag)

    def test_solo_el_libro_puede_ser_grande(self):
        """S-69: leer 9 MB de JSON ocupa 130, y a /api/login los puede mandar
        cualquiera: con ocho a la vez, el servidor pasaba de 25 MB a 1 GB."""
        token = self.register("pesado")
        form = {"email": "pesado@t.local", "password": "secreta123"}
        self.assertEqual(self.call("POST", "/api/login", dict(form, z="x" * 60000))[0], 200)
        self.assertEqual(self.call("POST", "/api/login", dict(form, z="x" * 66000))[0], 400)
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(b"POST /api/register HTTP/1.1\r\nHost: x\r\n"
                      b"Content-Type: application/json\r\nContent-Length: 9000000\r\n\r\n{")
            self.assertIn(b" 400 ", s.recv(4096), "se espera al cuerpo entero")
        base = demo.demo_data()
        entries = [dict(base["entries"][0], id="g%d" % n, n=n, desc="Asiento %d" % n)
                   for n in range(1, 1001)]
        book = dict(base, entries=entries, seq=1001, recurring=[], budgets={})
        self.assertGreater(len(json.dumps(book)), 150000)
        st, headers, _ = self.call("GET", "/api/data", token=token)
        st, _, data = self.call("PUT", "/api/data", book, token,
                                If_Match=headers.get("ETag") or "*")
        self.assertEqual(st, 200, data)


class OrigenTest(Base):
    def test_otra_web_no_puede_escribir(self):
        """S-33: un formulario ajeno iniciaba sesión en nombre del visitante."""
        body = {"email": "nadie@t.local", "password": "secreta123"}
        for headers in ({"Origin": "https://otra.example"}, {"Origin": "null"},
                        {"Sec_Fetch_Site": "cross-site"}, {"Sec_Fetch_Site": "same-site"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.call("POST", "/api/login", body, **headers)[0], 403)
        own = "127.0.0.1:%d" % self.port
        for headers in ({}, {"Origin": "http://" + own},
                        {"Origin": "https://" + own},   # proxy TLS sin declararlo
                        {"Sec_Fetch_Site": "same-origin"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.call("POST", "/api/login", body, **headers)[0], 401)

    def test_proxy_que_cambia_el_host(self):
        """nginx manda por defecto su propio Host: la app debe seguir igual."""
        body = {"email": "nadie@t.local", "password": "secreta123"}
        self.assertEqual(self.call("POST", "/api/login", body, Host="interno:8000",
                                   Origin="https://casa.example",
                                   Sec_Fetch_Site="same-origin")[0], 401)

    def test_cookie_segura_tras_proxy_https(self):
        """S-28: la cookie viajaba sin Secure con el proxy documentado."""
        self.register("proxy")
        body = {"email": "proxy@t.local", "password": "secreta123"}
        _, h, _ = self.call("POST", "/api/login", body, X_Forwarded_Proto="https")
        self.assertNotIn("Secure", h["Set-Cookie"], "sin confianza no se cree la cabecera")
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            _, h, _ = self.call("POST", "/api/login", body, X_Forwarded_Proto="https")
            self.assertIn("Secure", h["Set-Cookie"])
            self.assertIn("HttpOnly", h["Set-Cookie"])
            self.assertTrue(h["Strict-Transport-Security"])
            _, h, _ = self.call("POST", "/api/login", body, X_Forwarded_Proto="http")
            self.assertNotIn("Secure", h["Set-Cookie"])


    def test_cookie_de_sesion_con_prefijo_en_https(self):
        """S-60: otro subdominio podía poner su propia cookie de sesión."""
        self.register("prefijo")
        body = {"email": "prefijo@t.local", "password": "secreta123"}
        https, http_ = {"X_Forwarded_Proto": "https"}, {"X_Forwarded_Proto": "http"}
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            _, h, data = self.call("POST", "/api/login", body, **https)
            name, attrs = h["Set-Cookie"].split("=", 1)
            self.assertEqual(name, "__Host-nr_session")
            # Lo que pide el navegador para aceptar ese nombre.
            self.assertIn("; Secure", attrs)
            self.assertIn("; Path=/;", attrs)
            self.assertNotIn("Domain", attrs)
            new, old = name + "=" + data["token"], "nr_session=" + data["token"]
            self.assertEqual(self.call("GET", "/api/me", Cookie=new, **https)[0], 200)
            self.assertEqual(self.call("GET", "/api/me", Cookie=old, **https)[0], 401)
            self.assertEqual(self.call("GET", "/api/me", Cookie=old, **http_)[0], 200)
            _, h, _ = self.call("POST", "/api/logout", Cookie=new, **https)
            self.assertEqual(h["Set-Cookie"], "__Host-nr_session=; Path=/; Max-Age=0; Secure")
            self.assertEqual(self.call("GET", "/api/me", Cookie=new, **https)[0], 401)
        _, h, _ = self.call("POST", "/api/login", body)
        self.assertTrue(h["Set-Cookie"].startswith("nr_session="), "el escritorio usa HTTP")


class CorreoTest(Base):
    def test_el_tiempo_no_dice_quien_tiene_cuenta(self):
        """S-66: con cuenta, se escribía en la base de datos antes de responder."""
        self.register("rapida")
        sent = threading.Event()
        con = schema.db()
        con.execute("BEGIN IMMEDIATE")  # otra escritura en curso: esperarla se nota
        try:
            with mock.patch.object(mail, "_send_reset_email", lambda to, link: sent.set()):
                for email in ("rapida@t.local", "nadie@t.local"):
                    started = time.monotonic()
                    st, _, body = self.call("POST", "/api/reset-request", {"email": email})
                    self.assertEqual((st, body), (200, {"ok": True}))
                    self.assertLess(time.monotonic() - started, 1, email)
                self.assertFalse(sent.is_set())
                con.rollback()
                self.assertTrue(sent.wait(5), "el enlace no llega")
        finally:
            con.close()

    def test_no_delata_si_la_cuenta_existe(self):
        """S-32: con un SMTP lento, la espera decía qué correos existen."""
        self.register("conocida")
        sent = threading.Event()

        def slow(to, link):
            time.sleep(1)
            sent.set()
        with mock.patch.object(mail, "_send_reset_email", slow):
            started = time.time()
            st, _, _ = self.call("POST", "/api/reset-request", {"email": "conocida@t.local"})
            self.assertEqual(st, 200)
            self.assertLess(time.time() - started, 0.6)
            self.assertTrue(sent.wait(5))

    def test_tope_de_correos_por_cuenta(self):
        """S-38: desde muchas IP se podía llenar el buzón de una cuenta."""
        self.register("buzon")
        sent = []
        with mock.patch.object(mail, "_send_reset_email",
                               lambda to, link: sent.append(to)):
            codes = []
            for _ in range(ratelimit.RESET_ACCOUNT_MAX + 2):
                ratelimit._rate.pop("recuperar:127.0.0.1", None)  # cada intento, otra IP
                codes.append(self.call("POST", "/api/reset-request",
                                       {"email": "buzon@t.local"})[0])
            # Cada correo sale en su hilo: con el disco ocupado tardan más.
            deadline = time.time() + 5
            while len(sent) < ratelimit.RESET_ACCOUNT_MAX and time.time() < deadline:
                time.sleep(0.02)
            time.sleep(0.3)  # por si sale alguno de más
        self.assertEqual(set(codes), {200})
        self.assertEqual(len(sent), ratelimit.RESET_ACCOUNT_MAX)

    def test_el_enlace_no_queda_en_el_log(self):
        lines = []
        with mock.patch.object(server, "_log", mock.Mock(info=lines.append)):
            self.call("GET", "/?reset=token-secreto&x=1")
            time.sleep(0.1)
        self.assertFalse([x for x in lines if "token-secreto" in x], lines)
        self.assertTrue([x for x in lines if "reset=***" in x], lines)

    @unittest.skipUnless(shutil.which("openssl"), "sin openssl")
    def test_certificado_del_correo(self):
        """S-25: se aceptaba cualquier certificado y se entregaba la clave."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        cert, key = make_cert(folder)
        received = []

        def smtp_server(listener):
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert, key)
            con, _ = listener.accept()
            con.settimeout(5)
            try:
                con.sendall(b"220 x\r\n")
                con.recv(999)
                con.sendall(b"250-x\r\n250 STARTTLS\r\n")
                con.recv(999)
                con.sendall(b"220 ok\r\n")
                con = ctx.wrap_socket(con, server_side=True)
                con.recv(999)
                con.sendall(b"250-x\r\n250 AUTH PLAIN\r\n")
                received.append(con.recv(999))
            except OSError:
                pass
            finally:
                con.close()

        def attempt(**extra):
            listener = socket.create_server(("127.0.0.1", 0))
            th = threading.Thread(target=smtp_server, args=(listener,), daemon=True)
            th.start()
            env = dict(NEVERRED_SMTP_HOST="localhost",
                       NEVERRED_SMTP_PORT=str(listener.getsockname()[1]),
                       NEVERRED_SMTP_USER="u", NEVERRED_SMTP_PASS="p", **extra)
            try:
                with mock.patch.dict(os.environ, env):
                    mail._send_reset_email("a@t.local", "enlace")
            finally:
                th.join(6)
                listener.close()

        with self.assertRaises(ssl.SSLError):
            attempt()
        self.assertEqual(received, [], "se enviaron credenciales")
        # Con su autoridad declarada sí se confía (y se llega a autenticar).
        with self.assertRaises((smtplib.SMTPException, OSError)):
            attempt(NEVERRED_SMTP_CA=cert)
        self.assertTrue(received and received[0].startswith(b"AUTH"), received)


@unittest.skipUnless(shutil.which("openssl"), "sin openssl")
class EnvioTest(unittest.TestCase):
    """Un correo de verdad, contra un servidor SMTP local que guarda lo que recibe."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.cert, self.key = make_cert(folder)

    def receive(self, listener, direct):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.cert, self.key)
        con, _ = listener.accept()
        con.settimeout(5)
        try:
            if direct:
                con = ctx.wrap_socket(con, server_side=True)
            con.sendall(b"220 x\r\n")
            while True:
                line = con.recv(999)
                self.commands.append(line.split()[0])
                if line[:4].upper() == b"EHLO":
                    con.sendall(b"250-x\r\n250 STARTTLS\r\n")
                elif line[:8].upper() == b"STARTTLS":
                    con.sendall(b"220 ok\r\n")
                    con = ctx.wrap_socket(con, server_side=True)
                elif line[:4].upper() == b"DATA":
                    con.sendall(b"354 ok\r\n")
                    while not self.data.endswith(b"\r\n.\r\n"):
                        self.data += con.recv(9999)
                    con.sendall(b"250 ok\r\n")
                elif line[:4].upper() == b"QUIT":
                    con.sendall(b"221 ok\r\n")
                    return
                else:
                    con.sendall(b"250 ok\r\n")
        except (OSError, IndexError):  # el cliente ha colgado
            pass
        finally:
            con.close()

    def send(self, direct=False, **env):
        self.commands, self.data = [], b""
        with socket.create_server(("127.0.0.1", 0)) as listener:
            port = listener.getsockname()[1]
            th = threading.Thread(target=self.receive, args=(listener, direct), daemon=True)
            th.start()
            env = dict({"NEVERRED_SMTP_HOST": "localhost", "NEVERRED_SMTP_PORT": str(port),
                        "NEVERRED_SMTP_CA": self.cert,
                        "NEVERRED_SMTP_FROM": "NeverRed <avisos@ejemplo.org>"}, **env)
            try:
                with mock.patch.dict(os.environ, env), \
                        mock.patch.object(mail, "TLS_PORT", port if direct else 465):
                    mail._send_reset_email("ana@t.local", "https://ejemplo.org/#reset=abc")
            finally:
                th.join(6)
        return email.message_from_bytes(self.data[:-5], policy=email.policy.default)

    def test_lleva_fecha_e_identificador(self):
        """D-147: sin ellos, algunos filtros lo tratan como correo basura."""
        msg = self.send()
        self.assertEqual(msg["To"], "ana@t.local")
        self.assertLess(abs(msg["Date"].datetime.timestamp() - time.time()), 60)
        self.assertRegex(msg["Message-ID"], r"^<[^@<>\s]+@ejemplo\.org>$")
        self.assertNotIn(socket.gethostname().encode(), self.data)
        self.assertEqual(msg["Auto-Submitted"], "auto-generated")  # nadie contesta «estoy de vacaciones»
        self.assertIn("https://ejemplo.org/#reset=abc", msg.get_content())
        self.assertNotEqual(self.send()["Message-ID"], msg["Message-ID"])
        self.assertRegex(self.send(NEVERRED_SMTP_FROM="neverred@localhost")["Message-ID"], "@localhost>$")

    def test_un_dominio_largo_no_parte_el_identificador(self):
        domain = "avisos-de-la-contabilidad." + "subdominio-muy-largo." * 4 + "ejemplo.org"
        self.send(NEVERRED_SMTP_FROM="n@" + domain)
        self.assertRegex(self.data.decode(), r"\r\nMessage-ID:\s+<[^@<>\s]+@%s>\r\n" % domain)

    def test_por_el_465_va_cifrado_desde_el_principio(self):
        """D-147: siempre se pedía STARTTLS, y ese puerto no contesta hasta que se cifra."""
        self.assertEqual(mail.TLS_PORT, 465)  # `send` pone aquí el del servidor de la prueba
        msg = self.send(direct=True)
        self.assertIn("https://ejemplo.org/#reset=abc", msg.get_content())
        self.assertNotIn(b"STARTTLS", self.commands)
        self.send()
        self.assertIn(b"STARTTLS", self.commands)

    def test_por_el_465_tambien_se_comprueba_el_certificado(self):
        """S-25, con la conexión cifrada desde el principio."""
        with self.assertRaises(ssl.SSLError):
            self.send(direct=True, NEVERRED_SMTP_CA="")
        self.assertEqual((self.commands, self.data), ([], b""))


class NombreTest(Base):
    def test_cambiar_el_nombre(self):
        """N-9 y D-91: el nombre de la bienvenida no se guardaba en la cuenta."""
        token = self.register("renombra")
        st, _, data = self.call("PUT", "/api/me", {"name": "  Ana López  "}, token)
        self.assertEqual((st, data["user"]["name"]), (200, "Ana López"))
        self.assertEqual(self.call("GET", "/api/me", token=token)[2]["user"]["name"], "Ana López")
        for bad in ({"name": ""}, {"name": "   "}, {"name": "x" * 41}, {"name": 5}, {}):
            self.assertEqual(self.call("PUT", "/api/me", bad, token)[0], 400, bad)
        self.assertEqual(self.call("PUT", "/api/me", {"name": "Otro"})[0], 401)
        self.assertEqual(self.call("GET", "/api/me", token=token)[2]["user"]["name"], "Ana López")

    # Lo que no se ve se quita y lo que se ve no cambia (S-78).
    CLEANED = {"Ana\nLópez": "Ana López", "Ana\u2028Ruiz": "Ana Ruiz", "A\x00n\x1b[2Ja": "An[2Ja",
               "Ana\u202eabc\u202c": "Anaabc", "\u2067Ana\u2069": "Ana", "A\u200bn\ufeffa\u200e": "Ana",
               "Ana\x85\x9b": "Ana"}
    KEPT = ("محمد علي", "山田\u3000太郎", "👩‍👩‍👧 Ana", "نیم‌فاصله", "🏴\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f",
            "O'Brien <b> & Co", "Ñandú", "Zoë")

    def test_un_nombre_no_lleva_nada_que_no_se_vea(self):
        """S-78: con saltos de línea o marcas de dirección, un nombre podía desordenar la lista
        de cuentas de quien administra, o parecer otro."""
        token = self.register("invisible")
        for i, (name, shown) in enumerate({**self.CLEANED, **{n: n for n in self.KEPT}}.items()):
            ratelimit._rate.clear()
            st, _, data = self.call("PUT", "/api/me", {"name": name}, token)
            self.assertEqual((st, data["user"]["name"]), (200, shown), ascii(name))
            st, _, data = self.call("POST", "/api/register", {
                "name": name, "email": "invisible%d@t.local" % i, "password": "secreta123"})
            self.assertEqual((st, data["user"]["name"]), (201, shown), ascii(name))
        self.assertEqual(self.call("PUT", "/api/me", {"name": "\u200b\u202e\n"}, token)[0], 400)
        # El tope de 40 cuenta lo que se ve.
        self.assertEqual(self.call("PUT", "/api/me", {"name": "\u200b" + "x" * 40}, token)[0], 200)

    def test_la_demo_recupera_su_nombre(self):
        first = self.call("POST", "/api/demo")[2]["token"]
        self.assertEqual(self.call("PUT", "/api/me", {"name": "Pintada"}, first)[0], 200)
        data = self.call("POST", "/api/demo")[2]
        self.assertEqual(data["user"]["name"], server.DEMO_NAME)


class TextoCorreoTest(unittest.TestCase):
    def test_sin_smtp_el_correo_no_va_al_registro(self):
        """S-42: sin SMTP se escribía la dirección en el registro."""
        printed = []
        env = {k: v for k, v in os.environ.items()
               if k not in ("NEVERRED_SMTP_HOST", "NEVERRED_DEBUG")}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch("builtins.print", lambda *a, **k: printed.append(" ".join(map(str, a)))):
            mail._send_reset_email("persona@t.local", "enlace")
        self.assertTrue(printed)
        self.assertNotIn("persona@t.local", " ".join(printed))

    def test_el_correo_dice_el_plazo_real(self):
        """D-86: el texto decía «1 hora» con cualquier NEVERRED_RESET_TTL."""
        sent = []

        class FakeSMTP:
            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def __getattr__(self, name):
                return lambda *a, **k: None

            def send_message(self, msg, to_addrs=None):
                sent.append(msg.get_content())
        with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "localhost"}), \
                mock.patch.object(smtplib, "SMTP", FakeSMTP), \
                mock.patch.object(mail, "RESET_TTL", 7200):
            mail._send_reset_email("a@t.local", "enlace")
        self.assertIn("caduca en 2 horas", sent[0])
        self.assertEqual(mail.ttl_text(3600), "1 hora")
        self.assertEqual(mail.ttl_text(1800), "30 minutos")
        self.assertEqual(mail.ttl_text(86400), "1 día")
        self.assertEqual(mail.ttl_text(90), "2 minutos")


class ConexionesTest(Base):
    @unittest.skipUnless(shutil.which("openssl"), "sin openssl")
    def test_un_cliente_mudo_no_para_el_servidor_tls(self):
        """S-23: la negociación ocupaba el hilo que acepta conexiones."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        srv = server.Server(("127.0.0.1", 0), server.Handler)
        srv.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        srv.tls.load_cert_chain(*make_cert(folder))
        srv.TLS_HANDSHAKE_TIMEOUT = 1
        port = serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        mute = socket.create_connection(("127.0.0.1", port))
        self.addCleanup(mute.close)
        time.sleep(0.2)
        started = time.time()
        con = http.client.HTTPSConnection("127.0.0.1", port, timeout=5,
                                          context=ssl._create_unverified_context())
        con.request("GET", "/api/health")
        self.assertEqual(con.getresponse().status, 200)
        con.close()
        self.assertLess(time.time() - started, 0.9)
        mute.settimeout(4)
        self.assertEqual(mute.recv(1), b"", "la conexión muda no se cierra")
        self._all_slots_free(srv)

    def _all_slots_free(self, srv):
        for _ in range(100):
            if srv._slots._value == srv.MAX_CONNECTIONS and not srv._clients:
                return
            time.sleep(0.05)
        self.fail("quedan huecos sin liberar: %d" % srv._slots._value)

    def test_tope_de_conexiones(self):
        """S-34: cada conexión abría un hilo, sin límite."""
        with mock.patch.object(server.Server, "MAX_CONNECTIONS", 3):
            srv = server.Server(("127.0.0.1", 0), server.Handler)
            port = serve(srv)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            idle = [socket.create_connection(("127.0.0.1", port)) for _ in range(3)]
            time.sleep(0.3)
            self.assertEqual(self.call("GET", "/api/health", port=port)[0], 503)
            for s in idle:
                s.close()
            self._all_slots_free(srv)
            self.assertEqual(self.call("GET", "/api/health", port=port)[0], 200)

    def _own_server(self, **limits):
        for name, value in limits.items():
            patch = mock.patch.object(server.Server, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        srv = server.Server(("127.0.0.1", 0), server.Handler)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv, serve(srv)

    def test_un_equipo_no_ocupa_todas_las_conexiones(self):
        """S-55: con 256 conexiones paradas, una sola IP dejaba fuera al resto."""
        srv, port = self._own_server(MAX_CONNECTIONS=8, MAX_PER_CLIENT=2)
        idle = [socket.create_connection(("127.0.0.1", port)) for _ in range(2)]
        time.sleep(0.2)
        self.assertEqual(self.call("GET", "/api/health", port=port)[0], 503)
        self.assertEqual(srv._slots._value, 6, "la rechazada no ocupa hueco")
        for s in idle:
            s.close()
        self._all_slots_free(srv)
        self.assertEqual(self.call("GET", "/api/health", port=port)[0], 200)

    def test_tras_un_proxy_se_cuentan_las_peticiones_de_cada_cliente(self):
        """S-55: ahí todas las conexiones son del proxy. Cuentan las peticiones en
        curso, y la IP es la que declara el proxy."""
        head = (b"POST /api/login HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: 192.0.2.1\r\n"
                b"Content-Length: 9\r\n\r\n{")
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            srv, port = self._own_server(MAX_CONNECTIONS=8, MAX_PER_CLIENT=2)
            busy = [socket.create_connection(("127.0.0.1", port)) for _ in range(4)]
            for s in busy[:2]:
                s.sendall(head)  # a medias: siguen en curso
            time.sleep(0.2)
            ask = lambda ip: self.call("GET", "/api/health", port=port, X_Forwarded_For=ip)[0]
            self.assertEqual((ask("192.0.2.1"), ask("192.0.2.2")), (503, 200))
            for s in busy:
                s.close()
            self._all_slots_free(srv)
            self.assertEqual(ask("192.0.2.1"), 200)

    def _drip(self, head, seconds=6):
        """Manda `head` y luego un byte cada 0,1 s. Cuánto tarda el servidor en cerrar."""
        with socket.create_connection(("127.0.0.1", self.port)) as s:
            s.settimeout(0.1)
            s.sendall(head)
            started = time.time()
            while time.time() - started < seconds:
                try:
                    s.sendall(b"a")
                    if s.recv(4096) is not None:
                        break
                except socket.timeout:
                    continue
                except OSError:
                    break
            return time.time() - started

    def test_gota_a_gota_no_ocupa_un_hilo_sin_fin(self):
        """S-55: el plazo era por lectura, y con un byte de vez en cuando no vencía."""
        with mock.patch.object(server.Handler, "timeout", 0.5), \
                mock.patch.object(server._TimedSocket, "HEADER_SECONDS", 1):
            for name, head in (
                    ("cabeceras", b"GET /api/health HTTP/1.1\r\nX: "),
                    ("cuerpo", b"POST /api/login HTTP/1.1\r\nHost: x\r\nContent-Length: 900\r\n\r\n{"),
                    ("cuerpo que nadie lee",
                     b"GET /icon.svg HTTP/1.1\r\nHost: x\r\nContent-Length: 900\r\n\r\n")):
                with self.subTest(name):
                    self.assertLess(self._drip(head), 3)

    def test_lento_pero_vivo_termina(self):
        """S-55 y D-128: una subida o una descarga largas valen mientras avancen,
        aunque en total pasen del plazo de una lectura."""
        token = self.register("lento")
        entries = [{"id": "e%d" % i, "date": "2026-01-15", "desc": "Asiento %d" % i,
                    "lines": [{"accountId": "a", "debit": 1, "credit": 0},
                              {"accountId": "a", "debit": 0, "credit": 1}]} for i in range(12000)]
        ledger = json.dumps({"accounts": [{"id": "a", "code": "572", "name": "Banco",
                                           "type": "Activo"}], "entries": entries}).encode()
        auth = b"Host: x\r\nAuthorization: Bearer " + token.encode() + b"\r\nConnection: close\r\n"
        with mock.patch.object(server.Handler, "timeout", 0.5):
            started = time.time()
            with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
                s.sendall(b"PUT /api/data HTTP/1.1\r\n%sContent-Length: %d\r\n\r\n" % (auth, len(ledger)))
                for i in range(0, len(ledger), len(ledger) // 20):
                    s.sendall(ledger[i:i + len(ledger) // 20])
                    time.sleep(0.05)
                self.assertIn(b" 200 ", s.recv(65536).split(b"\r\n")[0])
            self.assertGreater(time.time() - started, 1)
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32768)
            s.settimeout(20)
            with s:
                s.connect(("127.0.0.1", self.port))
                s.sendall(b"GET /api/data HTTP/1.1\r\n" + auth + b"\r\n")
                started, got = time.time(), b""
                for chunk in iter(lambda: s.recv(65536), b""):
                    got += chunk
                    time.sleep(max(0, len(got) / 1.2e6 - (time.time() - started)))
        self.assertGreater(time.time() - started, 1)
        head, _, body = got.partition(b"\r\n\r\n")
        self.assertIn(b"Content-Length: %d\r\n" % len(body), head)
        self.assertEqual(len(json.loads(body)["data"]["entries"]), len(entries))

    def test_en_el_escritorio_solo_se_atiende_a_este_equipo(self):
        """S-58: con DNS rebinding, otra web hablaba con la app como si fuera suya."""
        def ask(host):
            con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            try:
                con.putrequest("GET", "/api/health", skip_host=True)
                if host is not None:
                    con.putheader("Host", host)
                con.endheaders()
                return con.getresponse().status
            finally:
                con.close()
        own = ("127.0.0.1:%d" % self.port, "localhost:8000", "LOCALHOST", "[::1]:8000", None)
        foreign = ("malo.example:8000", "127.0.0.1.malo.example", "192.168.1.5", "[::1", "a b")
        with mock.patch.object(server, "QUIT_WHEN_IDLE", True):
            self.assertEqual([ask(h) for h in own], [200] * len(own))
            self.assertEqual([ask(h) for h in foreign], [421] * len(foreign))
            with mock.patch.object(mail, "APP_URL", "https://malo.example"):
                self.assertEqual(ask("malo.example:8000"), 200, "el dominio que pone el dueño vale")
        # En un servidor propio el nombre lo pone cada cual: no se mira.
        self.assertEqual([ask(h) for h in foreign[:3]], [200] * 3)

    def test_el_registro_no_lleva_caracteres_de_control(self):
        """S-59: la ruta la escribe el cliente y se imprimía en el terminal."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(server, "METRICS", True), \
                socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(b"GET /\x1b[2J\x9b31m\x07\x7f HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            while s.recv(4096):
                pass
            time.sleep(0.2)
        text = out.getvalue()
        self.assertIn(r"/\x1b[2J\x9b31m\x07\x7f", text)
        self.assertIn('"event": "http"', text)
        self.assertEqual([c for c in text if c != "\n" and not c.isprintable()], [])

    def test_cabeceras_frente_a_otras_webs(self):
        """S-60: ni formularios a otro sitio, ni ventanas compartidas, ni recursos."""
        page = self.call("GET", "/")[1]
        self.assertIn("form-action 'self'", page["Content-Security-Policy"])
        self.assertEqual(page["Cross-Origin-Opener-Policy"], "same-origin")
        for path in ("/", "/icon.svg", "/api/health", "/no-existe"):
            self.assertEqual(self.call("GET", path)[1]["Cross-Origin-Resource-Policy"],
                             "same-origin", path)

    def test_tls_a_medias_no_arranca_en_http(self):
        """S-27: con la ruta de la clave mal escrita se servía en claro."""
        for env in ({"NEVERRED_TLS_CERT": __file__},
                    {"NEVERRED_TLS_KEY": __file__},
                    {"NEVERRED_TLS_CERT": __file__, "NEVERRED_TLS_KEY": "/no/existe"},
                    {"NEVERRED_TLS_CERT": __file__, "NEVERRED_TLS_KEY": __file__}):
            with self.subTest(env=env):
                r = subprocess.run(
                    [sys.executable, server.__file__, "--port", "0"],
                    env=dict(os.environ, **env), capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("TLS", r.stderr)
                self.assertNotIn("NeverRed en http", r.stdout)


class PruebasTapadasTest(unittest.TestCase):
    def test_ninguna_prueba_tapa_a_otra(self):
        """Dos clases con el mismo nombre en un fichero: la segunda sustituye a la
        primera y sus pruebas no se ejecutan (pasó aquí de la 2.12.0 a la 2.16.1)."""
        for path in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "*.py")):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for scope in [tree] + [n for n in tree.body if isinstance(n, ast.ClassDef)]:
                names = collections.Counter(n.name for n in scope.body
                                            if isinstance(n, (ast.ClassDef, ast.FunctionDef)))
                self.assertEqual([n for n, times in names.items() if times > 1], [], path)


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(_tmp.name + suffix):
            os.unlink(_tmp.name + suffix)


if __name__ == "__main__":
    unittest.main()
