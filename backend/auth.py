"""Contraseñas y usuarios públicos.

La validación de los datos contables está en validation.py; se reexporta
aquí para no romper los imports existentes."""
import hashlib
import hmac
import os
import re
import secrets
import threading
import unicodedata

import config
from demo import is_demo_email


# Lo que no se ve o cambia el sentido de lo que se lee: controles, espacios sin ancho y
# marcas de dirección. Con ellas un nombre desordenaba la lista de cuentas y un correo podía
# parecer otro (S-78).
_HIDDEN = (r"\x00-\x1f\x7f-\x9f\xad\u061c\u180e\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f"
           r"\ufeff\ufff9-\ufffb")
# Una dirección y solo una. Sin comas, comillas, paréntesis ni <>: con «x,ana@y.com»
# o «x<ana@y.com>» se abría otra cuenta, pero el correo le llegaba a ana@y.com, y
# así no contaba el tope de envíos por cuenta (S-56). Se mira al registrarse y al
# enviar; para entrar, las cuentas que ya existen siguen valiendo.
_ATOM = r'[^\s@<>()\[\],;:\\"\u200c\u200d\U000e0000-\U000e007f' + _HIDDEN
EMAIL_RE = re.compile(r"%s]+@(?:%s.]+\.)+%s.]{2,}" % (_ATOM, _ATOM, _ATOM))
MAX_EMAIL_LEN = 254
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 256
PBKDF2_ITERATIONS = 200_000 if os.environ.get("NEVERRED_FAST_HASH") == "1" else 600_000


# ---------------- Contraseñas ----------------
# Cada PBKDF2 ocupa un núcleo entero. Sin tope, una ráfaga de accesos dejaba
# sin CPU a los guardados de todos (D-95): como mucho uno por núcleo a la vez,
# y quien espere más de HASH_WAIT segundos recibe 503 (ServerBusy).
HASH_SLOTS = max(2, os.cpu_count() or 2)
HASH_WAIT = 5
_hash_slots = threading.BoundedSemaphore(HASH_SLOTS)


class ServerBusy(Exception):
    """Demasiadas contraseñas comprobándose a la vez; el despacho responde 503."""


def _pbkdf2(password, salt, iterations):
    if not _hash_slots.acquire(timeout=HASH_WAIT):
        raise ServerBusy()
    try:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    finally:
        _hash_slots.release()


def hash_password(password, salt=None):
    """PBKDF2-HMAC-SHA256. Formato: pbkdf2$iter$salt_hex$hash_hex. Nunca texto plano."""
    if salt is None:
        salt = secrets.token_bytes(16)
    dk = _pbkdf2(password, salt, PBKDF2_ITERATIONS)
    return "pbkdf2${}${}${}".format(PBKDF2_ITERATIONS, salt.hex(), dk.hex())


# Marcas de User-Agent, por orden: Edge y Opera también dicen «Chrome», y Chrome
# dice «Safari»; un iPhone dice «Mac OS X», y Android, «Linux».
_BROWSERS = (("Edg", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser/", "Samsung Internet"),
             ("Firefox/", "Firefox"), ("FxiOS/", "Firefox"), ("CriOS/", "Chrome"),
             ("Chrome/", "Chrome"), ("Safari/", "Safari"))
_SYSTEMS = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
            ("Windows", "Windows"), ("CrOS", "ChromeOS"), ("Mac OS X", "macOS"),
            ("Linux", "Linux"))


def device_name(agent):
    """«Firefox · Windows», para reconocer cada sesión en la lista (U-48). Es lo único
    que se guarda: la cabecera entera distinguiría un equipo mejor de lo necesario."""
    agent = agent or ""
    found = [next((name for mark, name in marks if mark in agent), "")
             for marks in (_BROWSERS, _SYSTEMS)]
    return " · ".join(name for name in found if name)


def token_hash(token):
    """Hash del token de sesión. En la BD solo se guarda este valor (S-06)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_password(password, stored):
    try:
        _, iters, salt_hex, hash_hex = stored.split("$")
        salt, iters = bytes.fromhex(salt_hex), int(iters)
    except Exception:
        return False
    # Fuera del try: ServerBusy no debe confundirse con «contraseña incorrecta».
    dk = _pbkdf2(password, salt, iters)
    try:
        return hmac.compare_digest(dk.hex(), hash_hex)
    except TypeError:  # hash guardado con caracteres no ASCII
        return False


# Hash ficticio para igualar tiempos en el login: si el correo no existe se
# verifica igualmente contra esto, para no filtrar usuarios por temporización.
_DUMMY_HASH = hash_password("neverred-usuario-inexistente")


def public_user(row):
    user = {"id": row["id"], "name": row["name"], "email": row["email"]}
    lang = row["lang"] if "lang" in row.keys() else ""
    if lang in config.LANGS:
        user["lang"] = lang  # idioma elegido (2.15.0); sin él, el del navegador
    if is_demo_email(row["email"]):
        user["demo"] = True  # cuenta temporal de la demo (S-48)
    elif config.TERMS_REQUIRED and row["terms_version"] < config.TERMS_VERSION:
        # Condiciones nuevas o nunca aceptadas: el frontal las pide al entrar (S-49).
        user["terms_required"] = config.TERMS_VERSION
    if row["admin"]:
        user["admin"] = True  # puede administrar las cuentas (N-21)
    if row["totp_secret"]:
        user["second_factor"] = True  # verificación en dos pasos activada (N-10)
    elif "demo" not in user and (config.SECOND_FACTOR_REQUIRED or not row["totp_asked"]):
        # El frontal enseña cómo activarla: obligatoria, o una vez y se puede dejar.
        user["second_factor_ask"] = "required" if config.SECOND_FACTOR_REQUIRED else "offer"
    return user


def email_ok(email):
    return len(email) <= MAX_EMAIL_LEN and EMAIL_RE.fullmatch(email) is not None


def clean_name(name):
    """El nombre de una cuenta sin lo que no se ve; un salto de línea queda en un espacio. Las
    uniones de los emojis y del persa (ZWJ y ZWNJ) se quedan: cambian lo que se ve."""
    return re.sub("[%s]" % _HIDDEN, lambda m: " " if m.group().isspace() else "", name).strip()


def password_ok(pw):
    return isinstance(pw, str) and MIN_PASSWORD_LEN <= len(pw) <= MAX_PASSWORD_LEN


def plain(text):
    """Sin mayúsculas ni tildes, para comparar."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def _core(text):
    """Las letras de `text`, sin mayúsculas ni tildes; si apenas tiene, las cifras; si tampoco,
    todo."""
    text = plain(text)
    for rest in (r"[\W\d_]", r"\D"):
        if len(re.sub(rest, "", text)) > 2:
            return re.sub(rest, "", text)
    return text


# Las palabras con las que se empieza a probar en una cuenta ajena (S-82), en los idiomas de la
# aplicación y sin tildes. Con lo que se les suele añadir: «Contraseña2026!» es «contrasena».
_COMMON = frozenset("""
    password passwrd psswrd pssword passwd letmein iloveyou welcome admin administrator login user
    test guest root changeme default secret master access hello sunshine princess football baseball
    superman batman pokemon starwars dragon monkey shadow michael jennifer jessica ashley charlie
    jordan daniel freedom whatever trustno computer internet google facebook samsung minecraft
    liverpool chelsea arsenal chocolate lovely summer winter killer cookie zaqwsx
    contrasena contrasinal clave hola usuario administrador prueba teamo tequiero amor mivida corazon
    princesa estrella mariposa bonita barcelona realmadrid madrid futbol espana alejandro fernando
    senha palavrapasse portugal benfica sporting brasil passwort kennwort hallo schatz ichliebedich
    fussball motdepasse bonjour soleil doudou loulou jetaime marseille france ciao amore juventus
    napoli italia пароль привет любовь parol privet sakura woaini
    neverred contabilidad finanzas dinero
    11223344 11112222 12344321 123454321 123654789 147258369 789456123 987456321 10203040
""".split())
# Lo que se escribe recorriendo el teclado, en un sentido o en el otro.
_ROWS = [way for row in map(_core, (
    "01234567890123456789", "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm",
    "qazwsxedcrfvtgbyhnujmikolp", "azertyuiopqsdfghjklmwxcvbn", "!@#$%^&*()_+",
    "йцукенгшщзхъфывапролджэячсмитьбю")) for way in (row, row[::-1])]


def password_easy(pw, name="", email=""):
    """¿Es de las que se prueban primero: muy común, una fila del teclado, algo repetido, o el
    nombre o el correo de la cuenta? Solo se mira al elegirla: con la que ya se tenga se sigue
    entrando."""
    core, local = _core(pw), email.split("@")[0]
    own = {_core(word) for word in [name, email, local] + re.split(r"[\W_]+", name + " " + local) if word}
    return (core in _COMMON or core in own or core in (core + core)[1:-1]
            or any(core in row for row in _ROWS))


# Reexportado: la validación vivía aquí hasta la 2.11.0.
from validation import (  # noqa: E402,F401
    CURRENCY_RE, DATE_RE, ID_RE, MONTH_RE, NO_DESC, VALID_TYPES, repair_data,
    validate_data)
