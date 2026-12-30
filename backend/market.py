"""Mercado (Herramientas): proxy Alpha Vantage y caché por símbolo.

La clave API nunca viaja al frontal ni al export: vive solo en este servidor
(variable de entorno, o la de cada usuario cifrada en la BD con secretbox,
S-47). Cuota gratuita: 25 req/día, 5/min → caché de 24 h por símbolo y
separación mínima de 12 s entre llamadas.
"""
import hashlib
import json
import math
import os
import re
import threading
import time

import secretbox
from config import VERSION, text_with
from schema import db

MARKET_DAYS = 180
MARKET_TTL = 86400
MARKET_MIN_GAP = 12
MARKET_MAX_TICKERS = 20  # con 25 consultas al día, más no se podrían renovar (D-61)
MARKET_SYMBOL_RE = re.compile(r"^[A-Z0-9.\-:]{1,12}$")
MARKET_KEY_RE = re.compile(r"^[A-Za-z0-9]{8,32}$")
_market_lock = threading.Lock()
_market_calls = {}  # huella de la clave, o cuenta -> última consulta


def user_market_key(user_id):
    """Clave efectiva del usuario: la suya propia; si no tiene, el valor por
    defecto de la instalación (entorno, normalmente vacío). '' = sin clave."""
    con = db()
    try:
        row = con.execute("SELECT api_key FROM market_keys WHERE user_id = ?",
                          (user_id,)).fetchone()
    finally:
        con.close()
    if row and row["api_key"]:
        # Si no se puede descifrar (otra secret.key, BD copiada sin ella), cuenta
        # como «sin clave propia»: se vuelve a escribir y el libro no se toca.
        key = secretbox.decrypt(row["api_key"])
        if key:
            return key
    return (os.environ.get("NEVERRED_ALPHA_VANTAGE_KEY") or "").strip()


def set_user_market_key(user_id, key):
    """Guarda la clave propia del usuario. None = formato inválido."""
    key = key.strip() if isinstance(key, str) else ""  # un número era un 500 (D-146)
    if not MARKET_KEY_RE.match(key):
        return None
    con = db()
    try:
        con.execute("INSERT INTO market_keys (user_id, api_key) VALUES (?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET api_key=excluded.api_key",
                    (user_id, secretbox.encrypt(key)))
        con.commit()
    finally:
        con.close()
    return True


def clear_user_market_key(user_id):
    con = db()
    try:
        con.execute("DELETE FROM market_keys WHERE user_id = ?", (user_id,))
        con.commit()
    finally:
        con.close()


def normalize_symbol(raw):
    return re.sub(r"\s+", "", str(raw or "")).upper()


def _av_get(symbol, key):
    """Una llamada a TIME_SERIES_DAILY en compact (100 sesiones, cierre de
    mercado). Dict parseado o None (red)."""
    import urllib.request
    import urllib.parse as _up
    qs = _up.urlencode({"function": "TIME_SERIES_DAILY", "symbol": symbol,
                        "outputsize": "compact", "apikey": key})
    req = urllib.request.Request("https://www.alphavantage.co/query?" + qs,
                                 headers={"User-Agent": "NeverRed/" + VERSION})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read(15_000_000)
    except Exception:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def valid_points(series):
    """[(fecha, cierre)] en orden. Un precio que no sea mayor que cero es un
    error del proveedor y deformaría gráficos y porcentajes (D-59)."""
    pts = []
    for d, bar in sorted(series.items()):
        if not isinstance(bar, dict):
            continue
        try:
            c = float(bar.get("4. close", ""))
        except (TypeError, ValueError):
            continue
        if math.isfinite(c) and c > 0:
            pts.append((d, c))
    return pts


def parse_av_daily(payload, days=MARKET_DAYS):
    """Puro y testeable. Devuelve (data, err) con err en None/"invalid"/"rate".

    data = {"dates": [...], "closes": [...], "events": [...]} en ventana de
    `days` naturales; si la ventana trae <2 puntos se usa todo lo disponible.
    closes = cierre de mercado (sin ajustar: el ajustado es premium);
    events queda reservado (lista vacía con la cuota gratuita). La causa exacta
    de un error la da `failure_cause()`.
    """
    if not isinstance(payload, dict):
        return None, "rate"
    if "Error Message" in payload:
        return None, "invalid"
    if "Information" in payload or "Note" in payload:
        return None, "rate"
    ts = payload.get("Time Series (Daily)")
    if not isinstance(ts, dict) or not ts:
        return None, "invalid"
    pts = valid_points(ts)
    if len(pts) < 2:
        return None, "invalid"
    import datetime as _dt
    cutoff = (_dt.date.today() - _dt.timedelta(days=days)).isoformat()
    window = [p for p in pts if p[0] >= cutoff]
    if len(window) < 2:
        window = pts[-100:] if len(pts) > 100 else pts
    return {"dates": [d for d, _ in window],
            "closes": [c for _, c in window], "events": []}, None


def rate_reason(payload):
    """Clasifica un fallo con cuota: 'net' (sin respuesta), 'burst'
    (límite por minuto/segundo: reintentar pronto sirve) o 'daily'."""
    if not isinstance(payload, dict):
        return "net"
    info = str(payload.get("Information", "") or payload.get("Note", "")).lower()
    if "minute" in info or "second" in info or "sparingly" in info:
        return "burst"
    return "daily"


def failure_cause(payload):
    """Causa de una respuesta sin serie útil (D-58): 'net', 'key', 'invalid'
    (símbolo), 'premium', 'burst', 'daily' o 'empty' (sin precios válidos).
    El texto del proveedor solo se usa aquí: puede incluir la clave."""
    if not isinstance(payload, dict):
        return "net"
    error = str(payload.get("Error Message", "")).lower()
    info = str(payload.get("Information", "") or payload.get("Note", "")).lower()
    if "apikey" in error or "api key" in error or "claim your free api key" in info:
        return "key"
    if error:
        return "invalid"
    if "is a premium" in info:  # el aviso de ritmo habla de «premium endpoints»
        return "premium"
    if info:
        return rate_reason(payload)
    return "empty" if payload.get("Time Series (Daily)") else "invalid"


def failure_message(cause):
    """(código HTTP, texto propio, con {symbol}). Nunca 401: la app cerraría la sesión."""
    return {
        "key": (400, "Alpha Vantage ha rechazado tu clave: quítala abajo y "
                     "guarda una válida."),
        "invalid": (404, "No se encontró el ticker {symbol} en Alpha Vantage."),
        "empty": (404, "Alpha Vantage no tiene precios válidos de {symbol}."),
        "premium": (403, "Alpha Vantage solo ofrece {symbol} con un plan de pago."),
        "net": (429, "Alpha Vantage no responde (revisa tu conexión a internet "
                     "y prueba de nuevo)."),
        "burst": (429, "Demasiadas peticiones seguidas a Alpha Vantage: "
                       "espera un minuto y prueba de nuevo."),
        "daily": (429, "Cuota diaria de Alpha Vantage agotada (25 req/día). "
                       "Prueba mañana o quita algún ticker."),
    }[cause]


def _market_stats(closes):
    first, last = closes[0], closes[-1]
    lo, hi = min(closes), max(closes)
    pct = round((last - first) / first * 100, 2) if first else 0.0
    trend = "up" if pct > 0.1 else ("down" if pct < -0.1 else "flat")
    return {"first": first, "last": last, "min": lo, "max": hi,
            "change_pct": pct, "trend": trend, "points": len(closes)}


def _market_meta(key):
    con = db()
    try:
        row = con.execute("SELECT value FROM market_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else ""
    finally:
        con.close()


def _market_set_meta(key, value):
    con = db()
    try:
        con.execute("INSERT INTO market_meta (key, value) VALUES (?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, value))
        con.commit()
    finally:
        con.close()


def _key_mark(key):
    """Huella corta de la clave: distingue contadores sin guardar la clave."""
    return hashlib.sha256((key or "").encode("utf-8")).hexdigest()[:16]


def _av_today_key(key):
    import datetime as _dt
    # Aware (DeprecationWarning de utcnow en 3.12+); el día de la cuota es UTC.
    day = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    return "av_used_%s_%s" % (day, _key_mark(key))


def _av_count_call(key):
    """Suma 1 al contador de hoy de esa clave (solo llamadas reales salientes)
    y borra los de días pasados y los valores que ya no sigue nadie (D-79)."""
    today = _av_today_key(key)
    con = db()
    try:
        con.execute("INSERT INTO market_meta (key, value) VALUES (?, '1') "
                    "ON CONFLICT(key) DO UPDATE SET"
                    " value = CAST(CAST(value AS INTEGER) + 1 AS TEXT)", (today,))
        day = today[:len("av_used_AAAA-MM-DD")]
        con.execute("DELETE FROM market_meta WHERE substr(key, 1, 8) = 'av_used_'"
                    " AND substr(key, 1, ?) != ?", (len(day), day))
        con.execute("DELETE FROM market_cache WHERE fetched_at < ?"
                    " AND symbol NOT IN (SELECT symbol FROM market_tickers)",
                    (int(time.time()) - MARKET_TTL,))
        con.commit()
    finally:
        con.close()


AV_DAILY_LIMIT = 25


def _av_quota(key):
    """(used, limit) de hoy de esa clave en esta instalación. La serie ajustada en
    compact vale para claves gratuitas y premium: el tope mostrado es el
    de la cuota gratuita (25/día)."""
    try:
        used = int(_market_meta(_av_today_key(key)) or 0)
    except ValueError:
        used = 0
    return used, AV_DAILY_LIMIT


def _history(symbol, data, fetched_at, stale, **extra):
    return {"symbol": symbol, **_market_stats(data["closes"]),
            "dates": data["dates"], "closes": data["closes"],
            "events": data.get("events", []),
            "cached_at": fetched_at, "stale": stale, **extra}


def market_history(symbol, key, user_id, force=False):
    """Serie de un símbolo. (code, obj) con code 200/400/403/404/429.

    Usa caché de 24 h; `force` la salta (respetando la pausa entre llamadas).
    Si no se puede renovar, sirve la caché marcada stale:true con el motivo:
    `retry_after` (segundos) si basta con esperar la pausa, para que el frontal
    lo ponga en cola (D-60), o `notice` si ha fallado el proveedor.
    """
    symbol = normalize_symbol(symbol)
    if not MARKET_SYMBOL_RE.match(symbol):
        return 400, {"error": "Símbolo no válido (letras, cifras y . - :)."}
    now = int(time.time())
    con = db()
    row = con.execute("SELECT fetched_at, points FROM market_cache WHERE symbol = ?",
                      (symbol,)).fetchone()
    con.close()
    cached = None
    if row:
        try:
            cached = json.loads(row["points"])
        except Exception:
            cached = None
    fresh = bool(row and cached and now - row["fetched_at"] < MARKET_TTL)
    if cached and fresh and not force:
        return 200, _history(symbol, cached, row["fetched_at"], False)
    marks = (_key_mark(key), user_id)
    with _market_lock:
        # Pausa por clave: la consulta de un usuario no frena a otro. Y por cuenta: cambiando
        # de clave en cada petición no se esperaba nunca (S-77).
        for old in [k for k, ts in _market_calls.items() if now - ts >= MARKET_MIN_GAP]:
            del _market_calls[old]
        wait = MARKET_MIN_GAP - (now - max(_market_calls.get(m, 0) for m in marks))
        if wait > 0:
            if cached:
                return 200, _history(symbol, cached, row["fetched_at"], True,
                                     retry_after=wait)
            return 429, dict(text_with("Cuota de la API: reintenta en {seconds} s.",
                                       seconds=wait), retry_after=wait)
        _market_calls.update(dict.fromkeys(marks, int(time.time())))
    # Ajustado en compact: 1 llamada siempre, sin sonseo premium. La cuota se
    # computa solo si la petición SALIÓ de verdad y hubo respuesta (antes se
    # sumaba también ante fallo de red/timeout, perdiendo cómputo del día).
    payload = _av_get(symbol, key)
    if payload is not None:
        _av_count_call(key)
    data, err = parse_av_daily(payload)
    if err is None:
        fetched_at = int(time.time())
        con = db()
        con.execute("INSERT INTO market_cache (symbol, fetched_at, points) VALUES (?,?,?) "
                    "ON CONFLICT(symbol) DO UPDATE SET fetched_at=excluded.fetched_at,"
                    " points=excluded.points",
                    (symbol, fetched_at, json.dumps(data)))
        con.commit()
        con.close()
        return 200, _history(symbol, data, fetched_at, False)
    cause = failure_cause(payload)
    code, text = failure_message(cause)
    if cached and cause not in ("invalid", "empty"):
        return 200, _history(symbol, cached, row["fetched_at"], True,
                             **text_with(text, "notice", symbol=symbol))
    return code, text_with(text, symbol=symbol)
