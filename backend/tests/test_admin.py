"""Administradores (N-21, N-22): quién lo es, la lista de cuentas y lo que pueden hacer con ellas.

Servidor local y BD temporal; los correos se capturan.
"""
import http.client
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
os.environ["NEVERRED_FAST_HASH"] = "1"
# Clave de secretbox fija: sin ella crearía secret.key en la carpeta temporal.
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-prueba-" + "x" * 24

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts  # noqa: E402
import config  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402
import routes_admin  # noqa: E402
import schema  # noqa: E402
import server  # noqa: E402
import twofactor  # noqa: E402

PASSWORD = "secreta123"
ACTIONS = ("role", "reset", "second-factor-off", "suspend", "delete")


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_tmp.name + suffix)
        except OSError:
            pass


class Base(unittest.TestCase):
    """Cada prueba empieza en una instalación vacía."""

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
        for table in schema.USER_TABLES + ("audit_log", "users"):
            self.sql("DELETE FROM " + table)

    def call(self, method, path, body=None, token=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        hdrs = dict({"Content-Type": "application/json"}, **(headers or {}))
        if token:
            hdrs["Authorization"] = "Bearer " + token
        con.request(method, path, json.dumps(body) if body is not None else None, hdrs)
        res = con.getresponse()
        raw = res.read()
        con.close()
        return res.status, json.loads(raw)

    def sql(self, query, *args):
        con = sqlite3.connect(_tmp.name, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute(query, args).fetchall()
            con.commit()
            return rows
        finally:
            con.close()

    def user(self, name):
        rows = self.sql("SELECT * FROM users WHERE email = ?", name + "@t.local")
        return rows[0] if rows else None

    def register(self, name, **extra):
        """Da de alta a `name` y devuelve su sesión."""
        st, data = self.call("POST", "/api/register", dict(
            {"name": name.title(), "email": name + "@t.local", "password": PASSWORD}, **extra))
        self.assertEqual(st, 201, data)
        return data["token"]

    def fill(self, n, start=0):
        """Cuentas de relleno, sin pasar por el registro."""
        con = schema.db()
        con.executemany(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,'',1)",
            [("Relleno %d" % i, "relleno%d@t.local" % i) for i in range(start, start + n)])
        con.commit()
        con.close()

    def act(self, name, action, token, **body):
        return self.call("POST", "/api/admin/accounts/%d/%s" % (self.user(name)["id"], action),
                         dict({"current": PASSWORD}, **body), token)

    def make_admin(self, name):
        self.sql("UPDATE users SET admin = 1 WHERE email = ?", name + "@t.local")

    def enroll(self, token):
        """Activa la verificación en dos pasos y devuelve la clave."""
        _, setup = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)
        st, data = self.call("POST", "/api/second-factor/enable", {
            "ticket": setup["ticket"], "code": self.code(setup["secret"])}, token)
        self.assertEqual(st, 200, data)
        return setup["secret"]

    @staticmethod
    def code(secret):
        return twofactor.totp(secret, int(time.time()) // 30)

    def fresh(self, name, secret):
        """Un código que aún no se ha usado, sin esperar los 30 segundos."""
        self.sql("UPDATE users SET totp_step = 0 WHERE email = ?", name + "@t.local")
        return self.code(secret)

    def at_once(self, *calls):
        """Varias peticiones a la vez: los estados, en orden."""
        out, gate = [None] * len(calls), threading.Barrier(len(calls))

        def run(i, call):
            gate.wait()
            out[i] = call()[0]
        threads = [threading.Thread(target=run, args=item) for item in enumerate(calls)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        return out

    def admins(self):
        return [r[0].split("@")[0] for r in
                self.sql("SELECT email FROM users WHERE admin > 0 ORDER BY id")]

    def audits(self, action):
        return [(r["user_id"], r["detail"]) for r in
                self.sql("SELECT user_id, detail FROM audit_log WHERE action = ? ORDER BY id", action)]


class PrimeraCuentaTest(Base):
    def test_la_primera_que_se_crea(self):
        demo = self.call("POST", "/api/demo")[1]
        self.assertNotIn("admin", demo["user"], "una demo no cuenta como la primera")
        token = self.register("ana")
        self.assertTrue(self.call("GET", "/api/me", token=token)[1]["user"]["admin"])
        self.assertNotIn("admin", self.call("GET", "/api/me", token=self.register("luis"))[1]["user"])
        self.assertEqual((self.user("ana")["admin"], self.user("luis")["admin"]), (2, 0))

    def test_dos_altas_a_la_vez(self):
        for _ in range(5):
            self.sql("DELETE FROM users")
            got = self.at_once(*[lambda n=n: self.call("POST", "/api/register", {
                "name": "N", "email": "vez%d@t.local" % n, "password": PASSWORD}) for n in range(4)])
            self.assertEqual(got, [201] * 4)
            self.assertEqual(len(self.admins()), 1)
            ratelimit._rate.clear()

    def test_en_un_servidor_publico_la_primera_que_confirma(self):
        links = {}
        with mock.patch.object(mail, "_send_verify_email", lambda to, link, *a: links.update({to: link})), \
                mock.patch.object(config, "VERIFY_EMAIL", True):
            for name in ("ana", "luis", "eva"):
                self.assertEqual(self.call("POST", "/api/register", {"email": name + "@t.local"})[0], 202)
                deadline = time.time() + 5
                while name + "@t.local" not in links and time.time() < deadline:
                    time.sleep(0.02)
            self.assertEqual(self.admins(), [])
            for name in ("luis", "ana"):
                st, data = self.call("POST", "/api/verify", {
                    "token": links[name + "@t.local"].split("#verify=")[1], "name": name, "password": PASSWORD})
                self.assertEqual(st, 200, data)
                self.assertEqual(data["user"].get("admin"), True if name == "luis" else None)
        self.assertEqual(self.admins(), ["luis"])


class PermisosTest(Base):
    def routes(self, user_id):
        yield "GET", "/api/admin/accounts"
        yield "POST", "/api/admin/accounts"
        for action in ACTIONS:
            yield "POST", "/api/admin/accounts/%d/%s" % (user_id, action)

    def test_solo_administradores_y_en_todas_las_rutas(self):
        self.register("ana")
        token = self.register("luis")
        target = self.user("ana")
        paths = list(self.routes(target["id"]))
        for method, path in paths:
            body = {"current": PASSWORD, "admin": False} if method == "POST" else None
            self.assertEqual(self.call(method, path, body)[0], 401, path)
            st, data = self.call(method, path, body, token)
            self.assertEqual((st, data["code"]), (403, "admin"), path)
            self.assertNotIn("ana@t.local", json.dumps(data))
        self.assertEqual(tuple(self.user("ana")), tuple(target))
        self.assertFalse(self.sql("SELECT 1 FROM password_resets"))
        # Están todas: una ruta nueva de administración tiene que añadirse arriba.
        known = [name for (_, path), name in server.Handler.ROUTES.items() if "/admin/" in path] + [
            name for _, pattern, name in server.Handler.PATTERN_ROUTES if "/admin/" in pattern.pattern]
        self.assertEqual(len(known), len(paths))
        self.assertEqual({n for n in dir(routes_admin.AdminRoutes) if n.startswith("_api_admin")}, set(known))

    def test_sin_la_verificacion_obligatoria_no_se_pasa(self):
        token = self.register("ana")
        with mock.patch.object(config, "SECOND_FACTOR_REQUIRED", True):
            for method, path in self.routes(self.user("ana")["id"]):
                st, data = self.call(method, path, {} if method == "POST" else None, token)
                self.assertEqual((st, data["code"]), (403, "second_factor_required"), path)

    def test_otra_web_no_puede(self):
        token = self.register("ana")
        self.register("luis")
        for action in ACTIONS:
            st, _ = self.call("POST", "/api/admin/accounts/%d/%s" % (self.user("luis")["id"], action),
                              {"current": PASSWORD, "admin": True}, token, {"Sec-Fetch-Site": "cross-site"})
            self.assertEqual(st, 403, action)
        self.assertEqual(self.admins(), ["ana"])

    def test_piden_la_contrasena_y_el_codigo(self):
        token = self.register("ana")
        self.register("luis")
        for action in ACTIONS:
            for current in ("", "otra-cualquiera"):
                st, data = self.act("luis", action, token, current=current, admin=True)
                self.assertEqual((st, data["error"]), (403, "La contraseña no es correcta."), action)
        self.assertEqual(self.audits("admin_denied"), [(self.user("ana")["id"], "")] * 2 * len(ACTIONS))
        ratelimit._rate.clear()
        secret = self.enroll(token)
        for action in ACTIONS:
            st, data = self.act("luis", action, token, admin=True)
            self.assertEqual((st, data["code"]), (403, "second_factor"), action)
        self.assertEqual(self.admins(), ["ana"])
        self.assertFalse(self.sql("SELECT 1 FROM password_resets"))
        code = self.fresh("ana", secret)
        self.assertEqual(self.act("luis", "role", token, admin=True, code=code)[0], 200)
        self.assertEqual(self.act("luis", "role", token, admin=False, code=code)[0], 403, "ya usado")
        self.assertEqual(self.admins(), ["ana", "luis"])

    def test_no_se_puede_adivinar_la_contrasena(self):
        token = self.register("ana")
        self.register("luis")
        got = [self.act("luis", "role", token, current="mala%d" % i, admin=True)[0]
               for i in range(ratelimit.RATE_MAX + 1)]
        self.assertEqual(got, [403] * ratelimit.RATE_MAX + [429])
        self.assertEqual(self.act("luis", "role", token, admin=True)[0], 429)
        self.assertEqual(self.admins(), ["ana"])


class ListaTest(Base):
    def page(self, token, after=None):
        st, data = self.call("GET", "/api/admin/accounts" + ("" if after is None else "?after=%s" % after),
                             token=token)
        self.assertEqual(st, 200, data)
        return data

    def test_de_veinte_en_veinte(self):
        token = self.register("ana")
        total = 1
        for n, sizes in ((1, [1]), (20, [20]), (21, [20, 1]), (45, [20, 20, 5])):
            self.fill(n - total, total)
            total = n
            seen, got, after = [], [], None
            while after is not None or not got:
                data = self.page(token, after)
                got.append(len(data["accounts"]))
                seen += [a["id"] for a in data["accounts"]]
                after = data["next"]
            self.assertEqual(got, sizes)
            self.assertEqual(seen, [r["id"] for r in self.sql("SELECT id FROM users ORDER BY id")])

    def test_borrar_cuentas_entre_dos_paginas(self):
        token = self.register("ana")
        self.fill(40)
        first = self.page(token)
        # Una que ya se ha visto, la última de la página (el cursor) y la primera de la siguiente.
        ids = [r["id"] for r in self.sql("SELECT id FROM users ORDER BY id")]
        for gone in (ids[3], ids[19], ids[20]):
            self.sql("DELETE FROM users WHERE id = ?", gone)
        second = self.page(token, first["next"])
        self.assertEqual([a["id"] for a in second["accounts"]], ids[21:41])
        self.assertIsNone(second["next"])

    def test_lo_que_dice_de_cada_una(self):
        token = self.register("ana")
        luis = self.register("luis")
        self.enroll(luis)
        book = json.dumps({"entries": [], "nota": "ñ€" * 1000}, ensure_ascii=False)
        user_id = self.user("luis")["id"]
        self.sql("UPDATE user_data SET data = ? WHERE user_id = ?", book, user_id)
        for data in ("a" * 10, "ñ" * 10):
            self.sql("INSERT INTO data_snapshots (user_id, created_at, data) VALUES (?,1,?)", user_id, data)
        got = self.page(token)
        self.assertEqual(got["book_max"], 0)
        self.assertEqual(got["accounts"], [
            {"id": self.user("ana")["id"], "name": "Ana", "email": "ana@t.local", "admin": True, "first": True,
             "second_factor": False, "suspended": 0, "book_bytes": 2, "history_bytes": 0},
            {"id": user_id, "name": "Luis", "email": "luis@t.local", "admin": False, "first": False,
             "second_factor": True, "suspended": 0, "book_bytes": len(book.encode()), "history_bytes": 30}])
        with mock.patch.object(config, "USER_MAX_BYTES", 5 << 20):
            self.assertEqual(self.page(token)["book_max"], 5 << 20)

    def test_sin_demos_ni_registros_a_medias(self):
        token = self.register("ana")
        self.call("POST", "/api/demo")
        self.sql("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                 " VALUES ('', 'media@t.local', '', 1, 0)")
        self.sql("INSERT INTO users (name, email, password_hash, created_at) VALUES ('Demo', ?, '', 1)",
                 server.DEMO_EMAIL)
        self.assertEqual([a["name"] for a in self.page(token)["accounts"]], ["Ana"])
        for row in self.sql("SELECT id FROM users WHERE admin = 0"):
            for action in ACTIONS:
                st, data = self.call("POST", "/api/admin/accounts/%d/%s" % (row["id"], action),
                                     {"current": PASSWORD, "admin": True}, token)
                self.assertEqual((st, data["error"]), (404, "Esa cuenta ya no existe."))

    def test_numeros_que_no_valen(self):
        token = self.register("ana")
        for after in ("", "-1", "x", "1.5", "9" * 19, "%D9%A3", "1%00"):
            self.assertIn(self.call("GET", "/api/admin/accounts?after=" + after, token=token)[0],
                          (200,) if after == "" else (400,), after)
        # D-145: con más cifras de las que caben en SQLite se respondía un error interno.
        for method, path in (("POST", "/api/admin/accounts/%s/role"), ("GET", "/api/data/snapshots/%s/download"),
                             ("POST", "/api/data/snapshots/%s/restore")):
            for number in ("9" * 19, "9" * 5000):
                st, data = self.call(method, path % number, {} if method == "POST" else None, token)
                self.assertEqual((st, data["error"]), (404, "Ruta no encontrada."), path)


class BuscarTest(Base):
    def find(self, q, after=0):
        st, data = self.call("POST", "/api/admin/accounts", {"q": q, "after": after}, self.ana)
        self.assertEqual(st, 200, data)
        return [a["name"] for a in data["accounts"]], data["next"]

    def setUp(self):
        super().setUp()
        self.ana = self.register("ana")
        con = schema.db()
        con.executemany("INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,'',1)", [
            ("María José García", "mj@casa.example"), ("Лев Толстой", "lev@t.local"), ("100% real", "a_b@t.local")])
        con.commit()
        con.close()

    def test_por_nombre_o_por_correo(self):
        for q, names in (("garcia", ["María José García"]), ("  JOSE   García ", ["María José García"]),
                         ("MJ@casa", ["María José García"]), ("толст", ["Лев Толстой"]), ("nadie", []),
                         # «%» y «_» son texto, no comodines.
                         ("%", ["100% real"]), ("_", ["100% real"]), ("a_b", ["100% real"]), ("'", []),
                         ("", ["Ana", "María José García", "Лев Толстой", "100% real"]),
                         ("T.LOCAL", ["Ana", "Лев Толстой", "100% real"])):
            self.assertEqual(self.find(q), (names, None), q)

    def test_por_paginas(self):
        self.fill(30)
        first, after = self.find("relleno")
        second, end = self.find("relleno", after)
        self.assertEqual((first + second, end), (["Relleno %d" % i for i in range(30)], None))

    def test_lo_que_se_busca_no_queda_escrito(self):
        """S-42: el correo de una persona no va al registro del servidor."""
        with mock.patch("builtins.print") as said:
            self.find("mj@casa.example")
        self.assertIn("POST /api/admin/accounts ", str(said.call_args_list))
        self.assertNotIn("casa.example", str(said.call_args_list))
        found = self.call("GET", "/api/admin/accounts?q=mj@casa.example", token=self.ana)[1]["accounts"]
        self.assertEqual(len(found), 4, "en la dirección no se busca")

    def test_lo_que_no_vale(self):
        for body in ({"q": 5}, {"q": ["a"]}, {"q": None}, {"after": -1}, {"after": "x"}, {"after": 10 ** 18}):
            self.assertEqual(self.call("POST", "/api/admin/accounts", body, self.ana)[0], 400, body)


class RolTest(Base):
    def test_dar_y_quitar(self):
        token = self.register("ana")
        luis = self.register("luis")
        ana_id, luis_id = self.user("ana")["id"], self.user("luis")["id"]
        self.assertEqual(self.act("luis", "role", token, admin=True), (200, {"ok": True}))
        self.assertTrue(self.call("GET", "/api/me", token=luis)[1]["user"]["admin"])
        self.assertEqual(self.call("GET", "/api/admin/accounts", token=luis)[0], 200)
        self.assertEqual(self.act("luis", "role", token, admin=False)[0], 200)
        # Deja de poder al momento, con la misma sesión.
        self.assertEqual(self.call("GET", "/api/admin/accounts", token=luis)[0], 403)
        self.assertEqual((self.audits("admin_on"), self.audits("admin_off")),
                         ([(luis_id, "por=%d" % ana_id)],) * 2)
        self.assertEqual(self.act("luis", "role", token, admin=False)[0], 200, "ya no lo era")
        self.assertEqual(len(self.audits("admin_off")), 1)
        for value in (None, "true", 1, "no"):
            self.assertEqual(self.act("luis", "role", token, admin=value)[0], 400, value)

    def test_la_primera_lo_es_siempre(self):
        token = self.register("ana")
        luis = self.register("luis")
        self.make_admin("luis")
        for who in (token, luis):
            st, data = self.act("ana", "role", who, admin=False)
            self.assertEqual((st, data["error"]),
                             (409, "La primera cuenta de la instalación es administradora siempre."))
        self.assertEqual(self.act("ana", "role", token, admin=True)[0], 200)
        self.assertEqual(self.user("ana")["admin"], 2)

    def test_siempre_queda_uno(self):
        """La primera se ha eliminado: a la última que queda no se le puede quitar."""
        ana = self.register("ana")
        luis = self.register("luis")
        self.make_admin("luis")
        self.assertEqual(self.call("DELETE", "/api/account", {"current": PASSWORD}, ana)[0], 200)
        st, data = self.act("luis", "role", luis, admin=False)
        self.assertEqual((st, data["error"]), (409, accounts.ONLY_ADMIN["error"]))
        self.assertEqual(self.admins(), ["luis"])

    def test_dos_administradores_a_la_vez(self):
        """Cada uno se lo quita al otro, y cada uno se lo quita a sí mismo: queda uno."""
        for crossed in (True, False):
            for _ in range(4):
                self.setUp()
                tokens = {n: self.register(n) for n in ("ana", "luis")}
                self.sql("UPDATE users SET admin = 1")
                pairs = (("ana", "luis"), ("luis", "ana")) if crossed else (("ana", "ana"), ("luis", "luis"))
                got = self.at_once(*[lambda who=who, target=target: self.act(
                    target, "role", tokens[who], admin=False) for who, target in pairs])
                self.assertEqual(sorted(got)[0], 200, got)
                self.assertIn(sorted(got)[1], (403, 409), got)
                self.assertEqual(len(self.admins()), 1)

    def test_pierde_el_permiso_mientras_se_comprueba_la_contrasena(self):
        ana = self.register("ana")
        self.register("luis")
        self.make_admin("luis")
        self.register("eva")
        check = server.Handler._password_ok

        def slow(handler, user, body, denied=None):
            ok = check(handler, user, body, denied)
            self.sql("UPDATE users SET admin = 0 WHERE id = ?", user["id"])
            return ok
        for action in ACTIONS:
            self.sql("UPDATE users SET admin = 2 WHERE email = 'ana@t.local'")
            with mock.patch.object(server.Handler, "_password_ok", slow):
                st, data = self.act("eva", action, ana, admin=True)
            self.assertEqual((st, data["code"]), (403, "admin"), action)
        self.assertEqual(self.admins(), ["luis"])
        self.assertFalse(self.sql("SELECT 1 FROM password_resets"))

    def test_la_cuenta_se_borra_mientras_se_comprueba_la_contrasena(self):
        ana = self.register("ana")
        check = server.Handler._password_ok

        def slow(handler, user, body, denied=None):
            self.sql("DELETE FROM users WHERE email = 'eva@t.local'")
            return check(handler, user, body, denied)
        for action in ACTIONS:
            self.register("eva")
            with mock.patch.object(server.Handler, "_password_ok", slow):
                self.assertEqual(self.act("eva", action, ana, admin=True)[0], 404, action)

    def test_el_codigo_no_se_gasta_si_la_cuenta_no_existe(self):
        ana = self.register("ana")
        secret = self.enroll(ana)
        self.register("luis")
        code = self.fresh("ana", secret)
        self.assertEqual(self.call("POST", "/api/admin/accounts/999999/role",
                                   {"current": PASSWORD, "code": code, "admin": True}, ana)[0], 404)
        self.assertEqual(self.act("luis", "role", ana, code=code, admin=True)[0], 200)


class ConCorreo(Base):
    def setUp(self):
        super().setUp()
        self.ana = self.register("ana")
        self.luis = self.register("luis", lang="gl")
        self.sent = []

    def smtp(self, fail=None):
        """El servidor envía correos: se guardan en `sent` o fallan."""
        def send(to, subject, text, what):
            if fail:
                raise fail
            self.sent.append((to, subject, text))
        for p in (mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.example.invalid"}),
                  mock.patch.object(mail, "_send", send)):
            p.start()
            self.addCleanup(p.stop)

    def wait_mail(self, n=1):
        deadline = time.time() + 5
        while len(self.sent) < n and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(len(self.sent), n)
        return self.sent[-1]


class RestablecerTest(ConCorreo):
    def confirm(self, link, new="nueva-clave-9"):
        return self.call("POST", "/api/reset-confirm", {"token": link.split("#reset=")[1], "new": new})[0]

    def login(self, name, password):
        return self.call("POST", "/api/login", {"email": name + "@t.local", "password": password})[0]

    def test_sin_correo_se_da_el_enlace(self):
        before = int(time.time())
        st, data = self.act("luis", "reset", self.ana)
        self.assertEqual((st, set(data)), (200, {"link", "expires_at"}))
        self.assertAlmostEqual(data["expires_at"], before + mail.RESET_TTL, delta=5)
        self.assertRegex(data["link"], r"^http://127\.0\.0\.1:%d/#reset=[\w-]{43}$" % self.port)
        token = data["link"].split("#reset=")[1]
        self.assertNotIn(token, json.dumps([dict(r) for r in self.sql("SELECT * FROM password_resets")]))
        self.assertEqual(self.audits("admin_reset"), [(self.user("luis")["id"], "por=%d" % self.user("ana")["id"])])
        # Hasta que se usa no cambia nada; y vale una sola vez.
        self.assertEqual(self.login("luis", PASSWORD), 200)
        self.assertEqual(self.call("GET", "/api/me", token=self.luis)[0], 200)
        self.assertEqual(self.confirm(data["link"]), 200)
        self.assertEqual(self.call("GET", "/api/me", token=self.luis)[0], 401, "sus sesiones se cierran")
        self.assertEqual((self.login("luis", PASSWORD), self.login("luis", "nueva-clave-9")), (401, 200))
        self.assertEqual(self.confirm(data["link"], "otra-clave-10"), 400)
        self.assertEqual(self.login("ana", PASSWORD), 200, "la del administrador no cambia")

    def test_el_segundo_enlace_anula_el_primero(self):
        links = [self.act("luis", "reset", self.ana)[1]["link"] for _ in range(2)]
        self.assertEqual([self.confirm(link) for link in links], [400, 200])

    def test_la_direccion_del_enlace(self):
        """Quien administra puede estar en otro equipo: 127.0.0.1 no le serviría a nadie."""
        path = "/api/admin/accounts/%d/reset" % self.user("luis")["id"]
        port = ":%d" % self.port
        st, data = self.call("POST", path, {"current": PASSWORD}, self.ana, {"Host": "casa.local" + port})
        self.assertTrue(data["link"].startswith("http://casa.local%s/#reset=" % port), data)
        with mock.patch.dict(os.environ, {"NEVERRED_APP_URL": "https://libro.example"}), \
                mock.patch.object(mail, "APP_URL", "https://libro.example"):
            data = self.call("POST", path, {"current": PASSWORD}, self.ana)[1]
        self.assertTrue(data["link"].startswith("https://libro.example/#reset="), data)

    def test_con_correo_va_a_la_persona(self):
        self.smtp()
        with mock.patch.object(mail, "APP_URL", "https://libro.example"):
            st, data = self.act("luis", "reset", self.ana)
        self.assertEqual((st, data), (200, {"sent": True}), "quien administra no ve el enlace")
        to, subject, text = self.wait_mail()
        self.assertEqual((to, subject), ("luis@t.local", "NeverRed: escolle un contrasinal novo"))
        self.assertIn("caduca en 1 hora", text)
        self.assertEqual(self.confirm(re.search(r"https://libro\.example/#reset=[\w-]+", text).group(0)), 200)

    def test_si_el_correo_falla_se_dice(self):
        self.smtp(OSError("no hay ruta"))
        with mock.patch("builtins.print") as said:
            st, data = self.act("luis", "reset", self.ana)
        self.assertEqual((st, set(data)), (502, {"error"}))
        self.assertNotIn("luis", str(said.call_args_list), "el correo de la persona no va al registro")

    def test_tope_de_correos_por_cuenta(self):
        self.smtp()
        got = [self.act("luis", "reset", self.ana)[0] for _ in range(ratelimit.RESET_ACCOUNT_MAX + 1)]
        self.assertEqual(got, [200] * ratelimit.RESET_ACCOUNT_MAX + [429])
        self.assertEqual(len(self.sent), ratelimit.RESET_ACCOUNT_MAX)
        # El de «¿Olvidaste tu contraseña?» va aparte: nadie de fuera puede agotar este.
        self.assertEqual(self.call("POST", "/api/reset-request", {"email": "luis@t.local"})[0], 200)
        self.wait_mail(ratelimit.RESET_ACCOUNT_MAX + 1)

    def test_avisos_de_los_demas_cambios(self):
        secret = self.enroll(self.luis)
        self.smtp()
        for action, body, subject in (
                ("role", {"admin": True}, "NeverRed: a túa conta é administradora"),
                ("role", {"admin": False}, "NeverRed: a túa conta xa non é administradora"),
                ("second-factor-off", {}, "NeverRed: verificación en dous pasos quitada")):
            n = len(self.sent)
            self.assertEqual(self.act("luis", action, self.ana, **body)[0], 200)
            self.assertEqual(self.wait_mail(n + 1)[:2], ("luis@t.local", subject))
        self.assertTrue(secret)
        self.act("luis", "role", self.ana, admin=False)  # no cambia nada: no avisa
        time.sleep(0.1)
        self.assertEqual(len(self.sent), 3)

    def test_sin_correo_no_se_intenta_avisar(self):
        with mock.patch("builtins.print") as said:
            self.act("luis", "role", self.ana, admin=True)
            time.sleep(0.1)
        self.assertNotIn("SMTP", str(said.call_args_list))


class QuitarLaVerificacionTest(Base):
    def test_a_quien_se_queda_sin_movil(self):
        ana, luis = self.register("ana"), self.register("luis")
        self.enroll(luis)
        self.assertEqual(self.act("luis", "second-factor-off", ana), (200, {"ok": True}))
        row = self.user("luis")
        self.assertEqual((row["totp_secret"], row["totp_step"]), ("", 0))
        self.assertFalse(self.sql("SELECT 1 FROM recovery_codes"))
        self.assertEqual(self.call("POST", "/api/login", {"email": "luis@t.local", "password": PASSWORD})[0], 200)
        self.assertEqual(self.audits("2fa_off"), [(row["id"], "por=%d" % self.user("ana")["id"])])
        st, data = self.act("luis", "second-factor-off", ana)
        self.assertEqual((st, data["error"]), (409, "Esa cuenta no usa la verificación en dos pasos."))

    def test_la_propia_igual_que_en_su_menu(self):
        """En un servidor público tampoco se la puede quitar quien administra."""
        ana = self.register("ana")
        secret = self.enroll(ana)
        with mock.patch.object(config, "SECOND_FACTOR_REQUIRED", True):
            st, data = self.act("ana", "second-factor-off", ana, code=self.fresh("ana", secret))
        self.assertEqual((st, data["error"]), (403, "En este servidor la verificación en dos pasos es obligatoria."))
        self.assertTrue(self.user("ana")["totp_secret"])
        self.assertEqual(self.act("ana", "second-factor-off", ana, code=self.fresh("ana", secret))[0], 200)
        self.assertFalse(self.user("ana")["totp_secret"])

    def test_en_un_servidor_publico_la_activa_otra_vez(self):
        ana, luis = self.register("ana"), self.register("luis")
        secret = self.enroll(ana)
        self.enroll(luis)
        with mock.patch.object(config, "SECOND_FACTOR_REQUIRED", True):
            self.assertEqual(self.call("GET", "/api/data", token=luis)[0], 200)
            self.assertEqual(self.act("luis", "second-factor-off", ana, code=self.fresh("ana", secret))[0], 200)
            self.assertEqual(self.call("GET", "/api/data", token=luis)[1]["code"], "second_factor_required")
            self.enroll(luis)
            self.assertEqual(self.call("GET", "/api/data", token=luis)[0], 200)


class SuspenderTest(ConCorreo):
    def suspend(self, value=True, name="luis"):
        return self.act(name, "suspend", self.ana, suspended=value)

    def login(self, password=PASSWORD):
        st, data = self.call("POST", "/api/login", {"email": "luis@t.local", "password": password})
        return st, data.get("code")

    def test_no_se_puede_entrar_y_los_datos_siguen(self):
        self.smtp()
        book = {"accounts": [{"id": "A1", "code": "570", "name": "Caja", "type": "Activo"}], "entries": []}
        self.assertEqual(self.call("PUT", "/api/data", {"data": book}, self.luis)[0], 200)
        saved = self.sql("SELECT data, etag FROM user_data WHERE user_id = ?", self.user("luis")["id"])[0]
        self.call("POST", "/api/reset-request", {"email": "luis@t.local"})
        link = re.search(r"#reset=([\w-]+)", self.wait_mail()[2]).group(1)
        self.assertEqual(self.suspend(), (200, {"ok": True}))
        to, subject, text = self.wait_mail(2)
        self.assertEqual((to, subject), ("luis@t.local", "NeverRed: a túa conta está suspendida"))
        self.assertAlmostEqual(self.user("luis")["suspended"], time.time(), delta=5)
        self.assertEqual(self.call("GET", "/api/data", token=self.luis)[0], 401, "se cierran sus sesiones")
        self.assertEqual(self.call("POST", "/api/reset-confirm", {"token": link, "new": "nueva-clave-9"})[0], 400)
        # Solo se le dice a quien sabe la contraseña: a otro, lo de siempre.
        self.assertEqual((self.login(), self.login("otra-cosa-9")), ((403, "suspended"), (401, None)))
        self.assertEqual(self.suspend(), (200, {"ok": True}), "otra vez no cambia nada ni avisa")
        self.assertEqual(self.suspend(False), (200, {"ok": True}))
        self.assertEqual(self.wait_mail(3)[1], "NeverRed: xa podes entrar na túa conta")
        self.assertEqual(self.suspend(False), (200, {"ok": True}))
        self.assertEqual((self.login()[0], self.user("luis")["suspended"]), (200, 0))
        self.assertEqual(tuple(self.sql("SELECT data, etag FROM user_data WHERE user_id = ?",
                                        self.user("luis")["id"])[0]), tuple(saved))
        who = (self.user("luis")["id"], "por=%d" % self.user("ana")["id"])
        self.assertEqual((self.audits("admin_suspend"), self.audits("admin_resume")), ([who], [who]))

    def test_con_la_verificacion_en_dos_pasos(self):
        secret = self.enroll(self.luis)
        ticket = self.call("POST", "/api/login", {"email": "luis@t.local", "password": PASSWORD})[1]["ticket"]
        self.suspend()
        self.assertEqual(self.login(), (403, "suspended"), "no se le pide un código que no sirve")
        code = self.fresh("luis", secret)
        st, data = self.call("POST", "/api/login/code", {"ticket": ticket, "code": code})
        self.assertEqual((st, data["code"]), (403, "suspended"), "ni con el permiso que ya tenía")
        self.suspend(False)
        self.assertEqual(self.call("POST", "/api/login/code", {"ticket": ticket, "code": code})[0], 200)

    def test_una_sesion_abierta_a_la_vez_tampoco_vale(self):
        """Quien está entrando justo entonces: su sesión se guarda después de cerrarlas."""
        row = self.sql("SELECT * FROM sessions WHERE user_id = ?", self.user("luis")["id"])[0]
        self.suspend()
        self.sql("INSERT INTO sessions VALUES (%s)" % ",".join("?" * len(row)), *row)
        self.assertEqual(self.call("GET", "/api/data", token=self.luis)[0], 401)

    def test_una_administradora_no(self):
        self.make_admin("luis")
        self.register("eva")
        for name in ("ana", "luis"):  # la propia, que además es la primera, y otra
            for action in ("suspend", "delete"):
                st, data = self.act(name, action, self.ana, suspended=True)
                self.assertEqual((st, data), (409, routes_admin.IS_ADMIN), (name, action))
        self.suspend(name="eva")
        st, data = self.act("eva", "role", self.ana, admin=True)
        self.assertEqual((st, data["error"]), (409, "Esa cuenta está suspendida. Antes, reactívala."))
        self.assertEqual(self.admins(), ["ana", "luis"])

    def test_lo_que_no_vale(self):
        for value in (None, "true", 1, 0):
            self.assertEqual(self.suspend(value)[0], 400, value)
        self.assertEqual(self.call("GET", "/api/me", token=self.luis)[0], 200)

    def test_no_se_borra_por_inactividad(self):
        now, warned = int(time.time()), []

        def sweep(when):
            con = schema.db()
            accounts.sweep_inactive(con, when, lambda to, *a: warned.append(to))
            con.close()
        # Avisada, y suspendida antes de que acabara el plazo.
        self.sql("UPDATE users SET last_active = ?, inactive_warned = ?", now - 400 * 86400, now - 40 * 86400)
        self.suspend()
        with mock.patch.object(config, "INACTIVE_DAYS", 365):
            sweep(now)
            self.assertIsNotNone(self.user("luis"))
            self.sql("UPDATE users SET inactive_warned = 0")
            sweep(now)
            self.assertEqual(warned, [], "avisarla no serviría: no puede entrar")
            self.suspend(False)
            sweep(now + 300 * 86400)
            self.assertEqual(warned, [], "al volver, el plazo empieza de nuevo")
            sweep(now + 366 * 86400)
        self.assertEqual(warned, ["luis@t.local"])


class EliminarOtraTest(ConCorreo):
    def test_como_eliminar_mi_cuenta(self):
        """Para quien pide que se borre su cuenta y ya no puede entrar (DP-33)."""
        self.smtp()
        self.enroll(self.luis)
        self.wait_mail()
        self.call("POST", "/api/login", {"email": "luis@t.local", "password": "otra-cosa-9"})
        luis = self.user("luis")["id"]
        self.sql("INSERT INTO data_snapshots (user_id, created_at, data) VALUES (?,1,'{}')", luis)
        self.act("luis", "suspend", self.ana, suspended=True)  # suspendida también se puede
        self.wait_mail(2)
        self.assertEqual(self.act("luis", "delete", self.ana), (200, {"ok": True}))
        self.assertEqual(self.wait_mail(3)[:2], ("luis@t.local", "NeverRed: a túa conta eliminouse"))
        for table in schema.USER_TABLES + schema.USER_TABLES_KEPT:
            self.assertFalse(self.sql("SELECT 1 FROM %s WHERE user_id = ?" % table, luis), table)
        self.assertIsNone(self.user("luis"))
        log = [tuple(r) for r in self.sql("SELECT user_id, action, detail FROM audit_log")]
        self.assertNotIn("luis", str(log))
        self.assertIn((None, "admin_delete", "cuenta=%d por=%d" % (luis, self.user("ana")["id"])), log)
        self.assertEqual(self.act("ana", "reset", self.ana)[0], 200, "las demás siguen igual")
        self.assertNotEqual(self.register("luis"), self.luis)


class EliminarCuentaTest(Base):
    def delete(self, token, **body):
        return self.call("DELETE", "/api/account", dict({"current": PASSWORD}, **body), token)

    def test_la_unica_administradora_nombra_antes_a_otra(self):
        ana = self.register("ana")
        self.register("luis")
        secret = self.enroll(ana)
        code = self.fresh("ana", secret)
        for body in ({"code": code}, {"current": "mala"}):
            st, data = self.delete(ana, **body)
            self.assertEqual((st, data), (409, accounts.ONLY_ADMIN))
        self.assertIsNotNone(self.user("ana"))
        self.assertEqual(self.act("luis", "role", ana, admin=True, code=code)[0], 200, "el código no se gastó")
        self.assertEqual(self.delete(ana, code=self.fresh("ana", secret))[0], 200)
        self.assertEqual(self.admins(), ["luis"])

    def test_si_no_hay_mas_cuentas_se_puede(self):
        ana = self.register("ana")
        self.call("POST", "/api/demo")
        self.sql("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                 " VALUES ('', 'media@t.local', '', 1, 0)")
        self.assertEqual(self.delete(ana)[0], 200)
        self.register("luis")
        self.assertEqual(self.user("luis")["admin"], 2, "empieza de nuevo: es la primera")

    def test_una_cuenta_normal_no_cambia(self):
        self.register("ana")
        self.assertEqual(self.delete(self.register("luis"))[0], 200)

    def test_dos_que_se_van_a_la_vez(self):
        for _ in range(4):
            self.setUp()
            tokens = [self.register(n) for n in ("ana", "luis")]
            self.register("eva")
            self.make_admin("luis")
            self.assertEqual(sorted(self.at_once(*[lambda t=t: self.delete(t) for t in tokens])), [200, 409])
            self.assertEqual(len(self.admins()), 1)

    def test_las_inactivas_se_borran_pero_no_las_administradoras(self):
        for name in ("ana", "luis", "eva", "leo"):
            self.register(name)
        self.make_admin("luis")
        now, warned = int(time.time()), []

        def sweep(when):
            con = schema.db()
            accounts.sweep_inactive(con, when, lambda to, *a: warned.append(to))
            con.close()
        self.sql("UPDATE users SET last_active = ?", now - 400 * 86400)
        with mock.patch.object(config, "INACTIVE_DAYS", 365):
            sweep(now)
            self.make_admin("leo")  # ya estaba avisada
            sweep(now + (config.INACTIVE_GRACE + 1) * 86400)
        self.assertEqual(warned, ["eva@t.local", "leo@t.local"])
        self.assertEqual(self.admins(), ["ana", "luis", "leo"])
        self.assertIsNone(self.user("eva"))


class ArranqueTest(Base):
    def start(self, value):
        said = []
        with mock.patch.dict(os.environ, {"NEVERRED_ADMIN": value}), \
                mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            accounts.name_admin()
        return said

    def test_nombrar_administradora_a_una_cuenta(self):
        self.register("ana")
        self.register("luis")
        said = self.start(" Luis@t.local ")
        self.assertIn("esa cuenta es administradora", said[0])
        self.assertNotIn("luis", said[0].lower(), "el correo no va al registro")
        self.assertEqual((self.user("ana")["admin"], self.user("luis")["admin"]), (2, 1))
        self.start("luis@t.local")
        self.start("ana@t.local")
        self.assertEqual((self.user("ana")["admin"], self.user("luis")["admin"]), (2, 1))
        self.assertEqual(self.audits("admin_on"), [(self.user("luis")["id"], "arranque")])
        self.sql("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                 " VALUES ('', 'media@t.local', '', 1, 0)")
        for value in ("nadie@t.local", "media@t.local"):
            self.assertIn("no hay ninguna cuenta", self.start(value)[0])
        self.assertEqual(self.start(""), [])
        self.assertEqual(self.admins(), ["ana", "luis"])

    def test_una_suspendida_vuelve_a_poder_entrar(self):
        """Quien tiene el equipo la nombra administradora: si no, no podría administrar nada."""
        self.register("ana")
        self.register("luis")
        self.sql("UPDATE users SET suspended = 1 WHERE email = 'luis@t.local'")
        self.start("luis@t.local")
        self.assertEqual((self.user("luis")["admin"], self.user("luis")["suspended"]), (1, 0))


class MigracionTest(unittest.TestCase):
    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 35, 0), "SQLite sin DROP COLUMN")
    def test_bd_de_2_21(self):
        """La más antigua, sin contar la demo compartida de la 2.13, una demo nueva ni un
        registro a medias. Vale también si se cortó entre los dos pasos."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "neverred.db")
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                for step in ("sin columna", "a medias", "otra vez"):
                    con = sqlite3.connect(path)
                    if step == "sin columna":
                        con.execute("ALTER TABLE users DROP COLUMN admin")
                        con.executemany(
                            "INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                            " VALUES ('N', ?, 'h', 1, ?)",
                            [(server.DEMO_EMAIL, 1), ("demo-1@" + server.DEMO_DOMAIN, 1), ("media@t.local", 0),
                             ("ana@t.local", 1), ("luis@t.local", 1)])
                    elif step == "a medias":
                        con.execute("UPDATE users SET admin = 0")
                    con.commit()
                    con.close()
                    schema.init_db()
                    con = schema.db()
                    rows = con.execute("SELECT email, admin FROM users WHERE admin > 0").fetchall()
                    con.close()
                    self.assertEqual([tuple(r) for r in rows], [("ana@t.local", 2)], step)
                # Quien ya administra no cambia al arrancar, aunque haya cuentas más antiguas.
                con = schema.db()
                con.execute("UPDATE users SET admin = CASE email WHEN 'luis@t.local' THEN 1 ELSE 0 END")
                con.commit()
                con.close()
                schema.init_db()
                con = schema.db()
                rows = con.execute("SELECT email FROM users WHERE admin > 0").fetchall()
                con.close()
                self.assertEqual([r[0] for r in rows], ["luis@t.local"])

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 35, 0), "SQLite sin DROP COLUMN")
    def test_bd_de_2_22(self):
        """Nadie queda suspendido al actualizar. Y si faltara un administrador, no se nombra a
        una cuenta suspendida, que no podría entrar."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "neverred.db")
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                con = schema.db()
                con.execute("ALTER TABLE users DROP COLUMN suspended")
                con.execute("DROP TABLE known_devices")
                con.executemany("INSERT INTO users (name, email, password_hash, created_at) VALUES ('N',?,'h',1)",
                                [("ana@t.local",), ("luis@t.local",)])
                con.commit()
                con.close()
                for _ in range(2):
                    schema.init_db()
                con = schema.db()
                got = con.execute("SELECT email, admin, suspended FROM users ORDER BY id").fetchall()
                self.assertEqual([tuple(r) for r in got], [("ana@t.local", 2, 0), ("luis@t.local", 0, 0)])
                self.assertEqual(con.execute("SELECT COUNT(*) FROM known_devices").fetchone()[0], 0)
                con.execute("UPDATE users SET admin = 0, suspended = (email = 'ana@t.local')")
                con.commit()
                con.close()
                schema.init_db()
                con = schema.db()
                got = con.execute("SELECT email FROM users WHERE admin > 0").fetchall()
                con.close()
                self.assertEqual([r[0] for r in got], ["luis@t.local"])


if __name__ == "__main__":
    unittest.main()
