#!/usr/bin/env python3
"""NeverRed — receptor de telemetría (el lado "forward").

Recibe SOLO agregados (instalación, día, hora, evento, conteo, versión,
plataforma) de las apps beta con opt-in, con bearer token compartido.
Upsert idempotente: los reintentos con backoff no duplican nada.

Uso en tu Mac (emparejamiento; el bearer legacy es opcional):
    python3 backend/telemetry_sink.py --host 127.0.0.1 --port 8140
    # + NEVERRED_SINK_TOKEN=<secreto> si aún usas betas con token.

En cada beta, configura:
    NEVERRED_TELEMETRY_SINK=https://<tu-url> NEVERRED_TELEMETRY_TOKEN=<secreto>

Panel: http://localhost:8140/ (totales, picos, tartas y medias de reintentos).
"""
import base64
import datetime
import hmac
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import telemetry_common as _tc  # noqa: E402 — contrato App/Monitor
TELEMETRY_EVENTS = _tc.TELEMETRY_EVENTS

TOKEN = os.environ.get("NEVERRED_SINK_TOKEN", "")
DB_PATH = os.environ.get("NEVERRED_SINK_DB",
                         os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "telemetry-sink.db"))
PLATFORMS = ("macOS", "iOS", "Linux", "Windows", "desconocida")


def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    os.umask(0o077)
    con = db()
    # Recuperación de un intercambio interrumpido: si quedó la tabla nueva y
    # falta la original, se promociona antes de inspeccionar columnas.
    tables = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "sink_batches" not in tables and "sink_batches_new" in tables:
        con.execute("ALTER TABLE sink_batches_new RENAME TO sink_batches")
    cols = [r[1] for r in con.execute("PRAGMA table_info(sink_batches)")]
    if not cols:
        con.execute(
            """CREATE TABLE sink_batches (
                   install_id TEXT NOT NULL,
                   day TEXT NOT NULL,
                   hour TEXT NOT NULL DEFAULT '00',
                   event TEXT NOT NULL,
                   count INTEGER NOT NULL,
                   version TEXT NOT NULL DEFAULT '',
                   platform TEXT NOT NULL DEFAULT 'desconocida',
                   updated_at INTEGER NOT NULL,
                   PRIMARY KEY (install_id, day, hour, event))""")
    elif "hour" not in cols or "platform" not in cols:
        # Migración v2 solo si falta alguna columna. Preserva la hora real si
        # ya existía; los datos viejos sin hora se agrupan en '00'. Así un
        # reinicio posterior no vuelve a colapsar el detalle horario.
        hour_expr = "hour" if "hour" in cols else "'00'"
        platform_expr = "platform" if "platform" in cols else "'desconocida'"
        con.execute("DROP TABLE IF EXISTS sink_batches_new")
        con.execute(
            """CREATE TABLE sink_batches_new (
                   install_id TEXT NOT NULL,
                   day TEXT NOT NULL,
                   hour TEXT NOT NULL DEFAULT '00',
                   event TEXT NOT NULL,
                   count INTEGER NOT NULL,
                   version TEXT NOT NULL DEFAULT '',
                   platform TEXT NOT NULL DEFAULT 'desconocida',
                   updated_at INTEGER NOT NULL,
                   PRIMARY KEY (install_id, day, hour, event))""")
        con.execute(
            "INSERT OR IGNORE INTO sink_batches_new"
            " SELECT install_id, day, %s, event, count, version, %s, updated_at"
            " FROM sink_batches" % (hour_expr, platform_expr))
        con.execute("DROP TABLE sink_batches")
        con.execute("ALTER TABLE sink_batches_new RENAME TO sink_batches")
    con.execute(
        """CREATE TABLE IF NOT EXISTS sink_stats (
               install_id TEXT PRIMARY KEY,
               total_sends INTEGER NOT NULL DEFAULT 0,
               total_fails INTEGER NOT NULL DEFAULT 0,
               version TEXT NOT NULL DEFAULT '',
               updated_at INTEGER NOT NULL)""")
    con.execute(
        """CREATE TABLE IF NOT EXISTS sink_identities (
               install_id TEXT PRIMARY KEY,
               pubkey TEXT NOT NULL DEFAULT '',
               status TEXT NOT NULL DEFAULT 'pending',
               first_seen INTEGER NOT NULL DEFAULT 0,
               updated_at INTEGER NOT NULL DEFAULT 0)""")
    con.commit()
    try:
        os.chmod(DB_PATH, 0o600)
    except OSError:
        pass
    con.close()


# valid_payload vive en telemetry_common (contrato App/Monitor).


def _esc(s):
    """Escapa texto y atributos HTML (incluidas comillas)."""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#x27;"))


def _norm_platform(platform):
    return platform if platform in PLATFORMS else "desconocida"


# ---------------- CSRF del dashboard (rutas locales) -----------------------
# El dashboard no tiene login: la barrera es "solo loopback". Para frenar
# CSRF desde una página web (cruce a localhost) y DNS-rebinding se valida:
#  1. Host del cliente apuntando a loopback (rebinding usa su propio host).
#  2. Origin/Referer coincidiendo con este sink si el navegador los manda.
#  3. Token anti-CSRF (aquí, emparejado con un valor impuesto en los formularios).
_TS_LOCALHOST = ("127.0.0.1", "localhost", "::1")
_CSRF_TTL = 3600        # validez de cada token (s)
_CSRF_MAX = 1000        # tope de tokens vivos (se podan los más viejos)
_CSRF_LOCK = threading.Lock()
_CSRF_TOKENS = {}       # token -> marca de emisión
_CSRF_MSG = ("Token CSRF inválido o caducado. Recupera uno nuevo recargando "
             "el panel o con GET /api/sink-summary.")


def csrf_issue():
    """Emite un token anti-CSRF (y poda caducados/antiguos oportunista)."""
    now = time.time()
    with _CSRF_LOCK:
        for t in [t for t, ts in _CSRF_TOKENS.items() if now - ts > _CSRF_TTL]:
            del _CSRF_TOKENS[t]
        while len(_CSRF_TOKENS) >= _CSRF_MAX:
            del _CSRF_TOKENS[min(_CSRF_TOKENS, key=_CSRF_TOKENS.get)]
        tok = secrets.token_urlsafe(24)
        _CSRF_TOKENS[tok] = now
        return tok


def csrf_check(tok):
    """True si el token existe y no ha caducado. No se consume: el panel
    comparte un mismo token entre varios formularios de la misma página."""
    tok = str(tok or "")
    with _CSRF_LOCK:
        ts = _CSRF_TOKENS.get(tok)
        return ts is not None and time.time() - ts <= _CSRF_TTL





def verify_envelope(pubkey, install_id, canonical, signature):
    """True si la firma Ed25519 verifica (ssh-keygen -Y)."""
    if not shutil.which("ssh-keygen"):
        return False
    tmpd = tempfile.mkdtemp(prefix="nr-verify-")
    try:
        sigpath = os.path.join(tmpd, "s.sig")
        allowpath = os.path.join(tmpd, "allow")
        with open(sigpath, "w", encoding="utf-8") as f:
            f.write(signature if signature.endswith("\n") else signature + "\n")
        with open(allowpath, "w", encoding="utf-8") as f:
            f.write("%s %s\n" % (install_id, pubkey.strip()))
        r = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", allowpath, "-I", install_id,
             "-n", _tc.SIGN_NAMESPACE, "-s", sigpath],
            input=canonical, capture_output=True, timeout=20)
        return r.returncode == 0
    except Exception:
        return False
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def _store_aggregates(con, body, now):
    """Guarda un lote validado. Devuelve nº de grupos."""
    version = str(body.get("version") or "")[:16]
    platform = _norm_platform(body.get("platform") or "")
    for a in body["aggregates"]:
        con.execute(
            "INSERT INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(install_id, day, hour, event) DO UPDATE SET"
            " count=excluded.count, version=excluded.version,"
            " platform=excluded.platform, updated_at=excluded.updated_at",
            (body["install_id"], a["date"], a["hour"], a["event"], a["count"],
             version, platform, now))
    stats = body.get("client_stats", {})
    con.execute(
        "INSERT INTO sink_stats (install_id, total_sends, total_fails, version,"
        " updated_at) VALUES (?,?,?,?,?) "
        "ON CONFLICT(install_id) DO UPDATE SET"
        " total_sends=excluded.total_sends, total_fails=excluded.total_fails,"
        " version=excluded.version, updated_at=excluded.updated_at",
        (body["install_id"], stats.get("total_sends", 0),
         stats.get("total_fails", 0), version, now))
    con.commit()
    return len(body["aggregates"])


# Tartas: ocho tonos por tema, en este orden, validados para daltonismo con
# las porciones contiguas (diferencia mínima 10,1 en oscuro y 11,8 en claro).
# Con más de ocho categorías se muestran las siete mayores y el resto se suma
# en «Otros», en gris: repetir colores haría ambigua la leyenda. En el tema
# claro, cuatro tonos quedan por debajo de 3:1 sobre blanco; la leyenda y la
# lista llevan siempre el nombre y el valor en texto.
PIE_SLOTS = 8
PIE_COLORS = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23",
              "#9887ef", "#eb6263", "#8b949e")
PIE_COLORS_LIGHT = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17",
                    "#6a4ce2", "#ec4647", "#6e7781")
# Altas sin aprobar: cuántas se admiten a la vez y cuánto esperan.
PENDING_MAX = 500
PENDING_DAYS = 30
# El panel es local y de consulta: no necesita cargar todas las instalaciones.
DASHBOARD_MAX_IDENTITIES = 100
# Versión del panel local. Se sube con la release (VERSION en config.py), pero
# vive aquí porque el monitor se despliega copiando solo este módulo y
# telemetry_common.py, sin config.py.
PANEL_VERSION = "2.12.0"
# Copia de seguridad del monitor (fase 3 de 2.9.1). El número de formato se
# sube solo si cambia el contrato del JSON de forma incompatible.
EXPORT_FORMAT = "neverred-sink"
EXPORT_FORMAT_VERSION = 1
# Importación: límites explícitos para no aceptar un fichero arbitrario.
IMPORT_MAX_BYTES = 8 * 1024 * 1024
IMPORT_MAX_BATCHES = 200_000
IMPORT_MAX_IDENTITIES = 20_000
IMPORT_MAX_STATS = 20_000
_IMPORT_STATUSES = ("pending", "approved", "rejected")
_IMPORT_TS_MAX = 4 * 10 ** 9   # epoch con holgura (año ~2096)
_IMPORT_HOUR_RE = re.compile(r"\A([01][0-9]|2[0-3])\Z")


def _pie_hover_css():
    """Resaltado al pasar el ratón por la tarta, su leyenda o la lista, sin JS.

    Con :has() la ficha (.cols) sabe qué porción o fila está bajo el ratón:
    - sobre una porción o un elemento de la leyenda: se resaltan sus filas de
      la lista (todas las de «Otros») y su elemento de la leyenda; las demás
      porciones, filas y elementos de la leyenda se oscurecen;
    - sobre una fila: se resaltan esa fila (no las otras que también suman en
      «Otros»), su porción y su elemento de la leyenda; el resto se oscurece.
    Los navegadores sin :has() muestran el panel igual, sin resaltado.
    """
    rules = [".cols:has(.row:hover) .row:not(:hover){opacity:.4}"]
    for cls in ["s%d" % n for n in range(1, PIE_SLOTS + 1)] + ["so"]:
        rules.append(".cols:has([data-s=%s]:hover) svg.pie [data-s]:not([data-s=%s])"
                     "{opacity:.25}" % (cls, cls))
        rules.append(".cols:has([data-s=%s]:hover) li[data-s]:not([data-s=%s]),"
                     ".cols:has(svg.pie [data-s=%s]:hover,li[data-s=%s]:hover)"
                     " .row:not([data-s=%s]){opacity:.4}"
                     % (cls, cls, cls, cls, cls))
        rules.append(".cols:has([data-s=%s]:hover) li[data-s=%s],"
                     ".cols:has(svg.pie [data-s=%s]:hover,li[data-s=%s]:hover)"
                     " .row[data-s=%s]{background:var(--panel2);color:var(--text);"
                     "box-shadow:inset 3px 0 0 var(--accent)}"
                     % (cls, cls, cls, cls, cls))
    return "\n".join(rules)


PIE_HOVER_CSS = _pie_hover_css()


def pie_slices(pairs):
    """[(etiqueta, valor, clase de color)] de la tarta, en orden descendente.

    Hasta PIE_SLOTS categorías, una porción cada una (clases s1…s8). Con más,
    las siete mayores y «Otros (n)» con la suma del resto (clase so).
    """
    if len(pairs) <= PIE_SLOTS:
        return [(lab, v, "s%d" % (i + 1)) for i, (lab, v) in enumerate(pairs)]
    head = [(lab, v, "s%d" % (i + 1)) for i, (lab, v) in enumerate(pairs[:PIE_SLOTS - 1])]
    rest = pairs[PIE_SLOTS - 1:]
    return head + [("Otros (%d)" % len(rest), sum(v for _, v in rest), "so")]


def pie_svg(pairs, size=180):
    """Tarta SVG sin dependencias: [(etiqueta, valor)] en orden descendente.

    Es decorativa para los lectores de pantalla (aria-hidden): la leyenda y la
    lista de al lado tienen todos los nombres y valores.
    """
    slices = pie_slices(pairs)
    total = sum(v for _, v, _ in slices) or 1
    cx = cy = r = size // 2
    out = ["<svg class=pie width=%d height=%d viewBox='0 0 %d %d' aria-hidden=true"
           " focusable=false>" % (size, size, size, size)]
    angle = -90.0
    for label, v, cls in slices:
        frac = v / total
        a0, a1 = math.radians(angle), math.radians(angle + frac * 360)
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        large = 1 if frac > 0.5 else 0
        if frac >= 1:
            out.append("<circle cx=%d cy=%d r=%d class=%s data-s=%s>"
                       "<title>%s: %d (%.1f%%)</title></circle>"
                       % (cx, cy, r - 1, cls, cls, _esc(label), v, frac * 100))
        elif frac > 0:
            out.append("<path d='M%d,%d L%.1f,%.1f A%d,%d 0 %d 1 %.1f,%.1f Z' class=%s"
                       " data-s=%s><title>%s: %d (%.1f%%)</title></path>"
                       % (cx, cy, x0, y0, r, r, large, x1, y1, cls, cls,
                          _esc(label), v, frac * 100))
        angle += frac * 360
    out.append("</svg>")
    legend = "".join(
        "<li data-s=%s><span class='sw %s' aria-hidden=true></span> "
        "%s: <strong>%d</strong> (%.1f%%)</li>"
        % (cls, cls, _esc(lab), v, 100 * v / total)
        for lab, v, cls in slices)
    return "\n".join(out) + "<ul>%s</ul>" % legend


# ---------------- Colores del gráfico de uso ----------------
# Cuadros de gris a verde, como el gráfico de contribuciones de GitHub: gris
# sin actividad y cuatro verdes por cuartiles de los valores no nulos. Son los
# tonos del tema oscuro de GitHub; el gris es el de sus bordes, algo más claro
# que el fondo del panel. La luminosidad (OKLab) sube en cada nivel:
# 26,7 · 34,4 · 46,8 · 63,7 · 76,2.
HEAT_COLORS = ("#21262d", "#0e4429", "#006d32", "#26a641", "#39d353")
# Tema claro: los de GitHub claro, cuya luminosidad baja en cada nivel.
HEAT_COLORS_LIGHT = ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39")


# ---------------- Cabecera: icono, enlaces y tema ----------------
# Copia de icon.svg de la rama main: el monitor se despliega solo con sus .py.
APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <clipPath id="sq"><rect x="2" y="2" width="60" height="60" rx="14"/></clipPath>
  </defs>
  <rect x="2" y="2" width="60" height="60" rx="14" fill="#10141b"/>
  <g clip-path="url(#sq)">
    <rect x="0.6" y="0.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="8.6" y="0.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="16.6" y="0.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="24.6" y="0.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="32.6" y="0.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="40.6" y="0.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="48.6" y="0.6" width="6.8" height="6.8" fill="#7bf1a8"/>
    <rect x="56.6" y="0.6" width="6.8" height="6.8" fill="#7bf1a8"/>
    <rect x="0.6" y="8.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="8.6" y="8.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="16.6" y="8.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="24.6" y="8.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="32.6" y="8.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="40.6" y="8.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="48.6" y="8.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="56.6" y="8.6" width="6.8" height="6.8" fill="#7bf1a8"/>
    <rect x="0.6" y="16.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="16.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="16.6" y="16.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="24.6" y="16.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="32.6" y="16.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="40.6" y="16.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="48.6" y="16.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="56.6" y="16.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="0.6" y="24.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="24.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="16.6" y="24.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="24.6" y="24.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="32.6" y="24.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="40.6" y="24.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="48.6" y="24.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="56.6" y="24.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="0.6" y="32.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="32.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="16.6" y="32.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="24.6" y="32.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="32.6" y="32.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="40.6" y="32.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="48.6" y="32.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="56.6" y="32.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="0.6" y="40.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="40.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="16.6" y="40.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="24.6" y="40.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="32.6" y="40.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="40.6" y="40.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="48.6" y="40.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="56.6" y="40.6" width="6.8" height="6.8" fill="#00e065"/>
    <rect x="0.6" y="48.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="48.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="16.6" y="48.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="24.6" y="48.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="32.6" y="48.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="40.6" y="48.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="48.6" y="48.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="56.6" y="48.6" width="6.8" height="6.8" fill="#1fa84f"/>
    <rect x="0.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="8.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="16.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="24.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="32.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="40.6" y="56.6" width="6.8" height="6.8" fill="#e10600"/>
    <rect x="48.6" y="56.6" width="6.8" height="6.8" fill="#ff9e00"/>
    <rect x="56.6" y="56.6" width="6.8" height="6.8" fill="#1fa84f"/>
  </g>
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <g transform="translate(1.4,1.8)" stroke="#052e16" stroke-opacity="0.5" stroke-width="7">
      <path d="M12 50 L23 39 L30 30 L35 38 L43 27 L52 14"/><path d="M44 14 H52 V22"/>
    </g>
    <g stroke="#ffffff" stroke-width="5.5">
      <path d="M12 50 L23 39 L30 30 L35 38 L43 27 L52 14"/><path d="M44 14 H52 V22"/>
    </g>
    <g transform="translate(-0.7,-0.7)" stroke="#ffffff" stroke-opacity="0.45" stroke-width="1.6">
      <path d="M12 50 L23 39 L30 30 L35 38 L43 27 L52 14"/><path d="M44 14 H52 V22"/>
    </g>
  </g>
</svg>"""
APP_ICON_URI = "data:image/svg+xml;base64," + base64.b64encode(
    APP_ICON_SVG.encode("utf-8")).decode("ascii")
REPO_URL = "https://github.com/emilio-devesa/NeverRed"
DOCS_URL = "https://emilio-devesa.github.io/NeverRed/"
# Tema del panel: oscuro por defecto; el botón lo guarda en una cookie (sin JS).
THEME_COOKIE = "nr_monitor_tema"
THEMES = ("oscuro", "claro")


# Iconos de trazo de 24×24, con el mismo estilo que las funciones de la web de
# documentación. Son decorativos (aria-hidden): el texto de al lado dice lo mismo.
ICONS = {
    "users": "<circle cx=9 cy=8 r=4 /><path d='M2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1'/>"
             "<path d='M16 3.5a4 4 0 0 1 0 8M19 14.5a6 6 0 0 1 3 5.5v1'/>",
    "calendar": "<rect x=3 y=4 width=18 height=17 rx=2 /><path d='M8 2v4M16 2v4M3 10h18'/>",
    "clock": "<circle cx=12 cy=12 r=9 /><path d='M12 7v5l3 2'/>",
    "alert": "<path d='M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z'/>"
             "<path d='M12 9v4M12 17h.01'/>",
    "sun": "<circle cx=12 cy=12 r=4 /><path d='M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4"
           "M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'/>",
    "moon": "<path d='M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z'/>",
}


def icon(name):
    return "<svg viewBox='0 0 24 24' aria-hidden=true focusable=false>%s</svg>" % ICONS[name]


def _theme_vars(heat, pie, base):
    return (base + "".join("--h%d:%s;" % (i, c) for i, c in enumerate(heat))
            + "".join("--s%d:%s;" % (i + 1, c) for i, c in enumerate(pie[:-1]))
            + "--so:%s;" % pie[-1])


# --control es el borde de botones y campos: al menos 3:1 sobre los dos fondos
# de cada tema (WCAG 1.4.11); --line es solo decorativo.
THEME_DARK = _theme_vars(HEAT_COLORS, PIE_COLORS, (
    "--bg:#0e1116;--panel:#171c24;--panel2:#1f2631;--text:#eef2f7;"
    "--muted:#9aa5b4;--line:#2a3340;--control:#6b7686;--green:#22c55e;--red:#ef4444;"
    "--accent:#38bdf8;"))
THEME_LIGHT = _theme_vars(HEAT_COLORS_LIGHT, PIE_COLORS_LIGHT, (
    "--bg:#f6f8fa;--panel:#ffffff;--panel2:#eef1f5;--text:#1f2328;"
    "--muted:#59636e;--line:#d1d9e0;--control:#7a8491;--green:#187733;--red:#cf222e;"
    "--accent:#0969da;"))


def theme_of(cookie_header):
    """Tema guardado en la cookie; cualquier otro valor cae al oscuro."""
    for part in str(cookie_header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == THEME_COOKIE and value in THEMES:
            return value
    return "oscuro"


# ---------------- Uso por día del mes y por hora (UTC) ----------------


def heat_levels(values):
    """Nivel 0–4 de cada valor (None se conserva: no hay dato posible).

    0 es «sin actividad». Los demás se reparten por cuartiles de los valores
    no nulos, como en GitHub, que los calcula sobre los datos de cada perfil.
    El máximo lleva siempre el verde más intenso: con pocos datos los
    cuartiles coinciden y, sin esa regla, un único día activo saldría con el
    verde más pálido.
    """
    nonzero = sorted(v for v in values if v)
    if not nonzero:
        return [None if v is None else 0 for v in values]
    n = len(nonzero)
    cuts = [nonzero[max(0, math.ceil(p * n) - 1)] for p in (0.25, 0.5, 0.75)]
    top = nonzero[-1]
    levels = []
    for v in values:
        if v is None:
            levels.append(None)
        elif not v:
            levels.append(0)
        elif v >= top:
            levels.append(4)
        else:
            levels.append(1 + sum(1 for c in cuts if v > c))
    return levels


def _month_days(year, month):
    if month == 12:
        return 31
    return (datetime.date(year, month + 1, 1) - datetime.date(year, month, 1)).days


def month_day_activity(con):
    """Uso acumulado por día del mes (1–31), en fecha UTC.

    Cada día del mes se divide entre las veces que existió en el periodo con
    datos (del primer al último día recibido): el 31 solo está en siete meses
    y el 29 de febrero, en los bisiestos; sumar sin más los penalizaría.
    Devuelve 31 dicts con `months` (veces que existió), `installs`
    (instalaciones activas, sumadas día a día) y `events` (suma de eventos).
    """
    rows = con.execute("SELECT day, COUNT(DISTINCT install_id), SUM(count)"
                       " FROM sink_batches GROUP BY day").fetchall()
    out = [{"day": d, "months": 0, "installs": 0, "events": 0} for d in range(1, 32)]
    if not rows:
        return out
    dates = sorted(datetime.date(int(r[0][:4]), int(r[0][5:7]), int(r[0][8:]))
                   for r in rows)
    first, last = dates[0], dates[-1]
    year, month = first.year, first.month
    while (year, month) <= (last.year, last.month):
        start = first.day if (year, month) == (first.year, first.month) else 1
        end = _month_days(year, month)
        if (year, month) == (last.year, last.month):
            end = last.day
        for d in range(start, end + 1):
            out[d - 1]["months"] += 1
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    for day, installs, events in rows:
        cell = out[int(day[8:]) - 1]
        cell["installs"] += installs
        cell["events"] += events or 0
    return out


def hour_activity(con):
    """Uso acumulado por hora UTC (0–23): instalaciones activas, sumadas día
    a día, y eventos."""
    out = [{"hour": h, "installs": 0, "events": 0} for h in range(24)]
    for hour, installs, events in con.execute(
            "SELECT hour, COUNT(*), SUM(n) FROM (SELECT hour, day, install_id,"
            " SUM(count) AS n FROM sink_batches GROUP BY hour, day, install_id)"
            " GROUP BY hour"):
        out[int(hour)]["installs"] = installs
        out[int(hour)]["events"] = events or 0
    return out


def _num(v):
    """Número en español: entero tal cual y, si no, un decimal con coma."""
    if v == int(v):
        return "%d" % v
    return ("%.1f" % v).replace(".", ",")


def heat_svg(cells, label, row_sizes, row_labels):
    """Cuadrícula de cuadros, fila a fila, con la etiqueta de cada fila a la
    izquierda. `cells` = [(texto, valor o None, título)]; `row_sizes` dice
    cuántos cuadros lleva cada fila (el mes: 15 y 16, con el 31 al final)."""
    size, gap, gutter = 16, 4, 26
    places = [(r, c) for r, n in enumerate(row_sizes) for c in range(n)]
    width = gutter + max(row_sizes) * (size + gap) - gap
    height = len(row_sizes) * (size + gap) - gap
    levels = heat_levels([v for _, v, _ in cells])
    out = ["<svg class=heatmap width=%d height=%d viewBox='0 0 %d %d' role=img"
           " aria-label='%s'>" % (width, height, width, height, _esc(label))]
    for r, text in enumerate(row_labels):
        out.append("<text x=%d y=%.1f text-anchor=end>%s</text>"
                   % (gutter - 6, r * (size + gap) + size / 2 + 3.5, _esc(text)))
    for i, ((_axis, _value, title), level) in enumerate(zip(cells, levels)):
        row, col = places[i]
        x = gutter + col * (size + gap)
        y = row * (size + gap)
        if level is None:
            out.append("<rect x=%.1f y=%.1f width=%d height=%d rx=3 class=vacio>"
                       "<title>%s</title></rect>"
                       % (x + .5, y + .5, size - 1, size - 1, _esc(title)))
        else:
            out.append("<rect x=%d y=%d width=%d height=%d rx=3 class=l%d"
                       " data-level=%d><title>%s</title></rect>"
                       % (x, y, size, size, level, level, _esc(title)))
    out.append("</svg>")
    return "".join(out)


def activity_section_body(days, hours):
    """Cuerpo de la ficha de uso: por instalaciones activas y por eventos,
    cada uno con el mes (15 + 16) y las horas (12 × 2); leyenda y tabla."""
    if not any(c["installs"] for c in hours):
        return "<p class=muted>Sin datos todavía.</p>"

    def avg(c, key):
        return c[key] / c["months"] if c["months"] else None

    def peak(cells, key):
        best = max(cells, key=lambda c: (c[1] or 0))
        return best if best[1] else None

    def month_figure(key, noun):
        cells = []
        for c in days:
            v = avg(c, key)
            if v is None:
                tip = "Día %d: no hubo ningún día %d en el periodo" % (c["day"], c["day"])
            else:
                tip = ("Día %d: %s %s de media (%s en %d %s)"
                       % (c["day"], _num(round(v, 1)), noun, _num(c[key]),
                          c["months"], "mes" if c["months"] == 1 else "meses"))
            cells.append((str(c["day"]), v, tip))
        best = peak(cells, key)
        summary = ("Más uso: día %s, con %s de media." % (best[0], _num(round(best[1], 1)))
                   if best else "Sin actividad.")
        return ("Día del mes", "Día del mes · %s" % noun, cells, (15, 16),
                ("1", "16"), summary)

    def hour_figure(key, noun):
        cells = [("%d" % c["hour"], c[key],
                  "%02d:00–%02d:59 UTC: %s %s" % (c["hour"], c["hour"], _num(c[key]), noun))
                 for c in hours]
        best = peak(cells, key)
        summary = ("Más uso: de %02d:00 a %02d:59 UTC, con %s."
                   % (int(best[0]), int(best[0]), _num(best[1])) if best else "Sin actividad.")
        return ("Hora del día (UTC)", "Hora del día (UTC) · %s" % noun, cells, (12, 12),
                ("0 h", "12 h"), summary)

    groups = []
    for heading, key, noun in (("Instalaciones activas", "installs", "instalaciones activas"),
                               ("Eventos", "events", "eventos")):
        figs = []
        for caption, label, cells, row_sizes, row_labels, summary in (
                month_figure(key, noun), hour_figure(key, noun)):
            figs.append("<figure class=heat><figcaption>%s</figcaption>%s"
                        "<p class='muted peak'>%s</p></figure>"
                        % (_esc(caption),
                           heat_svg(cells, "%s. %s" % (label, summary), row_sizes, row_labels),
                           _esc(summary)))
        groups.append("<section class=heatgroup><h3>%s</h3>%s</section>"
                      % (_esc(heading), "".join(figs)))
    parts = ["<div class=heatgroups>%s</div>" % "".join(groups)]
    legend = ("<p class='legend muted'>Menos %s Más%s</p>"
              % ("".join("<i class=l%d></i>" % n for n in range(len(HEAT_COLORS))),
                 " · <i class=none></i> ese día no existió en el periodo"
                 if any(c["months"] == 0 for c in days) else ""))
    day_rows = "".join(
        "<tr><td>%d</td><td>%s</td><td>%s</td><td>%d</td></tr>"
        % (c["day"],
           "—" if not c["months"] else _num(round(c["installs"] / c["months"], 1)),
           "—" if not c["months"] else _num(round(c["events"] / c["months"], 1)),
           c["months"]) for c in days)
    hour_rows = "".join(
        "<tr><td>%02d</td><td>%d</td><td>%d</td></tr>"
        % (c["hour"], c["installs"], c["events"]) for c in hours)
    tables = ("<details class=heatdata><summary>Ver los valores</summary>"
              "<div class=cols><table><caption>Por día del mes (media)</caption>"
              "<tr><th scope=col>Día</th><th scope=col>Instalaciones</th><th scope=col>Eventos</th>"
              "<th scope=col>Meses</th></tr>"
              "%s</table><table><caption>Por hora UTC (total)</caption>"
              "<tr><th scope=col>Hora</th><th scope=col>Instalaciones</th>"
              "<th scope=col>Eventos</th></tr>%s</table>"
              "</div></details>" % (day_rows, hour_rows))
    note = ("<p class='muted heatnote'>Acumulado de todos los datos recibidos, en fecha y hora "
            "UTC. Una instalación activa cuenta una vez por cada día (u hora) en "
            "que usó la app; los eventos suman todo lo que hizo. Cada día del mes "
            "es la media de los meses en que existió: así el 29, el 30 y el 31 "
            "no salen perdiendo.</p>")
    return "".join(parts) + legend + note + tables


# Orden de los listados: servidor, sin JS. El porcentaje se calcula dentro de
# cada lista; como todas las listas suman el mismo total, su orden coincide con
# el del total, pero se ofrece igualmente para que la interfaz sea coherente.
_RANK_SORTS = ("name", "count", "pct")
_INSTALL_SORTS = ("name", "recent")


def _sort_state(query, key, modes, default):
    """(modo, dirección) validados; cualquier valor raro cae al defecto."""
    raw = str((query.get(key) or [""])[0])
    mode, _, direction = raw.partition(":")
    if mode not in modes:
        return default
    if direction not in ("asc", "desc"):
        direction = "asc" if mode == "name" else "desc"
    return mode, direction


def _sorted_pairs(pairs, mode, direction):
    """Copia ordenada de [(etiqueta, valor)] con desempate estable."""
    if mode == "name":
        out = sorted(pairs, key=lambda p: (str(p[0]).casefold(), -p[1]))
    else:
        out = sorted(pairs, key=lambda p: (-p[1], str(p[0]).casefold()))
    if (mode == "name") == (direction == "desc"):
        out.reverse()
    return out


def _sorted_identities(rows, mode, direction):
    """Copia ordenada de identidades por nombre o por actividad reciente."""
    if mode == "name":
        out = sorted(rows, key=lambda r: str(r["install_id"]).casefold())
    else:
        out = sorted(rows, key=lambda r: (r["updated_at"] or 0,
                                          str(r["install_id"])))
    if (mode == "name") == (direction == "desc"):
        out.reverse()
    return out


def export_payload(con):
    """Copia completa y determinista del monitor, sin tokens ni secretos."""
    batches = con.execute(
        "SELECT install_id, day, hour, event, count, version, platform,"
        " updated_at FROM sink_batches"
        " ORDER BY install_id, day, hour, event").fetchall()
    identities = con.execute(
        "SELECT install_id, pubkey, status, first_seen, updated_at"
        " FROM sink_identities ORDER BY install_id").fetchall()
    stats = con.execute(
        "SELECT install_id, total_sends, total_fails, version, updated_at"
        " FROM sink_stats ORDER BY install_id").fetchall()
    return {
        "format": EXPORT_FORMAT,
        "format_version": EXPORT_FORMAT_VERSION,
        "panel_version": PANEL_VERSION,
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "counts": {"batches": len(batches),
                   "identities": len(identities),
                   "stats": len(stats)},
        "batches": [dict(r) for r in batches],
        "identities": [dict(r) for r in identities],
        "stats": [dict(r) for r in stats],
    }


def _import_int(value, field, high=None):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Campo inválido: %s." % field)
    if high is not None and value > high:
        raise ValueError("Campo fuera de rango: %s." % field)
    return value


def _import_text(value, field, limit):
    if not isinstance(value, str):
        raise ValueError("Campo inválido: %s." % field)
    if len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError("Campo inválido: %s." % field)
    return value


def clean_import(payload):
    """Valida la copia completa antes de escribir nada.

    Devuelve tuplas listas para `INSERT OR IGNORE`; las identidades se
    normalizan a `pending` aunque el fichero traiga otro estado.
    """
    if not isinstance(payload, dict):
        raise ValueError("La copia no es un objeto JSON.")
    if payload.get("format") != EXPORT_FORMAT:
        raise ValueError("Formato de copia no reconocido.")
    if payload.get("format_version") != EXPORT_FORMAT_VERSION or isinstance(
            payload.get("format_version"), bool):
        raise ValueError("Versión de formato de copia no soportada.")
    for key, limit in (("batches", IMPORT_MAX_BATCHES),
                       ("identities", IMPORT_MAX_IDENTITIES),
                       ("stats", IMPORT_MAX_STATS)):
        rows = payload.get(key)
        if not isinstance(rows, list):
            raise ValueError("Falta la lista %s." % key)
        if len(rows) > limit:
            raise ValueError("Demasiadas filas en %s." % key)
    counts = payload.get("counts")
    if counts is not None:
        if not isinstance(counts, dict):
            raise ValueError("Contadores de copia inválidos.")
        for key in ("batches", "identities", "stats"):
            if key in counts and counts[key] != len(payload[key]):
                raise ValueError("Los contadores de la copia no coinciden.")

    batches = []
    for n, row in enumerate(payload["batches"], 1):
        if not isinstance(row, dict):
            raise ValueError("Lote inválido en la fila %d." % n)
        iid = row.get("install_id")
        if not isinstance(iid, str) or not _tc.INSTALL_ID_RE.match(iid):
            raise ValueError("install_id inválido en el lote %d." % n)
        day = row.get("day")
        if not _tc._real_date(day):
            raise ValueError("Fecha inválida en el lote %d." % n)
        hour = row.get("hour")
        if not isinstance(hour, str) or not _IMPORT_HOUR_RE.match(hour):
            raise ValueError("Hora inválida en el lote %d." % n)
        event = row.get("event")
        if not isinstance(event, str) or event not in TELEMETRY_EVENTS:
            raise ValueError("Evento no catalogado en el lote %d." % n)
        count = _import_int(row.get("count"), "count", _tc.COUNT_MAX)
        version = _import_text(row.get("version", ""), "version", 16)
        platform = row.get("platform", "desconocida")
        if not isinstance(platform, str):
            raise ValueError("Plataforma inválida en el lote %d." % n)
        batches.append((iid, day, hour, event, count, version,
                        _norm_platform(platform),
                        _import_int(row.get("updated_at", 0), "updated_at",
                                    _IMPORT_TS_MAX)))

    identities = []
    for n, row in enumerate(payload["identities"], 1):
        if not isinstance(row, dict):
            raise ValueError("Identidad inválida en la fila %d." % n)
        iid = row.get("install_id")
        if not isinstance(iid, str) or not _tc.INSTALL_ID_RE.match(iid):
            raise ValueError("install_id inválido en la identidad %d." % n)
        pubkey = row.get("pubkey", "")
        if not isinstance(pubkey, str) or (pubkey and
                                          not _tc.PUBKEY_RE.match(pubkey)):
            raise ValueError("Clave pública inválida en la identidad %d." % n)
        if row.get("status", "pending") not in _IMPORT_STATUSES:
            raise ValueError("Estado inválido en la identidad %d." % n)
        # Nunca se restaura approved/rejected: la aprobación es manual.
        identities.append((iid, pubkey, "pending",
                           _import_int(row.get("first_seen", 0), "first_seen",
                                       _IMPORT_TS_MAX),
                           _import_int(row.get("updated_at", 0), "updated_at",
                                       _IMPORT_TS_MAX)))

    stats = []
    for n, row in enumerate(payload["stats"], 1):
        if not isinstance(row, dict):
            raise ValueError("Estadística inválida en la fila %d." % n)
        iid = row.get("install_id")
        if not isinstance(iid, str) or not _tc.INSTALL_ID_RE.match(iid):
            raise ValueError("install_id inválido en las estadísticas %d." % n)
        stats.append((iid,
                      _import_int(row.get("total_sends", 0), "total_sends",
                                  10 ** 12),
                      _import_int(row.get("total_fails", 0), "total_fails",
                                  10 ** 12),
                      _import_text(row.get("version", ""), "version", 16),
                      _import_int(row.get("updated_at", 0), "updated_at",
                                  _IMPORT_TS_MAX)))
    return {"batches": batches, "identities": identities, "stats": stats}


def _table_counts(con):
    return {key: con.execute("SELECT COUNT(*) FROM %s" % key).fetchone()[0]
            for key in ("sink_batches", "sink_identities", "sink_stats")}


def apply_import(con, data):
    """Fusión aditiva y atómica: lo existente manda y nada se sobrescribe."""
    con.execute("BEGIN IMMEDIATE")
    try:
        before = _table_counts(con)
        con.executemany(
            "INSERT INTO sink_batches (install_id, day, hour, event,"
            " count, version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)"
            " ON CONFLICT DO NOTHING",
            data["batches"])
        con.executemany(
            "INSERT INTO sink_identities (install_id, pubkey, status,"
            " first_seen, updated_at) VALUES (?,?,?,?,?)"
            " ON CONFLICT DO NOTHING",
            data["identities"])
        con.executemany(
            "INSERT INTO sink_stats (install_id, total_sends,"
            " total_fails, version, updated_at) VALUES (?,?,?,?,?)"
            " ON CONFLICT DO NOTHING",
            data["stats"])
        after = _table_counts(con)
        con.commit()
    except Exception:
        con.rollback()
        raise
    inserted = {"batches": after["sink_batches"] - before["sink_batches"],
                "identities": after["sink_identities"] - before["sink_identities"],
                "stats": after["sink_stats"] - before["sink_stats"]}
    skipped = {key: len(data[key]) - inserted[key]
               for key in ("batches", "identities", "stats")}
    return {"inserted": inserted, "skipped": skipped}


def _multipart_fields(raw, ctype):
    """Campos de un formulario multipart, en memoria y con tope de partes."""
    if "\r" in ctype or "\n" in ctype:
        return None
    from email.parser import BytesParser
    from email.policy import default as default_policy
    try:
        msg = BytesParser(policy=default_policy).parsebytes(
            b"Content-Type: " + ctype.encode("latin-1")
            + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
    except Exception:
        return None
    if not msg.is_multipart():
        return None
    fields = {}
    try:
        for n, part in enumerate(msg.iter_parts()):
            if n >= 10:
                return None
            name = part.get_param("name", header="content-disposition")
            if not name or name in fields:
                return None
            fields[name] = part.get_payload(decode=True) or b""
    except Exception:
        return None
    return fields


def _import_blob(raw):
    if isinstance(raw, str):
        return raw
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("La copia no está en UTF-8.")


class Handler(BaseHTTPRequestHandler):
    timeout = 15  # corta a quien abre la conexión y no termina de enviar (S-30)
    server_version = "NeverRedSink/2"
    sys_version = ""  # sin «Python/x.y» en Server (B-12)

    def version_string(self):
        return (self.server_version or "").strip()  # sin espacio colgante

    def log_message(self, fmt, *args):
        print("[sink] " + fmt % args)

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):  # noqa: N802 - firma de la stdlib
        # Privacidad (paridad con server.py): nada de referer saliendo ni
        # permisos de navegador abiertos, también en el monitor.
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy",
                         "camera=(), microphone=(), geolocation=()")
        super().end_headers()

    def _loopback_host(self):
        """True si el Host apunta a loopback. Un DNS-rebinding pide por el
        dominio del atacante (Host: pagina-del-atacante.com): así se frena."""
        try:
            name = urlparse("//" + (self.headers.get("Host") or "")).hostname
        except ValueError:
            return False
        return (name or "").lstrip("[").rstrip("]") in _TS_LOCALHOST

    def _misma_origen(self):
        """True si la petición no viene de un navegador (sin Origin/Referer,
        p. ej. CLI con curl) o si apunta a este mismo sink. Un POST de
        formulario cruzado web manda Origin externo: rechazado (anti-CSRF).

        Tolerancias para clientes reales (p. ej. Safari) que mandan Origin
        sin puerto o como ``null``: en esos casos se confía en el Host (ya
        validado como loopback) y en el token CSRF, que sigue siendo la
        barrera principal. Sin Origin/Referer el CLI sigue admitido."""
        src = self.headers.get("Origin") or self.headers.get("Referer")
        if not src or src.strip().lower() == "null":
            return True
        try:
            u = urlparse(src)
        except ValueError:
            return False
        host = (u.hostname or "").lstrip("[").rstrip("]")
        if host not in _TS_LOCALHOST:
            return False
        port = u.port
        if port is None:
            # Origin sin puerto (p. ej. Safari): tomar el puerto del Host.
            try:
                hname = urlparse("//" + (self.headers.get("Host") or "")).hostname
                if (hname or "").lstrip("[").rstrip("]") in _TS_LOCALHOST:
                    port = self.server.server_address[1]
                else:
                    port = 443 if u.scheme == "https" else 80
            except ValueError:
                port = 443 if u.scheme == "https" else 80
        if port is None:
            port = 443 if u.scheme == "https" else 80
        return port == self.server.server_address[1]

    def _authorized(self):
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return False
        return hmac.compare_digest(auth[len("Bearer "):].strip(), TOKEN)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        cap = IMPORT_MAX_BYTES if path == "/api/sink-import" else 1_000_000
        if length <= 0:
            return self._json(400, {"error": "Cuerpo inválido."})
        if length > cap:
            code = 413 if path == "/api/sink-import" else 400
            return self._json(code, {"error": "Cuerpo demasiado grande."})
        ctype = self.headers.get("Content-Type") or ""
        try:
            raw = self.rfile.read(length)
        except Exception:
            return self._json(400, {"error": "Cuerpo inválido."})
        if path == "/api/sink-import":
            return self._import(raw, ctype)
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return self._json(400, {"error": "Cuerpo inválido."})
        if "urlencoded" in ctype:
            try:
                body = dict(parse_qsl(raw, keep_blank_values=True))
            except Exception:
                return self._json(400, {"error": "Cuerpo inválido."})
        else:
            try:
                body = json.loads(raw)
            except Exception:
                return self._json(400, {"error": "Cuerpo JSON inválido."})
        if path == "/api/telemetry-ingest":
            return self._ingest(body)
        if path == "/api/telemetry-enroll":
            return self._enroll(body)
        if path == "/api/sink-identity":
            return self._identity_action(body, "urlencoded" in ctype)
        return self._json(404, {"error": "Ruta no encontrada."})
    def _ingest(self, body):
        if not isinstance(body, dict):
            return self._json(400, {"error": "Cuerpo inválido."})
        if isinstance(body.get("signature"), str):
            err = _tc.validate_payload(body)
            if err:
                return self._json(400, {"error": err})
            return self._ingest_signed(body)
        if not TOKEN or not self._authorized():
            return self._json(401, {"error": "No autorizado."})
        err = _tc.validate_payload(body)
        if err:
            return self._json(400, {"error": err})
        con = db()
        stored = _store_aggregates(con, body, int(time.time()))
        con.close()
        return self._json(200, {"ok": True, "stored": stored})

    def _ingest_signed(self, body):
        iid = body["install_id"]
        con = db()
        row = con.execute("SELECT pubkey, status FROM sink_identities"
                          " WHERE install_id = ?", (iid,)).fetchone()
        if row is None:
            con.close()
            return self._json(403, {"enroll": "required"})
        if row["status"] != "approved":
            con.close()
            return self._json(403, {"enroll": row["status"]})
        stats = body.get("client_stats", {})
        canonical = _tc.canonical_envelope(iid, body.get("version"),
                                           body.get("platform"), stats,
                                           body["aggregates"])
        if not verify_envelope(row["pubkey"], iid, canonical, body["signature"]):
            con.close()
            return self._json(403, {"error": "Firma inválida."})
        stored = _store_aggregates(con, body, int(time.time()))
        con.close()
        return self._json(200, {"ok": True, "stored": stored})

    def _enroll(self, body):
        if not isinstance(body, dict):
            return self._json(400, {"error": "Cuerpo inválido."})
        err = _tc.validate_enroll(body)
        if err:
            return self._json(400, {"error": err})
        iid, pubkey = body["install_id"], body["pubkey"].strip()
        now = int(time.time())
        con = db()
        row = con.execute("SELECT pubkey, status FROM sink_identities"
                          " WHERE install_id = ?", (iid,)).fetchone()
        if row is None:
            # Cualquiera puede pedir el alta: las que nadie aprueba caducan y
            # hay un máximo en espera (S-29). Las que ya tienen datos, como las
            # de una copia importada, esperan sin plazo.
            con.execute("DELETE FROM sink_identities WHERE status = 'pending'"
                        " AND updated_at < ? AND install_id NOT IN"
                        " (SELECT install_id FROM sink_batches)",
                        (now - PENDING_DAYS * 86400,))
            waiting = con.execute("SELECT COUNT(*) FROM sink_identities"
                                  " WHERE status = 'pending'").fetchone()[0]
            if waiting >= PENDING_MAX:
                con.commit()
                con.close()
                return self._json(503, {"error": "Demasiadas altas en espera."})
            try:
                con.execute("INSERT INTO sink_identities (install_id, pubkey, status,"
                            " first_seen, updated_at) VALUES (?,?,?,?,?)",
                            (iid, pubkey, "pending", now, now))
            except sqlite3.IntegrityError:
                # Carrera: otra petición enroló la misma identidad a la vez.
                con.rollback()
                row = con.execute("SELECT pubkey, status FROM sink_identities"
                                  " WHERE install_id = ?", (iid,)).fetchone()
                if row is None:
                    con.close()
                    raise
        if row is None or row["pubkey"] != pubkey:
            status = "pending"
        elif row["status"] == "approved":
            status = "approved"
        else:
            status = row["status"]
        if row is not None and row["pubkey"] != pubkey and row["status"] != "approved":
            # Clave cambiada: re-enrolar en pendiente (lo aprueba el coordinador).
            # La aprobada no se toca: bastaría conocer el identificador para
            # dejar sin servicio a su dueño (S-29). Si el cambio es legítimo,
            # el coordinador la revoca en el panel y la App vuelve a pedir alta.
            con.execute("UPDATE sink_identities SET pubkey = ?, status = 'pending',"
                        " updated_at = ? WHERE install_id = ?",
                        (pubkey, now, iid))
        con.commit()
        con.close()
        return self._json(200, {"enroll": status})

    def _race403_form(self):
        page = (b"<!doctype html><meta charset=utf-8>"
                b"<p>Token CSRF invalido o caducado."
                b" <a href='/'>Recarga el panel</a> e intentalo de nuevo.</p>")
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)
        return None

    def _identity_action(self, body, from_form=False):
        # Página de control local: batería de defensas anti-CSRF/rebinding.
        if not _tc.is_loopback_addr(self.client_address[0]):
            return self._json(403, {"error": "Solo local."})
        if not self._loopback_host() or not self._misma_origen():
            return self._json(403, {"error": "Solicitud cruzada rechazada."})
        if not isinstance(body, dict) or not csrf_check(body.get("csrf")):
            if from_form:
                return self._race403_form()
            return self._json(403, {"error": _CSRF_MSG})
        iid = str(body.get("install_id") or "")
        action = str(body.get("action") or "")
        new = {"approve": "approved", "reject": "rejected",
               "revoke": "rejected"}.get(action)
        if not iid or not new:
            return self._json(400, {"error": "Acción inválida."})
        con = db()
        cur = con.execute("UPDATE sink_identities SET status = ?, updated_at = ?"
                          " WHERE install_id = ?", (new, int(time.time()), iid))
        con.commit()
        con.close()
        if cur.rowcount == 0:
            return self._json(404, {"error": "Instalación desconocida."})
        if from_form:
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()
            return None
        return self._json(200, {"enroll": new})

    def _import(self, raw, ctype):
        # Misma batería que las otras rutas de control locales.
        if not _tc.is_loopback_addr(self.client_address[0]):
            return self._json(403, {"error": "Solo local."})
        if not self._loopback_host() or not self._misma_origen():
            return self._json(403, {"error": "Solicitud cruzada rechazada."})
        lower = ctype.lower()
        from_form = False
        try:
            if lower.startswith("multipart/form-data"):
                from_form = True
                fields = _multipart_fields(raw, ctype)
                if fields is None:
                    return self._json(400, {"error": "Formulario inválido."})
                csrf = _import_blob(fields.get("csrf", b""))
                blob = fields.get("backup") or fields.get("payload")
                if not blob:
                    return self._json(400, {"error": "Falta el fichero de copia."})
                payload = json.loads(_import_blob(blob))
            elif "application/x-www-form-urlencoded" in lower:
                from_form = True
                body = dict(parse_qsl(raw.decode("utf-8"),
                                      keep_blank_values=True))
                csrf = str(body.get("csrf") or "")
                if not body.get("payload"):
                    return self._json(400, {"error": "Falta el contenido de la copia."})
                payload = json.loads(body["payload"])
            elif "application/json" in lower:
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("La copia no es un objeto JSON.")
                csrf = (self.headers.get("X-CSRF-Token")
                        or payload.get("csrf") or "")
            else:
                return self._json(415, {"error": "Tipo de contenido no admitido."})
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"error": "Copia inválida o no es JSON."})
        if not csrf_check(str(csrf)):
            if from_form:
                return self._race403_form()
            return self._json(403, {"error": _CSRF_MSG})
        try:
            data = clean_import(payload)
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        con = db()
        try:
            result = apply_import(con, data)
        except sqlite3.OperationalError:
            return self._json(503, {"error": "Base de datos ocupada; reintenta."})
        except Exception:
            return self._json(500, {"error": "No se pudo importar la copia."})
        finally:
            con.close()
        if from_form:
            query = urlencode({"imported": 1,
                               "bi": result["inserted"]["batches"],
                               "bs": result["skipped"]["batches"],
                               "ii": result["inserted"]["identities"],
                               "is": result["skipped"]["identities"],
                               "si": result["inserted"]["stats"],
                               "ss": result["skipped"]["stats"]})
            self.send_response(303)
            self.send_header("Location", "/?" + query)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        return self._json(200, {"ok": True, "inserted": result["inserted"],
                                "skipped": result["skipped"]})

    def _dashboard(self):
        con = db()
        users = con.execute("SELECT COUNT(DISTINCT install_id) FROM sink_batches").fetchone()[0]
        peak_day = con.execute(
            "SELECT day, COUNT(DISTINCT install_id) FROM sink_batches "
            "GROUP BY day ORDER BY 2 DESC LIMIT 1").fetchone()
        peak_hour = con.execute(
            "SELECT day, hour, COUNT(DISTINCT install_id) FROM sink_batches "
            "GROUP BY day, hour ORDER BY 3 DESC LIMIT 1").fetchone()
        by_event = con.execute(
            "SELECT event, SUM(count) FROM sink_batches GROUP BY event ORDER BY 2 DESC").fetchall()
        by_version = con.execute(
            "SELECT version, SUM(count) FROM sink_batches GROUP BY version ORDER BY 2 DESC").fetchall()
        by_platform = con.execute(
            "SELECT platform, SUM(count) FROM sink_batches GROUP BY platform ORDER BY 2 DESC").fetchall()
        stats = con.execute(
            "SELECT COALESCE(SUM(total_sends), 0), COALESCE(SUM(total_fails), 0)"
            " FROM sink_stats").fetchone()
        ident_total = con.execute(
            "SELECT COUNT(*) FROM sink_identities").fetchone()[0]
        # Por instalación: estado y fecha del último cambio de estado (en una
        # aceptada, la de aceptación: nada más la toca hasta que se expulse),
        # último envío recibido (sink_stats se actualiza en cada lote) y la
        # plataforma del lote más reciente.
        identities = con.execute(
            "SELECT i.install_id, i.status, i.updated_at, s.updated_at AS last_send,"
            " (SELECT b.platform FROM sink_batches b WHERE b.install_id = i.install_id"
            "  ORDER BY b.updated_at DESC LIMIT 1) AS platform"
            " FROM sink_identities i LEFT JOIN sink_stats s ON s.install_id = i.install_id"
            " ORDER BY i.updated_at DESC LIMIT ?",
            (DASHBOARD_MAX_IDENTITIES,)).fetchall()
        days, hours = month_day_activity(con), hour_activity(con)
        con.close()
        sends, fails = stats[0], stats[1]
        mean = (fails / sends) if sends else 0
        now_s = time.strftime("%d/%m/%Y %H:%M")
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        # Un token por render: los formularios del panel lo llevan oculto y
        # /api/sink-identity lo exige (ver _identity_action).
        csrf = csrf_issue()
        csrf_field = ("<input type=hidden name=csrf value='%s'>" % _esc(csrf))

        def block(title, meta, body):
            """Ficha colapsable nativa: sin JS y con teclado del navegador."""
            return ("<details class=block open><summary>"
                    "<span class=chev aria-hidden=true>▸</span>"
                    "<h2>%s</h2><span class='meta muted'>%s</span></summary>"
                    "<div class=body>%s</div></details>"
                    % (_esc(title), _esc(meta), body))

        def sort_nav(key, modes, title, labels, default):
            """Enlaces GET de orden; el modo activo se anuncia sin depender
            solo del color y se puede invertir pulsándolo otra vez."""
            mode, direction = _sort_state(query, key, modes, default)
            links = []
            for candidate in modes:
                active = candidate == mode
                if active:
                    new_dir = "desc" if direction == "asc" else "asc"
                    arrow = " ▲" if direction == "asc" else " ▼"
                else:
                    new_dir = "asc" if candidate == "name" else "desc"
                    arrow = ""
                params = {k: list(v) for k, v in query.items()}
                params[key] = ["%s:%s" % (candidate, new_dir)]
                href = "/?" + urlencode(params, doseq=True)
                links.append("<a href='%s'%s>%s%s</a>"
                             % (_esc(href), " aria-current=true" if active else "",
                                _esc(labels[candidate]), arrow))
            return ("<nav class=sortbar aria-label='Ordenar %s'>%s</nav>"
                    % (_esc(title), " ".join(links)))

        def section(title, pairs, key):
            if not pairs:
                return block(title, "sin datos",
                             "<p class=muted>Sin datos todavía.</p>")
            mode, direction = _sort_state(query, key, _RANK_SORTS,
                                          ("count", "desc"))
            ordered = _sorted_pairs(pairs, mode, direction)
            top = max(v for _, v in pairs) or 1
            total = sum(v for _, v in pairs) or 1
            # La tarta conserva el orden descendente y sus colores; las filas
            # pueden ir en otro orden sin cambiar la leyenda. Lo que la tarta
            # suma en «Otros» lleva su gris.
            colors = {lab: "so" for lab, _ in pairs}
            colors.update({lab: cls for lab, _, cls in pie_slices(pairs)})
            rows = "".join(
                "<div class=row data-s=%s><span class=name>%s</span>"
                "<span class=bar><i class=%s style='width:%.1f%%'></i></span>"
                "<span class=num>%d</span><span class=pct muted>%.1f%%</span></div>"
                % (colors[lab], _esc(lab), colors[lab], 100 * v / top, v,
                   100 * v / total)
                for lab, v in ordered)
            nav = sort_nav(key, _RANK_SORTS, title,
                           {"name": "Nombre", "count": "Total",
                            "pct": "Porcentaje"}, ("count", "desc"))
            return block(title, "%d entradas" % len(pairs),
                         "%s<div class=cols><div>%s</div>"
                         "<div class=ranking>%s</div></div>"
                         % (nav, pie_svg(pairs, 200), rows))

        def ident_section():
            if not ident_total:
                return ""
            mode, direction = _sort_state(query, "sort_install", _INSTALL_SORTS,
                                          ("recent", "desc"))
            def when(ts):
                if not ts:
                    return "—"
                return ("<time datetime='%s'>%s</time>"
                        % (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts)),
                           time.strftime("%d/%m/%Y %H:%M", time.localtime(ts))))

            def action(iid, act, label):
                return ("<form method=post action='/api/sink-identity'>%s"
                        "<input type=hidden name=install_id value='%s'>"
                        "<input type=hidden name=action value='%s'>"
                        "<button aria-label='%s la instalación %s'>%s</button></form>"
                        % (csrf_field, _esc(iid), act, label, _esc(iid), label))

            states = {"pending": "pendiente", "approved": "aceptada",
                      "rejected": "rechazada"}
            rows = []
            for r in _sorted_identities(identities, mode, direction):
                iid, status = r["install_id"], r["status"]
                if status == "pending":
                    acts = (action(iid, "approve", "Aceptar")
                            + action(iid, "reject", "Rechazar"))
                elif status == "approved":
                    acts = action(iid, "revoke", "Expulsar")
                else:
                    acts = "—"
                rows.append(
                    "<tr><td><code>%s</code></td><td>%s</td><td>%s</td>"
                    "<td>%s</td><td>%s</td><td class=acts>%s</td></tr>"
                    % (_esc(iid), _esc(states.get(status, status)),
                       when(r["updated_at"]) if status == "approved" else "—",
                       _esc(r["platform"] or "—"), when(r["last_send"]), acts))
            table = ("<div class=tablewrap role=region tabindex=0"
                     " aria-label='Instalaciones'><table class=installs>"
                     "<thead><tr><th scope=col>ID</th><th scope=col>Estado</th>"
                     "<th scope=col>Aceptada</th><th scope=col>Plataforma</th>"
                     "<th scope=col>Último envío</th>"
                     "<th scope=col><span class=sr>Acción</span></th></tr></thead>"
                     "<tbody>%s</tbody></table></div>" % "".join(rows))
            more = (" Mostrando las %d más recientes." % DASHBOARD_MAX_IDENTITIES
                    if ident_total > len(identities) else "")
            meta = ("%d mostradas" % len(identities)
                    if ident_total > len(identities) else "%d entradas" % ident_total)
            nav = sort_nav("sort_install", _INSTALL_SORTS, "Instalaciones",
                           {"name": "Nombre", "recent": "Recientes"},
                           ("recent", "desc"))
            return block("Instalaciones (%d)" % ident_total, meta,
                         "%s%s"
                         "<p class=muted>Solo las aceptadas cuentan en las "
                         "estadísticas. Lo pendiente se queda en la app emisora "
                         "sin perderse. Fechas en la hora local de este equipo; "
                         "la plataforma es la del último envío.%s</p>"
                         % (nav, table, more))

        def backup_section():
            banner = ""
            if "imported" in query:
                def counted(key):
                    try:
                        value = int((query.get(key) or ["0"])[0])
                    except (TypeError, ValueError):
                        return 0
                    return max(0, min(value, 10 ** 9))
                banner = ("<p class=ok>Importación completada: %d lotes nuevos "
                          "(%d ya existentes), %d identidades nuevas y "
                          "pendientes (%d ya existentes), %d estadísticas "
                          "nuevas (%d ya existentes).</p>"
                          % (counted("bi"), counted("bs"), counted("ii"),
                             counted("is"), counted("si"), counted("ss")))
            form = ("<form class=importform method=post action='/api/sink-import'"
                    " enctype='multipart/form-data'>"
                    "%s"
                    "<label>Archivo JSON <input type=file name=backup"
                    " accept='.json,application/json'></label>"
                    "<label>o pega el contenido <textarea name=payload"
                    " rows=3></textarea></label>"
                    "<button>Importar (solo añade)</button></form>"
                    "<p class=muted>No sobrescribe lotes, estadísticas ni "
                    "estados de identidades existentes. Las identidades "
                    "importadas quedan pendientes de aprobación. Exporta antes "
                    "de importar.</p>" % csrf_field)
            return block("Copia de seguridad", "exportación e importación",
                         "<p><a class=btn href='/api/sink-export'>"
                         "Descargar copia (JSON)</a></p>"
                         "<p class=muted>Incluye lotes, identidades y "
                         "estadísticas del monitor. El fichero contiene "
                         "identificadores seudónimos y claves públicas: "
                         "trátalo como dato sensible.</p>"
                         + banner + form)

        theme = theme_of(self.headers.get("Cookie"))
        other = "claro" if theme == "oscuro" else "oscuro"
        params = {k: list(v) for k, v in query.items() if k != "tema"}
        params["tema"] = [other]
        theme_href = "/?" + urlencode(params, doseq=True)
        # Como en la web de documentación: el icono es el del tema actual y el
        # nombre accesible dice a cuál se cambia.
        theme_label = "Cambiar a tema %s" % other
        html = ("""<!doctype html><html lang=es data-tema=%s><head><meta charset=utf-8>
<meta name=viewport content='width=device-width,initial-scale=1'>
<meta name=color-scheme content='%s'>
<title>NeverRed · Telemetría beta</title>
<link rel=icon type='image/svg+xml' href='%s'>
<style>
:root{%s--radius:14px}
:root[data-tema=claro]{%s}
*{box-sizing:border-box}body{background:var(--bg);color:var(--text);
font-family:system-ui,-apple-system,sans-serif;margin:0}
.wrap{max-width:960px;margin:auto;padding:0 1.5em}
/* Dos bandas a todo el ancho, como la web de documentación: la barra con la
   marca y los enlaces, y la franja con los dos resplandores. */
header.topbar{border-bottom:1px solid var(--line);background:var(--bg)}
header.topbar .wrap{display:flex;align-items:center;gap:.8em 1em;flex-wrap:wrap;min-height:68px;padding-top:.6em;padding-bottom:.6em}
.brand{display:flex;align-items:center;gap:.7em;font-weight:600;font-size:1.1em}
.brand img{width:40px;height:40px;display:block;border-radius:10px}
.brand span{color:var(--accent)}
header.topbar nav{margin-left:auto;display:flex;align-items:center;gap:.5em;flex-wrap:wrap}
a.chip{display:inline-flex;align-items:center;min-height:38px;padding:0 .9em;border:1px solid var(--control);border-radius:8px;color:var(--text);text-decoration:none;font-size:.88em;font-weight:500}
a.chip:hover,a.chip:focus-visible{border-color:var(--accent);background:var(--panel2)}
a.chip.icon{width:38px;padding:0;justify-content:center;background:var(--panel)}
a.chip svg{width:18px;height:18px}
svg[aria-hidden]{fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
section.hero{position:relative;overflow:hidden;border-bottom:1px solid var(--line);padding:2em 0 2.2em}
section.hero::before,section.hero::after{content:"";position:absolute;pointer-events:none}
section.hero::before{top:-260px;left:-15%%;width:70%%;height:620px;background:radial-gradient(closest-side,rgba(139,147,255,.24),transparent)}
section.hero::after{bottom:-300px;right:-15%%;width:65%%;height:560px;background:radial-gradient(closest-side,rgba(192,132,252,.16),transparent)}
section.hero .wrap{position:relative}
section.hero h1{margin:.5em 0 1em;font-size:1.9em;letter-spacing:-.01em}
.badge{display:inline-flex;align-items:center;gap:.55em;padding:.35em .9em;border:1px solid var(--control);border-radius:999px;background:var(--panel);color:var(--muted);font-size:.8em;font-weight:600}
.badge i{width:8px;height:8px;border-radius:50%%;background:var(--green);box-shadow:0 0 0 4px color-mix(in srgb,var(--green) 22%%,transparent)}
main.wrap{padding-top:.3em;padding-bottom:1.5em}
.muted{color:var(--muted)}.ok{color:var(--green)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1em}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:1em}
.card .ico{display:grid;place-items:center;width:34px;height:34px;margin-bottom:.7em;border:1px solid var(--line);border-radius:9px;background:var(--panel2);color:var(--accent)}
.card .ico svg{width:18px;height:18px}
.card p{margin:0;color:var(--muted);font-size:.85em}
.card p.val{margin:0 0 .2em;font-size:1.8em;font-weight:bold;color:var(--accent)}
.card.warn p.val{color:var(--red)}.card.ok p.val{color:var(--green)}
form{display:inline}button,.btn{background:var(--panel2);color:var(--text);border:1px solid var(--control);border-radius:8px;padding:.3em .8em;cursor:pointer;font-size:.85em}
.btn{display:inline-block;text-decoration:none}
button:hover,.btn:hover,button:focus-visible,.btn:focus-visible{border-color:var(--accent)}
details.block{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);margin-top:1.2em}
details.block>summary{display:flex;align-items:center;gap:.55em;padding:1.1em 1.2em;cursor:pointer;list-style:none;border-radius:var(--radius)}
details.block>summary::-webkit-details-marker{display:none}
details.block>summary::marker{content:""}
details.block>summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
details.block>summary h2{margin:0;font-size:1.05em}
details.block>summary .meta{margin-left:auto;font-size:.8em}
details.block .chev{display:inline-block;color:var(--muted);transition:transform .15s}
details.block[open] .chev{transform:rotate(90deg)}
details.block>.body{padding:0 1.2em 1.2em}
@media (prefers-reduced-motion:reduce){details.block .chev{transition:none}}
.cols{display:flex;gap:2em;flex-wrap:wrap;align-items:flex-start}
.cols ul{list-style:none;padding:0;margin:.6em 0;font-size:.85em}
.cols li{margin:.25em 0;color:var(--muted)}.cols li strong{color:var(--text)}
.cols li{padding:.1em .4em;margin-left:-.4em;border-radius:6px}
.ranking{flex:1;min-width:260px}
.sortbar{display:flex;gap:.9em;flex-wrap:wrap;margin:0 0 .9em;font-size:.8em}
.sortbar a{color:var(--muted);text-decoration:none;border-bottom:1px dotted var(--line);padding-bottom:1px}
.sortbar a[aria-current=true]{color:var(--accent);border-bottom-color:var(--accent)}
.sortbar a:hover,.sortbar a:focus-visible{color:var(--text);border-bottom-color:var(--text)}
form.importform{display:block;margin-top:1em}
.importform label{display:block;margin:.6em 0;color:var(--muted);font-size:.85em}
.importform input[type=file],.importform textarea{display:block;width:100%%;margin-top:.35em;background:var(--panel2);color:var(--text);border:1px solid var(--control);border-radius:8px;padding:.5em;font:inherit}
.row{display:grid;grid-template-columns:170px 1fr 52px 56px;gap:.6em;align-items:center;padding:.28em .4em;margin:0 -.4em;border-radius:6px;font-size:.88em}
.row:hover{background:var(--panel2);box-shadow:inset 3px 0 0 var(--accent)}
svg.pie path,svg.pie circle,.cols li,.row{transition:opacity .15s}
@media (prefers-reduced-motion:reduce){svg.pie path,svg.pie circle,.cols li,.row{transition:none}}
.row .name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .num{text-align:right;font-variant-numeric:tabular-nums}
.row .pct{text-align:right;color:var(--muted)}
.bar{display:block;height:8px;background:var(--panel2);border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%%;border-radius:4px}
@media (max-width:560px){.row{grid-template-columns:minmax(0,1fr) auto auto}
.row .bar{grid-column:1/-1;order:1}}
.s1{fill:var(--s1);background:var(--s1)}.s2{fill:var(--s2);background:var(--s2)}
.s3{fill:var(--s3);background:var(--s3)}.s4{fill:var(--s4);background:var(--s4)}
.s5{fill:var(--s5);background:var(--s5)}.s6{fill:var(--s6);background:var(--s6)}
.s7{fill:var(--s7);background:var(--s7)}.s8{fill:var(--s8);background:var(--s8)}
.so{fill:var(--so);background:var(--so)}
svg.pie path,svg.pie circle{stroke:var(--panel);stroke-width:2;stroke-linejoin:round}
.sw{display:inline-block;width:12px;height:12px;border-radius:2px;vertical-align:-1px}
.sr{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.heatgroups{display:flex;flex-wrap:wrap;gap:1em 3em}
.heatgroup h3{margin:0 0 .6em;font-size:.95em}
figure.heat{margin:0 0 1em}
figure.heat figcaption{font-size:.8em;color:var(--muted);margin-bottom:.4em}
svg.heatmap{display:block;max-width:100%%;height:auto}
svg.heatmap text{fill:var(--muted);font-size:11px;font-family:inherit}
.l0{fill:var(--h0);background:var(--h0)}.l1{fill:var(--h1);background:var(--h1)}
.l2{fill:var(--h2);background:var(--h2)}.l3{fill:var(--h3);background:var(--h3)}
.l4{fill:var(--h4);background:var(--h4)}
.heatmap .vacio{fill:none;stroke:var(--line);stroke-dasharray:2 2}
figure.heat .peak{margin:.2em 0 0;font-size:.8em}
.heatnote{font-size:.85em}
.legend{display:flex;align-items:center;gap:4px;flex-wrap:wrap;font-size:.8em}
.legend i{display:inline-block;width:11px;height:11px;border-radius:2px}
.legend i.none{border:1px dashed var(--line)}
details.heatdata summary{cursor:pointer;color:var(--muted);font-size:.85em}
details.heatdata table{border-collapse:collapse;font-size:.8em;margin-top:.6em;font-variant-numeric:tabular-nums}
details.heatdata caption{text-align:left;color:var(--muted);padding-bottom:.3em}
details.heatdata th,details.heatdata td{padding:.15em .7em;text-align:right;border-bottom:1px solid var(--line)}
.tablewrap{overflow-x:auto}
.tablewrap:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
table.installs{width:100%%;border-collapse:collapse;font-size:.85em;margin-bottom:.6em}
table.installs th{text-align:left;color:var(--muted);font-weight:600;white-space:nowrap}
table.installs th,table.installs td{padding:.45em .6em;border-bottom:1px solid var(--line);vertical-align:middle}
table.installs td{white-space:nowrap}
table.installs code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.92em}
table.installs td.acts form+form{margin-left:.4em}
footer{margin-top:2em;color:var(--muted);font-size:.8em}
%s
</style></head><body>
<header class=topbar><div class=wrap>
<div class=brand><img src='%s' alt=''><span>NeverRed</span></div>
<nav aria-label='Enlaces'><a class=chip href='%s' target=_blank rel='noopener noreferrer'>GitHub<span class=sr> (se abre en otra pestaña)</span></a>
<a class=chip href='%s' target=_blank rel='noopener noreferrer'>Documentación<span class=sr> (se abre en otra pestaña)</span></a>
<a class='chip icon' href='%s' aria-label='%s' title='%s'>%s</a></nav></div></header>
<section class=hero><div class=wrap>
<p class=badge><i aria-hidden=true></i>Solo agregados · actualizado %s</p>
<h1>Telemetría beta</h1>
<div class=cards>
<div class=card><span class=ico>@@I_USERS@@</span><p class=val>%d</p><p>instalaciones totales</p></div>
<div class=card><span class=ico>@@I_DAY@@</span><p class=val>%d</p><p>pico en un día%s</p></div>
<div class=card><span class=ico>@@I_HOUR@@</span><p class=val>%d</p><p>pico en una hora%s</p></div>
<div class=card><span class=ico>@@I_FAIL@@</span><p class=val>%.2f</p><p>fallos medios por envío · %d envíos, %d fallos</p></div>
</div></div></section>
<main class=wrap>
%s%s%s%s%s%s
<footer>NeverRed · panel v%s · la telemetría beta solo contiene conteos por (instalación, día, hora, evento). Sin importes, textos ni identificadores.</footer>
</main></body></html>""" % (
            theme, "dark" if theme == "oscuro" else "light", APP_ICON_URI,
            THEME_DARK, THEME_LIGHT, PIE_HOVER_CSS,
            APP_ICON_URI, REPO_URL, DOCS_URL, _esc(theme_href),
            theme_label, theme_label, icon("moon" if theme == "oscuro" else "sun"),
            now_s,
            users,
            peak_day[1] if peak_day else 0,
            " · %s" % _esc(peak_day[0]) if peak_day else "",
            peak_hour[2] if peak_hour else 0,
            " · %s %sh" % (_esc(peak_hour[0]), _esc(peak_hour[1])) if peak_hour else "",
            mean, sends, fails,
            section("Funciones más empleadas",
                    [(r[0], r[1]) for r in by_event], "sort_event"),
            block("Uso por día del mes y por hora (UTC)", "acumulado",
                  activity_section_body(days, hours)),
            section("Versiones", [(r[0] or "?", r[1]) for r in by_version],
                    "sort_version"),
            section("Plataformas", [(r[0], r[1]) for r in by_platform],
                    "sort_platform"),
            ident_section(), backup_section(), PANEL_VERSION))
        # Los iconos se insertan después del formateo: sus atributos no llevan
        # %, pero así la plantilla no depende de ello.
        for mark, name in (("@@I_USERS@@", "users"), ("@@I_DAY@@", "calendar"),
                           ("@@I_HOUR@@", "clock"), ("@@I_FAIL@@", "alert")):
            html = html.replace(mark, icon(name), 1)
        return html.encode("utf-8")

    def _export(self):
        con = db()
        try:
            payload = export_payload(con)
        finally:
            con.close()
        body = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")
        name = time.strftime("neverred-sink-%Y%m%d-%H%M%S.json", time.gmtime())
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition",
                         "attachment; filename=\"%s\"" % name)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if not self._loopback_host() or not _tc.is_loopback_addr(self.client_address[0]):
            # Rutas de control local: ni DNS-rebinding (Host) ni un cliente de
            # red (IP) deben poder leerlas, aunque el sink se enlace a 0.0.0.0.
            return self._json(403, {"error": "Host o IP no válidos."})
        if path == "/api/sink-export":
            if not self._misma_origen():
                return self._json(403, {"error": "Solicitud cruzada rechazada."})
            return self._export()
        if path == "/api/sink-summary":
            con = db()
            rows = con.execute(
                "SELECT install_id, day, hour, event, count, version, platform"
                " FROM sink_batches ORDER BY day DESC, hour DESC, install_id, event").fetchall()
            stats = con.execute("SELECT * FROM sink_stats").fetchall()
            con.close()
            return self._json(200, {"batches": [dict(r) for r in rows],
                                    "stats": [dict(r) for r in stats],
                                    "panel_version": PANEL_VERSION,
                                    "csrf": csrf_issue()})
        if path != "/":
            return self._json(404, {"error": "Ruta no encontrada."})
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        if "tema" in query:
            # Guarda el tema y vuelve al panel sin el parámetro (el resto de la
            # URL, como el orden de las listas, se conserva).
            value = str((query.get("tema") or [""])[0])
            rest = {k: v for k, v in query.items() if k != "tema"}
            self.send_response(303)
            if value in THEMES:
                self.send_header("Set-Cookie", "%s=%s; Path=/; Max-Age=31536000;"
                                 " HttpOnly; SameSite=Strict" % (THEME_COOKIE, value))
            self.send_header("Location", "/" + ("?" + urlencode(rest, doseq=True)
                                                 if rest else ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        body = self._dashboard()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)


def main():
    import argparse
    if not TOKEN:
        print("[sink] Sin NEVERRED_SINK_TOKEN: solo ingesta firmada (emparejamiento).")
    ap = argparse.ArgumentParser(description="Receptor de telemetría NeverRed.")
    ap.add_argument("--host", default=os.environ.get("SINK_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("SINK_PORT", "8140")))
    args = ap.parse_args()
    init_db()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("Sink en http://%s:%d  (BD: %s)" % (args.host, args.port, DB_PATH))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nApagando sink.")


if __name__ == "__main__":
    main()
