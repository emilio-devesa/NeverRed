#!/usr/bin/env python3
"""NeverRed — relay de telemetría independiente (punto de entrada del funnel).

Recibe SOLO `POST /api/telemetry-ingest` y `POST /api/telemetry-enroll` y
los reenvía tal cual al monitor local (`telemetry_sink.py`), conservando
la Authorization para que el monitor valide bearer o firma Ed25519.
Nada más se expone: el dashboard y `/api/sink-identity` (aprobar/vetar)
quedan en el monitor, que solo escucha en loopback.

Es el único relay desde la 2.17.0, que quitó el de la app (S-54). Contrato de
entrada: cuerpo ≤ 1 MB (4 KB en un alta), JSON válido, respuesta passthrough y
una petición por conexión, que tiene 15 s para llegar entera.

Uso:
    python3 backend/telemetry_relay.py --host 127.0.0.1 --port 8082
    #  --sink http://127.0.0.1:8140  (por defecto; entradas de config/ docs)

Topes (S-73): cada red puede mandar NEVERRED_RELAY_RATE_MAX peticiones (defecto
60) cada NEVERRED_RELAY_RATE_WINDOW segundos (defecto 600), 8 a la vez y 20
altas nuevas al día; entre todas, 128 a la vez, que pasan al monitor de 4 en 4.
La red es la dirección, si es IPv4, o su /48, si es IPv6; sale del
X-Forwarded-For del funnel, con la IP directa como reserva, y solo se recuerda
en memoria. Quien se pasa recibe 429 o 503, y la app lo reintenta sin perder nada.

País aproximado (2.15.0): con un CSV de rangos «inicio,fin,país» (el formato
de «IP to Country Lite» de DB-IP), el relay deduce el país de la IP de cada
envío y solo pasa al monitor su código. La IP no se guarda ni se registra:
tampoco en el log. Sin el fichero, o con una IP que no está en él, el envío
sigue igual, sin país. El fichero es `ip-country.csv`, junto a este módulo, que
baja y renueva `monitor_update.py`; NEVERRED_RELAY_GEOIP apunta a otro.
Una dirección privada (la red de casa, Tailscale) no es de ningún país: con
NEVERRED_RELAY_LOCAL_COUNTRY=ES, cuenta como de España (D-144).
"""
import argparse
import bisect
import csv
import io
import ipaddress
import json
import os
import socket
import socketserver
import threading
import time
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import telemetry_common as _tc  # noqa: E402
import telemetry_forward as _fwd  # noqa: E402

RATE_MAX = int(os.environ.get("NEVERRED_RELAY_RATE_MAX", "60"))
RATE_WINDOW = int(os.environ.get("NEVERRED_RELAY_RATE_WINDOW", "600"))
RATE_MAX_KEYS = int(os.environ.get("NEVERRED_RELAY_RATE_KEYS", "10000"))
RATE_MAX_BODY = 1_000_000
# Prefijo del funnel (p. ej. "/telemetry" si se sirve bajo ese camino del
# proxy de Tailscale): se elimina del camino antes de enrutar.
PREFIX = os.environ.get("NEVERRED_RELAY_PREFIX", "").rstrip("/")

_HERE = os.path.dirname(os.path.abspath(__file__))
GEOIP_PATH = (os.environ.get("NEVERRED_RELAY_GEOIP")
              or os.path.join(_HERE, "ip-country.csv"))
LOCAL_COUNTRY = os.environ.get("NEVERRED_RELAY_LOCAL_COUNTRY", "").strip().upper()
STATE_FILE = "relay-state.json"  # lo que sabe de países, para el panel del monitor
GEOIP_RECHECK = 300  # s entre comprobaciones de si el CSV ha cambiado

# Topes que no dependen de cuánto se use NeverRed: las peticiones de verdad duran
# décimas de segundo. Cada una abre un archivo, y macOS da 256 a cada proceso.
MAX_CONNECTIONS = 128
MAX_PER_NETWORK = 8
# Las que atiende el monitor a la vez. Solo guarda 5 en espera, y comprobar una
# firma le cuesta una docena de archivos: en una ráfaga cortaba la mitad.
MONITOR_AT_ONCE = 4
# Altas nuevas por red: sin tope, una sola llenaba la lista que se acepta a mano.
ENROLL_MAX = 20
ENROLL_WINDOW = 86400
ENROLL_MAX_BODY = 4096

_rate = {}     # red -> [fin de la ventana, peticiones]
_enrolls = {}  # red -> [fin de la ventana, instalaciones que han pedido el alta]
_rate_lock = threading.Lock()


def network_of(ip):
    """A quién se cuenta una dirección: ella misma, si es IPv4, o su red /48, si es
    IPv6. Una línea recibe como mucho una /48 entera: contando cada dirección, o
    cada /64, tendría intentos sin fin."""
    try:
        addr = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return ""  # lo que no es una dirección cuenta junto
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if addr.version == 4:
        return str(addr)
    return str(ipaddress.ip_network((addr, 48), strict=False))


def _window(table, network, seconds, start):
    """Lo anotado para esa red en su ventana, que empieza en `start`. Con la tabla
    llena se olvida la red más antigua: rechazar a las nuevas dejaba fuera a
    todo el mundo. Debe llamarse con _rate_lock tomado."""
    now = time.monotonic()
    while table:  # en orden de llegada: la primera es la que antes caduca
        oldest = next(iter(table))
        if table[oldest][0] > now and (network in table or len(table) < RATE_MAX_KEYS):
            break
        del table[oldest]
    return table.setdefault(network, [now + seconds, start])


def rate_limited(network):
    """Anota una petición y dice cuántas lleva esa red por encima de su límite."""
    with _rate_lock:
        row = _window(_rate, network, RATE_WINDOW, 0)
        row[1] += 1
        return max(0, row[1] - RATE_MAX)


def enroll_limited(network, install_id):
    """True si esa red ya ha pedido hoy el alta de otras ENROLL_MAX instalaciones.
    Repetir la misma no cuenta: la app lo hace cada minuto hasta que la aceptan."""
    with _rate_lock:
        seen = _window(_enrolls, network, ENROLL_WINDOW, set())[1]
        if install_id not in seen and len(seen) >= ENROLL_MAX:
            return True
        seen.add(install_id)
        return False


def client_ip(args):
    """IP de origen para el rate-limit.

    Solo se acepta X-Forwarded-For si el cliente directo es loopback: el
    funnel de Tailscale entra como 127.0.0.1. Si algo más hablara con el
    relay, un XFF arbitrario permitiría evadir el límite; en ese caso se
    usa la IP remota real.
    """
    remote = args.client_address[0]
    if not _tc.is_loopback_addr(remote):
        return remote
    xff = (args.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return xff or remote


class GeoIP:
    """Rangos de IP → código de país, en memoria y sin dependencias.

    Las IPv6 se guardan por sus 64 bits altos (de sobra para un país): así
    todo cabe en arrays compactos. El fichero se vuelve a leer si cambia; si
    no se puede leer, se sigue con lo que hubiera (o sin país). `local` es el
    país de las direcciones privadas y `on_load`, a quién avisar al leerla.
    """

    def __init__(self, path, local="", on_load=None):
        self.path = path
        self.local = local if _tc.COUNTRY_RE.match(local) else ""
        self.on_load = on_load
        self._lock = threading.Lock()
        self._mtime = None
        self._checked = 0.0
        self._tables = {4: (array("Q"), array("Q"), array("H")),
                        6: (array("Q"), array("Q"), array("H"))}
        self._codes = []

    @staticmethod
    def _key(ip):
        return int(ip) if ip.version == 4 else int(ip) >> 64

    def load(self):
        tables = {4: [], 6: []}
        codes, index = [], {}
        with open(self.path, newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) < 3:
                    continue
                cc = row[2].strip().upper()
                if not _tc.COUNTRY_RE.match(cc):
                    continue
                try:
                    lo = ipaddress.ip_address(row[0].strip())
                    hi = ipaddress.ip_address(row[1].strip())
                except ValueError:
                    continue
                if lo.version != hi.version or hi < lo:
                    continue
                if cc not in index:
                    index[cc] = len(codes)
                    codes.append(cc)
                tables[lo.version].append((self._key(lo), self._key(hi), index[cc]))
        built = {}
        for v, rows in tables.items():
            rows.sort()
            built[v] = (array("Q", (r[0] for r in rows)), array("Q", (r[1] for r in rows)),
                        array("H", (r[2] for r in rows)))
        self._tables, self._codes = built, codes
        return self.ranges()

    def ranges(self):
        return sum(len(t[0]) for t in self._tables.values())

    def status(self):
        """Qué tabla está usando: rangos (0 si no hay) y fecha del fichero."""
        n = self.ranges()
        return {"ranges": n, "date": int(self._mtime) if n else None,
                "local": self.local or None}

    def _refresh(self):
        now = time.monotonic()
        if self._mtime is not None and now - self._checked < GEOIP_RECHECK:
            return
        self._checked = now
        try:
            mtime = os.stat(self.path).st_mtime
        except OSError:
            return
        if mtime != self._mtime:
            try:
                self.load()
            except (OSError, UnicodeDecodeError, csv.Error):
                self._mtime = mtime  # no reintentar en cada envío
                return
            self._mtime = mtime
            if self.on_load:
                self.on_load()

    def country(self, addr):
        """Código del país de `addr`, o None si no se sabe."""
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return None
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            return self.local or None
        if not self.path:
            return None
        with self._lock:
            self._refresh()
            starts, ends, ccs = self._tables[ip.version]
            key = self._key(ip)
            i = bisect.bisect_right(starts, key) - 1
            if i < 0 or key > ends[i]:
                return None
            return self._codes[ccs[i]]


_geoip = GeoIP(GEOIP_PATH, LOCAL_COUNTRY)


def write_state(folder=_HERE):
    """Deja junto al módulo la tabla que se está usando. El monitor no puede
    saberlo de otra forma: es otro proceso, y `/health` sale por el funnel."""
    path = os.path.join(folder, STATE_FILE)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(_geoip.status(), f, sort_keys=True)
        os.replace(path + ".tmp", path)
    except OSError:
        pass  # el panel dirá que no lo sabe; los envíos siguen igual


class _Deadline(io.RawIOBase):
    """Lo que llega por una conexión, con un plazo para todo. El de la stdlib vale
    para cada lectura: quien mandaba un byte de vez en cuando no acababa nunca."""

    def __init__(self, sock, seconds):
        self._sock = sock
        self._until = time.monotonic() + seconds

    def readable(self):
        return True

    def readinto(self, buf):
        wait = self._until - time.monotonic()
        if wait <= 0:
            raise socket.timeout("la petición tarda demasiado en llegar")
        self._sock.settimeout(wait)
        return self._sock.recv_into(buf)


class RelayHandler(BaseHTTPRequestHandler):
    # Segundos para que llegue la petición entera (S-30, S-73): los mismos que
    # espera la app la respuesta, así que después ya no hay nadie esperando.
    timeout = 15
    protocol_version = "HTTP/1.1"
    server_version = "NeverRedRelay"
    sys_version = ""  # sin «Python/x.y» en Server (B-12)

    def version_string(self):
        return (self.server_version or "").strip()  # sin espacio colgante

    # ---------- infra ----------
    def setup(self):
        super().setup()
        self.rfile = io.BufferedReader(_Deadline(self.connection, self.timeout))

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass  # quien envía ha cortado: la traza de la stdlib llenaba el registro

    def _cors(self):
        # Paridad con la app: solo Origin null (modo archivo local de las
        # pestañas de otros equipos); dominios web no obtienen cabeceras.
        if (self.headers.get("Origin") or "") == "null":
            self.send_header("Access-Control-Allow-Origin", "null")
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers",
                             "Content-Type, Authorization")

    def _send(self, code, resp, headers=()):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(resp)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers:
            self.send_header(k, v)
        # Una petición por conexión: lo que quede sin leer, como el cuerpo de un
        # GET, pasaría por otra petición (S-68). Cada app manda un lote de vez en
        # cuando, así que no se pierde nada por no reutilizarla.
        self.close_connection = True
        self.send_header("Connection", "close")
        self._cors()
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, fmt, *args):  # silencio: logs vía_Threaded stdout
        pass

    def log(self, code, path, why=""):
        # Sin la IP (2.15.0): la telemetría promete no guardarla.
        ts = time.strftime("%H:%M:%S")
        print("[%s] %s %s %s" % (ts, code, path, why), flush=True)

    def _is_health(self, path):
        return path in ("/", "/health")

    def _route(self, path):
        """('health'|'ingest'|'enroll'|None) con el prefijo del funnel eliminado."""
        p = path
        if PREFIX and (p == PREFIX or p.startswith(PREFIX + "/")):
            p = p[len(PREFIX):] or "/"
        if self._is_health(p):
            return "health"
        if p in ("/api/telemetry-ingest", "/api/telemetry-enroll"):
            return "ingest" if p.endswith("ingest") else "enroll"
        return None

    def do_GET(self):
        if self._route(urlparse(self.path).path) == "health":
            return self._send(200, b'{"ok": true, "service": "telemetry-relay"}')
        return self._send(404, b'{"error": "Ruta no encontrada."}')

    def do_POST(self):
        path = urlparse(self.path).path
        route = self._route(path)
        if route == "health":
            return self._send(405, b'{"error": "Metodo no permitido."}')
        ip = client_ip(self)
        network = network_of(ip)
        over = rate_limited(network)
        if over:
            if over == 1:  # una línea por red y ventana: si no, el registro no para
                self.log(429, "-", "una red ha pasado de %d peticiones" % RATE_MAX)
            return self._send(429,
                              b'{"error": "Demasiados intentos. Espera unos minutos."}')
        if route is None:
            # Nada más sale por el funnel: el monitor queda interno. La ruta no se
            # anota: la escribe quien envía y puede medir 64 KB.
            self.log(404, "-", "ruta no retransmitida")
            return self._send(404, b'{"error": "Ruta no encontrada."}')
        if not self.server.enter(network):
            return self._send(503, b'{"error": "Demasiadas peticiones a la vez desde tu red."}',
                              (("Retry-After", "30"),))
        try:
            return self._relay(path, route, ip, network)
        finally:
            self.server.leave(network)

    def _relay(self, path, route, ip, network):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > (ENROLL_MAX_BODY if route == "enroll" else RATE_MAX_BODY):
            return self._send(400, b'{"error": "Cuerpo invalido."}')
        try:
            raw = self.rfile.read(length)
        except socket.timeout:
            raw = b""
        if len(raw) < length:
            # No está mal, sino a medias: con un 400, la app descartaría el lote.
            return self._send(408, b'{"error": "El envio no ha llegado entero."}')
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._send(400, b'{"error": "Cuerpo JSON invalido."}')
        if (route == "enroll" and _tc.validate_enroll(body) is None
                and enroll_limited(network, body["install_id"])):
            self.log(429, path, "demasiadas altas desde una red")
            return self._send(429, b'{"error": "Demasiadas altas nuevas desde tu red."}')
        del body  # leído, un lote ocupa muchas veces lo que su texto
        country = _geoip.country(ip) if route == "ingest" else None
        code, resp = self.server.forward(raw, self.headers.get("Authorization") or "",
                                         route, country)
        if code is None or code == 502:
            self.log(502, path, "monitor no disponible; se reintentara")
            return self._send(502,
                              b'{"error": "Receptor no disponible; se reintentara."}')
        self.log(code, path)
        self._send(code, resp)


def _method_not_allowed(self):
    return self._send(405, b'{"error": "Metodo no permitido."}')


for _m in ("do_PUT", "do_DELETE", "do_PATCH", "do_HEAD", "do_OPTIONS"):
    setattr(RelayHandler, _m, _method_not_allowed)


class RelayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128  # con las 5 de la stdlib, una ráfaga recibía cortes

    def __init__(self, addr, handler, sink_local):
        super().__init__(addr, handler)
        self.sink_local = sink_local
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._turns = threading.BoundedSemaphore(MONITOR_AT_ONCE)
        self._busy = {}  # red -> peticiones en curso
        self._busy_lock = threading.Lock()

    def server_bind(self):  # sin buscar cómo se llama la dirección, como el monitor (D-161)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def enter(self, network):
        """False si esa red ya tiene en curso todas las que puede (S-73)."""
        with self._busy_lock:
            if self._busy.get(network, 0) >= MAX_PER_NETWORK:
                return False
            self._busy[network] = self._busy.get(network, 0) + 1
            return True

    def leave(self, network):
        with self._busy_lock:
            self._busy[network] -= 1
            if not self._busy[network]:
                del self._busy[network]

    def forward(self, raw, auth, route, country):
        """La respuesta del monitor, o None si no contesta. Espera su turno."""
        if not self._turns.acquire(timeout=RelayHandler.timeout):
            return None, b""
        try:
            return _fwd.relay_ingest(raw, auth, self.sink_local, route, country=country)
        finally:
            self._turns.release()

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            try:
                request.setblocking(False)  # este es el hilo que acepta
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nRetry-After: 30\r\n"
                                b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8082)
    ap.add_argument("--sink", default="http://127.0.0.1:8140",
                    help="URL del monitor local (telemetry_sink.py)")
    args = ap.parse_args()
    srv = RelayServer((args.host, args.port), RelayHandler,
                      args.sink.rstrip("/"))
    if LOCAL_COUNTRY and not _geoip.local:
        print("[relay] NEVERRED_RELAY_LOCAL_COUNTRY no es un codigo de dos letras (ES)",
              flush=True)
    with _geoip._lock:
        _geoip._refresh()
    write_state()
    _geoip.on_load = write_state
    print("[relay] pais aproximado: %d rangos; red privada: %s"
          % (_geoip.ranges(), _geoip.local or "sin pais"), flush=True)
    print("[relay] telemetria: %s -> %s (rate %s/%ss por red)"
          % ("http://%s:%s" % (args.host, args.port), args.sink.rstrip("/"),
             RATE_MAX, RATE_WINDOW), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
