"""Registro de auditoría (tabla audit_log): accesos, cambios de clave y borrados."""
import os
import time

from schema import db

AUDIT_DAYS = 90
# Tope de audit_log por tamaño (además de la purga por antigüedad AUDIT_DAYS):
# los login_fail entre purgas no deben poder engordar la BD sin límite (B-8).
AUDIT_MAX = max(100, int(os.environ.get("NEVERRED_AUDIT_MAX", "5000")))


def audit(action, user_id=None, detail=""):
    try:
        con = db()
        con.execute("INSERT INTO audit_log (ts, user_id, action, detail) VALUES (?,?,?,?)",
                    (int(time.time()), user_id, action, str(detail)[:200]))
        # Rotación por tamaño: se conservan las AUDIT_MAX más recientes
        # (empate de ts resuelto por orden de inserción con rowid).
        con.execute(
            "DELETE FROM audit_log WHERE rowid NOT IN"
            " (SELECT rowid FROM audit_log ORDER BY ts DESC, rowid DESC LIMIT ?)",
            (AUDIT_MAX,))
        con.commit()
        con.close()
    except Exception:
        pass
