#!/usr/bin/env python3
"""Tests del backend de NeverRed (solo stdlib, sin dependencias).

Uso desde la raíz del repo:
    python3 backend/tests/test_server.py
"""
import collections
import json
import os
import re
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.request
import urllib.error
import gzip
import hashlib
import http.client

# BD temporal ANTES de importar el servidor (lee el entorno al importar)
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import server  # noqa: E402
import auditlog  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402
import routes_auth  # noqa: E402
import static  # noqa: E402


def remove_db(path):
    """La BD y lo que SQLite deja al lado."""
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(path + suffix)
        except OSError:
            pass


def tearDownModule():
    remove_db(_tmp.name)


def call(port, path, method="GET", payload=None, token=None, origin=None,
         cookie=None, if_match=None, page=None, agent=None):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if cookie:
        req.add_header("Cookie", cookie)
    if origin:
        req.add_header("Origin", origin)
    if if_match:
        req.add_header("If-Match", if_match)
    if page is not None:  # de quién es la página que pide (D-131)
        req.add_header("X-NeverRed-User", str(page))
    if agent:
        req.add_header("User-Agent", agent)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, dict(e.headers), body


def get_raw(port, path):
    """GET sin interpretar el cuerpo (para estáticos HTML/JS/SVG)."""
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path))
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def mkuser(port, tag):
    st, _, data = call(port, "/api/register", "POST",
                       {"name": tag, "email": "%s@t.local" % tag, "password": "secreta123"})
    assert st == 201, (st, data)
    return data["token"]


VALID_DATA = {
    "accounts": [{"id": "a1", "code": "572", "name": "Banco", "type": "Activo"}],
    "entries": [{"id": "e1", "date": "2026-01-15", "desc": "Apertura",
                 "lines": [{"accountId": "a1", "debit": 100, "credit": 0},
                           {"accountId": "a1", "debit": 0, "credit": 100}]}],
    "seq": 2, "currency": "EUR",
}


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()
        time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        ratelimit._rate.clear()

    def test_health(self):
        st, _, body = call(self.port, "/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(body["ok"])
        # Identificador de carcasa (RC-05): independiente de la versión.
        self.assertEqual(body.get("build"), server.SHELL)

    def test_500_framing(self):
        orig = server.Handler.do_GET
        def boom(self):
            raise RuntimeError("fallo de prueba")
        server.Handler.do_GET = boom
        try:
            st, headers, raw = get_raw(self.port, "/api/health")
        finally:
            server.Handler.do_GET = orig
        self.assertEqual(st, 500)
        self.assertEqual(int(headers["Content-Length"]), len(raw))
        self.assertEqual(json.loads(raw.decode())["error"], "Error interno.")

    def test_register_carrera_409(self):
        """ Carrera de registro: dos+ hilos con el mismo email a la vez.
        Nunca 500: el IntegrityError del índice UNIQUE se captura y sale 409
        (o el 429 del rate-limit global de arranque)."""
        # Hash barato: el test valida la lógica de carrera, no PBKDF2.
        hbarato = "pbkdf2$1$ab$cd"
        with unittest.mock.patch.object(routes_auth, "hash_password",
                                        lambda pw, salt=None: hbarato):
            email = "race@test.local"
            resultados = []
            exs = []
            lock = threading.Lock()

            def go():
                try:
                    st, _, _ = call(self.port, "/api/register", "POST",
                                    {"email": email, "password": "secreta123",
                                     "name": "R"})
                except Exception as e:
                    st = -1
                    exs.append(repr(e))
                with lock:
                    resultados.append(st)

            hilos = [threading.Thread(target=go) for _ in range(8)]
            for t in hilos:
                t.start()
            for t in hilos:
                t.join(20)
            self.assertEqual(len(resultados), 8)
            self.assertNotIn(-1, resultados, "excepciones: %r" % exs)
            self.assertNotIn(500, resultados)
            self.assertIn(201, resultados)
            self.assertTrue(all(s in (201, 409, 429) for s in resultados),
                            "códigos inesperados: %r" % resultados)

    def test_cabeceras_privacidad(self):
        # Referrer-Policy y Permissions-Policy en TODO tipo de respuesta:
        # estático HTML, API JSON y preflight OPTIONS (punto único).
        st, h, _ = get_raw(self.port, "/")
        self.assertEqual(st, 200)
        self.assertEqual(h.get("Referrer-Policy"), "no-referrer")
        self.assertIn("camera=()", h.get("Permissions-Policy", ""))
        self.assertIsNone(h.get("Strict-Transport-Security"))
        st, h, _ = call(self.port, "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(h.get("Referrer-Policy"), "no-referrer")
        st, h, _ = call(self.port, "/api/health", "OPTIONS", origin=None)
        self.assertEqual(st, 204)
        self.assertEqual(h.get("Referrer-Policy"), "no-referrer")

    def test_hsts_solo_con_tls(self):
        # S-08: no fijar HSTS en HTTP local; sí cuando el servidor sirve TLS.
        with unittest.mock.patch.object(server, "COOKIE_SECURE", True):
            st, h, _ = call(self.port, "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(h.get("Strict-Transport-Security"), "max-age=31536000")

    def test_server_header_sin_python(self):
        # B-12: Server informa la versión de la app sin destapar la de
        # Python del sistema (sys_version vacío, como relay y sink).
        st, h, _ = call(self.port, "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(h.get("Server"), "NeverRed/" + server.VERSION)

    def test_preflight_max_age(self):
        # El preflight se cachea en el navegador (Access-Control-Max-Age).
        st, h, _ = call(self.port, "/api/data", "OPTIONS",
                        origin="http://127.0.0.1:%d" % self.port)
        self.assertEqual(st, 204)
        self.assertEqual(h.get("Access-Control-Max-Age"), "86400")

    def test_register_login_datos(self):
        tok = mkuser(self.port, "flujo")
        st, _, me = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(me["user"]["email"], "flujo@t.local")
        st, _, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(got["data"], {})
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        st, _, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(got["data"]["entries"][0]["desc"], "Apertura")

    def test_registro_invalido(self):
        st, _, b = call(self.port, "/api/register", "POST",
                        {"name": "x", "email": "mal", "password": "secreta123"})
        self.assertEqual(st, 400)
        st, _, b = call(self.port, "/api/register", "POST",
                        {"name": "x", "email": "corta@t.local", "password": "corta"})
        self.assertEqual(st, 400)
        mkuser(self.port, "dupe")
        st, _, b = call(self.port, "/api/register", "POST",
                        {"name": "x", "email": "dupe@t.local", "password": "secreta123"})
        self.assertEqual(st, 409)
        st, _, b = call(self.port, "/api/login", "POST",
                        {"email": "dupe@t.local", "password": "incorrecta00"})
        self.assertEqual(st, 401)

    def test_rate_limit(self):
        ratelimit._rate["entrar:127.0.0.1"] = [ratelimit.RATE_MAX, int(time.time()) + 600]
        st, _, b = call(self.port, "/api/login", "POST",
                        {"email": "nadie@t.local", "password": "secreta123"})
        self.assertEqual(st, 429)

    def test_aislamiento(self):
        ta, tb = mkuser(self.port, "aisA"), mkuser(self.port, "aisB")
        call(self.port, "/api/data", "PUT", VALID_DATA, token=ta)
        st, _, got = call(self.port, "/api/data", token=tb)
        self.assertEqual(got["data"], {})

    def test_cambio_password(self):
        st, _, d = call(self.port, "/api/register", "POST",
                        {"name": "pw", "email": "pw@t.local", "password": "secreta123"})
        t1 = d["token"]
        st, _, d = call(self.port, "/api/login", "POST",
                        {"email": "pw@t.local", "password": "secreta123"})
        t2 = d["token"]
        st, _, _ = call(self.port, "/api/password", "POST",
                        {"current": "otra00000", "new": "nueva00000"}, token=t1)
        self.assertEqual(st, 403)
        st, _, _ = call(self.port, "/api/password", "POST",
                        {"current": "secreta123", "new": "corta"}, token=t1)
        self.assertEqual(st, 400)
        st, _, _ = call(self.port, "/api/password", "POST",
                        {"current": "secreta123", "new": "nueva00000"}, token=t1)
        self.assertEqual(st, 200)
        st, _, _ = call(self.port, "/api/me", token=t2)   # otra sesión, cerrada
        self.assertEqual(st, 401)
        st, _, _ = call(self.port, "/api/me", token=t1)   # la mía sigue válida
        self.assertEqual(st, 200)
        st, _, _ = call(self.port, "/api/login", "POST",
                        {"email": "pw@t.local", "password": "nueva00000"})
        self.assertEqual(st, 200)

    def test_borrar_cuenta(self):
        tok = mkuser(self.port, "adios")
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "incorrecta"}, token=tok)
        self.assertEqual(st, 403)  # sin la contraseña no se borra
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)
        st, _, _ = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 401)
        st, _, _ = call(self.port, "/api/login", "POST",
                        {"email": "adios@t.local", "password": "secreta123"})
        self.assertEqual(st, 401)

    def test_borrar_cuenta_anonimiza_audit(self):
        # Tras "eliminar mi cuenta", audit_log no conserva su estela
        # (user_id a NULL y detail vacío — p. ej. el email del register),
        # conservando el contador de hechos.
        email = "estela@t.local"
        tok = mkuser(self.port, "estela")
        uid = server.db().execute(
            "SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
        con = server.db()
        init_rows = con.execute(
            "SELECT COUNT(*) FROM audit_log WHERE user_id = ?", (uid,)).fetchone()[0]
        self.assertGreater(init_rows, 0)   # register + demo… ya quedó auditada
        con.close()
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        self.assertEqual(
            con.execute("SELECT COUNT(*) FROM audit_log WHERE user_id = ?",
                        (uid,)).fetchone()[0], 0)
        self.assertEqual(
            con.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'register'"
                        " AND detail = ?", (email,)).fetchone()[0], 0)
        deletes = con.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'account_delete'"
            " AND user_id IS NULL AND detail = ''").fetchone()[0]
        self.assertGreaterEqual(deletes, 1)
        con.close()

    def test_borrar_cuenta_no_deja_el_correo_en_ninguna_tabla(self):
        """S-20: tampoco el de los accesos fallidos, que no llevan user_id."""
        email = "rastro@t.local"
        tok = mkuser(self.port, "rastro")
        for who in (email, "ajeno-rastro@t.local"):
            st, _, _ = call(self.port, "/api/login", "POST",
                            {"email": who, "password": "no-es-esta"})
            self.assertEqual(st, 401)
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")]
        for table in tables:
            for row in con.execute('SELECT * FROM "%s"' % table):
                self.assertNotIn(email, [str(v) for v in tuple(row)], table)
        # El de otra persona se conserva: solo se limpia el propio.
        self.assertEqual(con.execute(
            "SELECT COUNT(*) FROM audit_log WHERE detail = 'ajeno-rastro@t.local'"
        ).fetchone()[0], 1)
        con.close()

    def _put_text(self, tok, amount):
        """PUT con el importe escrito tal cual en el JSON (sin pasar por float)."""
        text = json.dumps(VALID_DATA).replace('"debit": 100', '"debit": %s' % amount, 1)
        self.assertIn(amount, text)
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            started = time.time()
            con.request("PUT", "/api/data", text,
                        {"Content-Type": "application/json",
                         "Authorization": "Bearer " + tok})
            res = con.getresponse()
            res.read()
            return res.status, time.time() - started
        finally:
            con.close()

    def test_importes_enormes_se_rechazan_al_momento(self):
        """S-13: ni el exponente ni un entero larguísimo bloquean el servidor."""
        tok = mkuser(self.port, "enorme")
        for amount in ("1e300000", "1e999990", "1e3", "9" * 2000000,
                       '"1_000"', "10000000000000", "Infinity"):
            status, seconds = self._put_text(tok, amount)
            self.assertEqual(status, 400, amount[:20])
            self.assertLess(seconds, 2, amount[:20])
        # Sin sesión tampoco: el límite está en la lectura del JSON, y un cuerpo que
        # no puede ser de un formulario se rechaza sin esperar a que llegue (S-69).
        started = time.time()
        for size, body in ((60000, '{"email": %s}' % ("9" * 59989)), (2000000, "")):
            con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            con.request("POST", "/api/login", body, {"Content-Type": "application/json",
                                                     "Content-Length": str(size)})
            self.assertEqual(con.getresponse().status, 400, size)
            con.close()
        self.assertLess(time.time() - started, 2)

    def test_datos_guardados_fuera_de_limites_no_se_pierden(self):
        """D-62: lo que la 2.9.1 aceptó se sigue leyendo o se explica."""
        tok = mkuser(self.port, "antiguo")
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        uid = con.execute("SELECT id FROM users WHERE email = 'antiguo@t.local'"
                          ).fetchone()["id"]
        raw = con.execute("SELECT data FROM user_data WHERE user_id = ?",
                          (uid,)).fetchone()["data"]

        def store(cents):
            con.execute("UPDATE user_data SET data = ? WHERE user_id = ?",
                        (raw.replace("10000", cents), uid))
            con.commit()

        # Por encima del máximo: se lee para poder corregirlo.
        store("9007199254740993")
        st, _, body = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        self.assertGreater(body["data"]["entries"][0]["lines"][0]["debit"], 9e13)
        st, _, rep = call(self.port, "/api/diagnose", token=tok)
        self.assertFalse(rep["ok"])
        # `1e300000` guardado: antes devolvía Infinity, que no es JSON.
        store("1" + "0" * 300002)
        started = time.time()
        st, _, body = call(self.port, "/api/data", token=tok)
        self.assertEqual((st, body["code"]), (500, "data_unreadable"))
        self.assertLess(time.time() - started, 2)
        con.close()

    def test_audit_tope_por_tamano(self):
        # B-8/A-3-9: audit_log no puede engordar sin límite entre purgas por
        # fecha — tras cada inserción solo se conservan las AUDIT_MAX filas
        # más recientes (tope configurable con NEVERRED_AUDIT_MAX).
        limite, anterior = 5, auditlog.AUDIT_MAX
        auditlog.AUDIT_MAX = limite
        try:
            for i in range(12):
                auditlog.audit("login_fail", detail="tope%d" % i)
            con = server.db()
            total = con.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action = 'login_fail'"
                " AND detail LIKE 'tope%'").fetchone()[0]
            primera = con.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action = 'login_fail'"
                " AND detail = 'tope0'").fetchone()[0]
            ultima = con.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action = 'login_fail'"
                " AND detail = 'tope11'").fetchone()[0]
            con.close()
        finally:
            auditlog.AUDIT_MAX = anterior
        self.assertLessEqual(total, limite)   # cabe el tope, no más
        self.assertEqual(primera, 0)          # las viejas quedan fuera
        self.assertEqual(ultima, 1)           # las recientes se conservan

    def test_los_accesos_no_borran_los_cambios_de_seguridad(self):
        """S-76: el tope era común y 5000 accesos fallidos borraban lo que había hecho quien
        administra, que tiene que durar 90 días."""
        now = int(time.time())
        con = server.db()
        con.execute("DELETE FROM audit_log")
        con.commit()
        con.close()
        kinds = ("admin_on", "2fa_off", "password_change")
        with unittest.mock.patch.object(auditlog, "AUDIT_MAX", 5):
            for kind in kinds:
                auditlog.audit(kind, 1, "por=1")
            for i in range(30):
                auditlog.audit("login_fail", detail="otro%d" % i)
            for i in range(12):  # y al revés: los cambios no gastan el sitio de los accesos
                auditlog.audit("admin_reset", 1, "por=1")
            auditlog.audit("login_fail", detail="el último")
        con = server.db()
        try:
            left = collections.Counter(r[0] for r in con.execute("SELECT action FROM audit_log"))
            self.assertEqual(left, {"admin_on": 1, "2fa_off": 1, "password_change": 1,
                                    "login_fail": 5, "admin_reset": 12})
            # Por fecha se van todos, a los 90 días y ni uno antes.
            con.execute("UPDATE audit_log SET ts = ? WHERE action = 'admin_on'",
                        (now - auditlog.AUDIT_DAYS * 86400,))
            con.execute("UPDATE audit_log SET ts = ? WHERE action = '2fa_off'",
                        (now - auditlog.AUDIT_DAYS * 86400 + 60,))
            con.commit()
            with unittest.mock.patch.object(server, "_last_session_cleanup", 0):
                self.assertTrue(server.cleanup_sessions(con, now))
            con.commit()
            left = {r[0] for r in con.execute("SELECT action FROM audit_log")}
            self.assertEqual(left, {"2fa_off", "password_change", "login_fail", "admin_reset"})
        finally:
            con.close()

    def test_lo_que_se_conserva_es_lo_que_se_anota(self):
        """S-76: si alguien cambia el nombre de una acción, dejaría de protegerse sin avisar. Y una
        nueva obliga a decidir en qué grupo va."""
        folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ""
        for name in os.listdir(folder):
            if name.endswith(".py") and name != "auditlog.py":
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    code += f.read()
        missing = [kind for kind in auditlog.KEPT if '"%s"' % kind not in code]
        self.assertEqual(missing, [])
        noted = {kind for call in re.findall(r"audit\(([^,)]+)", code) for kind in re.findall(r'"(\w+)"', call)}
        self.assertEqual(noted - set(auditlog.KEPT), {
            "2fa_fail", "demo", "email_verified", "login", "login_fail", "market_add", "market_del",
            "market_key", "market_key_del", "market_order", "register", "rename", "reset_request",
            "sessions_rotate", "snapshot_create", "snapshot_restore", "telemetry_consent", "terms_accept"})

    def test_validacion_datos(self):
        tok = mkuser(self.port, "val")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["entries"][0]["lines"][1]["credit"] = 50  # descuadre
        st, _, b = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["entries"][0]["lines"][0]["accountId"] = "xxx"
        st, _, b = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["entries"][0]["date"] = "2026-13-99"
        st, _, b = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)

    def test_validacion_duplicados_seq_divisa(self):
        """D-08: IDs duplicados, seq no entero y divisa no ISO se rechazan."""
        tok = mkuser(self.port, "dups")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["accounts"].append(dict(bad["accounts"][0]))
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["seq"] = "no-es-un-numero"
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["seq"] = True
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["currency"] = "<script>"
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)

    def test_cors(self):
        # Origen propio (mismo host y puerto): se refleja.
        own = "http://127.0.0.1:%d" % self.port
        _, h, _ = call(self.port, "/api/health", origin=own)
        self.assertEqual(h.get("Access-Control-Allow-Origin"), own)
        self.assertEqual(h.get("Vary"), "Origin")
        # Otro puerto del mismo host: ya NO se permite (antes sí).
        _, h, _ = call(self.port, "/api/health", origin="http://127.0.0.1:9999")
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))
        _, h, _ = call(self.port, "/api/health", origin="http://localhost:%d" % self.port)
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))
        # `null` (file://, iframes sandbox) ya no se permite (RC-06).
        _, h, _ = call(self.port, "/api/health", origin="null")
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))
        _, h, _ = call(self.port, "/api/health", origin="https://maligno.example")
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))

    def test_estaticos_lista_blanca(self):
        # Lo que la app necesita se sirve…
        for path, ctype in (("/", "text/html"), ("/app.js", "javascript"),
                            ("/styles.css", "text/css"), ("/sw.js", "javascript"),
                            ("/js/main.mjs", "javascript"),
                            ("/lib/contabilidad.js", "javascript"),
                            ("/lib/served.js", "javascript"),
                            ("/assets/avatars/a.svg", "image/svg+xml"),
                            ("/manifest.webmanifest", "manifest+json")):
            st, h, body = get_raw(self.port, path)
            self.assertEqual(st, 200, path)
            self.assertIn(ctype, h.get("Content-Type", ""), path)
            self.assertGreater(len(body), 0, path)
        # …y lo que no está en la lista blanca no se expone.
        for path in ("/REPORT.MD", "/README.md", "/Dockerfile", "/.dockerignore",
                     "/packaging/linux/build.sh", "/frontend/tests/market.test.mjs",
                     "/docs/NeverRed-Inicio.jpeg"):
            st, _, _ = get_raw(self.port, path)
            self.assertEqual(st, 404, path)
        # Salidas del árbol y backend: prohibido explícito.
        for path in ("/backend/server.py", "/../../etc/passwd", "/.git/config"):
            st, _, _ = get_raw(self.port, path)
            self.assertIn(st, (403, 404), path)
        # Archivo inexistente con extensión: 404 real, no index.html con 200.
        st, h, body = get_raw(self.port, "/no-existe.js")
        self.assertEqual(st, 404)
        self.assertNotIn(b"<!doctype html", body.lower())

    def test_la_cache_de_estaticos_no_crece_con_la_ruta(self):
        """S-53: cada forma de escribir la misma ruta guardaba otra copia del
        fichero y de su gzip: 400 peticiones sumaban 70 MB."""
        static._STATIC_CACHE.clear()
        self.assertEqual(get_raw(self.port, "/js/auth.mjs")[0], 200)
        for path in ("/js/./auth.mjs", "/js//auth.mjs", "/js/././auth.mjs", "/js/%2e/auth.mjs",
                     "/js/%2Fauth.mjs", "/js/auth.mjs/", "/js/i18n/.././auth.mjs"):
            self.assertIn(get_raw(self.port, path)[0], (403, 404), path)
        self.assertEqual(list(static._STATIC_CACHE), ["js/auth.mjs"])

    def test_la_cache_de_estaticos_tiene_tope(self):
        """S-53: en un disco que no distingue mayúsculas, cada variante es una
        ruta válida: el tope acota la memoria pase lo que pase."""
        with unittest.mock.patch.object(static, "STATIC_CACHE_MAX", 3):
            static._STATIC_CACHE.clear()
            for path in ("/app.js", "/styles.css", "/sw.js", "/icon.svg", "/app.js"):
                self.assertEqual(get_raw(self.port, path)[0], 200, path)
                self.assertLessEqual(len(static._STATIC_CACHE), 3)

    def test_ids_peligrosos_rechazados(self):
        tok = mkuser(self.port, "ids")
        malo = json.loads(json.dumps(VALID_DATA))
        malo["accounts"][0]["id"] = "\" onmouseover=\"alert(1)"
        st, _, _ = call(self.port, "/api/data", "PUT", malo, token=tok)
        self.assertEqual(st, 400)
        malo = json.loads(json.dumps(VALID_DATA))
        malo["entries"][0]["id"] = "e1'><script>alert(1)</script>"
        st, _, _ = call(self.port, "/api/data", "PUT", malo, token=tok)
        self.assertEqual(st, 400)
        # Los IDs normales (uid() del frontal) siguen valiendo.
        ok = json.loads(json.dumps(VALID_DATA))
        ok["accounts"][0]["id"] = "a-1_b.2:c"
        ok["entries"][0]["lines"][0]["accountId"] = "a-1_b.2:c"
        ok["entries"][0]["lines"][1]["accountId"] = "a-1_b.2:c"
        st, _, _ = call(self.port, "/api/data", "PUT", ok, token=tok)
        self.assertEqual(st, 200)

    def test_sesiones_y_auditoria(self):
        import server as srv
        import sqlite3
        st, _, d = call(self.port, "/api/register", "POST",
                        {"name": "ses", "email": "ses@t.local", "password": "secreta123"})
        t1 = d["token"]
        st, _, d = call(self.port, "/api/login", "POST",
                        {"email": "ses@t.local", "password": "secreta123"})
        t2 = d["token"]
        st, _, got = call(self.port, "/api/sessions", token=t1)
        self.assertEqual(st, 200)
        self.assertEqual(len(got["sessions"]), 2)
        cur = [s for s in got["sessions"] if s["current"]]
        self.assertEqual(len(cur), 1)
        st, _, done = call(self.port, "/api/sessions/rotate", "POST", token=t1)
        self.assertEqual(st, 200)
        self.assertEqual(done["closed"], 1)
        st, _, _ = call(self.port, "/api/me", token=t2)
        self.assertEqual(st, 401)
        st, _, _ = call(self.port, "/api/me", token=t1)
        self.assertEqual(st, 200)
        st, _, me = call(self.port, "/api/me", token=t1)
        self.assertEqual(st, 200)
        con = sqlite3.connect(srv.DB_PATH)
        acts = [r[0] for r in con.execute(
            "SELECT action FROM audit_log WHERE user_id = ? ORDER BY id",
            (me["user"]["id"],))]
        con.close()
        for a in ("register", "login", "sessions_rotate"):
            self.assertIn(a, acts)

    def test_validacion_extra(self):
        tok = mkuser(self.port, "extra")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["budgets"] = {"a1": -5}
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["recurring"] = [{"desc": "x", "day": 99, "lines": bad["entries"][0]["lines"]}]
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        good = json.loads(json.dumps(VALID_DATA))
        good["budgets"] = {"a1": 200}
        good["recurring"] = [{"id": "r1", "desc": "Alquiler",
                              "day": 5, "lastRun": "2026-09",
                              "lines": good["entries"][0]["lines"]}]
        st, _, _ = call(self.port, "/api/data", "PUT", good, token=tok)
        self.assertEqual(st, 200)
        st, _, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(got["data"]["budgets"], {"a1": 200})
        self.assertEqual(len(got["data"]["recurring"]), 1)

    def test_etag_y_conflicto(self):
        tok = mkuser(self.port, "etag")
        st, h, _ = call(self.port, "/api/data", token=tok)
        etag = h.get("ETag")
        self.assertTrue(etag)
        # PUT sin If-Match funciona y rota el etag
        st, h2, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        self.assertNotEqual(h2.get("ETag"), etag)
        # PUT con etag viejo = 409 con los datos del servidor
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/data" % self.port, method="PUT",
            data=json.dumps(VALID_DATA).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + tok, "If-Match": etag})
        try:
            urllib.request.urlopen(req)
            self.fail("debió dar 409")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 409)
            body = json.loads(e.read().decode())
            self.assertIn("entries", body["server"])
        # con el etag nuevo sí entra
        req.add_header("If-Match", h2["ETag"])
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)
        # Validador débil exacto: If-None-Match con prefijo W/ real casado con
        # _etag_matches (el lstrip suelto anterior habría dejado p. ej.
        # "WoW/…" pasar). Sobre estáticos.
        etag = None
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/app.js")
        r = conn.getresponse()
        r.read()
        etag = r.headers.get("ETag")
        self.assertTrue(etag)
        conn.request("GET", "/app.js", headers={"If-None-Match": 'W/"' + etag.strip('"') + '"'})
        r = conn.getresponse()
        r.read()
        self.assertEqual(r.status, 304)
        # Y un tag sin correspondencia con el prefijo NO casaba (robustez):
        conn.request("GET", "/app.js", headers={"If-None-Match": 'WoW/"' + etag.strip('"') + '"'})
        r = conn.getresponse()
        r.read()
        self.assertEqual(r.status, 200)
        conn.close()

    def test_put_concurrente_un_solo_ganador(self):
        """D-01: con el mismo If-Match, solo una escritura puede ganar.

        Antes del arreglo el SELECT+UPDATE no era atómico y varias peticiones
        simultáneas devolvían 200 (la última pisaba a las demás sin 409).
        """
        tok = mkuser(self.port, "race")
        st, h, _ = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        etag = h.get("ETag")
        self.assertTrue(etag)
        n = 5
        barrier = threading.Barrier(n)
        results = []
        lock = threading.Lock()

        def put(i):
            payload = dict(VALID_DATA)
            payload["entries"] = [dict(VALID_DATA["entries"][0],
                                       desc="Cambio %d" % i)]
            barrier.wait()
            code, _, _ = call(self.port, "/api/data", "PUT", payload,
                              token=tok, if_match=etag)
            with lock:
                results.append(code)

        threads = [threading.Thread(target=put, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count(200), 1, results)
        self.assertEqual(results.count(409), n - 1, results)

    def test_el_libro_va_comprimido_y_con_su_version(self):
        """D-110 y D-129: gzip si el cliente lo admite, 304 si ya lo tiene, y la
        versión también en el cuerpo, donde ningún proxy la cambia."""
        tok = mkuser(self.port, "comprimido")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)

        def get(**headers):
            c.request("GET", "/api/data", headers=dict(
                {k.replace("_", "-"): v for k, v in headers.items()},
                Authorization="Bearer " + tok))
            r = c.getresponse()
            return r.status, r.headers, r.read()
        st, h, body = get(Accept_Encoding="gzip")
        self.assertEqual((st, h["Content-Encoding"]), (200, None), "vacío no merece la pena")
        big = dict(VALID_DATA, entries=[dict(VALID_DATA["entries"][0], id="e%d" % i)
                                        for i in range(60)])
        st, saved, _ = call(self.port, "/api/data", "PUT", big, token=tok)
        self.assertEqual(st, 200)
        st, plain, raw = get()
        self.assertEqual((st, plain["Content-Encoding"]), (200, None))
        st, packed, body = get(Accept_Encoding="gzip, deflate, br")
        self.assertEqual((st, packed["Content-Encoding"], packed["Vary"]),
                         (200, "gzip", "Accept-Encoding"))
        self.assertLess(len(body), len(raw) // 5)
        self.assertEqual(gzip.decompress(body), raw)
        self.assertEqual(json.loads(raw)["etag"], saved["ETag"])
        self.assertEqual(plain["ETag"], saved["ETag"])
        st, h, body = get(If_None_Match=saved["ETag"])
        self.assertEqual((st, body, h["ETag"], h["Cache-Control"]),
                         (304, b"", saved["ETag"], "no-store"))
        self.assertEqual(get(If_None_Match="otra")[0], 200)
        call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(get(If_None_Match=saved["ETag"])[0], 200, "ha cambiado")
        # Un conflicto trae el libro entero: también comprimido.
        call(self.port, "/api/data", "PUT", big, token=tok)
        c.request("PUT", "/api/data", json.dumps(VALID_DATA), {
            "Authorization": "Bearer " + tok, "If-Match": "vieja", "Accept-Encoding": "gzip"})
        r = c.getresponse()
        self.assertEqual((r.status, r.headers["Content-Encoding"]), (409, "gzip"))
        self.assertEqual(len(json.loads(gzip.decompress(r.read()))["server"]["entries"]), 60)

    def test_medio_emoji_no_impide_guardar(self):
        """D-130: la mitad de un emoji, recortado al importar, daba un 500 y la
        app reintentaba sin fin sin guardar ya ningún cambio."""
        tok = mkuser(self.port, "emoji")

        def put(desc):
            body = json.dumps(dict(VALID_DATA, entries=[dict(VALID_DATA["entries"][0], desc="X")]))
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("PUT", "/api/data", body.replace('"desc": "X"', '"desc": "%s"' % desc),
                      {"Authorization": "Bearer " + tok})
            st = c.getresponse().status
            c.close()
            self.assertEqual(st, 200, desc)
            return call(self.port, "/api/data", token=tok)[2]["data"]["entries"][0]["desc"]
        self.assertEqual(put(r"Cena \ud83c"), "Cena \ufffd")
        self.assertEqual(put(r"\udf55 cena \uD83C\u0041"), "\ufffd cena \ufffdA")
        self.assertEqual(put(r"\ud83c\ud83c\udf55"), "\ufffd\U0001f355")
        # Un emoji entero, escapado o no, y una barra escrita a mano no cambian.
        self.assertEqual(put(r"\ud83c\udf55 y \ud83C\uDF55"), "\U0001f355 y \U0001f355")
        self.assertEqual(put(r"\\ud83c \\\\ud83c \u00e9\n"), "\\ud83c \\\\ud83c \u00e9\n")
        st, _, data = call(self.port, "/api/me", "PUT", {"name": "Ana \ud83c"}, token=tok)
        self.assertEqual((st, data["user"]["name"]), (200, "Ana \ufffd"))

    def test_put_repara_etag_desincronizado(self):
        """D-01: una columna etag vacía (fila antigua) se repara sin 409."""
        tok = mkuser(self.port, "etagrepair")
        st, h, _ = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        etag = h.get("ETag")
        con = server.db()
        user_id = con.execute(
            "SELECT id FROM users WHERE email = ?", ("etagrepair@t.local",)
        ).fetchone()[0]
        con.execute("UPDATE user_data SET etag = '' WHERE user_id = ?", (user_id,))
        con.commit()
        con.close()
        st, h2, _ = call(self.port, "/api/data", "PUT", VALID_DATA,
                         token=tok, if_match=etag)
        self.assertEqual(st, 200)
        self.assertTrue(h2.get("ETag"))
        con = server.db()
        stored = con.execute(
            "SELECT etag FROM user_data WHERE user_id = ?", (user_id,)
        ).fetchone()["etag"]
        con.close()
        self.assertTrue(stored)

    def test_rate_limit_concurrente(self):
        """A-03: el contador del rate-limit no pierde incrementos."""
        ip = "198.51.100.77"
        ratelimit.rate_reset(ip)
        limit = 5
        n = 40
        old = ratelimit.RATE_MAX
        ratelimit.RATE_MAX = limit
        barrier = threading.Barrier(n)
        allowed = []
        lock = threading.Lock()

        def attempt():
            barrier.wait()
            ok = not ratelimit.rate_limited(ip)
            with lock:
                allowed.append(ok)

        try:
            threads = [threading.Thread(target=attempt) for _ in range(n)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            ratelimit.RATE_MAX = old
            ratelimit.rate_reset(ip)
        self.assertEqual(sum(allowed), limit, allowed)

    def test_migracion_sessions_hash_invalida(self):
        """S-06: una BD con tokens en claro migra a hashes e invalida sesiones."""
        import schema
        path = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        try:
            con = sqlite3.connect(path)
            con.executescript(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL,"
                " email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
                " created_at INTEGER NOT NULL);"
                "CREATE TABLE sessions (token TEXT PRIMARY KEY,"
                " user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,"
                " created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,"
                " last_seen INTEGER NOT NULL DEFAULT 0);"
                "INSERT INTO users VALUES (1,'u','u@t.local','x',1);"
                "INSERT INTO sessions VALUES ('token-en-claro',1,1,9999999999,1);")
            con.commit()
            con.close()
            with unittest.mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
            con = sqlite3.connect(path)
            cols = [r[1] for r in con.execute("PRAGMA table_info(sessions)")]
            count = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            con.close()
            self.assertIn("token_hash", cols)
            self.assertNotIn("token", cols)
            self.assertEqual(count, 0)  # las sesiones antiguas quedan invalidadas
        finally:
            remove_db(path)

    def test_consentimiento_anterior_se_vuelve_a_preguntar(self):
        """S-17: lo aceptado con el texto antiguo no vale; un «no», sí."""
        toks = {t: mkuser(self.port, "aviso-" + t) for t in ("si", "no", "nuevo")}
        good = {"events": [{"event": "vista_diario", "props": {}}]}
        for tag, tok in toks.items():
            st, _, _ = call(self.port, "/api/telemetry-consent", "PUT",
                            {"enabled": tag != "no"}, token=tok)
            self.assertEqual(st, 200)
            if tag != "no":
                st, _, _ = call(self.port, "/api/telemetry", "POST", good, token=tok)
                self.assertEqual(st, 200)
        con = server.db()
        uid = {t: con.execute("SELECT id FROM users WHERE email = ?",
                              ("aviso-%s@t.local" % t,)).fetchone()[0] for t in toks}
        con.execute("UPDATE telemetry_consent SET notice = 0 WHERE user_id IN (?,?)",
                    (uid["si"], uid["no"]))  # como lo dejó la 2.9.1
        con.commit()
        count = lambda t: con.execute(  # noqa: E731
            "SELECT COUNT(*) FROM telemetry_events WHERE user_id = ?",
            (uid[t],)).fetchone()[0]
        state = lambda t: call(self.port, "/api/telemetry-consent",  # noqa: E731
                               token=toks[t])[2]
        server.init_db()
        self.assertEqual(state("si"), {"enabled": False, "asked": False})
        self.assertEqual(state("no"), {"enabled": False, "asked": True})
        self.assertEqual(state("nuevo"), {"enabled": True, "asked": True})
        self.assertEqual((count("si"), count("nuevo")), (0, 1))
        st, _, _ = call(self.port, "/api/telemetry", "POST", good, token=toks["si"])
        self.assertEqual(st, 403)
        # Responde de nuevo: vale y sobrevive a los reinicios.
        call(self.port, "/api/telemetry-consent", "PUT", {"enabled": True},
             token=toks["si"])
        server.init_db()
        self.assertEqual(state("si"), {"enabled": True, "asked": True})
        con.close()
        for tok in toks.values():  # no deja filas a las demás pruebas
            st, _, _ = call(self.port, "/api/account", "DELETE",
                            {"current": "secreta123"}, token=tok)
            self.assertEqual(st, 200)

    def test_migracion_consentimiento_de_la_2_9_1(self):
        """S-17: la tabla real de la 2.9.1, sin columna `notice`."""
        import schema
        path = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        try:
            with unittest.mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                con = sqlite3.connect(path)
                con.executescript(
                    "INSERT INTO users (id,name,email,password_hash,created_at)"
                    " VALUES (1,'u','u@t.local','x',1),(2,'v','v@t.local','x',1);"
                    "DROP TABLE telemetry_consent;"
                    "CREATE TABLE telemetry_consent (user_id INTEGER PRIMARY KEY,"
                    " enabled INTEGER NOT NULL DEFAULT 0,"
                    " asked INTEGER NOT NULL DEFAULT 0);"
                    "INSERT INTO telemetry_consent VALUES (1,1,1),(2,0,1);")
                con.close()
                schema.init_db()
                schema.init_db()
            con = sqlite3.connect(path)
            rows = con.execute("SELECT user_id, enabled, asked FROM"
                               " telemetry_consent ORDER BY user_id").fetchall()
            con.close()
            self.assertEqual(rows, [(1, 0, 0), (2, 0, 1)])
        finally:
            remove_db(path)

    def test_migracion_indice_telemetry_ts(self):
        """R-03: el índice de ts se crea una vez y sobrevive a reinicios."""
        import schema
        path = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        try:
            with unittest.mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                schema.init_db()
            con = sqlite3.connect(path)
            row = con.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
                " AND name='idx_telemetry_ts'").fetchone()
            con.close()
            self.assertIsNotNone(row)
        finally:
            remove_db(path)

    def test_migracion_last_seen_repara_cero(self):
        """D-06: un arranque posterior repara last_seen=0 (migración cortada)."""
        import schema
        path = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        try:
            with unittest.mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                con = schema.db()
                con.execute("INSERT INTO users"
                            " (id,name,email,password_hash,created_at)"
                            " VALUES (1,'u','u@t.local','x',1000)")
                con.execute("INSERT INTO sessions"
                            " (token_hash,user_id,created_at,expires_at,last_seen)"
                            " VALUES ('hash',1,1000,2000,0)")
                con.commit()
                con.close()
                schema.init_db()  # segundo arranque: repara la fila a medias
                con = schema.db()
                got = con.execute(
                    "SELECT last_seen FROM sessions WHERE token_hash='hash'"
                ).fetchone()[0]
                con.close()
            self.assertEqual(got, 1000)
        finally:
            remove_db(path)

    def test_migracion_last_id_conserva_pendientes(self):
        """D-05: el cursor nuevo no se salta eventos posteriores al watermark."""
        import schema
        path = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        try:
            con = sqlite3.connect(path)
            con.executescript(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL,"
                " email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
                " created_at INTEGER NOT NULL);"
                "CREATE TABLE telemetry_events (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " ts INTEGER NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id),"
                " event TEXT NOT NULL, props TEXT NOT NULL DEFAULT '{}');"
                "CREATE TABLE telemetry_forward (id INTEGER PRIMARY KEY CHECK (id=1),"
                " watermark INTEGER NOT NULL DEFAULT 0, last_ok INTEGER NOT NULL DEFAULT 0,"
                " fails INTEGER NOT NULL DEFAULT 0, next_retry INTEGER NOT NULL DEFAULT 0,"
                " total_sends INTEGER NOT NULL DEFAULT 0,"
                " total_fails INTEGER NOT NULL DEFAULT 0);"
                "INSERT INTO users VALUES (1,'u','u@t.local','x',1);"
                "INSERT INTO telemetry_events (ts,user_id,event) VALUES"
                " (100,1,'e'),(200,1,'e'),(300,1,'e');"
                "INSERT INTO telemetry_forward (id,watermark) VALUES (1,200);")
            con.commit()
            con.close()
            with unittest.mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                # Simula la migración interrumpida: columna creada, UPDATE no.
                con2 = sqlite3.connect(path)
                con2.execute("UPDATE telemetry_forward SET last_id=0 WHERE id=1")
                con2.commit()
                con2.close()
                schema.init_db()
            con = sqlite3.connect(path)
            last_id = con.execute(
                "SELECT last_id FROM telemetry_forward WHERE id=1").fetchone()[0]
            con.close()
            # Enviado hasta ts<200 (id 1); los de ts>=200 siguen pendientes.
            self.assertEqual(last_id, 1)
        finally:
            remove_db(path)

    def test_sesion_amortizada(self):
        tok = mkuser(self.port, "amortiza")
        con = server.db()

        def last_seen():
            return con.execute("SELECT last_seen FROM sessions WHERE token_hash = ?",
                               (server.token_hash(tok),)).fetchone()[0]

        t0 = last_seen()
        time.sleep(1.1)
        st, _, _ = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 200)
        # Menos de 5 min: no se reescribe last_seen.
        self.assertEqual(last_seen(), t0)
        # Pasados 5 min, la siguiente petición sí lo actualiza y mantiene viva
        # la sesión (la comprobación de caducidad se hace en lectura).
        con.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                    (int(time.time()) - 400, server.token_hash(tok)))
        con.commit()
        st, _, _ = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 200)
        self.assertGreater(last_seen(), int(time.time()) - 10)
        con.close()

    def test_foreign_keys_activas(self):
        con = server.db()
        self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(server.sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen)"
                " VALUES ('huerfana', 999999, 0, 0, 0)")
        con.close()

    def test_tope_sesiones(self):
        mkuser(self.port, "tope")
        toks = []
        for _ in range(12):
            ratelimit._rate.clear()  # el rate-limit no es lo que se prueba aquí
            st, _, d = call(self.port, "/api/login", "POST",
                            {"email": "tope@t.local", "password": "secreta123"})
            toks.append(d["token"])
        st, _, got = call(self.port, "/api/sessions", token=toks[-1])
        self.assertLessEqual(len(got["sessions"]), 10)

    def test_cada_sesion_dice_su_navegador_y_su_sistema(self):
        """U-48: cuatro letras y una fecha no bastaban para saber cuál cerrar."""
        tok = mkuser(self.port, "aparatos")
        mozilla = "Mozilla/5.0 (%s) "
        webkit = mozilla + "AppleWebKit/605.1.15 (KHTML, like Gecko) "
        windows, mac = "Windows NT 10.0; Win64; x64", "Macintosh; Intel Mac OS X 10_15_7"
        cases = [
            (mozilla % (windows + "; rv:146.0") + "Gecko/20100101 Firefox/146.0", "Firefox · Windows"),
            (webkit % windows + "Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0", "Edge · Windows"),
            (webkit % mac + "Chrome/143.0.0.0 Safari/537.36", "Chrome · macOS"),
            (webkit % mac + "Chrome/143.0.0.0 Safari/537.36 OPR/127.0.0.0", "Opera · macOS"),
            (webkit % mac + "Version/26.2 Safari/605.1.15", "Safari · macOS"),
            (webkit % "iPhone; CPU iPhone OS 26_2 like Mac OS X" + "Version/26.2 Mobile/15E148 Safari/604.1", "Safari · iPhone"),
            (webkit % "iPad; CPU OS 18_7 like Mac OS X" + "CriOS/143.0 Mobile/15E148 Safari/604.1", "Chrome · iPad"),
            (webkit % "Linux; Android 16; K" + "SamsungBrowser/29.0 Chrome/136.0.0.0 Mobile Safari/537.36", "Samsung Internet · Android"),
            (webkit % "X11; CrOS x86_64 14541.0.0" + "Chrome/143.0.0.0 Safari/537.36", "Chrome · ChromeOS"),
            (mozilla % "X11; Linux x86_64; rv:146.0" + "Gecko/20100101 Firefox/146.0", "Firefox · Linux"),
            ("curl/8.7.1", ""),
        ]
        body = {"email": "aparatos@t.local", "password": "secreta123"}
        for agent, expected in cases:
            ratelimit._rate.clear()
            st, _, data = call(self.port, "/api/login", "POST", body, agent=agent)
            self.assertEqual(st, 200)
            _, _, got = call(self.port, "/api/sessions", token=data["token"])
            current = [s for s in got["sessions"] if s["current"]]
            self.assertEqual([s["device"] for s in current], [expected], agent)
        # Solo queda ese nombre: la cabecera entera distinguiría un equipo de otro.
        con = sqlite3.connect(server.DB_PATH)
        stored = {r[0] for r in con.execute("SELECT device FROM sessions")}
        con.close()
        self.assertFalse([d for d in stored if re.search(r"\d|Mozilla|/", d)], stored)

    def test_una_pagina_no_lee_ni_guarda_en_la_cuenta_de_otra(self):
        """D-131: la cookie es una para todas las pestañas. Al entrar en otra con otra
        cuenta, la primera guardaba su libro encima del de la segunda."""
        ana, luis = mkuser(self.port, "pagana"), mkuser(self.port, "pagluis")
        ids = [call(self.port, "/api/me", token=t)[2]["user"]["id"] for t in (ana, luis)]
        self.assertEqual(call(self.port, "/api/data", "PUT", VALID_DATA, token=luis, page=ids[1])[0], 200)
        # La página de Ana, con la cookie de Luis.
        other = dict(VALID_DATA, accounts=[dict(VALID_DATA["accounts"][0], name="De Ana")])
        self.assertEqual(call(self.port, "/api/data", "PUT", other, token=luis, page=ids[0])[0], 401)
        for path in ("/api/data", "/api/me", "/api/sessions", "/api/data/snapshots"):
            self.assertEqual(call(self.port, path, token=luis, page=ids[0])[0], 401, path)
        st, _, _ = call(self.port, "/api/account", "DELETE", {"current": "secreta123"}, token=luis, page=ids[0])
        self.assertEqual(st, 401)
        # Al salir, esa página no cierra la sesión de la otra.
        self.assertEqual(call(self.port, "/api/logout", "POST", token=luis, page=ids[0])[0], 200)
        st, _, got = call(self.port, "/api/data", token=luis, page=ids[1])
        self.assertEqual((st, got["data"]["accounts"][0]["name"]), (200, "Banco"))
        # Sin la cabecera (una página anterior a la 2.18.0, un script) todo sigue igual.
        self.assertEqual(call(self.port, "/api/me", token=luis)[0], 200)
        for wrong in ("", "x", "%d " % ids[1] + "1"):
            self.assertEqual(call(self.port, "/api/me", token=luis, page=wrong)[0], 401, repr(wrong))
        self.assertEqual(call(self.port, "/api/logout", "POST", token=luis, page=ids[1])[0], 200)
        self.assertEqual(call(self.port, "/api/me", token=luis)[0], 401)

    def test_la_demo_habla_el_idioma_del_visitante(self):
        """U-48: los nombres y las descripciones de la demo estaban solo en español."""
        def demo(body):
            ratelimit._rate.clear()
            st, _, data = call(self.port, "/api/demo", "POST", body)
            self.assertEqual(st, 200, body)
            got = call(self.port, "/api/data", token=data["token"])[2]["data"]
            return ({a["name"] for a in got["accounts"]},
                    {e["desc"] for e in got["entries"]} | {r["desc"] for r in got["recurring"]}, got)
        spanish = [demo(body) for body in (None, {}, ["en"], {"lang": "es"}, {"lang": "xx"},
                                              {"lang": ["en"]})]
        names, descs, _ = spanish[0]
        self.assertIn("Alquiler piso", descs)
        for other, _, _ in spanish:
            self.assertEqual(other, names)
        same = {"Netflix + Spotify"}  # marcas
        for lang in config.LANGS[1:]:
            table = static.lang_table(lang)
            got_names, got_descs, got = demo({"lang": lang})
            self.assertEqual(got_names, {table[n] for n in names}, lang)
            self.assertIn(table["Alquiler piso"], got_descs)
            source = {v: k for k, v in table.items() if isinstance(v, str)}
            self.assertFalse([d for d in got_descs - same if d not in source], lang)
            # Los tipos son del formato de los datos: no se traducen.
            self.assertLessEqual({a["type"] for a in got["accounts"]},
                                 {"Activo", "Pasivo", "Patrimonio", "Ingreso", "Gasto"})

    def test_el_manifiesto_sigue_el_idioma(self):
        """U-33: el navegador enseña su nombre y su descripción al instalar la app."""
        st, h, raw = get_raw(self.port, "/manifest.webmanifest")
        original = json.loads(raw.decode("utf-8"))
        self.assertEqual((st, original["lang"]), (200, "es"))
        for lang in config.LANGS[1:]:
            st, headers, raw = get_raw(self.port, "/manifest.webmanifest?lang=" + lang)
            data, table = json.loads(raw.decode("utf-8")), static.lang_table(lang)
            self.assertEqual((st, data["lang"], headers["Content-Type"]), (200, lang, h["Content-Type"]))
            self.assertEqual(data["name"], table[original["name"]])
            self.assertEqual(data["description"], table[original["description"]])
            self.assertEqual([s["label"] for s in data["screenshots"]],
                             [table[s["label"]] for s in original["screenshots"]])
            self.assertEqual(data["shortcuts"],
                             [dict(s, name=table[s["name"]]) for s in original["shortcuts"]])
            # Lo que identifica a la aplicación instalada no cambia con el idioma.
            for key in ("id", "start_url", "scope", "short_name", "icons"):
                self.assertEqual(data.get(key), original.get(key), key)
            self.assertNotEqual(headers["ETag"], h["ETag"])
        for query in ("?lang=es", "?lang=xx", "?lang=../en", "?lang=", "?x=1"):
            self.assertEqual(get_raw(self.port, "/manifest.webmanifest" + query)[2],
                             get_raw(self.port, "/manifest.webmanifest")[2], query)

    def test_demo_sin_registro(self):
        st, _, d1 = call(self.port, "/api/demo", "POST")
        self.assertEqual(st, 200)
        self.assertTrue(d1["user"]["email"].endswith("@demo.neverred.invalid"))
        self.assertIs(d1["user"]["demo"], True)
        st, _, got = call(self.port, "/api/data", token=d1["token"])
        self.assertGreater(len(got["data"]["entries"]), 20)
        # S-48: cada entrada es una cuenta nueva, y a la demo no se entra con
        # contraseña (ni a la compartida de antes ni a las nuevas).
        st, _, d2 = call(self.port, "/api/demo", "POST")
        self.assertEqual(st, 200)
        self.assertNotEqual(d2["user"]["id"], d1["user"]["id"])
        for email in ("demo@neverred.local", d1["user"]["email"]):
            st, _, _ = call(self.port, "/api/login", "POST",
                            {"email": email, "password": "DemoNeverRed2026"})
            self.assertEqual(st, 403)

    def test_remember_me(self):
        st, h, _ = call(self.port, "/api/register", "POST",
                        {"name": "rm", "email": "rm@t.local", "password": "secreta123",
                         "remember": False})
        self.assertEqual(st, 201)
        self.assertNotIn("Max-Age", h.get("Set-Cookie", ""))  # cookie de sesión
        st, h, _ = call(self.port, "/api/login", "POST",
                        {"email": "rm@t.local", "password": "secreta123"})
        self.assertEqual(st, 200)
        self.assertIn("Max-Age=2592000", h.get("Set-Cookie", ""))  # 30 días

    def test_el_navegador_sabe_si_se_recuerda(self):
        """S-61: sin saberlo, se quedaba siempre con el nombre, el correo y el libro."""
        mkuser(self.port, "recuerda")
        body = {"email": "recuerda@t.local", "password": "secreta123"}
        for extra, expected in (({}, True), ({"remember": True}, True), ({"remember": False}, False)):
            _, _, data = call(self.port, "/api/login", "POST", dict(body, **extra))
            _, _, me = call(self.port, "/api/me", token=data["token"])  # también al recargar
            self.assertEqual((data["user"]["remember"], me["user"]["remember"]), (expected,) * 2, extra)
        _, _, demo = call(self.port, "/api/demo", "POST")
        self.assertIs(demo["user"]["remember"], False)
        with unittest.mock.patch.object(config, "SESSION_DAYS", 1):  # sesiones de un día como mucho
            _, _, data = call(self.port, "/api/login", "POST", body)
            _, _, me = call(self.port, "/api/me", token=data["token"])
            self.assertEqual((data["user"]["remember"], me["user"]["remember"]), (False, False))

    def test_ping_y_poda(self):
        # El mapa de pestañas solo se usa con autoapagado; el test lo activa.
        with unittest.mock.patch.object(server, "QUIT_WHEN_IDLE", True):
            with server._tabs_lock:
                server._tabs.clear()
            st, _, body = call(self.port, "/api/ping", "POST", {"tab": "abc"})
            self.assertEqual((st, body["quit_when_idle"]), (200, True))
            st, _, _ = call(self.port, "/api/ping", "POST", {})
            self.assertEqual(st, 400)
            self.assertGreaterEqual(server.prune_tabs(), 1)
            self.assertEqual(server.prune_tabs(now=time.time() + 3600), 0)

    def test_pestana_callada_no_es_pestana_cerrada(self):
        """D-113: en segundo plano el navegador frena los latidos a uno por
        minuto o menos; antes el servidor se apagaba a los 20 s de silencio."""
        with unittest.mock.patch.object(server, "QUIT_WHEN_IDLE", True), \
                unittest.mock.patch.object(server, "_start_ts", 0):
            def ping(tab=None, **extra):
                if tab is None:  # otra carga, y es la única abierta
                    with server._tabs_lock:
                        server._tabs.clear()
                st, _, _ = call(self.port, "/api/ping", "POST", dict(extra, tab=tab or "x"))
                self.assertEqual(st, 200)
                return time.time()

            now = ping(hidden=True)
            self.assertFalse(server.idle_due(now + 1800, now + 1795), "oculta media hora")
            now = ping()
            self.assertFalse(server.idle_due(now + 90, now + 85), "bloqueada por un diálogo del navegador")
            self.assertTrue(server.idle_due(now + 180, now + 175), "el navegador se ha cerrado sin avisar")
            ping(hidden=True, closing=True)
            ping("abc", hidden=True)
            ping("abc", hidden=True, closing=True)
            now = ping("abc", hidden=True)  # se cruzó con la despedida
            self.assertFalse(server.idle_due(now + 10, now + 5), "puede ser una recarga")
            self.assertTrue(server.idle_due(now + 30, now + 25), "cerrada")
            now = ping()
            # El equipo ha estado suspendido ocho horas: la pestaña sigue ahí.
            self.assertFalse(server.idle_due(now + 8 * 3600, now + 5), "suspensión")
            self.assertFalse(server.idle_due(now + 8 * 3600 + 5, now + 8 * 3600))
            now = ping(hidden=True)
            self.assertTrue(server.idle_due(now + 3660, now + 3655), "sin noticias en una hora")

    def test_ping_sin_autopagado_no_acumula(self):
        # Sin autoapagado (Docker), los latidos no deben ocupar memoria.
        with unittest.mock.patch.object(server, "QUIT_WHEN_IDLE", False):
            with server._tabs_lock:
                server._tabs.clear()
            for i in range(5):
                _, _, body = call(self.port, "/api/ping", "POST", {"tab": "t%d" % i})
                # La página deja de enviarlos: nadie los lee (D-112).
                self.assertIs(body["quit_when_idle"], False)
            self.assertEqual(server.prune_tabs(), 0)

    def test_mapa_rate_acotado(self):
        ratelimit._rate.clear()
        try:
            with unittest.mock.patch.object(ratelimit, "RATE_MAX_KEYS", 2):
                self.assertFalse(ratelimit.rate_limited("ip-a"))
                self.assertFalse(ratelimit.rate_limited("ip-b"))
                # Tabla llena y la clave es nueva: se olvida la más antigua
                # (S-39); antes se rechazaba a todo cliente nuevo.
                self.assertFalse(ratelimit.rate_limited("ip-c"))
                self.assertEqual(len(ratelimit._rate), 2)
                self.assertNotIn("ip-a", ratelimit._rate)
                # Los fallos por cuenta no se expulsan.
                ratelimit._rate.clear()
                ratelimit.rate_limited(ratelimit.account_key("x@t.local"))
                ratelimit.rate_limited("ip-a")
                ratelimit.rate_limited("ip-b")
                self.assertIn(ratelimit.account_key("x@t.local"), ratelimit._rate)
                self.assertEqual(len(ratelimit._rate), 2)
        finally:
            ratelimit._rate.clear()
            ratelimit.rate_reset("ip-a")

    def test_tabla_de_rutas_completa(self):
        """Cada ruta de la tabla apunta a un manejador que existe."""
        names = list(server.Handler.ROUTES.values()) + [
            name for _, _, name in server.Handler.PATTERN_ROUTES]
        for name in names:
            self.assertTrue(callable(getattr(server.Handler, name, None)), name)
        for method, _ in server.Handler.ROUTES:
            self.assertIn(method, ("GET", "POST", "PUT", "DELETE"))

    def test_logout(self):
        tok = mkuser(self.port, "salir")
        st, _, _ = call(self.port, "/api/logout", "POST", token=tok)
        self.assertEqual(st, 200)
        st, _, _ = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 401)

    def test_cookie_httponly(self):
        st, headers, _ = call(self.port, "/api/register", "POST",
                              {"name": "ck", "email": "ck@t.local", "password": "secreta123"})
        self.assertEqual(st, 201)
        set_cookie = headers.get("Set-Cookie", "")
        self.assertIn("nr_session=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Lax", set_cookie)
        cookie = set_cookie.split(";")[0]
        st, _, me = call(self.port, "/api/me", cookie=cookie)  # sin Bearer
        self.assertEqual(st, 200)
        self.assertEqual(me["user"]["email"], "ck@t.local")
        st, _, _ = call(self.port, "/api/logout", "POST", cookie=cookie)
        self.assertEqual(st, 200)
        st, _, _ = call(self.port, "/api/me", cookie=cookie)
        self.assertEqual(st, 401)

    def test_sesiones_guardan_solo_hash(self):
        """S-06: el token en claro no queda en la BD y la sesión sigue viva."""
        tok = mkuser(self.port, "hashonly")
        con = server.db()
        row = con.execute("SELECT token_hash FROM sessions WHERE token_hash = ?",
                          (server.token_hash(tok),)).fetchone()
        plain = con.execute("SELECT COUNT(*) FROM sessions WHERE token_hash = ?",
                            (tok,)).fetchone()[0]
        con.close()
        self.assertIsNotNone(row)
        self.assertEqual(plain, 0)
        st, _, me = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(me["user"]["email"], "hashonly@t.local")

    def test_reset_password(self):
        links = []
        orig = mail._send_reset_email
        mail._send_reset_email = lambda to, link: links.append((to, link))
        try:
            # No filtra si el correo existe
            st, _, _ = call(self.port, "/api/reset-request", "POST",
                            {"email": "nadie@t.local"})
            self.assertEqual(st, 200)
            self.assertEqual(links, [])
            st, _, _ = call(self.port, "/api/reset-request", "POST",
                            {"email": "rst@t.local"})
            # usuario aún no existe: tampoco hay enlace
            self.assertEqual(st, 200)
            tok = mkuser(self.port, "rst")
            st, _, _ = call(self.port, "/api/reset-request", "POST",
                            {"email": "rst@t.local"})
            self.assertEqual(st, 200)
            for _ in range(100):  # el correo sale en otro hilo
                if links:
                    break
                time.sleep(0.02)
            self.assertEqual(len(links), 1)
            # Tras `#`: el token no viaja al servidor al abrir el enlace (S-26).
            token = links[0][1].split("/#reset=")[1]
            st, _, _ = call(self.port, "/api/reset-confirm", "POST",
                            {"token": token, "new": "corta"})
            self.assertEqual(st, 400)
            st, _, _ = call(self.port, "/api/reset-confirm", "POST",
                            {"token": "invalido", "new": "nueva00000"})
            self.assertEqual(st, 400)
            st, _, _ = call(self.port, "/api/reset-confirm", "POST",
                            {"token": token, "new": "nueva00000"})
            self.assertEqual(st, 200)
            # el enlace es de un solo uso y la sesión anterior murió
            st, _, _ = call(self.port, "/api/me", token=tok)
            self.assertEqual(st, 401)
            st, _, _ = call(self.port, "/api/reset-confirm", "POST",
                            {"token": token, "new": "otra00000"})
            self.assertEqual(st, 400)
            st, _, _ = call(self.port, "/api/login", "POST",
                            {"email": "rst@t.local", "password": "nueva00000"})
            self.assertEqual(st, 200)
        finally:
            mail._send_reset_email = orig

    def test_telemetria_optin_y_allowlist(self):
        tok = mkuser(self.port, "tm")
        st, _, d = call(self.port, "/api/telemetry-consent", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(d["enabled"], False)
        self.assertEqual(d["asked"], False)
        good = {"events": [{"event": "vista_diario"},
                           {"event": "asiento_creado", "props": {"n_lineas": 4}}]}
        st, _, _ = call(self.port, "/api/telemetry", "POST", good, token=tok)
        self.assertEqual(st, 403)  # sin opt-in no se guarda nada
        st, _, d = call(self.port, "/api/telemetry-consent", "PUT",
                        {"enabled": True}, token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(d["enabled"], True)
        st, _, d = call(self.port, "/api/telemetry-consent", token=tok)
        self.assertEqual(d["asked"], True)
        st, _, d = call(self.port, "/api/telemetry", "POST", good, token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(d["received"], 2)
        # allowlist: evento desconocido, prop desconocida y prop con texto
        for bad in ({"events": [{"event": "importe_euros"}]},
                    {"events": [{"event": "vista_diario", "props": {"x": 1}}]},
                    {"events": [{"event": "asiento_creado",
                                 "props": {"n_lineas": "muchas"}}]},
                    {"events": [{"event": "vista_diario"}] * 101}):
            st, _, _ = call(self.port, "/api/telemetry", "POST", bad, token=tok)
            self.assertEqual(st, 400)
        st, _, d = call(self.port, "/api/telemetry-summary", token=tok)
        self.assertEqual(st, 200)
        got = {r["event"]: r["count"] for r in d["summary"]}
        self.assertEqual(got, {"vista_diario": 1, "asiento_creado": 1})
        # revocar borra lo acumulado
        st, _, d = call(self.port, "/api/telemetry-consent", "PUT",
                        {"enabled": False}, token=tok)
        self.assertEqual(st, 200)
        st, _, d = call(self.port, "/api/telemetry-summary", token=tok)
        self.assertEqual(d["summary"], [])
        # y borrar la cuenta no deja restos
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)
        import sqlite3
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        n = con.execute("SELECT COUNT(*) FROM telemetry_events").fetchone()[0]
        m = con.execute("SELECT COUNT(*) FROM telemetry_consent").fetchone()[0]
        con.close()
        self.assertEqual((n, m), (0, 0))


    def test_telemetria_con_tope_por_cuenta_y_por_ip(self):
        """S-54: cualquier cuenta podía llenar la tabla a 100 eventos por petición."""
        import ratelimit
        import routes_telemetry as rt
        toks = [mkuser(self.port, "tope%d" % i) for i in range(2)]
        for tok in toks:
            call(self.port, "/api/telemetry-consent", "PUT", {"enabled": True}, token=tok)
            self.addCleanup(call, self.port, "/api/account", "DELETE", {"current": "secreta123"}, tok)
        send = {"events": [{"event": "vista_diario"}] * 100}
        self.addCleanup(ratelimit._rate.clear)
        with unittest.mock.patch.object(rt, "EVENTS_PER_DAY", 250):
            got = [call(self.port, "/api/telemetry", "POST", send, token=toks[0])[0] for _ in range(4)]
            self.assertEqual(got, [200, 200, 429, 429])
            self.assertEqual(call(self.port, "/api/telemetry", "POST", send, token=toks[1])[0], 200,
                             "el tope de una cuenta no afecta a otra")
        ratelimit._rate.clear()
        with unittest.mock.patch.object(rt, "BATCHES_PER_IP", 2):
            got = [call(self.port, "/api/telemetry", "POST", send, token=tok)[0] for tok in toks * 2]
        self.assertEqual(got, [200, 200, 429, 429])

    def test_envio_a_mano_con_pausa_y_sin_la_demo(self):
        """S-54: cualquiera, también una demo, forzaba envíos al receptor sin parar."""
        import ratelimit
        import routes_telemetry as rt
        ratelimit._rate.clear()
        self.addCleanup(ratelimit._rate.clear)
        toks = [mkuser(self.port, "envio%d" % i) for i in range(2)]
        demo = call(self.port, "/api/demo", "POST")[2]["token"]
        forced = []
        with unittest.mock.patch.object(rt, "forward_once", lambda force: forced.append(force) or {"sent": True}):
            self.assertEqual(call(self.port, "/api/telemetry-forward", "POST", token=demo)[0], 403)
            got = [call(self.port, "/api/telemetry-forward", "POST", token=tok)[0] for tok in toks]
        self.assertEqual((got, forced), ([200, 429], [True]))

    def test_telemetria_213_hitos_y_eventos_del_servidor(self):
        import telemetry
        tok = mkuser(self.port, "t213")
        call(self.port, "/api/telemetry-consent", "PUT", {"enabled": True}, token=tok)
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        # El navegador no puede enviar lo que solo sabe el servidor.
        for name in ("modo_docker", "so_linux", "libro_mas_1000", "cuenta_activa_dia"):
            st, _, _ = call(self.port, "/api/telemetry", "POST",
                            {"events": [{"event": name}]}, token=tok)
            self.assertEqual(st, 400, name)
        batch = {"events": [{"event": "app_opened"}, {"event": "hito_primer_asiento"},
                            {"event": "pwa_instalada"}, {"event": "pwa_instalada"}]}
        reads = []
        real = telemetry.book_event
        with unittest.mock.patch.object(telemetry, "book_event", lambda d: reads.append(1) or real(d)):
            for _ in range(2):  # dos aperturas el mismo día
                st, _, _ = call(self.port, "/api/telemetry", "POST", batch, token=tok)
                self.assertEqual(st, 200)
        self.assertEqual(len(reads), 1, "el libro se lee una vez al día (D-114)")
        con = server.db()
        uid = con.execute("SELECT id FROM users WHERE email = 't213@t.local'").fetchone()[0]
        got = dict(con.execute("SELECT event, COUNT(*) FROM telemetry_events WHERE user_id = ?"
                               " GROUP BY event", (uid,)).fetchall())
        con.close()
        expected = {"app_opened": 2, "hito_primer_asiento": 1, "pwa_instalada": 1,
                    telemetry.install_mode(): 1, "cuenta_activa_dia": 1, "libro_hasta_100": 1}
        if telemetry.os_event():
            expected[telemetry.os_event()] = 1
        self.assertEqual(got, expected)
        # Revocar borra también los hitos: sin consentimiento no queda nada.
        call(self.port, "/api/telemetry-consent", "PUT", {"enabled": False}, token=tok)
        con = server.db()
        n = con.execute("SELECT COUNT(*) FROM telemetry_milestones WHERE user_id = ?",
                        (uid,)).fetchone()[0]
        con.close()
        self.assertEqual(n, 0)
        st, _, _ = call(self.port, "/api/account", "DELETE",
                        {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)

    def test_estaticos_gzip_etag_304(self):
        app_js = os.path.join(server.BASE_DIR, "app.js")
        with open(app_js, "rb") as f:
            raw = f.read()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("GET", "/app.js", headers={"Accept-Encoding": "gzip"})
            r = c.getresponse()
            body = r.read()
            self.assertEqual(r.status, 200)
            self.assertEqual(r.version, 11)
            self.assertFalse(r.will_close)
            self.assertEqual(r.getheader("Content-Encoding"), "gzip")
            self.assertIn("Accept-Encoding", r.getheader("Vary") or "")
            self.assertEqual(r.getheader("Cache-Control"), "no-cache")
            self.assertEqual(gzip.decompress(body), raw)
            etag = r.getheader("ETag")
            lm = r.getheader("Last-Modified")
            self.assertTrue(etag and lm)

            # If-None-Match: 304 sin cuerpo, reutilizando la conexión.
            c.request("GET", "/app.js", headers={"If-None-Match": etag})
            r = c.getresponse()
            self.assertEqual(r.status, 304)
            self.assertEqual(r.read(), b"")
            self.assertEqual(r.getheader("ETag"), etag)
            self.assertFalse(r.will_close)

            # If-Modified-Since como alternativa.
            c.request("GET", "/app.js", headers={"If-Modified-Since": lm})
            r = c.getresponse()
            self.assertEqual(r.status, 304)
            self.assertEqual(r.read(), b"")

            # q=0 no debe comprimir.
            c.request("GET", "/app.js", headers={"Accept-Encoding": "gzip;q=0"})
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertIsNone(r.getheader("Content-Encoding"))
            self.assertEqual(r.read(), raw)
        finally:
            c.close()

    def test_head_http11_y_mime(self):
        styles = os.path.join(server.BASE_DIR, "styles.css")
        with open(styles, "rb") as f:
            raw = f.read()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("HEAD", "/api/health")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), b"")
            cl = int(r.getheader("Content-Length") or 0)
            self.assertGreater(cl, 0)

            c.request("HEAD", "/styles.css")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), b"")
            self.assertEqual(int(r.getheader("Content-Length") or 0), len(raw))

            c.request("HEAD", "/no-existe.js")
            r = c.getresponse()
            self.assertEqual(r.status, 404)
            self.assertEqual(r.read(), b"")

            c.request("HEAD", "/app.js")
            r = c.getresponse()
            r.read()
            etag = r.getheader("ETag")
            self.assertTrue(etag)
            c.request("HEAD", "/app.js", headers={"If-None-Match": etag})
            r = c.getresponse()
            self.assertEqual(r.status, 304)
            self.assertEqual(r.read(), b"")
        finally:
            c.close()
        self.assertEqual(server.Handler.protocol_version, "HTTP/1.1")
        self.assertEqual(server.Handler.timeout, 15)
        self.assertTrue(server.Server.daemon_threads)
        for ext, ctype in ((".jpg", "image/jpeg"), (".jpeg", "image/jpeg"),
                           (".webp", "image/webp"), (".woff2", "font/woff2")):
            self.assertEqual(server.MIME[ext], ctype)

    def test_metricas_latencia(self):
        seen = []
        with unittest.mock.patch.object(server, "METRICS", True), \
                unittest.mock.patch.object(
                    server, "log_metric",
                    side_effect=lambda *args: seen.append(args)):
            st, _, _ = call(self.port, "/api/health")
            self.assertEqual(st, 200)
            time.sleep(0.05)
        self.assertTrue(any(a[0] == "GET" and a[1] == "/api/health" and a[2] == 200
                            and a[3] >= 0 for a in seen), seen)

    def test_keep_alive_no_filtra_cookie_ni_etag(self):
        mkuser(self.port, "keep")
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request("POST", "/api/login",
                      json.dumps({"email": "keep@t.local", "password": "secreta123"}),
                      {"Content-Type": "application/json"})
            r = c.getresponse()
            data = json.loads(r.read())
            tok = data["token"]
            self.assertTrue(r.getheader("Set-Cookie"))
            self.assertFalse(r.will_close)

            # La cookie de login no debe repetirse en la siguiente respuesta.
            c.request("GET", "/api/health")
            r = c.getresponse()
            r.read()
            self.assertIsNone(r.getheader("Set-Cookie"))

            # El ETag del PUT tampoco debe filtrarse.
            c.request("PUT", "/api/data", json.dumps(VALID_DATA),
                      {"Content-Type": "application/json",
                       "Authorization": "Bearer " + tok})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 200)
            self.assertTrue(r.getheader("ETag"))

            c.request("GET", "/api/health")
            r = c.getresponse()
            r.read()
            self.assertIsNone(r.getheader("ETag"))
            self.assertIsNone(r.getheader("Set-Cookie"))
        finally:
            c.close()


    def test_http11_matriz_codigos(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            # 401 sin cuerpo de petición
            c.request("GET", "/api/data")
            r = c.getresponse()
            self.assertEqual(r.status, 401)
            self.assertGreater(int(r.getheader("Content-Length") or 0), 0)
            self.assertIn("error", json.loads(r.read()))
            self.assertFalse(r.will_close)

            # 404 de API y de estático
            c.request("GET", "/api/no-existe")
            r = c.getresponse()
            self.assertEqual(r.status, 404)
            self.assertGreater(int(r.getheader("Content-Length") or 0), 0)
            r.read()

            # 204 de preflight: sin cuerpo ni Content-Length.
            c.request("OPTIONS", "/api/data", headers={
                "Origin": "http://127.0.0.1:%d" % self.port,
                "Access-Control-Request-Method": "PUT",
            })
            r = c.getresponse()
            self.assertEqual(r.status, 204)
            self.assertIsNone(r.getheader("Content-Length"))
            self.assertEqual(r.read(), b"")
            self.assertFalse(r.will_close)

            # 200 y reutilización
            c.request("GET", "/api/health")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            r.read()

            # 409 con ETag
            tok = mkuser(self.port, "matriz")
            c.request("PUT", "/api/data", json.dumps(VALID_DATA),
                      {"Content-Type": "application/json",
                       "Authorization": "Bearer " + tok})
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            r.read()
            self.assertTrue(r.getheader("ETag"))
            c.request("PUT", "/api/data", json.dumps(VALID_DATA),
                      {"Content-Type": "application/json",
                       "Authorization": "Bearer " + tok,
                       "If-Match": '"no-coincide"'})
            r = c.getresponse()
            self.assertEqual(r.status, 409)
            self.assertGreater(int(r.getheader("Content-Length") or 0), 0)
            self.assertTrue(r.getheader("ETag"))
            self.assertIn("error", json.loads(r.read()))
            self.assertFalse(r.will_close)

            # 429 con cuerpo: se drena para no romper la conexión.
            ratelimit._rate["entrar:127.0.0.1"] = [ratelimit.RATE_MAX, int(time.time()) + 600]
            c.request("POST", "/api/login",
                      json.dumps({"email": "nadie@t.local", "password": "secreta123"}),
                      {"Content-Type": "application/json"})
            r = c.getresponse()
            self.assertEqual(r.status, 429)
            self.assertGreater(int(r.getheader("Content-Length") or 0), 0)
            self.assertIn("error", json.loads(r.read()))
            self.assertFalse(r.will_close)

            c.request("GET", "/api/health")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            r.read()
        finally:
            c.close()


    def _raw(self, data):
        """Manda bytes tal cual y devuelve el código de cada respuesta."""
        out = b""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(data)
            s.shutdown(socket.SHUT_WR)
            try:
                for chunk in iter(lambda: s.recv(65536), b""):
                    out += chunk
            except ConnectionResetError:
                pass  # cierre con datos sin leer: vale lo recibido
        return [int(c) for c in re.findall(rb"HTTP/1\.1 (\d{3}) ", out)]

    def test_el_cuerpo_nunca_pasa_por_otra_peticion(self):
        """S-52: en keep-alive, un cuerpo sin leer se interpretaba como la
        siguiente petición (OPTIONS). Cada caso lleva una petición en el cuerpo
        y otra de verdad detrás: tiene que haber dos respuestas, no tres."""
        tok = mkuser(self.port, "cuerpo")
        inner = b"GET /api/sessions HTTP/1.1\r\nHost: x\r\n\r\n"
        after = b"GET /api/health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
        auth = "Authorization: Bearer %s\r\n" % tok
        for line, extra, expected in (
                ("OPTIONS /api/data", "", 204),
                ("GET /icon.svg", "", 200),
                ("GET /icon.svg", "If-None-Match: *\r\n", 304),
                ("HEAD /", "", 200),
                ("GET /api/health", "", 200),
                ("GET /api/data", auth, 200),
                ("GET /no-existe", "", 404),
                ("POST /api/no-existe", "", 404),
                ("POST /api/logout", "", 200),
                ("POST /api/login", "Sec-Fetch-Site: cross-site\r\n", 403)):
            with self.subTest(line=line, extra=extra[:20]):
                head = "%s HTTP/1.1\r\nHost: x\r\n%sContent-Length: %d\r\n\r\n" % (
                    line, extra, len(inner))
                self.assertEqual(self._raw(head.encode() + inner + after), [expected, 200])

    def test_longitud_ambigua_se_rechaza_y_se_cierra(self):
        """S-52: si no está claro dónde acaba la petición, se responde un error
        y no se reutiliza la conexión: lo que venga detrás no se atiende."""
        after = b"GET /api/health HTTP/1.1\r\nHost: x\r\n\r\n"
        n = len(after)
        for name, headers, expected in (
                ("negativa", "Content-Length: -5", 400),
                ("con signo", "Content-Length: +%d" % n, 400),
                ("con guion bajo", "Content-Length: %d_%d" % (n // 10, n % 10), 400),
                ("vacía", "Content-Length:", 400),
                ("lista", "Content-Length: 0, %d" % n, 400),
                ("enorme", "Content-Length: " + "9" * 5000, 400),
                ("dos distintas", "Content-Length: 0\r\nContent-Length: %d" % n, 400),
                ("dos iguales", "Content-Length: %d\r\nContent-Length: %d" % (n, n), 400),
                ("partida en dos líneas", "Content-Length: 0\r\n %d" % n, 400),
                # La stdlib ignora todas las cabeceras que siguen a una mal formada.
                ("espacio antes de los dos puntos", "Content-Length : %d" % n, 400),
                ("tras una línea sin dos puntos", "basura\r\nContent-Length: %d" % n, 400),
                # También toma un CR suelto por fin de línea; un proxy, no.
                ("tras un CR suelto", "X: a\rContent-Length: %d" % n, 400),
                ("tras un CR doble", "X: a\r\r\nContent-Length: %d" % n, 400),
                ("chunked", "Transfer-Encoding: chunked", 411),
                ("chunked y longitud",
                 "Transfer-Encoding: chunked\r\nContent-Length: %d" % n, 411)):
            for verb in ("POST /api/login", "OPTIONS /api/data"):
                with self.subTest(name, verb=verb):
                    head = "%s HTTP/1.1\r\nHost: x\r\n%s\r\n\r\n" % (verb, headers)
                    self.assertEqual(self._raw(head.encode() + after), [expected])

    def test_multipart_no_se_confunde_con_cabeceras_rotas(self):
        """El analizador de la stdlib anota «defectos» también en un multipart
        correcto (busca las partes en las cabeceras): no es un error de formato."""
        head = (b"POST /api/login HTTP/1.1\r\nHost: x\r\nConnection: close\r\n"
                b"Content-Type: multipart/form-data; boundary=b\r\nContent-Length: 2\r\n\r\n{}")
        with unittest.mock.patch.object(server.Handler, "_send_json", autospec=True,
                                        side_effect=server.Handler._send_json) as send:
            self.assertEqual(self._raw(head), [400])
        self.assertEqual(send.call_args[0][2], {"error": "Cuerpo JSON inválido."})

    def test_cuerpo_a_medias_cierra_la_conexion(self):
        """S-52: quien anuncia más de lo que manda recibe una sola respuesta y
        la conexión se cierra; antes seguía abierta y salía un 500 de más."""
        with unittest.mock.patch.object(server.Handler, "timeout", 0.5), \
                socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(b"POST /api/login HTTP/1.1\r\nHost: x\r\nContent-Length: 50\r\n\r\n{")
            out = b"".join(iter(lambda: s.recv(65536), b""))
        self.assertEqual(re.findall(rb"HTTP/1\.1 (\d{3}) ", out), [b"400"])
        self.assertIn(b"Connection: close", out)

    def test_formato_centimos_interno_y_decimal_api(self):
        """D-11b: el blob guarda céntimos; la API sigue devolviendo decimales."""
        tok = mkuser(self.port, "centimos")
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        st, _, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(got["data"]["entries"][0]["lines"][0]["debit"], 100)
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        row = con.execute(
            "SELECT data FROM user_data WHERE user_id ="
            " (SELECT id FROM users WHERE email = ?)", ("centimos@t.local",)
        ).fetchone()
        con.close()
        blob = json.loads(row[0])
        self.assertEqual(blob["schema_version"], 2)
        self.assertEqual(blob["entries"][0]["lines"][0]["debit"], 10000)
        self.assertNotIsInstance(blob["entries"][0]["lines"][0]["debit"], float)

    def test_rechaza_subcentimos(self):
        """D-11b: más de dos decimales se rechazan, no se redondean."""
        tok = mkuser(self.port, "subcent")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["entries"][0]["lines"][0]["debit"] = 1.005
        st, _, body = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        self.assertIn("decimales", body["error"])
        bad = json.loads(json.dumps(VALID_DATA))
        bad["budgets"] = {"a1": 10.001}
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)

    def test_rechaza_ids_duplicados_d12(self):
        """D-12: IDs duplicados de asientos y plantillas se rechazan."""
        tok = mkuser(self.port, "dups12")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["entries"].append(json.loads(json.dumps(bad["entries"][0])))
        st, _, body = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        self.assertIn("duplicado", body["error"])
        rec = {"id": "r1", "desc": "Alquiler", "day": 5,
               "lines": [{"accountId": "a1", "debit": 10, "credit": 0},
                         {"accountId": "a1", "debit": 0, "credit": 10}]}
        bad = json.loads(json.dumps(VALID_DATA))
        bad["recurring"] = [rec, json.loads(json.dumps(rec))]
        st, _, body = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        self.assertIn("duplicado", body["error"])

    def test_rechaza_version_o_unidad_no_soportada(self):
        """RC-43: no se aceptan versiones de formato superiores."""
        tok = mkuser(self.port, "version")
        bad = json.loads(json.dumps(VALID_DATA))
        bad["schema_version"] = 3
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        bad = json.loads(json.dumps(VALID_DATA))
        bad["amount_unit"] = "cents"
        st, _, _ = call(self.port, "/api/data", "PUT", bad, token=tok)
        self.assertEqual(st, 400)
        ok = json.loads(json.dumps(VALID_DATA))
        ok["schema_version"] = 2
        ok["amount_unit"] = "decimal"
        st, _, _ = call(self.port, "/api/data", "PUT", ok, token=tok)
        self.assertEqual(st, 200)

    def test_api_diagnose_requiere_sesion(self):
        st, _, _ = call(self.port, "/api/diagnose")
        self.assertEqual(st, 401)

    def test_api_diagnose_datos_limpios(self):
        tok = mkuser(self.port, "diagok")
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok)
        self.assertEqual(st, 200)
        st, _, rep = call(self.port, "/api/diagnose", token=tok)
        self.assertEqual(st, 200)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["schema_version"], 2)
        self.assertEqual(rep["duplicate_ids"], [])

    def test_api_diagnose_detecta_y_no_muta(self):
        """D-11a: el diagnóstico lista problemas y no modifica la BD."""
        tok = mkuser(self.port, "diagdup")
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        uid = con.execute("SELECT id FROM users WHERE email = ?",
                          ("diagdup@t.local",)).fetchone()[0]
        legacy = {
            "accounts": [{"id": "a1", "code": "572", "name": "Banco",
                          "type": "Activo"}],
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
        raw = json.dumps(legacy)
        con.execute(
            "UPDATE user_data SET data=?, updated_at=?, etag=? WHERE user_id=?",
            (raw, int(time.time()), "x", uid))
        con.commit()
        con.close()
        st, _, rep = call(self.port, "/api/diagnose", token=tok)
        self.assertEqual(st, 200)
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["duplicate_ids"]), 1)
        self.assertEqual(rep["duplicate_ids"][0]["kind"], "entry")
        self.assertEqual(len(rep["subcent_amounts"]), 2)
        self.assertEqual(len(rep["unbalanced_entries"]), 1)
        # Sin mutaciones: el diagnóstico es de solo lectura.
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        after = con.execute("SELECT data, etag FROM user_data WHERE user_id = ?",
                            (uid,)).fetchone()
        con.close()
        self.assertEqual(after[0], raw)
        self.assertEqual(after[1], "x")

    def test_datos_legados_siguen_leyendose(self):
        """RC-43: una fila v1 se sirve igual y su ETag sigue siendo válido."""
        tok = mkuser(self.port, "legado")
        con = sqlite3.connect(os.environ["NEVERRED_DB"])
        uid = con.execute("SELECT id FROM users WHERE email = ?",
                          ("legado@t.local",)).fetchone()[0]
        legacy = dict(VALID_DATA)
        raw = json.dumps(legacy, sort_keys=True)
        etag = hashlib.sha256(raw.encode()).hexdigest()[:32]
        con.execute(
            "UPDATE user_data SET data=?, updated_at=?, etag=? WHERE user_id=?",
            (raw, int(time.time()), etag, uid))
        con.commit()
        con.close()
        st, headers, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(headers.get("ETag"), etag)
        self.assertEqual(got["data"]["entries"][0]["lines"][0]["debit"], 100)
        st, _, _ = call(self.port, "/api/data", "PUT", VALID_DATA, token=tok,
                        if_match=etag)
        self.assertEqual(st, 200)
        st, _, got = call(self.port, "/api/data", token=tok)
        self.assertEqual(got["data"]["entries"][0]["lines"][0]["debit"], 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
