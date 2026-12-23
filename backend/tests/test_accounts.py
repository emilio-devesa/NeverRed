"""Cuentas para un servicio público (fase 2 de 2.14.0): confirmar el correo
(S-44), registro que no revela cuentas (S-45), cuota por usuario (S-46) y
demo temporal por visitante (S-48).

Servidor local y BD temporal; el correo nunca sale: los envíos se capturan.
"""
import http.client
import json
import os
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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts  # noqa: E402
import config  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402
import schema  # noqa: E402
import server  # noqa: E402


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_tmp.name + suffix)
        except OSError:
            pass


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
        self.mails = []
        sent = threading.Event()
        self.sent = sent

        def capture(kind):
            def send(to, *args):
                self.mails.append((kind, to) + args)
                sent.set()
            return send
        patches = [mock.patch.object(mail, "_send_verify_email", capture("verify")),
                   mock.patch.object(mail, "_send_existing_email", capture("existing")),
                   mock.patch.object(mail, "_send_reset_email", capture("reset")),
                   mock.patch.object(config, "VERIFY_EMAIL", True)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def call(self, method, path, body=None, token=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {"Content-Type": "application/json"}
        if token:
            hdrs["Authorization"] = "Bearer " + token
        con.request(method, path, json.dumps(body) if body is not None else None, hdrs)
        res = con.getresponse()
        raw = res.read()
        headers = res.headers
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, headers, data

    def wait_mail(self, n=1):
        deadline = time.time() + 5
        while len(self.mails) < n and time.time() < deadline:
            time.sleep(0.02)
        return self.mails

    def link_token(self, i=-1):
        kind, _, link = self.mails[i][:3]
        self.assertEqual(kind, "verify")
        return link.split("#verify=", 1)[1]

    def register(self, email, password="secreta123"):
        return self.call("POST", "/api/register",
                         {"name": "Ana", "email": email, "password": password})

    def db(self):
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        return con


class VerificacionTest(Base):
    def test_sin_confirmar_no_hay_sesion_ni_datos(self):
        st, headers, data = self.register("nueva@t.local")
        self.assertEqual((st, data), (202, {"pending": True}))
        self.assertNotIn("Set-Cookie", headers)
        self.assertEqual(len(self.wait_mail()), 1)
        self.assertEqual(self.mails[0][1], "nueva@t.local")
        self.assertTrue(self.mails[0][2].startswith(mail.APP_URL + "/#verify="))
        st, _, data = self.call("POST", "/api/login",
                                {"email": "nueva@t.local", "password": "secreta123"})
        self.assertEqual((st, data.get("code")), (403, "unverified"))
        self.assertNotIn("token", data)

    def test_el_enlace_confirma_una_vez(self):
        self.register("enlace@t.local")
        self.wait_mail()
        token = self.link_token()
        st, headers, data = self.call("POST", "/api/verify", {"token": token})
        self.assertEqual(st, 200)
        self.assertIn("HttpOnly", headers.get("Set-Cookie", ""))
        self.assertEqual(self.call("GET", "/api/data", token=data["token"])[0], 200)
        self.assertEqual(self.call("POST", "/api/verify", {"token": token})[0], 400)
        st, _, _ = self.call("POST", "/api/login",
                             {"email": "enlace@t.local", "password": "secreta123"})
        self.assertEqual(st, 200)

    def test_enlace_caducado_o_inventado(self):
        self.register("caduca@t.local")
        self.wait_mail()
        token = self.link_token()
        con = self.db()
        con.execute("UPDATE email_verifications SET expires_at = 1")
        con.commit()
        con.close()
        self.assertEqual(self.call("POST", "/api/verify", {"token": token})[0], 400)
        self.assertEqual(self.call("POST", "/api/verify", {"token": "x" * 43})[0], 400)
        self.assertEqual(self.call("POST", "/api/verify", {})[0], 400)

    def test_entrar_sin_confirmar_reenvia_el_enlace(self):
        self.register("reenvio@t.local")
        self.wait_mail()
        self.call("POST", "/api/login", {"email": "reenvio@t.local", "password": "secreta123"})
        self.wait_mail(2)
        old, new = self.link_token(0), self.link_token(1)
        self.assertNotEqual(old, new)
        # Solo vale el último enlace.
        self.assertEqual(self.call("POST", "/api/verify", {"token": old})[0], 400)
        self.assertEqual(self.call("POST", "/api/verify", {"token": new})[0], 200)
        # Contraseña equivocada: ni reenvío ni pista de que la cuenta existe.
        self.register("otra@t.local")
        self.wait_mail(3)
        st, _, data = self.call("POST", "/api/login",
                                {"email": "otra@t.local", "password": "equivocada"})
        self.assertEqual(st, 401)
        time.sleep(0.2)
        self.assertEqual(len(self.mails), 3)

    def test_correos_por_cuenta_con_tope(self):
        for _ in range(6):
            ratelimit.rate_reset("127.0.0.1")
            ratelimit.rate_reset("registro:127.0.0.1")
            self.register("tope@t.local")
        time.sleep(0.3)
        self.assertEqual(len(self.mails), ratelimit.RESET_ACCOUNT_MAX)


class RegistroUniformeTest(Base):
    def test_misma_respuesta_exista_o_no(self):
        """S-45: antes un 409 decía qué correos tienen cuenta."""
        self.register("existe@t.local")
        self.wait_mail()
        self.call("POST", "/api/verify", {"token": self.link_token()})
        new = self.register("no-existe@t.local")
        old = self.register("existe@t.local")
        self.assertEqual(new[0], old[0])
        self.assertEqual(new[2], old[2])
        self.assertEqual(sorted(k for k in new[1].keys() if k != "Date"),
                         sorted(k for k in old[1].keys() if k != "Date"))
        self.wait_mail(3)
        kinds = {to: kind for kind, to, *_ in self.mails}
        self.assertEqual(kinds["existe@t.local"], "existing")
        self.assertEqual(kinds["no-existe@t.local"], "verify")
        # El registro no cambia la contraseña de una cuenta existente.
        st, _, _ = self.call("POST", "/api/login",
                             {"email": "existe@t.local", "password": "secreta123"})
        self.assertEqual(st, 200)

    def test_cinco_cuentas_por_ip_y_dia(self):
        for i in range(config.REGISTER_PER_IP_DAY):
            ratelimit.rate_reset("127.0.0.1")
            self.assertEqual(self.register("ip%d@t.local" % i)[0], 202)
        ratelimit.rate_reset("127.0.0.1")
        self.assertEqual(self.register("ip-extra@t.local")[0], 429)

    def test_sin_verificacion_el_registro_sigue_igual(self):
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            self.assertEqual(self.register("clasico@t.local")[0], 201)
            self.assertEqual(self.register("clasico@t.local")[0], 409)
        self.assertEqual(self.mails, [])

    def test_nadie_se_registra_con_el_dominio_de_la_demo(self):
        for verify in (True, False):
            with mock.patch.object(config, "VERIFY_EMAIL", verify):
                st, _, _ = self.register("demo-1@demo.neverred.invalid")
                self.assertEqual(st, 400)
                self.assertEqual(self.register("demo@neverred.local")[0], 400)


class ArranqueTest(unittest.TestCase):
    def test_sin_smtp_o_url_no_arranca(self):
        with mock.patch.object(config, "VERIFY_EMAIL", True):
            for env in ({}, {"NEVERRED_SMTP_HOST": "smtp.ejemplo.invalid"},
                        {"NEVERRED_APP_URL": "https://ejemplo.invalid"}):
                with mock.patch.dict(os.environ, env, clear=False):
                    for name in ("NEVERRED_SMTP_HOST", "NEVERRED_APP_URL"):
                        if name not in env:
                            os.environ.pop(name, None)
                    with self.assertRaises(SystemExit):
                        config.check_public_setup()
            with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.ejemplo.invalid",
                                              "NEVERRED_APP_URL": "https://ejemplo.invalid"}):
                config.check_public_setup()
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            config.check_public_setup()


class CuotaTest(Base):
    def make_user(self, email):
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            data = self.register(email)[2]
        return data["token"]

    def test_cuota_en_el_limite_y_un_byte_por_encima(self):
        token = self.make_user("cuota@t.local")
        st, headers, got = self.call("GET", "/api/data", token=token)
        doc = {"schema_version": 2, "amount_unit": "decimal",
               "user": {"name": "Ana", "currency": "EUR"},
               "accounts": [{"id": "a1", "code": "570", "name": "Caja", "type": "Activo"}],
               "entries": [], "budgets": {}, "recurring": [], "seq": 1}
        etag = headers.get("ETag")
        st, headers, _ = self.call("PUT", "/api/data", doc, token)
        self.assertEqual(st, 200, "el documento base debe caber")
        con = self.db()
        size = len(con.execute("SELECT data FROM user_data WHERE user_id ="
                               " (SELECT id FROM users WHERE email = 'cuota@t.local')"
                               ).fetchone()[0].encode("utf-8"))
        con.close()
        with mock.patch.object(config, "USER_MAX_BYTES", size):
            self.assertEqual(self.call("PUT", "/api/data", doc, token)[0], 200)
        doc["user"]["name"] = "Anas"  # un byte más
        with mock.patch.object(config, "USER_MAX_BYTES", size):
            st, _, body = self.call("PUT", "/api/data", doc, token)
        self.assertEqual((st, body.get("code")), (413, "quota"))
        self.assertIn("No se ha guardado", body["error"])
        # Lo anterior sigue intacto en el servidor.
        got = self.call("GET", "/api/data", token=token)[2]["data"]
        self.assertEqual(got["user"]["name"], "Ana")
        self.assertIsNotNone(etag)

    def test_por_encima_de_la_cuota_se_puede_editar_si_no_crece(self):
        # Quien ya supera la cuota (libro anterior a ella) no queda bloqueado:
        # puede guardar cambios del mismo tamaño o menores, pero no crecer.
        token = self.make_user("grande@t.local")
        doc = {"schema_version": 2, "amount_unit": "decimal",
               "user": {"name": "Anas", "currency": "EUR"},
               "accounts": [{"id": "a1", "code": "570", "name": "Caja", "type": "Activo"}],
               "entries": [], "budgets": {}, "recurring": [], "seq": 1}
        self.assertEqual(self.call("PUT", "/api/data", doc, token)[0], 200)
        with mock.patch.object(config, "USER_MAX_BYTES", 10):
            doc["user"]["name"] = "Luis"   # mismo tamaño
            self.assertEqual(self.call("PUT", "/api/data", doc, token)[0], 200)
            doc["user"]["name"] = "Eva"    # más pequeño
            self.assertEqual(self.call("PUT", "/api/data", doc, token)[0], 200)
            doc["user"]["name"] = "Eva M"  # crece
            st, _, body = self.call("PUT", "/api/data", doc, token)
        self.assertEqual((st, body.get("code")), (413, "quota"))
        self.assertEqual(self.call("GET", "/api/data", token=token)[2]["data"]["user"]["name"], "Eva")

    def test_sin_cuota_por_defecto_salvo_en_el_servicio_publico(self):
        # Escritorio y servidores propios: sin cuota, como en la 2.13.1.
        # Servicio público (VERIFY_EMAIL): 5 MB. La variable manda si se define.
        import subprocess
        code = "import config; print(config.USER_MAX_BYTES)"
        def valor(**env):
            e = {k: v for k, v in os.environ.items()
                 if k not in ("NEVERRED_VERIFY_EMAIL", "NEVERRED_USER_MAX_BYTES")}
            e.update(env)
            out = subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), env=e,
                                 capture_output=True, text=True, check=True)
            return int(out.stdout.strip())
        self.assertEqual(valor(), 0)
        self.assertEqual(valor(NEVERRED_VERIFY_EMAIL="1"), 5 * 1024 * 1024)
        self.assertEqual(valor(NEVERRED_USER_MAX_BYTES="1000"), 1000)
        self.assertEqual(valor(NEVERRED_VERIFY_EMAIL="1", NEVERRED_USER_MAX_BYTES="0"), 0)


class DemoTemporalTest(Base):
    def test_cada_visitante_tiene_su_demo_y_caduca(self):
        a = self.call("POST", "/api/demo")[2]
        b = self.call("POST", "/api/demo")[2]
        self.assertNotEqual(a["user"]["id"], b["user"]["id"])
        self.assertIs(a["user"]["demo"], True)
        con = self.db()
        con.execute("UPDATE users SET created_at = created_at - ? WHERE id = ?",
                    (config.DEMO_TTL + 1, a["user"]["id"]))
        con.commit()
        con.close()
        self.call("POST", "/api/demo")
        self.assertEqual(self.call("GET", "/api/me", token=a["token"])[0], 401)
        self.assertEqual(self.call("GET", "/api/me", token=b["token"])[0], 200)
        con = self.db()
        try:
            self.assertIsNone(con.execute("SELECT id FROM users WHERE id = ?",
                                          (a["user"]["id"],)).fetchone())
            for table in schema.USER_TABLES:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM %s WHERE user_id = ?" % table,
                                             (a["user"]["id"],)).fetchone()[0], 0, table)
        finally:
            con.close()

    def test_tope_de_demos_vivas(self):
        with mock.patch.object(config, "DEMO_MAX", 0):
            self.assertEqual(self.call("POST", "/api/demo")[0], 503)

    def test_las_cuentas_normales_no_cuentan_como_demo(self):
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            user = self.register("normal@t.local")[2]["user"]
        self.assertNotIn("demo", user)


class LimpiezaTest(Base):
    def test_borra_sin_confirmar_caducadas_y_la_demo_compartida(self):
        self.register("vieja@t.local")
        self.register("reciente@t.local")
        con = self.db()
        now = int(time.time())
        con.execute("UPDATE users SET created_at = ? WHERE email = 'vieja@t.local'",
                    (now - config.VERIFY_TTL - 1,))
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Demo', 'demo@neverred.local', 'x', ?)", (now,))
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Confirmada', 'antigua@t.local', 'x', ?)", (now - 10 ** 8,))
        con.commit()
        con.close()
        self.assertEqual(accounts.sweep_now(), 2)
        con = self.db()
        left = {r[0] for r in con.execute("SELECT email FROM users")}
        con.close()
        self.assertNotIn("vieja@t.local", left)
        self.assertNotIn("demo@neverred.local", left)
        self.assertIn("reciente@t.local", left)
        self.assertIn("antigua@t.local", left, "una cuenta confirmada nunca caduca")


class MigracionTest(unittest.TestCase):
    def test_bd_de_2_13_queda_con_las_cuentas_confirmadas(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "vieja.db")
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
                    " email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
                    " created_at INTEGER NOT NULL)")
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Ana', 'ana@t.local', 'x', 1)")
        con.commit()
        con.close()
        try:
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                schema.init_db()  # idempotente
            con = sqlite3.connect(path)
            self.assertEqual(con.execute("SELECT email_verified FROM users").fetchone()[0], 1)
            cols = [r[1] for r in con.execute("PRAGMA table_info(email_verifications)")]
            self.assertIn("token_hash", cols)
            con.close()
        finally:
            for name in os.listdir(tmp):
                os.remove(os.path.join(tmp, name))
            os.rmdir(tmp)


class IdiomaTest(Base):
    """Idioma de la cuenta (2.15.0): se guarda en users.lang y los correos
    salen en él; sin idioma, todo sigue en español como antes."""

    def verified(self, email, lang=None):
        body = {"name": "Ana", "email": email, "password": "secreta123"}
        if lang is not None:
            body["lang"] = lang
        self.call("POST", "/api/register", body)
        self.wait_mail()
        st, _, data = self.call("POST", "/api/verify", {"token": self.link_token()})
        self.assertEqual(st, 200)
        return data

    def test_el_registro_guarda_el_idioma_y_el_correo_sale_en_el(self):
        data = self.verified("de@t.local", "de")
        self.assertEqual(self.mails[0][-1], "de")
        self.assertEqual(data["user"]["lang"], "de")
        self.assertEqual(self.call("GET", "/api/me", token=data["token"])[2]["user"]["lang"], "de")

    def test_sin_idioma_o_desconocido_todo_sigue_en_espanol(self):
        for email, lang in (("sin@t.local", None), ("xx@t.local", "xx"), ("num@t.local", 3)):
            self.mails.clear()
            data = self.verified(email, lang)
            self.assertEqual(len(self.mails[0]), 4, "sin argumento de idioma: %r" % (lang,))
            self.assertNotIn("lang", data["user"])
        con = self.db()
        self.assertEqual({r[0] for r in con.execute(
            "SELECT lang FROM users WHERE email IN ('sin@t.local', 'xx@t.local', 'num@t.local')")}, {""})
        con.close()

    def test_cambiar_el_idioma_sin_tocar_el_nombre(self):
        token = self.verified("cambia@t.local")["token"]
        st, _, data = self.call("PUT", "/api/me", {"lang": "ja"}, token=token)
        self.assertEqual((st, data["user"]["lang"], data["user"]["name"]), (200, "ja", "Ana"))
        st, _, data = self.call("PUT", "/api/me", {"lang": "klingon"}, token=token)
        self.assertEqual((st, data["error"]), (400, "Idioma no disponible."))
        self.assertEqual(self.call("PUT", "/api/me", {"lang": ""}, token=token)[0], 400)
        # Renombrar sigue igual y no toca el idioma.
        st, _, data = self.call("PUT", "/api/me", {"name": "Bea"}, token=token)
        self.assertEqual((st, data["user"]["name"], data["user"]["lang"]), (200, "Bea", "ja"))
        self.assertEqual(self.call("PUT", "/api/me", {}, token=token)[0], 400)
        self.assertEqual(self.call("PUT", "/api/me", {"lang": "fr"})[0], 401)

    def test_la_recuperacion_usa_el_idioma_de_la_cuenta(self):
        token = self.verified("olvida@t.local", "ru")["token"]
        self.assertEqual(self.call("PUT", "/api/me", {"lang": "it"}, token=token)[0], 200)
        self.mails.clear()
        ratelimit._rate.clear()
        self.assertEqual(self.call("POST", "/api/reset-request", {"email": "olvida@t.local"})[0], 200)
        self.wait_mail()
        self.assertEqual((self.mails[0][0], self.mails[0][-1]), ("reset", "it"))

    def test_textos_de_los_correos(self):
        # El español es exactamente el de 2.14.
        self.assertEqual(mail.mail_i18n.message("reset", "es", ttl="1 hora", link="L"), (
            "NeverRed: recupera tu contraseña",
            "Hola,\n\nPide cambiar tu contraseña en NeverRed (caduca en 1 hora):\nL\n\n"
            "Si no fuiste tú, ignora este correo.\n"))
        self.assertEqual(mail.ttl_text(3600), "1 hora")
        self.assertEqual(mail.ttl_text(172800, "en"), "2 days")
        self.assertEqual(mail.ttl_text(3 * 3600, "ru"), "3 часа")
        self.assertEqual(mail.ttl_text(5 * 3600, "ru"), "5 часов")
        self.assertEqual(mail.ttl_text(21 * 86400, "ru"), "21 день")
        self.assertEqual(mail.mail_i18n.lang_of("xx"), "es")
        for lang in mail.mail_i18n.LANGS:
            for kind in ("reset", "verify", "existing", "inactive"):
                subject, body = mail.mail_i18n.message(kind, lang, ttl="T", link="LINK", date="D")
                self.assertTrue(subject.startswith("NeverRed"), (lang, kind))
                self.assertIn("LINK", body, (lang, kind))
        self.assertEqual(mail.lang_args("es"), ())
        self.assertEqual(mail.lang_args(""), ())
        self.assertEqual(mail.lang_args("de"), ("de",))


class MigracionIdiomaTest(unittest.TestCase):
    def test_bd_de_2_14_gana_la_columna_lang_vacia(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "vieja.db")
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
                    " email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
                    " created_at INTEGER NOT NULL)")
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Ana', 'ana@t.local', 'x', 1)")
        con.commit()
        con.close()
        try:
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                schema.init_db()  # idempotente
            con = sqlite3.connect(path)
            self.assertEqual(con.execute("SELECT name, lang FROM users").fetchone(), ("Ana", ""))
            con.close()
        finally:
            for name in os.listdir(tmp):
                os.remove(os.path.join(tmp, name))
            os.rmdir(tmp)


if __name__ == "__main__":
    unittest.main()
