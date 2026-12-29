"""Verificación en dos pasos (N-10): códigos, acceso, acciones críticas, servidores
públicos, códigos de recuperación y arranque.

Servidor local y BD temporal; los correos se capturan. Los códigos se calculan aquí, como
haría la aplicación del móvil.
"""
import hashlib
import http.client
import json
import os
import sqlite3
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
os.environ["NEVERRED_FAST_HASH"] = "1"
# Clave de secretbox fija: sin ella crearía secret.key en la carpeta temporal.
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-prueba-" + "x" * 24

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
import auth  # noqa: E402
import config  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402
import schema  # noqa: E402
import secretbox  # noqa: E402
import server  # noqa: E402
import twofactor  # noqa: E402

PASSWORD = "secreta123"
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # «12345678901234567890» en base32
BOOK = {"user": {"name": "Ana", "currency": "EUR"}, "seq": 2, "budgets": {}, "recurring": [],
        "accounts": [{"id": "a", "code": "570", "name": "Caja", "type": "Activo", "archived": False},
                     {"id": "b", "code": "700", "name": "Ventas", "type": "Ingreso", "archived": False}],
        "entries": [{"id": "e1", "n": 1, "date": "2026-12-01", "desc": "Venta",
                     "lines": [{"accountId": "a", "debit": 10.5, "credit": 0},
                               {"accountId": "b", "debit": 0, "credit": 10.5}]}]}


def wide(code):
    """Las cifras en ancho completo, como las da un teclado japonés o chino."""
    return code.translate({ord(c): ord(c) + 0xFEE0 for c in "0123456789"})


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

    def call(self, method, path, body=None, token=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        hdrs = dict({"Content-Type": "application/json"}, **(headers or {}))
        if token:
            hdrs["Authorization"] = "Bearer " + token
        con.request(method, path, json.dumps(body) if body is not None else None, hdrs)
        res = con.getresponse()
        raw, self.headers = res.read(), res.headers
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

    def user(self, email):
        return self.sql("SELECT * FROM users WHERE email = ?", email)[0]

    def register(self, email):
        st, data = self.call("POST", "/api/register", {"name": "Ana", "email": email, "password": PASSWORD})
        self.assertEqual(st, 201, data)
        return data["token"]

    def enroll(self, email, token=None):
        """Cuenta con la verificación activada: (token, clave, códigos de recuperación)."""
        token = token or self.register(email)
        st, setup = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)
        self.assertEqual(st, 200, setup)
        st, data = self.call("POST", "/api/second-factor/enable", {
            "ticket": setup["ticket"], "code": self.code(setup["secret"])}, token)
        self.assertEqual(st, 200, data)
        return token, setup["secret"], data["recovery_codes"]

    @staticmethod
    def code(secret, shift=0):
        return twofactor.totp(secret, int(time.time()) // 30 + shift)

    def fresh(self, email, secret):
        """Un código que aún no se ha usado, sin esperar los 30 segundos."""
        self.sql("UPDATE users SET totp_step = 0 WHERE email = ?", email)
        return self.code(secret)

    def wrong(self, secret):
        """Seis cifras que no son ninguno de los códigos que valen ahora ni en un minuto."""
        good = {self.code(secret, shift) for shift in range(-3, 5)}
        return next(c for c in ("%06d" % n for n in range(20)) if c not in good)

    def login(self, email, password=PASSWORD, **extra):
        return self.call("POST", "/api/login", dict({"email": email, "password": password}, **extra))

    def ticket(self, email):
        st, data = self.login(email)
        self.assertEqual((st, data["code"]), (401, "second_factor"), data)
        return data["ticket"]


class CodigosTest(unittest.TestCase):
    def test_valores_del_rfc_6238(self):
        for now, code in ((59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
                          (1234567890, "89005924"), (2000000000, "69279037"),
                          (20000000000, "65353130")):
            self.assertEqual(twofactor.totp(RFC_SECRET, now // 30, 8), code)
            self.assertEqual(twofactor.matching_step(RFC_SECRET, code[2:], now), now // 30)

    def test_margen_de_un_periodo(self):
        now = 1700000010
        for shift, valid in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
            step = now // 30 + shift
            found = twofactor.matching_step(RFC_SECRET, twofactor.totp(RFC_SECRET, step), now)
            self.assertEqual(found, step if valid else None, shift)

    def test_seis_cifras_como_se_escriban(self):
        now = 1700000010
        good = twofactor.totp(RFC_SECRET, now // 30)
        for text in (good, good[:3] + " " + good[3:], good[:3] + "-" + good[3:], good + "\n", wide(good)):
            self.assertEqual(twofactor.matching_step(RFC_SECRET, text, now), now // 30, repr(text))
        for bad in ("", None, 7, good[:5], good + "0", " " + good[1:], "abcdef", "٣" * 6, "ñ" * 6):
            self.assertIsNone(twofactor.matching_step(RFC_SECRET, bad, now), repr(bad))

    def test_claves_y_codigos_de_recuperacion_al_azar(self):
        secrets_ = {twofactor.new_secret() for _ in range(50)}
        self.assertEqual(len(secrets_), 50)
        self.assertTrue(all(len(s) == 32 and "=" not in s for s in secrets_))


class ActivarTest(Base):
    def test_pide_la_contrasena_y_no_cambia_nada_hasta_el_codigo(self):
        token = self.register("activar@t.local")
        for body in ({}, {"current": "otra-cosa"}):
            st, data = self.call("POST", "/api/second-factor/setup", body, token)
            self.assertEqual((st, data["error"]), (403, "La contraseña no es correcta."))
        st, setup = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)
        self.assertEqual(st, 200)
        self.assertEqual(self.headers["Cache-Control"], "no-store")
        self.assertEqual(self.user("activar@t.local")["totp_secret"], "")
        self.assertNotIn(setup["secret"], setup["ticket"], "la clave viaja cifrada en el permiso")
        for code, error in ((self.wrong(setup["secret"]), "El código no es correcto"), ("", "Escribe el código")):
            st, data = self.call("POST", "/api/second-factor/enable",
                                 {"ticket": setup["ticket"], "code": code}, token)
            self.assertEqual((st, data["code"]), (403, "second_factor"))
            self.assertIn(error, data["error"])
        self.assertEqual(self.user("activar@t.local")["totp_secret"], "")
        self.assertEqual(self.login("activar@t.local")[0], 200, "sigue entrando sin código")

    def test_activada(self):
        email = "activada@t.local"
        first = self.register(email)
        other = self.login(email)[1]["token"]
        token, secret, codes = self.enroll(email, first)
        me = self.call("GET", "/api/me", token=token)[1]["user"]
        self.assertTrue(me["second_factor"])
        self.assertNotIn("second_factor_ask", me)
        # Las demás sesiones se cierran: quien entró solo con la contraseña se queda fuera.
        self.assertEqual(self.call("GET", "/api/me", token=other)[0], 401)
        # La clave se guarda cifrada y, de los códigos, solo la huella.
        row = self.user(email)
        self.assertTrue(row["totp_secret"].startswith("v1:"))
        self.assertEqual(secretbox.decrypt(row["totp_secret"]), secret)
        self.assertEqual((len(codes), len(set(codes))), (10, 10))
        stored = [r["code_hash"] for r in self.sql(
            "SELECT code_hash FROM recovery_codes WHERE user_id = ?", row["id"])]
        self.assertEqual(sorted(stored), sorted(
            hashlib.sha256(c.replace("-", "").encode()).hexdigest() for c in codes))
        for c in codes:
            self.assertRegex(c, r"^([0-9A-HJKMNP-TV-Z]{4}-){3}[0-9A-HJKMNP-TV-Z]{4}$")
        self.assertEqual(self.call("GET", "/api/second-factor", token=token)[1],
                         {"on": True, "required": False, "recovery_left": 10})
        # En la auditoría constan los hechos, no los códigos ni la clave.
        log = " ".join(r["action"] + r["detail"] for r in self.sql(
            "SELECT action, detail FROM audit_log WHERE user_id = ?", row["id"]))
        self.assertIn("2fa_on", log)
        for private in [secret, row["totp_secret"]] + codes:
            self.assertNotIn(private, log)

    def test_el_permiso_solo_vale_para_quien_y_para_lo_que_se_dio(self):
        token = self.register("permiso@t.local")
        other = self.register("permiso2@t.local")
        setup = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)[1]
        body = {"ticket": setup["ticket"], "code": self.code(setup["secret"])}
        row = self.user("permiso@t.local")
        sealed = secretbox.encrypt(setup["secret"])
        flipped = setup["ticket"][:-1] + ("0" if setup["ticket"][-1] != "0" else "1")
        for name, ticket, who in (
                ("de otra cuenta", setup["ticket"], other),
                ("caducado", twofactor.ticket("setup", row, -1, sealed), token),
                ("de entrar", twofactor.ticket("login", row, 60, sealed), token),
                ("firma cambiada", flipped, token),
                ("clave cambiada", setup["ticket"].replace("v1:", "v1:A", 1), token),
                ("sin permiso", None, token), ("otro tipo", 7, token), ("texto", "hola", token)):
            st, data = self.call("POST", "/api/second-factor/enable", dict(body, ticket=ticket), who)
            self.assertEqual((st, data["code"]), (403, "ticket"), name)
        self.assertEqual(self.call("POST", "/api/second-factor/enable", body, token)[0], 200)
        # Usado: la verificación de la cuenta ya ha cambiado.
        self.assertEqual(self.call("POST", "/api/second-factor/enable", body, token)[1]["code"], "ticket")

    def test_dos_pestanas_activando_a_la_vez(self):
        token = self.register("pestanas@t.local")
        setups = [self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)[1] for _ in "ab"]
        results = [self.call("POST", "/api/second-factor/enable", {
            "ticket": s["ticket"], "code": self.code(s["secret"])}, token) for s in setups]
        self.assertEqual([st for st, _ in results], [200, 403])
        self.assertEqual(secretbox.decrypt(self.user("pestanas@t.local")["totp_secret"]), setups[0]["secret"])
        self.assertEqual(self.call("GET", "/api/second-factor", token=token)[1]["recovery_left"], 10)
        # Y si las dos han comprobado ya su permiso cuando la primera escribe.
        self.register("pestanas2@t.local")
        con = schema.db()
        try:
            before = con.execute("SELECT * FROM users WHERE email = 'pestanas2@t.local'").fetchone()
            self.assertEqual(len(twofactor.turn_on(con, before, "una", 1)), 10)
            self.assertIsNone(twofactor.turn_on(con, before, "otra", 2))
        finally:
            con.rollback()
            con.close()

    def test_se_ofrece_una_vez(self):
        email = "ofrecer@t.local"
        st, data = self.call("POST", "/api/register", {"name": "Ana", "email": email, "password": PASSWORD})
        token = data["token"]
        self.assertEqual(data["user"]["second_factor_ask"], "offer")
        self.assertEqual(self.login(email)[1]["user"]["second_factor_ask"], "offer", "aún sin respuesta")
        self.assertEqual(self.call("POST", "/api/second-factor/later", {}, token)[0], 200)
        self.assertNotIn("second_factor_ask", self.login(email)[1]["user"])
        # Quien la activa y la quita ya la conoce: tampoco se le vuelve a ofrecer.
        token, secret, _ = self.enroll("ofrecer2@t.local")
        code = self.fresh("ofrecer2@t.local", secret)
        self.assertEqual(self.call("POST", "/api/second-factor/disable", {"current": PASSWORD, "code": code}, token)[0], 200)
        user = self.login("ofrecer2@t.local")[1]["user"]
        self.assertFalse({"second_factor", "second_factor_ask"} & set(user))

    def test_cambiar_de_movil(self):
        email = "movil@t.local"
        token, old, old_codes = self.enroll(email)
        st, data = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)
        self.assertEqual((st, data["code"]), (403, "second_factor"), "pide también un código")
        setup = self.call("POST", "/api/second-factor/setup",
                          {"current": PASSWORD, "code": self.fresh(email, old)}, token)[1]
        self.assertEqual(secretbox.decrypt(self.user(email)["totp_secret"]), old, "la de antes sigue valiendo")
        st, data = self.call("POST", "/api/second-factor/enable",
                             {"ticket": setup["ticket"], "code": self.code(setup["secret"])}, token)
        self.assertEqual(st, 200)
        self.assertFalse(set(old_codes) & set(data["recovery_codes"]))
        for code in (self.fresh(email, old), old_codes[0]):
            st, _ = self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": code})
            self.assertEqual(st, 403, "los del móvil anterior ya no valen")
        st, _ = self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": self.fresh(email, setup["secret"])})
        self.assertEqual(st, 200)


class AccesoTest(Base):
    def test_dos_pasos(self):
        email = "acceso@t.local"
        _, secret, _ = self.enroll(email)
        st, data = self.login(email)
        self.assertEqual((st, data["code"]), (401, "second_factor"))
        self.assertNotIn("Set-Cookie", self.headers)
        self.assertFalse({"token", "user"} & set(data), "aún no hay sesión")
        self.assertEqual(self.call("GET", "/api/me", token=data["ticket"])[0], 401)
        code = self.fresh(email, secret)
        spaced = code[:3] + " " + code[3:]  # como lo enseñan las aplicaciones
        st, data = self.call("POST", "/api/login/code", {"ticket": data["ticket"], "code": spaced})
        self.assertEqual(st, 200, data)
        self.assertIn("Max-Age", self.headers["Set-Cookie"])
        self.assertTrue(data["user"]["second_factor"])
        self.assertNotIn("recovery_left", data, "solo se avisa al gastar uno de recuperación")
        self.assertEqual(self.call("GET", "/api/data", token=data["token"])[0], 200)
        st, data = self.call("POST", "/api/login/code",
                             {"ticket": self.ticket(email), "code": wide(self.fresh(email, secret))})
        self.assertEqual((st, "recovery_left" in data), (200, False), data)

    def test_sin_recuerdame(self):
        email = "sesion@t.local"
        _, secret, _ = self.enroll(email)
        st, data = self.call("POST", "/api/login/code", {
            "ticket": self.ticket(email), "code": self.fresh(email, secret), "remember": False})
        self.assertEqual((st, data["user"]["remember"]), (200, False))
        self.assertNotIn("Max-Age", self.headers["Set-Cookie"])

    def test_la_contrasena_mala_no_dice_que_hay_verificacion(self):
        self.enroll("discreta@t.local")
        st, data = self.login("discreta@t.local", "otra-cosa")
        self.assertEqual((st, data), (401, {"error": "Correo o contraseña incorrectos."}))

    def test_cada_codigo_vale_una_vez(self):
        email = "repetido@t.local"
        _, secret, _ = self.enroll(email)
        # El de activarla tampoco vale para entrar.
        step = self.user(email)["totp_step"]
        self.assertGreater(step, 0)
        code = self.fresh(email, secret)
        self.assertEqual(self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": code})[0], 200)
        for _ in range(8):  # repetirlo no cuenta como fallo: no se está adivinando
            st, data = self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": code})
            self.assertEqual((st, data["error"]), (403, "Ese código ya se ha usado. Espera a que salga el siguiente."))

    def test_dos_accesos_a_la_vez_con_el_mismo_codigo(self):
        email = "alavez@t.local"
        _, secret, _ = self.enroll(email)
        tickets = [self.ticket(email) for _ in range(6)]
        code = self.fresh(email, secret)
        gate, results = threading.Barrier(6), []

        def enter(ticket):
            gate.wait()
            con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
            con.request("POST", "/api/login/code", json.dumps({"ticket": ticket, "code": code}),
                        {"Content-Type": "application/json"})
            results.append(con.getresponse().status)
            con.close()
        threads = [threading.Thread(target=enter, args=(t,)) for t in tickets]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [200] + [403] * 5)

    def test_el_permiso_caduca_y_muere_con_la_contrasena(self):
        email = "permisos@t.local"
        token, secret, _ = self.enroll(email)
        late = twofactor.ticket("login", self.user(email), -1)
        old = self.ticket(email)
        code = self.fresh(email, secret)
        st, _ = self.call("POST", "/api/password", {"current": PASSWORD, "new": "otra-secreta-1", "code": code}, token)
        self.assertEqual(st, 200)
        for ticket in (late, old, "", None):
            st, data = self.call("POST", "/api/login/code", {"ticket": ticket, "code": self.fresh(email, secret)})
            self.assertEqual((st, data["code"]), (403, "ticket"))

    def test_una_contrasena_con_parametros_antiguos(self):
        """Al entrar se vuelve a cifrar la contraseña: el permiso no puede nacer caducado."""
        email = "antigua@t.local"
        _, secret, _ = self.enroll(email)
        with mock.patch.object(auth, "PBKDF2_ITERATIONS", 1000):
            old = auth.hash_password(PASSWORD)
        self.sql("UPDATE users SET password_hash = ? WHERE email = ?", old, email)
        ticket = self.ticket(email)
        self.assertNotEqual(self.user(email)["password_hash"], old)
        st, _ = self.call("POST", "/api/login/code", {"ticket": ticket, "code": self.fresh(email, secret)})
        self.assertEqual(st, 200)

    def test_restablecer_la_contrasena_no_la_quita(self):
        email = "olvido@t.local"
        _, secret, _ = self.enroll(email)
        self.sql("INSERT INTO password_resets VALUES (?,?,?,?)", hashlib.sha256(b"enlace").hexdigest(),
                 self.user(email)["id"], int(time.time()), int(time.time()) + 600)
        st, _ = self.call("POST", "/api/reset-confirm", {"token": "enlace", "new": "nueva-secreta-1"})
        self.assertEqual(st, 200)
        st, data = self.login(email, "nueva-secreta-1")
        self.assertEqual((st, data["code"]), (401, "second_factor"))


class LimitesTest(Base):
    def attempt(self, email, code):
        # Desde otra IP cada vez: aquí se mide el tope de la cuenta, no el de la red.
        self.n = getattr(self, "n", 0) + 1
        with mock.patch.dict(os.environ, {"NEVERRED_TRUST_PROXY": "1"}):
            return self.call("POST", "/api/login/code", {
                "ticket": twofactor.ticket("login", self.user(email), 60), "code": code},
                headers={"X-Forwarded-For": "203.0.113.%d" % self.n})

    def test_cinco_fallos_por_cuenta(self):
        email = "limite@t.local"
        token, secret, codes = self.enroll(email)
        bad = self.wrong(secret)
        self.assertEqual([self.attempt(email, bad)[0] for _ in range(6)], [403] * 5 + [429])
        st, data = self.attempt(email, self.fresh(email, secret))
        self.assertEqual(st, 429, "ni con el bueno: si no, el tope no serviría")
        self.assertIn("código de recuperación", data["error"])
        # Quien tiene la contraseña no deja fuera al titular: entra con uno de recuperación…
        self.assertEqual(self.attempt(email, codes[0])[0], 200)
        # …y en la sesión que ya tenía abierta los suyos siguen valiendo.
        st, _ = self.call("POST", "/api/second-factor/recovery",
                          {"current": PASSWORD, "code": self.fresh(email, secret)}, token)
        self.assertEqual(st, 200)

    def test_veinte_al_dia(self):
        email = "aldia@t.local"
        _, secret, _ = self.enroll(email)
        bad, uid = self.wrong(secret), self.user(email)["id"]
        tried = []
        for _ in range(5):
            tried += [self.attempt(email, bad)[0] for _ in range(7)]
            ratelimit.rate_reset("paso2:entrar:%d" % uid)  # han pasado diez minutos
        # Lo intentado durante la espera no gasta el cupo del día: 4 rondas de 5.
        self.assertEqual(tried, ([403] * 5 + [429] * 2) * 4 + [429] * 7)

    def test_acertar_no_gasta_cupo(self):
        email = "acertar@t.local"
        _, secret, _ = self.enroll(email)
        for _ in range(8):
            self.assertEqual(self.attempt(email, self.fresh(email, secret))[0], 200)

    def test_tope_por_red(self):
        email = "porred@t.local"
        _, secret, _ = self.enroll(email)
        body = {"ticket": twofactor.ticket("login", self.user(email), 60), "code": "ABCD"}
        self.assertEqual([self.call("POST", "/api/login/code", body)[0] for _ in range(11)], [403] * 10 + [429])

    def test_los_fallos_por_cuenta_no_se_olvidan_con_la_tabla_llena(self):
        ratelimit.rate_limited("paso2:entrar:1")
        ratelimit.rate_limited("paso2-dia:entrar:1", 20, 86400)
        with mock.patch.object(ratelimit, "RATE_MAX_KEYS", 5):
            for i in range(20):
                ratelimit.rate_limited("entrar:198.51.100.%d" % i)
        self.assertLessEqual({"paso2:entrar:1", "paso2-dia:entrar:1"}, set(ratelimit._rate))


class RecuperacionTest(Base):
    def test_un_solo_uso_y_como_se_escriba(self):
        email = "recupera@t.local"
        token, _, codes = self.enroll(email)
        loose = codes[1].lower().replace("-", " ").replace("0", "o").replace("1", "l")
        for left, text in ((9, codes[0]), (8, loose)):
            st, data = self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": text})
            self.assertEqual((st, data["recovery_left"]), (200, left))
            st, data = self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": text})
            self.assertEqual((st, data["error"]), (403, "El código de recuperación no es correcto o ya se ha usado."))
        self.assertEqual(self.call("GET", "/api/second-factor", token=token)[1]["recovery_left"], 8)

    def test_renovarlos_anula_los_anteriores(self):
        email = "renueva@t.local"
        token, secret, codes = self.enroll(email)
        st, data = self.call("POST", "/api/second-factor/recovery", {"current": PASSWORD}, token)
        self.assertEqual((st, data["code"]), (403, "second_factor"))
        st, data = self.call("POST", "/api/second-factor/recovery",
                             {"current": PASSWORD, "code": self.fresh(email, secret)}, token)
        self.assertEqual((st, len(data["recovery_codes"])), (200, 10))
        self.assertEqual(self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": codes[0]})[0], 403)
        self.assertEqual(self.call("POST", "/api/login/code", {
            "ticket": self.ticket(email), "code": data["recovery_codes"][0]})[0], 200)

    def test_sin_activarla_no_hay_codigos(self):
        token = self.register("sincodigos@t.local")
        self.assertEqual(self.call("POST", "/api/second-factor/recovery", {"current": PASSWORD}, token)[0], 409)

    def test_no_valen_los_de_otra_cuenta(self):
        _, _, codes = self.enroll("una@t.local")
        self.enroll("otra@t.local")
        self.assertEqual(self.call("POST", "/api/login/code", {"ticket": self.ticket("otra@t.local"), "code": codes[0]})[0], 403)


class AccionesCriticasTest(Base):
    def setUp(self):
        super().setUp()
        self.email = self.id().rsplit(".", 1)[1] + "@t.local"
        self.token, self.secret, self.codes = self.enroll(self.email)
        self.assertEqual(self.call("PUT", "/api/data", BOOK, self.token)[0], 200)

    def entries(self):
        return self.call("GET", "/api/data", token=self.token)[1]["data"].get("entries", [])

    def refused(self, method, path, body, headers=None):
        """Sin código o con uno malo no hace nada."""
        for code in ({}, {"code": self.wrong(self.secret)}):
            st, data = self.call(method, path, dict(body, **code), self.token, headers)
            self.assertEqual((st, data["code"]), (403, "second_factor"), data)
        self.assertEqual(len(self.entries()), 1)

    def test_borrar_todo(self):
        self.refused("DELETE", "/api/data", {"current": PASSWORD})
        code = self.fresh(self.email, self.secret)
        st, data = self.call("DELETE", "/api/data", {"current": "otra-cosa", "code": code}, self.token)
        self.assertEqual((st, data), (403, {"error": "La contraseña no es correcta."}))
        self.assertEqual(self.call("DELETE", "/api/data", {"current": PASSWORD, "code": code}, self.token)[0], 200,
                         "la contraseña mala no gastó el código")
        self.assertEqual(self.entries(), [])

    def test_eliminar_la_cuenta(self):
        self.refused("DELETE", "/api/account", {"current": PASSWORD})
        uid = self.user(self.email)["id"]
        self.assertEqual(self.call("DELETE", "/api/account", {"current": PASSWORD, "code": self.codes[0]}, self.token)[0], 200)
        self.assertFalse(self.sql("SELECT 1 FROM users WHERE id = ?", uid))
        self.assertFalse(self.sql("SELECT 1 FROM recovery_codes WHERE user_id = ?", uid))

    def test_cambiar_la_contrasena(self):
        self.refused("POST", "/api/password", {"current": PASSWORD, "new": "nueva-secreta-1"})
        code = self.fresh(self.email, self.secret)
        self.assertEqual(self.call("POST", "/api/password", {"current": PASSWORD, "new": "corta", "code": code}, self.token)[0], 400)
        self.assertEqual(self.call("POST", "/api/password", {
            "current": PASSWORD, "new": "nueva-secreta-1", "code": code}, self.token)[0], 200)

    def test_restaurar_una_version(self):
        self.assertEqual(self.call("POST", "/api/data/snapshots", {"reason": "import"}, self.token)[0], 200)
        snap = self.call("GET", "/api/data/snapshots", token=self.token)[1]["snapshots"][0]["id"]
        path = "/api/data/snapshots/%d/restore" % snap
        etag = self.call("GET", "/api/data", token=self.token)[1]["etag"]
        self.refused("POST", path, {}, {"If-Match": etag})
        code = self.fresh(self.email, self.secret)
        self.assertEqual(self.call("POST", path, {"code": code}, self.token, {"If-Match": "otra"})[0], 409)
        self.assertEqual(self.call("POST", path, {"code": code}, self.token, {"If-Match": etag})[0], 200,
                         "el conflicto no gastó el código")

    def test_quitarla(self):
        self.refused("POST", "/api/second-factor/disable", {"current": PASSWORD})
        st, _ = self.call("POST", "/api/second-factor/disable",
                          {"current": PASSWORD, "code": self.fresh(self.email, self.secret)}, self.token)
        self.assertEqual(st, 200)
        self.assertEqual(self.login(self.email)[0], 200)
        self.assertEqual(self.call("DELETE", "/api/data", {"current": PASSWORD}, self.token)[0], 200, "ya no lo pide")
        self.assertFalse(self.sql("SELECT 1 FROM recovery_codes WHERE user_id = ?", self.user(self.email)["id"]))


class ServidorPublicoTest(Base):
    def setUp(self):
        super().setUp()
        self.links = []
        for p in (mock.patch.object(mail, "_send_verify_email", lambda to, link, *a: self.links.append(link)),
                  mock.patch.object(config, "VERIFY_EMAIL", True),
                  mock.patch.object(config, "SECOND_FACTOR_REQUIRED", True)):
            p.start()
            self.addCleanup(p.stop)

    def signup(self, email):
        self.assertEqual(self.call("POST", "/api/register", {"email": email})[0], 202)
        deadline = time.time() + 5
        while not self.links and time.time() < deadline:
            time.sleep(0.02)
        st, data = self.call("POST", "/api/verify", {
            "token": self.links.pop().split("#verify=", 1)[1], "name": "Ana", "password": PASSWORD})
        self.assertEqual(st, 200, data)
        self.assertEqual(data["user"]["second_factor_ask"], "required")
        return data["token"]

    def test_sin_activarla_no_se_entra(self):
        token = self.signup("publica@t.local")
        for method, path in (("GET", "/api/data"), ("PUT", "/api/data"), ("DELETE", "/api/data"),
                             ("GET", "/api/data/snapshots"), ("POST", "/api/data/snapshots"),
                             ("GET", "/api/data/snapshots/1/download"), ("POST", "/api/data/snapshots/1/restore"),
                             ("GET", "/api/diagnose"), ("GET", "/api/sessions"), ("POST", "/api/sessions/rotate"),
                             ("POST", "/api/password"), ("GET", "/api/market/status"), ("POST", "/api/market/key"),
                             ("GET", "/api/telemetry-consent"), ("POST", "/api/telemetry"), ("POST", "/api/export-log"),
                             ("POST", "/api/second-factor/later"), ("POST", "/api/second-factor/recovery"),
                             ("POST", "/api/second-factor/disable")):
            st, data = self.call(method, path, {"current": PASSWORD} if method != "GET" else None, token)
            self.assertEqual((st, data.get("code")), (403, "second_factor_required"), "%s %s" % (method, path))
        # Lo que hace falta antes de entrar.
        self.assertEqual(self.call("GET", "/api/me", token=token)[1]["user"]["second_factor_ask"], "required")
        self.assertEqual(self.call("PUT", "/api/me", {"lang": "gl"}, token)[0], 200)
        self.assertEqual(self.call("POST", "/api/terms", {"version": config.TERMS_VERSION}, token)[0], 200)
        self.assertEqual(self.call("GET", "/api/second-factor", token=token)[1],
                         {"on": False, "required": True, "recovery_left": 0})
        self.enroll("publica@t.local", token)
        self.assertEqual(self.call("GET", "/api/data", token=token)[0], 200)

    def test_toda_ruta_con_sesion_esta_cubierta(self):
        """Una ruta nueva que use la sesión queda cerrada sin tener que acordarse."""
        token = self.signup("rutas@t.local")
        free = {"/api/health", "/api/register", "/api/login", "/api/login/code", "/api/logout", "/api/reset-request",
                "/api/reset-confirm", "/api/verify", "/api/ping", "/api/demo", "/api/me", "/api/terms", "/api/account",
                "/api/second-factor", "/api/second-factor/setup", "/api/second-factor/enable"}
        routes = list(server.Handler.ROUTES) + [
            (method, pattern.pattern.strip("^$").replace(r"(\d{1,18})", "1"))
            for method, pattern, _ in server.Handler.PATTERN_ROUTES]
        for method, path in sorted(routes):
            if path not in free:
                st, data = self.call(method, path, None if method == "GET" else {}, token)
                self.assertEqual((st, data.get("code")), (403, "second_factor_required"), "%s %s" % (method, path))

    def test_no_se_puede_quitar_pero_si_cambiar_de_movil(self):
        email = "fija@t.local"
        token, secret, _ = self.enroll(email, self.signup(email))
        st, data = self.call("POST", "/api/second-factor/disable",
                             {"current": PASSWORD, "code": self.fresh(email, secret)}, token)
        self.assertEqual((st, data["error"]), (403, "En este servidor la verificación en dos pasos es obligatoria."))
        self.assertEqual(self.call("POST", "/api/second-factor/setup",
                                   {"current": PASSWORD, "code": self.fresh(email, secret)}, token)[0], 200)

    def test_la_cuenta_se_puede_eliminar_sin_activarla(self):
        token = self.signup("borrar@t.local")
        self.assertEqual(self.call("DELETE", "/api/account", {"current": PASSWORD}, token)[0], 200)

    def test_la_demo_queda_fuera(self):
        st, data = self.call("POST", "/api/demo")
        self.assertEqual(st, 200)
        self.assertFalse({"second_factor", "second_factor_ask"} & set(data["user"]))
        self.assertEqual(self.call("GET", "/api/data", token=data["token"])[0], 200)

    def test_va_con_la_confirmacion_del_correo(self):
        for value, expected in (("1", "True"), ("0", "False")):
            env = dict(os.environ, NEVERRED_VERIFY_EMAIL=value)
            out = subprocess.run([sys.executable, "-c", "import config; print(config.SECOND_FACTOR_REQUIRED)"],
                                 cwd=BACKEND, env=env, capture_output=True, text=True)
            self.assertEqual(out.stdout.strip(), expected, out.stderr)


class ClaveDelServidorTest(Base):
    def other_key(self, value="otra-clave-distinta-" + "z" * 20):
        self.addCleanup(secretbox.reset)
        patch = mock.patch.dict(os.environ, {"NEVERRED_SECRET_KEY": value})
        patch.start()
        self.addCleanup(patch.stop)
        secretbox.reset()

    def test_perdida_solo_valen_los_de_recuperacion(self):
        email = "perdida@t.local"
        _, secret, codes = self.enroll(email)
        self.other_key()
        for _ in range(7):  # no es culpa de quien escribe: no cuenta como fallo
            st, data = self.call("POST", "/api/login/code", {"ticket": twofactor.ticket(
                "login", self.user(email), 60), "code": self.code(secret)})
            self.assertEqual((st, data["code"]), (500, "second_factor"))
            self.assertIn("Usa un código de recuperación", data["error"])
        self.assertEqual(self.call("POST", "/api/login/code", {"ticket": self.ticket(email), "code": codes[0]})[0], 200)

    def test_que_no_vale_no_deja_activarla(self):
        token = self.register("novale@t.local")
        self.other_key("corta")
        st, data = self.call("POST", "/api/second-factor/setup", {"current": PASSWORD}, token)
        self.assertEqual(st, 500)
        self.assertIn("No se puede activar", data["error"])
        self.assertEqual(self.call("GET", "/api/data", token=token)[0], 200, "lo demás funciona")

    def test_avisos_al_arrancar(self):
        self.sql("UPDATE users SET totp_secret = ''")
        self.enroll("aviso@t.local")
        said = []
        with mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            twofactor.check_start()
            self.assertEqual(said, [])
            self.other_key()
            twofactor.check_start()
        self.assertEqual(len(said), 1)
        self.assertIn("Cuentas afectadas: 1", said[0])

    def test_sin_fichero_no_se_crea_otra_al_mirar(self):
        self.sql("UPDATE users SET totp_secret = ''")
        self.enroll("sinfichero@t.local")
        said, env = [], {k: v for k, v in os.environ.items() if k != "NEVERRED_SECRET_KEY"}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(secretbox, "DB_PATH", os.path.join(tmp, "neverred.db")), \
                mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            secretbox.reset()
            twofactor.check_start()
            self.assertEqual(os.listdir(tmp), [])
        secretbox.reset()
        self.assertIn("Cuentas afectadas: 1", said[0])

    def test_un_servidor_publico_no_arranca_sin_ella(self):
        env = {k: v for k, v in os.environ.items() if k != "NEVERRED_SECRET_KEY"}
        self.addCleanup(secretbox.reset)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(secretbox, "DB_PATH", os.path.join(tmp, "neverred.db")):
            secretbox.reset()
            secretbox.check(needed=True)
            self.assertEqual(os.listdir(tmp), ["secret.key"], "se crea ya, no con el primer registro")
            open(os.path.join(tmp, "secret.key"), "w").close()
            secretbox.reset()
            with self.assertRaises(SystemExit) as stop:
                secretbox.check(needed=True)
            self.assertIn("obligatoria", str(stop.exception))


class ArranqueTest(Base):
    def start(self, value):
        said = []
        with mock.patch.dict(os.environ, {"NEVERRED_2FA_OFF": value}), \
                mock.patch("builtins.print", lambda *a, **k: said.append(a[0])):
            twofactor.check_start()
        return said

    def test_quitarla_a_una_cuenta(self):
        self.enroll("sinmovil@t.local")
        token, _, _ = self.enroll("vecina@t.local")
        said = self.start(" SinMovil@t.local ")
        self.assertIn("verificación en dos pasos quitada", said[0])
        self.assertNotIn("sinmovil", said[0].lower(), "el correo no va al registro")
        st, data = self.login("sinmovil@t.local")
        self.assertEqual(st, 200)
        self.assertNotIn("second_factor", data["user"])
        self.assertFalse(self.sql("SELECT 1 FROM recovery_codes WHERE user_id = ?", self.user("sinmovil@t.local")["id"]))
        self.assertTrue(self.call("GET", "/api/me", token=token)[1]["user"]["second_factor"], "a las demás, no")
        for value in ("sinmovil@t.local", "nadie@t.local"):
            self.assertIn("ninguna cuenta", self.start(value)[0])
        self.assertEqual(self.start(""), [])


class MigracionTest(unittest.TestCase):
    NEW = ("totp_secret", "totp_step", "totp_asked")

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 35, 0), "SQLite sin DROP COLUMN")
    def test_bd_de_2_19_y_migracion_a_medias(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "neverred.db")
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                # Como la dejó la 2.19.0, y como quedaría si se cortara tras cada paso.
                for step in range(len(self.NEW)):
                    con = sqlite3.connect(path)
                    if not step:
                        con.execute("INSERT INTO users (name, email, password_hash, created_at, last_active)"
                                    " VALUES ('Ana', 'ana@t.local', 'h', 1, 1)")
                    for col in self.NEW[step:]:
                        con.execute("ALTER TABLE users DROP COLUMN " + col)
                    con.execute("DROP TABLE recovery_codes")
                    con.commit()
                    con.close()
                    schema.init_db()
                    con = schema.db()
                    self.assertEqual(con.execute("SELECT COUNT(*) FROM recovery_codes").fetchone()[0], 0)
                    row = con.execute("SELECT * FROM users").fetchone()
                    con.close()
                    self.assertEqual([row[col] for col in self.NEW], ["", 0, 0], step)
                    self.assertEqual(auth.public_user(row)["second_factor_ask"], "offer",
                                     "se ofrece a las cuentas que ya existen")


if __name__ == "__main__":
    unittest.main()
