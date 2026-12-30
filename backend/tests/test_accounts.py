"""Cuentas para un servicio público (fase 2 de 2.14.0): confirmar el correo
(S-44), registro que no revela cuentas (S-45), cuota por usuario (S-46) y
demo temporal por visitante (S-48).

Servidor local y BD temporal; el correo nunca sale: los envíos se capturan.
"""
import collections
import glob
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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import accounts  # noqa: E402
import auth  # noqa: E402
import backup  # noqa: E402
import config  # noqa: E402
import mail  # noqa: E402
import ratelimit  # noqa: E402
import routes_auth  # noqa: E402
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
        """Con confirmación solo cuenta el correo (S-51): lo demás se ignora."""
        return self.call("POST", "/api/register",
                         {"name": "Ana", "email": email, "password": password})

    def confirm(self, password="secreta123", token=None, **extra):
        """Segundo paso: los datos que pone quien abre el enlace."""
        return self.call("POST", "/api/verify", dict(
            {"token": token or self.link_token(), "name": "Ana", "password": password}, **extra))

    def login(self, email, password="secreta123"):
        return self.call("POST", "/api/login", {"email": email, "password": password})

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
        st, _, data = self.login("nueva@t.local")
        self.assertEqual(st, 401)
        self.assertNotIn("token", data)

    def test_el_enlace_confirma_una_vez(self):
        self.register("enlace@t.local")
        self.wait_mail()
        token = self.link_token()
        # Abrirlo solo dice de qué correo es: ni confirma ni abre sesión.
        for _ in range(2):
            st, headers, data = self.call("POST", "/api/verify", {"token": token})
            self.assertEqual((st, data), (200, {"pending": True, "email": "enlace@t.local"}))
            self.assertNotIn("Set-Cookie", headers)
        # Unos datos que no valen no lo gastan.
        self.assertEqual(self.confirm("corta")[0], 400)
        st, headers, data = self.confirm(name="  Ana María  ")
        self.assertEqual((st, data["user"]["name"]), (200, "Ana María"))
        self.assertIn("HttpOnly", headers.get("Set-Cookie", ""))
        self.assertEqual(self.call("GET", "/api/data", token=data["token"])[0], 200)
        self.assertEqual(self.call("POST", "/api/verify", {"token": token})[0], 400)
        self.assertEqual(self.confirm("otra-clave-9", token=token)[0], 400)
        self.assertEqual(self.login("enlace@t.local")[0], 200)
        self.assertEqual(self.login("enlace@t.local", "otra-clave-9")[0], 401)

    def test_enlace_caducado_o_inventado(self):
        self.register("caduca@t.local")
        self.wait_mail()
        token = self.link_token()
        con = self.db()
        con.execute("UPDATE email_verifications SET expires_at = 1")
        con.commit()
        con.close()
        self.assertEqual(self.call("POST", "/api/verify", {"token": token})[0], 400)
        self.assertEqual(self.confirm(token=token)[0], 400)
        self.assertEqual(self.confirm(token="x" * 43)[0], 400)
        self.assertEqual(self.call("POST", "/api/verify", {})[0], 400)

    def test_pedir_otro_enlace_anula_el_anterior_y_renueva_el_plazo(self):
        self.register("reenvio@t.local")
        self.wait_mail()
        con = self.db()  # pedido hace casi 48 h: la cuenta estaba a punto de borrarse
        con.execute("UPDATE users SET created_at = created_at - ? WHERE email = 'reenvio@t.local'",
                    (config.VERIFY_TTL - 60,))
        con.commit()
        con.close()
        self.register("reenvio@t.local")
        self.wait_mail(2)
        old, new = self.link_token(0), self.link_token(1)
        self.assertNotEqual(old, new)
        accounts.sweep_now()
        con = self.db()
        accounts.sweep_accounts(con, int(time.time()) + 3600)  # una hora después sigue
        con.commit()
        con.close()
        self.assertEqual(self.confirm(token=old)[0], 400)
        self.assertEqual(self.confirm(token=new)[0], 200)

    def test_olvidar_la_contrasena_sin_confirmar_manda_el_enlace(self):
        """Aún no hay contraseña que cambiar: llega el enlace para elegirla."""
        self.register("olvido@t.local")
        self.wait_mail()
        self.assertEqual(self.call("POST", "/api/reset-request", {"email": "olvido@t.local"})[2],
                         {"ok": True})
        self.wait_mail(2)
        self.assertEqual([m[0] for m in self.mails], ["verify", "verify"])
        self.assertEqual(self.confirm()[0], 200)

    def test_correos_por_cuenta_con_tope(self):
        for _ in range(6):
            ratelimit.rate_reset("registro:127.0.0.1")
            ratelimit.rate_reset("registro-dia:127.0.0.1")
            self.register("tope@t.local")
        self.wait_mail(ratelimit.RESET_ACCOUNT_MAX)
        time.sleep(0.3)  # por si sale alguno de más
        self.assertEqual(len(self.mails), ratelimit.RESET_ACCOUNT_MAX)


class SecuestroTest(Base):
    """S-51: registrarse con el correo de otro no puede dejar una contraseña
    esperando a que esa persona confirme la cuenta."""

    def test_la_contrasena_la_pone_quien_abre_el_enlace(self):
        """Los dos órdenes: que cada registro reemplace la contraseña pendiente
        solo cambiaba quién tenía que llegar el último."""
        for order in (("atacante", "victima"), ("victima", "atacante")):
            with self.subTest(order=order):
                ratelimit._rate.clear()
                self.mails.clear()
                email = "%s-antes@t.local" % order[0]
                for i, who in enumerate(order):
                    self.call("POST", "/api/register", {
                        "name": who, "email": email, "password": who + "-clave",
                        "terms": config.TERMS_VERSION})
                    self.wait_mail(i + 1)
                for who in order:  # nadie entra antes de confirmar
                    self.assertEqual(self.login(email, who + "-clave")[0], 401)
                st, _, data = self.confirm("la-que-elijo-yo", name="Víctima")
                self.assertEqual((st, data["user"]["name"]), (200, "Víctima"))
                for who in order:
                    self.assertEqual(self.login(email, who + "-clave")[0], 401)
                self.assertEqual(self.login(email, "la-que-elijo-yo")[0], 200)

    def test_sin_confirmar_no_hay_contrasena_ni_se_nota(self):
        self.register("pendiente@t.local")
        self.wait_mail()
        con = self.db()
        row = con.execute("SELECT * FROM users WHERE email = 'pendiente@t.local'").fetchone()
        con.close()
        self.assertEqual((row["password_hash"], row["name"], row["terms_version"]), ("", "", 0))
        # Se comprueba el mismo hash señuelo que si el correo no existiera: ni
        # la respuesta ni el tiempo dicen que alguien ha pedido esa cuenta.
        seen = []
        real = routes_auth.verify_password
        with mock.patch.object(routes_auth, "verify_password",
                               lambda pw, stored: seen.append(stored) or real(pw, stored)):
            a = self.login("pendiente@t.local", "neverred-usuario-inexistente")
            b = self.login("nadie@t.local", "neverred-usuario-inexistente")
            self.assertEqual(self.login("pendiente@t.local", "")[0], 401)
        self.assertEqual((a[0], a[2]), (401, b[2]))
        self.assertEqual(set(seen), {routes_auth._DUMMY_HASH})

    def test_dos_confirmaciones_a_la_vez_dejan_una(self):
        self.register("carrera@t.local")
        self.wait_mail()
        token, out, barrier = self.link_token(), {}, threading.Barrier(4)

        def go(password):
            barrier.wait()
            out[password] = self.confirm(password, token=token)[0]
        threads = [threading.Thread(target=go, args=("clave-numero-%d" % i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(out.values()), [200, 400, 400, 400])
        for password, st in out.items():
            self.assertEqual(self.login("carrera@t.local", password)[0], 200 if st == 200 else 401)

    def test_cuenta_pendiente_de_la_2_15(self):
        """Una cuenta sin confirmar creada antes de actualizar tiene la
        contraseña de quien la registró: tampoco vale para confirmarla."""
        now, token = int(time.time()), "enlace-enviado-por-la-2.15"
        con = self.db()
        uid = con.execute(
            "INSERT INTO users (name, email, password_hash, created_at, email_verified)"
            " VALUES ('Atacante', 'previa@t.local', ?, ?, 0)",
            (routes_auth.hash_password("la-del-atacante"), now)).lastrowid
        con.execute("INSERT INTO user_data (user_id, data, updated_at, etag) VALUES (?, '{}', ?, '')",
                    (uid, now))
        con.execute("INSERT INTO email_verifications (token_hash, user_id, created_at, expires_at)"
                    " VALUES (?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), uid, now, now + 99))
        con.commit()
        con.close()
        st, _, data = self.confirm("la-de-la-victima", token=token)
        self.assertEqual((st, data["user"]["name"]), (200, "Ana"))
        self.assertEqual(self.login("previa@t.local", "la-del-atacante")[0], 401)
        self.assertEqual(self.login("previa@t.local", "la-de-la-victima")[0], 200)

    def test_entrar_en_una_pendiente_de_la_2_15_reenvia_el_enlace(self):
        con = self.db()
        con.execute("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                    " VALUES ('Ana', 'previa2@t.local', ?, ?, 0)",
                    (routes_auth.hash_password("secreta123"), int(time.time())))
        con.commit()
        con.close()
        st, _, data = self.login("previa2@t.local")
        self.assertEqual((st, data.get("code")), (403, "unverified"))
        self.assertNotIn("token", data)
        self.wait_mail()
        self.assertEqual(self.confirm()[0], 200)


class DireccionTest(Base):
    """S-56: «x2<ana@t.local>» abría otra cuenta y su correo le llegaba a Ana."""

    SEVERAL = ("x1,ana@t.local", "x2<ana@t.local>", '"x3"<ana@t.local>', "x4(ana@t.local",
               "x5;ana@t.local", "<ana@t.local>", "ana@t..local", "ana@.t.local", "ana@t.local.",
               "a:b@t.local", "a\\b@t.local", "a\x01b@t.local", "a" * 250 + "@t.local",
               # Lo que no se ve: parecería otra dirección (S-78).
               "a\x9bb@t.local", "an\u200ba@t.local", "an\u200da@t.local", "\u202elacol.t@ana",
               "ana@t\u2060.local", "ana@t.loc\xadal", "\ufeffana@t.local", "ana\U000e0061@t.local")
    GOOD = ("ana+1@t.local", "o'brien@t.local", "a.b-c_d@sub.t.local", "ñandú@españa.es")

    def test_solo_se_registra_una_direccion(self):
        for verify in (True, False):
            for i, email in enumerate(self.SEVERAL + self.GOOD):
                ratelimit._rate.clear()
                with mock.patch.object(config, "VERIFY_EMAIL", verify):
                    st = self.register(email if email in self.SEVERAL
                                       else "%d%d%s" % (verify, i, email))[0]
                self.assertEqual(st == 400, email in self.SEVERAL, (email, st))
        self.wait_mail(len(self.GOOD))
        self.assertEqual(len(self.mails), len(self.GOOD))

    def test_una_cuenta_antigua_entra_pero_no_recibe_correos(self):
        email = "antigua<ana@t.local>"
        con = self.db()
        con.execute("INSERT INTO users (name, email, password_hash, created_at) VALUES ('Ana', ?, ?, ?)",
                    (email, routes_auth.hash_password("secreta123"), int(time.time())))
        con.commit()
        con.close()
        self.assertEqual(self.login(email)[0], 200)
        with mock.patch.dict(os.environ, {"NEVERRED_SMTP_HOST": "smtp.ejemplo.invalid"}), \
                mock.patch("smtplib.SMTP", side_effect=AssertionError("se intentó enviar")), \
                self.assertRaises(ValueError):
            mail._send(email, "Asunto", "Texto", "recuperación")


class ContrasenaFacilTest(Base):
    """S-82: bastaba con 8 caracteres, así que valían «12345678» o el propio correo."""

    EASY = ("12345678", "87654321", "123456789a", "11111111", "abcabcabc", "holahola", "Hola1234",
            "password", "Password1!", "P@ssw0rd", "Contraseña2026", "contrasinal1", "qwertyuiop",
            "1q2w3e4r", "1qaz2wsx", "azerty123", "йцукенгш", "Пароль123", "neverred2026", "!!!!!!!!",
            "!@#$%^&*", "147258369", "aa123456",
            # Lo suyo: Ana García, ana.garcia85@t.local.
            "anagarcia", "Ana-2026!", "garcía1985", "ana.garcia85", "ana.garcia85@t.local", "GARCIA123")
    GOOD = ("secreta123", "caballo grapa pila", "x7#mQ2!v", "#8$-!a%(", "83920174", "ana y sus tres gatos",
            "correcthorsebattery", "🐶🐱🐭🐹🐰🦊🐻🐼", "山田の猫は三匹です", "contraseñas no, gracias")

    def test_se_rechazan_las_faciles_y_solo_esas(self):
        for pw in self.EASY:
            self.assertTrue(auth.password_easy(pw, "Ana García", "ana.garcia85@t.local"), pw)
        for pw in self.GOOD:
            self.assertFalse(auth.password_easy(pw, "Ana García", "ana.garcia85@t.local"), pw)
        # Lo de Ana no es fácil para los demás, y sin nombre no falla nada.
        self.assertFalse(auth.password_easy("garcía1985", "Li", "li@t.local"))
        self.assertFalse(auth.password_easy("x7#mQ2!v"))

    def test_al_crear_la_cuenta(self):
        self.register("facil@t.local")
        self.wait_mail()
        for pw in ("12345678", "facil2026", "Ana-ana-1"):
            st, _, data = self.confirm(pw)
            self.assertEqual((st, "adivinar" in data["error"]), (400, True), pw)
        self.assertEqual(self.confirm("secreta123")[0], 200)  # el enlace seguía valiendo
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            st, _, data = self.register("facil2@t.local", "qwerty123")
            self.assertEqual((st, "adivinar" in data["error"]), (400, True))
            self.assertEqual(self.register("facil2@t.local")[0], 201)

    def test_al_cambiarla_y_al_recuperarla_pero_no_al_entrar(self):
        """Quien ya tenía una fácil sigue entrando con ella."""
        con = self.db()
        con.execute("INSERT INTO users (name, email, password_hash, created_at) VALUES ('Eva', "
                    "'eva@t.local', ?, ?)", (auth.hash_password("12345678"), int(time.time())))
        con.commit()
        con.close()
        st, _, data = self.login("eva@t.local", "12345678")
        self.assertEqual(st, 200)
        change = lambda new: self.call("POST", "/api/password", {"current": "12345678", "new": new},
                                       data["token"])
        st, _, body = change("eva123456")
        self.assertEqual((st, "adivinar" in body["error"]), (400, True))
        self.call("POST", "/api/reset-request", {"email": "eva@t.local"})
        self.wait_mail()
        token = self.mails[-1][2].split("#reset=", 1)[1]
        reset = lambda new: self.call("POST", "/api/reset-confirm", {"token": token, "new": new})
        st, _, body = reset("eva@t.local")
        self.assertEqual((st, "adivinar" in body["error"]), (400, True))
        self.assertEqual(self.login("eva@t.local", "12345678")[0], 200)
        self.assertEqual(reset("otra-de-verdad")[0], 200)  # el enlace no se había gastado
        self.assertEqual(self.login("eva@t.local", "otra-de-verdad")[0], 200)


class RecuperacionTest(Base):
    """S-62: el enlace vale una vez, confirma el correo y no va a una demo."""

    def reset_token(self, email):
        self.assertEqual(self.call("POST", "/api/reset-request", {"email": email})[0], 200)
        self.wait_mail()
        kind, to, link = self.mails[-1][:3]
        self.assertEqual((kind, to), ("reset", email))
        return link.split("#reset=", 1)[1]

    def test_dos_canjes_a_la_vez_dejan_uno(self):
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            self.register("canje@t.local", "la-de-antes-1")
        token, out, barrier = self.reset_token("canje@t.local"), {}, threading.Barrier(4)
        hashing = threading.Barrier(4)
        real = routes_auth.hash_password

        def together(password):  # todos han visto ya que el enlace existe
            hashing.wait(5)
            return real(password)

        def go(password):
            barrier.wait()
            out[password] = self.call("POST", "/api/reset-confirm",
                                      {"token": token, "new": password})[0]
        threads = [threading.Thread(target=go, args=("clave-numero-%d" % i,)) for i in range(4)]
        with mock.patch.object(routes_auth, "hash_password", together):
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(sorted(out.values()), [200, 400, 400, 400])
        for password, st in out.items():
            self.assertEqual(self.login("canje@t.local", password)[0], 200 if st == 200 else 401)

    def test_restablecer_confirma_el_correo(self):
        """Un enlace enviado por la 2.15 a una cuenta que seguía sin confirmar."""
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            self.register("sin-confirmar@t.local")
        token = self.reset_token("sin-confirmar@t.local")
        con = self.db()
        con.execute("UPDATE users SET email_verified = 0 WHERE email = 'sin-confirmar@t.local'")
        con.commit()
        con.close()
        self.assertEqual(self.call("POST", "/api/reset-confirm",
                                   {"token": token, "new": "la-nueva-clave"})[0], 200)
        self.assertEqual(self.login("sin-confirmar@t.local", "la-nueva-clave")[0], 200)

    def test_cambiar_la_contrasena_anula_el_enlace_pendiente(self):
        """S-74: quien había entrado en el buzón aún podía quedarse con la cuenta."""
        email = "buzon@t.local"
        with mock.patch.object(config, "VERIFY_EMAIL", False):
            token = self.register(email)[2]["token"]
            other = self.register("otro-buzon@t.local")
        self.assertEqual(other[0], 201)
        theirs = self.reset_token("otro-buzon@t.local")
        self.mails.clear()
        link = self.reset_token(email)
        change = {"current": "no-es-esta-1", "new": "la-cambiada-1"}
        with mock.patch.object(config, "SECOND_FACTOR_REQUIRED", False):
            self.assertEqual(self.call("POST", "/api/password", change, token)[0], 403)
            con = self.db()
            count = "SELECT COUNT(*) FROM password_resets r JOIN users u ON u.id = r.user_id WHERE u.email = ?"
            self.assertEqual(con.execute(count, (email,)).fetchone()[0], 1, "sin cambio no se anula")
            con.close()
            change["current"] = "secreta123"
            self.assertEqual(self.call("POST", "/api/password", change, token)[0], 200)
        st, _, data = self.call("POST", "/api/reset-confirm", {"token": link, "new": "la-del-intruso"})
        self.assertEqual((st, data["error"]), (400, "Enlace inválido o caducado."))
        self.assertEqual(self.login(email, "la-del-intruso")[0], 401)
        self.assertEqual(self.login(email, "la-cambiada-1")[0], 200)
        self.assertEqual(self.call("POST", "/api/reset-confirm",
                                   {"token": theirs, "new": "la-suya-nueva"})[0], 200, "el de otra cuenta")

    def test_una_demo_no_recibe_correos(self):
        email = self.call("POST", "/api/demo")[2]["user"]["email"]
        with mock.patch.object(routes_auth, "deliver", create=True), \
                mock.patch.object(mail, "deliver", lambda send, *a: self.mails.append(a)):
            self.assertEqual(self.call("POST", "/api/reset-request", {"email": email})[0], 200)
        con = self.db()
        left = con.execute("SELECT COUNT(*) FROM password_resets r JOIN users u ON u.id = r.user_id"
                           " WHERE u.email = ?", (email,)).fetchone()[0]
        con.close()
        self.assertEqual((left, self.mails), (0, []))


class RegistroUniformeTest(Base):
    def test_la_respuesta_no_espera_al_trabajo(self):
        """Buscar la cuenta, crearla y mandar el correo va en otro hilo: el
        tiempo de respuesta no dice si el correo ya tenía cuenta (S-45)."""
        done = threading.Event()

        def slow(*_args):
            time.sleep(0.8)
            done.set()
        with mock.patch.object(routes_auth, "request_account", slow):
            started = time.time()
            self.assertEqual(self.register("lenta@t.local")[0], 202)
            self.assertLess(time.time() - started, 0.5)
            self.assertTrue(done.wait(5))

    def test_misma_respuesta_exista_o_no(self):
        """S-45: antes un 409 decía qué correos tienen cuenta."""
        self.register("existe@t.local")
        self.wait_mail()
        self.assertEqual(self.confirm()[0], 200)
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
        self.assertEqual(self.login("existe@t.local")[0], 200)

    def test_cinco_cuentas_por_ip_y_dia(self):
        self.assertEqual(config.REGISTER_PER_IP_DAY, 5)
        for i in range(5):
            self.assertEqual(self.register("ip%d@t.local" % i)[0], 202)
        self.assertEqual(self.register("ip-extra@t.local")[0], 429)

    def test_el_tope_diario_se_configura(self):
        """S-63: NEVERRED_REGISTER_PER_IP_DAY; 0 lo quita y uno negativo no arranca."""
        def loaded(value):
            code = "import config; config.check_public_setup(); print(config.REGISTER_PER_IP_DAY)"
            env = dict(os.environ, NEVERRED_REGISTER_PER_IP_DAY=value, PYTHONDONTWRITEBYTECODE="1")
            return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                                  cwd=os.path.dirname(config.__file__), encoding="utf-8")
        self.assertEqual(loaded("20").stdout.strip(), "20")
        self.assertEqual(loaded("0").stdout.strip(), "0")
        self.assertIn("NEVERRED_REGISTER_PER_IP_DAY", loaded("-1").stderr)
        with mock.patch.object(config, "REGISTER_PER_IP_DAY", 0):
            codes = [self.register("libre%d@t.local" % i)[0] for i in range(7)]
        self.assertEqual(set(codes), {202})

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
        self.assertEqual(body["i18n"]["text"].format(**body["i18n"]["params"]), body["error"])  # U-33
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
        self.wait_mail(2)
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

    def test_nadie_confirma_mientras_se_borra(self):
        """D-104: entre elegir las cuentas y borrarlas, alguien podía confirmar la suya."""
        con = self.db()
        for name in ("una", "otra"):
            con.execute("INSERT INTO users (name, email, password_hash, created_at, email_verified)"
                        " VALUES ('X', ?, 'x', 1, 0)", (name + "@caducada.local",))
        con.commit()
        con.close()
        erase, tried = schema.erase_user, []

        def slow_erase(con, user_id, email):
            other = sqlite3.connect(_tmp.name, timeout=0)
            try:
                other.execute("UPDATE users SET email_verified = 1 WHERE email = 'otra@caducada.local'")
                other.commit()
                tried.append("ha podido")
            except sqlite3.OperationalError as e:
                tried.append(str(e))
            finally:
                other.close()
            erase(con, user_id, email)
        with mock.patch.object(accounts, "erase_user", slow_erase):
            accounts.sweep_now()
        self.assertEqual(set(tried), {"database is locked"})


class RastroTest(Base):
    """S-71: SQLite dejaba en páginas libres los asientos de una cuenta eliminada: se leían
    en el archivo y en las copias que se hicieran después."""

    MARK = "RastroQueNoDebeQuedar"

    def traces(self, path):
        found = {}
        for name in glob.glob(path + "*"):
            with open(name, "rb") as f:
                found[os.path.basename(name)] = f.read().count(self.MARK.encode())
        return {name: n for name, n in found.items() if n}

    def book(self, n=400):
        return {"accounts": [{"id": "a", "name": "Caja", "type": "Activo"},
                             {"id": "b", "name": "Farmacia", "type": "Gasto"}], "seq": n + 1,
                "entries": [{"id": "e%d" % i, "n": i, "date": "2026-01-15",
                             "desc": "%s %d" % (self.MARK, i),
                             "lines": [{"accountId": "b", "debit": i, "credit": 0},
                                       {"accountId": "a", "debit": 0, "credit": i}]}
                            for i in range(1, n + 1)]}

    def test_no_queda_nada_de_una_cuenta_eliminada(self):
        with mock.patch.object(config, "VERIFY_EMAIL", False), \
                mock.patch.object(config, "SECOND_FACTOR_REQUIRED", False):
            self.register("se-queda@t.local")
            token = self.register("se-va@t.local")[2]["token"]
            for n in (400, 380):
                self.assertEqual(self.call("PUT", "/api/data", self.book(n), token)[0], 200)
                self.call("POST", "/api/data/snapshots", {"reason": "import"}, token)
            self.assertTrue(self.traces(_tmp.name))
            self.assertEqual(self.call("DELETE", "/api/account", {"current": "secreta123"},
                                       token)[0], 200)
        with tempfile.TemporaryDirectory() as dest:
            backup.create_backup(_tmp.name, dest)
            self.assertEqual(self.traces(os.path.join(dest, "neverred-")), {}, "en una copia nueva")
        self.assertEqual(self.traces(_tmp.name), {}, "en la base de datos")

    def old_db(self, folder):
        """Una BD de la 2.22.0 en la que se eliminó una cuenta y se quedó otra."""
        path = os.path.join(folder, "neverred.db")
        with mock.patch.object(schema, "DB_PATH", path):
            schema.init_db()
        con = sqlite3.connect(path)
        con.execute("PRAGMA secure_delete=OFF")
        con.execute("PRAGMA user_version=0")
        con.execute("PRAGMA foreign_keys=ON")
        con.executemany("INSERT INTO users (id, name, email, password_hash, created_at, last_active,"
                        " admin) VALUES (?, 'N', ?, 'h', 1, 1, ?)",
                        [(1, "ana@t.local", 2), (2, "luis@t.local", 0)])
        con.executemany("INSERT INTO user_data VALUES (?,?,1,?)", [
            (1, json.dumps({"entries": []}), "uno"), (2, json.dumps(self.book()), "dos")])
        con.commit()
        con.execute("DELETE FROM users WHERE id = 2")
        con.commit()
        con.close()
        return path

    def rows(self, path):
        con = sqlite3.connect(path)
        try:
            return [con.execute("SELECT * FROM %s ORDER BY 1" % t).fetchall()
                    for t in ("users", "user_data", "sqlite_master", "sqlite_sequence")]
        finally:
            con.close()

    @unittest.skipIf(sqlite3.connect(":memory:").execute("PRAGMA secure_delete").fetchone()[0] == 1,
                     "este SQLite ya borra así: no hay nada que limpiar")
    def test_al_actualizar_se_limpia_lo_que_ya_habia(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.old_db(tmp)
            before = self.rows(path)
            self.assertTrue(self.traces(path))
            printed, vacuums, real = [], [], sqlite3.connect

            class Spy(sqlite3.Connection):
                def execute(self, sql, *args):
                    if sql == "VACUUM":
                        vacuums.append(1)
                    return super().execute(sql, *args)
            usage = collections.namedtuple("Usage", "total used free")
            with mock.patch.object(schema, "DB_PATH", path), \
                    mock.patch("builtins.print", lambda *a, **k: printed.append(a[0])), \
                    mock.patch.object(schema.sqlite3, "connect",
                                      lambda *a, **k: real(*a, factory=Spy, **k)):
                # Sin sitio para reescribirla: arranca igual, lo dice y lo intenta la próxima vez.
                with mock.patch.object(schema.shutil, "disk_usage", lambda p: usage(9, 9, 1)):
                    schema.init_db()
                self.assertEqual((vacuums, self.rows(path)), ([], before))
                self.assertIn("espacio", printed.pop())
                # Otro proceso la tiene ocupada: lo mismo.
                with mock.patch.object(Spy, "execute", self.busy(Spy.execute)):
                    schema.init_db()
                self.assertEqual(self.rows(path), before)
                self.assertIn("próxima vez", printed.pop())
                self.assertTrue(self.traces(path))
                schema.init_db()
                self.assertEqual(self.rows(path), before, "no se pierde nada")
                self.assertEqual(self.traces(path), {})
                schema.init_db()
            self.assertEqual((vacuums, printed), ([1], []), "una sola vez")

    @staticmethod
    def busy(real):
        def execute(con, sql, *args):
            if sql == "VACUUM":
                raise sqlite3.OperationalError("database is locked")
            return real(con, sql, *args)
        return execute

    def test_donde_sqlite_ya_borra_asi_no_se_reescribe(self):
        """Debian y la imagen de Docker: ahí /tmp es memoria, y reescribir una base grande
        la agotaría sin ganar nada."""
        with tempfile.TemporaryDirectory() as tmp:
            path = self.old_db(tmp)
            size = os.path.getsize(path)
            with mock.patch.object(schema, "DB_PATH", path), \
                    mock.patch.object(schema, "_erases_by_default", lambda: True):
                schema.init_db()
            self.assertEqual(os.path.getsize(path), size)
            con = sqlite3.connect(path)
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 1)
            con.close()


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
        st, _, data = self.confirm()  # sin idioma, se conserva el del registro
        self.assertEqual(st, 200)
        return data

    def test_el_registro_guarda_el_idioma_y_el_correo_sale_en_el(self):
        data = self.verified("de@t.local", "de")
        self.assertEqual(self.mails[0][-1], "de")
        self.assertEqual(data["user"]["lang"], "de")
        self.assertEqual(self.call("GET", "/api/me", token=data["token"])[2]["user"]["lang"], "de")

    def test_vale_el_idioma_de_quien_confirma(self):
        """Otra persona pudo pedir la cuenta en otro idioma, o en ninguno."""
        self.call("POST", "/api/register", {"email": "mezcla@t.local", "lang": "ru"})
        self.wait_mail()
        self.call("POST", "/api/register", {"email": "mezcla@t.local", "lang": "fr"})
        self.wait_mail(2)
        self.assertEqual([m[-1] for m in self.mails], ["ru", "fr"], "el correo, en el último pedido")
        self.assertEqual(self.confirm(lang="it")[2]["user"]["lang"], "it")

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


class RecorridoTest(Base):
    """Recorrido de primeros pasos (N-19): el paso llega con el usuario al entrar, para
    seguir donde se quedó también en otro equipo."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(config, "VERIFY_EMAIL", False)
        patch.start()
        self.addCleanup(patch.stop)

    def account(self, email):
        st, _, data = self.register(email)
        self.assertEqual((st, data["user"]["tour"]), (201, 0))
        return data["token"]

    def save(self, token, step):
        return self.call("PUT", "/api/me", {"tour": step}, token=token)[0]

    def me(self, token):
        return self.call("GET", "/api/me", token=token)[2]

    def test_el_paso_se_guarda_y_llega_al_entrar(self):
        token = self.account("pasos@t.local")
        for step in (1, 5, -1, 0):
            self.assertEqual(self.save(token, step), 200)
            self.assertEqual(self.me(token)["user"]["tour"], step)
            self.assertEqual(self.login("pasos@t.local")[2]["user"]["tour"], step, "en otro equipo")

    def test_no_se_mezcla_con_lo_demas_de_la_cuenta(self):
        token = self.account("junto@t.local")
        self.assertEqual(self.call("PUT", "/api/me", {"tour": 2, "lang": "de"}, token=token)[0], 200)
        before = int(time.time())
        self.assertEqual(self.call("POST", "/api/export-log", token=token)[0], 200)
        self.assertEqual(self.save(token, 3), 200)
        data = self.me(token)
        self.assertGreaterEqual(data["last_export"], before)
        self.assertEqual([data["user"][k] for k in ("name", "lang", "tour")], ["Ana", "de", 3])
        other = self.account("otra@t.local")
        self.assertEqual(self.me(other)["user"]["tour"], 0, "es de cada cuenta")

    def test_un_paso_que_no_vale_no_cambia_nada(self):
        token = self.account("malo@t.local")
        self.save(token, 4)
        for bad in (True, "3", 1.5, -2, 100, [1], {}):
            self.assertEqual(self.save(token, bad), 400, bad)
        # Con un paso que no vale tampoco se guarda lo que lo acompaña.
        self.assertEqual(self.call("PUT", "/api/me", {"name": "Bea", "tour": 100}, token=token)[0], 400)
        self.assertEqual(self.save(None, 1), 401)
        user = self.me(token)["user"]
        self.assertEqual((user["tour"], user["name"]), (4, "Ana"))

    def test_se_borra_con_la_cuenta(self):
        token = self.account("fuera@t.local")
        self.save(token, 4)
        user_id = self.me(token)["user"]["id"]
        count = lambda con: con.execute("SELECT COUNT(*) FROM user_flags WHERE user_id = ?", (user_id,)).fetchone()[0]
        con = self.db()
        self.addCleanup(con.close)
        self.assertEqual(count(con), 1)
        self.assertEqual(self.call("DELETE", "/api/account", {"current": "secreta123"}, token=token)[0], 200)
        self.assertEqual(count(con), 0)

    def test_una_bd_de_2_20_gana_la_columna_y_la_2_20_la_ignora(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "vieja.db")
        with mock.patch.object(schema, "DB_PATH", path):
            schema.init_db()
        con = sqlite3.connect(path)
        self.addCleanup(lambda: [os.remove(os.path.join(tmp, f)) for f in os.listdir(tmp)] and os.rmdir(tmp))
        self.addCleanup(con.close)
        con.execute("DROP TABLE user_flags")  # como la creaba la 2.20.0
        con.execute("CREATE TABLE user_flags (user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,"
                    " last_export INTEGER NOT NULL DEFAULT 0)")
        con.execute("INSERT INTO user_flags VALUES (7, 123)")
        con.commit()
        with mock.patch.object(schema, "DB_PATH", path):
            schema.init_db()
            schema.init_db()  # idempotente
        self.assertEqual(con.execute("SELECT * FROM user_flags").fetchall(), [(7, 123, 0)])
        # Lo que escribe la 2.20.0 sigue valiendo si se vuelve a ella.
        for user_id, when in ((7, 456), (8, 789)):
            con.execute("INSERT INTO user_flags (user_id, last_export) VALUES (?,?) "
                        "ON CONFLICT(user_id) DO UPDATE SET last_export=excluded.last_export", (user_id, when))
        self.assertEqual(con.execute("SELECT * FROM user_flags").fetchall(), [(7, 456, 0), (8, 789, 0)])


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


class MigracionDispositivoTest(unittest.TestCase):
    def test_bd_de_2_17_conserva_las_sesiones_abiertas(self):
        """U-48: la columna nueva queda vacía en las sesiones que ya estaban."""
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "vieja.db")
        try:
            with mock.patch.object(schema, "DB_PATH", path):
                schema.init_db()
                con = sqlite3.connect(path)
                con.execute("INSERT INTO users (name, email, password_hash, created_at)"
                            " VALUES ('Ana', 'ana@t.local', 'x', 1)")
                con.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen)"
                            " VALUES ('h', 1, 10, 20, 15)")
                # Como la dejó la 2.17.0: sin la columna. Se rehace la tabla porque el
                # SQLite de Python 3.9 puede no saber quitar columnas.
                cols = [r[1] for r in con.execute("PRAGMA table_info(sessions)") if r[1] != "device"]
                self.assertIn("last_seen", cols)
                con.execute("CREATE TABLE vieja AS SELECT %s FROM sessions" % ", ".join(cols))
                con.execute("DROP TABLE sessions")
                con.execute("ALTER TABLE vieja RENAME TO sessions")
                con.commit()
                con.close()
                schema.init_db()
                schema.init_db()  # idempotente
                con = sqlite3.connect(path)
                self.assertEqual(con.execute("SELECT token_hash, user_id, created_at, expires_at,"
                                             " last_seen, device FROM sessions").fetchall(),
                                 [("h", 1, 10, 20, 15, "")])
                con.close()
        finally:
            for name in os.listdir(tmp):
                os.remove(os.path.join(tmp, name))
            os.rmdir(tmp)


if __name__ == "__main__":
    unittest.main()
