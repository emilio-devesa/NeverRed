"""Rutas de cuenta y sesión: registro, acceso, contraseña, recuperación,
nombre, sesiones abiertas, demo y borrado de la cuenta.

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
from demo import DEMO_EMAIL, DEMO_NAME, DEMO_PASSWORD, demo_data
from money import api_data_to_blob, dump_blob
from schema import db, delete_user_rows, etag_of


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
        if not EMAIL_RE.match(email):
            return self._send_json(400, {"error": "Correo electrónico no válido."})
        if not password_ok(password):
            return self._send_json(
                400, {"error": "La contraseña debe tener entre 8 y 256 caracteres."}
            )
        con = db()
        if con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
            con.close()
            return self._send_json(409, {"error": "Ese correo ya está registrado. Inicia sesión."})
        try:
            cur = con.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,?,?)",
                (name, email, hash_password(password), int(time.time())),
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

    def _api_login(self):
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        if email == DEMO_EMAIL and not config.DEMO_ENABLED:
            return self._send_json(403, {"error": "La demo está desactivada en este servidor."})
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
        """Cambia el nombre de la cuenta (N-9). El correo no se cambia aquí."""
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        name = body.get("name")
        name = name.strip() if isinstance(name, str) else ""
        if not name or len(name) > 40:
            return self._send_json(400, {"error": "El nombre debe tener entre 1 y 40 caracteres."})
        con = db()
        con.execute("UPDATE users SET name = ? WHERE id = ?", (name, user["id"]))
        con.commit()
        row = con.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        con.close()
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
                email, "%s/#reset=%s" % (mail.APP_URL, token))).start()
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
        delete_user_rows(con, user["id"])
        con.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        # "Eliminar mi cuenta" debe borrar su estela también del registro de
        # auditoría (dura 90 días): se anonimiza (user_id a NULL, detalle
        # vacío — p. ej. el email del "register") conservando el contador de
        # hechos para la métrica global.
        con.execute("UPDATE audit_log SET user_id = NULL, detail = ''"
                    " WHERE user_id = ?", (user["id"],))
        # Los accesos fallidos guardan el correo sin user_id (S-20).
        con.execute("UPDATE audit_log SET detail = '' WHERE action = 'login_fail'"
                    " AND detail = ?", (user["email"][:200],))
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
        # Entrar a probar sin registrarse: crea o restablece el usuario demo
        # (credenciales públicas) con datos de muestra e inicia sesión.
        if not config.DEMO_ENABLED:
            return self._send_json(403, {"error": "La demo está desactivada en este servidor."})
        if ratelimit.rate_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        data = demo_data()
        con = db()
        user = con.execute("SELECT * FROM users WHERE email = ?", (DEMO_EMAIL,)).fetchone()
        if user is None:
            try:
                cur = con.execute(
                    "INSERT INTO users (name, email, password_hash, created_at) VALUES (?,?,?,?)",
                    (DEMO_NAME, DEMO_EMAIL, hash_password(DEMO_PASSWORD), int(time.time())))
                user_id = cur.lastrowid
            except sqlite3.IntegrityError:
                # Carrera: otro hilo creó el demo a la vez; se reutiliza el suyo.
                con.rollback()
                user = con.execute("SELECT * FROM users WHERE email = ?",
                                   (DEMO_EMAIL,)).fetchone()
                if user is None:
                    con.close()
                    raise
                user_id = user["id"]
                con.execute("UPDATE users SET password_hash = ?, name = ? WHERE id = ?",
                            (hash_password(DEMO_PASSWORD), DEMO_NAME, user_id))
        else:
            user_id = user["id"]
            # El nombre también: un visitante puede cambiarlo (N-9).
            con.execute("UPDATE users SET password_hash = ?, name = ? WHERE id = ?",
                        (hash_password(DEMO_PASSWORD), DEMO_NAME, user_id))
        blob = api_data_to_blob(data)
        con.execute(
            "INSERT INTO user_data (user_id, data, updated_at, etag) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET data=excluded.data,"
            " updated_at=excluded.updated_at, etag=excluded.etag",
            (user_id, dump_blob(blob), int(time.time()), etag_of(blob)))
        # La demo es efímera y compartida: nada de quien la usó antes puede
        # llegar al siguiente: ni su historial, ni su sesión abierta (S-24), ni
        # su consentimiento de telemetría ni sus eventos (S-36).
        delete_user_rows(con, user_id, keep=("user_data",))
        con.commit()
        user = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        con.close()
        audit("demo", user_id)
        token = self._new_session(user_id)
        self._set_session_cookie(token, config.SESSION_DAYS)
        self._send_json(200, {"token": token, "user": public_user(user)})
