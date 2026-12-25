"""Rutas de la verificación en dos pasos (N-10): el segundo paso del acceso, activarla,
quitarla y renovar los códigos de recuperación.

Mixin del `Handler` de server.py, como los demás `routes_*.py`. Los códigos y los permisos
están en twofactor.py.
"""
import ratelimit
import secretbox
import twofactor
from auditlog import audit
from auth import public_user, token_hash, verify_password
from schema import db

# Por qué no vale un código (twofactor.use_code). Nunca 401: la app cerraría la sesión.
PROBLEMS = {
    "missing": (403, {"error": "Escribe el código de la verificación en dos pasos."}),
    "wrong": (403, {"error": "El código no es correcto. Si vuelve a fallar, comprueba que el "
                             "móvil y el equipo están en hora."}),
    "used": (403, {"error": "Ese código ya se ha usado. Espera a que salga el siguiente."}),
    "recovery": (403, {"error": "El código de recuperación no es correcto o ya se ha usado."}),
    "limited": (429, {"error": "Demasiados intentos. Espera unos minutos o usa un código de "
                               "recuperación."}),
    "unreadable": (500, {"error": "El servidor no puede comprobar los códigos de la aplicación. "
                                  "Usa un código de recuperación."}),
}
EXPIRED = "Ha pasado demasiado tiempo. Empieza otra vez."


class TwoFactorRoutes:
    def _password_ok(self, user, body, denied=None):
        """Lo que no se puede deshacer, o deja entrar a otro, pide la contraseña aunque la
        sesión sea válida: frena el daño si la roban. Con tope, o se podría adivinar (S-31).
        Si no vale, responde, anota `denied` en la auditoría y devuelve False."""
        key = "clave:%d" % user["id"]
        if ratelimit.rate_limited(key):
            self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
            return False
        if not verify_password(str(body.get("current") or ""), user["password_hash"]):
            if denied:
                audit(denied, user["id"])
            self._send_json(403, {"error": "La contraseña no es correcta."})
            return False
        ratelimit.rate_refund(key)
        return True

    def _second_factor(self, user, text, scope="sesion"):
        """El código, si la cuenta usa la verificación. Se gasta, así que va después de las
        demás comprobaciones. Si no vale, responde y devuelve False."""
        if not user["totp_secret"]:
            return True
        problem = twofactor.use_code(user, text, scope)
        if problem:
            self._problem(problem)
        return not problem

    def _problem(self, problem):
        status, body = PROBLEMS[problem]
        self._send_json(status, dict(body, code="second_factor"))

    def _api_login_code(self):
        """Segundo paso del acceso, con el permiso que dio _api_login al ver bien la
        contraseña. Hasta aquí no hay sesión."""
        if self._ip_limited("codigo"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json() or {}
        con = db()
        user, _ = twofactor.read_ticket(con, "login", body.get("ticket"))
        con.close()
        if user is None:
            return self._send_json(403, {"error": EXPIRED, "code": "ticket"})
        if not self._second_factor(user, body.get("code"), "entrar"):
            return None
        self._ip_refund("codigo")
        audit("login", user["id"])
        extra = {}
        if not twofactor.from_app(body.get("code")):
            con = db()
            extra["recovery_left"] = twofactor.recovery_left(con, user["id"])  # para avisar
            con.close()
        self._open_session(200, user, body.get("remember", True) is not False, **extra)

    def _api_second_factor(self):
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        left = twofactor.recovery_left(con, user["id"])
        con.close()
        self._send_json(200, {"on": bool(user["totp_secret"]),
                              "required": twofactor.required(user), "recovery_left": left})

    def _api_second_factor_setup(self):
        """Una clave nueva para escanear. No cambia nada hasta que se comprueba con un código
        (_api_second_factor_enable). Si ya hay una, es para cambiar de móvil y pide código."""
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json() or {}
        if not self._password_ok(user, body):
            return None
        secret = twofactor.new_secret()
        try:
            sealed = secretbox.encrypt(secret)
        except secretbox.SecretKeyError:  # el motivo ya salió en el registro al arrancar
            return self._send_json(500, {
                "error": "No se puede activar: este servidor no puede cifrar tu clave "
                         "(revisa su secret.key)."})
        if not self._second_factor(user, body.get("code")):
            return None
        self._send_json(200, {"secret": secret, "ticket": twofactor.ticket(
            "setup", user, twofactor.SETUP_TTL, sealed)})

    def _api_second_factor_enable(self):
        """La activa si el código demuestra que la aplicación tiene la clave. Cierra las demás
        sesiones: quien hubiera entrado solo con la contraseña se queda fuera."""
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json() or {}
        con = db()
        try:
            row, sealed = twofactor.read_ticket(con, "setup", body.get("ticket"))
            secret = secretbox.decrypt(sealed)
            if row is None or row["id"] != user["id"] or not secret:
                return self._send_json(403, {"error": EXPIRED, "code": "ticket"})
            step = twofactor.matching_step(secret, body.get("code"))
            if step is None:
                return self._problem("wrong" if twofactor.clean(body.get("code")) else "missing")
            codes = twofactor.turn_on(con, row, sealed, step)
            if codes is None:
                con.rollback()
                return self._send_json(403, {"error": EXPIRED, "code": "ticket"})
            con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                        (user["id"], token_hash(self._current_token() or "")))
            con.commit()
            row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        finally:
            con.close()
        audit("2fa_on", user["id"])
        self._send_json(200, {"user": public_user(row), "recovery_codes": codes})

    def _api_second_factor_disable(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        if twofactor.required(user):
            return self._send_json(403, {
                "error": "En este servidor la verificación en dos pasos es obligatoria."})
        body = self._read_json() or {}
        if not self._password_ok(user, body) or not self._second_factor(user, body.get("code")):
            return None
        con = db()
        twofactor.turn_off(con, user["id"])
        con.commit()
        con.close()
        audit("2fa_off", user["id"])
        self._send_json(200, {"ok": True})

    def _api_second_factor_recovery(self):
        """Códigos de recuperación nuevos; los anteriores dejan de valer."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        if not user["totp_secret"]:
            return self._send_json(409, {"error": "La verificación en dos pasos no está activada."})
        body = self._read_json() or {}
        if not self._password_ok(user, body) or not self._second_factor(user, body.get("code")):
            return None
        con = db()
        codes = twofactor.new_recovery_codes(con, user["id"])
        con.commit()
        con.close()
        audit("2fa_codes", user["id"])
        self._send_json(200, {"recovery_codes": codes})

    def _api_second_factor_later(self):
        """«Ahora no»: no se vuelve a ofrecer. Sigue estando en el menú de la cuenta."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        con.execute("UPDATE users SET totp_asked = 1 WHERE id = ?", (user["id"],))
        con.commit()
        con.close()
        self._send_json(200, {"ok": True})
