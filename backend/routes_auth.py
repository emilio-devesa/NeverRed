"""Rutas de cuenta y sesión: registro, acceso, contraseña, recuperación,
nombre, condiciones aceptadas, sesiones abiertas, demo y borrado de la cuenta.

Mixin del `Handler` de server.py, como los demás `routes_*.py`. Usa del
Handler: `_auth_user`, `_new_session`, `_set_session_cookie`,
`_clear_session_cookie`, `_current_token`, `_read_json`, `_send_json`,
`client_ip` y `_foreign_write` (este último lo aplica el despacho).
"""
import hashlib
import secrets
import sqlite3
import threading
import time

import config
import mail
import ratelimit
from auditlog import audit
from auth import (
    EMAIL_RE,
    PBKDF2_ITERATIONS,
    _DUMMY_HASH,
    hash_password,
    password_ok,
    public_user,
    token_hash,
    verify_password,
)
from accounts import sweep_accounts
from demo import DEMO_DOMAIN, DEMO_NAME, demo_data, is_demo_email, new_demo_email
from money import api_data_to_blob, dump_blob
from schema import db, erase_user, etag_of


def _lang(value):
    """Idioma válido de la interfaz, o '' si no lo es (2.15.0)."""
    return value if isinstance(value, str) and value in config.LANGS else ""


def _row_lang(row):
    return row["lang"] if "lang" in row.keys() else ""


def _is_terms_version(value):
    """La versión vigente, como número: `true` no vale (en Python, True == 1)."""
    return type(value) is int and value == config.TERMS_VERSION


class AuthRoutes:
    def _api_register(self):
        if not config.REGISTRATION_ENABLED:
            return self._send_json(403, {"error": "El registro está cerrado en este servidor."})
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        name = str(body.get("name") or "").strip()[:40] or "contable"
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        if not EMAIL_RE.match(email) or is_demo_email(email):
            return self._send_json(400, {"error": "Correo electrónico no válido."})
        if not password_ok(password):
            return self._send_json(
                400, {"error": "La contraseña debe tener entre 8 y 256 caracteres."}
            )
        accepted = _is_terms_version(body.get("terms"))
        if config.TERMS_REQUIRED and not accepted:
            return self._send_json(400, {
                "error": "Para crear la cuenta, acepta las condiciones de uso y la "
                         "política de privacidad.", "code": "terms"})
        terms = (config.TERMS_VERSION, int(time.time())) if accepted else (0, 0)
        lang = _lang(body.get("lang"))
        if config.VERIFY_EMAIL:
            return self._register_pending(name, email, password, terms, lang)
        con = db()
        if con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
            con.close()
            return self._send_json(409, {"error": "Ese correo ya está registrado. Inicia sesión."})
        try:
            cur = con.execute(
                "INSERT INTO users (name, email, password_hash, created_at,"
                " terms_version, terms_at, lang) VALUES (?,?,?,?,?,?,?)",
                (name, email, hash_password(password), int(time.time())) + terms + (lang,),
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
        remember = body.get("remember", True) is not False
        token = self._new_session(user_id, config.SESSION_DAYS if remember else 1)
        self._set_session_cookie(token, config.SESSION_DAYS if remember else 0)
        self._send_json(201, {"token": token, "user": public_user(user)})

    def _register_pending(self, name, email, password, terms, lang=""):
        """Registro con confirmación del correo (S-44, S-45). La respuesta es
        la misma exista o no la cuenta: lo distinto va por correo. No abre
        sesión: sin confirmar no se guarda nada."""
        if ratelimit.rate_limited("registro:" + self.client_ip(),
                                  config.REGISTER_PER_IP_DAY, 86400):
            return self._send_json(429, {"error": "Demasiadas cuentas nuevas desde esta red. "
                                                  "Vuelve a intentarlo mañana."})
        # El hash se calcula siempre: si solo se hiciera con correos nuevos,
        # el tiempo de respuesta diría cuáles ya existen.
        password_hash = hash_password(password)
        now = int(time.time())
        con = db()
        try:
            user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user is None:
                try:
                    cur = con.execute(
                        "INSERT INTO users (name, email, password_hash, created_at, email_verified,"
                        " terms_version, terms_at, lang) VALUES (?,?,?,?,0,?,?,?)",
                        (name, email, password_hash, now) + terms + (lang,))
                    con.execute("INSERT INTO user_data (user_id, data, updated_at, etag)"
                                " VALUES (?, '{}', ?, ?)", (cur.lastrowid, now, etag_of({})))
                    con.commit()
                    user = con.execute("SELECT * FROM users WHERE id = ?",
                                       (cur.lastrowid,)).fetchone()
                    audit("register", user["id"], email)
                except sqlite3.IntegrityError:
                    con.rollback()  # carrera: la otra petición ya la creó
                    user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if user is not None:
                self._send_verification(con, user, now)
        finally:
            con.close()
        self._send_json(202, {"pending": True})

    def _send_verification(self, con, user, now):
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

    def _api_verify(self):
        """Confirma el correo con el enlace y abre la sesión."""
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json() or {}
        th = hashlib.sha256(str(body.get("token") or "").encode()).hexdigest()
        con = db()
        row = con.execute("SELECT user_id FROM email_verifications WHERE token_hash = ?"
                          " AND expires_at > ?", (th, int(time.time()))).fetchone()
        if row is None:
            con.close()
            return self._send_json(400, {"error": "Enlace inválido o caducado. Regístrate de "
                                                  "nuevo para recibir otro."})
        con.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (row["user_id"],))
        con.execute("DELETE FROM email_verifications WHERE user_id = ?", (row["user_id"],))
        con.commit()
        user = con.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
        con.close()
        audit("email_verified", user["id"])
        token = self._new_session(user["id"], config.SESSION_DAYS)
        self._set_session_cookie(token, config.SESSION_DAYS)
        self._send_json(200, {"token": token, "user": public_user(user)})

    def _api_login(self):
        if ratelimit.rate_limited(self.client_ip()):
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
        ok = verify_password(password, user["password_hash"]) if user is not None \
            else verify_password(password, _DUMMY_HASH) and False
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
            con.close()
        if not user["email_verified"]:
            # Contraseña correcta pero correo sin confirmar: se reenvía el
            # enlace (con tope) y no se abre sesión (S-44).
            con = db()
            try:
                self._send_verification(con, user, int(time.time()))
            finally:
                con.close()
            return self._send_json(403, {
                "error": "Confirma tu correo para entrar: te hemos enviado el enlace otra vez.",
                "code": "unverified"})
        audit("login", user["id"])
        ratelimit.rate_refund(self.client_ip())
        ratelimit.rate_refund(ratelimit.account_key(email))
        remember = body.get("remember", True) is not False
        token = self._new_session(user["id"], config.SESSION_DAYS if remember else 1)
        self._set_session_cookie(token, config.SESSION_DAYS if remember else 0)
        self._send_json(200, {"token": token, "user": public_user(user)})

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
        mine = token_hash(self._current_token() or "")
        con = db()
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                    (hash_password(new), user["id"]))
        # Cierra las demás sesiones (la actual sigue válida)
        con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                    (user["id"], mine))
        con.commit()
        con.close()
        audit("password_change", user["id"])
        self._send_json(200, {"ok": True})

    def _api_terms(self):
        """Acepta la versión vigente de las condiciones y la privacidad (S-49).
        Se guarda la versión y cuándo; el frontal la pide si cambia."""
        user = self._auth_user()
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
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
            con.commit()
            con.close()
        self._clear_session_cookie()
        self._send_json(200, {"ok": True})

    def _api_me(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        row = con.execute("SELECT last_export FROM user_flags WHERE user_id = ?",
                          (user["id"],)).fetchone()
        con.close()
        self._send_json(200, {"user": public_user(user),
                              "last_export": row["last_export"] if row else 0})

    def _api_rename(self):
        """Cambia el nombre de la cuenta (N-9) o su idioma (2.15.0). El correo
        no se cambia aquí. Sin `name`, solo cambia el idioma."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        lang = body.get("lang")
        if lang is not None and not _lang(lang):
            return self._send_json(400, {"error": "Idioma no disponible."})
        name = body.get("name")
        if name is not None or lang is None:
            name = name.strip() if isinstance(name, str) else ""
            if not name or len(name) > 40:
                return self._send_json(400, {"error": "El nombre debe tener entre 1 y 40 caracteres."})
        con = db()
        if name is not None:
            con.execute("UPDATE users SET name = ? WHERE id = ?", (name, user["id"]))
        if lang is not None:
            con.execute("UPDATE users SET lang = ? WHERE id = ?", (lang, user["id"]))
        con.commit()
        row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        con.close()
        if name is not None:
            audit("rename", user["id"])
        self._send_json(200, {"user": public_user(row)})

    def _api_reset_request(self):
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json() or {}
        email = str(body.get("email") or "").strip().lower()
        # Respuesta idéntica exista o no el correo (no filtrar usuarios)
        con = db()
        user = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        # Por encima del tope de la cuenta no se envía nada, con la misma
        # respuesta: un 429 aquí diría que la cuenta existe.
        if user is not None and ratelimit.rate_limited(ratelimit.account_key("reset:" + email),
                                             ratelimit.RESET_ACCOUNT_MAX):
            user = None
        if user is not None:
            token = secrets.token_urlsafe(32)
            th = hashlib.sha256(token.encode()).hexdigest()
            now = int(time.time())
            con.execute("DELETE FROM password_resets WHERE user_id = ?", (user["id"],))
            con.execute(
                "INSERT INTO password_resets (token_hash, user_id, created_at, expires_at)"
                " VALUES (?,?,?,?)", (th, user["id"], now, now + mail.RESET_TTL))
            con.commit()
            # El token va tras `#`: el navegador no lo manda al servidor ni al
            # proxy, así que no queda en sus registros (S-26). El correo sale
            # en otro hilo: esperarlo delataría que la cuenta existe (S-32).
            threading.Thread(target=mail._deliver_reset_email, daemon=True, args=(
                email, "%s/#reset=%s" % (mail.APP_URL, token), *mail.lang_args(_row_lang(user)))).start()
        con.close()
        if user is not None:
            audit("reset_request", user["id"])
        self._send_json(200, {"ok": True})

    def _api_reset_confirm(self):
        if ratelimit.rate_limited(self.client_ip()):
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
        if row is None:
            con.close()
            return self._send_json(400, {"error": "Enlace inválido o caducado."})
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                    (hash_password(new), row["user_id"]))
        con.execute("DELETE FROM password_resets WHERE user_id = ?", (row["user_id"],))
        con.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
        con.commit()
        con.close()
        audit("reset_confirm", row["user_id"])
        self._send_json(200, {"ok": True})

    def _api_delete_account(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        # Borrarlo todo es irreversible: exige la contraseña actual aunque la
        # sesión sea válida (frena el daño si roban el token).
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        if ratelimit.rate_limited("clave:%d" % user["id"]):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        if not verify_password(str(body.get("current") or ""), user["password_hash"]):
            audit("account_delete_denied", user["id"])
            return self._send_json(403, {"error": "La contraseña no es correcta."})
        ratelimit.rate_refund("clave:%d" % user["id"])
        con = db()
        # "Eliminar mi cuenta" debe borrar su estela también del registro de
        # auditoría (dura 90 días): se anonimiza conservando el contador de
        # hechos para la métrica global (schema.erase_user).
        erase_user(con, user["id"], user["email"])
        con.commit()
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
            "SELECT token_hash, created_at, expires_at FROM sessions WHERE user_id = ?"
            " AND expires_at > ? ORDER BY created_at",
            (user["id"], int(time.time()))).fetchall()
        con.close()
        self._send_json(200, {"sessions": [
            {"id": t[:12], "current": t == mine, "created_at": c, "expires_at": e}
            for t, c, e in rows]})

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
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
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
            blob = api_data_to_blob(demo_data())
            con.execute("INSERT INTO user_data (user_id, data, updated_at, etag) VALUES (?,?,?,?)",
                        (user_id, dump_blob(blob), now, etag_of(blob)))
            con.commit()
            user = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        finally:
            con.close()
        audit("demo", user_id)
        # Sesión de navegador: se cierra con él, y la cuenta caduca igualmente.
        token = self._new_session(user_id, 1)
        self._set_session_cookie(token, 0)
        self._send_json(200, {"token": token, "user": public_user(user)})
