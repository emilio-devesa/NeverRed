"""Rutas de administración de cuentas (N-21, N-22): la lista de las de esta instalación, el
rol de cada una, una contraseña nueva, quitar la verificación en dos pasos, suspender y eliminar.

Mixin del `Handler` de server.py, como los demás `routes_*.py`. Solo para administradores
(users.admin), y se comprueba en cada petición. Del libro de los demás solo se dice cuánto
ocupa: no hay ninguna ruta para leerlo.
"""
import os
import re
import time
from urllib.parse import parse_qs, urlparse

import config
import mail
import ratelimit
import twofactor
from accounts import ONLY_ADMIN, other_admin
from auditlog import audit
from auth import plain
from routes_auth import _row_lang, notify, reset_link
from schema import FIRST_ADMIN, REAL_ACCOUNT_SQL, db, erase_user

PAGE = 20

_LIST_SQL = (
    "SELECT id, name, email, admin, suspended, totp_secret != '' AS second_factor,"
    " (SELECT LENGTH(CAST(data AS BLOB)) FROM user_data WHERE user_id = users.id) AS book,"
    " (SELECT SUM(LENGTH(CAST(data AS BLOB))) FROM data_snapshots WHERE user_id = users.id)"
    " AS history FROM users WHERE id > ? AND " + REAL_ACCOUNT_SQL +
    " AND (? = '' OR instr(plain(name || ' ' || email), ?)) ORDER BY id LIMIT ?")

IS_ADMIN = {"error": "Es una cuenta administradora. Antes de suspenderla o eliminarla, hazla normal."}
GONE = {"error": "Esa cuenta ya no existe."}
NOT_ADMIN = {"error": "Solo para administradores.", "code": "admin"}


def _account(con, user_id):
    return con.execute("SELECT * FROM users WHERE id = ? AND " + REAL_ACCOUNT_SQL,
                       (user_id,)).fetchone()


class AdminRoutes:
    def _admin(self):
        """Quien pide, si es administrador; si no, responde y devuelve None."""
        user = self._auth_user()
        if user is None:
            self._send_json(401, {"error": "Sesión no válida."})
        elif not user["admin"]:
            self._send_json(403, NOT_ADMIN)
        else:
            return user
        return None

    def _account_to_change(self, con, user_id):
        """(quién administra, la cuenta, el cuerpo) para un cambio, con la escritura ya
        reservada en `con`. Si no se puede, responde y devuelve None.

        Pide la contraseña de quien administra, y su código si lo usa: son acciones que
        dejan entrar en la cuenta de otro. El permiso y la cuenta se vuelven a mirar al
        final: comprobar una contraseña tarda, y entretanto pueden haber cambiado."""
        admin = self._admin()
        if admin is None:
            return None
        body = self._read_json() or {}
        if _account(con, user_id) is None:
            self._send_json(404, GONE)
            return None
        if not self._password_ok(admin, body, "admin_denied") \
                or not self._second_factor(admin, body.get("code")):
            return None
        con.execute("BEGIN IMMEDIATE")
        account = _account(con, user_id)
        still = con.execute("SELECT 1 FROM users WHERE id = ? AND admin > 0", (admin["id"],)).fetchone()
        if still is None or account is None:
            self._send_json(*((404, GONE) if still else (403, NOT_ADMIN)))
            return None
        return admin, account, body

    def _api_admin_accounts(self):
        """Una página de cuentas, de la más antigua a la más nueva. `after` es la última que
        se ha visto: aunque se borre alguna entre dos páginas, no se salta ninguna. Las demos
        y los registros sin confirmar no salen. `q` busca en el nombre y en el correo, y va con
        POST: en la dirección quedaría escrito en los registros del servidor y del proxy (S-42)."""
        if self._admin() is None:
            return None
        body = (self._read_json() or {}) if self.command == "POST" else \
            {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items() if k == "after"}
        after, q = str(body.get("after") or 0), body.get("q", "")
        if not re.fullmatch("[0-9]{1,18}", after) or not isinstance(q, str):
            return self._send_json(400, {"error": "Cuerpo inválido."})
        q = plain(" ".join(q.split()))
        con = db()
        con.create_function("plain", 1, plain)
        rows = con.execute(_LIST_SQL, (int(after), q, q, PAGE + 1)).fetchall()
        con.close()
        self._send_json(200, {
            "accounts": [{"id": r["id"], "name": r["name"], "email": r["email"],
                          "admin": r["admin"] > 0, "first": r["admin"] == FIRST_ADMIN,
                          "second_factor": bool(r["second_factor"]),
                          "suspended": r["suspended"],
                          "book_bytes": r["book"] or 0, "history_bytes": r["history"] or 0}
                         for r in rows[:PAGE]],
            "next": rows[PAGE - 1]["id"] if len(rows) > PAGE else None,
            "book_max": config.USER_MAX_BYTES})

    def _api_admin_role(self, user_id):
        """Hace administradora a una cuenta o le quita el rol. A la primera no se le puede
        quitar, y siempre tiene que quedar alguna."""
        con = db()
        try:
            found = self._account_to_change(con, user_id)
            if found is None:
                return None
            admin, account, body = found
            value = body.get("admin")
            if not isinstance(value, bool):
                return self._send_json(400, {"error": "Cuerpo inválido."})
            if not value and account["admin"] == FIRST_ADMIN:
                return self._send_json(409, {
                    "error": "La primera cuenta de la instalación es administradora siempre."})
            if not value and account["admin"] and not other_admin(con, account["id"]):
                return self._send_json(409, ONLY_ADMIN)
            if value and account["suspended"]:  # sin poder entrar, no podría administrar nada
                return self._send_json(409, {"error": "Esa cuenta está suspendida. Antes, reactívala."})
            changed = bool(account["admin"]) != value
            if changed:
                con.execute("UPDATE users SET admin = ? WHERE id = ?", (int(value), account["id"]))
                con.commit()
        finally:
            con.close()
        if changed:
            audit("admin_on" if value else "admin_off", account["id"], "por=%d" % admin["id"])
            notify(account, "admin_on" if value else "admin_off", limit=0)
        self._send_json(200, {"ok": True})

    def _api_admin_reset(self, user_id):
        """Un enlace para elegir contraseña, que vale una vez. La de ahora sigue valiendo hasta
        entonces. Va por correo a la persona; si el servidor no puede enviar correos, se da a
        quien administra para que se lo haga llegar."""
        con = db()
        try:
            found = self._account_to_change(con, user_id)
            if found is None:
                return None
            admin, account, _ = found
            sends = mail.configured()
            if sends and ratelimit.rate_limited(ratelimit.account_key("admin:" + account["email"]),
                                                ratelimit.RESET_ACCOUNT_MAX):
                return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
            # Sin dirección configurada, la que está usando quien administra: la de
            # mail.APP_URL solo sirve en el propio equipo del servidor.
            base = mail.APP_URL if sends or os.environ.get("NEVERRED_APP_URL") \
                else self._own_origin() or mail.APP_URL
            link = reset_link(con, account["id"], base)
            con.commit()
        finally:
            con.close()
        audit("admin_reset", account["id"], "por=%d" % admin["id"])
        if not sends:
            return self._send_json(200, {"link": link, "expires_at": int(time.time()) + mail.RESET_TTL})
        # Aquí se espera al envío, para no decir que ha salido si ha fallado.
        try:
            mail._send_admin_reset_email(account["email"], link, *mail.lang_args(_row_lang(account)))
        except Exception as e:
            print("[neverred] No se pudo enviar el correo: %s" % e)
            return self._send_json(502, {"error": "No se ha podido enviar el correo. Revisa la "
                                                  "configuración de correo del servidor."})
        self._send_json(200, {"sent": True})

    def _api_admin_second_factor_off(self, user_id):
        """Quita la verificación en dos pasos a quien se ha quedado sin móvil y sin códigos.
        En un servidor público, tendrá que activarla otra vez al entrar."""
        con = db()
        try:
            found = self._account_to_change(con, user_id)
            if found is None:
                return None
            admin, account, _ = found
            if account["id"] == admin["id"] and twofactor.required(account):
                return self._send_json(403, {
                    "error": "En este servidor la verificación en dos pasos es obligatoria."})
            if not account["totp_secret"]:
                return self._send_json(409, {
                    "error": "Esa cuenta no usa la verificación en dos pasos."})
            twofactor.turn_off(con, account["id"])
            con.commit()
        finally:
            con.close()
        audit("2fa_off", account["id"], "por=%d" % admin["id"])
        notify(account, "second_factor_off", limit=0)
        self._send_json(200, {"ok": True})

    def _api_admin_suspend(self, user_id):
        """Suspende una cuenta o la reactiva (N-22). Suspendida no se puede entrar en ella y sus
        sesiones y enlaces dejan de valer; sus datos no se tocan. No vale con una administradora:
        así siempre queda alguien que pueda entrar para deshacerlo."""
        con = db()
        try:
            found = self._account_to_change(con, user_id)
            if found is None:
                return None
            admin, account, body = found
            value = body.get("suspended")
            if not isinstance(value, bool):
                return self._send_json(400, {"error": "Cuerpo inválido."})
            if account["admin"]:
                return self._send_json(409, IS_ADMIN)
            changed, now = bool(account["suspended"]) != value, int(time.time())
            if changed and value:
                con.execute("UPDATE users SET suspended = ? WHERE id = ?", (now, account["id"]))
                for table in ("sessions", "password_resets"):
                    con.execute("DELETE FROM %s WHERE user_id = ?" % table, (account["id"],))
            elif changed:
                # Su plazo por inactividad empieza de nuevo: hasta ahora no podía entrar.
                con.execute("UPDATE users SET suspended = 0, last_active = ? WHERE id = ?",
                            (now, account["id"]))
            con.commit()
        finally:
            con.close()
        if changed:
            audit("admin_suspend" if value else "admin_resume", account["id"], "por=%d" % admin["id"])
            notify(account, "suspended" if value else "resumed", limit=0)
        self._send_json(200, {"ok": True})

    def _api_admin_delete(self, user_id):
        """Elimina una cuenta con toda su contabilidad, igual que «Eliminar mi cuenta» (N-22): por
        ejemplo, si lo pide alguien que ya no puede entrar. No se puede deshacer."""
        con = db()
        try:
            found = self._account_to_change(con, user_id)
            if found is None:
                return None
            admin, account, _ = found
            if account["admin"]:
                return self._send_json(409, IS_ADMIN)
            erase_user(con, account["id"], account["email"])
            con.commit()
        finally:
            con.close()
        audit("admin_delete", None, "cuenta=%d por=%d" % (account["id"], admin["id"]))
        notify(account, "deleted", limit=0)
        self._send_json(200, {"ok": True})
