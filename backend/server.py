#!/usr/bin/env python3
"""NeverRed backend — sin dependencias externas (solo biblioteca estandar).

- Sirve la app estatica (index.html, styles.css, app.js).
- API JSON con registro/login de usuarios, sesiones con token y
  persistencia de los datos contables por usuario en SQLite.
- Este archivo es el punto de entrada: arranque, conexiones, sesión, tabla de
  rutas y latidos. Las rutas de cuenta, datos, mercado y telemetría están en
  `routes_*.py`; los límites, la auditoría y el correo, en `ratelimit.py`,
  `auditlog.py` y `mail.py`.

Uso:
    python3 backend/server.py [--port 8000]

La base de datos se crea automaticamente en backend/neverred.db.
"""
import gzip
import io
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import sqlite3  # re-export histórico para tests
import ssl
import sys
import threading
import time
import traceback
from email.errors import FirstHeaderLineIsContinuationDefect, MissingHeaderBodySeparatorDefect
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, urlsplit

import accounts
import backup
import config
import mail
import secretbox
import twofactor
from auditlog import AUDIT_DAYS, audit
from auth import ServerBusy, device_name, token_hash
from config import BASE_DIR, DB_PATH, SHELL, VERSION  # BASE_DIR se re-exporta para tests
from demo import DEMO_DOMAIN, DEMO_EMAIL, DEMO_NAME  # noqa: F401 - para tests
from money import parse_json
from ratelimit import client_key, ping_limited, rate_limited, rate_refund
from routes_admin import AdminRoutes
from routes_auth import AuthRoutes
from routes_data import (  # SNAPSHOT_INTERVAL y _last_valid_snapshot: para tests
    SNAPSHOT_INTERVAL,
    DataRoutes,
    _last_valid_snapshot,
)
from routes_market import MarketRoutes
from routes_telemetry import TelemetryRoutes
from routes_twofactor import TwoFactorRoutes
from schema import db, etag_of, init_db  # etag_of se re-exporta para tests
from static import GZIP_MIN_BYTES, MIME, StaticMixin  # MIME se re-exporta para tests
from telemetry import TELEMETRY_SINK, forward_loop

# Caducidad por inactividad: el token muere si no se usa en este plazo,
# aunque no haya llegado a SESSION_DAYS (un token robado vale menos tiempo).
SESSION_IDLE_DAYS = int(os.environ.get("NEVERRED_SESSION_IDLE_DAYS", "7"))
# Amortización de escrituras de sesión: `last_seen` se reescribe como mucho
# cada 5 min y la limpieza global cada 5 min (antes: 4 escrituras + COMMIT en
# cada petición autenticada). La lectura sigue comprobando la caducidad exacta.
SESSION_TOUCH_SECONDS = 300
SESSION_CLEANUP_SECONDS = 300


# Latidos de pestaña para el autoapagado (lo activan los lanzadores de
# escritorio con NEVERRED_QUIT_WHEN_IDLE=1): cada pestaña late cada 10 s y avisa
# al cerrarse. IDLE_TIMEOUT segundos después de cerrar la última, y tras 60 s de
# arranque, el servidor se apaga solo.
QUIT_WHEN_IDLE = os.environ.get("NEVERRED_QUIT_WHEN_IDLE") == "1"
IDLE_TIMEOUT = int(os.environ.get("NEVERRED_IDLE_TIMEOUT", "20"))
# Una pestaña callada no es una pestaña cerrada (D-113). El navegador frena los
# temporizadores de las ocultas: Chrome a uno por minuto y Safari hasta a 20 s
# por cada página oculta que tenga. Estos plazos son para la que desaparece sin
# despedirse, por ejemplo si el navegador falla.
VISIBLE_TIMEOUT = max(120, IDLE_TIMEOUT)
HIDDEN_TIMEOUT = max(3600, IDLE_TIMEOUT)
IDLE_CHECK_SECONDS = 5
_tabs = {}  # página -> (instante en que deja de contar, ¿se ha despedido?)
_tabs_lock = threading.Lock()
_had_tabs = False
_start_ts = int(time.time())



_log = None
# Métricas por petición: activas con NEVERRED_METRICS=1 o, por defecto, cuando
# hay log a fichero. Son una línea JSON por request; nunca incluyen el cuerpo.
METRICS = os.environ.get(
    "NEVERRED_METRICS", "1" if os.environ.get("NEVERRED_LOG_FILE") else "0") == "1"


def log_metric(method, path, status, elapsed_ms, user_id=None):
    line = json.dumps({
        "event": "http",
        "method": method,
        "path": path,
        "status": status,
        "ms": round(elapsed_ms, 1),
        "user_id": user_id,
    }, sort_keys=True)  # en ASCII: la ruta la escribe el cliente (S-59)
    if _log:
        _log.info(line)
    else:
        print(line, flush=True)


def setup_logging():
    """Log a fichero con rotación si NEVERRED_LOG_FILE está definido."""
    global _log
    path = os.environ.get("NEVERRED_LOG_FILE")
    if not path:
        return
    import logging
    from logging.handlers import RotatingFileHandler
    logger = logging.getLogger("neverred")
    logger.setLevel(logging.INFO)
    logger.addHandler(RotatingFileHandler(path, maxBytes=1_000_000, backupCount=5,
                                          encoding="utf-8"))
    _log = logger


MAX_SESSIONS = 10

# Limpieza global de sesiones caducadas y auditoría vieja, como mucho cada
# SESSION_CLEANUP_SECONDS. Devuelve True si esta llamada hizo trabajo.
_last_session_cleanup = 0.0
_session_cleanup_lock = threading.Lock()


def cleanup_sessions(con, now):
    global _last_session_cleanup
    with _session_cleanup_lock:
        if now - _last_session_cleanup < SESSION_CLEANUP_SECONDS:
            return False
        _last_session_cleanup = now
    con.execute("DELETE FROM sessions WHERE expires_at <= ? OR last_seen <= ?",
                (now, now - SESSION_IDLE_DAYS * 86400))
    con.execute("DELETE FROM audit_log WHERE ts <= ?", (now - AUDIT_DAYS * 86400,))
    return True


MAX_TABS = int(os.environ.get("NEVERRED_MAX_TABS", "64"))


def tab_seen(tab, hidden=False, closing=False):
    """Registra el latido de una página abierta, que dice si está oculta o
    cerrándose. Cada carga tiene su identificador: después de despedirse, un
    latido suyo que llegue tarde no cuenta (D-113).

    Solo se guarda si el autoapagado por inactividad está activo: sin él nadie
    lee el mapa y almacenar cada latido sería memoria sin uso (y sin cota, ya
    que /api/ping es público). Con autoapagado el uso es local y las pestañas
    son unas pocas; aun así se poda y se acota por si acaso.
    """
    global _had_tabs
    if not QUIT_WHEN_IDLE:
        _had_tabs = True
        return
    now = time.time()
    with _tabs_lock:
        if _tabs.get(tab, (0, False))[1]:
            return
        if tab not in _tabs and len(_tabs) >= MAX_TABS:
            for t in [t for t, (end, _) in _tabs.items() if now > end]:
                del _tabs[t]
            if len(_tabs) >= MAX_TABS:
                return  # tope duro: se ignora el latido, no se expulsa a nadie
        wait = (IDLE_TIMEOUT if closing else
                HIDDEN_TIMEOUT if hidden else VISIBLE_TIMEOUT)
        _tabs[tab] = (now + wait, closing)
        _had_tabs = True


def prune_tabs(now=None):
    """Elimina las pestañas que ya no cuentan. Devuelve cuántas quedan vivas."""
    now = now if now is not None else time.time()
    with _tabs_lock:
        for t in [t for t, (end, _) in _tabs.items() if now > end]:
            del _tabs[t]
        return len(_tabs)


def idle_due(now, last):
    """¿Hubo pestañas y ya no queda ninguna? `last` es la comprobación anterior."""
    if now - last > 12 * IDLE_CHECK_SECONDS:
        # El equipo ha estado suspendido: nadie ha podido latir y al despertar
        # las pestañas siguen ahí (D-113).
        with _tabs_lock:
            for t, (end, closed) in _tabs.items():
                _tabs[t] = (end + now - last, closed)
    return _had_tabs and now - _start_ts > 60 and prune_tabs(now) == 0


def idle_sweep(server):
    """Hilo vigilante: apaga el servidor al quedarse sin pestañas."""
    last = time.time()
    while True:
        time.sleep(IDLE_CHECK_SECONDS)
        if not QUIT_WHEN_IDLE:
            return
        now = time.time()
        if idle_due(now, last):
            print("[neverred] Sin pestañas: apagando.")
            server.shutdown()
            return
        last = now




# Carpeta de la copia diaria (N-8); vacía = sin copias automáticas.
BACKUP_DIR = os.environ.get("NEVERRED_BACKUP_DIR", "").strip()
SESSION_COOKIE = "nr_session"
DEVICE_COOKIE = "nr_device"
DEVICE_DAYS = 365  # sin entrar en ese tiempo, un navegador vuelve a ser nuevo
MAX_DEVICES = 20   # por cuenta; un programa que entre sin guardar la cookie es siempre nuevo
COOKIE_SECURE = False  # se activa al servir por TLS (ver main)


def _own_copies():
    """¿Son las copias automáticas de la app de escritorio? (N-23)"""
    return bool(config.DESKTOP_DIR) and not BACKUP_DIR


def _no_updates():
    return os.path.join(config.DESKTOP_DIR, "no_updates")


# ---------------- Servidor HTTP ----------------
class _TimedSocket(io.RawIOBase):
    """El socket de una conexión, con un plazo para cada parte de la petición.

    El `timeout` de la stdlib vale para cada lectura suelta: quien mandaba un byte
    de vez en cuando ocupaba un hilo sin fin (S-55). Aquí las cabeceras tienen un
    plazo en total y el cuerpo, uno por bloque: lo lento pero vivo (1 KB/s) acaba.
    Al responder pasaba lo contrario: `sendall` cuenta ese plazo para la respuesta
    entera, y un libro grande no se podía descargar con mala conexión (D-128).
    """
    HEADER_SECONDS = 20
    BLOCK = 16 * 1024

    def __init__(self, sock, timeout):
        self._sock = sock
        self._timeout = timeout
        self.wait_request()

    def readable(self):
        return True

    def writable(self):
        return True

    def wait_request(self):
        """Lo siguiente es otra petición: su plazo empieza con el primer byte."""
        self._until, self._in_body = None, False

    def start_body(self):
        self._until, self._in_body, self._block = time.monotonic() + self._timeout, True, 0

    def readinto(self, buf):
        wait = self._timeout
        if self._until is not None:
            wait = min(wait, self._until - time.monotonic())
            if wait <= 0:
                raise socket.timeout("la petición tarda demasiado en llegar")
        self._sock.settimeout(wait)
        n = self._sock.recv_into(buf)
        if self._in_body:
            self._block += n
            if self._block >= self.BLOCK:
                self.start_body()
        elif self._until is None:
            self._until = time.monotonic() + self.HEADER_SECONDS
        return n

    def write(self, data):
        with memoryview(data) as view:
            for i in range(0, len(view), self.BLOCK):
                self._sock.settimeout(self._timeout)
                self._sock.sendall(view[i:i + self.BLOCK])
            return len(view)


# Lo que no se escribe tal cual en el registro: con ESC o CSI, una ruta podía
# mover el cursor o borrar líneas en el terminal de quien lo mira (S-59).
_LOG_ESCAPES = {c: "\\x%02x" % c for c in (*range(0x20), *range(0x7F, 0xA0))}


# Escapes de JSON: un par (un emoji), medio par o cualquier otro.
_ESCAPES_RE = re.compile(r"\\(?:u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}"
                         r"|(u[dD][89a-fA-F][0-9a-fA-F]{2})|.)", re.S)


def _whole_text(text):
    """JSON sin medios emojis: uno recortado por la mitad no es texto y no se
    puede guardar ni devolver. Era un 500, y la app reintentaba sin fin (D-130)."""
    return _ESCAPES_RE.sub(lambda m: "\\ufffd" if m.group(1) else m.group(0), text)


class _HeaderLines:
    """Da a la stdlib las líneas de cabecera y anota si alguna lleva un CR suelto:
    ella lo toma por fin de línea y un proxy no, y cada uno vería cabeceras
    distintas (S-52)."""

    def __init__(self, source):
        self.source = source
        self.bare_cr = False

    def readline(self, limit=-1):
        line = self.source.readline(limit)
        self.bare_cr = self.bare_cr or b"\r" in line[:-2]
        return line


class Handler(AuthRoutes, TwoFactorRoutes, AdminRoutes, DataRoutes, MarketRoutes, TelemetryRoutes,
              StaticMixin, BaseHTTPRequestHandler):
    server_version = "NeverRed/" + VERSION
    # Sin «Python/x.y» en Server: no aporta y sí revela el entorno
    # (mismo criterio que el relay y el sink; B-12). Se redefine
    # version_string() para además no dejar el espacio colgante de
    # «server_version + ' ' + sys_version» cuando sys_version es vacío.
    sys_version = ""

    def version_string(self):
        return (self.server_version or "").strip()
    # HTTP/1.1 permite keep-alive; todas las respuestas van con Content-Length
    # (o son 204/304 sin cuerpo) para que el framing sea inequívoco.
    protocol_version = "HTTP/1.1"
    # Segundos de espera de la conexión; los plazos en total, en _TimedSocket.
    timeout = 15

    def setup(self):
        self.connection = self.request
        self._io = self.wfile = _TimedSocket(self.connection, self.timeout)
        self.rfile = io.BufferedReader(self._io)

    def log_message(self, fmt, *args):  # noqa: A002 - firma de la stdlib
        if args and "/api/ping" in str(args[0]):
            return  # los latidos cada 10 s no ensucian el log
        # Un enlace de recuperación no debe quedar utilizable en el log (S-26).
        line = re.sub(r"([?&]reset=)[^&\s\"]+", r"\1***", "[neverred] " + fmt % args)
        line = line.translate(_LOG_ESCAPES)
        if _log:
            _log.info(line)
        else:
            print(line, flush=True)

    def handle_one_request(self):
        # La instancia se reutiliza en keep-alive: el estado de una respuesta
        # (cookies, ETag extra, HEAD) no debe filtrarse a la siguiente.
        self._cookies = []
        self._extra = None
        self._head = False
        self._body_read = False
        self._length = 0  # bytes de cuerpo de la petición (parse_request)
        self._headers_started = False
        self._status_code = 0
        self._user_id = None
        self._client = None  # cliente contado en Server.enter, si hay proxy
        self._answer = None  # respuesta que espera a que se suelte el turno (S-70)
        self._io.wait_request()
        started = time.perf_counter()
        try:
            super().handle_one_request()
            if not self.close_connection:
                self._discard_body()  # por si un manejador no lo hizo (S-52)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            # Un fallo no controlado no debe dejar una respuesta a medias: si
            # aún no se enviaron cabeceras, devolvemos un 500 JSON con framing;
            # si ya empezaron, lo único seguro es cerrar la conexión.
            traceback.print_exc()
            if not getattr(self, "_headers_started", False):
                self._body_read = True
                self.close_connection = True
                try:
                    self._send_json(500, {"error": "Error interno."})
                except Exception:
                    self.close_connection = True
            else:
                self.close_connection = True
        finally:
            if self._client:
                self.server.leave(self._client)
            if self._held:
                self.server.leave(*self._held)
                self._held = None
            if METRICS and self.command and self.path and self._status_code:
                path = urlparse(self.path).path
                if path != "/api/ping":
                    log_metric(self.command, path, self._status_code,
                               (time.perf_counter() - started) * 1000,
                               self._user_id)

    def parse_request(self):
        """Tras leer las cabeceras, exige que esté claro dónde acaba la petición
        (S-52). Si no, un proxy que reutilice la conexión podría ver el final en
        otro sitio y mezclar las peticiones de dos usuarios: se responde un
        error, no se lee nada más y se cierra. Igual con las que vienen para otro
        servidor (S-58) o de quien ya ocupa demasiado (S-55)."""
        source = self.rfile
        self.rfile = lines = _HeaderLines(source)
        try:
            if not super().parse_request():
                return False
        finally:
            self.rfile = source
        error = (self._framing_error(lines.bare_cr) or self._host_error()
                 or self._crowd_error())
        if error is None:
            return True
        self._body_read = True
        self.close_connection = True
        self._head = self.command == "HEAD"
        self._send_json(*error)
        return False

    def _framing_error(self, bare_cr):
        """(código, respuesta) si la longitud del cuerpo es ambigua. Si no lo es,
        la deja en `self._length`, el único valor que usan los manejadores."""
        # Con una línea mal formada, la stdlib ignora en silencio todas las que
        # la siguen, también Content-Length.
        if bare_cr or any(isinstance(d, (FirstHeaderLineIsContinuationDefect,
                                         MissingHeaderBodySeparatorDefect))
                          for d in self.headers.defects):
            return 400, {"error": "Cabeceras HTTP no válidas."}
        if self.headers.get("Transfer-Encoding") is not None:
            return 411, {"error": "Transfer-Encoding no admitido: indica Content-Length."}
        values = self.headers.get_all("Content-Length") or ["0"]
        # Solo dígitos: int() admitiría «-5», «+5» o «3_8».
        if len(values) > 1 or not re.fullmatch(r"[0-9]{1,15}", values[0].strip(" \t")):
            return 400, {"error": "Content-Length no válido."}
        self._length = int(values[0])
        return None

    def _host_error(self):
        """En el escritorio, solo peticiones para este equipo (S-58). Una web
        podía apuntar su dominio a 127.0.0.1 (DNS rebinding) y hablar con la app
        como si fuera su propio servidor: ahí el Host lleva su nombre. Fuera del
        escritorio no se mira: cada servidor propio tiene su dominio o su IP."""
        host = self.headers.get("Host")
        if not host or not QUIT_WHEN_IDLE \
                or not self.server.server_address[0].startswith(("127.", "::1")):
            return None
        try:
            name = urlsplit("//" + host.strip()).hostname
        except ValueError:
            name = None
        if name in ("127.0.0.1", "localhost", "::1", urlsplit(mail.APP_URL).hostname):
            return None
        return 421, {"error": "Esta copia de NeverRed solo se puede abrir desde este equipo."}

    def _crowd_error(self):
        """Tras un proxy todas las conexiones son suyas: el tope por cliente de
        Server se aplica a las peticiones que tiene en curso cada uno (S-55)."""
        if os.environ.get("NEVERRED_TRUST_PROXY") != "1":
            return None
        client = "proxy:" + self.client_ip()
        if not self.server.enter(client, limit=self.server.MAX_PER_CLIENT):
            return 503, {"error": "Demasiadas peticiones a la vez desde tu red. "
                                  "Inténtalo de nuevo en unos segundos."}
        self._client = client
        return None

    def send_response_only(self, code, message=None):
        # Marca el punto de no retorno: a partir de aquí no se puede sustituir
        # la respuesta por un 500 sin corromper el framing.
        self._headers_started = True
        self._status_code = code
        super().send_response_only(code, message)

    def _accepts_gzip(self):
        for part in (self.headers.get("Accept-Encoding") or "").split(","):
            name, _, params = part.strip().partition(";")
            if name.strip().lower() not in ("gzip", "*"):
                continue
            q = 1.0
            for p in params.split(";"):
                p = p.strip()
                if p.startswith("q="):
                    try:
                        q = float(p[2:])
                    except ValueError:
                        q = 0.0
            if q > 0:
                return True
        return False

    @staticmethod
    def _etag_matches(header, etag):
        # Igualdad exacta o validador débil con prefijo real "W/" (no un
        # lstrip de caracteres, que casaría con p. ej. "WoW/etag").
        for tag in (header or "").split(","):
            tag = tag.strip()
            if tag == "*" or tag == etag or tag == "W/" + etag:
                return True
        return False

    def _discard_body(self):
        """Consume un cuerpo pequeño que el handler no llegó a leer.

        Sin esto, en keep-alive el cuerpo pendiente se interpretaría como la
        siguiente petición. Los cuerpos enormes no se drenan: se cierra.
        """
        if self._body_read:
            return
        if self._length > 1_000_000:
            self.close_connection = True
            return
        remaining = self._length
        self._io.start_body()
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
        self._body_read = True

    def client_ip(self):
        """Clave del cliente para los límites de intentos.

        Tras un proxy de confianza vale la última dirección de X-Forwarded-For,
        la que escribe ese proxy: la primera la elige el cliente si el proxy
        añade en vez de reemplazar (S-40). Una red IPv6 /64 cuenta como un solo
        cliente: suele ser de un mismo equipo o casa, y con direcciones sueltas
        se podía llenar la tabla de límites (S-39)."""
        ip = self.client_address[0]
        if os.environ.get("NEVERRED_TRUST_PROXY") == "1":
            fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
            if fwd:
                ip = fwd
        return client_key(ip)

    # -- utilidades --
    def _audit(self, action, user_id=None, detail=""):
        audit(action, user_id, detail)

    def _ip_limited(self, action, limit=None, window=None):
        """Anota un intento de `action` desde esta IP y dice si supera su tope.
        Cada acción lleva su cuenta: en una oficina o tras un CGNAT, agotar una
        no bloquea las demás a toda la red (S-63)."""
        return rate_limited("%s:%s" % (action, self.client_ip()), limit, window)

    def _ip_refund(self, action):
        rate_refund("%s:%s" % (action, self.client_ip()))

    def _is_https(self):
        """¿Llega el navegador por HTTPS? Por TLS propio o, si se confía en el
        proxy, por lo que este declare: lo último no se puede saber al
        arrancar, así que se mira en cada petición (S-28)."""
        if os.environ.get("NEVERRED_TRUST_PROXY") == "1":
            proto = (getattr(self, "headers", None) or {}).get("X-Forwarded-Proto") or ""
            proto = proto.split(",")[0].strip().lower()
            if proto in ("http", "https"):
                return proto == "https"
        return COOKIE_SECURE

    def _own_origin(self):
        """Origen exacto de este servidor (esquema + host + puerto del Host)."""
        host = (self.headers.get("Host") or "").strip()
        if not host:
            return None
        return ("https" if self._is_https() else "http") + "://" + host

    def _foreign_write(self):
        """True (y responde 403) si la escritura la lanza otra web (S-33).

        Manda Sec-Fetch-Site, que el navegador no deja falsificar y no depende
        de cómo reescriba el proxy el Host. Los navegadores que no lo envían
        (o en HTTP sin localhost) se miran por Origin, sin el esquema: tras un
        proxy que no lo declara, aquí parecería `http`. Los programas que no
        son un navegador no mandan ninguno de los dos y siguen funcionando.
        """
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        origin = (self.headers.get("Origin") or "").strip()
        if site:
            foreign = site not in ("same-origin", "none")
        elif origin:
            own = {(self.headers.get("Host") or "").strip().lower(),
                   urlparse(mail.APP_URL).netloc.lower()}
            foreign = urlparse(origin).netloc.lower() not in own - {""}
        else:
            foreign = False
        if foreign:
            self._send_json(403, {"error": "Petición de otro sitio web rechazada."})
        return foreign

    def _cors_headers(self):
        # Solo CORS al propio origen (comparación exacta, puerto incluido).
        # Cualquier otro origen (incluido `null`) no recibe cabeceras y el
        # navegador lo bloquea. La carcasa ya no admite file:// (RC-06).
        origin = self.headers.get("Origin") or ""
        allowed = None
        if origin and origin == self._own_origin():
            allowed = origin
        if allowed:
            self.send_header("Access-Control-Allow-Origin", allowed)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, PUT, DELETE, OPTIONS")
            # Navegador cachea el preflight (por defecto lo repetiría cada
            # vez): un día de caches quita miles de preflights.
            self.send_header("Access-Control-Max-Age", "86400")

    def _send_not_modified(self, etag):
        """304 de la API: el cliente ya tiene esa versión."""
        self._discard_body()
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def _send_json(self, code, obj, compress=False):
        """`compress` es para el libro (diez veces menos, D-110). Las demás
        respuestas son pequeñas, y algunas llevan el token de la sesión."""
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        packed = compress and len(body) >= GZIP_MIN_BYTES and self._accepts_gzip()
        if packed:
            body = gzip.compress(body, 6)
        if self._turn is None:
            self._write_json(code, body, packed, compress)
        else:  # la manda _dispatch: el turno no espera a la red (S-70)
            self._answer = (code, body, packed, compress)

    def _write_json(self, code, body, packed, compress):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if packed:
            self.send_header("Content-Encoding", "gzip")
        if compress:
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._cors_headers()
        for k, v in (getattr(self, "_extra", None) or {}).items():
            self.send_header(k, v)
        for cookie in getattr(self, "_cookies", ()):
            self.send_header("Set-Cookie", cookie)
        if not self._body_read:
            self._discard_body()
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if not getattr(self, "_head", False):
            self.wfile.write(body)

    def _cookie_name(self, name=SESSION_COOKIE):
        """Con HTTPS lleva `__Host-`: el navegador solo admite ese nombre si la pone
        este mismo servidor, y otro subdominio no puede colar la suya (S-60)."""
        return ("__Host-" if self._is_https() else "") + name

    def _read_cookie(self, name=SESSION_COOKIE):
        name = self._cookie_name(name)
        for part in (self.headers.get("Cookie") or "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                if k == name and v:
                    return v
        return ""

    def _set_cookie(self, name, value, days):
        """Con `days` a cero se va al cerrar el navegador."""
        parts = ["%s=%s" % (self._cookie_name(name), value), "Path=/", "HttpOnly", "SameSite=Lax"]
        if days:
            parts.append("Max-Age=%d" % (days * 86400))
        if self._is_https():
            parts.append("Secure")
        self._cookies.append("; ".join(parts))

    def _set_session_cookie(self, token, days):
        self._set_cookie(SESSION_COOKIE, token, days)

    def _clear_session_cookie(self):
        # Sin `Secure`, el navegador rechazaría también el borrado de `__Host-`.
        self._cookies.append("%s=; Path=/; Max-Age=0%s" % (
            self._cookie_name(), "; Secure" if self._is_https() else ""))

    def _current_token(self):
        # Cookie HttpOnly primero; Bearer para scripts (docs/api.md). El token
        # sigue en el cuerpo de login/registro/demo por eso (DP-10, S-43).
        token = self._read_cookie()
        if token:
            return token
        auth = self.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            return auth[len("Bearer "):].strip() or None
        return None

    def _read_body(self):
        """El cuerpo, o None si no llegó entero (corte o plazo agotado). En ese
        caso la conexión no se reutiliza: el resto pasaría por otra petición."""
        self._body_read = True
        self._io.start_body()
        try:
            raw = self.rfile.read(self._length)
        except OSError:
            raw = b""
        if len(raw) < self._length:
            self.close_connection = True
            return None
        return raw

    @staticmethod
    def _parse_body(raw, parse):
        """El JSON de un cuerpo, o None si no lo es o no ha llegado."""
        try:
            return parse(_whole_text(raw.decode("utf-8"))) if raw else None
        except Exception:
            return None

    def _read_json(self):
        # Son formularios y los manda cualquiera: leer 9 MB de JSON ocupa 130 de memoria
        # (S-69). El libro, que sí puede ser grande, va por DataRoutes._read_book.
        raw = self._read_body() if self._length <= 65_536 else None
        body = self._parse_body(raw, parse_json)
        # Los handlers leen campos: una lista o un texto no valen (D-74).
        return body if isinstance(body, dict) else None

    def _other_page(self, user_id):
        """La página que pide es de otra cuenta. La cookie es una para todas las
        pestañas: si en otra se ha entrado con esta cuenta, aquella ya no puede leer
        ni guardar, o mezclaría los dos libros (D-131)."""
        page = self.headers.get("X-NeverRed-User")
        return page is not None and page != str(user_id)

    def _auth_user(self, pending=False):
        """El usuario de la sesión, o None. Donde la verificación en dos pasos es
        obligatoria, sin activarla solo pasa lo que hace falta antes de entrar: `pending`."""
        token = self._current_token()
        if not token:
            return None
        now = int(time.time())
        con = db()
        row = con.execute(
            "SELECT u.*, s.last_seen AS session_last_seen,"
            " s.expires_at - s.created_at AS session_seconds "
            "FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ? AND s.expires_at > ? AND s.last_seen > ? AND u.suspended = 0",
            (token_hash(token), now, now - SESSION_IDLE_DAYS * 86400),
        ).fetchone()
        if row is not None and self._other_page(row["id"]):
            row = None  # para ella es como si su sesión se hubiera cerrado
        if row is not None:
            self._user_id = row["id"]
            changed = False
            if now - row["session_last_seen"] >= SESSION_TOUCH_SECONDS:
                con.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                            (now, token_hash(token)))
                changed = True
            if now - row["last_active"] >= 86400:
                # Actividad de la cuenta para la caducidad por inactividad
                # (D-94): basta con un día de precisión.
                con.execute("UPDATE users SET last_active = ? WHERE id = ?", (now, row["id"]))
                changed = True
            if cleanup_sessions(con, now):
                changed = True
            if changed:
                con.commit()
        con.close()
        if row is not None and not pending and not row["totp_secret"] and twofactor.required(row):
            raise twofactor.NotEnrolled()
        return row

    def _new_session(self, user_id, days=None):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        days = days or config.SESSION_DAYS
        con = db()
        con.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen, device)"
            " VALUES (?,?,?,?,?,?)",
            (token_hash(token), user_id, now, now + days * 86400, now,
             device_name(self.headers.get("User-Agent"))),
        )
        con.execute("UPDATE users SET last_active = ? WHERE id = ?", (now, user_id))
        # Limpieza oportunista de sesiones caducadas
        con.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        # Tope de sesiones por usuario: expulsa las más antiguas (rowid = orden real)
        con.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash NOT IN "
            "(SELECT token_hash FROM sessions WHERE user_id = ? ORDER BY rowid DESC LIMIT ?)",
            (user_id, user_id, MAX_SESSIONS))
        con.commit()
        con.close()
        return token

    @staticmethod
    def _device_hash(user_id, value):
        """Huella de la cookie de un navegador para esa cuenta: con dos cuentas en el mismo,
        la base de datos no dice que lo comparten."""
        return token_hash("%d:%s" % (user_id, value)) if value else ""

    def _known_device(self, user_id, remember):
        """¿Se había entrado ya en la cuenta desde este navegador? Desde ahora sí (N-11). Lo dice
        una cookie, y no «Chrome · Windows»: así avisa también si quien entra usa lo mismo.
        Sin «Recuérdame» se va al cerrar el navegador, como la de la sesión."""
        value, now = self._read_cookie(DEVICE_COOKIE), int(time.time())
        if remember or not value:
            value = value or secrets.token_urlsafe(32)
            self._set_cookie(DEVICE_COOKIE, value, DEVICE_DAYS if remember else 0)
        mine = (user_id, self._device_hash(user_id, value))
        con = db()
        try:
            con.execute("DELETE FROM known_devices WHERE seen_at <= ?", (now - DEVICE_DAYS * 86400,))
            known = con.execute("UPDATE known_devices SET seen_at = ? WHERE user_id = ?"
                                " AND device_hash = ?", (now,) + mine).rowcount > 0
            if not known:
                con.execute("INSERT INTO known_devices VALUES (?,?,?)", mine + (now,))
                con.execute("DELETE FROM known_devices WHERE user_id = ? AND rowid NOT IN (SELECT"
                            " rowid FROM known_devices WHERE user_id = ? ORDER BY seen_at DESC,"
                            " rowid DESC LIMIT ?)", (user_id, user_id, MAX_DEVICES))
            con.commit()
        finally:
            con.close()
        return known

    def _close_others(self, con, user_id, mine=True):
        """Cierra las sesiones de la cuenta, menos esta si es suya, y olvida los demás
        navegadores: si alguien había entrado, su próximo acceso vuelve a avisar. Devuelve
        cuántas ha cerrado. No confirma."""
        con.execute("DELETE FROM known_devices WHERE user_id = ? AND device_hash != ?",
                    (user_id, self._device_hash(user_id, self._read_cookie(DEVICE_COOKIE))))
        return con.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (
            user_id, token_hash(self._current_token() or "") if mine else "")).rowcount

    # -- API --
    def _api_export_log(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        con.execute("INSERT INTO user_flags (user_id, last_export) VALUES (?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET last_export=excluded.last_export",
                    (user["id"], int(time.time())))
        con.commit()
        con.close()
        self._send_json(200, {"ok": True})

    def _api_ping(self):
        # Latido de pestaña (cada 10 s). Con rate-limit propio y generoso: es
        # público, así que sin tope sirve para inundar el proceso.
        if ping_limited(self.client_ip()):
            return self._send_json(429, {"error": "Demasiados latidos. Espera un momento."})
        body = self._read_json() or {}
        tab = str(body.get("tab") or "")[:64]
        if not tab:
            return self._send_json(400, {"error": "Falta el identificador de pestaña."})
        tab_seen(tab, hidden=body.get("hidden") is True,
                 closing=body.get("closing") is True)
        # Sin autoapagado nadie lee los latidos: la página deja de enviarlos (D-112).
        self._send_json(200, {"ok": True, "quit_when_idle": QUIT_WHEN_IDLE})

    def _api_updates(self):
        """¿Busca la app de escritorio una versión nueva al abrirse? (U-50). Se guarda
        en un fichero de su carpeta porque lo lee el lanzador, antes de que haya
        servidor. Vale para toda la instalación, y por eso solo lo cambia quien administra:
        cualquiera, también la demo, podía dejar a los demás sin avisos (S-79)."""
        if self._admin() is None:
            return None
        if not config.DESKTOP_DIR:
            return self._send_json(404, {"error": "Ruta no encontrada."})
        body = self._read_json()
        if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        try:
            if not body["enabled"]:
                open(_no_updates(), "w").close()
            elif os.path.exists(_no_updates()):
                os.remove(_no_updates())
        except OSError:
            return self._send_json(500, {"error": "No se ha podido guardar el ajuste."})
        self._send_json(200, {"ok": True, "updates": body["enabled"]})

    def _api_backups(self):
        """Las copias automáticas de la app de escritorio (N-23): cómo están y, con PUT, si se
        hacen y en qué carpeta. Llevan la contabilidad de todos: para cambiarlas se pide la
        contraseña y, si se usa, el código."""
        user = self._admin()
        if user is None:
            return None
        if not _own_copies():
            return self._send_json(404, {"error": "Ruta no encontrada."})
        if self.command == "PUT":
            body = self._read_json() or {}
            enabled, folder = body.get("enabled"), body.get("folder", "")
            if not isinstance(enabled, bool) or not isinstance(folder, str) or "\0" in folder:
                return self._send_json(400, {"error": "Cuerpo JSON inválido."})
            # Windows copia las rutas entre comillas; «~» es como se escribe la carpeta personal.
            folder = os.path.expanduser(folder.strip().strip('"').strip())
            if not enabled:
                folder = backup.desktop_settings(config.DESKTOP_DIR)["folder"]  # dónde siguen las que hay
            if enabled and folder and not os.path.isabs(folder):
                return self._send_json(400, {"error": "Escribe la ruta completa de la carpeta, "
                                                      "desde el principio.", "code": "folder"})
            if enabled and folder and not os.path.isdir(folder):
                return self._send_json(400, {"error": "No se encuentra esa carpeta. Créala antes y "
                                                      "escribe su ruta completa.", "code": "folder"})
            if not self._password_ok(user, body) or not self._second_factor(user, body.get("code")):
                return None
            try:
                backup.set_desktop(DB_PATH, config.DESKTOP_DIR, enabled, folder)
            except (OSError, sqlite3.Error) as exc:
                print("[neverred] No se ha podido cambiar el ajuste de las copias (%s)." % type(exc).__name__)
                return self._send_json(400, {"error": "No se ha podido hacer una copia en esa carpeta. "
                                                      "Comprueba que hay sitio y que se puede escribir "
                                                      "en ella.", "code": "folder"})
        self._send_json(200, backup.desktop_status(config.DESKTOP_DIR))

    # -- enrutado --
    # Tabla de rutas de la API: método y ruta exacta -> manejador. Los
    # manejadores viven aquí y en los mixins routes_*.py.
    ROUTES = {
        ("GET", "/api/health"): "_api_health",
        ("GET", "/api/sessions"): "_api_sessions",
        ("GET", "/api/me"): "_api_me",
        ("GET", "/api/second-factor"): "_api_second_factor",
        ("GET", "/api/admin/accounts"): "_api_admin_accounts",
        ("GET", "/api/data"): "_api_get_data",
        ("GET", "/api/data/snapshots"): "_api_snapshots",
        ("GET", "/api/diagnose"): "_api_diagnose",
        ("GET", "/api/market/status"): "_api_market_status",
        ("GET", "/api/market/tickers"): "_api_market_tickers",
        ("GET", "/api/market/history"): "_api_market_history",
        ("GET", "/api/telemetry-consent"): "_api_telemetry_consent",
        ("GET", "/api/telemetry-summary"): "_api_telemetry_summary",
        ("GET", "/api/telemetry-forward-status"): "_api_forward_status",
        ("POST", "/api/register"): "_api_register",
        ("POST", "/api/login"): "_api_login",
        ("POST", "/api/login/code"): "_api_login_code",
        ("POST", "/api/second-factor/setup"): "_api_second_factor_setup",
        ("POST", "/api/second-factor/enable"): "_api_second_factor_enable",
        ("POST", "/api/second-factor/disable"): "_api_second_factor_disable",
        ("POST", "/api/second-factor/recovery"): "_api_second_factor_recovery",
        ("POST", "/api/second-factor/later"): "_api_second_factor_later",
        ("POST", "/api/logout"): "_api_logout",
        ("POST", "/api/password"): "_api_password",
        ("POST", "/api/email"): "_api_email",
        ("POST", "/api/email/confirm"): "_api_email_confirm",
        ("POST", "/api/admin/accounts"): "_api_admin_accounts",
        ("POST", "/api/reset-request"): "_api_reset_request",
        ("POST", "/api/reset-confirm"): "_api_reset_confirm",
        ("POST", "/api/verify"): "_api_verify",
        ("POST", "/api/terms"): "_api_terms",
        ("POST", "/api/sessions/rotate"): "_api_sessions_rotate",
        ("POST", "/api/ping"): "_api_ping",
        ("POST", "/api/telemetry"): "_api_telemetry",
        ("POST", "/api/telemetry-forward"): "_api_forward_now",
        ("POST", "/api/demo"): "_api_demo",
        ("POST", "/api/data/snapshots"): "_api_snapshot_create",
        ("POST", "/api/export-log"): "_api_export_log",
        ("POST", "/api/market/key"): "_api_market_key",
        ("POST", "/api/market/tickers"): "_api_market_add",
        ("PUT", "/api/data"): "_api_put_data",
        ("PUT", "/api/me"): "_api_rename",
        ("PUT", "/api/market/order"): "_api_market_order",
        ("PUT", "/api/telemetry-consent"): "_api_telemetry_consent_put",
        ("PUT", "/api/updates"): "_api_updates",
        ("GET", "/api/backups"): "_api_backups",
        ("PUT", "/api/backups"): "_api_backups",
        ("DELETE", "/api/account"): "_api_delete_account",
        ("DELETE", "/api/data"): "_api_delete_data",
        ("DELETE", "/api/market/key"): "_api_market_key_del",
        ("DELETE", "/api/market/tickers"): "_api_market_del",
    }
    # Rutas con el número de una versión o de una cuenta: el manejador lo recibe como
    # entero. Con más cifras no cabría en SQLite (D-145).
    PATTERN_ROUTES = (
        ("GET", re.compile(r"^/api/data/snapshots/(\d{1,18})/download$"), "_api_snapshot_download"),
        ("POST", re.compile(r"^/api/data/snapshots/(\d{1,18})/restore$"), "_api_snapshot_restore"),
        ("POST", re.compile(r"^/api/admin/accounts/(\d{1,18})/role$"), "_api_admin_role"),
        ("POST", re.compile(r"^/api/admin/accounts/(\d{1,18})/reset$"), "_api_admin_reset"),
        ("POST", re.compile(r"^/api/admin/accounts/(\d{1,18})/suspend$"), "_api_admin_suspend"),
        ("POST", re.compile(r"^/api/admin/accounts/(\d{1,18})/delete$"), "_api_admin_delete"),
        ("POST", re.compile(r"^/api/admin/accounts/(\d{1,18})/second-factor-off$"),
         "_api_admin_second_factor_off"),
    )

    def _dispatch(self, method):
        try:
            try:
                self._route(method)
            finally:
                self._end_turn()
        except ServerBusy:
            # Demasiadas contraseñas (D-95) o libros (S-70) a la vez: mejor un 503 claro
            # que dejar sin CPU o sin memoria al resto. Nada se ha escrito todavía.
            self._discard_body()
            self._extra = {"Retry-After": "5"}
            return self._send_json(503, {"error": "El servidor está ocupado. "
                                                  "Inténtalo de nuevo en unos segundos."})
        except twofactor.NotEnrolled:
            self._discard_body()
            return self._send_json(403, {
                "error": "Este servidor exige la verificación en dos pasos. Recarga la página "
                         "para activarla.", "code": "second_factor_required"})
        answer, self._answer = self._answer, None
        if answer:
            self._write_json(*answer)

    def _route(self, method):
        path = urlparse(self.path).path
        name = self.ROUTES.get((method, path))
        if name:
            return getattr(self, name)()
        for verb, pattern, name in self.PATTERN_ROUTES:
            m = pattern.match(path) if verb == method else None
            if m:
                return getattr(self, name)(int(m.group(1)))
        if method == "GET" and not path.startswith("/api/"):
            return self._serve_static(path)
        return self._send_json(404, {"error": "Ruta no encontrada."})

    def _api_health(self):
        try:
            low = shutil.disk_usage(os.path.dirname(os.path.abspath(DB_PATH))).free \
                < config.DISK_MIN_BYTES
        except OSError:
            low = False  # sin dato no se da por averiado
        down = low and config.VERIFY_EMAIL
        body = {"ok": not down, "disk": "low" if low else "ok",
                "version": VERSION, "build": SHELL,
                "demo": config.DEMO_ENABLED,
                "registration": config.REGISTRATION_ENABLED,
                "verify_email": config.VERIFY_EMAIL,
                "mail": mail.configured(),
                "terms": config.TERMS_VERSION if config.TERMS_REQUIRED else 0}
        if config.DESKTOP_DIR and os.environ.get("NEVERRED_NO_UPDATE") != "1":
            body["updates"] = not os.path.exists(_no_updates())
        if _own_copies():
            body["copies"] = True  # se eligen en la app (N-23)
        if BACKUP_DIR or _own_copies():
            # Para que lo vea el monitor (D-101). No es motivo para un 503: sin la
            # copia de hoy, el servicio sigue funcionando.
            body["backup"] = backup.state
        return self._send_json(503 if down else 200, body)

    def do_GET(self):  # noqa: N802 - firma de la stdlib
        return self._dispatch("GET")

    def do_HEAD(self):  # noqa: N802 - firma de la stdlib
        # HEAD = GET sin cuerpo, pero con las mismas cabeceras (incluido
        # Content-Length). _send_json y _serve_static respetan self._head.
        self._head = True
        try:
            self.do_GET()
        finally:
            self._head = False

    def do_POST(self):  # noqa: N802 - firma de la stdlib
        if self._foreign_write():
            return None
        return self._dispatch("POST")

    def do_PUT(self):  # noqa: N802 - firma de la stdlib
        if self._foreign_write():
            return None
        return self._dispatch("PUT")

    def do_DELETE(self):  # noqa: N802 - firma de la stdlib
        if self._foreign_write():
            return None
        return self._dispatch("DELETE")

    def end_headers(self):  # noqa: N802 - firma de la stdlib
        # Privacidad, en un solo punto para TODA respuesta (API, estáticos y
        # OPTIONS): la app es local y no debe fugarse nada por referer; los
        # permisos del navegador se cierran explícitamente.
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy",
                         "camera=(), microphone=(), geolocation=()")
        # Ninguna otra web puede incrustar nada de aquí, ni una imagen (S-60).
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        # HSTS solo si se llega por HTTPS: en HTTP local fijaría https:// en el
        # navegador y rompería el acceso. Sin includeSubDomains/preload para
        # no imponer política a dominios ajenos al despliegue.
        if self._is_https():
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def do_OPTIONS(self):  # noqa: N802 - firma de la stdlib
        self._discard_body()  # el de la petición: aquí nadie lo lee (S-52)
        # 204 no lleva cuerpo ni Content-Length (RFC 9110 §8.6).
        self.send_response(204)
        self._cors_headers()
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()


class Server(ThreadingHTTPServer):
    # Cada conexión tiene su hilo; daemon para que un cliente lento no impida
    # cerrar el proceso (los plazos de _TimedSocket acaban cortándolo).
    daemon_threads = True
    # Backlog por defecto de TCPServer (5) se queda corto en una ráfaga real
    # (p. ej. pestañas arrancando a la vez o reintentos simultáneos): los
    # connects que no cabían en la cola morían con «Connection refused»
    # sin razón visible y sin registro en el servidor.
    request_queue_size = 128
    # En Windows, esta opción de la stdlib deja escuchar en un puerto que ya usa
    # otro programa, y las conexiones van a cualquiera de los dos (U-47).
    allow_reuse_address = os.name == "posix"
    # Tope de hilos: muy por encima de un uso normal (un navegador abre unas
    # seis conexiones), evita que una inundación agote la memoria (S-34).
    MAX_CONNECTIONS = 256
    # Un mismo cliente ocupa como mucho la mitad (S-55). Es alto a propósito: en
    # una oficina o tras la pasarela de Docker, muchas personas comparten IP.
    MAX_PER_CLIENT = 128
    TLS_HANDSHAKE_TIMEOUT = 10
    tls = None  # SSLContext si el servidor termina TLS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._slots = threading.BoundedSemaphore(self.MAX_CONNECTIONS)
        # cliente -> conexiones (o peticiones, tras un proxy) y, aparte, bytes de libros
        self._clients = {}
        self._clients_lock = threading.Lock()

    def server_bind(self):
        # El de HTTPServer busca en la red cómo se llama la dirección, que aquí no se usa. Con
        # algunos Python, macOS lo toma por un acceso a la red local: pregunta si se permite y
        # el arranque se queda esperando (D-161).
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def enter(self, client, n=1, limit=None):
        """Suma `n` a lo que tiene en curso `client`. False si pasaría de `limit`."""
        with self._clients_lock:
            total = self._clients.get(client, 0) + n
            if limit is not None and total > limit:
                return False
            self._clients[client] = total
            return True

    def leave(self, client, n=1):
        with self._clients_lock:
            self._clients[client] -= n
            if not self._clients[client]:
                del self._clients[client]

    def process_request(self, request, client_address):
        client = client_key(client_address[0])
        room = self._slots.acquire(blocking=False)
        # Tras un proxy, su dirección es la de todos: ahí cuenta Handler._crowd_error.
        if room and not self.enter(client, limit=(
                None if os.environ.get("NEVERRED_TRUST_PROXY") == "1" else self.MAX_PER_CLIENT)):
            self._slots.release()
            room = False
        if not room:
            if self.tls is None:
                try:
                    request.setblocking(False)  # este es el hilo que acepta
                    request.sendall(b"HTTP/1.1 503 Service Unavailable\r\n"
                                    b"Retry-After: 5\r\nContent-Length: 0\r\n"
                                    b"Connection: close\r\n\r\n")
                except OSError:
                    pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.leave(client)
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            if self.tls is not None:
                # La negociación va en el hilo de la conexión y con plazo: en
                # el socket que acepta, un cliente mudo paraba a todos (S-23).
                try:
                    request.settimeout(self.TLS_HANDSHAKE_TIMEOUT)
                    request = self.tls.wrap_socket(request, server_side=True)
                except (OSError, ValueError):
                    self.shutdown_request(request)
                    return
            super().process_request_thread(request, client_address)
        finally:
            self.leave(client_key(client_address[0]))
            self._slots.release()


def tls_files():
    """(cert, clave), o (None, None) si no se pide TLS. Una configuración a
    medias detiene el arranque: seguir en HTTP mandaría las contraseñas en
    claro a quien cree tener HTTPS (S-27)."""
    cert = os.environ.get("NEVERRED_TLS_CERT") or None
    key = os.environ.get("NEVERRED_TLS_KEY") or None
    if not cert and not key:
        return None, None
    for name, path in (("NEVERRED_TLS_CERT", cert), ("NEVERRED_TLS_KEY", key)):
        if not path:
            raise SystemExit("[neverred] TLS a medias: falta %s." % name)
        if not os.path.isfile(path):
            raise SystemExit("[neverred] TLS: no existe el fichero de %s." % name)
    return cert, key


def listen(host, port):
    """Servidor en el puerto pedido o, si no se pide ninguno, en el 8000. En la app de
    escritorio, si lo tiene otro programa, en el siguiente libre (U-47)."""
    ports = [8000 if port is None else port]
    if port is None and config.DESKTOP_DIR:
        ports = range(8000, 8010)
    for p in ports:
        try:
            return Server((host, p), Handler)
        except OSError as e:
            error = e
    raise error


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Servidor de NeverRed (API + SQLite).")
    env_port = os.environ.get("PORT")
    parser.add_argument("--port", type=int, default=int(env_port) if env_port else None)
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    args = parser.parse_args()
    # En la app de escritorio la salida va a server.log. Línea a línea: si no, los avisos
    # y el enlace que enseña NEVERRED_DEBUG (U-38) se perdían en memoria al cerrarla.
    if sys.stdout is not None:
        sys.stdout.reconfigure(line_buffering=True)
    # Los datos contables son sensibles: todo lo que cree este proceso
    # (BD, -wal, logs) nace solo-legible por el dueño.
    os.umask(0o077)
    cert, key = tls_files()
    tls = None
    if cert:
        global COOKIE_SECURE
        COOKIE_SECURE = True
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        try:
            tls.load_cert_chain(cert, key)
        except (OSError, ValueError) as e:
            raise SystemExit("[neverred] TLS: certificado o clave no válidos (%s)." % e)
    config.check_public_setup()
    secretbox.check(config.SECOND_FACTOR_REQUIRED)
    init_db()
    twofactor.check_start()
    accounts.name_admin()
    for p in (DB_PATH, DB_PATH + "-wal", DB_PATH + "-shm", DB_PATH + "-journal"):
        try:
            if os.path.isfile(p):
                os.chmod(p, 0o600)
        except OSError:
            pass
    setup_logging()
    try:
        if os.environ.get("NEVERRED_LOG_FILE") and os.path.isfile(
                os.environ["NEVERRED_LOG_FILE"]):
            os.chmod(os.environ["NEVERRED_LOG_FILE"], 0o600)
    except OSError:
        pass
    srv = listen(args.host, args.port)
    srv.tls = tls
    scheme = "https" if tls else "http"
    port = srv.server_port
    if config.DESKTOP_DIR:
        with open(os.path.join(config.DESKTOP_DIR, "server.port"), "w") as f:
            f.write(str(port))
    print("NeverRed en {}://{}:{}  (BD: {})".format(scheme, args.host, port, DB_PATH))
    if not os.environ.get("NEVERRED_APP_URL"):
        mail.APP_URL = "%s://127.0.0.1:%d" % (scheme, port)
    if QUIT_WHEN_IDLE:
        threading.Thread(target=idle_sweep, args=(srv,), daemon=True).start()
        print("[neverred] Autoapagado activo: sin pestañas durante %ds." % IDLE_TIMEOUT)
    if BACKUP_DIR:
        threading.Thread(target=backup.backup_loop, args=(DB_PATH, BACKUP_DIR),
                         daemon=True).start()
        print("[neverred] Copias automáticas diarias activas (se conservan 14).")
    elif config.DESKTOP_DIR:
        threading.Thread(target=backup.backup_loop, daemon=True, args=(
            DB_PATH, lambda: backup.desktop_dest(config.DESKTOP_DIR))).start()
    # Demos y cuentas sin confirmar caducan (S-44, S-48); la primera pasada
    # borra también la demo compartida de versiones anteriores.
    threading.Thread(target=accounts.sweep_loop, daemon=True).start()
    if TELEMETRY_SINK:
        threading.Thread(target=forward_loop, daemon=True).start()
        print("[neverred] Forward de telemetría activo hacia %s." % TELEMETRY_SINK)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nApagando NeverRed.")


if __name__ == "__main__":
    main()
