"""Limpieza periódica de cuentas temporales (S-44, S-48).

- Demos: cada visitante tiene su cuenta y se borra a las DEMO_TTL horas.
- Cuentas sin confirmar el correo: se borran a las VERIFY_TTL horas.
- La demo compartida de 2.13 y anteriores (contraseña pública) se borra.
- Con NEVERRED_INACTIVE_DAYS, las cuentas sin entrar ese tiempo reciben un
  aviso por correo y se borran INACTIVE_GRACE días después si nadie entra
  (D-94). Sin aviso enviado no se borra nada.

Usa el mismo borrado que «Eliminar mi cuenta» (schema.erase_user).
"""
import time

import config
import mail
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


INACTIVE_BATCH = 50  # avisos por pasada: no satura el SMTP tras activarlo


def sweep_inactive(con, now=None, send=None):
    """Avisa y borra cuentas inactivas (D-94). Confirma cada paso: un aviso
    enviado queda registrado aunque falle el siguiente. Devuelve (avisos, borradas)."""
    if config.INACTIVE_DAYS <= 0:
        return 0, 0
    now = int(time.time()) if now is None else now
    send = send or mail._send_inactive_email
    cutoff = now - config.INACTIVE_DAYS * 86400
    grace = config.INACTIVE_GRACE * 86400
    # Borrado: avisada tras su última actividad, y el plazo del aviso ya pasó.
    gone = con.execute(
        "SELECT id, email FROM users WHERE email_verified = 1 AND last_active > 0"
        " AND last_active <= ? AND inactive_warned > last_active AND inactive_warned <= ?",
        (cutoff, now - grace)).fetchall()
    for row in gone:
        erase_user(con, row["id"], row["email"])
        con.commit()
    # Aviso: inactiva y sin avisar desde su última actividad. Las demos tienen
    # su propia caducidad.
    due = con.execute(
        "SELECT id, email, lang FROM users WHERE email_verified = 1 AND last_active > 0"
        " AND last_active <= ? AND inactive_warned <= last_active AND email NOT LIKE ?"
        " ORDER BY last_active LIMIT ?",
        (cutoff, "%@" + DEMO_DOMAIN, INACTIVE_BATCH)).fetchall()
    warned = 0
    for row in due:
        try:
            send(row["email"], mail.APP_URL + "/", now + grace, *mail.lang_args(row["lang"]))
        except Exception as e:  # sin aviso enviado no hay borrado
            print("[neverred] No se pudo enviar un aviso de inactividad: %s" % e)
            continue
        con.execute("UPDATE users SET inactive_warned = ? WHERE id = ?", (now, row["id"]))
        con.commit()
        warned += 1
    return warned, len(gone)


def sweep_now():
    con = db()
    try:
        n = sweep_accounts(con)
        con.commit()
        sweep_inactive(con)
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
