"""Verificación en dos pasos (N-10): códigos de la aplicación y de recuperación.

Códigos TOTP (RFC 6238 con SHA-1, 6 cifras y 30 segundos), los que entienden todas las
aplicaciones de códigos. La clave de cada cuenta se guarda cifrada con la del servidor
(secretbox) y, de los códigos de recuperación, solo su huella. Cada código vale una vez.

Aquí no hay nada de HTTP: las rutas están en routes_twofactor.py.
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
import time
import unicodedata

import config
import secretbox
from auditlog import audit
from demo import is_demo_email
from ratelimit import rate_limited, rate_refund
from schema import db

DIGITS = 6
STEP = 30          # segundos que dura cada código
LOGIN_TTL = 300    # para escribir el código tras la contraseña
SETUP_TTL = 1800   # para instalar la aplicación y escanear el QR
RECOVERY_CODES = 10
# Fallos por cuenta: 5 cada 10 minutos y 20 al día. Hay tres códigos válidos a la vez entre
# un millón: quien ya tenga la contraseña necesitaría de media 45 años para acertar uno.
CODE_MAX, CODE_WINDOW = 5, 600
CODE_MAX_DAY = 20

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # sin I, L, O ni U: se confunden al copiar
_LOOKALIKE = str.maketrans("OIL", "011")
_TICKET_RE = re.compile(r"((\w+)\.([0-9]{1,18})\.([0-9]{1,12})\.([\w:=-]*))\.([0-9a-f]{64})", re.ASCII)
_ticket_key = secrets.token_bytes(32)


class NotEnrolled(Exception):
    """El servidor exige la verificación y la cuenta no la tiene; el despacho responde 403."""


def required(row):
    """¿Tiene que usarla esta cuenta? En la demo no hay nada que proteger."""
    return config.SECOND_FACTOR_REQUIRED and not is_demo_email(row["email"])


# ---------------- Códigos de la aplicación ----------------
def new_secret():
    """160 bits al azar en base32, que es como los leen las aplicaciones de códigos."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def totp(secret, step, digits=DIGITS):
    mac = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), hashlib.sha1).digest()
    at = mac[-1] & 15
    return str((int.from_bytes(mac[at:at + 4], "big") & 0x7FFFFFFF) % 10 ** digits).zfill(digits)


def matching_step(secret, text, now=None):
    """El periodo de 30 s al que corresponde el código, o None. Valen también el anterior y
    el siguiente, porque los dos relojes no van exactamente igual."""
    if not from_app(text):
        return None
    code = clean(text)
    step = int(time.time() if now is None else now) // STEP
    good = [s for s in (step - 1, step, step + 1) if hmac.compare_digest(totp(secret, s), code)]
    return good[-1] if good else None


def clean(text):
    """El código sin espacios ni guiones y en mayúsculas. Un teclado japonés o chino puede
    escribir las cifras en ancho completo: NFKC las deja como las demás."""
    return re.sub(r"[\s-]", "", unicodedata.normalize("NFKC", str(text or ""))).upper()


def from_app(text):
    """¿Es un código de la aplicación? Los de recuperación son más largos."""
    return re.fullmatch("[0-9]{%d}" % DIGITS, clean(text)) is not None


def use_code(row, text, scope):
    """Gasta un código de la cuenta, el de la aplicación o uno de recuperación. Devuelve ""
    si vale y, si no, el motivo (routes_twofactor.PROBLEMS). `scope` separa los fallos de
    quien intenta entrar con la contraseña de los de una sesión abierta: unos no bloquean
    a la otra."""
    code = clean(text)
    if not code:
        return "missing"
    if from_app(code):
        return _use_totp(row, code, scope)
    # Sin tope de fallos: son 80 bits. Así, agotar el de los códigos de la aplicación no
    # deja fuera al titular. Tampoco hace falta la clave del servidor.
    con = db()
    try:
        used = con.execute("DELETE FROM recovery_codes WHERE user_id = ? AND code_hash = ?",
                           (row["id"], _recovery_hash(code))).rowcount
        con.commit()
    finally:
        con.close()
    if used:
        audit("2fa_recovery", row["id"])
    return "" if used else "recovery"


def _use_totp(row, code, scope):
    limits = (("paso2:%s:%d" % (scope, row["id"]), CODE_MAX, CODE_WINDOW),
              ("paso2-dia:%s:%d" % (scope, row["id"]), CODE_MAX_DAY, 86400))
    # Se para en el primero: insistir durante la espera no gasta el cupo del día.
    if any(rate_limited(*limit) for limit in limits):
        return "limited"
    secret = secretbox.decrypt(row["totp_secret"])
    step = matching_step(secret, code) if secret else None
    if secret and step is None:
        audit("2fa_fail", row["id"], scope)
        return "wrong"
    for key, _, _ in limits:
        rate_refund(key)
    if not secret:
        return "unreadable"
    # Una sola vez (RFC 6238, 5.2): de dos peticiones con el mismo código, gana la primera.
    con = db()
    try:
        used = con.execute("UPDATE users SET totp_step = ? WHERE id = ? AND totp_secret = ?"
                           " AND totp_step < ?", (step, row["id"], row["totp_secret"], step)).rowcount
        con.commit()
    finally:
        con.close()
    return "" if used else "used"


# ---------------- Códigos de recuperación ----------------
def _recovery_hash(code):
    """Con 80 bits al azar basta SHA-256: no se puede adivinar ni teniendo la huella."""
    return hashlib.sha256(code.translate(_LOOKALIKE).encode("utf-8")).hexdigest()


def new_recovery_codes(con, user_id):
    """Los códigos nuevos; los anteriores dejan de valer. No confirma la transacción."""
    codes = ["".join(secrets.choice(_ALPHABET) for _ in range(16)) for _ in range(RECOVERY_CODES)]
    con.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user_id,))
    con.executemany("INSERT INTO recovery_codes (user_id, code_hash) VALUES (?,?)",
                    [(user_id, _recovery_hash(code)) for code in codes])
    return ["-".join(code[i:i + 4] for i in range(0, 16, 4)) for code in codes]


def recovery_left(con, user_id):
    return con.execute("SELECT COUNT(*) FROM recovery_codes WHERE user_id = ?",
                       (user_id,)).fetchone()[0]


# ---------------- Permisos para el paso siguiente ----------------
def _signature(body, row):
    text = "|".join((body, row["password_hash"], row["totp_secret"]))
    return hmac.new(_ticket_key, text.encode("utf-8"), hashlib.sha256).hexdigest()


def ticket(kind, row, ttl, sealed=""):
    """Permiso firmado para el segundo paso: para qué, de quién, hasta cuándo y, si hace falta,
    un dato (la clave nueva ya cifrada o la dirección nueva). No se guarda en ningún sitio, y
    deja de valer si cambian la contraseña o la verificación de la cuenta, o al reiniciar el
    servidor."""
    body = "%s.%d.%d.%s" % (kind, row["id"], int(time.time()) + ttl, sealed)
    return body + "." + _signature(body, row)


def mail_code(ticket_text):
    """Las cifras que se mandan por correo para usar un permiso (N-12). Salen de él con la clave
    de este servidor: quien lo tiene no puede calcularlas, y no hace falta guardarlas."""
    mac = hmac.new(_ticket_key, b"correo|" + ticket_text.encode("ascii"), hashlib.sha256).digest()
    return str(int.from_bytes(mac[:8], "big") % 10 ** DIGITS).zfill(DIGITS)


def read_ticket(con, kind, text):
    """(usuario, su dato) de un permiso que sigue valiendo, o (None, "")."""
    found = _TICKET_RE.fullmatch(text) if isinstance(text, str) else None
    if found and found.group(2) == kind and int(found.group(4)) > time.time():
        row = con.execute("SELECT * FROM users WHERE id = ?", (int(found.group(3)),)).fetchone()
        if row is not None and hmac.compare_digest(found.group(6), _signature(found.group(1), row)):
            return row, found.group(5)
    return None, ""


# ---------------- Activar y quitar ----------------
def turn_on(con, row, sealed, step):
    """Guarda la clave nueva, o cambia la que hubiera, y devuelve los códigos de recuperación.
    None si entretanto cambió la verificación de la cuenta (otra pestaña). `step` es el del
    código con el que se ha comprobado, que ya no vale para entrar. No confirma."""
    if not con.execute("UPDATE users SET totp_secret = ?, totp_step = ?, totp_asked = 1"
                       " WHERE id = ? AND totp_secret = ?",
                       (sealed, step, row["id"], row["totp_secret"])).rowcount:
        return None
    return new_recovery_codes(con, row["id"])


def turn_off(con, user_id):
    con.execute("UPDATE users SET totp_secret = '', totp_step = 0 WHERE id = ?", (user_id,))
    con.execute("DELETE FROM recovery_codes WHERE user_id = ?", (user_id,))


def check_start():
    """Al arrancar: quita la verificación a la cuenta de NEVERRED_2FA_OFF y avisa si la clave
    del servidor no sirve para las que la usan."""
    con = db()
    try:
        email = os.environ.get("NEVERRED_2FA_OFF", "").strip().lower()
        if email:
            # Para quien se queda sin móvil y sin códigos de recuperación: esta variable solo
            # la puede poner quien tiene el equipo o administra el servidor.
            row = con.execute("SELECT id FROM users WHERE email = ? AND totp_secret != ''",
                              (email,)).fetchone()
            if row is not None:
                turn_off(con, row["id"])
                con.commit()
                audit("2fa_off", row["id"], "arranque")
            print("[neverred] NEVERRED_2FA_OFF: %s Quita la variable antes de volver a arrancar." % (
                "verificación en dos pasos quitada." if row is not None else
                "ninguna cuenta con ese correo la tiene activada."))
        rows = con.execute("SELECT totp_secret FROM users WHERE totp_secret != ''").fetchall()
        # Sin clave no se intenta: se crearía una nueva, que tampoco serviría.
        lost = [r for r in rows if not secretbox.exists() or secretbox.decrypt(r["totp_secret"]) is None]
        if lost:
            print("[neverred] Aviso: la clave del servidor (secret.key) no es la que cifró la "
                  "verificación en dos pasos. Cuentas afectadas: %d. Restaura la clave; mientras "
                  "tanto solo entran con un código de recuperación." % len(lost))
    finally:
        con.close()
