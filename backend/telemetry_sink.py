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
import codecs
import csv
import datetime
import email.message
import email.parser
import hmac
import io
import itertools
import json
import math
import os
import re
import secrets
import shutil
import socketserver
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
    # País aproximado de cada instalación (2.15.0): el último que dedujo el
    # relay público de la IP de un envío. Solo el código, nunca la IP.
    con.execute(
        """CREATE TABLE IF NOT EXISTS sink_countries (
               install_id TEXT PRIMARY KEY,
               country TEXT NOT NULL,
               updated_at INTEGER NOT NULL)""")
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
             "el panel o con GET /api/sink-csrf.")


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


def _store_country(con, install_id, country, now):
    """Guarda el país de la instalación si el relay lo ha deducido."""
    if isinstance(country, str) and _tc.COUNTRY_RE.match(country):
        con.execute("INSERT INTO sink_countries (install_id, country, updated_at)"
                    " VALUES (?,?,?) ON CONFLICT(install_id) DO UPDATE SET"
                    " country=excluded.country, updated_at=excluded.updated_at",
                    (install_id, country, now))


def _store_aggregates(con, body, now, country=None):
    """Guarda un lote validado. Devuelve nº de grupos guardados: los eventos
    que este monitor no conoce (de una app más nueva) se descartan."""
    version = str(body.get("version") or "")[:16]
    platform = _norm_platform(body.get("platform") or "")
    known = _tc.known_aggregates(body["aggregates"])
    for a in known:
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
    _store_country(con, body["install_id"], country, now)
    con.commit()
    return len(known)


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
# Las que se pueden quitar: si la instalación es de verdad, su app lo vuelve a pedir
# al minuto. Las que ya tienen datos, como las de una copia importada, no se tocan.
WAITING_SQL = (" FROM sink_identities WHERE status = 'pending' AND install_id NOT IN"
               " (SELECT install_id FROM sink_batches)")
# El panel es local y de consulta: no necesita cargar todas las instalaciones.
DASHBOARD_MAX_IDENTITIES = 100
# Actualizador automático (monitor_update.py): deja junto a los módulos la
# versión instalada y la última comprobación. Sin esos ficheros, no está
# instalado. Verde si la última comprobación fue bien y hace menos de dos
# intervalos (6 h) con margen.
UPDATE_DIR = os.path.dirname(os.path.abspath(__file__))
UPDATE_STALE_SECONDS = 13 * 3600
UPDATE_OK = ("up-to-date", "recorded", "updated", "available")
UPDATE_PROBLEMS = {
    "fetch-failed": "sin conexión con GitHub",
    "rejected": "versión rechazada",
    "skipped-failed": "hay una versión que no se pudo instalar",
    "rolled-back": "la última versión no arrancó",
    "tag-moved": "bloqueado: una etiqueta cambió",
}
# Copia de seguridad del monitor (fase 3 de 2.9.1). El número de formato se
# sube solo si cambia el contrato del JSON de forma incompatible.
EXPORT_FORMAT = "neverred-sink"
EXPORT_FORMAT_VERSION = 1
CHUNK = 256 * 1024
# Importación: la copia no tiene tope, porque se lee por partes (D-154). Lo tienen cada fila, o
# cada campo que no es una lista, y lo que se pega sin fichero, que va en memoria.
IMPORT_ROW_MAX = 64 * 1024
IMPORT_PASTE_MAX = 8 * 1024 * 1024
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
    Con el teclado, las filas se enfocan (Tab) y el foco resalta igual.
    Los navegadores sin :has() muestran el panel igual, sin resaltado.
    """
    rules = [".cols:has(.row:hover) .row:not(:hover){opacity:.4}",
             ".cols:has(.row:focus) .row:not(:focus){opacity:.4}"]
    for cls in ["s%d" % n for n in range(1, PIE_SLOTS + 1)] + ["so"]:
        rules.append(".cols:has([data-s=%s]:hover) svg.pie [data-s]:not([data-s=%s]),"
                     ".cols:has(.row[data-s=%s]:focus) svg.pie [data-s]:not([data-s=%s])"
                     "{opacity:.25}" % (cls, cls, cls, cls))
        rules.append(".cols:has([data-s=%s]:hover) li[data-s]:not([data-s=%s]),"
                     ".cols:has(.row[data-s=%s]:focus) li[data-s]:not([data-s=%s]),"
                     ".cols:has(svg.pie [data-s=%s]:hover,li[data-s=%s]:hover)"
                     " .row:not([data-s=%s]){opacity:.4}"
                     % (cls, cls, cls, cls, cls, cls, cls))
        rules.append(".cols:has(.row[data-s=%s]:focus) li[data-s=%s]{background:var(--panel2);"
                     "color:var(--text);box-shadow:inset 3px 0 0 var(--accent)}" % (cls, cls))
        rules.append(".cols:has([data-s=%s]:hover) li[data-s=%s],"
                     ".cols:has(svg.pie [data-s=%s]:hover,li[data-s=%s]:hover)"
                     " .row[data-s=%s]{background:var(--panel2);color:var(--text);"
                     "box-shadow:inset 3px 0 0 var(--accent)}"
                     % (cls, cls, cls, cls, cls))
    return "\n".join(rules)


PIE_HOVER_CSS = _pie_hover_css()


ADOPT_SLOTS = PIE_SLOTS - 1  # versiones con color propio; el resto, «Otras»


def _adopt_hover_css():
    """Resaltado en «Adopción de versiones», sin JS, como en las tartas.

    - Sobre una franja del gráfico (cada día tiene un tramo por versión) o un
      elemento de la leyenda: se resaltan su leyenda y sus filas de «Velocidad
      de adopción» (todas las de «Otras»); el resto de franjas, filas y
      elementos de la leyenda se oscurece.
    - Sobre una fila (o con el foco en ella, Tab): se resaltan esa fila, su
      franja y su leyenda; el resto se oscurece.
    Una versión de la tabla sin franja en el periodo se oscurece siempre."""
    rules = [".adopt:has(tr.v:hover) tr.v:not(:hover),"
             ".adopt:has(tr.v:focus) tr.v:not(:focus){opacity:.4}"]
    for cls in ["s%d" % n for n in range(1, ADOPT_SLOTS + 1)] + ["so"]:
        over = (".adopt:has(svg.chart [data-s=%s]:hover,li[data-s=%s]:hover)" % (cls, cls))
        row = (".adopt:has(tr.v[data-s=%s]:hover)" % cls,
               ".adopt:has(tr.v[data-s=%s]:focus)" % cls)
        rules.append(",".join("%s svg.chart .band:not([data-s=%s])" % (sel, cls)
                              for sel in (over,) + row) + "{opacity:.25}")
        rules.append(",".join("%s li[data-s]:not([data-s=%s])" % (sel, cls)
                              for sel in (over,) + row)
                     + ",%s tr.v:not([data-s=%s]){opacity:.4}" % (over, cls))
        rules.append(",".join("%s li[data-s=%s]" % (sel, cls) for sel in (over,) + row)
                     + ",%s tr.v[data-s=%s]{background:var(--panel2);color:var(--text);"
                       "box-shadow:inset 3px 0 0 var(--accent)}" % (over, cls))
    return "\n".join(rules)


ADOPT_HOVER_CSS = _adopt_hover_css()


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
# Mapa por país: el gris de los que no tienen instalaciones y cinco tramos de frío a caliente,
# como en un mapa del tiempo. Con daltonismo también se distinguen todos: la menor diferencia
# entre dos es 11,2 en oscuro y 11,4 en claro (ΔE en OKLab × 100).
MAP_COLORS = ("#36414f", "#3b7de0", "#35b3c4", "#f0cf4f", "#f2903a", "#e8413c")
MAP_COLORS_LIGHT = ("#d3dae2", "#2b62cf", "#2a9fb5", "#e3aa12", "#e06a1c", "#b5101f")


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
# «alert» y «bell», de Feather (MIT); «sun» y «repeat», de Lucide (ISC): ver AVISOS.md.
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
    "userplus": "<circle cx=9 cy=8 r=4 /><path d='M2 21v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1'/>"
                "<path d='M19 8v6M16 11h6'/>",
    "repeat": "<path d='M17 2l4 4-4 4'/><path d='M3 11v-1a4 4 0 0 1 4-4h14'/>"
              "<path d='M7 22l-4-4 4-4'/><path d='M21 13v1a4 4 0 0 1-4 4H3'/>",
    "pulse": "<path d='M3 12h4l3-8 4 16 3-8h4'/>",
    "bell": "<path d='M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9'/><path d='M10.3 21a1.9 1.9 0 0 0 3.4 0'/>",
}


def icon(name):
    return "<svg viewBox='0 0 24 24' aria-hidden=true focusable=false>%s</svg>" % ICONS[name]


# Navegación sin recargar la página. Es una mejora por encima: los enlaces del
# panel son enlaces normales y, sin JavaScript (o si algo falla), cada clic
# recarga la página como siempre. Con él, un clic en un enlace del propio panel
# (periodo, orden, medida, tema) pide la página nueva y sustituye solo la barra
# de enlaces, la cabecera y el contenido: se conservan la posición, las fichas
# plegadas y el foco, y la URL cambia igual (Atrás y Adelante funcionan). No
# toca las descargas (/api/…), los enlaces externos ni los formularios, que
# siguen siendo envíos normales con su token anti-CSRF.
PANEL_SCRIPT = """<script>
(() => {
  if (!window.fetch || !window.DOMParser || !history.pushState) return;
  const PARTS = ['header.topbar nav', 'section.hero', 'main'];
  const live = document.getElementById('nr-live');
  let busy = null;

  // El foco vuelve al enlace en la misma posición dentro de su zona (la ficha,
  // la cabecera o la barra), aunque cambie el número de enlaces de la página.
  function zoneOf(el) {
    const zone = el.closest('details.block, section.hero, header.topbar nav');
    if (!zone) return null;
    const title = zone.matches('details.block') ? zone.querySelector('summary h2').textContent
                                                 : zone.tagName;
    return {title, index: [...zone.querySelectorAll('a[href]')].indexOf(el)};
  }

  function findZone(spot) {
    for (const zone of document.querySelectorAll('details.block, section.hero, header.topbar nav')) {
      const title = zone.matches('details.block') ? zone.querySelector('summary h2').textContent
                                                   : zone.tagName;
      if (title === spot.title) return zone.querySelectorAll('a[href]')[spot.index] || null;
    }
    return null;
  }

  function keyOf(d) {
    const block = d.closest('details.block');
    const title = block ? block.querySelector('summary h2').textContent : '';
    return title + '|' + (d === block ? '' : d.querySelector('summary').textContent);
  }

  async function go(url, push) {
    const ctrl = new AbortController();
    if (busy) busy.abort();
    busy = ctrl;
    document.documentElement.setAttribute('aria-busy', 'true');
    const active = document.activeElement;
    const spot = active && active.matches('a[href]') ? zoneOf(active) : null;
    const closed = new Set([...document.querySelectorAll('details')]
      .filter(d => !d.open && d.querySelector('summary')).map(keyOf));
    const opened = new Set([...document.querySelectorAll('details')]
      .filter(d => d.open && d.querySelector('summary')).map(keyOf));
    try {
      const res = await fetch(url, {credentials: 'same-origin', signal: ctrl.signal,
                                    headers: {Accept: 'text/html'}});
      const type = res.headers.get('Content-Type') || '';
      if (!res.ok || !type.startsWith('text/html')) throw new Error('respuesta');
      const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
      const fresh = PARTS.map(sel => doc.querySelector(sel));
      if (fresh.some(n => !n)) throw new Error('estructura');
      PARTS.forEach((sel, i) => document.querySelector(sel).replaceWith(
        document.importNode(fresh[i], true)));
      const theme = doc.documentElement.getAttribute('data-tema');
      if (theme) document.documentElement.setAttribute('data-tema', theme);
      const scheme = doc.querySelector('meta[name=color-scheme]');
      const mine = document.querySelector('meta[name=color-scheme]');
      if (scheme && mine) mine.content = scheme.content;
      document.querySelectorAll('details').forEach(d => {
        if (!d.querySelector('summary')) return;
        const k = keyOf(d);
        if (closed.has(k)) d.open = false;
        else if (opened.has(k)) d.open = true;
      });
      // El tema vuelve a la misma URL: no se añade una entrada vacía al historial.
      if (push && res.url !== location.href) history.pushState(null, '', res.url);
      const target = spot && findZone(spot);
      if (target) target.focus({preventScroll: true});
      if (live) live.textContent = 'Panel actualizado.';
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      location.href = url;
    } finally {
      if (busy === ctrl) {
        busy = null;
        document.documentElement.removeAttribute('aria-busy');
      }
    }
  }

  document.addEventListener('click', e => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey ||
        e.shiftKey || e.altKey) return;
    const a = e.target.closest('a[href]');
    if (!a || a.target || a.hasAttribute('download')) return;
    const u = new URL(a.href, location.href);
    if (u.origin !== location.origin || u.pathname !== '/') return;
    if (u.hash && u.search === location.search) return;
    e.preventDefault();
    go(u.href, true);
  });
  window.addEventListener('popstate', () => go(location.href, false));
})();
</script>"""


def _theme_vars(heat, pie, world, base):
    return (base + "".join("--h%d:%s;" % (i, c) for i, c in enumerate(heat))
            + "".join("--m%d:%s;" % (i, c) for i, c in enumerate(world))
            + "".join("--s%d:%s;" % (i + 1, c) for i, c in enumerate(pie[:-1]))
            + "--so:%s;" % pie[-1])


# --control es el borde de botones y campos: al menos 3:1 sobre los dos fondos
# de cada tema (WCAG 1.4.11); --line es solo decorativo.
THEME_DARK = _theme_vars(HEAT_COLORS, PIE_COLORS, MAP_COLORS, (
    "--bg:#0e1116;--panel:#171c24;--panel2:#1f2631;--text:#eef2f7;"
    "--muted:#9aa5b4;--line:#2a3340;--control:#6b7686;--green:#22c55e;--red:#ef4444;"
    "--amber:#f59e0b;--accent:#38bdf8;"))
THEME_LIGHT = _theme_vars(HEAT_COLORS_LIGHT, PIE_COLORS_LIGHT, MAP_COLORS_LIGHT, (
    "--bg:#f6f8fa;--panel:#ffffff;--panel2:#eef1f5;--text:#1f2328;"
    "--muted:#59636e;--line:#d1d9e0;--control:#7a8491;--green:#187733;--red:#cf222e;"
    "--amber:#9a6700;--accent:#0969da;"))


def _read_update_file(name):
    try:
        with open(os.path.join(UPDATE_DIR, name), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _fmt_local(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return None


def monitor_version():
    """Versión instalada ("1.1.2"), de monitor-version.json; None sin actualizador."""
    m = re.match(r"^monitor-v(\d+\.\d+\.\d+)$",
                 str(_read_update_file("monitor-version.json").get("tag") or ""))
    return m.group(1) if m else None


def update_badge(now=None):
    """Píldora de la cabecera: versiones, última comprobación e instalación."""
    ver = _read_update_file("monitor-version.json")
    check = _read_update_file("monitor-update-state.json").get("last_check")
    check = check if isinstance(check, dict) else {}
    if not ver and not check:
        return ("<p class='badge upd upd-off'><i aria-hidden=true></i>"
                "Actualización automática no instalada</p>")
    version = monitor_version()
    parts = ["Monitor " + ("v" + version if version else "sin versión")]
    state = "ok"
    when = _fmt_local(check.get("at")) if check.get("at") else None
    if when:
        result = str(check.get("result") or "")
        parts.append("comprobado " + when)
        if result not in UPDATE_OK:
            state = "warn"
            parts[-1] += " (%s)" % _esc(UPDATE_PROBLEMS.get(result, "con error"))
        else:
            age = ((now or datetime.datetime.now())
                   - datetime.datetime.fromisoformat(str(check["at"]))).total_seconds()
            if age > UPDATE_STALE_SECONDS:
                state = "warn"
                parts[-1] += " (hace más de 13 h)"
    else:
        state = "warn"
        parts.append("sin comprobar aún")
    installed = _fmt_local(ver.get("installed_at")) if ver.get("installed_at") else None
    if installed:
        parts.append("instalado " + installed)
    return "<p class='badge upd upd-%s'><i aria-hidden=true></i>%s</p>" % (
        state, " · ".join(parts))


def country_table_note():
    """Qué tabla de países usa el relay y, si no la tiene o no se renueva, por
    qué (D-144). La carga el relay (relay-state.json) y la baja el actualizador."""
    relay = _read_update_file("relay-state.json")
    table = _read_update_file("monitor-update-state.json").get("countries")
    table = table if isinstance(table, dict) else {}
    if relay.get("ranges"):
        try:
            date = datetime.date.fromtimestamp(relay.get("date")).strftime("%d/%m/%Y")
        except (TypeError, ValueError, OverflowError, OSError):
            date = "fecha desconocida"
        parts = ["Tabla de países del relay: fichero del %s (<a href='https://db-ip.com' target=_blank "
                 "rel='noopener noreferrer'>IP Geolocation by DB-IP<span class=sr> (se abre en "
                 "otra pestaña)</span></a>)." % date]
    elif table.get("month"):
        parts = ["La tabla de países ya está descargada: el relay la lee con el próximo envío "
                 "que reciba."]
    else:
        parts = ["El relay no tiene la tabla de países, así que no puede saber el de nadie. La "
                 "descarga el actualizador automático, que pasa cada 6 horas."]
    error = table.get("error")
    if isinstance(error, dict):
        parts.append("No se pudo renovar (%s): %s." % (_fmt_local(error.get("at")) or "sin fecha",
                                                      _esc(error.get("reason"))))
    if relay:
        parts.append("Las conexiones de tu red privada cuentan como %s." % _esc(relay["local"])
                     if relay.get("local") else
                     "Las conexiones de tu red privada no tienen país: se elige con "
                     "<code>NEVERRED_RELAY_LOCAL_COUNTRY</code>.")
    return " ".join(parts)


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
    rows = con.execute("SELECT day, COUNT(DISTINCT install_id), " + USAGE_COUNT
                       + " FROM sink_batches GROUP BY day").fetchall()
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
            " " + USAGE_COUNT + " AS n FROM sink_batches GROUP BY hour, day, install_id)"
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


def activity_section_body(days, hours, weekdays=None, peak_day=None, peak_hour=None):
    """Cuerpo de la ficha de uso: por instalaciones activas y por eventos,
    cada uno con el mes (15 + 16), la semana (7) y las horas (12 × 2);
    leyenda, picos y tabla."""
    weekdays = weekdays or [{"wd": i, "times": 0, "installs": 0, "events": 0}
                            for i in range(7)]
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

    def week_figure(key, noun):
        cells = []
        for c in weekdays:
            name = WEEKDAYS[c["wd"]]
            if not c["times"]:
                cells.append((name, None, "%s: no hubo ninguno en el periodo" % name))
                continue
            v = c[key] / c["times"]
            cells.append((name, v, "%s: %s %s de media (%d %s)"
                          % (name, _num(round(v, 1)), noun, c["times"],
                             "vez" if c["times"] == 1 else "veces")))
        best = peak(cells, key)
        summary = ("Más uso: %s, con %s de media." % (best[0], _num(round(best[1], 1)))
                   if best else "Sin actividad.")
        return ("Día de la semana", "Día de la semana · %s" % noun, cells, (7,),
                ("lun",), summary)

    groups = []
    for heading, key, noun in (("Instalaciones activas", "installs", "instalaciones activas"),
                               ("Eventos", "events", "eventos")):
        figs = []
        for caption, label, cells, row_sizes, row_labels, summary in (
                month_figure(key, noun), week_figure(key, noun), hour_figure(key, noun)):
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
    week_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td></tr>"
        % (WEEKDAYS[c["wd"]],
           "—" if not c["times"] else _num(round(c["installs"] / c["times"], 1)),
           "—" if not c["times"] else _num(round(c["events"] / c["times"], 1)),
           c["times"]) for c in weekdays)
    hour_rows = "".join(
        "<tr><td>%02d</td><td>%d</td><td>%d</td></tr>"
        % (c["hour"], c["installs"], c["events"]) for c in hours)
    tables = ("<details class=heatdata><summary>Ver los valores</summary>"
              "<div class=cols><table><caption>Por día del mes (media)</caption>"
              "<tr><th scope=col>Día</th><th scope=col>Instalaciones</th><th scope=col>Eventos</th>"
              "<th scope=col>Meses</th></tr>"
              "%s</table><table><caption>Por día de la semana (media)</caption>"
              "<tr><th scope=col>Día</th><th scope=col>Instalaciones</th><th scope=col>Eventos</th>"
              "<th scope=col>Veces</th></tr>%s</table>"
              "<table><caption>Por hora UTC (total)</caption>"
              "<tr><th scope=col>Hora</th><th scope=col>Instalaciones</th>"
              "<th scope=col>Eventos</th></tr>%s</table>"
              "</div></details>" % (day_rows, week_rows, hour_rows))
    note = ("<p class='muted heatnote'>Acumulado de todos los datos recibidos, en fecha y hora "
            "UTC. Una instalación activa cuenta una vez por cada día (u hora) en "
            "que usó la app; los eventos suman todo lo que hizo. Cada día del mes "
            "es la media de los meses en que existió: así el 29, el 30 y el 31 "
            "no salen perdiendo.</p>")
    peaks = ""
    if peak_day:
        peaks = ("<div class=tiles><div><p class=val>%d</p><p>pico en un día · %s</p></div>"
                 "%s</div>"
                 % (peak_day[1], _esc(_date(peak_day[0]).strftime("%d/%m/%Y")),
                    "<div><p class=val>%d</p><p>pico en una hora · %s, %s h UTC</p></div>"
                    % (peak_hour[2], _esc(_date(peak_hour[0]).strftime("%d/%m/%Y")),
                       _esc(peak_hour[1])) if peak_hour else ""))
    return "".join(parts) + legend + note + peaks + tables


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


def _clean_batch(n, row):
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
    return (iid, day, hour, event, count, version, _norm_platform(platform),
            _import_int(row.get("updated_at", 0), "updated_at", _IMPORT_TS_MAX))


def _clean_identity(n, row):
    if not isinstance(row, dict):
        raise ValueError("Identidad inválida en la fila %d." % n)
    iid = row.get("install_id")
    if not isinstance(iid, str) or not _tc.INSTALL_ID_RE.match(iid):
        raise ValueError("install_id inválido en la identidad %d." % n)
    pubkey = row.get("pubkey", "")
    if not isinstance(pubkey, str) or (pubkey and not _tc.PUBKEY_RE.match(pubkey)):
        raise ValueError("Clave pública inválida en la identidad %d." % n)
    if row.get("status", "pending") not in _IMPORT_STATUSES:
        raise ValueError("Estado inválido en la identidad %d." % n)
    # Nunca se restaura approved/rejected: la aprobación es manual.
    return (iid, pubkey, "pending",
            _import_int(row.get("first_seen", 0), "first_seen", _IMPORT_TS_MAX),
            _import_int(row.get("updated_at", 0), "updated_at", _IMPORT_TS_MAX))


def _clean_stat(n, row):
    if not isinstance(row, dict):
        raise ValueError("Estadística inválida en la fila %d." % n)
    iid = row.get("install_id")
    if not isinstance(iid, str) or not _tc.INSTALL_ID_RE.match(iid):
        raise ValueError("install_id inválido en las estadísticas %d." % n)
    return (iid,
            _import_int(row.get("total_sends", 0), "total_sends", 10 ** 12),
            _import_int(row.get("total_fails", 0), "total_fails", 10 ** 12),
            _import_text(row.get("version", ""), "version", 16),
            _import_int(row.get("updated_at", 0), "updated_at", _IMPORT_TS_MAX))


# Listas de la copia: {nombre: (tabla, columnas, comprobación de una fila)}.
BACKUP = {
    "batches": ("sink_batches", "install_id, day, hour, event, count, version, platform,"
                " updated_at", _clean_batch),
    "identities": ("sink_identities", "install_id, pubkey, status, first_seen, updated_at",
                   _clean_identity),
    "stats": ("sink_stats", "install_id, total_sends, total_fails, version, updated_at",
              _clean_stat),
}


def write_backup(con, out):
    """Copia completa y determinista del monitor, sin tokens ni secretos, escrita en `out` fila
    a fila: con los datos de años ocupaba más de 1 GB de memoria (D-154)."""
    con.execute("BEGIN")  # todo, del mismo instante
    head = {"format": EXPORT_FORMAT,
            "format_version": EXPORT_FORMAT_VERSION,
            "monitor_version": monitor_version(),
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "counts": {key: con.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
                       for key, (table, _, _) in BACKUP.items()}}
    out.write(json.dumps(head, ensure_ascii=False, indent=1)[:-2].encode("utf-8"))
    for key, (table, columns, _) in BACKUP.items():
        out.write((',\n "%s": [' % key).encode("utf-8"))
        mark = "\n  "
        for row in con.execute("SELECT %s FROM %s ORDER BY 1, 2, 3, 4" % (columns, table)):
            out.write((mark + json.dumps(dict(row), ensure_ascii=False)).encode("utf-8"))
            mark = ",\n  "
        out.write(b"\n ]")
    out.write(b"\n}\n")
    con.rollback()


class BackupReader:
    """Lee y comprueba una copia fila a fila. `chunks` son sus bytes, por trozos."""
    ERROR = "El archivo no es una copia del monitor, o está incompleto."
    SPACES = re.compile(r"[ \t\n\r]*")

    def __init__(self, chunks):
        self.chunks, self.more = iter(chunks), True
        self.decoder = codecs.getincrementaldecoder("utf-8-sig")()
        self.text, self.at = "", 0
        self.scan = json.JSONDecoder().raw_decode
        self.fields, self.rows_read = {}, {}

    def _fill(self):
        chunk = next(self.chunks, None)
        self.more = chunk is not None
        try:
            self.text = self.text[self.at:] + self.decoder.decode(chunk or b"", not self.more)
        except UnicodeDecodeError:
            raise ValueError(self.ERROR)
        self.at = 0

    def _peek(self):
        """El siguiente carácter que no es un espacio; vacío al final."""
        while True:
            self.at = self.SPACES.match(self.text, self.at).end()
            if self.at < len(self.text) or not self.more:
                return self.text[self.at:self.at + 1]
            self._fill()

    def _mark(self, expected):
        found = self._peek()
        if not found or found not in expected:
            raise ValueError(self.ERROR)
        self.at += 1
        return found

    def _value(self):
        self._peek()
        while True:
            try:
                value, end = self.scan(self.text, self.at)
                if end < len(self.text) or not self.more:  # si no, un número podría seguir
                    self.at = end
                    return value
            except (ValueError, RecursionError):
                if not self.more:
                    raise ValueError(self.ERROR)
            if len(self.text) - self.at > IMPORT_ROW_MAX:
                raise ValueError(self.ERROR)
            self._fill()

    def rows(self):
        """Da (lista, fila limpia). Al acabar, la copia entera es válida."""
        if self._peek() != "{":
            raise ValueError("La copia no es un objeto JSON.")
        self._mark("{")
        mark = "," if self._peek() != "}" else self._mark("}")
        while mark == ",":
            key = self._value()
            if not isinstance(key, str) or key in self.fields or key in self.rows_read:
                raise ValueError(self.ERROR)
            self._mark(":")
            if key in BACKUP:
                yield from self._list(key)
            else:
                self.fields[key] = self._value()
                self._check_format(key)
            mark = self._mark(",}")
        if self._peek():
            raise ValueError(self.ERROR)
        self._check_format("format")
        self._check_format("format_version")
        for key in BACKUP:
            if key not in self.rows_read:
                raise ValueError("Falta la lista %s." % key)
        counts = self.fields.get("counts")
        if counts is not None and not isinstance(counts, dict):
            raise ValueError("Contadores de copia inválidos.")
        if any(n != (counts or {}).get(key, n) for key, n in self.rows_read.items()):
            raise ValueError("Los contadores de la copia no coinciden.")

    def _check_format(self, key):
        value = self.fields.get(key)
        if key == "format" and value != EXPORT_FORMAT:
            raise ValueError("Formato de copia no reconocido.")
        if key == "format_version" and (value != EXPORT_FORMAT_VERSION or isinstance(value, bool)):
            raise ValueError("Versión de formato de copia no soportada.")

    def _list(self, key):
        if self._peek() != "[":
            raise ValueError("Falta la lista %s." % key)
        self._mark("[")
        clean, n = BACKUP[key][2], 0
        mark = "," if self._peek() != "]" else self._mark("]")
        while mark == ",":
            n += 1
            yield key, clean(n, self._value())
            mark = self._mark(",]")
        self.rows_read[key] = n


def stage_import(con, chunks):
    """Comprueba la copia entera y deja sus filas en tablas temporales de `con`, que SQLite lleva
    al disco. En las del monitor no se escribe nada. Devuelve los demás campos de la copia."""
    insert = {}
    for schema in ("main", "temp"):  # el SQLite de macOS llena antes 80 MB de memoria
        con.execute("PRAGMA %s.cache_spill = 500" % schema)
    for key, (table, columns, _) in BACKUP.items():
        con.execute("CREATE TEMP TABLE new_%s AS SELECT %s FROM %s WHERE 0" % (key, columns, table))
        insert[key] = "INSERT INTO new_%s VALUES (%s)" % (key, ",".join("?" * len(columns.split(","))))
    reader = BackupReader(chunks)
    for key, group in itertools.groupby(reader.rows(), lambda found: found[0]):
        con.executemany(insert[key], (row for _, row in group))
    con.commit()
    return reader.fields


def apply_import(con):
    """Añade lo que dejó stage_import, todo o nada: lo existente manda y no se sobrescribe."""
    result = {"inserted": {}, "skipped": {}}
    con.execute("BEGIN IMMEDIATE")
    try:
        for key, (table, columns, _) in BACKUP.items():
            total = con.execute("SELECT COUNT(*) FROM new_" + key).fetchone()[0]
            added = con.execute("INSERT INTO %s (%s) SELECT %s FROM new_%s WHERE true"
                                " ON CONFLICT DO NOTHING" % (table, columns, columns, key)).rowcount
            result["inserted"][key], result["skipped"][key] = added, total - added
        con.commit()
    except Exception:
        con.rollback()
        raise
    return result


def _chunks(f, start, end):
    """El trozo de `f` entre dos posiciones, por partes."""
    while start < end:
        f.seek(start)
        chunk = f.read(min(CHUNK, end - start))
        if not chunk:
            return
        start += len(chunk)
        yield chunk


def _find(f, what, start):
    """Posición de `what` en `f` a partir de `start`, o -1."""
    tail = b""
    f.seek(start)
    while True:
        chunk = f.read(CHUNK)
        if not chunk:
            return -1
        data = tail + chunk
        at = data.find(what)
        if at >= 0:
            return start - len(tail) + at
        start += len(chunk)
        tail = data[1 - len(what):]


def multipart_fields(f, ctype):
    """Da (campo, inicio, fin) de cada parte de un formulario multipart guardado en `f`, sin
    cargar el fichero que lleva dentro. Si no se entiende, ValueError al llegar ahí."""
    msg = email.message.Message()
    msg["Content-Type"] = ctype.replace("\r", "").replace("\n", "")
    boundary = msg.get_param("boundary")
    if not isinstance(boundary, str) or not boundary.isascii():
        raise ValueError("Formulario inválido.")
    mark = b"\r\n--" + boundary.encode("ascii")
    f.seek(0)
    at = len(mark) - 2 if f.read(len(mark) - 2) == mark[2:] else -1  # la primera, sin salto delante
    seen = set()
    while at >= 0 and len(seen) < 10:
        f.seek(at)
        if f.read(2) == b"--":
            return
        head = _find(f, b"\r\n\r\n", at)
        end = _find(f, mark, head + 4) if 0 <= head - at <= IMPORT_ROW_MAX else -1
        if end < 0:
            break
        f.seek(at)
        part = email.parser.BytesHeaderParser().parsebytes(f.read(head - at).lstrip())
        name = part.get_param("name", header="content-disposition")
        if not isinstance(name, str) or not name or name in seen:
            break
        seen.add(name)
        yield name, head + 4, end
        at = end + len(mark)
    raise ValueError("Formulario inválido.")


def form_token(f, ctype):
    """El token CSRF de un formulario del que puede faltar el final, o vacío si no está."""
    try:
        for name, start, end in multipart_fields(f, ctype):
            if name == "csrf":
                return b"".join(_chunks(f, start, min(end, start + 200))).decode("latin-1")
    except ValueError:
        pass
    return ""


def open_import(f, kind, ctype):
    """(token CSRF, trozos de la copia) de un cuerpo ya guardado en `f`."""
    size = f.seek(0, os.SEEK_END)
    if kind == "application/json":
        return "", _chunks(f, 0, size)
    if kind == "multipart/form-data":
        found = {name: (start, end) for name, start, end in multipart_fields(f, ctype) if end > start}
        if not found.get("backup") and not found.get("payload"):
            raise ValueError("Falta el fichero de copia.")
        return form_token(f, ctype), _chunks(f, *(found.get("backup") or found["payload"]))
    if size > IMPORT_PASTE_MAX:
        raise ValueError("Es demasiado para pegarlo: envía el fichero.")
    f.seek(0)
    body = dict(parse_qsl(f.read().decode("utf-8", "replace"), keep_blank_values=True))
    if not body.get("payload"):
        raise ValueError("Falta el contenido de la copia.")
    return body.get("csrf") or "", [body["payload"].encode("utf-8")]


# ---------------- Métricas del panel (solo con los datos que ya llegan) ------
#
# Todo sale de sink_batches (instalación, día, hora UTC, evento, recuento,
# versión, plataforma, hora de recepción) y sink_stats (envíos y fallos
# acumulados). Nada de esto pide cambios en la app ni en el contrato.

PERIODS = (("7", "7 días"), ("30", "30 días"), ("90", "90 días"), ("todo", "Todo"))
PERIOD_DEFAULT = "30"
# Con menos instalaciones que esto, una cohorte sale atenuada: una sola
# instalación mueve mucho el porcentaje. No se ocultan porque quien ve el panel
# ya ve la actividad de cada instalación en su tabla.
COHORT_MIN = 5
COHORT_WEEKS = 8
COHORT_ROWS = 8
STUCK_WINDOW_DAYS = 14
STUCK_LIST_MAX = 20
WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
LAG_BUCKETS = ((3600, "menos de 1 h"), (6 * 3600, "de 1 a 6 h"),
               (24 * 3600, "de 6 a 24 h"), (7 * 86400, "de 1 a 7 días"),
               (None, "más de 7 días"))


def _today():
    """Fecha UTC de hoy (las fechas de los lotes también son UTC)."""
    return datetime.datetime.now(datetime.timezone.utc).date()


def _date(text):
    return datetime.date(int(text[:4]), int(text[5:7]), int(text[8:10]))


def period_of(query):
    value = str((query.get("periodo") or [PERIOD_DEFAULT])[0])
    return value if value in dict(PERIODS) else PERIOD_DEFAULT


def period_bounds(con, key, today):
    """(inicio, fin, anterior): fechas inclusivas del periodo y del periodo
    anterior de la misma longitud (None con «Todo»)."""
    if key == "todo":
        first, last = con.execute("SELECT MIN(day), MAX(day) FROM sink_batches").fetchone()
        start = _date(first) if first else today
        end = max(today, _date(last)) if last else today
        return start, end, None
    n = int(key)
    start = today - datetime.timedelta(days=n - 1)
    return start, today, (start - datetime.timedelta(days=n), start - datetime.timedelta(days=1))


def _between(start, end):
    return " day BETWEEN ? AND ? ", (start.isoformat(), end.isoformat())


# Eventos de 2.13.0 que no son funciones que use la persona (guardados,
# errores, tiempos, modo, sistema, libro, hitos, demo): no suman en «eventos»
# ni en las funciones, para que la 2.13.0 se compare con las anteriores.
FEATURES_2_13 = frozenset(("simulador_prestamo", "simulador_rendimiento",
                           "mercado_consultado", "informe_exportado_csv", "filtro_usado",
                           "cuenta_archivada", "recurrente_configurado"))
SYSTEM_EVENTS = (frozenset(_tc.TELEMETRY_EVENTS_2_13) - FEATURES_2_13) | frozenset(
    _tc.TELEMETRY_EVENTS_2_15)  # el idioma (2.15.0) tampoco es una función
# Los nombres son del catálogo (EVENT_NAME_RE): se pueden escribir en el SQL.
USAGE_SQL = " event NOT IN (%s) " % ",".join("'%s'" % e for e in sorted(SYSTEM_EVENTS))
USAGE_COUNT = "SUM(CASE WHEN%sTHEN count ELSE 0 END)" % USAGE_SQL
SINCE_2_13 = "2.13.0"
SINCE_2_15 = "2.15.0"


def version_key(version):
    """Orden de versiones: 2.10.0 > 2.9.2; lo que no es X.Y.Z va al final."""
    parts = str(version or "").split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return (-1,)
    return tuple(int(p) for p in parts)


def summary_kpis(con, start, end):
    """Cifras de cabecera de un periodo."""
    where, args = _between(start, end)
    active, events = con.execute(
        "SELECT COUNT(DISTINCT install_id), COALESCE(" + USAGE_COUNT + ", 0) FROM sink_batches"
        " WHERE" + where, args).fetchone()
    new = con.execute(
        "SELECT COUNT(*) FROM (SELECT MIN(day) AS f FROM sink_batches GROUP BY install_id)"
        " WHERE f BETWEEN ? AND ?", args).fetchone()[0]
    active_days = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT day, install_id FROM sink_batches"
        " WHERE" + where + ")", args).fetchone()[0]
    ndays = (end - start).days + 1
    return {"active": active, "new": new, "events": events,
            # Media de activas al día ÷ activas del periodo: 100 % es que todas
            # usan la app todos los días.
            "fidelity": (active_days / ndays / active) if active else None,
            "per_active": (events / active) if active else None}


def daily_series(con, start, end):
    """[(fecha, activas, eventos, nuevas)] de cada día del periodo, con ceros."""
    where, args = _between(start, end)
    rows = {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT day, COUNT(DISTINCT install_id), " + USAGE_COUNT + " FROM sink_batches"
        " WHERE" + where + "GROUP BY day", args)}
    new = dict(con.execute(
        "SELECT f, COUNT(*) FROM (SELECT MIN(day) AS f FROM sink_batches GROUP BY install_id)"
        " WHERE f BETWEEN ? AND ? GROUP BY f", args).fetchall())
    out, d = [], start
    while d <= end:
        a, e = rows.get(d.isoformat(), (0, 0))
        out.append((d, a, e or 0, new.get(d.isoformat(), 0)))
        d += datetime.timedelta(days=1)
    return out


def weekly_new(series):
    """[(lunes, nuevas)] por semana ISO, a partir de la serie diaria."""
    weeks = {}
    for d, _a, _e, n in series:
        monday = d - datetime.timedelta(days=d.weekday())
        weeks[monday] = weeks.get(monday, 0) + n
    return sorted(weeks.items())


def cohorts(con, today):
    """Retención por semana de alta: [(lunes, tamaño, [% o None por semana])].

    Una instalación cuenta en la semana N si tiene datos en esa semana desde
    la de su alta. Las semanas que aún no han llegado van a None.
    """
    first = {}
    weeks = {}
    for iid, day in con.execute("SELECT DISTINCT install_id, day FROM sink_batches"):
        d = _date(day)
        monday = d - datetime.timedelta(days=d.weekday())
        weeks.setdefault(iid, set()).add(monday)
        if iid not in first or monday < first[iid]:
            first[iid] = monday
    groups = {}
    for iid, start in first.items():
        groups.setdefault(start, []).append(iid)
    this_week = today - datetime.timedelta(days=today.weekday())
    out = []
    for start in sorted(groups)[-COHORT_ROWS:]:
        members = groups[start]
        row = []
        for n in range(COHORT_WEEKS):
            week = start + datetime.timedelta(weeks=n)
            if week > this_week:
                row.append(None)
                continue
            kept = sum(1 for iid in members if week in weeks[iid])
            row.append(kept / len(members))
        out.append((start, len(members), row))
    return out


def funnel(con):
    """Embudo de todo el historial: instalaciones que llegaron a cada paso."""
    def installs_with(event):
        return {r[0] for r in con.execute(
            "SELECT DISTINCT install_id FROM sink_batches WHERE event = ?", (event,))}
    seen = {r[0] for r in con.execute("SELECT DISTINCT install_id FROM sink_batches")}
    diario = installs_with("vista_diario")
    created = installs_with("asiento_creado")
    recurrent = {r[0] for r in con.execute(
        "SELECT install_id FROM sink_batches WHERE event = 'asiento_creado'"
        " GROUP BY install_id HAVING COUNT(DISTINCT day) >= 2")}
    exported = installs_with("export_json")
    steps = [("Enviaron datos", len(seen)),
             ("Abrieron el libro diario", len(diario & seen)),
             ("Crearon un asiento", len(created & seen)),
             ("Asientos en 2 días o más", len(recurrent & seen)),
             ("Exportaron una copia", len(exported & seen))]
    # Días desde el primer dato hasta el primer asiento (mediana).
    delays = sorted(r[0] for r in con.execute(
        "SELECT julianday(MIN(CASE WHEN event = 'asiento_creado' THEN day END))"
        " - julianday(MIN(day)) FROM sink_batches GROUP BY install_id"
        " HAVING MIN(CASE WHEN event = 'asiento_creado' THEN day END) IS NOT NULL"))
    median = delays[len(delays) // 2] if delays else None
    return steps, median


def active_since(con, start, end, since):
    """Instalaciones activas en el periodo con una versión igual o posterior."""
    where, args = _between(start, end)
    floor = version_key(since)
    return {iid for iid, v in con.execute(
        "SELECT DISTINCT install_id, version FROM sink_batches WHERE" + where, args)
        if version_key(v) >= floor}


def feature_reach(con, start, end):
    """[(evento, instalaciones que lo usaron, base)] y las activas del periodo.
    La base de una función nueva son las activas que ya tienen su versión."""
    where, args = _between(start, end)
    rows = con.execute(
        "SELECT event, COUNT(DISTINCT install_id) FROM sink_batches WHERE" + where
        + "AND" + USAGE_SQL + "GROUP BY event ORDER BY 2 DESC, 1", args).fetchall()
    active = con.execute("SELECT COUNT(DISTINCT install_id) FROM sink_batches WHERE"
                         + where, args).fetchone()[0]
    newer = {}
    out = []
    for event, n in rows:
        since = _tc.TELEMETRY_SINCE.get(event)
        if since and since not in newer:
            newer[since] = len(active_since(con, start, end, since))
        out.append((event, n, newer[since] if since else active))
    return out, active


def usage_quality(con, start, end):
    """Indicadores de cómo se usa la app en el periodo."""
    where, args = _between(start, end)
    by = dict(con.execute("SELECT event, SUM(count) FROM sink_batches WHERE" + where
                          + "GROUP BY event", args).fetchall())
    active_days = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT day, install_id FROM sink_batches"
        " WHERE" + where + ")", args).fetchone()[0]
    active = con.execute("SELECT COUNT(DISTINCT install_id) FROM sink_batches WHERE"
                         + where, args).fetchone()[0]
    exporters = con.execute(
        "SELECT COUNT(DISTINCT install_id) FROM sink_batches WHERE event = 'export_json'"
        " AND" + where, args).fetchone()[0]
    opened = by.get("app_opened", 0)
    views = sum(v for k, v in by.items() if k.startswith("vista_"))
    created = by.get("asiento_creado", 0)
    return {"opens_per_day": opened / active_days if active_days else None,
            "views_per_open": views / opened if opened else None,
            "deleted_per_100": 100 * by.get("asiento_eliminado", 0) / created if created else None,
            "exporters": exporters / active if active else None}


# ---------------- Métricas de 2.13.0 ----------------
SAVE_OK = ("guardado_rapido", "guardado_medio", "guardado_lento")
SAVE_ERRORS = (("guardado_error_red", "de red"), ("guardado_error_servidor", "del servidor"),
               ("guardado_rechazado", "rechazados"))
LOAD_BUCKETS = (("carga_rapida", "menos de 1 s"), ("carga_media", "de 1 a 3 s"),
                ("carga_lenta", "más de 3 s"))
SAVE_BUCKETS = (("guardado_rapido", "menos de 0,5 s"), ("guardado_medio", "de 0,5 a 2 s"),
                ("guardado_lento", "más de 2 s"))
MODE_LABELS = (("modo_escritorio", "Escritorio"), ("modo_docker", "Docker"),
               ("modo_servidor", "Servidor (Python)"))
BOOK_LABELS = (("libro_hasta_100", "Hasta 100 asientos"),
               ("libro_hasta_1000", "De 101 a 1000"), ("libro_mas_1000", "Más de 1000"))
MILESTONES = (("hito_bienvenida_completada", "Bienvenida completada"),
              ("hito_primera_cuenta", "Primera cuenta contable"),
              ("hito_primer_asiento", "Primer asiento"),
              ("hito_primera_copia", "Primera copia exportada"))


def os_label(event):
    """so_macos_15 → «macOS 15»; so_macos_otra → «macOS (otra)»."""
    name = event[3:]
    family, _, ver = name.partition("_")
    family = {"macos": "macOS", "windows": "Windows", "linux": "Linux"}.get(family, family)
    return family + ("" if not ver else " (otra)" if ver == "otra" else " " + ver)


def _sums_by_version(con, start, end, events):
    """{versión ≥ 2.13.0: {evento: suma}} de unos eventos en el periodo."""
    where, args = _between(start, end)
    marks = ",".join("?" * len(events))
    out = {}
    floor = version_key(SINCE_2_13)
    for version, event, n in con.execute(
            "SELECT version, event, SUM(count) FROM sink_batches WHERE" + where
            + "AND event IN (%s) GROUP BY version, event" % marks, args + tuple(events)):
        if version_key(version) >= floor:
            out.setdefault(version, {})[event] = n
    return out


def reliability(con, start, end):
    """Errores de guardado por versión (≥ 2.13.0) e incidencias de datos."""
    names = SAVE_OK + tuple(e for e, _l in SAVE_ERRORS)
    rows = []
    for version, by in sorted(_sums_by_version(con, start, end, names).items(),
                              key=lambda kv: version_key(kv[0]), reverse=True):
        ok = sum(by.get(e, 0) for e in SAVE_OK)
        errs = [by.get(e, 0) for e, _l in SAVE_ERRORS]
        rows.append((version, ok + sum(errs), errs))
    base = active_since(con, start, end, SINCE_2_13)
    where, args = _between(start, end)

    def total(event):
        return con.execute("SELECT COALESCE(SUM(count), 0) FROM sink_batches WHERE" + where
                           + "AND event = ?", args + (event,)).fetchone()[0]

    def installs(event):
        return {r[0] for r in con.execute("SELECT DISTINCT install_id FROM sink_batches WHERE"
                                          + where + "AND event = ?", args + (event,))}
    imports = (total("import_json"), total("import_rechazado"))
    csvs = (total("csv_importado"), total("csv_rechazado"))
    return {"versions": rows, "base": len(base),
            "unreadable": len(installs("datos_ilegibles") & base),
            "imports": imports, "csvs": csvs}


def timing(con, start, end):
    """Reparto de cargas y guardados por tramo de tiempo en el periodo."""
    where, args = _between(start, end)
    by = dict(con.execute("SELECT event, SUM(count) FROM sink_batches WHERE" + where
                          + "AND (event LIKE 'carga\\_%' ESCAPE '\\' OR event IN (?,?,?))"
                          " GROUP BY event", args + SAVE_OK).fetchall())
    return ([(label, by.get(e, 0)) for e, label in LOAD_BUCKETS],
            [(label, by.get(e, 0)) for e, label in SAVE_BUCKETS])


def _latest_of(con, start, end, prefix):
    """{instalación: su último evento del grupo (modo_, so_, libro_) en el periodo}."""
    where, args = _between(start, end)
    out = {}
    for iid, event in con.execute(
            "SELECT install_id, event FROM sink_batches WHERE" + where
            + "AND event LIKE ? ESCAPE '\\' ORDER BY day, hour", args + (prefix + "%",)):
        out[iid] = event
    return out


def environment(con, start, end):
    """Modo, sistema, tamaño del libro, aplicación instalada y cuentas por
    instalación, contando cada instalación una vez (su último dato)."""
    def tally(prefix):
        counts = {}
        for event in _latest_of(con, start, end, prefix).values():
            counts[event] = counts.get(event, 0) + 1
        return counts
    modes = _latest_of(con, start, end, "modo\\_")
    where, args = _between(start, end)
    pwa = {r[0] for r in con.execute("SELECT DISTINCT install_id FROM sink_batches WHERE"
                                     + where + "AND event = 'pwa_instalada'", args)}
    web = {iid for iid, m in modes.items() if m != "modo_escritorio"}
    per_day = [n for _iid, n in con.execute(
        "SELECT install_id, SUM(count) FROM sink_batches WHERE" + where
        + "AND event = 'cuenta_activa_dia' GROUP BY install_id, day", args)]
    most = {}
    for iid, n in con.execute(
            "SELECT install_id, MAX(n) FROM (SELECT install_id, day, SUM(count) AS n"
            " FROM sink_batches WHERE" + where + "AND event = 'cuenta_activa_dia'"
            " GROUP BY install_id, day) GROUP BY install_id", args):
        most[iid] = n
    accounts = [("1 cuenta", sum(1 for n in most.values() if n <= 1)),
                ("De 2 a 5", sum(1 for n in most.values() if 2 <= n <= 5)),
                ("Más de 5", sum(1 for n in most.values() if n > 5))]
    systems = tally("so\\_")
    return {"modes": [(label, sum(1 for m in modes.values() if m == e)) for e, label in MODE_LABELS],
            "systems": sorted(((os_label(e), n) for e, n in systems.items()),
                              key=lambda r: (-r[1], r[0])),
            "books": [(label, tally("libro\\_").get(e, 0)) for e, label in BOOK_LABELS],
            "pwa": (len(pwa & web), len(web)),
            "accounts": accounts,
            "accounts_mean": (sum(per_day) / len(per_day)) if per_day else None}


LANG_LABELS = (("idioma_es", "Español"), ("idioma_gl", "Galego"), ("idioma_en", "English"),
               ("idioma_pt", "Português"), ("idioma_de", "Deutsch"), ("idioma_fr", "Français"),
               ("idioma_it", "Italiano"), ("idioma_ja", "日本語"), ("idioma_zh", "中文"),
               ("idioma_ru", "Русский"))


def languages_countries(con, start, end):
    """Idioma de la interfaz (días de uso de cada cuenta, desde 2.15.0) y país
    aproximado de las instalaciones activas del periodo (el último conocido)."""
    where, args = _between(start, end)
    by = dict(con.execute("SELECT event, SUM(count) FROM sink_batches WHERE" + where
                          + "AND event LIKE 'idioma\\_%' ESCAPE '\\' GROUP BY event",
                          args).fetchall())
    langs = sorted(((label, by[e]) for e, label in LANG_LABELS if by.get(e)),
                   key=lambda r: (-r[1], r[0]))
    counts, unknown = {}, 0
    for (country,) in con.execute(
            "SELECT c.country FROM (SELECT DISTINCT install_id FROM sink_batches WHERE" + where
            + ") b LEFT JOIN sink_countries c ON c.install_id = b.install_id", args):
        if country is None:
            unknown += 1
            continue
        label = "Desconocido" if country == "ZZ" else country
        counts[label] = counts.get(label, 0) + 1
    countries = sorted(counts.items(), key=lambda r: (-r[1], r[0]))
    return {"base": len(active_since(con, start, end, SINCE_2_15)),
            "languages": langs, "countries": countries, "unknown": unknown}


def milestones(con):
    """Hitos de las instalaciones nuevas desde la 2.13.0 (todo el historial).
    Solo las que empezaron con ella: en las anteriores, el «primer» asiento
    tras actualizar no sería el primero de verdad."""
    floor = version_key(SINCE_2_13)
    first = {}
    for iid, day, version in con.execute(
            "SELECT install_id, day, version FROM sink_batches ORDER BY day, hour"):
        first.setdefault(iid, version)
    base = {iid for iid, v in first.items() if version_key(v) >= floor}

    def with_event(event):
        return {r[0] for r in con.execute(
            "SELECT DISTINCT install_id FROM sink_batches WHERE event = ?", (event,))} & base
    steps = [("Empezaron con la %s" % SINCE_2_13, len(base))]
    steps += [(label, len(with_event(e))) for e, label in MILESTONES]
    demo = with_event("demo_entrada")
    converted = demo & with_event("hito_primer_asiento")
    return steps, (len(demo), len(converted))


def demo_share(con, start, end):
    """Asientos de la demo y totales en el periodo, en versiones ≥ 2.13.0."""
    by = _sums_by_version(con, start, end, ("asiento_creado", "demo_asiento_creado"))
    total = sum(v.get("asiento_creado", 0) for v in by.values())
    demo = sum(v.get("demo_asiento_creado", 0) for v in by.values())
    return total, demo


def weekday_activity(con):
    """Uso acumulado por día de la semana, media por cada vez que existió."""
    rows = con.execute("SELECT day, COUNT(DISTINCT install_id), " + USAGE_COUNT
                       + " FROM sink_batches GROUP BY day").fetchall()
    out = [{"wd": i, "times": 0, "installs": 0, "events": 0} for i in range(7)]
    if not rows:
        return out
    dates = sorted(_date(r[0]) for r in rows)
    d = dates[0]
    while d <= dates[-1]:
        out[d.weekday()]["times"] += 1
        d += datetime.timedelta(days=1)
    for day, installs, events in rows:
        cell = out[_date(day).weekday()]
        cell["installs"] += installs
        cell["events"] += events or 0
    return out


def _install_day_versions(con, start=None, end=None):
    """{(día, instalación): versión más alta de ese día}."""
    sql = "SELECT DISTINCT day, install_id, version FROM sink_batches"
    args = ()
    if start is not None:
        sql += " WHERE day BETWEEN ? AND ?"
        args = (start.isoformat(), end.isoformat())
    best = {}
    for day, iid, version in con.execute(sql, args):
        key = (day, iid)
        v = version or ""
        if key not in best or version_key(v) > version_key(best[key]):
            best[key] = v
    return best


def version_adoption(con, start, end, folded=None):
    """Reparto diario de las activas por versión: (días, [(versión, clase,
    [fracción por día])]). Siete versiones más recientes y «Otras»; si se pasa
    la lista `folded`, recibe las versiones agrupadas en «Otras»."""
    best = _install_day_versions(con, start, end)
    versions = sorted({v for v in best.values()}, key=version_key, reverse=True)
    shown = versions[:ADOPT_SLOTS] if len(versions) > PIE_SLOTS else versions
    days, d = [], start
    while d <= end:
        days.append(d.isoformat())
        d += datetime.timedelta(days=1)
    per_day = {day: {} for day in days}
    for (day, _iid), v in best.items():
        label = v if v in shown else None
        per_day[day][label] = per_day[day].get(label, 0) + 1
    series = []
    for i, v in enumerate(shown):
        series.append((v or "desconocida", "s%d" % (i + 1),
                       [(per_day[day].get(v, 0) / sum(per_day[day].values()))
                        if per_day[day] else None for day in days]))
    if folded is not None:
        folded.extend(v or "desconocida" for v in versions[len(shown):])
    if len(versions) > len(shown):
        series.append(("Otras (%d)" % (len(versions) - len(shown)), "so",
                       [(per_day[day].get(None, 0) / sum(per_day[day].values()))
                        if per_day[day] else None for day in days]))
    return days, series


def adoption_speed(con):
    """Por versión (todo el historial): primer día visto y días hasta llegar
    al 50 % y al 90 % de las instalaciones activas de un día."""
    best = _install_day_versions(con)
    per_day = {}
    for (day, _iid), v in best.items():
        per_day.setdefault(day, {})
        per_day[day][v] = per_day[day].get(v, 0) + 1
    first_seen = {}
    for day in sorted(per_day):
        for v in per_day[day]:
            first_seen.setdefault(v, day)
    out = []
    for v, first in sorted(first_seen.items(), key=lambda kv: version_key(kv[0]), reverse=True):
        reach = {}
        for day in sorted(per_day):
            if day < first:
                continue
            # Una versión cuenta con las que son iguales o más nuevas: quien ya
            # pasó a la siguiente también actualizó desde esta.
            total = sum(per_day[day].values())
            newer = sum(n for w, n in per_day[day].items()
                        if version_key(w) >= version_key(v) and version_key(w) != (-1,))
            share = newer / total if total else 0
            for goal in (0.5, 0.9):
                if goal not in reach and share >= goal:
                    reach[goal] = (_date(day) - _date(first)).days
        out.append((v or "desconocida", first, reach.get(0.5), reach.get(0.9)))
    return out


def version_problems(con, end):
    """Instalaciones atascadas en una versión antigua (activas en los últimos
    días) y las que bajaron de versión alguna vez."""
    best = _install_day_versions(con)
    by_install = {}
    for (day, iid), v in best.items():
        by_install.setdefault(iid, []).append((day, v))
    window = (end - datetime.timedelta(days=STUCK_WINDOW_DAYS - 1)).isoformat()
    recent = {iid: max(days)[1] for iid, days in by_install.items()
              if max(days)[0] >= window}
    newest = max((v for v in recent.values()), key=version_key, default=None)
    stuck = sorted(((iid, v, max(by_install[iid])[0]) for iid, v in recent.items()
                    if newest is not None and version_key(v) < version_key(newest)),
                   key=lambda r: (version_key(r[1]), r[0]))
    downgrades = []
    for iid, days in by_install.items():
        top = None
        for day, v in sorted(days):
            if top is not None and version_key(v) < version_key(top) and version_key(v) != (-1,):
                downgrades.append((iid, top, v, day))
                break
            if top is None or version_key(v) > version_key(top):
                top = v
    return newest, stuck, sorted(downgrades, key=lambda r: r[3], reverse=True)


def health(con, start, end):
    """Conflictos por cada 100 asientos (periodo), fallos de envío por versión
    y plataforma (acumulados) y retraso de entrega de los lotes (periodo)."""
    where, args = _between(start, end)
    conflicts = []
    for version, created, c409 in con.execute(
            "SELECT version, SUM(CASE WHEN event = 'asiento_creado' THEN count ELSE 0 END),"
            " SUM(CASE WHEN event = 'conflicto_409' THEN count ELSE 0 END)"
            " FROM sink_batches WHERE" + where + "GROUP BY version", args):
        if created or c409:
            conflicts.append((version or "desconocida", created, c409))
    conflicts.sort(key=lambda r: version_key(r[0]), reverse=True)
    fails_version = [(r[0] or "desconocida", r[1], r[2]) for r in con.execute(
        "SELECT version, SUM(total_sends), SUM(total_fails) FROM sink_stats"
        " GROUP BY version")]
    fails_version.sort(key=lambda r: version_key(r[0]), reverse=True)
    fails_platform = [(r[0] or "desconocida", r[1], r[2]) for r in con.execute(
        "SELECT (SELECT b.platform FROM sink_batches b WHERE b.install_id = s.install_id"
        "  ORDER BY b.updated_at DESC LIMIT 1) AS p, SUM(total_sends), SUM(total_fails)"
        " FROM sink_stats s GROUP BY p ORDER BY 2 DESC")]
    lags = []
    for day, hour, received in con.execute(
            "SELECT day, hour, updated_at FROM sink_batches WHERE" + where
            + "AND updated_at > 0", args):
        d = _date(day)
        hour_end = (datetime.datetime(d.year, d.month, d.day, int(hour),
                                      tzinfo=datetime.timezone.utc).timestamp() + 3600)
        lags.append(max(0, received - hour_end))
    buckets = [0] * len(LAG_BUCKETS)
    for lag in lags:
        for i, (limit, _label) in enumerate(LAG_BUCKETS):
            if limit is None or lag < limit:
                buckets[i] += 1
                break
    lags.sort()
    median = lags[len(lags) // 2] if lags else None
    return {"conflicts": conflicts, "fails_version": fails_version,
            "fails_platform": fails_platform,
            "lag_buckets": [(label, n) for (_l, label), n in zip(LAG_BUCKETS, buckets)],
            "lag_median": median, "lag_n": len(lags)}


# ---------------- Gráficos SVG sin JavaScript ----------------------------

def nice_max(value):
    """Tope redondo del eje: 1, 2, 2,5 o 5 por una potencia de 10."""
    if value <= 0:
        return 1
    exp = 10 ** math.floor(math.log10(value))
    for m in (1, 2, 2.5, 5, 10):
        if value <= m * exp:
            return m * exp
    return 10 * exp


def _ticks(vmax):
    """0, mitad y tope; la mitad solo si es un número entero (son recuentos)."""
    half = vmax / 2
    return (0, half, vmax) if half == int(half) else (0, vmax)


def _short_date(d):
    return "%d/%d" % (d.day, d.month)


def _x_labels(n, every_max=7):
    step = max(1, math.ceil(n / every_max))
    return [i for i in range(n) if i % step == 0]


def line_chart(points, label, noun):
    """Serie diaria: línea con área. `points` = [(fecha, valor)]. Cada día
    tiene una franja con su valor al pasar el ratón (título nativo)."""
    w, h, left, bottom, top = 720, 200, 36, 22, 8
    n = len(points)
    vmax = nice_max(max((v for _, v in points), default=0))
    pw = w - left - 8
    ph = h - bottom - top

    def x(i):
        return left + (pw * (i + 0.5) / n)

    def y(v):
        return top + ph - ph * v / vmax
    out = ["<svg class=chart viewBox='0 0 %d %d' role=img aria-label='%s'"
           ">" % (w, h, _esc(label))]
    for t in _ticks(vmax):
        yy = y(t)
        out.append("<line class=grid x1=%d x2=%d y1=%.1f y2=%.1f />" % (left, w - 8, yy, yy))
        out.append("<text class=axis x=%d y=%.1f text-anchor=end>%s</text>"
                   % (left - 6, yy + 4, _num(t)))
    for i in _x_labels(n):
        out.append("<text class=axis x=%.1f y=%d text-anchor=middle>%s</text>"
                   % (x(i), h - 6, _short_date(points[i][0])))
    if n:
        line = " ".join("%.1f,%.1f" % (x(i), y(v)) for i, (_, v) in enumerate(points))
        out.append("<polygon class=area points='%.1f,%.1f %s %.1f,%.1f'/>"
                   % (x(0), y(0), line, x(n - 1), y(0)))
        out.append("<polyline class=line points='%s'/>" % line)
    band = pw / n if n else 0
    for i, (d, v) in enumerate(points):
        out.append("<rect class=hit x=%.1f y=%d width=%.1f height=%d><title>%s: %s %s"
                   "</title></rect>" % (left + band * i, top, band, ph,
                                        d.strftime("%d/%m/%Y"), _num(v), noun))
    out.append("</svg>")
    return "".join(out)


def bar_chart(items, label, noun):
    """Barras verticales: `items` = [(etiqueta, título, valor)]."""
    w, h, left, bottom, top = 720, 160, 36, 22, 8
    n = len(items)
    vmax = nice_max(max((v for _, _, v in items), default=0))
    pw, ph = w - left - 8, h - bottom - top
    band = pw / n if n else 0
    bw = max(2, min(28, band * 0.6))
    out = ["<svg class=chart viewBox='0 0 %d %d' role=img aria-label='%s'"
           ">" % (w, h, _esc(label))]
    for t in _ticks(vmax):
        yy = top + ph - ph * t / vmax
        out.append("<line class=grid x1=%d x2=%d y1=%.1f y2=%.1f />" % (left, w - 8, yy, yy))
        out.append("<text class=axis x=%d y=%.1f text-anchor=end>%s</text>"
                   % (left - 6, yy + 4, _num(t)))
    show = set(_x_labels(n))
    for i, (text, title, v) in enumerate(items):
        cx = left + band * (i + 0.5)
        bh = ph * v / vmax
        if v:
            out.append("<path class=barv d='M%.1f,%.1f v%.1f a3,3 0 0 1 3,-3 h%.1f"
                       " a3,3 0 0 1 3,3 v%.1f z'/>"
                       % (cx - bw / 2, top + ph, -(max(bh, 3) - 3), bw - 6, max(bh, 3) - 3))
        if i in show:
            out.append("<text class=axis x=%.1f y=%d text-anchor=middle>%s</text>"
                       % (cx, h - 6, _esc(text)))
        out.append("<rect class=hit x=%.1f y=%d width=%.1f height=%d><title>%s: %s %s"
                   "</title></rect>" % (left + band * i, top, band, ph, _esc(title),
                                        _num(v), noun))
    out.append("</svg>")
    return "".join(out)


def stack_chart(days, series, label):
    """Áreas apiladas al 100 % (reparto diario por versión)."""
    w, h, left, bottom, top = 720, 200, 36, 22, 8
    n = len(days)
    pw, ph = w - left - 8, h - bottom - top
    band = pw / n if n else 0

    def x(i):
        return left + band * (i + 0.5)
    out = ["<svg class=chart viewBox='0 0 %d %d' role=img aria-label='%s'"
           ">" % (w, h, _esc(label))]
    for t in (0, 0.5, 1):
        yy = top + ph - ph * t
        out.append("<line class=grid x1=%d x2=%d y1=%.1f y2=%.1f />" % (left, w - 8, yy, yy))
        out.append("<text class=axis x=%d y=%.1f text-anchor=end>%d %%</text>"
                   % (left - 6, yy + 4, round(100 * t)))
    for i in _x_labels(n):
        out.append("<text class=axis x=%.1f y=%d text-anchor=middle>%s</text>"
                   % (x(i), h - 6, _short_date(_date(days[i]))))
    base = [0.0] * n
    for name, cls, shares in series:
        low = base[:]
        high = [b + (s or 0) for b, s in zip(base, shares)]
        idx = [i for i in range(n) if shares[i] is not None]
        if idx:
            upper = " ".join("%.1f,%.1f" % (x(i), top + ph - ph * high[i]) for i in idx)
            lower = " ".join("%.1f,%.1f" % (x(i), top + ph - ph * low[i]) for i in reversed(idx))
            out.append("<polygon class='band %s' data-s=%s points='%s %s'/>"
                       % (cls, cls, upper, lower))
        base = high
    # Zonas de ratón: un tramo por día y versión, con su valor y el reparto de
    # ese día; al pasar por él se resalta su versión (ADOPT_HOVER_CSS).
    for i, day in enumerate(days):
        when = _date(day).strftime("%d/%m/%Y")
        parts = ["%s %d %%" % (name, round(100 * shares[i])) for name, _c, shares in series
                 if shares[i]]
        if not parts:
            out.append("<rect class=hit x=%.1f y=%d width=%.1f height=%d><title>%s: sin datos"
                       "</title></rect>" % (left + band * i, top, band, ph, when))
            continue
        low = 0.0
        for name, cls, shares in series:
            share = shares[i] or 0
            if share:
                y1, y0 = top + ph - ph * (low + share), top + ph - ph * low
                out.append("<rect class=hit data-s=%s x=%.1f y=%.1f width=%.1f height=%.1f>"
                           "<title>%s: %s %d %% (%s)</title></rect>"
                           % (cls, left + band * i, y1, band, y0 - y1, when, _esc(name),
                              round(100 * share), _esc(", ".join(parts))))
            low += share
    out.append("</svg>")
    return "".join(out)


def map_scale(most):
    """Tramos de color del mapa, [(desde, hasta, nivel)]. Hasta cinco, que crecen en proporción:
    así el país que más tiene no deja a todos los demás en el primero. El último lleva siempre el
    color más caliente, como el máximo en el uso por horas."""
    hot = len(MAP_COLORS) - 1
    tops = sorted({round(most ** (i / hot)) for i in range(1, hot + 1)})
    last = len(tops) - 1
    return [(tops[i - 1] + 1 if i else 1, top, hot - round((last - i) * (hot - 1) / max(last, 1)))
            for i, top in enumerate(tops)]


# Como en las tartas, sin JS: sobre un país del mapa se resalta su fila, y sobre una fila (o con
# el foco en ella), su país; los demás se apagan. Lo que cambia con cada país va con el mapa.
MAP_CSS = "\n".join(
    [".m%d{fill:var(--m%d);background:var(--m%d);forced-color-adjust:none}" % (i, i, i)
     for i in range(len(MAP_COLORS))]
    + ["svg.chart.mapa{min-width:0}",  # sin textos que leer, mejor el mundo entero a la vista
       "svg.mapa path,svg.mapa circle{stroke:var(--panel);stroke-width:1.4;stroke-linejoin:round;"
       "fill-rule:evenodd}",
       "svg.mapa circle{stroke-width:2}",
       "@media (max-width:700px){svg.mapa circle{r:16px}}",
       # :where, para no ganar a la regla que enciende el país de la fila.
       ".geo:has(.row[data-p]:is(:hover,:focus)) svg.mapa [data-p]:where(:not(:hover)),"
       "svg.mapa:has([data-p]:hover) [data-p]:not(:hover){opacity:.25}",
       ".geo:has(svg.mapa [data-p]:hover) .paises .row,"
       ".paises:has(.row[data-p]:hover) .row:not(:hover),"
       ".paises:has(.row[data-p]:focus) .row:not(:focus){opacity:.4}",
       ".paises i.off{background:var(--muted)}",
       ".scale span{display:inline-flex;align-items:center;gap:.35em;margin-right:.6em}"])


def country_views(countries):
    """(mapa, lista) de las instalaciones por país, con los mismos colores. Sin ningún país que
    dibujar no hay mapa. Los contornos y los nombres están en WORLD."""
    world = [line.split("|") for line in WORLD.split("\n")]
    names = {code: name for code, name, _path, _dot in world}
    total = sum(n for _code, n in countries) or 1
    drawn = {code: n for code, n in countries if code in names}
    scale = map_scale(max(drawn.values(), default=0))

    def color(code):
        n = drawn.get(code, 0)
        return "m%d" % next((level for _low, top, level in scale if 0 < n <= top), 0)
    listing = "<div class='ranking paises'>%s</div>" % "".join(
        "<div class=row%s><span class=name>%s</span><span class=bar><i class=%s style='width:%.1f%%'></i>"
        "</span><span class=num>%d</span><span class=pct>%s</span></div>"
        % (" data-p=%s tabindex=0" % code if code in drawn else "", _esc(names.get(code, code)),
           color(code) if code in drawn else "off", 100 * n / total, n, _pct(n / total))
        for code, n in sorted(countries, key=lambda r: (-r[1], names.get(r[0], r[0]))))
    if not drawn:
        return "", listing
    shapes, dots = [], []
    for code, name, path, dot in world:
        n = drawn.get(code)
        mark = "class=%s%s" % (color(code), " data-p=" + code if n else "")
        tip = "<title>%s: %s</title>" % (_esc(name), "%d %s (%s)" % (
            n, "instalación" if n == 1 else "instalaciones", _pct(n / total)) if n else
            "sin instalaciones")
        if path:
            shapes.append("<path %s d='%s'>%s</path>" % (mark, path, tip))
        if n and dot:
            dots.append("<circle %s cx=%s cy=%s r=9>%s</circle>"
                        % ((mark,) + tuple(dot.split()) + (tip,)))
    first = sorted(drawn, key=lambda code: (-drawn[code], names[code]))[:3]
    label = ("Mapa del mundo con las instalaciones activas del periodo por país. Donde más: %s. "
             "Están todos en la lista." % ", ".join("%s (%d)" % (names[c], drawn[c]) for c in first))
    link = "".join(".geo:has(.row[data-p={0}]:is(:hover,:focus)) svg.mapa [data-p={0}]{{opacity:1}}"
                   ".geo:has(svg.mapa [data-p={0}]:hover) .row[data-p={0}]{{opacity:1;"
                   "background:var(--panel2);box-shadow:inset 3px 0 0 var(--accent)}}".format(c)
                   for c in drawn)
    legend = "".join("<span><i class=m%d></i>%s</span>"
                     % (lv, "%d" % top if low == top else "%d–%d" % (low, top))
                     for low, top, lv in scale)
    return ("<style>%s</style><figure class=chartfig><figcaption>Instalaciones activas por país"
            "</figcaption><div class=chartscroll><svg class='chart mapa' viewBox='0 0 %d %d' role=img"
            " aria-label='%s'>%s</svg></div><p class='legend scale muted'><span>Instalaciones:</span>%s"
            "<span><i class=m0></i>ninguna</span></p></figure>"
            % (link, WORLD_SIZE[0], WORLD_SIZE[1], _esc(label), "".join(shapes + dots), legend),
            listing)


def hbars(rows, wide=False):
    """Barras horizontales: [(nombre, valor, máximo, texto valor, texto %)].
    `wide` deja más sitio a la última columna (p. ej. «455 envíos»)."""
    out = []
    for name, value, top, val_text, pct_text in rows:
        width = 100 * value / top if top else 0
        out.append("<div class='row%s'><span class=name>%s</span>"
                   "<span class=bar><i class=acc style='width:%.1f%%'></i></span>"
                   "<span class=num>%s</span><span class=pct>%s</span></div>"
                   % (" wide" if wide else "", _esc(name), width, _esc(val_text),
                      _esc(pct_text)))
    return "<div class=ranking>%s</div>" % "".join(out)


def _pct(v, digits=0):
    if v is None:
        return "—"
    return ("%." + str(digits) + "f %%") % (100 * v) if digits else "%d %%" % round(100 * v)


def _dec(v, digits=1):
    if v is None:
        return "—"
    return (("%." + str(digits) + "f") % v).replace(".", ",")


def _ago(ts, now):
    """«hace 5 min» con la fecha exacta en el título."""
    if not ts:
        return "—"
    delta = max(0, int(now - ts))
    if delta < 60:
        text = "hace menos de 1 min"
    elif delta < 3600:
        text = "hace %d min" % (delta // 60)
    elif delta < 86400:
        text = "hace %d h" % (delta // 3600)
    else:
        days = delta // 86400
        text = "hace %d %s" % (days, "día" if days == 1 else "días")
    exact = time.strftime("%d/%m/%Y %H:%M", time.localtime(ts))
    return ("<time datetime='%s' title='%s'>%s</time>"
            % (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts)), exact, text))


def csv_safe(value):
    """Celda CSV que una hoja de cálculo no ejecuta como fórmula."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


CSV_TABLES = ("actividad", "funciones", "versiones", "plataformas", "adopcion",
              "fiabilidad", "entorno", "idioma")


def csv_rows(con, table, start, end):
    """Filas (con cabecera) de una tabla del panel para descargar en CSV."""
    where, args = _between(start, end)
    if table == "actividad":
        return ([("dia", "instalaciones_activas", "eventos", "instalaciones_nuevas")]
                + [(d.isoformat(), a, e, n) for d, a, e, n in daily_series(con, start, end)])
    if table in ("funciones", "versiones", "plataformas"):
        col = {"funciones": "event", "versiones": "version", "plataformas": "platform"}[table]
        rows = con.execute("SELECT %s, SUM(count), COUNT(DISTINCT install_id) FROM sink_batches"
                           " WHERE%sAND%sGROUP BY 1 ORDER BY 2 DESC, 1" % (col, where, USAGE_SQL),
                           args)
        return [({"event": "evento"}.get(col, {"version": "version"}.get(col, "plataforma")),
                 "eventos", "instalaciones")] + [tuple(r) for r in rows]
    if table == "fiabilidad":
        out = [("version", "intentos_de_guardar") + tuple(e for e, _l in SAVE_ERRORS)]
        out += [(v, attempts) + tuple(errs)
                for v, attempts, errs in reliability(con, start, end)["versions"]]
        load_t, save_t = timing(con, start, end)
        out += [("carga " + label, n) for label, n in load_t]
        out += [("guardado " + label, n) for label, n in save_t]
        return out
    if table == "entorno":
        env = environment(con, start, end)
        out = [("grupo", "valor", "instalaciones")]
        for group, key in (("modo", "modes"), ("sistema", "systems"), ("libro", "books"),
                           ("cuentas", "accounts")):
            out += [(group, label, n) for label, n in env[key]]
        return out
    if table == "idioma":
        lc = languages_countries(con, start, end)
        return ([("grupo", "valor", "recuento")]
                + [("idioma", label, n) for label, n in lc["languages"]]
                + [("pais", label, n) for label, n in lc["countries"]])
    days, series = version_adoption(con, start, end)
    out = [("dia", "version", "fraccion_de_activas")]
    for name, _cls, shares in series:
        out.extend((day, name, "%.4f" % s) for day, s in zip(days, shares) if s is not None)
    return out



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
        # El panel no tiene contraseña: dentro de un marco, otra web podía colocar
        # sus botones debajo de los suyos (S-81).
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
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
        if length <= 0:
            return self._json(400, {"error": "Cuerpo inválido."})
        if path == "/api/sink-import":
            return self._import(length)
        if length > 1_000_000:
            return self._json(400, {"error": "Cuerpo demasiado grande."})
        ctype = self.headers.get("Content-Type") or ""
        try:
            raw = self.rfile.read(length)
        except Exception:
            return self._json(400, {"error": "Cuerpo inválido."})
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
        stored = _store_aggregates(con, body, int(time.time()), self._country())
        con.close()
        return self._json(200, {"ok": True, "stored": stored})

    def _country(self):
        """País que puso el relay público. Solo se cree a un cliente local:
        el monitor escucha en loopback y el relay es quien llega de fuera."""
        if not _tc.is_loopback_addr(self.client_address[0]):
            return None
        return self.headers.get(_tc.COUNTRY_HEADER)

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
        stored = _store_aggregates(con, body, int(time.time()), self._country())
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
            # hay un máximo en espera (S-29). Al llegar a él sale la más antigua:
            # rechazar las nuevas dejaba bloquearlas un mes a quien lo llenara (S-73).
            con.execute("DELETE" + WAITING_SQL + " AND updated_at < ?",
                        (now - PENDING_DAYS * 86400,))
            waiting = con.execute("SELECT COUNT(*)" + WAITING_SQL).fetchone()[0]
            con.execute("DELETE FROM sink_identities WHERE install_id IN (SELECT install_id"
                        + WAITING_SQL + " ORDER BY updated_at, rowid LIMIT ?)",
                        (max(0, waiting - PENDING_MAX + 1),))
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

    def _page(self, code, text):
        """Un aviso para quien ha enviado un formulario o pulsado un enlace del panel."""
        page = ("<!doctype html><html lang=es><meta charset=utf-8><title>NeverRed</title><p>%s"
                " <a href='/'>Volver al panel</a></p>" % _esc(text)).encode("utf-8")
        self.send_response(code)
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
            return self._stale(from_form)
        iid = str(body.get("install_id") or "")
        action = str(body.get("action") or "")
        new = {"approve": "approved", "reject": "rejected",
               "revoke": "rejected"}.get(action)
        if action != "clear" and (not iid or not new):
            return self._json(400, {"error": "Acción inválida."})
        con = db()
        if action == "clear":
            # Todas las pendientes (S-73). Se quitan en vez de rechazarse porque una
            # rechazada no puede volver a pedirlo, y entre ellas puede haber de verdad.
            answer = {"removed": con.execute("DELETE" + WAITING_SQL).rowcount}
        else:
            cur = con.execute("UPDATE sink_identities SET status = ?, updated_at = ?"
                              " WHERE install_id = ?", (new, int(time.time()), iid))
            answer = {"enroll": new} if cur.rowcount else None
        con.commit()
        con.close()
        if answer is None:
            return self._json(404, {"error": "Instalación desconocida."})
        if from_form:
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()
            return None
        return self._json(200, answer)

    def _stale(self, from_form):
        if from_form:
            return self._page(403, "Token CSRF inválido o caducado: inténtalo de nuevo desde el panel.")
        return self._json(403, {"error": _CSRF_MSG})

    def _receive(self, length, out):
        """Guarda el cuerpo en `out`, por partes. Aunque no se guarde se lee entero: si no, quien
        lo envía solo vería una conexión cortada (D-154). Dice si se ha guardado."""
        while length > 0:
            chunk = self.rfile.read(min(CHUNK, length))
            if not chunk:
                raise ConnectionError("cuerpo incompleto")
            length -= len(chunk)
            if out:
                try:
                    out.write(chunk)
                except OSError:
                    out = None
        return out is not None

    def _import(self, length):
        # Misma batería que las otras rutas de control locales, antes de guardar nada.
        if not _tc.is_loopback_addr(self.client_address[0]):
            return self._json(403, {"error": "Solo local."})
        if not self._loopback_host() or not self._misma_origen():
            self.rfile.read(min(length, CHUNK))
            return self._json(403, {"error": "Solicitud cruzada rechazada."})
        ctype = self.headers.get("Content-Type") or ""
        kind = ctype.split(";")[0].strip().lower()
        from_form = kind in ("multipart/form-data", "application/x-www-form-urlencoded")

        def fail(code, text):
            if from_form:
                return self._page(code, "No se ha importado nada. " + text)
            return self._json(code, {"error": text})
        with tempfile.TemporaryFile() as raw:
            head = min(length, CHUNK)
            try:
                saved = self._receive(head, raw)
                token = self.headers.get("X-CSRF-Token") or ""
                if not token and kind == "multipart/form-data":
                    token = form_token(raw, ctype)
                raw.seek(0, os.SEEK_END)
                # Sin un token válido no se guarda más de lo que se puede pegar.
                known = csrf_check(token) or length <= IMPORT_PASTE_MAX
                room = shutil.disk_usage(tempfile.gettempdir()).free > 3 * length
                saved = self._receive(length - head, raw if saved and known and room else None)
            except OSError:
                return self._json(400, {"error": "Cuerpo inválido."})
            if not known:
                return self._stale(from_form)
            if not saved:
                return fail(507, "No queda sitio en el disco para leer la copia.")
            if not from_form and kind != "application/json":
                return self._json(415, {"error": "Tipo de contenido no admitido."})
            con = db()
            try:
                found, chunks = open_import(raw, kind, ctype)
                token = token or found
                if (token or from_form) and not csrf_check(token):
                    return self._stale(from_form)
                fields = stage_import(con, chunks)
                if not token and not csrf_check(str(fields.get("csrf") or "")):
                    return self._stale(from_form)
                result = apply_import(con)
            except ValueError as exc:
                return fail(400, str(exc))
            except (sqlite3.OperationalError, OSError) as exc:
                if "locked" in str(exc):
                    return fail(503, "Base de datos ocupada; reintenta.")
                return fail(507, "No se ha podido escribir: comprueba que queda sitio en el disco.")
            except Exception:
                return fail(500, "No se pudo importar la copia.")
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
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        today = _today()
        period = period_of(query)
        con = db()
        start, end, prev = period_bounds(con, period, today)
        where, wargs = _between(start, end)
        users = con.execute("SELECT COUNT(DISTINCT install_id) FROM sink_batches").fetchone()[0]
        peak_day = con.execute(
            "SELECT day, COUNT(DISTINCT install_id) FROM sink_batches "
            "GROUP BY day ORDER BY 2 DESC LIMIT 1").fetchone()
        peak_hour = con.execute(
            "SELECT day, hour, COUNT(DISTINCT install_id) FROM sink_batches "
            "GROUP BY day, hour ORDER BY 3 DESC LIMIT 1").fetchone()
        by_event = con.execute(
            "SELECT event, SUM(count) FROM sink_batches WHERE" + where + "AND" + USAGE_SQL
            + "GROUP BY event ORDER BY 2 DESC", wargs).fetchall()
        by_version = con.execute(
            "SELECT version, SUM(count) FROM sink_batches WHERE" + where + "AND" + USAGE_SQL
            + "GROUP BY version ORDER BY 2 DESC", wargs).fetchall()
        by_platform = con.execute(
            "SELECT platform, SUM(count) FROM sink_batches WHERE" + where + "AND" + USAGE_SQL
            + "GROUP BY platform ORDER BY 2 DESC", wargs).fetchall()
        kpi = summary_kpis(con, start, end)
        kpi_prev = summary_kpis(con, *prev) if prev else None
        series = daily_series(con, start, end)
        cohort_rows = cohorts(con, today)
        funnel_steps, first_entry_days = funnel(con)
        reach, reach_active = feature_reach(con, start, end)
        quality = usage_quality(con, start, end)
        weekdays = weekday_activity(con)
        adopt_folded = []
        adopt_days, adopt_series = version_adoption(con, start, end, adopt_folded)
        speed = adoption_speed(con)
        newest, stuck, downgrades = version_problems(con, end)
        hl = health(con, start, end)
        rel = reliability(con, start, end)
        load_t, save_t = timing(con, start, end)
        env = environment(con, start, end)
        lc = languages_countries(con, start, end)
        mile_steps, demo_conv = milestones(con)
        demo_total, demo_entries = demo_share(con, start, end)
        inactive = con.execute(
            "SELECT COUNT(*) FROM (SELECT MAX(day) AS l FROM sink_batches GROUP BY install_id)"
            " WHERE l < ?", ((today - datetime.timedelta(days=30)).isoformat(),)).fetchone()[0]
        pending = con.execute("SELECT COUNT(*) FROM sink_identities"
                              " WHERE status = 'pending'").fetchone()[0]
        waiting = con.execute("SELECT COUNT(*)" + WAITING_SQL).fetchone()[0]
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
        sends, fails_total = stats[0], stats[1]
        mean = (fails_total / sends) if sends else 0
        now_s = time.strftime("%d/%m/%Y %H:%M")
        now_ts = time.time()
        # Un token por render: los formularios del panel lo llevan oculto y
        # /api/sink-identity lo exige (ver _identity_action).
        csrf = csrf_issue()
        csrf_field = ("<input type=hidden name=csrf value='%s'>" % _esc(csrf))

        def block(title, meta, body, anchor=None):
            """Ficha colapsable nativa: sin JS y con teclado del navegador."""
            return ("<details class=block open%s><summary>"
                    "<span class=chev aria-hidden=true>▸</span>"
                    "<h2>%s</h2><span class='meta muted'>%s</span></summary>"
                    "<div class=body>%s</div></details>"
                    % (" id=%s" % anchor if anchor else "", _esc(title), _esc(meta), body))

        def link_with(**changes):
            """Enlace al panel con la URL actual cambiando solo `changes`."""
            params = {k: list(v) for k, v in query.items()}
            for k, v in changes.items():
                params[k] = [v]
            return "/?" + urlencode(params, doseq=True)

        period_label = dict(PERIODS)[period]
        span = ("del %s al %s" % (start.strftime("%d/%m/%Y"), end.strftime("%d/%m/%Y")))

        def csv_link(table):
            return ("<a class='btn csv' href='/api/sink-csv?%s'>Descargar CSV</a>"
                    % _esc(urlencode({"tabla": table, "periodo": period})))

        def values_table(caption, headers, rows):
            head = "".join("<th scope=col>%s</th>" % _esc(h) for h in headers)
            body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _esc(c) for c in r)
                           for r in rows)
            return ("<table><caption>%s</caption><tr>%s</tr>%s</table>"
                    % (_esc(caption), head, body))

        def values(*tables):
            return ("<details class=heatdata><summary>Ver los valores</summary>"
                    "<div class=cols>%s</div></details>" % "".join(tables))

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

        def feature_section():
            measure = str((query.get("medida") or ["eventos"])[0])
            measure = measure if measure in ("eventos", "alcance") else "eventos"
            toggle = ("<nav class=sortbar aria-label='Medida'>Medida: %s</nav>"
                      % " ".join("<a href='%s'%s>%s</a>"
                                 % (_esc(link_with(medida=m)),
                                    " aria-current=true" if m == measure else "", lab)
                                 for m, lab in (("eventos", "Eventos"),
                                                ("alcance", "Alcance (instalaciones)"))))
            tiles = ("<div class=tiles>"
                     "<div><p class=val>%s</p><p>aperturas por día activo</p></div>"
                     "<div><p class=val>%s</p><p>vistas por apertura</p></div>"
                     "<div><p class=val>%s</p><p>asientos borrados por cada 100 creados</p></div>"
                     "<div><p class=val>%s</p><p>de las activas exportaron una copia</p></div>"
                     "</div>" % (_dec(quality["opens_per_day"]), _dec(quality["views_per_open"]),
                                 _dec(quality["deleted_per_100"], 0), _pct(quality["exporters"])))
            if measure == "alcance":
                if not reach:
                    body = "<p class=muted>Sin datos en el periodo.</p>"
                else:
                    body = hbars([(name + (" *" if name in _tc.TELEMETRY_SINCE else ""),
                                   n, base, "%d" % n, _pct(n / base) if base else "—")
                                  for name, n, base in reach])
                    body += ("<p class=muted>Porcentaje de las %d instalaciones activas del "
                             "periodo que usaron cada función al menos una vez. A diferencia "
                             "de los eventos, una instalación muy activa no pesa más que "
                             "las demás. Las marcadas con * llegan con la %s: su porcentaje "
                             "es sobre las activas que ya la tienen.</p>"
                             % (reach_active, SINCE_2_13))
                return block("Funciones más empleadas", "%d funciones" % len(reach),
                             toggle + body + tiles + csv_link("funciones"))
            inner = section("Funciones más empleadas", [(r[0], r[1]) for r in by_event],
                            "sort_event", raw=True)
            return block("Funciones más empleadas", "%d entradas" % len(by_event),
                         toggle + inner + tiles + csv_link("funciones"))

        def kpi_cards():
            def delta(cur, old, kind):
                if kpi_prev is None or cur is None or old is None:
                    return ""
                if kind == "pts":
                    diff = 100 * (cur - old)
                    text = "%+.0f pts" % diff
                elif kind == "pct":
                    if not old:
                        return ""
                    diff = 100 * (cur - old) / old
                    text = "%+.0f %%" % diff
                else:
                    diff = cur - old
                    text = "%+d" % diff
                if not round(diff):
                    return "<p class='delta same'>= igual que los %s anteriores</p>" % period_label
                arrow, cls = ("▲", "up") if diff > 0 else ("▼", "down")
                return ("<p class='delta %s'><span aria-hidden=true>%s</span> %s frente a "
                        "los %s anteriores</p>" % (cls, arrow, text, period_label))
            prev_k = kpi_prev or {}
            cards = [
                ("users", "%d" % kpi["active"],
                 "instalaciones activas · de %d con datos" % users,
                 delta(kpi["active"], prev_k.get("active"), "abs")),
                ("userplus", "%d" % kpi["new"], "instalaciones nuevas",
                 delta(kpi["new"], prev_k.get("new"), "abs")),
                ("repeat", _pct(kpi["fidelity"]),
                 "fidelidad: media de activas al día ÷ activas del periodo",
                 delta(kpi["fidelity"], prev_k.get("fidelity"), "pts")),
                ("pulse", _dec(kpi["per_active"]), "eventos por instalación activa",
                 delta(kpi["per_active"], prev_k.get("per_active"), "pct")),
            ]
            return "".join(
                "<div class=card><span class=ico>%s</span><p class=val>%s</p><p>%s</p>%s</div>"
                % (icon(ic), _esc(val), _esc(text), dl) for ic, val, text, dl in cards)

        def period_nav():
            return ("<nav class=periods aria-label='Periodo'>%s</nav>"
                    % "".join("<a class=chip href='%s'%s>%s</a>"
                              % (_esc(link_with(periodo=k)),
                                 " aria-current=true" if k == period else "", lab)
                              for k, lab in PERIODS))

        def activity_block():
            if not any(a for _d, a, _e, _n in series):
                return block("Actividad", span, "<p class=muted>Sin datos en el periodo.</p>")
            line = line_chart([(d, a) for d, a, _e, _n in series],
                              "Instalaciones activas por día, %s" % span, "activas")
            weeks = weekly_new(series)
            bars = bar_chart([(_short_date(m), "Semana del %s" % m.strftime("%d/%m/%Y"), n)
                              for m, n in weeks],
                             "Instalaciones nuevas por semana, %s" % span, "nuevas")
            body = ("<figure class=chartfig><figcaption>Instalaciones activas por día"
                    "</figcaption><div class=chartscroll>%s</div></figure>"
                    "<figure class=chartfig><figcaption>Instalaciones nuevas por semana"
                    "</figcaption><div class=chartscroll>%s</div></figure>"
                    "<p class=muted>Activa: con al menos un evento ese día (UTC). %d "
                    "instalaciones llevan más de 30 días sin enviar datos: puede ser que "
                    "dejaran la app o que retiraran el consentimiento; no se distingue.</p>"
                    % (line, bars, inactive))
            body += values(values_table("Por día", ("Día", "Activas", "Eventos", "Nuevas"),
                                        [(d.strftime("%d/%m/%Y"), a, e, n)
                                         for d, a, e, n in series]))
            return block("Actividad", span, body + csv_link("actividad"))

        def retention_block():
            if not cohort_rows:
                return block("Retención", "todo el historial",
                             "<p class=muted>Sin datos todavía.</p>")
            head = "".join("<th scope=col>S%d</th>" % n for n in range(COHORT_WEEKS))
            trs = []
            for monday, size, row in cohort_rows:
                cells = []
                for v in row:
                    if v is None:
                        cells.append("<td class=na>·</td>")
                    else:
                        lvl = 0 if v == 0 else min(4, 1 + int(v * 4 - 1e-9))
                        cells.append("<td%s><i class=l%d aria-hidden=true></i>%s</td>"
                                     % (" class=small" if size < COHORT_MIN else "", lvl, _pct(v)))
                trs.append("<tr%s><th scope=row>%s</th><td>%d%s</td>%s</tr>"
                           % (" class=small" if size < COHORT_MIN else "",
                              monday.strftime("%d/%m/%Y"), size,
                              "*" if size < COHORT_MIN else "", "".join(cells)))
            table = ("<div class=tablewrap role=region tabindex=0 aria-label='Retención por "
                     "cohorte'><table class=cohort><caption class=sr>Porcentaje de cada "
                     "cohorte activo N semanas después de su alta</caption><tr><th scope=col>"
                     "Semana de alta</th><th scope=col>Altas</th>%s</tr>%s</table></div>"
                     % (head, "".join(trs)))
            top = funnel_steps[0][1] or 1
            steps = hbars([(name, n, top, "%d" % n, _pct(n / top))
                           for name, n in funnel_steps])
            body = ("<section><h3>Cohortes semanales</h3>%s"
                    "<p class=muted>Porcentaje de cada cohorte con datos N semanas después "
                    "de su alta (S0, la semana del alta); «·», semanas que aún no han "
                    "llegado. Las cohortes marcadas con * tienen menos de %d instalaciones: "
                    "sus porcentajes cambian mucho con una sola y salen atenuados.</p></section>"
                    "<section><h3>Del primer dato al uso habitual</h3>%s<p class=muted>%s "
                    "Incluye la demo; desde la 2.13.0 se separa abajo, en los hitos.</p>"
                    "</section>"
                    % (table, COHORT_MIN, steps,
                       "Mediana hasta el primer asiento: %s." %
                       ("%d %s" % (first_entry_days, "día" if first_entry_days == 1 else "días")
                        if first_entry_days is not None else "sin asientos todavía")))
            base = mile_steps[0][1]
            if base:
                tried, converted = demo_conv
                body += ("<section><h3>Hitos de las instalaciones nuevas</h3>%s"
                         "<div class=tiles><div><p class=val>%s</p><p>de los asientos del "
                         "periodo son de la demo (%d de %d)</p></div><div><p class=val>%s</p>"
                         "<p>de las que probaron la demo crearon su primer asiento real "
                         "(%d de %d)</p></div></div><p class=muted>Solo instalaciones que "
                         "empezaron con la %s o posterior: en las anteriores, el «primer» "
                         "asiento tras actualizar no sería el primero. Cada hito cuenta la "
                         "primera vez de cada cuenta, sin la demo.</p></section>"
                         % (hbars([(name, n, base, "%d" % n, _pct(n / base))
                                   for name, n in mile_steps]),
                            _pct(demo_entries / demo_total) if demo_total else "—",
                            demo_entries, demo_total,
                            _pct(converted / tried) if tried else "—", converted, tried,
                            SINCE_2_13))
            return block("Retención", "todo el historial", body)

        def versions_block():
            parts = []
            if adopt_series:
                chart = stack_chart(adopt_days, adopt_series,
                                    "Reparto diario de las instalaciones activas por versión, %s"
                                    % span)
                last = {}
                for name, cls, shares in adopt_series:
                    known = [v for v in shares if v is not None]
                    last[name] = known[-1] if known else None
                legend = "".join("<li data-s=%s><span class='sw %s' aria-hidden=true></span> %s: "
                                 "<strong>%s</strong></li>" % (cls, cls, _esc(name),
                                                               _pct(last[name]))
                                 for name, cls, _s in adopt_series)
                parts.append("<figure class=chartfig><figcaption>Reparto de las activas por "
                             "versión (último día con datos en la leyenda)</figcaption>"
                             "<div class=chartscroll>%s</div>"
                             "<ul class=hlegend>%s</ul></figure>" % (chart, legend))
            if speed:
                # Cada versión, con el color de su franja (las agrupadas, el de
                # «Otras»); sin franja en el periodo, sin color.
                slot = {name: cls for name, cls, _s in adopt_series}
                slot.update((v, "so") for v in adopt_folded)

                def slot_of(v):
                    cls = slot.get(v or "desconocida")
                    return " data-s=%s" % cls if cls else ""
                rows = "".join("<tr class=v tabindex=0%s><td>%s</td><td>%s</td><td>%s</td>"
                               "<td>%s</td></tr>"
                               % (slot_of(v), _esc(v), _date(first).strftime("%d/%m/%Y"),
                                  "—" if d50 is None else "%d d" % d50,
                                  "—" if d90 is None else "%d d" % d90)
                               for v, first, d50, d90 in speed[:10])
                parts.append("<section><h3>Velocidad de adopción</h3><div class=tablewrap "
                             "role=region tabindex=0 aria-label='Velocidad de adopción'><table "
                             "class='installs vt'><tr><th scope=col>Versión</th><th scope=col>Vista "
                             "por primera vez</th><th scope=col>Hasta el 50 %%</th><th scope=col>"
                             "Hasta el 90 %%</th></tr>%s</table></div><p class=muted>Días desde "
                             "que llegó el primer dato de la versión hasta que esa versión o una "
                             "posterior era la de la mitad (y el 90 %%) de las activas de un día. "
                             "Mide si la actualización automática funciona.</p></section>" % rows)
            items = []
            if stuck:
                items.append("<p><strong>%d</strong> instalaciones activas en los últimos %d "
                             "días siguen en una versión anterior a la %s.</p>"
                             % (len(stuck), STUCK_WINDOW_DAYS, _esc(newest)))
                items.append("<details class=heatdata><summary>Ver las instalaciones</summary>"
                             "<div class=tablewrap role=region tabindex=0 aria-label='Atascadas'>"
                             "<table class='installs vt'><tr><th scope=col>ID</th><th scope=col>"
                             "Versión</th><th scope=col>Último dato</th></tr>%s</table></div>"
                             "</details>"
                             % "".join("<tr><td><code>%s…</code></td><td>%s</td><td>%s</td></tr>"
                                       % (_esc(i[:12]), _esc(v or "desconocida"),
                                          _date(d).strftime("%d/%m/%Y"))
                                       for i, v, d in stuck[:STUCK_LIST_MAX]))
            else:
                items.append("<p class=muted>Ninguna instalación activa en los últimos %d días "
                             "se ha quedado en una versión antigua.</p>" % STUCK_WINDOW_DAYS)
            if downgrades:
                items.append("<p><strong>%d</strong> instalaciones han bajado de versión alguna "
                             "vez (por ejemplo, al reinstalar una antigua).</p>" % len(downgrades))
                items.append("<details class=heatdata><summary>Ver las instalaciones</summary>"
                             "<div class=tablewrap role=region tabindex=0 aria-label='Bajadas'>"
                             "<table class='installs vt'><tr><th scope=col>ID</th><th scope=col>De</th>"
                             "<th scope=col>A</th><th scope=col>Día</th></tr>%s</table></div>"
                             "</details>"
                             % "".join("<tr><td><code>%s…</code></td><td>%s</td><td>%s</td>"
                                       "<td>%s</td></tr>" % (_esc(i[:12]), _esc(a), _esc(b),
                                                             _date(d).strftime("%d/%m/%Y"))
                                       for i, a, b, d in downgrades[:STUCK_LIST_MAX]))
            parts.append("<section><h3>Instalaciones atrasadas</h3>%s</section>" % "".join(items))
            if adopt_series:
                parts.append(values(values_table(
                    "Reparto por día", ["Día"] + [n for n, _c, _s in adopt_series],
                    [[_date(day).strftime("%d/%m/%Y")] + [_pct(sh[i]) for _n, _c, sh in adopt_series]
                     for i, day in enumerate(adopt_days)])))
            return block("Adopción de versiones", span,
                         "<div class=adopt>%s</div>" % "".join(parts) + csv_link("adopcion"))

        not_yet = ("<p class=muted>Sin datos de la %s o posterior en el periodo: estas cifras "
                   "llegan con ella. Las versiones anteriores no las envían y no cuentan.</p>"
                   % SINCE_2_13)

        def share_rows(rows, wide=False):
            total = sum(n for _l, n in rows) or 1
            return hbars([(label, n, total, "%d" % n, _pct(n / total)) for label, n in rows],
                         wide=wide)

        def reliability_block():
            if not rel["base"]:
                return block("Fiabilidad y rendimiento", span, not_yet)
            vrows = [(v, attempts, errs) for v, attempts, errs in rel["versions"] if attempts]
            top = max((100 * sum(e) / a for _v, a, e in vrows), default=0) or 1
            errors = hbars([(v, 100 * sum(e) / a, top, _dec(100 * sum(e) / a),
                             "%d / %d" % (sum(e), a)) for v, a, e in vrows], wide=True) \
                if vrows else "<p class=muted>Sin guardados en el periodo.</p>"
            kinds = [sum(e[i] for _v, _a, e in vrows) for i in range(len(SAVE_ERRORS))]
            kinds_text = ", ".join("%d %s" % (n, label) for n, (_e, label)
                                   in zip(kinds, SAVE_ERRORS))
            imp_ok, imp_bad = rel["imports"]
            csv_ok, csv_bad = rel["csvs"]
            tiles = ("<div class=tiles>"
                     "<div><p class=val>%d</p><p>instalaciones con datos ilegibles en el servidor"
                     "</p></div>"
                     "<div><p class=val>%s</p><p>copias rechazadas al importar (%d de %d)</p></div>"
                     "<div><p class=val>%s</p><p>CSV rechazados al importar (%d de %d)</p></div>"
                     "</div>" % (rel["unreadable"],
                                 _pct(imp_bad / (imp_ok + imp_bad)) if imp_ok + imp_bad else "—",
                                 imp_bad, imp_ok + imp_bad,
                                 _pct(csv_bad / (csv_ok + csv_bad)) if csv_ok + csv_bad else "—",
                                 csv_bad, csv_ok + csv_bad))
            body = ("<section><h3>Guardados fallidos por versión</h3>%s<p class=muted>Fallos "
                    "por cada 100 intentos de guardar en el servidor (cada reintento cuenta). "
                    "En el periodo: %s. Solo la clase del fallo, nunca su mensaje.</p>"
                    "</section>%s"
                    "<div class=split><section><h3>Carga del libro</h3>%s<p class=muted>Desde "
                    "que se piden los datos hasta que se ven.</p></section>"
                    "<section><h3>Guardado</h3>%s<p class=muted>Guardados confirmados, por lo "
                    "que tardó el servidor en responder.</p></section></div>"
                    % (errors, kinds_text, tiles, share_rows(load_t), share_rows(save_t)))
            return block("Fiabilidad y rendimiento", span, body + csv_link("fiabilidad"))

        def environment_block():
            if not rel["base"]:
                return block("Entorno de las instalaciones", span, not_yet)
            pwa_n, web_n = env["pwa"]
            mean = env["accounts_mean"]
            body = ("<div class=split><section><h3>Modo de instalación</h3>%s</section>"
                    "<section><h3>Sistema</h3>%s</section></div>"
                    "<div class=split><section><h3>Tamaño del libro</h3>%s<p class=muted>"
                    "Por tramos de asientos; la demo no cuenta.</p></section>"
                    "<section><h3>Cuentas por instalación</h3>%s<p class=muted>Máximo de "
                    "cuentas distintas que abrieron la app un mismo día; media por día: %s. "
                    "En el escritorio suele ser 1; varias delatan un servidor compartido."
                    "</p></section></div>"
                    "<p class=muted>Aplicación web instalada: %d de %d instalaciones de "
                    "servidor o Docker. Cada instalación cuenta una vez, con su último dato "
                    "del periodo; el sistema no se envía desde Docker.</p>"
                    % (share_rows(env["modes"]),
                       share_rows(env["systems"]) if env["systems"] else
                       "<p class=muted>Sin datos.</p>",
                       share_rows(env["books"]), share_rows(env["accounts"]),
                       _dec(mean) if mean is not None else "—", pwa_n, web_n))
            return block("Entorno de las instalaciones", span, body + csv_link("entorno"))

        def language_block():
            title = "Idioma y país"
            if not lc["base"]:
                return block(title, span, "<p class=muted>Sin datos de la %s o posterior en "
                             "el periodo: estas cifras llegan con ella.</p>" % SINCE_2_15)
            world, listing = country_views(lc["countries"])
            body = ("<div class=geo>%s<div class=split><section><h3>Idioma de la interfaz</h3>%s"
                    "<p class=muted>Días de uso de cada cuenta, por el idioma elegido; la demo también "
                    "cuenta.</p></section>"
                    "<section><h3>País aproximado</h3>%s%s<p class=muted>Instalaciones activas "
                    "del periodo, por el último país que dedujo el relay de la IP de un envío "
                    "(la IP no se guarda). Un servidor o Docker cuenta el país del servidor, "
                    "no el de quien lo usa.</p><p class=muted>%s</p></section></div></div>"
                    % (world, share_rows(lc["languages"]) if lc["languages"] else
                       "<p class=muted>Sin datos.</p>", listing if lc["countries"] else "",
                       "<p class=muted>Sin país todavía: %d. Lo tendrán con su próximo envío, si "
                       "su dirección está en la tabla.</p>" % lc["unknown"] if lc["unknown"] else "",
                       country_table_note()))
            return block(title, span, body + csv_link("idioma"))

        def health_block():
            conflicts = hl["conflicts"]
            top_c = max((100 * c / a for _v, a, c in conflicts if a), default=0) or 1
            c_rows = hbars([(v, (100 * c / a) if a else 0, top_c,
                             _dec(100 * c / a) if a else "—", "%d / %d" % (c, a))
                            for v, a, c in conflicts], wide=True) if conflicts else \
                "<p class=muted>Sin asientos en el periodo.</p>"
            def fails(rows):
                top_f = max((f / s for _n, s, f in rows if s), default=0) or 1
                return hbars([(n, (f / s) if s else 0, top_f, _dec(f / s, 2) if s else "—",
                               "%d envíos" % s) for n, s, f in rows], wide=True) if rows else \
                    "<p class=muted>Sin envíos todavía.</p>"
            lag_total = sum(n for _l, n in hl["lag_buckets"]) or 1
            lag_rows = hbars([(label, n, lag_total, "%d" % n, _pct(n / lag_total))
                              for label, n in hl["lag_buckets"]])
            median = hl["lag_median"]
            if median is None:
                med = "sin lotes en el periodo"
            elif median < 3600:
                med = "%d min" % (median // 60)
            elif median < 86400:
                med = "%s h" % _num(round(median / 3600, 1))
            else:
                med = "%s días" % _num(round(median / 86400, 1))
            body = ("<div class=split><section><h3>Conflictos al guardar</h3>%s<p class=muted>"
                    "Conflictos (409) por cada 100 asientos creados, por versión, en el "
                    "periodo. Suelen venir de dos pestañas o dispositivos a la vez.</p>"
                    "</section><section><h3>Retraso de entrega</h3>%s<p class=muted>Lotes del "
                    "periodo según el tiempo entre el fin de su hora y su llegada; mediana: "
                    "%s. Un retraso alto delata colas atascadas en las apps.</p></section></div>"
                    "<div class=split><section><h3>Fallos de envío por versión</h3>%s</section>"
                    "<section><h3>Fallos de envío por plataforma</h3>%s</section></div>"
                    "<p class=muted>Fallos medios por envío, acumulados desde el primer envío "
                    "de cada instalación (la app solo comunica los totales). En total: %s "
                    "fallos medios por envío · %d envíos, %d fallos.</p>"
                    % (c_rows, lag_rows, med, fails(hl["fails_version"]),
                       fails(hl["fails_platform"]), _dec(mean, 2), sends, fails_total))
            return block("Salud", span, body)

        def section(title, pairs, key, raw=False):
            if not pairs:
                if raw:
                    return "<p class=muted>Sin datos en el periodo.</p>"
                return block(title, "sin datos",
                             "<p class=muted>Sin datos en el periodo.</p>")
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
                "<div class=row data-s=%s tabindex=0><span class=name>%s</span>"
                "<span class=bar><i class=%s style='width:%.1f%%'></i></span>"
                "<span class=num>%d</span><span class=pct muted>%.1f%%</span></div>"
                % (colors[lab], _esc(lab), colors[lab], 100 * v / top, v,
                   100 * v / total)
                for lab, v in ordered)
            nav = sort_nav(key, _RANK_SORTS, title,
                           {"name": "Nombre", "count": "Total",
                            "pct": "Porcentaje"}, ("count", "desc"))
            inner = ("%s<div class=cols><div>%s</div>"
                     "<div class=ranking>%s</div></div>"
                     % (nav, pie_svg(pairs, 200), rows))
            if raw:
                return inner
            return block(title, "%d entradas" % len(pairs),
                         inner + csv_link({"sort_version": "versiones",
                                           "sort_platform": "plataformas"}.get(key, "funciones")))

        def ident_section():
            if not ident_total:
                return ""
            mode, direction = _sort_state(query, "sort_install", _INSTALL_SORTS,
                                          ("recent", "desc"))
            def when(ts):
                return _ago(ts, now_ts)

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
            clear = ("<form class=clear method=post action='/api/sink-identity'>%s"
                     "<input type=hidden name=action value=clear>"
                     "<button aria-describedby=clear-note>Quitar las %d pendientes</button>"
                     " <span id=clear-note class=muted>Las que sean de verdad volverán a pedir"
                     " el alta solas.</span></form>"
                     % (csrf_field, waiting)) if waiting > 1 else ""
            return block("Instalaciones (%d)" % ident_total, meta,
                         "%s%s%s"
                         "<p class=muted>Solo las aceptadas cuentan en las "
                         "estadísticas. Lo pendiente se queda en la app emisora "
                         "sin perderse. La fecha exacta, en la hora local de "
                         "este equipo, aparece al pasar el ratón; la plataforma "
                         "es la del último envío.%s</p>"
                         % (nav, clear, table, more), anchor="instalaciones")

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
        pending_chip = ("<a class='chip warn' href='#instalaciones'>%s %d %s</a>\n"
                        % (icon("bell"), pending,
                           "pendiente" if pending == 1 else "pendientes")) if pending else ""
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
header.topbar{border-bottom:1px solid var(--line);background:color-mix(in srgb,var(--bg) 90%%,transparent);position:sticky;top:0;z-index:10;backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
a.chip.warn{gap:.4em;border-color:var(--red);color:var(--text)}
a.chip[aria-current=true]{border-color:var(--accent);color:var(--accent);background:var(--panel2)}
.herohead{display:flex;align-items:center;gap:1em;flex-wrap:wrap;justify-content:space-between;margin:.5em 0 .2em}
.herohead h1{margin:0!important}
nav.periods{display:flex;gap:.4em;flex-wrap:wrap}
p.span{margin:.2em 0 1em;font-size:.85em}
.card .delta{margin-top:.45em;font-size:.78em}
.card .delta.up{color:var(--green)}.card .delta.down{color:var(--red)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7em;margin:1em 0 .6em}
.tiles>div{background:var(--panel2);border-radius:10px;padding:.7em .8em}
.tiles p{margin:0;color:var(--muted);font-size:.8em}
.tiles p.val{color:var(--text);font-size:1.35em;font-weight:bold;margin-bottom:.15em}
.split{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1.4em;margin-bottom:.8em}
.split h3,.body section>h3{font-size:.95em;margin:.4em 0 .6em}
figure.chartfig{margin:0 0 1.2em}
figure.chartfig figcaption{font-size:.85em;color:var(--muted);margin-bottom:.3em}
.chartscroll{overflow-x:auto}
svg.chart{display:block;width:100%%;min-width:540px;height:auto;overflow:visible}
svg.chart .grid{stroke:var(--line);stroke-width:1}
svg.chart text.axis{fill:var(--muted);font-size:11px;font-family:inherit}
svg.chart .line{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round}
svg.chart .area{fill:var(--accent);opacity:.14}
svg.chart .barv{fill:var(--accent)}
svg.chart .band{stroke:var(--panel);stroke-width:1}
svg.chart .hit{fill:transparent}
svg.chart .hit:hover{fill:var(--text);opacity:.08}
svg.chart .band,ul.hlegend li,tr.v{transition:opacity .12s}
@media (prefers-reduced-motion:reduce){svg.chart .band,ul.hlegend li,tr.v{transition:none}}
ul.hlegend li{padding:.1em .35em;border-radius:4px}
tr.v:focus{outline:none}
tr.v:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
ul.hlegend{display:flex;flex-wrap:wrap;gap:.3em 1em;list-style:none;padding:0;margin:.5em 0 0;font-size:.82em;color:var(--muted)}
ul.hlegend strong{color:var(--text)}
.bar i.acc{background:var(--accent)}
table.cohort{border-collapse:collapse;font-size:.82em;width:100%%}
table.cohort th,table.cohort td{padding:.35em .45em;text-align:right;white-space:nowrap;border-bottom:1px solid var(--line)}
table.cohort th[scope=row],table.cohort tr:first-child th:first-child{text-align:left}
table.cohort th{color:var(--muted);font-weight:600}
table.cohort td i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:.35em;vertical-align:-1px}
table.cohort td.na{color:var(--muted)}
a.btn.csv{margin-top:.6em;font-size:.8em}
html[aria-busy=true] main,html[aria-busy=true] section.hero{opacity:.6;transition:opacity .15s .1s}
@media (prefers-reduced-motion:reduce){html[aria-busy=true] main,html[aria-busy=true] section.hero{transition:none}}
details.block .body p.muted{font-size:.85em}
.row.wide{grid-template-columns:170px 1fr 52px 96px}
.split .row{grid-template-columns:minmax(0,1.1fr) minmax(60px,1fr) 44px 56px}
.split .row.wide{grid-template-columns:minmax(0,1fr) minmax(60px,1fr) 44px 86px}
table.cohort tr.small td,table.cohort tr.small th{opacity:.55}
@media (max-width:560px){.split .row,.split .row.wide,.row.wide{grid-template-columns:minmax(0,1fr) auto auto}}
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
form.clear{display:block;margin:0 0 .9em}
form.clear .muted{font-size:.85em;margin-left:.4em}
.importform label{display:block;margin:.6em 0;color:var(--muted);font-size:.85em}
.importform input[type=file],.importform textarea{display:block;width:100%%;margin-top:.35em;background:var(--panel2);color:var(--text);border:1px solid var(--control);border-radius:8px;padding:.5em;font:inherit}
.row{display:grid;grid-template-columns:170px 1fr 52px 56px;gap:.6em;align-items:center;padding:.28em .4em;margin:0 -.4em;border-radius:6px;font-size:.88em}
.row:hover,.row[tabindex]:focus{background:var(--panel2);box-shadow:inset 3px 0 0 var(--accent);outline:none}
.row[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
svg.pie path,svg.pie circle,svg.mapa path,svg.mapa circle,.cols li,.row{transition:opacity .15s}
@media (prefers-reduced-motion:reduce){svg.pie path,svg.pie circle,svg.mapa path,svg.mapa circle,.cols li,.row{transition:none}}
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
.badges{display:flex;flex-direction:column;align-items:flex-start;gap:.5em;margin:1em 0}
.badges .badge{margin:0}
.badge i{flex:none}
.badge.upd-warn i{background:var(--amber);box-shadow:0 0 0 4px color-mix(in srgb,var(--amber) 22%%,transparent)}
.badge.upd-off i{background:var(--control);box-shadow:none}
%s
</style></head><body>
<header class=topbar><div class=wrap>
<div class=brand><img src='%s' alt=''><span>NeverRed</span></div>
<nav aria-label='Enlaces'><a class=chip href='%s' target=_blank rel='noopener noreferrer'>GitHub<span class=sr> (se abre en otra pestaña)</span></a>
<a class=chip href='%s' target=_blank rel='noopener noreferrer'>Documentación<span class=sr> (se abre en otra pestaña)</span></a>
%s<a class='chip icon' href='%s' aria-label='%s' title='%s'>%s</a></nav></div></header>
<section class=hero><div class=wrap>
<div class=badges><p class=badge><i aria-hidden=true></i>Solo agregados · actualizado %s</p>
%s</div>
<div class=herohead><h1>Telemetría beta</h1>%s</div>
<p class='muted span'>Periodo: %s, %s (UTC)</p>
<div class=cards>%s</div></div></section>
<main class=wrap>
%s%s%s%s%s%s%s%s%s%s
</main><p class=sr id=nr-live aria-live=polite></p></body></html>""" % (
            theme, "dark" if theme == "oscuro" else "light", APP_ICON_URI,
            THEME_DARK, THEME_LIGHT, "\n".join((PIE_HOVER_CSS, ADOPT_HOVER_CSS, MAP_CSS)),
            APP_ICON_URI, REPO_URL, DOCS_URL, pending_chip, _esc(theme_href),
            theme_label, theme_label, icon("moon" if theme == "oscuro" else "sun"),
            now_s, update_badge(), period_nav(), _esc(period_label.lower() if period != "todo"
                                      else "todo el historial"), _esc(span),
            kpi_cards(),
            activity_block(), retention_block(),
            feature_section() + reliability_block() + environment_block() + language_block(),
            block("Cuándo se usa (UTC)", "todo el historial",
                  activity_section_body(days, hours, weekdays, peak_day, peak_hour)),
            versions_block(),
            section("Versiones", [(r[0] or "?", r[1]) for r in by_version],
                    "sort_version"),
            section("Plataformas", [(r[0], r[1]) for r in by_platform],
                    "sort_platform"),
            health_block(), ident_section(), backup_section()))
        html = html.replace("</body></html>", PANEL_SCRIPT + "</body></html>", 1)
        return html.encode("utf-8")

    def _export(self):
        # Primero, entera en un archivo temporal: así se sabe cuánto ocupa y, si algo falla, no
        # se descarga una copia a medias.
        with tempfile.TemporaryFile() as raw:
            con = db()
            try:
                write_backup(con, raw)
            except (sqlite3.OperationalError, OSError):
                return self._page(507, "No se ha podido preparar la copia: comprueba que queda"
                                       " sitio en el disco.")
            finally:
                con.close()
            name = time.strftime("neverred-sink-%Y%m%d-%H%M%S.json", time.gmtime())
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(raw.tell()))
            self.send_header("Content-Disposition",
                             "attachment; filename=\"%s\"" % name)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            raw.seek(0)
            shutil.copyfileobj(raw, self.wfile, CHUNK)
        return None

    def _csv(self):
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        table = str((query.get("tabla") or [""])[0])
        if table not in CSV_TABLES:
            return self._json(400, {"error": "Tabla desconocida."})
        period = period_of(query)
        con = db()
        try:
            start, end, _prev = period_bounds(con, period, _today())
            rows = csv_rows(con, table, start, end)
        finally:
            con.close()
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        for row in rows:
            writer.writerow([csv_safe(c) for c in row])
        # BOM: así Excel reconoce UTF-8 al abrirlo con doble clic.
        body = ("\ufeff" + buf.getvalue()).encode("utf-8")
        name = "neverred-sink-%s-%s-%s.csv" % (table, period, end.isoformat())
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", "attachment; filename=\"%s\"" % name)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)
        return None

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
        if path == "/api/sink-csv":
            # Mismas defensas que la copia: loopback (arriba) y mismo origen.
            if not self._misma_origen():
                return self._json(403, {"error": "Solicitud cruzada rechazada."})
            return self._csv()
        if path == "/api/sink-csrf":
            # Para la terminal: el resumen también lo lleva, pero con todos los lotes.
            return self._json(200, {"csrf": csrf_issue()})
        if path == "/api/sink-summary":
            con = db()
            rows = con.execute(
                "SELECT install_id, day, hour, event, count, version, platform"
                " FROM sink_batches ORDER BY day DESC, hour DESC, install_id, event").fetchall()
            stats = con.execute("SELECT * FROM sink_stats").fetchall()
            con.close()
            return self._json(200, {"batches": [dict(r) for r in rows],
                                    "stats": [dict(r) for r in stats],
                                    "monitor_version": monitor_version(),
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


# ---------------- Países del mapa ----------------
# Los escribe make_map.py con los contornos de Natural Earth, de dominio público. En cada línea,
# de mayor a menor superficie: código|nombre|contorno|punto, si es demasiado pequeño para verse.
WORLD_SIZE = (1937, 884)
WORLD = """RU|Rusia|M1611 47l9 5-2-2 12 0 12 4 2 2-4 1 5 5-17-3-4-2-9 0-9-4 5 3-2 4-13-1 13 3 17 7 1 2-9-1-9 4-4 6 2 2-9-3-7 2-4-1-8 3 2 3 3 6 7 2 8 12 6 4-5 1 2 7-2 2 4 6-2 5-30-25-6-7-3-5 5-2 1-12 4-2-7-7-5-1 4 4-3 5-5-1-4-4-11-1-2 7 2 5 6 1-13 0-14-3-6 3-5-1-14 0-3 2-3 11 0 4-5 7 9 1 12 5-2-3 4 0 13 6 6 6 1 5 7 10 4 6-1 9 1 8-2 9 0 5-6 5-9-3-2 6-1-2 1-2-4-8-4-4 2-3 6 1-1-7-3-6 1-3-3-4-7 4-7 0-7-7-8-3-7-1-12-9-8-7-6-4-12-3-11 2-1 3 6 3 0 10 1 2-4 3-6-1-13-3-3 4-9 2-11 0-5-4-14-3-7 2-7-3-4-4-17-5-2 5 5 7-3 2-13-2-3-3-9-1-16 9-2 1-5-3-6 0-13-8-8 1-4-3-3 3-17-15-6-3 0-3-13 6 0-3-7-2-5 1-4-6-8-1-5 3-9 1-14 4-4 2 6 4-4 0 1 3-4 2 7 3 1 4-11 1-3-3-8 1-3 2-5-2 0 2-7-5-12-1-8 6 0 5-6-3 0 11 3 4 4 0 7 8-7 5-2 6 3 4 2 6 7 7-3 5-8-5-8-5-4 1-8-4-9-2-3 1-7-6-11-5 5-2 1-4-2-3 7-3-5 0-1-3 7-2-1-10-12-5-4 1-6-2-2-3-4-1 1-3-4-3-9 1-2-6 6 0-5-3-5-10-13-3-4-7 2-2-2-5 1-3 5-3-3-3-3 1 5-4 8-8-7-4 2-1-4-4 0-5-4-4 3-3-5-2 0-3 7-3 19 2 22 6 2 2-2 3-8 2-12-1-15-4 13 6 1 6 11 3 2-2-6-3 1-1 12 3 2-1-3-4 8-4 8 2 1-3-3-2-1-4 7-1 4 3-6 2 4 2 7-1 0-2 20-6 4 3 16-3 1 2 6-2-4-2 3-1 9 0 16 4 6 2 2-3-11-3-3-6 4-1 1-3 8-1 6 1-1 3 4 2 4 8 6 2 0 3-5 5 4 1 5-2 2-4-3-4 7-1 7 3-3-3-7-1-7 1-3-3 1-3-7-3 7-3 1 3 11 0-10-2 12-1 14 4 4 3 3-1-4-4-12-3-4-3 23-1-7-3 13-3 22 0 21-5 8 0-5 1 14 1 11 0 9 2 3 3-18 5 6 1 10-2 9 1 7-1 12 1 7 2 12 0 2-3 18 2 0 2 13 5 7 1 0-4 5 2 8-1 10 2 6-1-6-3 2-2 19 1 6 3 2-2 9 0 0 2 18 3 12-1 14 1 8 4 9 2 1-1 18 0 2-1 13 4 4-1-9-4 13 1 10 0 14 2zM1521 112l8 6 6 7 23 19-7-3-2 0 4 9 12 8-7-2 2 5-4-3-6-10-5-4-2-5-8-10-5-2-8-10 3 0zM1119 20l-9 3-5 4-8-1 0-2 7-4 13-3 11 0 10-2 3 2zM1105 27l-3 2 10 7-15-1-1-2-5 0 2-6zM1401 19l1-1 16 1-2 2-16 1-9-1-2-2 3-1zM1245 9l0 2-16-1-7-1 5-1zM984 107l6 1 1 4-14-1 1-2zM1265 11l-3 1-15 1 7-3zM1234 8l-11 0-8 0 12-2zM1567 35l1-3 10 2zM1430 20l10 1-9 1-8-1zM1422 27l-12-1 4-1zM1083 43l1-3 4 1zM1126 39l-6 0-1-3zM1078 7l-14 1 5-1zM1589 168l5-4 0 1zM1539 40l-7-1 6 0zM1155 27l2-1 3 1zM1110 7l-5 0 6-1zM1601 136l-2-1 3-1zM1587 90l-2-3 5 1zM1088 6l10 1-6 0zM1498 108l-1 2-3-3z|
CA|Canadá|M324 104l-3-4 3-11 0-6-9 4-4-1-1-4-6-1 29-22 30-20 6 1 5 2 7-1 5 0 19-3-6 2 18-3 3 4 8-3-4 3 8-2 6 0 8 3 9 0 4 2-8 2 10 1 11-1 6 5 3-5 10-2-12 1 12-3 4 4 6 1 15 0 2-2 5-1 1 6 2-3 12-4 1-3-5-1 5-6 9-2 4 3-2 4-5 1 8 1-3 5 8-4 2 2-5 4 2 2 13-6 4-4 11 1 0 3-5 1 1 4-9 4-9 2-7-2 1 2-11 3-4-2 0 2 7 1-8 4-17 3 1 3-11 3 0 1-10 4-9 6-4 6 5 1-2 6-3 3 8-2 8 2 3 5 8 4 10 1-3 7-4 5 5 10 10-6 3-14 10-3 8-5 4-4 1-6-3-3 10-7-1-4 6-3 0-4 4-1 10 2 5-2 4 7 8 0-5 6-3 5 5 0 2 3 11-4 6-6 2 1 4 11-4 2 4 3-4 5 4 1-3 4 5-1 8 4-13 4-4 3 11-4 5-1 4 3-2 8-7 4-8 1-10 6-12 0-17 0-7 5-8 3-17 13-10 3-12 8 7-3 3-4 8-3 8-3 11-7 15-6 7 0 0 5-6 2-5 0 2 2 5 0-5 4 2 5 8 4 3-2 3 4-15 5-12 6 1-5 10-6 2-3-9 3-6 1-2-4 4-8-6-2-6 4-3 5-9 6-15 0-2 0-12 8-9 0-3 5-8 3-6 1-7 4-3-2 10-10 4-11-5-5-1-5-11-8-7 1-9 0-5-3-8-3-128 0-4-6 1-2-6-1-3-3 3-6 3-4 1-4-4 2-1-3 4-3 10-6zM589 26l14-1 1 5 12-2 8 3-2 2 10 0-3 1 12 2 2 5-7 3 10 2 1 5 7-1 2 2-14 7-4-1-4-6-8 3 6 4 2 4-1 4-5 3-3-3-9-2 7 7-2 1-10-2-6-3-4-7-5 0-9 1-4 0 1-3 5-2 15 0-1-3 12-5 0-4-4-3-7 1 5-2-8-5-2 2-12 1-21-2-2-3 8 0-8-1 8-6 8-2 10 0-9 3-2 4zM478 29l8-1 13 1 2 2 4-5 6 1-1 5-2 2 7 5-9 0-3 4-8-1-3-2-5 2-24 2 1-3-10-1 2-2 21-1-6-1-14 0 3-3-3-1 6-3 18-3zM683 3l11 1-19 1 4 1-24 3-19 0 7 1-15 3-5 4-25 0-15 0 12-2-3-1 10 0 3-2-10 0 5-1 12 0-6-3 8 0 20-1-28 0-10-1-4-1 23-1 10 0 7-1 25 0zM634 131l-6 5 5 1-3 3 7-1 3 3-4 4 6-2-6 6 5 1-4 5-2-7-4 2-20 0 0-3 16-15 8-6zM475 24l3 2-16 3-12 4-11 1-5-4 15-5 0-2 11 0zM578 16l-2 2 6 2 19-1 12 0 1 2-10 2-24 0-11-1 1-5-8 0-4-1 6-1zM567 60l-2 3 6 1-5 2-7-3-12 4 1-2-6 0 6-2 8-7zM591 7l10 1-1 1 6 1-14 1-1 1-11 0-11-4 15-2zM515 19l9 0-9 2-6 0-18 2-3-1 14-2-18 1-5-1 12-3 9 1 3 2 7 0 0-3 7-1zM545 25l-7 2 6 2-4 2-11 2-7-5 10 0 1-3zM314 135l-1 5 2 1-2 5-5-2-3-8-3 0 4-4zM571 25l-10 3-8 0-2 3-5 0 5-6 10-1zM549 21l-9 0 5-2-11 1 5-3 15 0zM489 17l-18 2-6-1 17-3 11-1zM531 43l-4 1-10-2 10-3zM549 10l6 1-1 2-14-1-3-2zM618 26l0 2-11 0-1-3zM604 160l-4 3-4 0-1-2 8-7-3 5zM607 45l-2 3-8 1 4-4zM600 142l-8-4 7 0 4 3zM563 22l-10-1 10-2zM307 113l-7 5-2-1 3-4zM594 158l-5 2-5-3zM561 68l-8 4 2-4zM570 12l-9 1-1-2zM518 13l-11 2-2-2zM513 28l-4-2 9-1zM569 71l-4 3-2-1zM298 124l-1-5 4-1zM526 121l-3-2 4-1zM520 12l-13 0 11-1zM312 122l0-3 3 0zM542 103l6-3 0 1zM573 13l-1 1-8 0zM532 19l-2-1 6-1z|
US|Estados Unidos|M530 167l15 0 9-6 3-5 6-4 6 2-4 8 2 4-2 3-9 1-6 4-10 9 4 5-16 2-8 4 1 2-8 9-2-3 0 6-5 4 0-8-3 6-3 15-5 5-1 3-3 0-6 6-4 0-5 5-12 9-5 6-1 8 0 23-4 8-4 2-4-19 3-8-5-8-7 3-4-5-8 1-5-1-5 1 1 3-9 5-4-5-3 2-8-2-5 2-8 6-7 4-6 8 0 7-1 1-8-5 1-7-3-6 0-5-2-5-4-1-7 7-5-5 0-7-4-8-9 0-2 3-14 0-16-8 1-1-13 1 1-5-3-5-4-3-5 0 2-4-2-9 2-4 1-5-2-8 3-6 0-4 6-6 4-9 5-5 13-16 7-13 8 2-3 5 5-5 2-6 128 0 8 3 5 3 9 0 7-1 11 8 1 5 5 5-4 11-10 10 3 2 7-4 6-1 8-3 3-5 9 0 12-8zM324 104l-9 6 5-7-2-1 2-16-4 5-7 0-6-7-9-2-5 0-5-2 2-3-11 1-5 4-19 4 12-7 0-1-22 9 1 1-8 4-16 4-2 2-13 3-4 2-28 6 12-5 12-3 19-6 12-7-7 0-4 2-1-3-7 2 4-7-7 1 0-3 3-2 1-4 21-7 1 1 16-4 7-5-11 3-12-1 1-5 16-3 8-1-4 2 7 0 8-4-7-1 2-1-5-3 6-3 7 0 17-4 16-3 4 0 10-2 4 2 5 0 4 2 8-1 12 2 8 0 6 1-30 20-29 22 6 1 1 4 4 1 9-4 0 6-3 11zM36 344l0-6 2-3 4 5zM238 95l-11 3-1-2 11-3zM313 101l-2 6-3 3-1-6zM315 92l-7 3 0-2zM1660 65l10 2-14-1zM311 96l-5 6 2-5zM200 81l-5 2-3-2zM319 92l-4 4 2-5zM171 110l-9 2 4-3zM533 191l-8 3-1-2zM312 107l5-3 2 1zM152 114l-5 3 1-2zM317 98l-5 2 2-3zM312 99l-5 4 4-5zM244 91l-7 1 4-2zM39 331l-3 1 0-3z|
CN|China|M1460 326l-8-4 0-5-6-1-3-3-6 5-8-1-2 2-2 0 2 9-4-3-4 1-3-4-4-1-1-7-2 0-2-7-6 0-1-8 3-4-3-12-8-7 0 2-5-2-5-7-2 3-5-2-6 5-1 5-5 1-1-1-11-1-2 5-3-5-2 1-12 0-5-3-6-6-3 0-10-8-5 1-14-7-4-9 5 0-4-6-1-5-4-3-4-6-6-1-3-1-3-6-7-2 1-2-3-8-5-1-2-5 0-4 7-4 5 1 0-3 7-1 0-2 7-5 1-6-8-11 10-4 0-10 8 2 3-2-3-7 6-4 2-1 2 4 14 5 4 5 5 10 14 2 10 4 9 10 4-1 23 3 12 4 7 0 6-3 13-1 3-2 4-6-4-4 0-5 9 2 2-4 5 0 1-5 7-3 7 1-2-3-9-6-4 2-9-1-2-11 6 1 4-3-1-2 0-10-6-3 1-3 11-2 12 3 6 4 8 7 12 9 7 1 8 3 7 7 7 0 7-4 3 4-1 3 3 6 1 7-6-1-2 3 4 4 4 8-1 2-5-3 1 3-2 3-4 1 2 3-7-2-1 5-5 6-6 2-4 6-3-1 1-10-7-2-1 4-3 2-1 5-6 0 1 3 3 3 5 1 3 5 3 1 4-5 6 3 5 0 0 4-6 2-4 8 1 4 6 3 7 9 9 9-7-2 7 4 0 7 6 3 1 6-2 5-2 17 1 4-3 0-1 6-8 8 0 3-11 3-1 0-3-2 1 4 0 1-6 3-9 3 0 8-4-7 1-2zM1479 337l-1 9-4 4-5-3-1-6 2-4 7-1z|
BR|Brasil|M506 476l3 3 6-2 6-4 4-6-4-1 0-8-3-5 8 3 13-5 1-5 5 1-1 4 3 4-3 10 1 6 3 4 12-5 3 0 2-2 7-3 2 2 9 2 2-2 6-12 2-1 1 6 3 11 3 5-8 10-3 11 5-5 3 8 7-1 6-9 4 0 13 6 3 5-1 7 7-5 12 4 7-1 9 7 7 9 9 1 2 4 3 12-2 13-6 11-3 3-6 15-2-2-2 7 2 17 0 14-2 6 0 5-2 9-2 3 0 7-4 3-1 5-10-1-4 1-3 6-7 3-5 5-3 6 2 10 1 9-4 6-2 7-2 8-4 4 5-10-3-2-3 7 0 12-3 4-2-4 1-3-4-4-11-9-2 2-6-7-4 1 7-14 8-8 0-6-2-4-4-1 0-11-6 0-3-9-5-5-3 2-5-2-1-8-3-6 2-13-3-6-3-2-2-7-9 0-4-18-7-2-7-7-8-1-6-8-1-12-8 2-8 7-7 0-5 0-1-11-3 3-6 1-1-4-5-1 1-3-6-11 1-4 3-3 1-11 6-4 5-3 5 1 3-23-4-8 0-5 5-1-4-3 0-5 9 0 4-3zM608 488l-3 8-8 2-2-5 1-6 2-1zM589 496l2-6 1 3z|
AU|Australia|M1667 579l-1 13 4-1 4 5-2 11 2 9-2 5 1 6 4 2 5 5 1 11-1 5 3-1 3 3-2 6 4 5 1 13-4 9 0 7-14 22-6 7-11 8-9 11-5 4-8 11-4 2-8 1-12 6-2-2 0-4-11 6-3-3-6 0-2-2-2-5 3-4-1-8-4 1 4-4 1-6-6 6 3-6 4-4 2-5-6 5-5 3-7 6 1-11-2-1 1-4-5-4-3 0-4-3-12 1-10 4-8 0-11 6-5 5-8 1-3-1-9 1-11 6-8 0-6-5 2-5 4-2 4-10 0-6 2-10-1-9 1-5-1-7 4 0 1-4-1-10 4-7 1-6 4-6-1 5 5-5 12-8 3 0 21-7 11-12 0-5 6-7 1 8 2-5-1-2 6-1 1-7 12-11 4-2 6 8 8 0-1-3 6-10 7-7 1 2 6-2 1-3-4-3 17 7 6 2 2-4 2 3-4 7-3 0-1 6-4 7 10 9 2 3 4 2 4 6 5-3 4-5 5-12 1-9 3-11 4-10 2-2zM1601 779l11-1-5 7-7 7-1-2-6 5-4-1 0-4 3-3 1-6 2-5zM1602 569l1 1-4 4-2-2zM1581 744l-4 2-3-2zM1629 591l-3 0 3-4z|
IN|India|M1244 309l2-3 6 1 7-2-4-9-3-2-1-4-4-2 4-9 2 2 5-1 2-6 2-2 2-6 4-8-1-4 3-4-4-2-4-5-3-7 2-3 7 2 6-4 3-3 4 6 4 3 1 5 4 6-5 0 4 9 14 7-2 2-1 8 11 6 8 4 4-1 8 5 11 3 4 0-2-11 2-1 3 5 0 3 6 2 11-2-3-6 5-1 1-5 6-5 5 2 2-3 5 7 5 2-2 6-7 5 1 4-2 16-4-1 1 6 0 8-2 0-4-12-3 5-3-5 3-4-1-7-12 0-1-5-8-4-1 4 4 3-2 6 4 3 5 16 0 3-7 0-4 3 1 4-2 5-5 2-5 10-9 10 0 3-5 1-1 5-4 0 0 5 3 12-2 10 1 13-3 0-1 8-5 2-3 6-3-2-4-8 0-3-4-11-4-5-6-18-6-12-8-27 1-5-5-12-1 7-5 3-5-2-7-8 6-3-9-4zM1389 399l-1-14 2 6z|
AR|Argentina|M582 706l0 12 1 3 0 8 3 7 6 4 2 6 5 5-2 8-3 2-7 3-8 1-5-1 3 3 2 10-6 2-8-2 3 7 9 6-5-2 3 3-3 4 1 8-5 2 0 6 5 4 4 1 4 5-5 8 1 3-4 4 1 3 7 8-8-2-8 0-4-3-4-5-2 1-4-4 0-11-2-2 0-8-3-6 1-2-4-3-1-5-5-6-1-6-4-9-2-11 2-2-4-6-2-8 2-3-2-5 1-8-2-6-8-12 1-8-2-7 0-7 2-9 3 0-5-16 1-3 4-3-1-8 4-8 3 2 6 1 2 5 1-6 6 0 2 1 5 6 7 6 5 2 12 7 2 3-3 12 12 2 4-1 3-5 0-8 4 1 2 4 0 6-8 8zM588 861l-7-12 3 3 14 7 5 1-5 2z|
KZ|Kazajistán|M1230 184l-7 6-1 4-5-3-6 0-2-5-2-1-3-5-6-5-13 1-7-6-14-7-11 4 6 23-2 0-9-7-7 4-1-6-7-3-3-6-3-3 4-5 9 1-3-2 1-4-2-4-9-1-8 4-7-8-4 0-3-4 0-11 6 3 0-5 8-6 12 1 7 5 0-2 5 2 3-2 8-1 3 3 11-1-1-4-7-3 4-2-1-3 4 0-6-4 4-2 14-4 9-1 5-3 8 1 4 6 5-1 7 2 0 3 13-6 0 3 6 3 17 15 3-3 4 3 8-1 13 8 6 0 5 3-6 4 3 7-3 2-8-2 0 10-10 4 8 11-1 6-9-4-17 0-5-2-3 1 1 4-9-3z|
CD|República Democrática del Congo|M1048 546l-10 2-3 6 1 11-2 6 4 6 4-1 0 9-4 0-4-7-7-4-9-2 0-3-6 1-2-4-9 3 0-7-2-6 0-6-1-10-6-1 0-2-6 1-1 7-10 0-3-6-1-7-3-3-18 0-4-1 1-5 3-3 2 1 5-4 2 5 8-11 1-10 4-7 4-5 2-19 3-11 0-6 5-6 6 5 10 2 2-4 9-2 5-1 1-2 11 2 4 5 9-1 6 8 0 8 2 3-7 9-2 16-4 8 1 2 2 13 0 4 2 12 3 5z|
DZ|Argelia|M927 218l-2 3 1 9-5 8 1 5 7 8 2 13-1 1 3 8 0 17-2 3 4 11 7 2 2 5-24 19-9 10-9 3-6 0 1-5-8-4-3-5-31-28-20-16 0-3 1-8 8-6 9-2 3-4 7-4-1-4 8-3 6 0 1-2-3-6 0-10-2-2 11-6 7-4 13-2 8 1 5-3z|
GL|Groenlandia|M815 2l14 1-27 1 17 1 10-1-6 2 11-1 15 0 14 0-20 3-8 0 0 2-11 3 12 2-1 1-12 1 6 1 1 2-4 0 3 3-11 1 7 1-7 2-7-2-10 2 11-1 6 2-2 2-8-1 9 3 0 4-9 0-5-3-5 2-6-1-4 2 25 2-17 5-17 3-7-2-10 7-10 4-16 1-4 2 2 3-3 3-9 5-10 13-5 1-6-4 2-2-10 1-2-7-5-9 2-5-3-1 4-5-3-1 7-6 8 0 6-6-13-1 1-2 9 2 2-3-4-1-11-1 5-9-5-4-16-2-17 1 1-2-8-1 16 0 0-1-10 0-10-1 2-1 24-2 7-2-9 0 10-2 11 0 3-1 22-1 17 1-4-1 18 1 1-2 26-1 24 0zM700 39l-7 2-4-2 4-2zM802 36l-9 0 1-1 7-1z|
MX|México|M280 248l13-1-1 1 16 8 14 0 2-3 9 0 4 8 0 7 5 5 7-7 4 1 2 5 0 5 3 6-1 7 8 5 1-1-6 11-4 13-1 7 1 7 4 14 3 0 3 4 14-4 8-5 5-12 3-2 10-2 7 1-2 4-6 9 1 1-4 9-2-1-6 5-10 0-3 4 5 6-1 2-7 0-4 6-1 6-7-12-5-2-4 3-6 2-6-2-5-4-10-5-4-5-8-3-2-4-5-3-2-8 5-8-1-8-4-10-3-5 0-3-4-4 1-5-4-7 1-4-2 0-3-8 0-12 2-3-8-5-3 12 4 13-1 4 3 8-1 6 1 7 3 10-4 4 0-5-6-9 1-10-2-5-3 2-4-8 4-1 3-3-3-7-2-3 1-7z|
SA|Arabia Saudí|M1161 344l-15 3-5 3-4 8-12-3-11 1-2 7-3-8-3-3-6-14-7-5-3-6-1-10-5-9-4-2-2-7-12-20-3-1 1-8 5 1 4-5 4 0 2-4-6-7 11-4 6 1 10 6 15 13 9 1 5 1 2 3 4 0 2 5 7 7 1 5 5 9 3 1 2 3 6 9 14 2 3 5-2 15z|
SD|Sudán|M1066 414l-1-5-4-5 0-10-6 1 2 7-6 10-3 0-4-4-7 7-5-2-7 1-5-7-4 1-2 10-2 2-4-1 1-8-5-8-3-13-3-1 2-4 5-17 5-1-1-27 0-3 5 0 0-15 64 0 2 6 1 12 1 5 7 6-6 7-3 0 0 6-2 8 1 7-2 11-3 1-2 6-1 7-4 2z|
ID|Indonesia|M1487 470l1 3 4 5 7-1 4-4 7 3 5-2 1-6 4-6 0-7 2-3 9 2 1 3-3 1 5 10-1 2 7 8-6-1-3 6 1 8-8 7 2 6-4 8-7 4-1-6-4 1-4-4-2 3-5 1 0-3-8-1-1-12-4-5-2-8 0-8zM1419 446l5 8 8 7 7 9 1-2 8 11 5 2 2 11 3 1 1 6 6 5 2 4-1 5-1 14-7 2-4-6-7-7-5-7-3-8-3-10-7-9-3-11-5-4-4-9-3-2-6-7-1-6 4 2zM1662 504l-3 33-1 16-5-7-6 0 2-7-5-13-11-7-4-1-3-3-4-1-1-4-4 6-1-6-5-4 10-2 1-3-9 1-1-5-6-1 2-5 7-3 8 3 1 4 0 6 4 9 3 0 5-8 5-2 3-4 11 7zM1570 481l-23 1-2 4 4 9 5-4 10-1-5 5-6 5 5 9-1 3 4 6-8 3 0-5-3-4 0-7-4 3 1 5-1 10 0 4-6-1 2-11-1-4-2 0-1-5 3-7 5-19 4-5 11 4 6 0 6-7 1 2zM1479 532l1 4 10 1 2-4 10 4 1 4 7 1 2 2 0 7-7-4-3 1-12-2-10-4-1 1-11-3 0-2-5-2 3-7 6 0zM1593 473l-2 6 4 4-5-2-2 6-2-11 2-5 2 4zM1603 507l2 7-6-4-7 1-2-5 8 0zM1551 551l-10 0 1-3 4-1 4 2 8 0zM1537 547l0 3-12 3 0-4zM1569 552l0 4-4 5-4 1 1-5zM1469 503l3 1-1 4-4-2-1-5-4-1 3-4 2 1zM1643 548l-3 0 2-6 5-2 1 3zM1545 560l-2 2-6-7 4-1zM1584 509l1 3-3 2-4-5zM1518 548l-3 3-3-5 4-1zM1522 552l-2-4 4 0zM1476 509l0-5 4 2zM1625 531l-3-1 3-4zM1507 539l-3-2 6-1zM1562 519l-3 8-1-1 3-8zM1422 478l-1 2-3-6zM1426 494l2-2 2 6zM1604 544l4-6-1 4zM1605 485l1 3-4-1zM1575 499l-5 1-1-2zM1558 525l-1-4 2-1zM1631 490l5 3-3 0zM1624 533l-3 3 1-5zM1578 544l-3 1 4-3zM1590 498l-4-1 2-2zM1631 497l8 1-4 1zM1561 497l0-3 2 0zM1591 468l2-3 0 4zM1571 546l-4 2 0-2zM1603 498l-1 2-3-1zM1524 514l-1-1 1-4zM1589 491l-2 0 0-4z|
LY|Libia|M931 264l4-4-1-5 7-6 0-5 4 2 6-1 9 4 2 5 3 3 7 1 8 6 4-2 2-4-1-5 3-5 5-3 8 3 1 2 7 2 3 2-2 2 0 8 2 7 2 51 0 15-5 0 0 3-44-28-5 3-4 3-4-4-8-3-2-5-7-2-4-11 2-3 0-17-3-8z|
IR|Irán|M1154 216l5-4 6-2 16 5 6 5 4 0 2 7 0 9-2 1 3 4-1 3 3 11 5 1 1 4-4 7 7 9 5 2 1 7 3 1 0 3-6 3-1 7-13-1-10-3-3-8-3-2-7 5-7-2-7-6-7-3-3-7-5-8-5-1-3 3-5-7 0-6-3-4-6-4-6-7 3-7 0-5-5-1-4-8-3-5 0-3-3-7 4-1 4 4 3 1 2-1 6-4 3 1-1 4 4 3 2 5 6 1 6 5 5 1 9-2z|
MN|Mongolia|M1294 141l16-9 9 1 3 3 13 2 3-2-5-7 2-5 17 5 4 4 7 3 7-2 14 3 5 4 11 0 9-2 3-4 13 3 2 11 9 1 4-2 9 6 2 3-7-1-7 3-1 5-5 0-2 4-9-2 0 5 4 4-4 6-3 2-13 1-6 3-7 0-12-4-23-3-4 1-9-10-10-4-14-2-5-10-4-5-14-5z|
PE|Perú|M489 517l-5-1-5 3-6 4-1 11-3 3-1 4 6 11-1 3 5 1 1 4 6-1 3-3 1 11 5 0 7 11-2 9 2 4-2 5 0 5 4 8-2 6-2 5-2 1-7-7-6-5-8-4-8-5-5-6-4-6 1-2-7-14-3-3-8-20-8-14-6-5 1-2-3-11 5-7-1 5 5 3 4 4 2-3 1-9 3-3 6-3 6-8 2-10 2 0 4 6 3 2 3 8 4 1 4-2 4 1 5 4-3 7z|
ZA|Sudáfrica|M1037 649l11 2 3 14-1 11-3-2-4 5 2 5 4 1 1-3 4 0-4 13-5 5-6 11-14 14-7 5-9 3-6-1-7 0-2 2-11 3-6-6-3-7 2-1 0-7-3-5-6-16 4-4 2 4 8 2 5-3 1-26 4 8-1 6 5 0 5-5 4-6 8 4 4-2 2-6 5-3 2-5 6-6zM1033 704l2-5-4-5-5 3-4 5 2 5 3 2z|
TD|Chad|M1009 340l1 27-5 1-5 17-2 4 3 1 3 13-2 0-12 14-6 1-3 7-5 0-5 3-1-2-6 3-2-8-7-9 2-2 8 0-4-8 0-6-3-8-2-1-3-4-1-5 5-10 6-9 1-22 2-3-5-8-1-11 5-3z|
ML|Malí|M816 392l0-4-4-5-1-8 5-6 3 3 1-2 9 0 20 0 1-6-2-2-3-61 10 0 31 28 3 5 8 4-1 5 6 0 0 16-2 9-2 3-12 0-6 3-6-1-9 6-5 7-4-1-2 8-5 4-1 10-3 2-1-4-4 4-4-2-2 2-2-9-3-8-10 4z|
AO|Angola|M1010 566l0 16-11 0 0 22 1 4 6 8-11 3-12-2-4-3-24 0-5-3-7 2 0-10 1-2 3-16 5-7 3-10-5-15 2-5-6-17 4-2 18 0 3 3 1 7 3 6 10 0 1-7 6-1 0 2 6 1 1 10 0 6 2 6 0 7zM950 520l-3 3-1 5-2-6 5-4z|
NE|Níger|M953 383l-6 4-6-2-7 1-3 3-5 0-5-4-4 3-4-5-4-2-8 4-3 6 0 7-4-5-3 3-1-6-3 1-3-3 1-3-3-2-2-9 6-3 12 0 2-3 2-9 0-16 9-3 9-10 24-19 8 3 4 4 4-3 1 11 5 8-2 3-1 22-6 9-5 10z|
ET|Etiopía|M1074 444l-4-9-6-7-3-3 1-3 5-1-1-7 1-8 4-2 1-7 2-6 3-1 2-11 4-2 1 2 2-5 4 3 3-1 9 3 9 13-3 6 1 5 6 0-1 3 4 9 3 3 17 7 6 0-17 23-5 0-12 7-6-2-7 6-8-1-6-6-5 0-2-7z|
CO|Colombia|M485 396l-3 2-6 9-4 9 3 1 2 5-1 7 3 4 10 0 3 6 11-1-2 13 2 8-3 4 4 4 2 9-4-7-4 3-9 0 0 5 4 3-5 1 0 5 4 8-3 23-4-4 3-7-5-4-4-1-4 2-4-1-3-8-3-2-4-6-2 0-6-4-1 1-5-3-8-6 1-6 6-5 3-7-2-1 1-5 1-14-3-5 4-6 0-5 3 5-1-4 8-7 2-8 3-4 3 2 2-4 4 1 10-9z|
BO|Bolivia|M501 615l2-6-4-8 0-5 2-5-2-4 2-9-7-11 7 0 8-7 8-2 1 12 6 8 8 1 7 7 7 2 4 18 9 0 2 7 3 2 3 6-2 13 0-2-6-4-5 0-9 3-1 6 0 12-2-1-6 0-1 6-2-5-6-1-3-2-4 8-4 0-3-11-4-6 0-8-4-3-1-7z|
MR|Mauritania|M811 375l-6-10-4-3-11 0-2 5 4-12 0-8-2-6 2-6-3-6-1 2 0-4 22 0 0-12 6-3 1-18 18 0 0-9 20 16-10 0 3 61 2 2-1 6-20 0-9 0-1 2-3-3z|
EG|Egipto|M1078 322l-64 0-2-51-2-7 0-8 2-2 11 2 9 4 7-5 6 0 3 3 11-1 5 12-3 12-6-5-4-10-1 2 3 8 4 4 3 9 10 19 1 7z|
TZ|Tanzania|M1060 555l-5-2-7-7-2-7-3-5-2-12 0-4 2 0 6-9-1-6 1-6-2-4 19-1 21 16 1 4 8 8-3 9 0 3 4 6-1 3-1 7 3 11 3 4-2 3-9 4-3-1-3 3-9-2-4 1-2-4 0-7z|
NG|Nigeria|M953 383l3 4 0 5 3 3-1 4-3 3-8 19-3 11-4 5-3-5-3 1-6 7-3 9-14 4-2-3-1-6-3-4-4-3-8 0 0-20 2 0 4-11-1-8 0-7 3-6 8-4 4 2 4 5 4-3 5 4 5 0 3-3 7-1 6 2z|
VE|Venezuela|M546 421l1 2-6 6 2 3-4 3-2 6 3 5-1 5-13 5-8-3 3 5 0 8 4 1-4 6-6 4-6 2-3-3-2-9-4-4 3-4-2-8 2-13-11 1-3-6-10 0-3-4 1-7-2-5-3-1 4-9 6-9 3-2-3 3 1 6-3 7 2 5 3-5-1-9 10-4 7 3 1 5 11-2 2 3 5 1 6-3 5 0 3 6 4-1 4 4-3 7z|
PK|Pakistán|M1271 227l3 4-6 4-7-2-2 3 3 7 4 5 4 2-3 4 1 4-4 8-2 6-2 2-2 6-5 1-2-2-4 9 4 2 1 4 3 2 4 9-7 2-6-1-2 3-3 0-3-7-3 0-2-5-9 2-17 0 1-7 6-3 0-3-3-1-1-7-5-2-7-9 9 3 9 0 10-3 0-8 8-6 4 1 1-2 0-7 3-3-3-3 6-1-1-3 2-5-3-6 5-5 10-1 7 2 3 6z|
NA|Namibia|M1006 616l5-1 5 2-5 2-4 3-1-3-13 2-1 27-5 0 0 20-1 26-5 3-8-2-2-4-4 4-5-9-2-7-1-10-2-6 0-14-5-9-5-15-4-6 0-6 7-2 5 3 24 0 4 3 12 2z|
MZ|Mozambique|M1048 651l6-8 4-11-2-6 2-5 0-12-9-5-4 0 0-3-1-4 17-8 2 5 4-2 1 7-2 4 5 9 0-4 3-4 1-10-7-9-1-9 4-5 4-1 9 2 3-3 3 1 9-4 2-3 0 30-1 7-4 7-4 4-11 6-5 7-9 8 3 23-3 11-10 5-4 5 1 6-4 0 0-6 1-11z|
TR|Turquía|M1088 189l6-1 4 3 2 6 6 3 0 1-4 1 3 7 0 3 3 5-10-1-2 1-8 0-7 3-6-1-3 1-4-1 0 4-3 2 0-6-3 2-5-2-4 4-4 1-8-5-3 0-1 4-4 1-3-4-8-3-2-5-5-2 4-1-3-6-2-1 2-6 12 0 3-2-3-4 10 1 5-4 5-2 13 3 3 2 9 2 9 0zM1022 186l4 6-6 0-4 2-3 0 2-5-1-2 4-2z|
ZM|Zambia|M1045 601l-8 3-1 4-5 3-6 8-9-2-5-2-5 1-6-8-1-4 0-22 11 0 0-16 2 4 6-1 0 3 9 2 7 4 4 7 4 0 0-9-4 1-4-6 2-6-1-11 3-6 10-2 7 7 5 2 4 9-2 2 0 12-2 1-2 7 3 3-17 8z|
CL|Chile|M497 621l2-1 2-5 3 4 1 7 4 3 0 8 4 6 3 11 4 0 1 8-4 3-1 3 5 16-3 0-2 9 0 7 2 7-1 8 8 12 2 6-1 8 2 5-2 3 2 8 4 6-2 2 2 11 4 9 1 6 5 6 1 5 4 3-1 2 3 6 0 8 2 2 0 11 4 4 2-1 4 5 4 3 8 0 8 2-4-1-5 3 2 6-5-1 0-5-3 3-9-4-3-2 5 0-6-3 0-2-7-4 1-4-8-13 0-3-6-4-2-4 5 1 2-5-2-2 2-3-3-2-4-16-5 1-3-4-2-12-6-11 1-3 0-11 1-3-1-10-1-8-6-14 1-5-3-5 1-4-2-23-4-15 1-1 0-10-3-12zM581 849l7 12-8 0-7-2 12-1-7-3 3-2-6-1 2-4zM527 792l-3-9 3 1 3 6zM546 833l-3-2-2 1 0-6zM532 800l2 5-4-4zM591 863l2 2-10-4zM569 855l-4 1-3-3zM542 825l-5-4 1 0zM576 857l-4 1 0-2zM596 863l-6-2 5 0zM537 826l-2-4 3 2zM536 802l-1-3 3 1z|
MM|Birmania|M1420 334l-4 0-2 4-5 0 0 9-1 1 3 6 4 5 3 6-2 10 6 8 1 4 4 10-4 8 0 4-2-4 1-7-2-11-6-13-3-12-4-6-1 6-10 5-3-1 0-12-4-9-4-4 3 0-6-5-5-5 0-9 2 0 0-8-1-6 4 1 2-16-1-4 7-5 2-6 0-2 8 7 3 12-3 4 1 8 6 0 2 7 2 0 1 7 4 1 3 4 4-1z|
AF|Afganistán|M1217 216l6 1 2 1 10-4 2-6 4 4 3 8 6-5 9 1-1 2-10 1-5 5 3 6-2 5 1 3-6 1 3 3-3 3 0 7-1 2-4-1-8 6 0 8-10 3-9 0-9-3 4-7-1-4-5-1-3-11 1-3-3-4 2-1 0-9 6 3 3-4 6-4 1-5 4-3z|
SO|Somalia|M1109 498l-3-7-1-27 5-9 12-7 5 0 17-23-6 0-17-7-3-3-4-9 1-3 1-4 7 8 8-3 4 1 5-4 8 0 6-2 4-4 2 2-1 17-8 19-1 6-6 12-10 15-10 9-13 17z|
SS|Sudán del Sur|M1066 453l-2 4-3-1-5 3-5-2-2 2-6-8-9 1-4-5-2-5-3-3-1-4-7-6-1-5-4-4 2-2 2-10 4-1 5 7 7-1 5 2 7-7 4 4 3 0 6-10-2-7 6-1 0 10 4 5 1 5 1 7-5 1-1 3 3 3 6 7 4 9z|
CF|República Centroafricana|M1012 420l4 4 1 5 7 6 1 4 3 3 2 5-11-2-1 2-5 1-9 2-2 4-10-2-6-5-5 6 0 6-6-2-5 1-2 10-1-5-5-7-3-11 1-7 4-9 6-3 1 2 5-3 5 0 3-7 6-1 12-14 2 0 5 8-1 8z|
UA|Ucrania|M1067 154l-11 3-4 2 3 7-6 4-3-4-5-2 5-3-9-2 3-2-8 0-4 8-7-1 3-7 4-2-5-6-7-3-5 1-7 3-10-1-3-3 1-4 0-3 7-7-3-4 3-2 7 0 16 3 10-5 9-1 4 3-1 3 4 1 2 3 6 2 4-1 12 5 1 10-7 2z|
MG|Madagascar|M1153 582l2 18-2 4-3-3 0 9-2 8-8 25-9 25-2 2-9 3-6-4-1-4 1-6-2-11 2-5 4-7 2-7-2-8 0-7 4-8 10-4 8-9 2-7 4-2 1-6 3-3z|
KE|Kenia|M1066 492l0-8 6-11 0-7-6-13 8-9 2 1 2 7 5 0 6 6 8 1 7-6 6 2-5 9 1 27 3 7-8 7 0 4-5 11-8-8-1-4z|
MA|Marruecos|M872 231l2 2 0 10 3 6-1 2-6 0-8 3 1 4-7 4-3 4-9 2-8 6-1 8 0 4-6 2-8-1-4 6-3 9-9 10-1 8-4 6-12 0 4-8 3-9 5-5 4-12 5-4 4-8 8-3 6-5 4-7 0-9 4-8 3-4 9-6 6-12 6 3z|
BW|Botsuana|M1016 617l5 13 8 7 1 8 6 1 1 3-6 4-6 6-2 5-5 3-2 6-4 2-8-4-4 6-5 5-5 0 1-6-4-8 0-20 5 0 1-27 13-2 1 3 4-3z|
FR|Francia|M923 151l-8 7 5 3-2 5 4 8-1 1-6 4-10-4-5 5 1 3-7-1-2 0-14-3-1-2 2-1 3-14-6-10-10-4 0-3 7-2 2 2 6 0-1-7 7 3 2-3 7-3 0-3 4-2 7 7 8 2 2 1 9 3zM932 185l-2 4-3-6 4-4z|
TH|Tailandia|M1420 334l4 6 3 0 1 4 0 10 5-4 4 2 3-4 4 2 5 6 1 5 6 7 0 9-1 1-11 0-4 6 5 14-7-8-5 0 0-5-5 0 1 9-3 14 2 8 1-1 4 8 1 8 7 3 3 4-1 3-4 2-1-5-5-1-9-14-2-1 1-13 0-4 4-8-4-10-1-4-6-8 2-10-3-6-4-5-3-6 1-1 0-9 5 0 2-4z|
ES|España|M877 177l1 2 14 3 1 1 1-1 7 1 0 3-6 4-5 1-7 10 2 5-12 14-11 0-7 4-4-6-5-1 4-13-3-3 3-1 1-8 4-4-2-2-11 0-1-7 8-5 15 3zM900 203l-4-2 4-2zM794 279l-1-2 4-1z|
CM|Camerún|M925 449l3-9 6-7 3-1 3 5 4-5 3-11 8-19 3-3 1-4-3-3 0-5 2 1 3 8 0 6 4 8-8 0-2 2 7 9 2 8-4 9-1 7 3 11 5 7 1 5-3 3-7-2-6 0-11-1 0 1-9-1 1-6-2-6z|
TM|Turkmenistán|M1159 190l5 0-1-4 6-5 7 3 5 6 7 1 4 7 11 7 14 7 0 4-4-2-4 3-1 5-6 4-3 4-6-3-2-7-4 0-6-5-16-5-6 2-5 4-2-10-4-3 0-4-2 0-2-7 5 2 4-1-6-8-4 1 1 5-3-4 7-4 9 7z|
YE|Yemen|M1168 361l-4 3 0 4-3 3-12 5-4 4-3 0-7 4-6 1-3 4-6 2-3-2-5-21 0-5 2-7 11-1 12 3 4-8 5-3 15-3zM1178 391l-5 2 0-3z|
PG|Papúa Nueva Guinea|M1658 553l1-16 3-33 19 10 6 7 0 4 11 7 0 3-4 0 0 5 4 6 2 7 7 4-1 3 4 2-2 3-3-3-11-2-5-8-2-7-8-3-9 5 1 5-4 3zM1724 517l-2 8-10 7-4 0-7-4 0-2 15 0 4-4 0-6zM1743 535l-4 0-2-5 2-3zM1727 521l-3-11 4 6zM1697 500l-4 1 0-1z|
UZ|Uzbekistán|M1230 184l-2 4 16 5-6 4-4 0-3-2-1-3-3 2-4 7-4 0-1 2 4 2 3 6-2 6-6-1 0-4-14-7-11-7-4-7-7-1-5-6-7-3-6 5 1 4-5 0-6-23 11-4 14 7 7 6 13-1 6 5 3 5 2 1 2 5 6 0 5 3 1-4z|
SE|Suecia|M940 87l5-5-2-16 3-3 5 0-2-2 4-4 0-3 7-4-1-2 8-4 6 1 3-3 12 4 3 9-7 0-5 5-1 4-11 5-3 6 1 4 7 4-2 4-7 2 0 8-2 5-6 0-2 4-6 0-2-8-5-8zM973 96l-3 2-1-3z|
IQ|Irak|M1096 217l2-1 10 1 4 8 5 1 0 5-3 7 6 7 6 4 3 4 0 6 5 7-3 0-4 0-3 6-9-1-15-13-10-6-6-1-3-9 9-6 2-3 0-12z|
PY|Paraguay|M565 634l3 6 1 8 5 2 3-2 5 5 3 9 6 0 0 11 0 8-3 5-4 1-12-2 3-12-2-3-12-7-5-2-7-6-5-6 0-12 1-6 9-3 5 0 6 4z|
ZW|Zimbabue|M1048 651l-11-2-1-3-6-1-1-8-8-7-5-13 9 2 6-8 5-3 1-4 8-3 0 3 4 0 9 5 0 12-2 5 2 6-4 11z|
JP|Japón|M1580 194l5 5 3 5 0 8 3 6 0 3 5 5-2 6-5-3 0 5-3-3 0 3-7-1-1 8-3 0-7-8-7 3-10 2 5-10 11-2 3 2 1-8 6-3 2-7-2-8-5-8 0-4zM1582 173l6 5-6 2 1 5-10-3-6 1 6 4-3 2-6-8-1-4 5 1-7-14 15 8zM1556 241l4 5 1 10-2 3-4-2-2-6 1-3-3-4-2 3-3-4 5-4zM1571 239l-1 4-4-2-2 6-4-5 0-4 6-2z|
DE|Alemania|M932 151l-4-1-5 1 3-8-9-3-1-4 0-4 0-6 4 0 2-8 0-2 6 1 2-3-1-5 4 0 8 5 5-3 7 4 0 5 2 2 1 10-11 3 1 5 6 4-5 3 1 5-4-2-8 3z|
CG|República del Congo|M940 514l4-4-2-8 5 0 0-3 9 4 2-4 0-9-3-4 3-7-1-4-6 1 1-7 6 0 7 2 3-3 2-10 5-1 6 2-3 11-2 19-4 5-4 7-1 10-8 11-2-5-5 4-2-1-1-2-5 4z|
VN|Vietnam|M1460 326l-3 4-3-1 0 6-2 2 0 7 11 15 5 4 6 7 4 12 2 9-1 0 0 9-11 9-2 4-8 8 1-10-4-4 2-3 4-1 1-6 7-4 0-8-2-5 0-5 0-4-2-5-4-4-2-3-12-14-5-4 4-4-6-7-5 0-8-11 2-2 8 1 6-5 3 3 6 1 0 5z|
MY|Malasia|M1531 454l-9-2-2 3 0 7-4 6-1 6-5 2-7-3-4 4-7 1-4-5-1-3 9 4 0-7 3-3 7-3 5-10 4 4 2-7 1 4-1-4 3-2 5-13 8 7 7 4-1 3-5 1 2 4zM1433 437l5 1 1 5 4-2 1-3 5 6 3 5 1 14 4 9 0 3-8-4-8-8-4-8z|
FI|Finlandia|M991 55l-3-9-12-4 3-1 3 2 10 1 5-6 6 0 5 1-1 3 0 3 5 2-3 3 4 4 0 5 4 4-2 1 7 4-8 8-5 4-20 3-2-3-5-1 1-5-3-4 13-10 3-3z|
CI|Costa de Marfil|M834 409l2-2 4 2 4-4 1 4 3-2 6 6 6-2 3 3 1 10-4 10 2 12-1 1-11-1-5 1-9 5 0-11-6-5 2-4-1-4 4-6-2-8z|
PL|Polonia|M996 128l3 4-7 7 0 3-4-2-9 1-4-2-11-6-8-1-1-10-2-2 0-5 10-4 8-2 6 2 14 1 3 2 2 7-2 3z|
NO|Noruega|M976 42l-3 3-6-1-8 4 1 2-7 4 0 3-4 4 2 2-5 0-3 3 2 16-5 5-3-3-10 8-7 0-4-2 2-4-4 0 1-9 0-5 12-5 1-2 6 0 7-5 6-8 7-6 9-3 7-4 15-2 5-3 7 1 0 2 7-2 10 2 0 2-7 3 1-3-5-1-6 0-5 6-10-1-3-2zM958 44l-7 1 5-1z|
OM|Omán|M1168 361l-7-17 15-7 2-15-3-5 2-15 3-1 5 7 8 2 8 11-6 13-2-2-2 7 1 5-6 3-1 5-4 0-2 6-6 0z|
IT|Italia|M920 161l4 0 2-3 3 4 2-4 4 1 1-4 8-1 1 2 7 1 0 6-7 1 1 7 5 5 2 5 6 5 4 0 0 3 10 5 3 4-8-3-2 4 3 6-7 7 3-6-3-8-10-8-5-1-10-9-3-7-6-3-6 4-4-8zM959 215l0 5-3-1-10-6 1-3 5 1 10-1zM933 195l-1 8-4 2-2-2 1-4-2-7 5-2z|
BF|Burkina Faso|M883 403l-5-1-4 1-11 0 0 11-3-3-6 2-6-6 1-10 5-4 2-8 4 1 5-7 9-6 6 1 2 9 3 2-1 3 3 3 3-1 1 6-2 4-3-1z|
NZ|Nueva Zelanda|M1732 780l7-2-4 5-16 10-1 3-9 2-12 9-10 6-7 0-1-2-4 0 1-3 6-4 12-6 18-8 21-15zM1767 740l-3 7-2 4 2 2 3-5-2 8 4 2 6-2 2 0-11 11-2-1-18 13-5 3-2-2 6-4 3-5-3-3 7-4 6-7 2-8 2-14z|
PH|Filipinas|M1543 348l0 5 3 5-1 6-2 2 0 5 3 9 4-2 5 4 0-2 5 9-4-1-6-7 2 5-6-5-2 2-4-1 1-5-5-3-3-11 3 1-2-10-1-7zM1576 416l3 15-1 3-3-4-2 4 2 6-2 3-6-5-2-5 1-3-4-3-6 1-2 5 0-7 7-6 4 4 4-6 3 0 0-6zM1558 417l-4-5 3-2-1-6 4 0zM1569 394l2 8-2 0-7-11 5 0zM1557 399l-2 5-4 3 0-9zM1527 422l9-16 1-6 2 6-5 5-1 5zM1544 385l3 6-2 3-6-10zM1567 401l3 7-3 1 0-5-4-5zM1560 414l0-4 2-9 1 5zM1566 412l-3 1 1-4zM1560 394l-4 2 0-5z|
GA|Gabón|M952 469l-1 7 6-1 1 4-3 7 3 4 0 9-2 4-9-4 0 3-5 0 2 8-4 4-11-15-2-9 2-2 2-11 10 0 0-8 0-1z|
EC|Ecuador|M459 486l-2 10-6 8-6 3-3 3-1 9-2 3-4-4-5-3 1-5 3-6-3 1-3-4 0-8 4-8 0-6 7-3 0-2 8 6 5 3 1-1zM372 491l-3 2 2-4z|
GN|Guinea|M821 421l-5-11-7 1-5 6-2-6-4-3-3-5 2-4 6-2 0-7 8 3 5-1 3 4 10-4 3 8 2 9-1 5 2 8-4 6-6 1 0-7z|
UG|Uganda|M1066 492l-19 1-5 2 2-16 7-9-2-3 0-8 2-2 5 2 5-3 3 1 2-4 6 13 0 7-6 11z|
GH|Ghana|M878 402l2 6-1 6 3 9-1 11 3 5-17 10-6-2 1-1-2-12 4-10-1-10 0-11 11 0z|
RO|Rumanía|M1021 164l7 1-3 3-2 6-7-2-7 3-11-1-3-3-7-3-5-8 3-1 6-9 2-1 10 1 7-3 2 0 7 10z|
GB|Reino Unido|M874 129l-9-3 7-4-1-4 5-1 1-4-4-3-5-1 2-6-5 3 4-7-4 0 2-3 3-6 9-1-5 6 9-1 1 1-4 6 3 4 2 5 5 3 1 5 6 4-5 7 3 0-5 3-8-1-3 2-6 0-9 3 6-6zM862 113l-8-1 5-4 5-1 1 5zM862 94l0-3 3-1z|
LA|Laos|M1427 319l8 11 5 0 6 7-4 4 5 4 12 14 2 3 4 4 2 5 0 4-3 3-2-2-3 5-4-3 1-1 0-9-6-7-1-5-5-6-4-2-3 4-4-2-5 4 0-10-1-4-3 0-4-6 3-9 4 3-2-9z|
GY|Guyana|M540 446l-3-5 2-6 4-3-2-3 6-6-1-2 4 4 10 14 0 4-5 11 7 16 1 0-3 0-12 5-3-4-1-6 3-10-3-4 1-4z|
BY|Bielorrusia|M1032 124l-10 5-16-3-7 0-3 2-2-4 2-3-2-7 6 0 4-5 4-2-1-2 6-3 13 3 5 10 5 3-6 0z|
SN|Senegal|M811 375l1 8 4 5 0 4-5 1-8-3-8 0-9 3 0-6 5 0 4-3 7 1-6-3-8 2-3-8 3-9 2-5 11 0 4 3z|
KG|Kirguistán|M1234 197l4 0 6-4-16-5 2-4 3-4 9 3-1-4 3-1 5 2 17 0 9 4-7 5 0 2-7 1 0 3-5-1-7 4 0 4-9 1-2-2-11 0-1-2z|
SY|Siria|M1065 225l3-2 0-4 4 1 3-1 6 1 7-3 8 0-4 4 0 12-2 3-9 6-9 8-6-3 0-5 3-5-3-3z|
UY|Uruguay|M610 730l-1 4-5 4-6 0-6-3-4 0-4-4-1-10-1-3 0-12 4-1 6 7 2-2 11 9 4 4-1 3z|
KH|Camboya|M1467 375l0 5 2 5 0 8-7 4-1 6-4 1-2 3-8-4-2-5-5-14 4-6 11 0 4 3 3-5 2 2z|
TN|Túnez|M941 244l0 5-7 6 1 5-4 4-2-13-7-8-1-5 5-8-1-9 2-3 5-2 4 4 3-1-3 3 3 8-5 7 1 2z|
NP|Nepal|M1344 280l2 11-4 0-11-3-8-5-4 1-8-4-11-6 1-8 2-2 5-1 10 8 3 0 6 6 5 3z|
SR|Surinam|M577 445l-2 2 1 8 2 3-4 9-2-2-7 3-2 2-1 0-7-16 5-11 2-3 5 2 6-2 5 1z|
TJ|Tayikistán|M1223 217l2-6-3-6-4-2 1-2 4 0 4-7 3-2 1 3 3 2-8 2 1 2 11 0 2 2 9-1 2 5 5 1 3 8-9-1-6 5-3-8-4-4-2 6-10 4z|
BD|Bangladés|M1358 322l-5-16-4-3 2-6-4-3 1-4 8 4 1 5 12 0 1 7-3 4 3 5 3-5 4 12 0 9-7-15-3 2-2-4 1 6-6 4z|
NI|Nicaragua|M423 373l-4 17-1 2-1 11-12-1-9-13 2-1 4-2 1-4 5 0 6-7 2 1z|
KP|Corea del Norte|M1523 207l-5 2-1 4-5-2-1 2-5-2 1-4-3-6-6-3 5-6 1-5 7 2-2-3 4-1 2-3-1-3 5 3 1 2-2 3 3 6-7 7 2 3z|
ER|Eritrea|M1079 379l-1-7 2-8 0-6 3 0 6-7 4 15 3 6 8 4 7 10 4 4-4 2-9-13-9-3-3 1-4-3-2 5-1-2z|
MW|Malaui|M1061 589l-3-3 2-7 2-1 0-12 2-2-4-9 9 5 0 7 2 4-4 5 1 9 7 9-1 10-3 4 0 4-5-9 2-4-1-7-4 2z|
BJ|Benín|M887 438l0-21-2-7-3-2 1-5 3-4 3 1 2-4 3-3 4 5 1 8-4 11-2 0 0 20z|
GR|Grecia|M1014 187l1 2-2 5-5-2-7 1-2 4-3-2 0 3 4 5-4 3 7 4 1 3-5-1 0 6-5 2-5-8 4-3 5 3-2-3-7 0-6-9 2 0 3-7 9-3 8-2 4 2zM1012 229l4 2-7 1-7-3zM1004 207l1 3-5-4z|
HN|Honduras|M423 373l-7 3-2-1-6 7-5 0-1 4-4 2-2-3 1-3-4 0-4-5 1-3 7-6 3-2 7 1 3-1 8 1 2 5z|
BG|Bulgaria|M1022 186l-4-1-4 2-5 3-4-2-8 2-3-7 3-5-2-2 0-5 3 3 11 1 7-3 7 2-4 9z|
GT|Guatemala|M373 377l1-6 4-6 7 0 1-2-5-6 3-4 10 0-3 14 2 0 4 1-7 6-1 3-5 5-5-1z|
CU|Cuba|M449 314l6 5 3 1 9 7 5 2 7 6-7 2-4 0-9 1 4-4-6-5 0-3-7-2-2-2-7-1 0-4-4 0-11 7 1-5 7-4 7-1zM434 326l-1-2 2-1z|
IS|Islandia|M841 58l-5 3-17 5-10-2-6 0 5-3-3-1 4-3-11 0 7-4 6 1 0 4 4-4 11 1 7-3z|
HU|Hungría|M991 146l3 3-2 1-6 9-3 1-7 1-5 1-6-5-2-2 2-5 2-2 3 2 10-2 3-3z|
KR|Corea del Sur|M1517 213l1-4 5-2 9 9 5 8 1 6-7 2-4 4-3-6 0-4-4-6zM1529 243l0-1 3 1z|
LR|Liberia|M814 433l5-6 2-6 4 1 0 7 6-1 1 4-2 4 6 5 0 11-9-5-6-8z|
PT|Portugal|M842 186l11 0 2 2-4 4-1 8-3 1 3 3-4 13-8 1 2-10-3-1 6-15z|
EH|Sáhara Occidental|M835 282l0 3 0 9-18 0-1 18-6 3 0 12-22 0 0 4 0-5 12 0 4-6 1-8 9-10 3-9 4-6 8 1 6-2z|
JO|Jordania|M1066 247l6 3 9-8 3 9-11 4 6 7-2 4-4 0-4 5-5-1 0-1 1-14 0-6z|
GF|Guayana Francesa|M574 467l4-9-2-3-1-8 2-2 2-3 5 2 6 7 1 4-6 12-2 2z|
AZ|Azerbaiyán|M1127 209l-4-3 1-4-3-1-6 4-4-8-6-7 7 1-1-5 8 5 3-5 4 6 7 5-4 0zM1106 201l0-1 5 1 2 5-3-1z|
AT|Austria|M932 153l0-2 4 2 8-3 4 2-1-5 5-3 4 1 1-2 9 2 1 3-2 2-2 5-8 3-3-1-7-1-1-2-8 1-4-1z|
RS|Serbia|M995 171l0 5 2 2-3 5-4 1 1-3-5-3-2 2-6-4 2-3-3-6-1-6 7-1 5 8z|
SL|Sierra Leona|M821 421l-2 6-5 6-5-3-4-7-1-6 5-6 7-1z|
CZ|Chequia|M975 139l-9 6-9-2-1 2-4-1-6-4-1-5 11-3 8 1z|
PA|Panamá|M450 420l0 5-4 6-2-6 2-3-7-4-7 7 3 4-5 2-2-5-8-3-1 2 3-12 1 4 5 2 10-6 8 3z|
GE|Georgia|M1098 191l-4-3-6 1-1-8-8-4 3-1 9 2 8 4 4-1 8 5 1 5-7-1z|
IE|Irlanda|M859 108l-5 4 8 1 1 7-2 4-6 0-6 3-5 1 4-9-3-3 1-4 6 0 2-4z|
AE|Emiratos Árabes Unidos|M1180 301l-3 1-2 15-14-2-6-9 2 2 4-1 6 0 3-1 8-13z|
LT|Lituania|M991 112l-1-4-6-1-1-4 4-2 12 0 8 4 1 2-4 2-4 5-6 0z|
LV|Letonia|M1007 105l-8-4-12 0-4 2-1-4 3-4 3-1 5 4 3-5 3-1 10 3 4 7z|
LK|Sri Lanka|M1320 412l4 3 4 7 4 8-1 7-5 3-4-1-3-14 2-8z|
SJ|Svalbard y Jan Mayen|M975 11l-10 2-6 4-8-2-13-6 13 0 6 2-1-3zM978 8l6 0 10 0-10 2-19-1 3-2zM977 11l10 3-7 1-9-3z|
CR|Costa Rica|M422 413l-3 12-1-4-3-1 0-3-5-4-5-2 0-9 12 1z|
TG|Togo|M883 403l-1 5 3 2 2 7 0 21-3 1-3-5 1-11-3-9 1-6-2-6z|
HR|Croacia|M951 163l8 1 2-5 4-2 6 5 5-1 1 6-10-2-6 3 10 12-4-3-4-1-4-5-2-5-2-1-2 3z|
BA|Bosnia y Herzegovina|M980 173l-2 3-3 6-4-2-10-12 6-3 10 2z|
SK|Eslovaquia|M992 142l-1 4-8-1-3 3-10 2-3-2-1-3 9-6 4 2 9-1z|
DO|República Dominicana|M489 351l0-4 2-4 0-4 5-2 4 2 2 4 6 4-2 3-6-2-7 1-2 5z|
EE|Estonia|M1009 95l-10-3-3 1-4-7 8-2 10 1-1 3 2 5zM991 90l-4 2-2-2z|
CH|Suiza|M932 151l0 2 0 1 4 1-1 4-4-1-2 4-3-4-2 3-4 0-5-3 8-7 5-1z|
DK|Dinamarca|M933 109l-4 0-3-4 1-5 2-3 8-3-1 6 2 0-5 6zM943 110l-4-6 7-1zM938 108l-4-2 3-1z|
NL|Países Bajos|M916 132l-1-2-7-1-1 1-3-1 4 0-3-1 5-8 7-3 5 1-2 8-4 0z|
BT|Bután|M1363 281l3 6-11 2-6-2 0-3 2-5 11 1z|
TW|Taiwán|M1529 323l-7-9-1-4 2-10 5 1 1 14z|
GW|Guinea-Bisáu|M786 393l9-3 8 0 0 7-6 2-2 4-2-7-2 1z|
AM|Armenia|M1106 200l-6-3-2-6 7-1 6 7 4 8-2 1-2-5z|
BE|Bélgica|M908 129l7 1 1 2 0 4-1 3-8-2-7-7 4-1 3 1z|
LS|Lesoto|M1027 709l-3-2-2-5 4-5 5-3 4 5-2 5z|
MD|Moldavia|M1011 147l5-1 7 3 5 6-4 2-3 7-1-7-7-10z|
AL|Albania|M979 186l2-5 2 1 2 4 3 7-3 7-2 0-3-6z|
GQ|Guinea Ecuatorial|M941 469l0 8-10 0-1-1 2-8zM927 458l-2 2 1-3z|
BI|Burundi|M1048 503l1 6-6 9-2 0-2-13 5 0z|
IL|Israel|M1066 242l0 5-1 2-3 2 3 4-1 14-5-12 3-13z|
RW|Ruanda|M1042 495l5-2 2 4-1 6-4 2-5 0-1-2z|
HT|Haití|M491 339l0 4-2 4 0 4-8-2-3 2-1-5 7 2 3-2-3-9z|
BZ|Belice|M394 353l6-5 1 2-4 11-4 6-2 0z|
DJ|Yibuti|M1116 399l-1 4-6 0-1-5 3-6 4-2 2 4-4 5z|
MK|Macedonia del Norte|M990 184l4-1 3 7-9 3-3-7z|
SI|Eslovenia|M965 157l-4 2-2 5-8-1 1 0 0-6 3 1 8-3z|
KW|Kuwait|M1135 276l-4 0-2-3-5-1 3-6 4 0z|1128 270
SV|El Salvador|M389 377l4 5 4 0-1 3-6 1-6-4z|391 383
NC|Nueva Caledonia|M1770 639l6 9-2 2-7-7-2-9z|1769 641
SZ|Esuatini|M1050 676l0 6-1 3-4-1-2-5 4-5z|1047 680
ME|Montenegro|M978 176l6 4-1 2-2-1-2 5-4-4z|978 180
TL|Timor Oriental|M1569 556l0-4 5-4 8 0z|1574 551
XK|Kosovo|M984 180l2-2 5 3-1 3-5 2-2-4z|987 182
FJ|Fiyi|M1850 619l-8 0 3-4 4-1zM1858 610l-6 0 9-5 1 0-1 0z|1846 617
GM|Gambia|M788 384l8-2 6 3-7-1-4 3-5 0z|796 383
SB|Islas Salomón|M1761 554l5 5-5-1zM1769 552l-1 1-1-6zM1758 545l-1-3 6 5zM1774 566l-4-2 0-3zM1748 540l-3-5 4 2zM1752 549l-2-2 1-2z|1759 545
QA|Catar|M1153 303l-3-1 0-4 2-5 2 7z|1152 299
JM|Jamaica|M462 348l3 4-6 1-4-5z|459 350
CY|Chipre|M1050 229l8-2-8 7-3-2z|1051 232
LB|Líbano|M1066 234l3 3-3 5-4 2z|1066 237
PR|Puerto Rico|M523 348l-2 3-7 0 1-3z|518 349
TF|Tierras Australes y Antárticas Francesas|M1213 828l-2 4-6-1 1-3z|1207 829
FK|Islas Malvinas|M627 843l-5 2-1-4zM620 842l-1 3-5-4z|623 843
VU|Vanuatu|M1793 596l0 4-3 1 0-5zM1794 607l-2 1 0-5z|1791 599
BN|Brunéi|M1517 448l1 4-1-4-2 7-4-4 6-3z|1514 452
TT|Trinidad y Tobago|M541 409l-3-4 4-1z|542 403
PS|Palestina|M1065 249l0 6-3-4z|1064 251
BS|Bahamas|M466 305l-3-2 3-3z|473 291
GS|Islas Georgias del Sur y Sandwich del Sur|M729 857l4 3-9-3z|755 865
LU|Luxemburgo|M916 136l1 4-2-1z|916 138
RE|Reunión|M1180 643l-2-1 1-2z|1178 641
WS|Samoa|M1909 585l0 3-3-2z|1908 587
MU|Mauricio|M1190 637l-1-2 2-2z|1190 635
KM|Comoras|M1117 574l-1-1 1-3z|1117 573
CV|Cabo Verde|M750 373l-2 0 1-2z|749 373
MQ|Martinica|M545 377l-2-2 2 0z|544 376
FO|Islas Feroe|M867 71l-1 2-2-2z|865 72
GU|Guam|M1673 386l0-1 1-1z|1673 385
HK|Hong Kong|M1491 318l1 0 1 2z|1492 319
GP|Guadalupe|M542 365l0-2 1 1z|543 364
HM|Islas Heard y McDonald|M1218 852l-1-2 3 1z|1218 851
DM|Dominica|M543 372l0-3 1 0z|543 370
LC|Santa Lucía|M544 383l0-2 1-1z|544 381
ST|Santo Tomé y Príncipe|M914 484l1-2 0 1z|917 478
PF|Polinesia Francesa|M67 617l-1 0 0-2z|66 616
IM|Isla de Man|M869 113l1-1 1 0z|870 113
AX|Islas Åland|M978 81l-3 0 1-1z|976 81
BH|Baréin||1148 293
TO|Tonga|M1875 641l-1 1 0-1z|1875 642
SG|Singapur|M1454 475l1-1 1 1z|1455 475
BB|Barbados|M551 387l0-1 1 1z|551 387
PW|Palaos|M1624 430l-1-1 1-2z|1624 429
YT|Mayotte|M1126 581l0-2 1 1z|1127 580
CW|Curazao|M499 395l-1-2 1 1z|499 394
BQ|Caribe neerlandés|M503 395l-1-2 1 1z|502 394
AD|Andorra|M894 182l-1 1-1-1z|893 182
KY|Islas Caimán|M440 342l-1 0 0-1z|439 342
GD|Granada|M538 395l1-1 0 1z|539 394
FM|Micronesia||1755 433
VC|San Vicente y las Granadinas|M542 387l0-1 1-1z|541 387
AG|Antigua y Barbuda|M542 358l0-1 1 1z|543 356
SC|Seychelles|M1186 521l-1-2 1 0z|1186 520
KI|Kiribati|M2 471l1 1-1 0z|1840 474
PM|San Pedro y Miquelón|M622 156l0-2 0 1z|623 154
MT|Malta|M957 226l-1 0 0-1z|956 225
VI|Islas Vírgenes de los Estados Unidos||527 353
KN|San Cristóbal y Nieves||537 356
NU|Niue|M1910 627l-1 0 1-1z|1909 626
CX|Isla de Navidad||1461 563
AW|Aruba||493 392
TC|Islas Turcas y Caicos|M495 324l-1-1 1 0z|494 323
LI|Liechtenstein||932 154
JE|Jersey||878 141
MP|Islas Marianas del Norte||1676 372
AS|Samoa Estadounidense|M1916 592l-1 0 1-1z|1916 592
AI|Anguila|M537 350l-1 0 1-1z|537 349
SH|Santa Elena|M848 604l-1 0 1-1z|848 604
MS|Montserrat||540 360
WF|Wallis y Futuna|M1875 592l0-1 1 1z|1875 591
IO|Territorio Británico del Océano Índico|M1280 540l-1 1 1-2z|1274 531
SM|San Marino||946 173
MH|Islas Marshall|M1827 432l-1 0 0-1z|1827 432
CK|Islas Cook|M20 642l-1 0 1 0z|20 642
SX|San Martín (Países Bajos)||536 351
GG|Guernsey||876 140
MF|San Martín (Francia)|M537 351l-1 0 1-1z|537 351
NF|Isla Norfolk||1759 698
BM|Bermudas||549 250
VG|Islas Vírgenes Británicas|M529 348l-1 0 1 0z|528 348
PN|Islas Pitcairn||197 665
BL|San Bartolomé||538 352
MV|Maldivas||1286 454
NR|Nauru||1806 489
MO|Macao|M1489 321l0-1 0 1z|1489 321
TV|Tuvalu|M1870 549l0-1 0 1z|1870 549
MC|Mónaco|M922 174l-1 1 1-1z|921 174
CC|Islas Cocos||1411 576
TK|Tokelau||1919 554
VA|Ciudad del Vaticano||946 186
BV|Isla Bouvet||905 858
GI|Gibraltar||856 224
UM|Islas menores de los Estados Unidos||1781 342"""


class SinkServer(ThreadingHTTPServer):
    def server_bind(self):
        # El de HTTPServer busca en la red cómo se llama la dirección, que aquí no se usa. Con
        # algunos Python, macOS pregunta si se permite y el arranque se queda esperando (D-161).
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def main():
    import argparse
    if not TOKEN:
        print("[sink] Sin NEVERRED_SINK_TOKEN: solo ingesta firmada (emparejamiento).")
    ap = argparse.ArgumentParser(description="Receptor de telemetría NeverRed.")
    ap.add_argument("--host", default=os.environ.get("SINK_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("SINK_PORT", "8140")))
    args = ap.parse_args()
    init_db()
    srv = SinkServer((args.host, args.port), Handler)
    print("Sink en http://%s:%d  (BD: %s)" % (args.host, args.port, DB_PATH))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nApagando sink.")


if __name__ == "__main__":
    main()
