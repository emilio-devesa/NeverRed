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
import hmac
import json
import math
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import telemetry_common as _tc  # noqa: E402 — contrato App/Monitor
TELEMETRY_EVENTS = _tc.TELEMETRY_EVENTS

TOKEN = os.environ.get("NEVERRED_SINK_TOKEN", "")
DB_PATH = os.environ.get("NEVERRED_SINK_DB",
                         os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "telemetry-sink.db"))
PLATFORMS = ("macOS", "Linux", "Windows", "desconocida")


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


PALETTE = ["#4f9cf9", "#22c55e", "#f59e0b", "#ef4444", "#a78bfa", "#14b8a6",
           "#f472b6", "#84cc16", "#f97316", "#06b6d4", "#e879f9", "#94a3b8"]
# El panel es local y de consulta: no necesita cargar todas las instalaciones.
DASHBOARD_MAX_IDENTITIES = 100
# Versión del panel local. Se sube con la release (VERSION en config.py), pero
# vive aquí porque el monitor se despliega copiando solo este módulo y
# telemetry_common.py, sin config.py.
PANEL_VERSION = "2.9.0"
# Copia de seguridad del monitor (fase 3 de 2.9.1). El número de formato se
# sube solo si cambia el contrato del JSON de forma incompatible.
EXPORT_FORMAT = "neverred-sink"
EXPORT_FORMAT_VERSION = 1


def pie_svg(pairs, size=180):
    """Tarta SVG sin dependencias: [(etiqueta, valor)]."""
    total = sum(v for _, v in pairs) or 1
    cx = cy = r = size // 2
    out = ["<svg width=%d height=%d viewBox='0 0 %d %d'>" % (size, size, size, size)]
    angle = -90.0
    for i, (label, v) in enumerate(pairs):
        frac = v / total
        a0, a1 = math.radians(angle), math.radians(angle + frac * 360)
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        large = 1 if frac > 0.5 else 0
        color = PALETTE[i % len(PALETTE)]
        if frac >= 1:
            out.append("<circle cx=%d cy=%d r=%d fill='%s'><title>%s: %d (%.1f%%)</title></circle>"
                       % (cx, cy, r, color, _esc(label), v, frac * 100))
        elif frac > 0:
            out.append("<path d='M%d,%d L%.1f,%.1f A%d,%d 0 %d 1 %.1f,%.1f Z' fill='%s'>"
                       "<title>%s: %d (%.1f%%)</title></path>"
                       % (cx, cy, x0, y0, r, r, large, x1, y1, color,
                          _esc(label), v, frac * 100))
        angle += frac * 360
    out.append("</svg>")
    legend = "".join(
        "<li><span style='display:inline-block;width:12px;height:12px;background:%s'></span> "
        "%s: <strong>%d</strong> (%.1f%%)</li>"
        % (PALETTE[i % len(PALETTE)], _esc(lab), v, 100 * v / total)
        for i, (lab, v) in enumerate(pairs))
    return "\n".join(out) + "<ul>%s</ul>" % legend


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


class Handler(BaseHTTPRequestHandler):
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
        if length <= 0 or length > 1_000_000:
            return self._json(400, {"error": "Cuerpo inválido."})
        ctype = self.headers.get("Content-Type") or ""
        try:
            raw = self.rfile.read(length).decode("utf-8")
        except Exception:
            return self._json(400, {"error": "Cuerpo inválido."})
        if "urlencoded" in ctype:
            from urllib.parse import parse_qsl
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
        if row is not None and row["pubkey"] != pubkey:
            # Clave cambiada: re-enrolar en pendiente (lo aprueba el coordinador).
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
        identities = con.execute("SELECT install_id, pubkey, status, updated_at"
                                 " FROM sink_identities ORDER BY updated_at DESC LIMIT ?",
                                 (DASHBOARD_MAX_IDENTITIES,)).fetchall()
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
            # pueden ir en otro orden sin cambiar la leyenda.
            colors = {lab: PALETTE[i % len(PALETTE)]
                      for i, (lab, _) in enumerate(pairs)}
            rows = "".join(
                "<div class=row><span class=name>%s</span>"
                "<span class=bar><i style='width:%.1f%%;background:%s'></i></span>"
                "<span class=num>%d</span><span class=pct muted>%.1f%%</span></div>"
                % (_esc(lab), 100 * v / top, colors[lab], v, 100 * v / total)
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
            rows = []
            for r in _sorted_identities(identities, mode, direction):
                iid, status = r["install_id"], r["status"]
                key = (r["pubkey"] or "").split()
                fp = key[1][-12:] if len(key) > 1 else "?"
                seen = time.strftime("%d/%m %H:%M", time.localtime(r["updated_at"] or 0))
                if status == "pending":
                    acts = (("<form method=post action='/api/sink-identity'>"
                             "%s"
                             "<input type=hidden name=install_id value='%s'>"
                             "<input type=hidden name=action value='approve'>"
                             "<button>Aprobar</button></form>"
                             "<form method=post action='/api/sink-identity'>"
                             "%s"
                             "<input type=hidden name=install_id value='%s'>"
                             "<input type=hidden name=action value='reject'>"
                             "<button>Rechazar</button></form>")
                            % (csrf_field, _esc(iid), csrf_field, _esc(iid)))
                elif status == "approved":
                    acts = (("<form method=post action='/api/sink-identity'>"
                             "%s"
                             "<input type=hidden name=install_id value='%s'>"
                             "<input type=hidden name=action value='revoke'>"
                             "<button>Expulsar</button></form>")
                            % (csrf_field, _esc(iid)))
                else:
                    acts = "<span class=muted>rechazada</span>"
                rows.append("<div class=row><span class=name>%s… · %s</span>"
                            "<span class=num>%s</span><span>%s</span></div>"
                            % (_esc(iid[:12]), _esc(status), _esc(fp + " · " + seen), acts))
            more = (" Mostrando las %d más recientes." % DASHBOARD_MAX_IDENTITIES
                    if ident_total > len(identities) else "")
            meta = ("%d mostradas" % len(identities)
                    if ident_total > len(identities) else "%d entradas" % ident_total)
            nav = sort_nav("sort_install", _INSTALL_SORTS, "Instalaciones",
                           {"name": "Nombre", "recent": "Recientes"},
                           ("recent", "desc"))
            return block("Instalaciones (%d)" % ident_total, meta,
                         "%s<div class=ranking>%s</div>"
                         "<p class=muted>Solo las aprobadas cuentan en las "
                         "estadísticas. Lo pendiente se queda en la app emisora "
                         "sin perderse.%s</p>"
                         % (nav, "".join(rows), more))

        def backup_section():
            return block("Copia de seguridad", "exportación",
                         "<p><a class=btn href='/api/sink-export'>"
                         "Descargar copia (JSON)</a></p>"
                         "<p class=muted>Incluye lotes, identidades y "
                         "estadísticas del monitor. El fichero contiene "
                         "identificadores seudónimos y claves públicas: "
                         "trátalo como dato sensible.</p>")

        html = ("""<!doctype html><html lang=es><head><meta charset=utf-8>
<meta name=viewport content='width=device-width,initial-scale=1'>
<title>NeverRed · Telemetría beta</title>
<style>
:root{--bg:#0e1116;--panel:#171c24;--panel2:#1f2631;--text:#eef2f7;
--muted:#9aa5b4;--line:#2a3340;--green:#22c55e;--red:#ef4444;--accent:#38bdf8;--radius:14px}
*{box-sizing:border-box}body{background:var(--bg);color:var(--text);
font-family:system-ui,-apple-system,sans-serif;max-width:960px;margin:auto;padding:1.5em}
header{display:flex;align-items:baseline;gap:1em;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:1em;margin-bottom:1.5em}
header h1{margin:0;font-size:1.4em}header p{margin:0}
.muted{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1em}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:1em}
.card h3{margin:0 0 .2em;font-size:1.8em;color:var(--accent)}
.card.warn h3{color:var(--red)}.card.ok h3{color:var(--green)}
.card p{margin:0;color:var(--muted);font-size:.85em}
form{display:inline}button,.btn{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:.3em .8em;cursor:pointer;font-size:.85em}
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
.ranking{flex:1;min-width:260px}
.sortbar{display:flex;gap:.9em;flex-wrap:wrap;margin:0 0 .9em;font-size:.8em}
.sortbar a{color:var(--muted);text-decoration:none;border-bottom:1px dotted var(--line);padding-bottom:1px}
.sortbar a[aria-current=true]{color:var(--accent);border-bottom-color:var(--accent)}
.sortbar a:hover,.sortbar a:focus-visible{color:var(--text);border-bottom-color:var(--text)}
.row{display:grid;grid-template-columns:170px 1fr 52px 56px;gap:.6em;align-items:center;padding:.28em 0;font-size:.88em}
.row .name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .num{text-align:right;font-variant-numeric:tabular-nums}
.row .pct{text-align:right;color:var(--muted)}
.bar{display:block;height:8px;background:var(--panel2);border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%%;border-radius:4px}
footer{margin-top:2em;color:var(--muted);font-size:.8em}
</style></head><body>
<header><h1>📊 Telemetría beta</h1>
<p class=muted>Solo agregados · actualizado %s</p></header>
<div class=cards>
<div class=card><h3>%d</h3><p>instalaciones totales</p></div>
<div class=card><h3>%d</h3><p>pico en un día%s</p></div>
<div class=card><h3>%d</h3><p>pico en una hora%s</p></div>
<div class=card><h3>%.2f</h3><p>fallos medios por envío · %d envíos, %d fallos</p></div>
</div>
%s%s%s%s%s
<footer>NeverRed · panel v%s · la telemetría beta solo contiene conteos por (instalación, día, hora, evento). Sin importes, textos ni identificadores.</footer>
</body></html>""" % (
            now_s, users,
            peak_day[1] if peak_day else 0,
            " · %s" % _esc(peak_day[0]) if peak_day else "",
            peak_hour[2] if peak_hour else 0,
            " · %s %sh" % (_esc(peak_hour[0]), _esc(peak_hour[1])) if peak_hour else "",
            mean, sends, fails,
            section("Funciones más empleadas",
                    [(r[0], r[1]) for r in by_event], "sort_event"),
            section("Versiones", [(r[0] or "?", r[1]) for r in by_version],
                    "sort_version"),
            section("Plataformas", [(r[0], r[1]) for r in by_platform],
                    "sort_platform"),
            ident_section(), backup_section(), PANEL_VERSION))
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
