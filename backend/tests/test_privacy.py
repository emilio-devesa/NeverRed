"""Privacidad y aspectos legales (fase 3 de 2.14.0): aceptación de las
condiciones (S-49), cuentas inactivas (D-94) y claves de Mercado cifradas
(S-47).

Servidor local y BD temporal; ningún correo sale: los envíos se capturan.
"""
import contextlib
import http.client
import io
import json
import os
import re
import sqlite3
import stat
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
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-pruebas-de-neverred-0123456789"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts  # noqa: E402
import config  # noqa: E402
import mail  # noqa: E402
import market  # noqa: E402
import ratelimit  # noqa: E402
import schema  # noqa: E402
import secretbox  # noqa: E402
import server  # noqa: E402

DAY = 86400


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

        def capture(kind):
            def send(to, *args):
                self.mails.append((kind, to) + args)
            return send
        for name, kind in (("_send_verify_email", "verify"), ("_send_existing_email", "existing"),
                           ("_send_reset_email", "reset")):
            p = mock.patch.object(mail, name, capture(kind))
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
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, data

    def db(self):
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        return con

    def make_user(self, email, **cols):
        """Cuenta confirmada creada como en un servidor sin verificación."""
        with mock.patch.object(config, "VERIFY_EMAIL", False), \
                mock.patch.object(config, "TERMS_REQUIRED", False):
            st, data = self.call("POST", "/api/register",
                                 {"name": "Ana", "email": email, "password": "secreta123"})
        self.assertEqual(st, 201)
        if cols:
            con = self.db()
            for col, value in cols.items():
                con.execute("UPDATE users SET %s = ? WHERE email = ?" % col, (value, email))
            con.commit()
            con.close()
        return data["token"]

    def login(self, email):
        return self.call("POST", "/api/login", {"email": email, "password": "secreta123"})


class Publico(Base):
    """Servicio público: confirmación del correo y condiciones obligatorias."""

    def setUp(self):
        super().setUp()
        for name in ("VERIFY_EMAIL", "TERMS_REQUIRED"):
            p = mock.patch.object(config, name, True)
            p.start()
            self.addCleanup(p.stop)


class CondicionesTest(Publico):
    def link(self, email):
        """Pide la cuenta y devuelve el enlace del correo. Las condiciones no se
        aceptan aquí, sino al abrirlo: quien pide la cuenta puede ser otro (S-51)."""
        self.mails.clear()
        st, data = self.call("POST", "/api/register", {"email": email, "terms": config.TERMS_VERSION})
        self.assertEqual((st, data), (202, {"pending": True}))
        deadline = time.time() + 5
        while not self.mails and time.time() < deadline:
            time.sleep(0.02)
        return self.mails[0][2].split("#verify=", 1)[1]

    def confirm(self, token, **extra):
        return self.call("POST", "/api/verify",
                         dict({"token": token, "name": "Ana", "password": "secreta123"}, **extra))

    def row(self, email):
        con = self.db()
        row = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        con.close()
        return row

    def test_crear_la_cuenta_exige_aceptar_la_version_vigente(self):
        token = self.link("sin@t.local")
        for extra in ({}, {"terms": True}, {"terms": "1"}, {"terms": 0},
                      {"terms": config.TERMS_VERSION + 1}):
            st, data = self.confirm(token, **extra)
            self.assertEqual((st, data.get("code")), (400, "terms"), extra)
            row = self.row("sin@t.local")
            self.assertEqual((row["email_verified"], row["password_hash"], row["terms_version"]),
                             (0, "", 0), "sin aceptar no hay cuenta")
        self.assertEqual(self.confirm(token, terms=config.TERMS_VERSION)[0], 200)

    def test_se_guardan_la_version_y_la_fecha(self):
        before = int(time.time())
        st, data = self.confirm(self.link("acepta@t.local"), terms=config.TERMS_VERSION)
        self.assertEqual(st, 200)
        self.assertNotIn("terms_required", data["user"])
        con = self.db()
        row = con.execute("SELECT terms_version, terms_at FROM users"
                          " WHERE email = 'acepta@t.local'").fetchone()
        con.close()
        self.assertEqual(row["terms_version"], config.TERMS_VERSION)
        self.assertGreaterEqual(row["terms_at"], before)

    def test_quien_no_las_acepto_las_ve_al_entrar_y_las_acepta(self):
        self.make_user("antigua@t.local")
        st, data = self.login("antigua@t.local")
        self.assertEqual(st, 200)
        self.assertEqual(data["user"]["terms_required"], config.TERMS_VERSION)
        token = data["token"]
        self.assertEqual(self.call("GET", "/api/me", token=token)[1]["user"]["terms_required"],
                         config.TERMS_VERSION)
        self.assertEqual(self.call("POST", "/api/terms", {"version": config.TERMS_VERSION + 1},
                                   token=token)[0], 409)
        self.assertEqual(self.call("POST", "/api/terms", {"version": True}, token=token)[0], 409)
        self.assertEqual(self.call("POST", "/api/terms", {"version": config.TERMS_VERSION})[0], 401)
        st, data = self.call("POST", "/api/terms", {"version": config.TERMS_VERSION}, token=token)
        self.assertEqual(st, 200)
        self.assertNotIn("terms_required", data["user"])
        self.assertNotIn("terms_required", self.call("GET", "/api/me", token=token)[1]["user"])
        con = self.db()
        row = con.execute("SELECT terms_version, terms_at FROM users"
                          " WHERE email = 'antigua@t.local'").fetchone()
        con.close()
        self.assertEqual(row["terms_version"], config.TERMS_VERSION)
        self.assertGreater(row["terms_at"], 0)

    def test_una_version_nueva_se_pide_otra_vez(self):
        self.make_user("al-dia@t.local", terms_version=config.TERMS_VERSION, terms_at=1)
        self.assertNotIn("terms_required", self.login("al-dia@t.local")[1]["user"])
        with mock.patch.object(config, "TERMS_VERSION", config.TERMS_VERSION + 1):
            self.assertEqual(self.login("al-dia@t.local")[1]["user"]["terms_required"],
                             config.TERMS_VERSION)

    def test_la_demo_no_las_pide(self):
        st, data = self.call("POST", "/api/demo")
        self.assertEqual(st, 200)
        self.assertNotIn("terms_required", data["user"])

    def test_health_publica_la_version(self):
        self.assertEqual(self.call("GET", "/api/health")[1]["terms"], config.TERMS_VERSION)


class SinCondicionesTest(Base):
    """App de escritorio y servidores propios: nada cambia."""

    def test_no_se_piden_ni_se_publican(self):
        self.make_user("escritorio@t.local")
        self.assertNotIn("terms_required", self.login("escritorio@t.local")[1]["user"])
        self.assertEqual(self.call("GET", "/api/health")[1]["terms"], 0)


class PaginasLegalesTest(Base):
    def test_se_sirven_con_la_csp_estricta(self):
        for page in ("/privacidad.html", "/condiciones.html"):
            con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            con.request("GET", page)
            res = con.getresponse()
            body = res.read().decode()
            con.close()
            self.assertEqual(res.status, 200, page)
            self.assertIn("text/html", res.headers["Content-Type"])
            csp = res.headers["Content-Security-Policy"]
            self.assertIn("script-src 'self'", csp)
            self.assertNotIn("unsafe-inline", csp)
            # Solo el tema claro u oscuro (lib/theme.js) y el idioma
            # (js/i18n/legal.mjs, 2.15.0), de este origen; nada en línea.
            scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", body, re.S)
            self.assertEqual(re.findall(r"<script\b[^>]*>", body),
                             ['<script src="lib/theme.js">',
                              '<script type="module" src="js/i18n/legal.mjs">'],
                             "solo lib/theme.js y js/i18n/legal.mjs")
            self.assertEqual(scripts, ["", ""], "sin JS en línea")
            self.assertNotIn("style=", body, "la CSP no admite estilos en línea")


# Datos inventados de quien presta el servicio.
LEGAL = {"url": "https://libro.example", "name": "Ana & Cía <S.L.>", "id": "B00000000",
         "address": "Calle Mayor, 1, Madrid", "contact": "privacidad@libro.example",
         "hosting": "Proveedor A, Francia", "mail": "Proveedor B, España",
         "ip_days": "30", "backup_days": "14"}


class DatosDelServicioTest(Base):
    """W-21: lo que los textos legales dicen de quien presta el servicio está en la
    configuración, no en el código."""

    def page(self, file, **legal):
        with mock.patch.dict(config.LEGAL, dict(dict.fromkeys(config.LEGAL, ""), **legal)):
            con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            con.request("GET", "/" + file)
            res = con.getresponse()
            body = res.read().decode("utf-8")
            con.close()
        return body, res.headers["ETag"]

    def test_sin_datos_se_ven_los_huecos(self):
        used = set()
        for name in ("privacidad.html", "condiciones.html"):
            with open(os.path.join(config.BASE_DIR, name), encoding="utf-8") as f:
                self.assertEqual(self.page(name)[0], f.read())
            used.update(re.findall(r'data-legal="(\w+)">\[', self.page(name)[0]))
        self.assertEqual(used, set(config.LEGAL_VARS))

    def test_con_los_datos_no_queda_ninguno(self):
        text = {}
        for name in ("privacidad.html", "condiciones.html"):
            body, etag = self.page(name, **LEGAL)
            self.assertNotIn("data-legal", body)
            self.assertNotIn('class="todo"', body)
            self.assertNotEqual(etag, self.page(name)[1], "el navegador se quedaría con la anterior")
            text[name] = " ".join(re.sub(r"<[^>]+>", "", body.split("<main", 1)[1]).split())
            self.assertNotRegex(text[name], r"\[|\]")
        self.assertIn("Ana &amp; Cía &lt;S.L.&gt;, con NIF B00000000 y domicilio en Calle Mayor, 1, Madrid. "
                      "Contacto para cualquier asunto de privacidad: privacidad@libro.example.",
                      text["privacidad.html"])
        for part in ("el servicio NeverRed de https://libro.example, para qué",
                     "guarda la dirección IP de cada visita durante 30 días.",
                     "Las copias de seguridad del servidor se conservan 14 días;",
                     "Alojamiento: Proveedor A, Francia.", "Envío de correos: Proveedor B, España.",
                     "escribe a privacidad@libro.example."):
            self.assertIn(part, text["privacidad.html"])
        self.assertIn("NeverRed, en https://libro.example, lo presta Ana &amp; Cía &lt;S.L.&gt;, con NIF "
                      "B00000000. Contacto: privacidad@libro.example.", text["condiciones.html"])

    def test_si_no_se_registran_las_visitas_no_se_dice(self):
        for days, said in (("0", False), ("7", True), ("", True)):
            body = self.page("privacidad.html", **dict(LEGAL, ip_days=days))[0]
            self.assertEqual("Registro del servidor web" in body, said, days)
            self.assertIn("no se guarda en la base de datos.</li>", body)


class ActividadTest(Base):
    def test_entrar_y_usar_la_sesion_actualizan_la_actividad(self):
        token = self.make_user("activa@t.local", last_active=5)
        self.login("activa@t.local")
        con = self.db()
        first = con.execute("SELECT last_active FROM users WHERE email = 'activa@t.local'"
                            ).fetchone()[0]
        self.assertGreater(first, time.time() - 60)
        # Un día después, usar la sesión basta.
        con.execute("UPDATE users SET last_active = ? WHERE email = 'activa@t.local'",
                    (first - DAY,))
        con.commit()
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 200)
        again = con.execute("SELECT last_active FROM users WHERE email = 'activa@t.local'"
                            ).fetchone()[0]
        con.close()
        self.assertGreater(again, first - DAY)


class InactivasTest(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(config, "INACTIVE_DAYS", 730)
        p.start()
        self.addCleanup(p.stop)
        self.warned = []
        self.now = int(time.time())
        # Cada prueba parte sin cuentas: los recuentos no dependen de las demás. La primera
        # es administradora y esas no se borran (N-21), así que va una aparte.
        con = schema.db()
        con.execute("DELETE FROM users")
        con.commit()
        con.close()
        self.make_user("quien-administra@t.local")

    def send(self, to, link, delete_at):
        self.warned.append((to, link, delete_at))

    def sweep(self, now, send=None):
        con = schema.db()
        try:
            return accounts.sweep_inactive(con, now, send or self.send)
        finally:
            con.close()

    def exists(self, email):
        con = self.db()
        row = con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        con.close()
        return row is not None

    def test_aviso_y_borrado_tras_el_plazo(self):
        old = self.now - 731 * DAY
        self.make_user("dormida@t.local", last_active=old)
        self.make_user("reciente@t.local", last_active=self.now - 600 * DAY)
        self.assertEqual(self.sweep(self.now), (1, 0))
        self.assertEqual([w[0] for w in self.warned], ["dormida@t.local"])
        self.assertEqual(self.warned[0][2], self.now + config.INACTIVE_GRACE * DAY)
        self.assertEqual(self.sweep(self.now + DAY), (0, 0), "un solo aviso")
        later = self.now + config.INACTIVE_GRACE * DAY - 1
        self.assertEqual(self.sweep(later), (0, 0), "dentro del plazo no se borra")
        self.assertTrue(self.exists("dormida@t.local"))
        self.assertEqual(self.sweep(self.now + config.INACTIVE_GRACE * DAY), (0, 1))
        self.assertFalse(self.exists("dormida@t.local"))
        self.assertTrue(self.exists("reciente@t.local"))

    def test_entrar_tras_el_aviso_la_salva(self):
        self.make_user("vuelve@t.local", last_active=self.now - 800 * DAY)
        self.sweep(self.now)
        self.assertEqual(self.login("vuelve@t.local")[0], 200)
        self.assertEqual(self.sweep(int(time.time()) + config.INACTIVE_GRACE * DAY + 1), (0, 0))
        self.assertTrue(self.exists("vuelve@t.local"))

    def test_volver_durante_la_limpieza_la_salva(self):
        """D-104: se borraba de una lista leída antes, sin mirar si alguien había vuelto."""
        for name in ("primera", "segunda"):
            self.make_user(name + "@t.local", last_active=self.now - 800 * DAY)
        self.sweep(self.now)
        erase, erased = schema.erase_user, []

        def erase_and_return(con, user_id, email):
            erase(con, user_id, email)
            con.commit()
            erased.append(email)
            if len(erased) == 1:  # mientras tanto, la otra persona entra
                other = "segunda@t.local" if email == "primera@t.local" else "primera@t.local"
                self.assertEqual(self.login(other)[0], 200)
        with mock.patch.object(accounts, "erase_user", erase_and_return):
            self.assertEqual(self.sweep(self.now + config.INACTIVE_GRACE * DAY), (0, 1))
        self.assertEqual(len(erased), 1)

    def test_sin_aviso_enviado_no_se_borra(self):
        self.make_user("sin-correo@t.local", last_active=self.now - 800 * DAY)

        def broken(*args):
            raise OSError("SMTP caído")
        self.assertEqual(self.sweep(self.now, broken), (0, 0))
        self.assertEqual(self.sweep(self.now + 400 * DAY, broken), (0, 0))
        self.assertTrue(self.exists("sin-correo@t.local"))
        con = self.db()
        self.assertEqual(con.execute("SELECT inactive_warned FROM users"
                                     " WHERE email = 'sin-correo@t.local'").fetchone()[0], 0)
        con.close()

    def test_ni_demos_ni_cuentas_sin_confirmar(self):
        st, data = self.call("POST", "/api/demo")
        con = self.db()
        con.execute("UPDATE users SET last_active = 1 WHERE id = ?", (data["user"]["id"],))
        con.execute("INSERT INTO users (name, email, password_hash, created_at, email_verified,"
                    " last_active) VALUES ('X', 'pendiente@t.local', 'x', ?, 0, 1)", (self.now,))
        con.commit()
        con.close()
        self.sweep(self.now)
        self.assertNotIn("pendiente@t.local", [w[0] for w in self.warned])
        self.assertFalse([w for w in self.warned if w[0].endswith("demo.neverred.invalid")])

    def test_desactivado_por_defecto(self):
        self.make_user("nunca@t.local", last_active=1)
        with mock.patch.object(config, "INACTIVE_DAYS", 0):
            self.assertEqual(self.sweep(self.now + 10 ** 9), (0, 0))
        self.assertEqual(self.warned, [])

    def test_el_correo_dice_la_fecha_del_borrado(self):
        sent = []
        with mock.patch.object(mail, "_send", lambda *a: sent.append(a)):
            mail._send_inactive_email("ana@t.local", "https://ejemplo.invalid/", 86400 * 365)
        self.assertIn("01/01/1971", sent[0][2])
        self.assertIn("https://ejemplo.invalid/", sent[0][2])


class ArranqueTest(unittest.TestCase):
    def test_inactivas_exige_correo(self):
        with mock.patch.object(config, "VERIFY_EMAIL", False), \
                mock.patch.object(config, "INACTIVE_DAYS", 730):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NEVERRED_SMTP_HOST", None)
                with self.assertRaises(SystemExit):
                    config.check_public_setup()
            with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.ejemplo.invalid",
                                              "NEVERRED_APP_URL": "https://ejemplo.invalid"}):
                config.check_public_setup()
        with mock.patch.object(config, "INACTIVE_DAYS", -1):
            with self.assertRaises(SystemExit):
                config.check_public_setup()

    def test_avisa_de_los_datos_legales_que_faltan(self):
        """W-21: un servicio público tiene que decir quién lo presta."""
        def start(verify=True, **changes):
            out = io.StringIO()
            with mock.patch.dict(config.LEGAL, dict(LEGAL, **changes)), \
                    mock.patch.object(config, "VERIFY_EMAIL", verify), \
                    mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.example.invalid",
                                                 "NEVERRED_APP_URL": "https://libro.example",
                                                 "NEVERRED_TRUST_PROXY": "1"}), \
                    contextlib.redirect_stdout(out):
                config.check_public_setup()
            return out.getvalue()
        self.assertEqual(start(), "")
        self.assertEqual(start(ip_days="0"), "", "0 es que no se registran")
        said = start(name="", backup_days="")
        self.assertIn("NEVERRED_LEGAL_NAME, NEVERRED_LEGAL_BACKUP_DAYS.", said)
        self.assertEqual(start(verify=False, name=""), "", "un servidor propio no los necesita")
        for days in ("-1", "14 días", "1.5"):
            with self.assertRaises(SystemExit) as stop:
                start(backup_days=days)
            self.assertIn("NEVERRED_LEGAL_BACKUP_DAYS", str(stop.exception))


class SecretboxTest(unittest.TestCase):
    def tearDown(self):
        secretbox.reset()

    def test_ida_y_vuelta_y_manipulacion(self):
        token = secretbox.encrypt("ABCDEFGH12345678")
        self.assertTrue(token.startswith("v1:"))
        self.assertNotIn("ABCDEFGH", token)
        self.assertNotEqual(token, secretbox.encrypt("ABCDEFGH12345678"), "nonce aleatorio")
        self.assertEqual(secretbox.decrypt(token), "ABCDEFGH12345678")
        raw = bytearray(secretbox.base64.urlsafe_b64decode(token[3:]))
        for pos in (0, secretbox.NONCE_LEN, len(raw) - 1):  # nonce, cifrado, etiqueta
            bad = bytearray(raw)
            bad[pos] ^= 1
            self.assertIsNone(secretbox.decrypt(
                "v1:" + secretbox.base64.urlsafe_b64encode(bytes(bad)).decode()))
        for junk in ("ABCDEFGH12345678", "v1:", "v1:!!!", "v1:" + "A" * 8, None, 5):
            self.assertIsNone(secretbox.decrypt(junk))

    def test_otra_clave_no_descifra(self):
        token = secretbox.encrypt("ABCDEFGH12345678")
        with mock.patch.dict(os.environ, {"NEVERRED_SECRET_KEY": "otra-clave-distinta-" + "z" * 20}):
            secretbox.reset()
            self.assertIsNone(secretbox.decrypt(token))

    def test_clave_de_entorno_corta(self):
        with mock.patch.dict(os.environ, {"NEVERRED_SECRET_KEY": "corta"}):
            secretbox.reset()
            with self.assertRaises(secretbox.SecretKeyError):
                secretbox.encrypt("x")

    def test_fichero_junto_a_la_bd(self):
        tmp = tempfile.mkdtemp()
        try:
            env = dict(os.environ)
            env.pop("NEVERRED_SECRET_KEY")
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(secretbox, "DB_PATH", os.path.join(tmp, "neverred.db")):
                secretbox.reset()
                token = secretbox.encrypt("ABCDEFGH12345678")
                path = os.path.join(tmp, "secret.key")
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                secretbox.reset()  # otro arranque: lee el mismo fichero
                self.assertEqual(secretbox.decrypt(token), "ABCDEFGH12345678")
                # Dañado, vacío o recortado no sirve de clave (S-57), y no se pisa.
                for bad in ("no es hexadecimal\n", "", " \n", "00" * 15):
                    with open(path, "w") as f:
                        f.write(bad)
                    secretbox.reset()
                    self.assertIsNone(secretbox.decrypt(token), bad)
                    with self.assertRaises(secretbox.SecretKeyError, msg=bad):
                        secretbox.encrypt("x")
                    with open(path) as f:
                        self.assertEqual(f.read(), bad)
        finally:
            for name in os.listdir(tmp):
                os.remove(os.path.join(tmp, name))
            os.rmdir(tmp)

    def test_aviso_al_arrancar(self):
        """S-57: el servidor arranca igual, dice qué pasa y no crea la clave antes de tiempo."""
        said = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(secretbox, "DB_PATH", os.path.join(tmp, "neverred.db")), \
                mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            env = {k: v for k, v in os.environ.items() if k != "NEVERRED_SECRET_KEY"}
            with mock.patch.dict(os.environ, env, clear=True):
                secretbox.reset()
                secretbox.check()
                self.assertEqual((said, os.listdir(tmp)), ([], []))
                open(os.path.join(tmp, "secret.key"), "w").close()
                secretbox.check()
            self.assertEqual(len(said), 1)
            self.assertIn("la contabilidad no se ve afectada", said[0])
            with mock.patch.dict(os.environ, {"NEVERRED_SECRET_KEY": "corta"}):
                secretbox.check()
            self.assertIn("NEVERRED_SECRET_KEY", said[1])

    def test_fichero_fuera_del_repositorio(self):
        tmp = tempfile.mkdtemp()
        try:
            env = dict(os.environ)
            env.pop("NEVERRED_SECRET_KEY")
            env["NEVERRED_SECRET_KEY_FILE"] = os.path.join(tmp, "secret.key")
            db_dir = os.path.join(tmp, "datos")
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(secretbox, "DB_PATH", os.path.join(db_dir, "neverred.db")):
                secretbox.reset()
                token = secretbox.encrypt("ABCDEFGH12345678")
                self.assertEqual(os.listdir(tmp), ["secret.key"], "se creó junto a la BD")
                secretbox.reset()
                self.assertEqual(secretbox.decrypt(token), "ABCDEFGH12345678")
                # Carpeta inexistente: error claro, no una clave en otro sitio.
                os.environ["NEVERRED_SECRET_KEY_FILE"] = os.path.join(tmp, "no-existe", "k")
                secretbox.reset()
                with self.assertRaises(secretbox.SecretKeyError):
                    secretbox.encrypt("x")
        finally:
            os.remove(os.path.join(tmp, "secret.key"))
            os.rmdir(tmp)


class ClaveMercadoTest(Base):
    def test_se_guarda_cifrada_y_se_usa_en_claro(self):
        self.make_user("mercado@t.local")
        con = self.db()
        uid = con.execute("SELECT id FROM users WHERE email = 'mercado@t.local'").fetchone()[0]
        con.close()
        self.assertTrue(market.set_user_market_key(uid, "ABCDEFGH12345678"))
        con = self.db()
        stored = con.execute("SELECT api_key FROM market_keys WHERE user_id = ?",
                             (uid,)).fetchone()[0]
        self.assertTrue(stored.startswith("v1:"))
        self.assertNotIn("ABCDEFGH12345678", stored)
        self.assertEqual(market.user_market_key(uid), "ABCDEFGH12345678")
        # Ilegible (otra secret.key): cuenta como «sin clave propia».
        con.execute("UPDATE market_keys SET api_key = ? WHERE user_id = ?",
                    (stored[:-4] + "AAAA", uid))
        con.commit()
        con.close()
        with mock.patch.dict(os.environ, {"NEVERRED_ALPHA_VANTAGE_KEY": ""}):
            self.assertEqual(market.user_market_key(uid), "")

    def test_con_la_clave_del_servidor_danada(self):
        """S-57: la petición se quedaba sin respuesta. El libro no la necesita."""
        token = self.make_user("danada@t.local")
        self.addCleanup(secretbox.reset)
        with mock.patch.dict(os.environ, {"NEVERRED_SECRET_KEY": "corta"}):
            secretbox.reset()
            st, data = self.call("POST", "/api/market/key", {"key": "ABCDEFGH12345678"}, token=token)
            self.assertEqual(st, 500)
            self.assertIn("No se ha guardado", data["error"])
            self.assertEqual(self.call("GET", "/api/data", token=token)[0], 200)
            # Una clave en claro de la 2.13 se queda como está hasta que haya con qué cifrarla.
            con = self.db()
            uid = con.execute("SELECT id FROM users WHERE email = 'danada@t.local'").fetchone()[0]
            con.execute("INSERT INTO market_keys (user_id, api_key) VALUES (?, 'ENCLARO12345678')", (uid,))
            con.commit()
            schema.init_db()
            kept = "SELECT api_key FROM market_keys WHERE user_id = ?"
            self.assertEqual(con.execute(kept, (uid,)).fetchone()[0], "ENCLARO12345678")
        secretbox.reset()
        schema.init_db()
        self.assertTrue(con.execute(kept, (uid,)).fetchone()[0].startswith("v1:"))
        con.close()


class MigracionTest(unittest.TestCase):
    def test_bd_de_2_13(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "vieja.db")
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
                    " email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,"
                    " created_at INTEGER NOT NULL)")
        con.execute("CREATE TABLE market_keys (user_id INTEGER PRIMARY KEY REFERENCES users(id)"
                    " ON DELETE CASCADE, api_key TEXT NOT NULL DEFAULT '')")
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Ana', 'ana@t.local', 'x', 1)")
        con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                    " VALUES ('Luis', 'luis@t.local', 'x', 1)")
        con.execute("INSERT INTO market_keys VALUES (1, 'ABCDEFGH12345678')")
        con.execute("INSERT INTO market_keys VALUES (2, '')")
        con.commit()
        con.close()
        before = int(time.time())
        try:
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                con = sqlite3.connect(path)
                first = con.execute("SELECT api_key FROM market_keys WHERE user_id = 1"
                                    ).fetchone()[0]
                con.close()
                schema.init_db()  # idempotente: no cifra dos veces
            con = sqlite3.connect(path)
            con.row_factory = sqlite3.Row
            rows = con.execute("SELECT * FROM users ORDER BY id").fetchall()
            keys = [r[0] for r in con.execute("SELECT api_key FROM market_keys ORDER BY user_id")]
            con.close()
            for row in rows:
                self.assertEqual((row["terms_version"], row["terms_at"], row["inactive_warned"]),
                                 (0, 0, 0))
                self.assertGreaterEqual(row["last_active"], before,
                                        "la inactividad cuenta desde la actualización")
            self.assertEqual(keys[0], first)
            self.assertEqual(secretbox.decrypt(keys[0]), "ABCDEFGH12345678")
            self.assertEqual(keys[1], "")
        finally:
            for name in os.listdir(tmp):
                os.remove(os.path.join(tmp, name))
            os.rmdir(tmp)


if __name__ == "__main__":
    unittest.main()
