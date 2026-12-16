#!/usr/bin/env python3
"""Regresiones de seguridad de la auditoría de 2.10.0 (S-22 a S-34).

Servidores locales, BD temporal y certificados generados al vuelo: nada sale
del equipo.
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
_sink_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_sink_db.close()
os.environ["NEVERRED_SINK_DB"] = _sink_db.name
os.environ["NEVERRED_FAST_HASH"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
import telemetry_common as common  # noqa: E402
import telemetry_relay as relay  # noqa: E402
import telemetry_sink as sink  # noqa: E402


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
        server._rate.clear()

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
        server._rate.clear()
        codes = []
        for i in range(server.RATE_MAX + 5):
            codes.append(self.login("victima", "fallo-%05d" % i))
            self.login("atacante")
        self.assertIn(429, codes)
        self.assertLessEqual(codes.count(401), server.RATE_MAX)

    def test_equivocarse_dos_veces_deja_entrar(self):
        self.register("despistado")
        server._rate.clear()
        for _ in range(2):
            self.assertEqual(self.login("despistado", "otra-clave"), 401)
        for _ in range(server.RATE_MAX + 5):   # acertar no consume cupo
            self.assertEqual(self.login("despistado"), 200)

    def test_limite_por_cuenta_desde_muchas_ip(self):
        self.register("repartida")
        server._rate.clear()
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            codes = [self.login("repartida", "fallo-0000", X_Forwarded_For="10.0.0.%d" % i)
                     for i in range(server.RATE_MAX * server.ACCOUNT_FACTOR + 2)]
        self.assertEqual(codes[-2:], [429, 429])
        self.assertEqual(codes[0], 401)

    def test_la_contrasena_no_se_adivina_con_la_sesion(self):
        """S-31: cambiar la contraseña o borrar la cuenta no tenían límite."""
        token = self.register("robada")
        for method, path, extra in (("POST", "/api/password", {"new": "nueva-clave-1"}),
                                    ("DELETE", "/api/account", {})):
            server._rate.clear()
            codes = [self.call(method, path, dict(extra, current="mal-%04d" % i), token)[0]
                     for i in range(server.RATE_MAX + 1)]
            self.assertEqual(codes[0], 403)
            self.assertEqual(codes[-1], 429)
        server._rate.clear()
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
        self.assertEqual(self.call("GET", "/api/me", token=first)[0], 401)
        self.assertNotIn("Dato privado", json.dumps(
            self.call("GET", "/api/data", token=second)[2]))

    def test_demo_y_registro_se_pueden_cerrar(self):
        self.assertEqual(self.call("POST", "/api/demo")[0], 200)
        with mock.patch.object(server, "DEMO_ENABLED", False), \
                mock.patch.object(server, "REGISTRATION_ENABLED", False):
            self.assertEqual(self.call("POST", "/api/demo")[0], 403)
            self.assertEqual(self.call("POST", "/api/login", {
                "email": server.DEMO_EMAIL, "password": server.DEMO_PASSWORD})[0], 403)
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
                    server._rate.clear()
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
        with mock.patch.object(server, "_send_reset_email", slow):
            started = time.time()
            st, _, _ = self.call("POST", "/api/reset-request", {"email": "conocida@t.local"})
            self.assertEqual(st, 200)
            self.assertLess(time.time() - started, 0.6)
            self.assertTrue(sent.wait(5))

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
                    server._send_reset_email("a@t.local", "enlace")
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


class MonitorTest(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from http.server import ThreadingHTTPServer
        sink.init_db()
        cls.sink_srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        cls.sink_port = serve(cls.sink_srv)

    @classmethod
    def tearDownClass(cls):
        cls.sink_srv.shutdown()
        cls.sink_srv.server_close()
        super().tearDownClass()

    KEY = "ssh-ed25519 " + "A" * 68
    OTHER = "ssh-ed25519 " + "B" * 68

    def enroll(self, iid, key=None):
        st, _, data = self.call("POST", "/api/telemetry-enroll",
                                {"install_id": iid, "pubkey": key or self.KEY},
                                port=self.sink_port)
        return st, data.get("enroll")

    def identity(self, iid):
        con = sink.db()
        row = con.execute("SELECT pubkey, status FROM sink_identities"
                          " WHERE install_id = ?", (iid,)).fetchone()
        con.close()
        return tuple(row) if row else None

    def execute(self, sql, *args):
        con = sink.db()
        con.execute(sql, args)
        con.commit()
        con.close()

    def test_un_tercero_no_revoca_una_instalacion(self):
        """S-29: bastaba el identificador para cambiarle la clave."""
        self.assertEqual(self.enroll("instalacion-1"), (200, "pending"))
        self.execute("UPDATE sink_identities SET status = 'approved'"
                     " WHERE install_id = 'instalacion-1'")
        self.assertEqual(self.enroll("instalacion-1", self.OTHER), (200, "pending"))
        self.assertEqual(self.identity("instalacion-1"), (self.KEY, "approved"))
        self.assertEqual(self.enroll("instalacion-1"), (200, "approved"))
        # Revocada por el coordinador, la clave nueva sí puede pedir el alta.
        self.execute("UPDATE sink_identities SET status = 'rejected'"
                     " WHERE install_id = 'instalacion-1'")
        self.enroll("instalacion-1", self.OTHER)
        self.assertEqual(self.identity("instalacion-1"), (self.OTHER, "pending"))

    def test_altas_en_espera_acotadas(self):
        self.execute("DELETE FROM sink_identities")
        with mock.patch.object(sink, "PENDING_MAX", 2):
            self.assertEqual(self.enroll("espera-01")[0], 200)
            self.assertEqual(self.enroll("espera-02")[0], 200)
            self.assertEqual(self.enroll("espera-03")[0], 503)
            self.assertEqual(self.enroll("espera-01")[0], 200)
            old = int(time.time()) - (sink.PENDING_DAYS + 1) * 86400
            self.execute("UPDATE sink_identities SET updated_at = ?"
                         " WHERE install_id = 'espera-01'", old)
            self.assertEqual(self.enroll("espera-03")[0], 200)

    def test_datos_extranos_reciben_400(self):
        """S-30: tipos inesperados o enteros enormes daban un error interno."""
        good = {"event": "vista_diario", "date": "2026-12-16", "hour": "10", "count": 1}
        def payload(stats=None, **change):
            return {"install_id": "instalacion-9", "signature": "x",
                    "aggregates": [dict(good, **change)], "client_stats": stats or {}}
        self.assertIsNone(common.validate_payload(payload()))
        for bad in (payload(event=["a"]), payload(event={"a": 1}),
                    payload(date="2026-02-30"), payload(date="2026-12-16\n"),
                    payload(date="２０２６-12-16"), payload(hour="10\n"),
                    payload(stats={"total_sends": 10 ** 30})):
            with self.subTest(bad=bad):
                st, _, _ = self.call("POST", "/api/telemetry-ingest", bad, port=self.sink_port)
                self.assertEqual(st, 400)

    def test_conexion_a_medias_se_corta(self):
        srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler, "http://127.0.0.1:1")
        port = serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        for handler, p in ((sink.Handler, self.sink_port), (relay.RelayHandler, port)):
            self.assertLessEqual(handler.timeout, 30)
            with self.subTest(p=p), mock.patch.object(handler, "timeout", 0.5):
                s = socket.create_connection(("127.0.0.1", p))
                s.settimeout(5)
                s.sendall(b"POST /api/telemetry-ingest HTTP/1.1\r\nHost: x\r\n"
                          b"Content-Length: 100\r\n\r\n{")
                while s.recv(4096):
                    pass
                s.close()


def tearDownModule():
    for path in (_tmp.name, _sink_db.name):
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.unlink(path + suffix)


if __name__ == "__main__":
    unittest.main()
