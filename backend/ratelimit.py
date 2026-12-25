"""Límites de intentos en memoria: por IP (o red IPv6 /64), por cuenta y del latido.

Un solo proceso: el estado vive aquí y no se comparte entre réplicas.
"""
import ipaddress
import os
import threading
import time

from auth import token_hash

# Rate-limit anti fuerza bruta (en memoria): intentos por IP y ventana
RATE_MAX = int(os.environ.get("NEVERRED_RATE_MAX", "10"))
RATE_WINDOW = int(os.environ.get("NEVERRED_RATE_WINDOW", "600"))
# Tope de claves del mapa: sin él, una IP falseada por petición (TRUST_PROXY)
# hace crecer el diccionario sin límite. Al llenarse se olvida la más antigua.
RATE_MAX_KEYS = int(os.environ.get("NEVERRED_RATE_MAX_KEYS", "10000"))
_rate = {}  # ip -> [intentos, fin_ventana_ts]
_rate_lock = threading.Lock()
_rate_ops = 0


def _rate_prune(now):
    """Elimina ventanas ya caducadas. Debe llamarse con _rate_lock tomado."""
    for key in [k for k, v in _rate.items() if v[1] < now]:
        del _rate[key]


def client_key(ip):
    """IPv4 tal cual; IPv6 agrupada por su red /64 (S-39)."""
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return ip
    if addr.version == 6:
        if addr.ipv4_mapped:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network((addr, 64), strict=False))
    return str(addr)


# Claves que no se expulsan con la tabla llena: los fallos por cuenta protegen
# las contraseñas y los códigos aunque el atacante cambie de IP.
_RATE_KEEP = ("cuenta:", "clave:", "paso2")


def _rate_evict():
    """Con la tabla llena, olvida la clave de IP más antigua (S-39). Antes se
    rechazaba a todo cliente nuevo: quien llenaba la tabla dejaba fuera a los
    demás. Debe llamarse con _rate_lock tomado."""
    ips = [k for k in _rate if not k.startswith(_RATE_KEEP)]
    victim = min(ips or _rate, key=lambda k: _rate[k][1])
    del _rate[victim]


def rate_limited(ip, limit=None, window=None, n=1):
    """Anota un intento de `ip` (o de otra clave), o `n` a la vez, y dice si supera
    su límite. `window` (segundos) sustituye a RATE_WINDOW para esa clave."""
    global _rate_ops
    now = int(time.time())
    with _rate_lock:
        _rate_ops += 1
        if _rate_ops >= 256:
            _rate_ops = 0
            _rate_prune(now)
        span = RATE_WINDOW if window is None else window
        count, reset = _rate.get(ip, (0, now + span))
        if now > reset:
            count, reset = 0, now + span
        if ip not in _rate and len(_rate) >= RATE_MAX_KEYS:
            _rate_prune(now)
            if len(_rate) >= RATE_MAX_KEYS:
                _rate_evict()  # nunca crece sin tope
        count += n
        _rate[ip] = [count, reset]
        return count > (RATE_MAX if limit is None else limit)


def rate_reset(ip):
    with _rate_lock:
        _rate.pop(ip, None)


def rate_refund(key):
    """Devuelve un intento acertado. No borra los fallos anteriores: si lo
    hiciera, entrar en una cuenta propia dejaría probar otras sin fin (S-22)."""
    with _rate_lock:
        if key in _rate and _rate[key][0] > 0:
            _rate[key][0] -= 1


# Fallos por cuenta, vengan de la IP que vengan. Es más alto que el de una IP
# para que nadie deje fuera al titular desde un solo equipo.
ACCOUNT_FACTOR = 5


def account_key(email):
    return "cuenta:" + token_hash(email)[:32]


# Correos de recuperación por cuenta y ventana (S-38): desde muchas IP se podía
# llenar el buzón de alguien e invalidar su enlace en cada petición.
RESET_ACCOUNT_MAX = 3


# Rate-limit propio de /api/ping (latido cada 10 s por pestaña). No comparte
# mapa con el de login para no consumir el cupo anti fuerza bruta.
PING_MAX = int(os.environ.get("NEVERRED_PING_MAX", "240"))
PING_WINDOW = 60
_ping = {}  # ip -> [intentos, fin_ventana_ts]
_ping_lock = threading.Lock()


def ping_limited(ip):
    now = int(time.time())
    with _ping_lock:
        if len(_ping) > RATE_MAX_KEYS:
            for key in [k for k, v in _ping.items() if v[1] < now]:
                del _ping[key]
            if len(_ping) > RATE_MAX_KEYS:
                _ping.clear()  # cota dura: el cupo de ping no es un control de acceso
        count, reset = _ping.get(ip, (0, now + PING_WINDOW))
        if now > reset:
            count, reset = 0, now + PING_WINDOW
        count += 1
        _ping[ip] = [count, reset]
        return count > PING_MAX
