"""Cifrado de secretos guardados en la BD (S-47): las claves de Alpha Vantage de
cada usuario y las de su verificación en dos pasos (N-10).

La clave del servidor vive fuera de la BD: en NEVERRED_SECRET_KEY o, si no
está, en un fichero (600) que se crea la primera vez: el que indique
NEVERRED_SECRET_KEY_FILE o, por defecto, `secret.key` junto a la BD. En
desarrollo conviene sacarlo del repositorio con NEVERRED_SECRET_KEY_FILE. Quien se lleve solo la BD (o una copia de seguridad) no puede leer los
secretos. No protege frente a quien controle el servidor: eso llegará con el
cifrado de extremo a extremo (3.0.0).

La biblioteca estándar no trae AES, así que se usa HMAC-SHA256 en modo
contador como flujo de cifrado y una etiqueta HMAC-SHA256 sobre el nonce y
el texto cifrado (cifrar y luego autenticar), con claves derivadas distintas
para cada uso. Formato: "v1:" + base64url(nonce 16 B | cifrado | etiqueta 32 B).
"""
import base64
import hashlib
import hmac
import os
import secrets
import threading

from config import DB_PATH

PREFIX = "v1:"
NONCE_LEN = 16
TAG_LEN = 32
MIN_ENV_LEN = 32
MIN_FILE_BYTES = 16  # las que crea la app tienen 32
_lock = threading.Lock()
_keys = None  # (clave de cifrado, clave de autenticación)


class SecretKeyError(Exception):
    """La clave del servidor no vale o no se puede crear. El libro no depende de
    ella: solo se quedan sin guardar o sin leer las claves de Mercado y las de la
    verificación en dos pasos."""


def key_path():
    path = os.environ.get("NEVERRED_SECRET_KEY_FILE", "").strip()
    if path:
        return os.path.abspath(os.path.expanduser(path))
    return os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "secret.key")


def _master():
    env = os.environ.get("NEVERRED_SECRET_KEY", "").strip()
    if env:
        if len(env) < MIN_ENV_LEN:
            raise SecretKeyError("NEVERRED_SECRET_KEY debe tener al menos %d caracteres."
                                 % MIN_ENV_LEN)
        return hashlib.sha256(env.encode()).digest()
    path = key_path()
    try:
        with open(path, "rb") as f:
            key = bytes.fromhex(f.read().strip().decode("ascii"))
        if len(key) >= MIN_FILE_BYTES:
            return key
    except FileNotFoundError:
        key = None
    except ValueError:
        key = b""
    except OSError as e:
        raise SecretKeyError("No se pudo leer %s: %s." % (path, e.strerror))
    if key is not None:
        # Vacío o recortado también es un fichero dañado: antes servía de clave,
        # y cualquiera con la base de datos podía descifrar los secretos (S-57).
        raise SecretKeyError("%s no es válido: restáuralo o bórralo para crear uno nuevo "
                             "(habrá que volver a escribir las claves de Mercado, y quien use la "
                             "verificación en dos pasos entrará con un código de recuperación)."
                             % path)
    key = secrets.token_bytes(32)
    # O_EXCL: si dos procesos arrancan a la vez, gana uno y el otro lo lee.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _master()
    except OSError as e:  # p. ej., la carpeta de NEVERRED_SECRET_KEY_FILE no existe
        raise SecretKeyError("No se pudo crear %s: %s." % (path, e.strerror))
    with os.fdopen(fd, "w") as f:
        f.write(key.hex() + "\n")
    return key


def _derived():
    global _keys
    with _lock:
        if _keys is None:
            master = _master()
            _keys = (hmac.new(master, b"neverred-enc", hashlib.sha256).digest(),
                     hmac.new(master, b"neverred-mac", hashlib.sha256).digest())
        return _keys


def exists():
    """¿Hay clave, sirva o no? Sin crearla."""
    return bool(os.environ.get("NEVERRED_SECRET_KEY", "").strip()) or os.path.exists(key_path())


def check(needed=False):
    """Al arrancar: avisa si la clave no vale, sin crear ninguna. No impide
    arrancar, porque el libro no la usa. Con `needed`, sí: el servidor exige la
    verificación en dos pasos y sin clave nadie podría activarla ni registrarse."""
    if not needed and not exists():
        return  # se creará cuando haga falta
    try:
        _derived()
    except SecretKeyError as e:
        if needed:
            raise SystemExit("[neverred] %s Este servidor la necesita: la verificación en dos "
                             "pasos es obligatoria en él." % e)
        print("[neverred] Aviso: %s Mientras tanto no se pueden usar las claves de Mercado ni "
              "los códigos de la verificación en dos pasos (los de recuperación, sí); la "
              "contabilidad no se ve afectada." % e)


def reset():
    """Olvida la clave cargada (pruebas, o tras cambiar NEVERRED_DB)."""
    global _keys
    with _lock:
        _keys = None


def _stream(enc_key, nonce, n):
    out = bytearray()
    counter = 0
    while len(out) < n:
        out += hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        counter += 1
    return bytes(out[:n])


def encrypt(text):
    enc_key, mac_key = _derived()
    data = text.encode("utf-8")
    nonce = secrets.token_bytes(NONCE_LEN)
    ct = bytes(a ^ b for a, b in zip(data, _stream(enc_key, nonce, len(data))))
    tag = hmac.new(mac_key, PREFIX.encode() + nonce + ct, hashlib.sha256).digest()
    return PREFIX + base64.urlsafe_b64encode(nonce + ct + tag).decode("ascii")


def decrypt(token):
    """Texto en claro, o None si no es de este formato, se ha manipulado, se
    cifró con otra clave o la del servidor no vale."""
    if not isinstance(token, str) or not token.startswith(PREFIX):
        return None
    try:
        raw = base64.urlsafe_b64decode(token[len(PREFIX):].encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None
    if len(raw) < NONCE_LEN + TAG_LEN:
        return None
    nonce, ct, tag = raw[:NONCE_LEN], raw[NONCE_LEN:-TAG_LEN], raw[-TAG_LEN:]
    try:
        enc_key, mac_key = _derived()
    except SecretKeyError:
        return None
    good = hmac.new(mac_key, PREFIX.encode() + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, good):
        return None
    data = bytes(a ^ b for a, b in zip(ct, _stream(enc_key, nonce, len(ct))))
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def is_encrypted(value):
    return isinstance(value, str) and value.startswith(PREFIX)
