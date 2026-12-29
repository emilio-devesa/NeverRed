"""Rutas de cuenta y sesión: registro, acceso, contraseña, recuperación,
nombre, condiciones aceptadas, sesiones abiertas, demo y borrado de la cuenta.

Mixin del `Handler` de server.py, como los demás `routes_*.py`. Usa del
Handler: `_auth_user`, `_new_session`, `_set_session_cookie`,
`_clear_session_cookie`, `_current_token`, `_read_json`, `_send_json`,
`client_ip` y `_foreign_write` (este último lo aplica el despacho). De
routes_twofactor.py, `_password_ok` y `_second_factor`.
"""
import hashlib
import secrets
import sqlite3
import threading
import time

import config
import mail
import ratelimit
import twofactor
from auditlog import audit
from auth import (
    PBKDF2_ITERATIONS,
    _DUMMY_HASH,
    email_ok,
    hash_password,
    password_ok,
    public_user,
    token_hash,
    verify_password,
)
from accounts import ONLY_ADMIN, needed_admin, sweep_accounts
from demo import DEMO_DOMAIN, DEMO_NAME, demo_data, is_demo_email, new_demo_email
from money import api_data_to_blob, dump_blob
from schema import NEW_ADMIN_SQL, db, erase_user, etag_of
from static import lang_table


def _lang(value):
    """Idioma válido de la interfaz, o '' si no lo es (2.15.0)."""
    return value if isinstance(value, str) and value in config.LANGS else ""


def _row_lang(row):
    return row["lang"] if "lang" in row.keys() else ""


def _is_terms_version(value):
    """La versión vigente, como número: `true` no vale (en Python, True == 1)."""
    return type(value) is int and value == config.TERMS_VERSION


def request_account(email, lang):
    """Primer paso del registro con confirmación (S-44, S-45, S-51): crea la
    cuenta sin confirmar, si no existe, y manda el enlace. Va en otro hilo: el
    tiempo de respuesta diría si el correo ya tenía cuenta."""
    now = int(time.time())
    con = db()
    try:
        # Sin nombre ni contraseña: los pone quien abra el enlace (_api_verify).
        cur = con.execute(
            "INSERT OR IGNORE INTO users (name, email, password_hash, created_at, email_verified,"
            " lang) VALUES ('', ?, '', ?, 0, ?)", (email, now, lang))
        new_id = cur.lastrowid if cur.rowcount else None
        if new_id:
            con.execute("INSERT INTO user_data (user_id, data, updated_at, etag)"
                        " VALUES (?, '{}', ?, ?)", (new_id, now, etag_of({})))
        else:
            # Otro enlace para una cuenta sin confirmar: su plazo empieza de nuevo.
            con.execute("UPDATE users SET created_at = ?, lang = ? WHERE email = ?"
                        " AND email_verified = 0", (now, lang, email))
        con.commit()
        if new_id:
            audit("register", new_id, email)
        user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is not None:
            send_verification(con, user, now)
    except Exception as e:  # nadie espera el resultado: que al menos conste
        print("[neverred] No se pudo preparar un registro: %s" % e)
    finally:
        con.close()


def reset_link(con, user_id, base):
    """Un enlace para elegir contraseña, que vale una vez; los anteriores dejan de valer.
    No confirma. El token va tras `#`: el navegador no lo manda al servidor ni al proxy,
    así que no queda en sus registros (S-26)."""
    token, now = secrets.token_urlsafe(32), int(time.time())
    con.execute("DELETE FROM password_resets WHERE user_id = ?", (user_id,))
    con.execute("INSERT INTO password_resets (token_hash, user_id, created_at, expires_at)"
                " VALUES (?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(),
                                      user_id, now, now + mail.RESET_TTL))
    return "%s/#reset=%s" % (base, token)


def request_reset(email):
    """Prepara y manda el enlace para recuperar la contraseña. En otro hilo, como
    el registro: lo que se tardaba en responder decía qué correos tienen cuenta
    (S-66)."""
    con = db()
    try:
        user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None:
            return
        if not user["email_verified"]:
            # Aún no hay contraseña que cambiar: el enlace para elegirla (S-51).
            return send_verification(con, user, int(time.time()))
        # Por encima del tope de la cuenta no se envía nada, y tampoco se dice:
        # un 429 aquí diría que la cuenta existe.
        if ratelimit.rate_limited(ratelimit.account_key("reset:" + email),
                                  ratelimit.RESET_ACCOUNT_MAX):
            return
        link = reset_link(con, user["id"], mail.APP_URL)
        con.commit()
    except Exception as e:  # nadie espera el resultado: que al menos conste
        return print("[neverred] No se pudo preparar una recuperación: %s" % e)
    finally:
        con.close()
    audit("reset_request", user["id"])
    mail._deliver_reset_email(email, link, *mail.lang_args(_row_lang(user)))


def send_verification(con, user, now):
    """Manda el enlace de confirmación, o el aviso de «ya tienes cuenta» si
    está confirmada. Como la recuperación, con tope por cuenta (S-38)."""
    if ratelimit.rate_limited(ratelimit.account_key("verify:" + user["email"]),
                              ratelimit.RESET_ACCOUNT_MAX):
        return
    if user["email_verified"]:
        threading.Thread(target=mail.deliver, daemon=True, args=(
            mail._send_existing_email, user["email"], mail.APP_URL + "/",
            *mail.lang_args(_row_lang(user)))).start()
        return
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM email_verifications WHERE user_id = ?", (user["id"],))
    con.execute("INSERT INTO email_verifications (token_hash, user_id, created_at, expires_at)"
                " VALUES (?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(),
                                      user["id"], now, now + config.VERIFY_TTL))
    con.commit()
    # Tras `#`: el token no llega al servidor ni a los registros del proxy (S-26).
    threading.Thread(target=mail.deliver, daemon=True, args=(
        mail._send_verify_email, user["email"], "%s/#verify=%s" % (mail.APP_URL, token),
        config.VERIFY_TTL, *mail.lang_args(_row_lang(user)))).start()


def _flags(user_id):
    """Su última exportación y el paso del recorrido de primeros pasos (N-19)."""
    con = db()
    row = con.execute("SELECT last_export, tour FROM user_flags WHERE user_id = ?", (user_id,)).fetchone()
    con.close()
    return dict(row) if row else {"last_export": 0, "tour": 0}


class AuthRoutes:
    def _open_session(self, code, row, remember=True, **extra):
        """Abre la sesión y responde con ella (y con `extra`). Sin «Recuérdame» dura como
        mucho un día y la cookie se va al cerrar el navegador, que tampoco guarda quién
        entró ni su libro (S-61)."""
        days = config.SESSION_DAYS if remember else 1
        token = self._new_session(row["id"], days)
        self._set_session_cookie(token, days if remember else 0)
        user = dict(public_user(row), remember=days > 1, tour=_flags(row["id"])["tour"])
        self._send_json(code, {"token": token, "user": user, **extra})

    def _api_register(self):
        if not config.REGISTRATION_ENABLED:
            return self._send_json(403, {"error": "El registro está cerrado en este servidor."})
        if self._ip_limited("registro"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        email = str(body.get("email") or "").strip().lower()
        if not email_ok(email) or is_demo_email(email):
            return self._send_json(400, {"error": "Correo electrónico no válido."})
        if config.VERIFY_EMAIL:
            return self._register_pending(email, _lang(body.get("lang")))
        fields = self._account_fields(body)
        if fields is None:
            return None
        con = db()
        if con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
            con.close()
            return self._send_json(409, {"error": "Ese correo ya está registrado. Inicia sesión."})
        try:
            cur = con.execute(
                "INSERT INTO users (name, password_hash, terms_version, terms_at, lang,"
                " email, created_at, admin) VALUES (?,?,?,?,?,?,?," + NEW_ADMIN_SQL + ")",
                fields + (email, int(time.time())),
            )
            user_id = cur.lastrowid
            con.execute(
                "INSERT INTO user_data (user_id, data, updated_at, etag)"
                " VALUES (?, '{}', ?, ?)",
                (user_id, int(time.time()), etag_of({})),
            )
        except sqlite3.IntegrityError:
            # Carrera: otro hilo registró el mismo email entre el check y el
            # INSERT (el índice UNIQUE manda). Mismo mensaje que el check.
            con.rollback()
            con.close()
            return self._send_json(409, {"error": "Ese correo ya está registrado. Inicia sesión."})
        con.commit()
        user = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        con.close()
        audit("register", user_id, email)
        self._open_session(201, user, body.get("remember", True) is not False)

    def _account_fields(self, body):
        """(nombre, contraseña cifrada, condiciones, fecha, idioma) de una cuenta
        nueva. Si algo no vale, responde el error y devuelve None."""
        name = str(body.get("name") or "").strip()[:40] or "contable"
        password = str(body.get("password") or "")
        if not password_ok(password):
            self._send_json(
                400, {"error": "La contraseña debe tener entre 8 y 256 caracteres."}
            )
            return None
        accepted = _is_terms_version(body.get("terms"))
        if config.TERMS_REQUIRED and not accepted:
            self._send_json(400, {
                "error": "Para crear la cuenta, acepta las condiciones de uso y la "
                         "política de privacidad.", "code": "terms"})
            return None
        terms = (config.TERMS_VERSION, int(time.time())) if accepted else (0, 0)
        return (name, hash_password(password)) + terms + (_lang(body.get("lang")),)

    def _register_pending(self, email, lang):
        """Registro con confirmación del correo (S-44). La respuesta es la misma
        exista o no la cuenta: lo distinto va por correo (S-45). Solo cuenta el
        correo: si se guardara aquí una contraseña, cualquiera podría dejar la
        suya en la cuenta de otro y esperar a que la confirme (S-51)."""
        if config.REGISTER_PER_IP_DAY and self._ip_limited(
                "registro-dia", config.REGISTER_PER_IP_DAY, 86400):
            return self._send_json(429, {"error": "Demasiadas cuentas nuevas desde esta red. "
                                                  "Vuelve a intentarlo mañana."})
        threading.Thread(target=request_account, daemon=True, args=(email, lang)).start()
        self._send_json(202, {"pending": True})

    def _api_verify(self):
        """Enlace de confirmación (S-44, S-51). Con `token` a secas dice de qué
        correo es y no cambia nada. Con `password` (y `name`, `terms` y `lang`)
        crea la cuenta con esos datos y abre la sesión: los pone quien recibió
        el enlace, que es quien tiene el buzón."""
        if self._ip_limited("confirmar"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json() or {}
        th = hashlib.sha256(str(body.get("token") or "").encode()).hexdigest()
        invalid = {"error": "Enlace inválido o caducado. Regístrate de nuevo para recibir otro.",
                   "code": "link"}
        con = db()
        user = con.execute(
            "SELECT u.id, u.email, u.lang FROM email_verifications v JOIN users u"
            " ON u.id = v.user_id WHERE v.token_hash = ? AND v.expires_at > ?"
            " AND u.email_verified = 0", (th, int(time.time()))).fetchone()
        con.close()
        if user is None:
            return self._send_json(400, invalid)
        self._ip_refund("confirmar")  # el tope es para quien prueba enlaces
        if "password" not in body:
            return self._send_json(200, {"pending": True, "email": user["email"]})
        fields = self._account_fields(body)
        if fields is None:
            return None
        con = db()
        # El enlace vale una vez: de dos peticiones a la vez, gana la primera.
        used = con.execute("DELETE FROM email_verifications WHERE token_hash = ?", (th,)).rowcount
        if used:
            con.execute("UPDATE users SET name = ?, password_hash = ?, terms_version = ?,"
                        " terms_at = ?, lang = ?, email_verified = 1, admin = " + NEW_ADMIN_SQL
                        + " WHERE id = ?", fields[:-1] + (fields[-1] or user["lang"], user["id"]))
        con.commit()
        row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        con.close()
        if not used or row is None:
            return self._send_json(400, invalid)
        audit("email_verified", row["id"])
        self._open_session(200, row)

    def _api_login(self):
        if self._ip_limited("entrar"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        if is_demo_email(email):
            # Las demos no tienen contraseña: se entra con «Probar la demo» (S-48).
            return self._send_json(403, {"error": "La demo se abre con el botón «Probar la demo»."})
        if ratelimit.rate_limited(ratelimit.account_key(email), ratelimit.RATE_MAX * ratelimit.ACCOUNT_FACTOR):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        con = db()
        user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        con.close()
        # Sin cuenta, o sin confirmar y por tanto sin contraseña (S-51), se
        # comprueba el hash señuelo: el tiempo no dice cuál de los dos casos es.
        stored = user["password_hash"] if user is not None else ""
        ok = verify_password(password, stored or _DUMMY_HASH) and bool(stored)
        if not ok:
            audit("login_fail", None, email)
            return self._send_json(401, {"error": "Correo o contraseña incorrectos."})
        try:
            stored_iters = int(user["password_hash"].split("$")[1])
        except Exception:
            stored_iters = 0
        if stored_iters != PBKDF2_ITERATIONS:
            # Re-hash oportunista: endurece hashes creados con parámetros viejos.
            con = db()
            con.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                        (hash_password(password), user["id"]))
            con.commit()
            user = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
            con.close()
        if not user["email_verified"]:
            # Cuenta anterior a la 2.16.0, con contraseña pero sin confirmar: se
            # reenvía el enlace (con tope) y no se abre sesión (S-44).
            con = db()
            try:
                send_verification(con, user, int(time.time()))
            finally:
                con.close()
            return self._send_json(403, {
                "error": "Confirma tu correo para entrar: te hemos enviado el enlace otra vez.",
                "code": "unverified"})
        self._ip_refund("entrar")
        ratelimit.rate_refund(ratelimit.account_key(email))
        if user["totp_secret"]:
            # La contraseña vale, pero aún no hay sesión: falta el código (_api_login_code).
            return self._send_json(401, {
                "error": "Falta el código de la verificación en dos pasos.",
                "code": "second_factor",
                "ticket": twofactor.ticket("login", user, twofactor.LOGIN_TTL)})
        audit("login", user["id"])
        self._open_session(200, user, body.get("remember", True) is not False)

    def _api_password(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        current = str(body.get("current") or "")
        new = str(body.get("new") or "")
        # Con la sesión robada se podría adivinar la contraseña (S-31).
        if ratelimit.rate_limited("clave:%d" % user["id"]):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        if not verify_password(current, user["password_hash"]):
            return self._send_json(403, {"error": "La contraseña actual no es correcta."})
        ratelimit.rate_refund("clave:%d" % user["id"])
        if not password_ok(new):
            return self._send_json(
                400, {"error": "La nueva contraseña debe tener entre 8 y 256 caracteres."}
            )
        if not self._second_factor(user, body.get("code")):
            return None
        mine = token_hash(self._current_token() or "")
        con = db()
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                    (hash_password(new), user["id"]))
        # Cierra las demás sesiones (la actual sigue válida)
        con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                    (user["id"], mine))
        # Y los enlaces de recuperación ya pedidos: quien tuviera uno se quedaba con la
        # cuenta aunque la contraseña se cambiara justo por eso (S-74).
        con.execute("DELETE FROM password_resets WHERE user_id = ?", (user["id"],))
        con.commit()
        con.close()
        audit("password_change", user["id"])
        self._send_json(200, {"ok": True})

    def _api_terms(self):
        """Acepta la versión vigente de las condiciones y la privacidad (S-49).
        Se guarda la versión y cuándo; el frontal la pide si cambia."""
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json() or {}
        if not _is_terms_version(body.get("version")):
            return self._send_json(409, {"error": "Las condiciones han cambiado. Recarga la "
                                                  "página para leer las vigentes."})
        con = db()
        con.execute("UPDATE users SET terms_version = ?, terms_at = ? WHERE id = ?",
                    (config.TERMS_VERSION, int(time.time()), user["id"]))
        con.commit()
        row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        con.close()
        audit("terms_accept", user["id"], str(config.TERMS_VERSION))
        self._send_json(200, {"user": public_user(row)})

    def _api_logout(self):
        token = self._current_token()
        if token:
            con = db()
            row = con.execute("SELECT user_id FROM sessions WHERE token_hash = ?",
                              (token_hash(token),)).fetchone()
            if row is not None and self._other_page(row["user_id"]):
                # La sesión es de otra cuenta, abierta en otra pestaña (D-131): sigue.
                con.close()
                return self._send_json(200, {"ok": True})
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
            con.commit()
            con.close()
        self._clear_session_cookie()
        self._send_json(200, {"ok": True})

    def _api_me(self):
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        flags = _flags(user["id"])
        self._send_json(200, {
            "user": dict(public_user(user), remember=user["session_seconds"] > 86400, tour=flags["tour"]),
            "last_export": flags["last_export"]})

    def _api_rename(self):
        """Cambia el nombre de la cuenta (N-9), su idioma (2.15.0) o el paso del
        recorrido (N-19): lo que venga en el cuerpo. El correo no se cambia aquí."""
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        lang = body.get("lang")
        if lang is not None and not _lang(lang):
            return self._send_json(400, {"error": "Idioma no disponible."})
        tour = body.get("tour")
        if tour is not None and (type(tour) is not int or not -1 <= tour <= 99):
            return self._send_json(400, {"error": "Cuerpo inválido."})
        name = body.get("name")
        if name is not None or (lang is None and tour is None):
            name = name.strip() if isinstance(name, str) else ""
            if not name or len(name) > 40:
                return self._send_json(400, {"error": "El nombre debe tener entre 1 y 40 caracteres."})
        con = db()
        if name is not None:
            con.execute("UPDATE users SET name = ? WHERE id = ?", (name, user["id"]))
        if lang is not None:
            con.execute("UPDATE users SET lang = ? WHERE id = ?", (lang, user["id"]))
        if tour is not None:
            con.execute("INSERT INTO user_flags (user_id, tour) VALUES (?,?) "
                        "ON CONFLICT(user_id) DO UPDATE SET tour=excluded.tour", (user["id"], tour))
        con.commit()
        row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        con.close()
        if name is not None:
            audit("rename", user["id"])
        self._send_json(200, {"user": public_user(row)})

    def _api_reset_request(self):
        if self._ip_limited("recuperar"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json() or {}
        email = str(body.get("email") or "").strip().lower()
        # La misma respuesta, y en el mismo tiempo, exista o no el correo: lo demás
        # va en otro hilo (S-32, S-66). Una demo no tiene contraseña ni buzón:
        # cuenta como que no existe (S-62).
        if not is_demo_email(email):
            threading.Thread(target=request_reset, daemon=True, args=(email,)).start()
        self._send_json(200, {"ok": True})

    def _api_reset_confirm(self):
        if self._ip_limited("restablecer"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        token = str(body.get("token") or "")
        new = str(body.get("new") or "")
        if not password_ok(new):
            return self._send_json(
                400, {"error": "La nueva contraseña debe tener entre 8 y 256 caracteres."})
        th = hashlib.sha256(token.encode()).hexdigest()
        con = db()
        row = con.execute(
            "SELECT * FROM password_resets WHERE token_hash = ? AND expires_at > ?",
            (th, int(time.time()))).fetchone()
        con.close()
        if row is None:
            return self._send_json(400, {"error": "Enlace inválido o caducado."})
        password_hash = hash_password(new)  # lento: antes de reservar la escritura
        con = db()
        # Vale una vez: de dos peticiones a la vez, gana la primera (S-62). Quien
        # abre el enlace tiene el buzón, así que el correo queda confirmado.
        used = con.execute("DELETE FROM password_resets WHERE token_hash = ?", (th,)).rowcount
        if used:
            con.execute("UPDATE users SET password_hash = ?, email_verified = 1 WHERE id = ?",
                        (password_hash, row["user_id"]))
            con.execute("DELETE FROM password_resets WHERE user_id = ?", (row["user_id"],))
            con.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
        con.commit()
        con.close()
        if not used:
            return self._send_json(400, {"error": "Enlace inválido o caducado."})
        audit("reset_confirm", row["user_id"])
        self._send_json(200, {"ok": True})

    def _api_delete_account(self):
        user = self._auth_user(pending=True)
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        # Borrarlo todo es irreversible: exige la contraseña actual, y el código si la
        # cuenta lo usa, aunque la sesión sea válida.
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        con = db()
        try:
            if needed_admin(con, user["id"]):
                return self._send_json(409, ONLY_ADMIN)
            if not self._password_ok(user, body, "account_delete_denied") \
                    or not self._second_factor(user, body.get("code")):
                return None
            # Otra vez, con la escritura reservada: de dos administradores que se van a la
            # vez, el último no puede.
            con.execute("BEGIN IMMEDIATE")
            if needed_admin(con, user["id"]):
                return self._send_json(409, ONLY_ADMIN)
            # "Eliminar mi cuenta" debe borrar su estela también del registro de
            # auditoría (dura 90 días): se anonimiza conservando el contador de
            # hechos para la métrica global (schema.erase_user).
            erase_user(con, user["id"], user["email"])
            con.commit()
        finally:
            con.close()
        audit("account_delete")
        self._send_json(200, {"ok": True})

    def _api_sessions(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        mine = token_hash(self._current_token() or "")
        con = db()
        rows = con.execute(
            "SELECT token_hash, created_at, expires_at, device FROM sessions WHERE user_id = ?"
            " AND expires_at > ? ORDER BY created_at",
            (user["id"], int(time.time()))).fetchall()
        con.close()
        self._send_json(200, {"sessions": [
            {"id": t[:12], "current": t == mine, "created_at": c, "expires_at": e,
             "device": d}
            for t, c, e, d in rows]})

    def _api_sessions_rotate(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        mine = token_hash(self._current_token() or "")
        con = db()
        cur = con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                          (user["id"], mine))
        con.commit()
        con.close()
        audit("sessions_rotate", user["id"], "cerradas=%d" % cur.rowcount)
        self._send_json(200, {"ok": True, "closed": cur.rowcount})

    def _api_demo(self):
        """Entrar a probar sin registrarse: una cuenta temporal propia de este
        visitante, con datos de muestra, que se borra a las DEMO_TTL horas.
        Nadie más la ve ni puede entrar en ella (S-48)."""
        if not config.DEMO_ENABLED:
            return self._send_json(403, {"error": "La demo está desactivada en este servidor."})
        if self._ip_limited("demo"):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        texts = lang_table(_lang((self._read_json() or {}).get("lang")))
        now = int(time.time())
        con = db()
        try:
            sweep_accounts(con, now)
            con.commit()
            live = con.execute("SELECT COUNT(*) FROM users WHERE email LIKE ?",
                               ("%@" + DEMO_DOMAIN,)).fetchone()[0]
            if live >= config.DEMO_MAX:
                return self._send_json(503, {"error": "La demo está muy solicitada. "
                                                      "Prueba de nuevo en un rato."})
            # Contraseña aleatoria que no se guarda en ningún sitio: la cuenta
            # solo se abre con esta sesión.
            cur = con.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,?,?)",
                (DEMO_NAME, new_demo_email(), hash_password(secrets.token_urlsafe(24)), now))
            user_id = cur.lastrowid
            blob = api_data_to_blob(demo_data(lambda text: texts.get(text, text)))
            con.execute("INSERT INTO user_data (user_id, data, updated_at, etag) VALUES (?,?,?,?)",
                        (user_id, dump_blob(blob), now, etag_of(blob)))
            con.commit()
            user = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        finally:
            con.close()
        audit("demo", user_id)
        # Sesión de navegador: se cierra con él, y la cuenta caduca igualmente.
        self._open_session(200, user, remember=False)
