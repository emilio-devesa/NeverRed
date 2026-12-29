#!/usr/bin/env python3
"""NeverRed — relay de telemetría independiente (punto de entrada del funnel).

Recibe SOLO `POST /api/telemetry-ingest` y `POST /api/telemetry-enroll` y
los reenvía tal cual al monitor local (`telemetry_sink.py`), conservando
la Authorization para que el monitor valide bearer o firma Ed25519.
Nada más se expone: el dashboard y `/api/sink-identity` (aprobar/vetar)
quedan en el monitor, que solo escucha en loopback.

Es el único relay desde la 2.17.0, que quitó el de la app (S-54). Contrato de
entrada: cuerpo ≤ 1 MB, JSON válido, rate-limit por IP (falla cerrado),
respuesta passthrough y una petición por conexión.

Uso:
    python3 backend/telemetry_relay.py --host 127.0.0.1 --port 8082
    #  --sink http://127.0.0.1:8140  (por defecto; entradas de config/ docs)

Rate-limit: NEVERRED_RELAY_RATE_MAX (defecto 60) intentos por
NEVERRED_RELAY_RATE_WINDOW (defecto 600 s) por IP cliente (X-Forwarded-For
del funnel, con la IP directa como reserva).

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
import ipaddress
import json
import os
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

_rate = {}          # ip -> [intentos, fin_ventana_ts]
_rate_lock = threading.Lock()
_rate_ops = 0


def _prune(now):
    global _rate_ops
    if len(_rate) < 128:
        return
    for k in [k for k, v in _rate.items() if v[1] <= now]:
        _rate.pop(k, None)


def rate_limited(ip):
    """Ventana deslizante por IP; tabla llena = fallo cerrado."""
    global _rate_ops
    now = int(time.time())
    with _rate_lock:
        _rate_ops += 1
        if _rate_ops >= 256:
            _rate_ops = 0
            _prune(now)
        count, reset = _rate.get(ip, (0, now + RATE_WINDOW))
        if now > reset:
            count, reset = 0, now + RATE_WINDOW
        if ip not in _rate and len(_rate) >= RATE_MAX_KEYS:
            return True
        count += 1
        _rate[ip] = [count, reset]
        return count > RATE_MAX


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


class RelayHandler(BaseHTTPRequestHandler):
    timeout = 15  # corta a quien abre la conexión y no termina de enviar (S-30)
    protocol_version = "HTTP/1.1"
    server_version = "NeverRedRelay"
    sys_version = ""  # sin «Python/x.y» en Server (B-12)

    def version_string(self):
        return (self.server_version or "").strip()  # sin espacio colgante

    # ---------- infra ----------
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
        if route is None:
            # Nada más sale por el funnel: el monitor queda interno.
            self.log(404, path, "ruta no retransmitida")
            return self._send(404, b'{"error": "Ruta no encontrada."}')
        if rate_limited(client_ip(self)):
            self.log(429, path, "rate-limit")
            return self._send(429,
                              b'{"error": "Demasiados intentos. Espera unos minutos."}')
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > RATE_MAX_BODY:
            return self._send(400, b'{"error": "Cuerpo invalido."}')
        try:
            raw = self.rfile.read(length)
        except Exception:
            return self._send(400, b'{"error": "Cuerpo invalido."}')
        try:
            json.loads(raw.decode("utf-8"))
        except Exception:
            return self._send(400, b'{"error": "Cuerpo JSON invalido."}')
        country = _geoip.country(client_ip(self)) if route == "ingest" else None
        code, resp = _fwd.relay_ingest(raw, self.headers.get("Authorization") or "",
                                       self.server.sink_local, route, country=country)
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

    def __init__(self, addr, handler, sink_local):
        super().__init__(addr, handler)
        self.sink_local = sink_local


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
    print("[relay] telemetria: %s -> %s (rate %s/%ss por IP)"
          % ("http://%s:%s" % (args.host, args.port), args.sink.rstrip("/"),
             RATE_MAX, RATE_WINDOW), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
