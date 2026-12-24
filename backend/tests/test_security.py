#!/usr/bin/env python3
"""Regresiones de seguridad de la auditoría de 2.10.0 (S-22 a S-34).

Servidores locales, BD temporal y certificados generados al vuelo: nada sale
del equipo. Las del monitor (S-29, S-30) están en la rama `telemetry-monitor`.
"""
import http.client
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
import mail  # noqa: E402
import ratelimit  # noqa: E402


def serve(srv):
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def make_cert(folder):
    cert, key = os.path.join(folder, "c.pem"), os.path.join(folder, "k.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", cert, "-days", "2",
                    "-subj", "/CN=localhost"],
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
        con = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        hdrs = {"Content-Type": "application/json"}
        if token:
            hdrs["Authorization"] = "Bearer " + token
        hdrs.update({k.replace("_", "-"): v for k, v in headers.items()})
        con.request(method, path, json.dumps(body) if body is not None else None, hdrs)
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
            "/api/telemetry-ingest": [],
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


class CorreoTest(Base):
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
            time.sleep(0.3)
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

    def test_la_demo_recupera_su_nombre(self):
        first = self.call("POST", "/api/demo")[2]["token"]
        self.assertEqual(self.call("PUT", "/api/me", {"name": "Pintada"}, first)[0], 200)
        data = self.call("POST", "/api/demo")[2]
        self.assertEqual(data["user"]["name"], server.DEMO_NAME)


class CorreoTest(unittest.TestCase):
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

            def send_message(self, msg):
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
            if srv._slots._value == srv.MAX_CONNECTIONS:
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


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(_tmp.name + suffix):
            os.unlink(_tmp.name + suffix)


if __name__ == "__main__":
    unittest.main()
