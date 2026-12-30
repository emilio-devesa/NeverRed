"""Avisos por correo al titular de la cuenta (N-11): un cambio en su seguridad o un acceso
desde un navegador que no se conocía. Y cambiar ese correo (N-12).

Servidor local y BD temporal; los correos se capturan. Cada «navegador» de las pruebas guarda
sus cookies, como uno de verdad.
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
from http.cookies import SimpleCookie
from unittest import mock

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
os.environ["NEVERRED_FAST_HASH"] = "1"
# Clave de secretbox fija: sin ella crearía secret.key en la carpeta temporal.
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-prueba-" + "x" * 24

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND)
import mail  # noqa: E402
import mail_i18n  # noqa: E402
import ratelimit  # noqa: E402
import routes_auth  # noqa: E402
import schema  # noqa: E402
import server  # noqa: E402
import twofactor  # noqa: E402

PASSWORD = "secreta123"
FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0"


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_tmp.name + suffix)
        except OSError:
            pass


class Browser:
    """Un navegador: manda su User-Agent y guarda las cookies que le dan."""

    def __init__(self, test, agent=FIREFOX):
        self.test, self.agent, self.cookies = test, agent, {}

    def call(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.test.port, timeout=20)
        sent = {"Content-Type": "application/json", "User-Agent": self.agent}
        if self.cookies:
            sent["Cookie"] = "; ".join("%s=%s" % (k, c.value) for k, c in self.cookies.items())
        con.request(method, path, json.dumps(body) if body is not None else None,
                    dict(sent, **(headers or {})))
        res = con.getresponse()
        data = json.loads(res.read())
        for line in res.headers.get_all("Set-Cookie") or ():
            for name, cookie in SimpleCookie(line).items():
                self.cookies[name] = cookie
                if cookie["max-age"] == "0":
                    del self.cookies[name]
        con.close()
        return res.status, data

    def close(self):
        """Se cierra: solo quedan las cookies que tienen plazo."""
        self.cookies = {k: c for k, c in self.cookies.items() if c["max-age"]}

    def login(self, name="ana", password=PASSWORD, **extra):
        return self.call("POST", "/api/login",
                         dict({"email": name + "@t.local", "password": password}, **extra))[0]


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
        for table in schema.USER_TABLES + ("audit_log", "users"):
            self.sql("DELETE FROM " + table)
        self.sent = []
        for p in (mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.example.invalid"}),
                  mock.patch.object(mail, "APP_URL", "https://libro.example"),
                  mock.patch.object(mail, "_send", lambda to, subject, text, what:
                                    self.sent.append((to, subject, text)))):
            p.start()
            self.addCleanup(p.stop)
        self.ana = self.register("ana")

    def register(self, name, agent=FIREFOX, **extra):
        browser = Browser(self, agent)
        st, data = browser.call("POST", "/api/register", dict(
            {"name": name.title(), "email": name + "@t.local", "password": PASSWORD}, **extra))
        self.assertEqual(st, 201, data)
        return browser

    def sql(self, query, *args):
        con = sqlite3.connect(_tmp.name, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute(query, args).fetchall()
            con.commit()
            return rows
        finally:
            con.close()

    def mails(self, n):
        """Los `n` correos nuevos, y ninguno más."""
        deadline = time.time() + 5
        while len(self.sent) < n and time.time() < deadline:
            time.sleep(0.01)
        time.sleep(0.05)
        self.assertEqual([m[:2] for m in self.sent][n:], [])
        self.assertEqual(len(self.sent), n)
        got, self.sent[:] = list(self.sent), []
        return got


class DispositivoTest(Base):
    def test_avisa_solo_desde_un_navegador_nuevo(self):
        self.assertEqual((self.mails(0), self.ana.login()), ([], 200))
        self.mails(0)  # ni al crear la cuenta ni al volver a entrar desde el mismo
        other = Browser(self)  # el mismo programa y el mismo sistema: por el nombre no se vería
        self.assertEqual(other.login(), 200)
        [(to, subject, text)] = self.mails(1)
        self.assertEqual((to, subject), ("ana@t.local", "NeverRed: acceso desde un navegador nuevo"))
        self.assertRegex(text, r"\nFirefox · Windows, %s \d\d:\d\d UTC\n" % time.strftime("%d/%m/%Y", time.gmtime()))
        self.assertIn("https://libro.example/\n", text)
        self.assertEqual(other.login(), 200)
        self.mails(0)

    def test_fallar_la_contrasena_no_lo_da_por_conocido(self):
        other = Browser(self)
        self.assertEqual(other.login(password="otra-cosa-9"), 401)
        self.assertEqual((self.mails(0), other.cookies), ([], {}))
        other.login()
        self.mails(1)

    def test_la_cookie(self):
        cookie = self.ana.cookies["nr_device"]
        self.assertEqual((cookie["max-age"], cookie["samesite"], cookie["path"], cookie["httponly"]),
                         (str(365 * 86400), "Lax", "/", True))
        self.assertRegex(cookie.value, r"^[\w-]{43}$")
        cookie["max-age"] = "60"  # el año se cuenta desde la última vez que se entra
        self.ana.login()
        self.assertEqual(self.ana.cookies["nr_device"]["max-age"], str(365 * 86400))
        self.ana.call("POST", "/api/logout", {})
        self.assertEqual(list(self.ana.cookies), ["nr_device"], "cerrar la sesión no lo olvida")
        # Con HTTPS, con el nombre que otro subdominio no puede poner (S-60).
        proxy = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.7"}
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            safe = Browser(self)
            safe.call("POST", "/api/login", {"email": "ana@t.local", "password": PASSWORD}, proxy)
        self.assertEqual(sorted(safe.cookies), ["__Host-nr_device", "__Host-nr_session"])
        self.assertTrue(safe.cookies["__Host-nr_device"]["secure"])

    def test_sin_recuerdame_no_queda_nada_al_cerrar(self):
        """S-61: en un equipo prestado, cada vez es un navegador nuevo."""
        shared = Browser(self)
        for _ in range(2):
            self.assertEqual(shared.login(remember=False), 200)
            self.mails(1)
            shared.close()
            self.assertEqual(shared.cookies, {})
        # En el que ya se conocía, entrar una vez sin «Recuérdame» no lo olvida.
        self.ana.login(remember=False)
        self.ana.close()
        self.assertEqual(self.ana.login(), 200)
        self.mails(0)

    def test_dos_cuentas_en_un_navegador_no_se_relacionan(self):
        self.register("luis", remember=False)
        self.assertEqual(self.ana.login("luis"), 200)
        self.assertEqual([m[0] for m in self.mails(1)], ["luis@t.local"])
        rows = self.sql("SELECT user_id, device_hash FROM known_devices")
        self.assertEqual((len(rows), len({r["device_hash"] for r in rows})), (3, 3))
        self.assertNotIn(self.ana.cookies["nr_device"].value, str([tuple(r) for r in rows]))

    def test_un_ano_sin_entrar_lo_vuelve_nuevo(self):
        self.sql("UPDATE known_devices SET seen_at = seen_at - ?", 365 * 86400)
        self.ana.login()
        self.mails(1)
        self.assertEqual(len(self.sql("SELECT 1 FROM known_devices")), 1)

    def test_topes(self):
        """Un programa que entra sin guardar la cookie no llena ni el buzón ni la tabla."""
        with mock.patch.object(server, "MAX_DEVICES", 6):
            for _ in range(8):
                last = Browser(self, "curl/8")
                self.assertEqual(last.login(), 200)
        texts = [m[2] for m in self.mails(routes_auth.NOTICES_A_DAY)]
        self.assertRegex(texts[0], r"\n\d\d/\d\d/\d{4} \d\d:\d\d UTC\n")  # sin nombre de navegador
        known = [r["device_hash"] for r in self.sql("SELECT device_hash FROM known_devices")]
        ana = self.sql("SELECT id FROM users WHERE email = 'ana@t.local'")[0]["id"]
        self.assertEqual((len(known), [server.Handler._device_hash(ana, b.cookies["nr_device"].value) in known
                                       for b in (last, self.ana)]), (6, [True, False]), "sale el más antiguo")

    def test_sin_correo_o_en_la_demo_no_se_guarda_nada(self):
        demo = Browser(self)
        self.assertEqual(demo.call("POST", "/api/demo", {})[0], 200)
        self.assertEqual(list(demo.cookies), ["nr_session"])
        with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": ""}):
            home = self.register("luis")
            self.assertEqual((home.login("luis"), list(home.cookies)), (200, ["nr_session"]))
        self.assertEqual(len(self.sql("SELECT 1 FROM known_devices")), 1)
        self.mails(0)


class CambiosTest(Base):
    def test_cambiar_la_contrasena(self):
        phone = Browser(self, "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) Safari/604.1")
        phone.login()
        self.mails(1)
        self.assertEqual(self.ana.call("POST", "/api/password", {
            "current": PASSWORD, "new": "nueva-clave-9"})[0], 200)
        [(to, subject, text)] = self.mails(1)
        self.assertEqual((to, subject), ("ana@t.local", "NeverRed: contraseña cambiada"))
        self.assertIn("se han cerrado sus demás sesiones.\n\nSi has sido tú", text)
        # Este navegador se sigue conociendo; el otro se ha cerrado y vuelve a avisar.
        self.assertEqual(self.ana.login(password="nueva-clave-9"), 200)
        self.mails(0)
        self.assertEqual(phone.call("GET", "/api/me")[0], 401)
        phone.login(password="nueva-clave-9")
        self.assertIn("Safari · iPhone", self.mails(1)[0][2])

    def test_con_el_enlace_de_recuperacion(self):
        self.assertEqual(self.ana.call("POST", "/api/reset-request", {"email": "ana@t.local"})[0], 200)
        token = re.search(r"#reset=([\w-]+)", self.mails(1)[0][2]).group(1)
        self.assertEqual(self.ana.call("POST", "/api/reset-confirm", {
            "token": token, "new": "nueva-clave-9"})[0], 200)
        self.assertEqual([m[1] for m in self.mails(1)], ["NeverRed: contraseña cambiada"])
        self.assertEqual(self.ana.call("GET", "/api/me")[0], 401, "se cierran todas, también la de quien lo usa")
        # Quien abre el enlace en su navegador de siempre no recibe además el de acceso.
        self.assertEqual(self.ana.login(password="nueva-clave-9"), 200)
        self.mails(0)

    def test_cerrar_las_demas_sesiones_olvida_sus_navegadores(self):
        other = Browser(self)
        other.login()
        self.mails(1)
        self.assertEqual(self.ana.call("POST", "/api/sessions/rotate", {}), (200, {"ok": True, "closed": 1}))
        self.assertEqual((self.ana.login(), self.mails(0)), (200, []))
        other.login()
        self.mails(1)

    def test_la_verificacion_en_dos_pasos(self):
        self.sql("UPDATE users SET lang = 'en'")

        def act(action, **body):
            self.sql("UPDATE users SET totp_step = 0")
            st, data = self.ana.call("POST", "/api/second-factor/" + action,
                                     dict({"current": PASSWORD}, **body))
            self.assertEqual(st, 200, data)
            return data

        setup = act("setup")
        self.mails(0)  # aún no ha cambiado nada
        code = twofactor.totp(setup["secret"], int(time.time()) // 30)
        for action, body, subject in (
                ("enable", {"ticket": setup["ticket"], "code": code}, "turned on"),
                ("recovery", {"code": code}, "new recovery codes"),
                ("disable", {"code": code}, "turned off")):
            act(action, **body)
            [(to, got, text)] = self.mails(1)
            self.assertEqual(to, "ana@t.local")
            self.assertTrue(got.endswith(subject), got)
            self.assertIn("If it wasn't, change your password", text)

    def test_si_el_correo_falla_el_cambio_se_hace(self):
        with mock.patch.object(mail, "_send", side_effect=OSError("no hay ruta")), \
                mock.patch("builtins.print") as said:
            self.assertEqual(self.ana.call("POST", "/api/password", {
                "current": PASSWORD, "new": "nueva-clave-9"})[0], 200)
            time.sleep(0.1)
        self.assertIn("No se pudo enviar el correo", str(said.call_args_list))
        self.assertNotIn("ana", str(said.call_args_list), "el correo de la persona no va al registro")


class CorreoNuevoTest(Base):
    def ask(self, email="nueva@t.local", browser=None, **extra):
        return (browser or self.ana).call("POST", "/api/email", dict({"email": email, "current": PASSWORD}, **extra))

    def confirm(self, ticket, code, browser=None):
        return (browser or self.ana).call("POST", "/api/email/confirm", {"ticket": ticket, "code": code})

    def emails(self):
        return [r["email"] for r in self.sql("SELECT email FROM users ORDER BY id")]

    def test_se_confirma_en_la_direccion_nueva(self):
        self.ana.call("POST", "/api/reset-request", {"email": "ana@t.local"})
        link = re.search(r"#reset=([\w-]+)", self.mails(1)[0][2]).group(1)
        self.ana.login(password="mal-escrita")
        st, data = self.ask(" Nueva@T.local ")
        self.assertEqual((st, list(data)), (202, ["ticket"]))
        [(to, subject, text)] = self.mails(1)
        self.assertEqual((to, subject), ("nueva@t.local", "NeverRed: confirma tu correo nuevo"))
        code = re.search(r"\n(\d{6})\n", text).group(1)
        self.assertIn("caduca en 1 hora", text)
        self.assertNotIn(code, data["ticket"])
        self.assertEqual(self.emails(), ["ana@t.local"], "hasta que se confirma no cambia nada")
        wrong = "%06d" % ((int(code) + 1) % 10 ** 6)
        self.assertEqual(self.confirm(data["ticket"], wrong), (403, {
            "error": "Ese no es el código que te hemos enviado.", "code": "mail_code"}))
        st, got = self.confirm(data["ticket"], code[:3] + " " + code[3:])
        self.assertEqual((st, got["user"]["email"]), (200, "nueva@t.local"))
        # El aviso va a la dirección de antes, que es la que tiene su titular si ha sido otro.
        self.assertEqual([m[:2] for m in self.mails(1)], [("ana@t.local", "NeverRed: tu cuenta usa otro correo")])
        self.assertEqual((self.ana.call("GET", "/api/me")[0], self.ana.login(), self.ana.login("nueva")),
                         (200, 401, 200))
        self.assertEqual(self.ana.call("POST", "/api/reset-confirm", {"token": link, "new": "nueva-clave-9"})[0],
                         400, "el enlace que quedó en el buzón de antes no vale")
        log = [tuple(r) for r in self.sql("SELECT action, detail FROM audit_log WHERE action != 'register'")]
        self.assertIn(("email_change", ""), log)
        self.assertEqual(str(log).count("ana@t.local"), 1, "solo el acceso fallido de después")

    def test_pide_la_contrasena_el_codigo_y_una_direccion_que_valga(self):
        for email in ("", "sin-arroba", "a@b", "uno@t.local,otro@t.local", "x@" + server.DEMO_DOMAIN,
                      "an\u200ba@t.local"):
            self.assertEqual(self.ask(email)[1].get("error"), "Correo electrónico no válido.", email)
        self.assertEqual(self.ask("ANA@t.local")[1]["error"], "Ese ya es el correo de tu cuenta.")
        self.assertEqual(self.ask(current="otra")[0], 403)
        self.assertEqual(Browser(self).call("POST", "/api/email", {})[0], 401)
        self.assertEqual(Browser(self).call("POST", "/api/email/confirm", {})[0], 401)
        setup = self.ana.call("POST", "/api/second-factor/setup", {"current": PASSWORD})[1]
        code = twofactor.totp(setup["secret"], int(time.time()) // 30)
        self.ana.call("POST", "/api/second-factor/enable", {"ticket": setup["ticket"], "code": code})
        self.mails(1)
        self.assertEqual(self.ask()[1]["code"], "second_factor")
        self.sql("UPDATE users SET totp_step = 0")
        self.assertEqual(self.ask(code=code)[0], 202)
        self.mails(1)

    def test_una_direccion_de_otra_cuenta(self):
        """S-45: quien pregunta no sabe si la tiene; se le dice a su titular."""
        self.register("luis", lang="en")
        st, data = self.ask("luis@t.local")
        self.assertEqual((st, list(data)), (202, ["ticket"]))
        self.assertEqual([m[:2] for m in self.mails(1)],
                         [("luis@t.local", "NeverRed: you already have an account")])
        # Y si alguien se la queda entre un paso y otro, tampoco.
        st, data = self.confirm(data["ticket"], twofactor.mail_code(data["ticket"]))
        self.assertEqual((st, data["error"]), (409, "Ese correo ya es de otra cuenta de este servidor."))
        self.assertEqual(self.emails(), ["ana@t.local", "luis@t.local"])
        self.mails(0)

    def test_un_registro_sin_confirmar_no_la_bloquea(self):
        """Cualquiera puede empezar un registro con el correo de otro."""
        self.sql("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                 " VALUES ('', 'nueva@t.local', '', ?, 0)", int(time.time()))
        ticket = self.ask()[1]["ticket"]
        code = re.search(r"\n(\d{6})\n", self.mails(1)[0][2]).group(1)
        self.assertEqual(self.confirm(ticket, code)[0], 200)
        self.assertEqual(self.emails(), ["nueva@t.local"])

    def test_el_permiso_es_de_una_cuenta_caduca_y_muere_con_la_contrasena(self):
        luis = self.register("luis")
        ticket = self.ask()[1]["ticket"]
        code = twofactor.mail_code(ticket)
        self.mails(1)
        self.assertEqual(self.confirm(ticket, code, luis)[1]["code"], "ticket")
        for bad in (None, "", "email.1.1.x." + "0" * 64, ticket[:-1] + ("0" if ticket[-1] != "0" else "1")):
            self.assertEqual(self.confirm(bad, code)[1]["code"], "ticket", bad)
        with mock.patch.object(twofactor.time, "time", return_value=time.time() + mail.RESET_TTL + 1):
            row, _ = twofactor.read_ticket(schema.db(), "email", ticket)
        self.assertIsNone(row)
        self.ana.call("POST", "/api/password", {"current": PASSWORD, "new": "nueva-clave-9"})
        self.assertEqual(self.confirm(ticket, code)[1]["code"], "ticket")
        self.assertEqual(self.emails(), ["ana@t.local", "luis@t.local"])

    def test_topes(self):
        ticket = self.ask()[1]["ticket"]
        good = twofactor.mail_code(ticket)
        bad = "%06d" % ((int(good) + 1) % 10 ** 6)
        self.assertEqual([self.confirm(ticket, bad)[0] for _ in range(6)], [403] * 5 + [429])
        self.assertEqual(self.confirm(ticket, good)[0], 429)
        for _ in range(4):  # a un mismo buzón, lo mismo que con el registro
            self.assertEqual(self.ask()[0], 202)
        self.mails(ratelimit.RESET_ACCOUNT_MAX)

    def test_una_cuenta_no_puede_escribir_a_quien_quiera(self):
        """Cada petición manda un correo a la dirección que se diga: sin tope por cuenta, el
        servidor enviaría los que alguien quisiera a buzones ajenos."""
        self.register("luis")
        codes = [self.ask("buzon%d@t.local" % i)[0] for i in range(routes_auth.NOTICES_A_DAY + 2)]
        self.assertEqual(codes, [202] * routes_auth.NOTICES_A_DAY + [429] * 2)
        self.assertEqual(len({m[0] for m in self.mails(routes_auth.NOTICES_A_DAY)}), routes_auth.NOTICES_A_DAY)
        self.assertEqual(self.ask("luis@t.local")[0], 429, "tampoco a quien ya tiene cuenta")
        self.mails(0)
        self.assertEqual(self.ask("otro@t.local", current="mala")[0], 403)

    def test_sin_correo_en_el_servidor_cambia_ya(self):
        """En la app de escritorio es solo el nombre con el que se entra."""
        with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": ""}):
            self.register("luis")
            self.assertEqual(self.ask("luis@t.local")[0], 409)
            self.assertEqual(self.ask(current="otra")[0], 403)
            st, data = self.ask()
        self.assertEqual((st, data["user"]["email"]), (200, "nueva@t.local"))
        self.assertEqual(self.emails(), ["nueva@t.local", "luis@t.local"])
        self.mails(0)

    def test_eliminar_la_cuenta_tambien_avisa(self):
        self.assertEqual(self.ana.call("DELETE", "/api/account", {"current": PASSWORD})[0], 200)
        self.assertEqual([m[:2] for m in self.mails(1)], [("ana@t.local", "NeverRed: tu cuenta se ha eliminado")])


class TextosTest(unittest.TestCase):
    def test_completos_en_todos_los_idiomas(self):
        marks = {kind: sorted(re.findall(r"\{(\w+)\}", "".join(texts)))
                 for kind, texts in mail_i18n.T["es"].items()}
        for lang in mail_i18n.LANGS:
            self.assertEqual({kind: sorted(re.findall(r"\{(\w+)\}", "".join(texts)))
                              for kind, texts in mail_i18n.T[lang].items()}, marks, lang)
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", mail_i18n.OWN[lang])), ["link", "what"], lang)
            for kind in marks:
                subject, body = mail_i18n.message(kind, lang, **dict.fromkeys(
                    ("ttl", "link", "date", "access", "code"), "VALOR"))
                self.assertTrue(subject.startswith("NeverRed"), (lang, kind))
                self.assertNotRegex(body, r"[{}]", (lang, kind))
                self.assertTrue(body.endswith("\n") and not body.endswith("\n\n"), (lang, kind))

    def test_los_botones_que_citan_existen(self):
        """U-90: en portugués e italiano, un correo citaba un botón con otro nombre."""
        quoted = re.compile("«([^»]+)»|„([^“]+)“|“([^”]+)”|「([^」]+)」|\"([^\"]+)\"")
        for lang in mail_i18n.LANGS:
            table = {}
            if lang != "es":
                with open(os.path.join(os.path.dirname(_BACKEND), "js", "i18n", lang + ".json"),
                          encoding="utf-8") as f:
                    table = json.load(f)
            labels = {" ".join(table.get(es, es).split())
                      for es in ("¿Olvidaste tu contraseña?", "Administrar cuentas")}
            texts = [body for _, body in mail_i18n.T[lang].values()] + [mail_i18n.OWN[lang]]
            found = {" ".join("".join(m).split()) for text in texts for m in quoted.findall(text)}
            self.assertEqual(found, labels, lang)


if __name__ == "__main__":
    unittest.main()
