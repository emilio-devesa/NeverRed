"""Registro de auditoría (tabla audit_log): accesos, cambios de clave y borrados."""
import os
import time

from schema import db

AUDIT_DAYS = 90
# Lo que cambia quién puede entrar en una cuenta, o la borra. Solo caduca por fecha: con un
# tope común, 5000 accesos fallidos se llevaban por delante lo que había hecho quien administra
# (S-76). No puede crecer sin fin: cada uno exige una contraseña, que cuesta comprobar.
KEPT = ("admin_on", "admin_off", "admin_reset", "admin_suspend", "admin_resume", "admin_delete",
        "2fa_on", "2fa_off", "2fa_codes", "2fa_recovery", "password_change", "reset_confirm",
        "email_change", "wipe", "account_delete")
# Filas de todo lo demás, además de la purga por antigüedad: los login_fail entre purgas no
# deben poder engordar la BD sin límite (B-8).
AUDIT_MAX = max(100, int(os.environ.get("NEVERRED_AUDIT_MAX", "5000")))
_REST = "action NOT IN ('%s')" % "','".join(KEPT)


def audit(action, user_id=None, detail=""):
    try:
        con = db()
        try:
            con.execute("INSERT INTO audit_log (ts, user_id, action, detail) VALUES (?,?,?,?)",
                        (int(time.time()), user_id, action, str(detail)[:200]))
            if action not in KEPT:
                con.execute("DELETE FROM audit_log WHERE " + _REST + " AND id <= (SELECT id FROM"
                            " audit_log WHERE " + _REST + " ORDER BY id DESC LIMIT 1 OFFSET ?)",
                            (AUDIT_MAX,))
            con.commit()
        finally:
            con.close()
    except Exception:
        pass
