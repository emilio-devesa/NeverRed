"""Limpieza periódica de cuentas temporales (S-44, S-48).

- Demos: cada visitante tiene su cuenta y se borra a las DEMO_TTL horas.
- Cuentas sin confirmar el correo: se borran a las VERIFY_TTL horas.
- La demo compartida de 2.13 y anteriores (contraseña pública) se borra.

Usa el mismo borrado que «Eliminar mi cuenta» (schema.erase_user).
"""
import time

import config
from demo import DEMO_DOMAIN, DEMO_EMAIL
from schema import db, erase_user

SWEEP_EVERY = 600


def sweep_accounts(con, now=None):
    """Borra las cuentas caducadas. Devuelve cuántas. No confirma."""
    now = int(time.time()) if now is None else now
    rows = con.execute(
        "SELECT id, email FROM users WHERE email = ?"
        " OR (email LIKE ? AND created_at <= ?)"
        " OR (email_verified = 0 AND created_at <= ?)",
        (DEMO_EMAIL, "%@" + DEMO_DOMAIN, now - config.DEMO_TTL,
         now - config.VERIFY_TTL)).fetchall()
    for row in rows:
        erase_user(con, row["id"], row["email"])
    con.execute("DELETE FROM email_verifications WHERE expires_at <= ?", (now,))
    return len(rows)


def sweep_now():
    con = db()
    try:
        n = sweep_accounts(con)
        con.commit()
        return n
    finally:
        con.close()


def sweep_loop():
    while True:
        try:
            sweep_now()
        except Exception as e:  # un fallo puntual no detiene la limpieza
            print("[neverred] Limpieza de cuentas temporales: %s" % e)
        time.sleep(SWEEP_EVERY)
