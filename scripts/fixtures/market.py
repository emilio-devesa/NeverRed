"""Lectura de cotizaciones de la 2.9.1 (backend/market.py), sin conexión.

Uso interno de scripts/generate-fixtures.sh. Las respuestas son inventadas.
"""
import datetime
import json
import random
import sys

TODAY = datetime.date(2026, 12, 15)


class FixedDate(datetime.date):
    @classmethod
    def today(cls):
        return TODAY


datetime.date = FixedDate
sys.path.insert(0, sys.argv[1])
import market  # noqa: E402


def series(closes, last=TODAY, step=1):
    """Un cierre cada `step` días, hasta `last`."""
    count = len(closes)
    return {"Meta Data": {"2. Symbol": "PRUEBA"}, "Time Series (Daily)": {
        (last - datetime.timedelta(days=(count - 1 - i) * step)).isoformat():
            {"1. open": "1.0", "4. close": close} for i, close in enumerate(closes)}}


def walk(seed, count, start):
    source = random.Random(seed)
    price, out = start, []
    for _ in range(count):
        price = max(0.01, price * (1 + source.uniform(-0.03, 0.03)))
        out.append("%.4f" % price)
    return out


RESPONSES = {
    "cien sesiones": series(walk(1, 100, 180.0)),
    "precio bajo": series(walk(2, 100, 0.05)),
    "más de 180 días": series(walk(3, 100, 50.0), step=3),
    "todos los días naturales": series(walk(5, 200, 50.0)),
    "todo antiguo": series(walk(4, 150, 50.0), last=TODAY - datetime.timedelta(days=400)),
    "dos sesiones": series(["10.0000", "10.0000"]),
    "sube una décima": series(["1000.0000", "1001.0000"]),
    "sube algo más": series(["1000.0000", "1001.1000"]),
    "sube casi nada más": series(["1000.0000", "1001.0400"]),
    "baja una décima": series(["1000.0000", "999.0000"]),
    "baja algo más": series(["1000.0000", "998.9000"]),
    "un día sin cierre": {"Time Series (Daily)": {
        "2026-12-11": {"4. close": "5.5"}, "2026-12-14": {"1. open": "6"},
        "2026-12-15": {"4. close": "6.25"}}},
    "un día con texto": {"Time Series (Daily)": {
        "2026-12-11": {"4. close": "5.5"}, "2026-12-14": {"4. close": "n/d"},
        "2026-12-15": {"4. close": "6.25"}}},
    "valor desconocido": {"Error Message": "Invalid API call. Please retry or visit the docs."},
    "sin serie": {"Meta Data": {}},
    "serie vacía": {"Time Series (Daily)": {}},
    "una sesión": series(["5.0"]),
    "por segundo": {"Information": "Please consider spreading out your free API requests more "
                    "sparingly (1 request per second), or lift the rate limit (25 requests per day)."},
    "solo por segundo": {"Information": "Please wait 1 second between requests."},
    "por minuto": {"Note": "Our standard API call frequency is 5 calls per minute."},
    "por día": {"Information": "Our standard API rate limit is 25 requests per day."},
}


def verdict(payload):
    data, error = market.parse_av_daily(payload)
    if error == "invalid":
        return {"error": "unknown"}
    if error:
        return {"error": market.rate_reason(payload)}
    stats = market._market_stats(data["closes"])
    return {"days": data["dates"], "closes": data["closes"], "minimum": stats["min"],
            "maximum": stats["max"], "change": stats["change_pct"], "trend": stats["trend"]}


SYMBOLS = ["AAPL", " aapl ", "air.mc", "BRK-B", "LON:TSCO", "A A P L", "", " ", "ABCDEFGHIJKL",
           "ABCDEFGHIJKLM", "ÁCIDO", "A&B", "A/B", "A_B", "0700.HK"]
KEYS = ["ABCD1234", "abc", "A" * 32, "A" * 33, "con espacio", "clave-con-guion", "ñandu123"]

json.dump({
    "source": "v2.9.1 backend/market.py",
    "today": TODAY.isoformat(),
    "responses": [{"name": name, "body": json.dumps(payload), **verdict(payload)}
                  for name, payload in RESPONSES.items()],
    "symbols": [{"text": text, "symbol": symbol if market.MARKET_SYMBOL_RE.match(symbol) else None}
                for text in SYMBOLS for symbol in [market.normalize_symbol(text)]],
    "keys": [{"text": text, "valid": bool(market.MARKET_KEY_RE.match(text))} for text in KEYS],
}, sys.stdout, ensure_ascii=False, sort_keys=True)
print()
