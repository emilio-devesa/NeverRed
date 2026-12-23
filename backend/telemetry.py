"""Telemetría de la app: store, forward y relay.

El catálogo y los validadores viven en telemetry_common (contrato con el
Monitor); la infraestructura de envío en telemetry_forward. Aquí quedan las
funciones que conectan esa infraestructura con la BD de esta instalación.
"""
import json
import os
import platform as _platform
import secrets
import sys
import time

import telemetry_common as _tc
import telemetry_forward as _fwd
from config import DB_PATH, VERSION
from demo import is_demo_email
from schema import db

TELEMETRY_DAYS = _tc.TELEMETRY_DAYS
_validate_telemetry = _tc.validate_telemetry

# Destino del forward: entorno primero, telemetry.conf junto a la BD después.
# Sin ninguno: modo local puro, nada sale de este servidor.
_CONF_PATH = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "telemetry.conf")
TELEMETRY_SINK, TELEMETRY_TOKEN = _tc.resolve_sink(os.environ, _CONF_PATH)
FORWARD_EVERY = int(os.environ.get("NEVERRED_FORWARD_EVERY", "900"))
FORWARD_MAX_DELAY = 3600
SINK_LOCAL = os.environ.get("NEVERRED_SINK_LOCAL", "http://127.0.0.1:8140").rstrip("/")
# Plataforma de ESTA instalación (solo SO, nada identificable).
TELEMETRY_PLATFORM = {"darwin": "macOS", "linux": "Linux",
                      "win32": "Windows"}.get(sys.platform, sys.platform)


# ---------------- Eventos que solo pone el servidor (2.13.0) ----------------
# El modo, el sistema, el tamaño del libro y las cuentas activas los conoce el
# servidor, no el navegador: se añaden al primer `app_opened` del día y el
# navegador no puede enviarlos.
SERVER_EVENTS = frozenset(
    e for e in _tc.TELEMETRY_EVENTS_2_13
    if e.startswith(("modo_", "so_", "libro_")) or e == "cuenta_activa_dia")
_MACOS = {"11", "12", "13", "14", "15", "26", "27"}


def install_mode(env=None, markers=("/.dockerenv", "/run/.containerenv")):
    """Modo de esta instalación: el escritorio lo marca su lanzador
    (autoapagado); un contenedor, el fichero que dejan Docker o Podman; si no,
    servidor."""
    env = os.environ if env is None else env
    if env.get("NEVERRED_QUIT_WHEN_IDLE") == "1":
        return "modo_escritorio"
    if any(os.path.exists(m) for m in markers):
        return "modo_docker"
    return "modo_servidor"


def os_event(plat=None, mac_ver=None, win_build=None):
    """Versión principal del sistema como evento del catálogo, o None.
    Solo la principal (15, 11…): nada de compilaciones ni de distribuciones."""
    plat = sys.platform if plat is None else plat
    if plat == "darwin":
        major = (mac_ver if mac_ver is not None else _platform.mac_ver()[0]).split(".")[0]
        return "so_macos_" + major if major in _MACOS else "so_macos_otra"
    if plat == "win32":
        if win_build is None:
            try:
                win_build = sys.getwindowsversion().build
            except AttributeError:
                return "so_windows_otra"
        # Windows 11 sigue diciendo «10»: se distingue por la compilación.
        if win_build >= 22000:
            return "so_windows_11"
        return "so_windows_10" if win_build >= 10240 else "so_windows_otra"
    if plat.startswith("linux"):
        return "so_linux"
    return None


def book_event(data_json):
    """Tramo de asientos del libro (hasta 100, hasta 1000, más), o None si no
    se puede leer. Solo el tramo: ni el número exacto ni nada del contenido."""
    try:
        n = len(json.loads(data_json).get("entries") or [])
    except (TypeError, ValueError, AttributeError):
        return None
    return "libro_hasta_100" if n <= 100 else "libro_hasta_1000" if n <= 1000 else "libro_mas_1000"


def _language_seen_today(con, day_start, user_id):
    """¿Ya se guardó hoy algún `idioma_*` de esta cuenta? (uno al día, 2.15.0)."""
    return con.execute("SELECT 1 FROM telemetry_events WHERE event LIKE 'idioma\\_%'"
                       " ESCAPE '\\' AND ts >= ? AND user_id = ? LIMIT 1",
                       (day_start, user_id)).fetchone() is not None


def _seen_today(con, event, day_start, user_id=None):
    sql = "SELECT 1 FROM telemetry_events WHERE event = ? AND ts >= ?"
    args = [event, day_start]
    if user_id is not None:
        sql += " AND user_id = ?"
        args.append(user_id)
    return con.execute(sql + " LIMIT 1", args).fetchone() is not None


def enrich_events(con, user, events, now=None, mode=None, system=None):
    """Lista final de eventos que se guardan para este lote del navegador.

    - Los hitos (`hito_*`) cuentan solo la primera vez de cada cuenta.
    - `pwa_instalada`, como mucho una vez al día por instalación, y nunca en
      el modo escritorio (su ventana también se ve como aplicación instalada).
    - `idioma_*` (2.15.0), como mucho uno al día por cuenta: el primero.
    - Con el primer `app_opened` del día: el modo y el sistema (una vez al día
      por instalación; el sistema, no en Docker) y, si no es la demo, la cuenta
      activa y el tramo del libro (una vez al día por cuenta).
    """
    now = int(time.time()) if now is None else now
    day_start = now - now % 86400
    mode = install_mode() if mode is None else mode
    out = []
    for e in events:
        name = e["event"]
        if name.startswith("hito_"):
            cur = con.execute("INSERT OR IGNORE INTO telemetry_milestones (user_id, event,"
                              " ts) VALUES (?,?,?)", (user["id"], name, now))
            if cur.rowcount == 0:
                continue
        elif name == "pwa_instalada":
            if mode == "modo_escritorio" or _seen_today(con, name, day_start) or \
                    any(x["event"] == name for x in out):
                continue
        elif name in _tc.TELEMETRY_EVENTS_2_15:
            if _language_seen_today(con, day_start, user["id"]) or \
                    any(x["event"] in _tc.TELEMETRY_EVENTS_2_15 for x in out):
                continue
        out.append(e)
    if not any(e["event"] == "app_opened" for e in events):
        return out
    daily = [(mode, None)]
    if mode != "modo_docker":
        sys_event = os_event() if system is None else system
        if sys_event:
            daily.append((sys_event, None))
    if not is_demo_email(user["email"]):
        daily.append(("cuenta_activa_dia", user["id"]))
        row = con.execute("SELECT data FROM user_data WHERE user_id = ?",
                          (user["id"],)).fetchone()
        book = book_event(row[0]) if row else None
        if book:
            daily.append((book, user["id"]))
    for name, uid in daily:
        if not _seen_today(con, name, day_start, uid):
            out.append({"event": name, "props": {}})
    return out


def get_install_id():
    """ID seudónimo de esta instalación (contar betas + idempotencia).
    Se genera una vez junto a la BD; no identifica a ninguna persona."""
    path = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "install.id")
    try:
        with open(path) as f:
            iid = f.read().strip()
        if iid:
            return iid
    except OSError:
        pass
    iid = secrets.token_hex(16)
    try:
        with open(path, "w") as f:
            f.write(iid)
        os.chmod(path, 0o600)
    except OSError:
        pass
    return iid


def _forward_cfg():
    """Config del forward con los valores efectivos de esta instalación."""
    return _fwd.ForwardConfig(sink=TELEMETRY_SINK, token=TELEMETRY_TOKEN,
                              platform=TELEMETRY_PLATFORM, every=FORWARD_EVERY,
                              max_delay=FORWARD_MAX_DELAY, sink_local=SINK_LOCAL)


def backoff_delay(fails):
    return _fwd.backoff_delay(fails, FORWARD_MAX_DELAY)


def forward_state():
    con = db()
    try:
        return _fwd.forward_state(con)
    finally:
        con.close()


def _key_dir():
    """Directorio de la clave de emparejamiento (junto a la BD)."""
    return os.path.dirname(os.path.abspath(DB_PATH))


def forward_once(force=False):
    """Intenta un envío al receptor. Devuelve dict de estado (siempre)."""
    con = db()
    try:
        return _fwd.forward_once(con, get_install_id, VERSION, _forward_cfg(),
                                 _key_dir(), force)
    finally:
        con.close()


def forward_loop():
    """Hilo: envía agregados cada FORWARD_EVERY s; ante fallo, backoff."""
    _fwd.forward_loop(db, get_install_id, VERSION, _forward_cfg, _key_dir)


def identity_status():
    con = db()
    try:
        return _fwd.identity_status(con)
    finally:
        con.close()


def relay_ingest(raw, auth_header, sink_local, endpoint="ingest"):
    return _fwd.relay_ingest(raw, auth_header, sink_local, endpoint)
