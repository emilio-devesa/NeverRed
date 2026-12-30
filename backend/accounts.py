"""Limpieza periódica de cuentas temporales y del historial (S-44, S-48, D-102).

- Demos: cada visitante tiene su cuenta y se borra a las DEMO_TTL horas.
- Cuentas sin confirmar el correo: se borran a las VERIFY_TTL horas.
- La demo compartida de 2.13 y anteriores (contraseña pública) se borra.
- Con NEVERRED_INACTIVE_DAYS, las cuentas sin entrar ese tiempo reciben un
  aviso por correo y se borran INACTIVE_GRACE días después si nadie entra
  (D-94). Sin aviso enviado no se borra nada. Las administradoras, nunca, y las
  suspendidas tampoco: no pueden entrar para evitarlo.
- El historial de versiones de todo el servidor se recorta a su tope.

Usa el mismo borrado que «Eliminar mi cuenta» (schema.erase_user). Aquí están
también las reglas de los administradores (N-21): siempre queda alguno.
"""
import os
import time

import config
import mail
from auditlog import audit
from demo import DEMO_DOMAIN, DEMO_EMAIL
from schema import REAL_ACCOUNT_SQL, db, erase_user

ONLY_ADMIN = {"error": "Tu cuenta es la única administradora. Antes, haz administradora a "
                       "otra en «Administrar cuentas»."}
SWEEP_EVERY = 600
HISTORY_EVERY = 6  # una de cada seis pasadas: medirlo obliga a leerlo entero


def other_admin(con, user_id):
    """¿Hay algún administrador más?"""
    return con.execute("SELECT 1 FROM users WHERE admin > 0 AND id != ?",
                       (user_id,)).fetchone() is not None


def needed_admin(con, user_id):
    """¿Dejaría a otras cuentas sin administrador borrar esta? Si no hay ninguna otra,
    se puede: la próxima que se cree será la primera."""
    if other_admin(con, user_id):
        return False
    return con.execute("SELECT 1 FROM users WHERE id = ? AND admin > 0 AND EXISTS"
                       " (SELECT 1 FROM users WHERE id != ? AND " + REAL_ACCOUNT_SQL + ")",
                       (user_id, user_id)).fetchone() is not None


def name_admin():
    """Al arrancar: hace administradora a la cuenta de NEVERRED_ADMIN. Es para un servidor
    compartido cuya primera cuenta no es la de quien lo gestiona: esta variable solo la
    puede poner quien tiene el equipo."""
    email = os.environ.get("NEVERRED_ADMIN", "").strip().lower()
    if not email:
        return
    con = db()
    try:
        row = con.execute("SELECT id, admin FROM users WHERE email = ? AND " + REAL_ACCOUNT_SQL,
                          (email,)).fetchone()
        if row is not None and not row["admin"]:
            con.execute("UPDATE users SET admin = 1, suspended = 0 WHERE id = ?", (row["id"],))
            con.commit()
            audit("admin_on", row["id"], "arranque")
    finally:
        con.close()
    print("[neverred] NEVERRED_ADMIN: %s Quita la variable antes de volver a arrancar." % (
        "esa cuenta es administradora." if row is not None else "no hay ninguna cuenta con ese correo."))


def _lock(con):
    """Reserva la escritura antes de elegir qué borrar: así nadie puede entrar o
    confirmar su correo entre la elección y el borrado (D-104)."""
    if not con.in_transaction:
        con.execute("BEGIN IMMEDIATE")


def sweep_accounts(con, now=None):
    """Borra las cuentas caducadas. Devuelve cuántas. No confirma."""
    now = int(time.time()) if now is None else now
    _lock(con)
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
    # De una en una, para no parar los guardados de los demás.
    gone = 0
    while True:
        _lock(con)
        row = con.execute(
            "SELECT id, email FROM users WHERE email_verified = 1 AND admin = 0 AND suspended = 0"
            " AND last_active > 0 AND last_active <= ? AND inactive_warned > last_active"
            " AND inactive_warned <= ? LIMIT 1", (cutoff, now - grace)).fetchone()
        if row is None:
            con.commit()
            break
        erase_user(con, row["id"], row["email"])
        con.commit()
        gone += 1
    # Aviso: inactiva y sin avisar desde su última actividad. Las demos tienen
    # su propia caducidad.
    due = con.execute(
        "SELECT id, email, lang FROM users WHERE email_verified = 1 AND admin = 0 AND suspended = 0"
        " AND last_active > 0 AND last_active <= ? AND inactive_warned <= last_active AND email NOT LIKE ?"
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
    return warned, gone


def sweep_snapshots(con):
    """Recorta el historial de todo el servidor a su tope (S-41). La versión más
    reciente de cada usuario no se toca, y se empieza por quien más ocupa y por
    sus copias más antiguas. Iba en cada guardado, con la escritura reservada
    (D-102). Confirma cada borrado. Devuelve cuántas quita."""
    limit = config.SNAPSHOT_TOTAL_BYTES
    pages, free, size = (con.execute("PRAGMA " + name).fetchone()[0]
                         for name in ("page_count", "freelist_count", "page_size"))
    if not limit or (pages - free) * size <= limit:
        return 0  # si cabe la base de datos entera, no hace falta medir
    used, spare, total = {}, {}, 0
    for row in con.execute(
            "SELECT id, user_id, length(CAST(data AS BLOB)) AS size FROM data_snapshots"
            " ORDER BY created_at DESC, id DESC"):
        uid = row["user_id"]
        if uid in used:
            spare[uid].append((row["id"], row["size"]))  # de la más reciente a la más antigua
        else:
            used[uid], spare[uid] = 0, []
        used[uid] += row["size"]
        total += row["size"]
    gone = 0
    while total > limit:
        users = [uid for uid in spare if spare[uid]]
        if not users:
            break  # solo quedan las más recientes de cada usuario
        uid = max(users, key=used.get)
        snapshot, size = spare[uid].pop()
        con.execute("DELETE FROM data_snapshots WHERE id = ?", (snapshot,))
        con.commit()
        used[uid] -= size
        total -= size
        gone += 1
    return gone


def sweep_now(history=True):
    con = db()
    try:
        n = sweep_accounts(con)
        con.commit()
        sweep_inactive(con)
        if history:
            sweep_snapshots(con)
        return n
    finally:
        con.close()


def sweep_loop():
    n = 0
    while True:
        try:
            sweep_now(history=n % HISTORY_EVERY == 0)
        except Exception as e:  # un fallo puntual no detiene la limpieza
            print("[neverred] Limpieza de cuentas temporales: %s" % e)
        time.sleep(SWEEP_EVERY)
