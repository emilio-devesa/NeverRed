"""Rutas de Mercado: clave, valores seguidos e historial de precios.

La clase se mezcla en el `Handler` de server.py, que aporta la sesión, la
respuesta JSON, la auditoría y los límites de intentos.
"""
import json
import time
from urllib.parse import parse_qs, urlparse

from config import text_with
from market import (
    MARKET_MAX_TICKERS,
    MARKET_SYMBOL_RE,
    MARKET_TTL,
    _av_quota,
    _market_stats,
    clear_user_market_key,
    market_history,
    normalize_symbol,
    set_user_market_key,
    user_market_key,
)
from ratelimit import rate_limited
from schema import db
from secretbox import SecretKeyError


class MarketRoutes:
    def _api_market_status(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        n = con.execute("SELECT COUNT(*) FROM market_tickers WHERE user_id = ?",
                        (user["id"],)).fetchone()[0]
        con.close()
        # Ojo: jamás se devuelve la clave, solo si hay alguna configurada.
        key = user_market_key(user["id"])
        used, limit = _av_quota(key)
        self._send_json(200, {"configured": bool(key), "tickers": n,
                              "quota": {"used": used, "limit": limit}})

    def _api_market_key(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        if rate_limited("mercado:%d" % user["id"]):
            return self._send_json(429, {"error": "Demasiados intentos. Espera unos minutos."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        try:
            saved = set_user_market_key(user["id"], body.get("key"))
        except SecretKeyError:  # el motivo ya salió en el registro al arrancar
            return self._send_json(500, {"error": "No se ha guardado: este servidor no puede "
                                                  "cifrar tu clave (revisa su secret.key)."})
        if saved is None:
            return self._send_json(400, {"error": "Clave no válida."})
        self._audit("market_key", user["id"])
        self._send_json(200, {"ok": True, "configured": True})

    def _api_market_key_del(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        clear_user_market_key(user["id"])
        self._audit("market_key_del", user["id"])
        self._send_json(200, {"ok": True, "configured": False})

    def _api_market_tickers(self):
        # Lista sin gastar cuota: usa solo la caché (last null = aún sin datos).
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        con = db()
        rows = con.execute(
            "SELECT t.symbol, t.added_at, c.fetched_at, c.points FROM market_tickers t "
            "LEFT JOIN market_cache c ON c.symbol = t.symbol "
            "WHERE t.user_id = ? ORDER BY t.position, t.added_at", (user["id"],)).fetchall()
        con.close()
        out = []
        for symbol, added_at, fetched_at, points in rows:
            item = {"symbol": symbol, "added_at": added_at, "last": None,
                    "change_pct": None, "trend": None, "cached_at": fetched_at,
                    "stale": True}
            try:
                data = json.loads(points) if points else None
                if data and data.get("closes"):
                    item.update(_market_stats(data["closes"]))
                    item["events"] = data.get("events", [])
                    item["cached_at"] = fetched_at
                    item["stale"] = (int(time.time()) - (fetched_at or 0)) > MARKET_TTL
            except Exception:
                pass
            out.append(item)
        self._send_json(200, {"tickers": out})

    def _api_market_add(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        if not body:
            return self._send_json(400, {"error": "Cuerpo JSON inválido."})
        symbol = normalize_symbol(body.get("symbol"))
        if not MARKET_SYMBOL_RE.match(symbol):
            return self._send_json(400, {"error": "Símbolo no válido (p. ej. AAPL, GOOG)."})
        key = user_market_key(user["id"])
        if not key:
            return self._send_json(400, {"error": "Configura primero tu clave de Alpha Vantage."})
        con = db()
        mine = {r[0] for r in con.execute(
            "SELECT symbol FROM market_tickers WHERE user_id = ?", (user["id"],))}
        con.close()
        if symbol not in mine and len(mine) >= MARKET_MAX_TICKERS:
            return self._send_json(409, text_with(
                "Has llegado al máximo de {max} valores: quita alguno para añadir otro.",
                max=MARKET_MAX_TICKERS))
        code, obj = market_history(symbol, key, user["id"])
        if code != 200:
            return self._send_json(code, obj)
        con = db()
        row = con.execute("SELECT COALESCE(MAX(position), 0) FROM market_tickers "
                          "WHERE user_id = ?", (user["id"],)).fetchone()
        con.execute("INSERT INTO market_tickers (user_id, symbol, added_at, position)"
                    " VALUES (?,?,?,?) "
                    "ON CONFLICT(user_id, symbol) DO NOTHING",
                    (user["id"], symbol, int(time.time()), (row[0] or 0) + 1))
        con.commit()
        con.close()
        self._audit("market_add", user["id"], symbol)
        self._send_json(200, {"ok": True, "history": obj})

    def _api_market_order(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        body = self._read_json()
        order = body.get("order") if isinstance(body, dict) else None
        if (not isinstance(order, list) or not order
                or any(not MARKET_SYMBOL_RE.match(normalize_symbol(s)) for s in order)):
            return self._send_json(400, {"error": "Orden no válido."})
        symbols = [normalize_symbol(s) for s in order]
        if len(set(symbols)) != len(symbols):
            return self._send_json(400, {"error": "Orden no válido."})
        con = db()
        mine = {r[0] for r in con.execute(
            "SELECT symbol FROM market_tickers WHERE user_id = ?", (user["id"],))}
        con.close()
        if set(symbols) != mine:
            # Ni de más (de otro usuario) ni de menos: el orden cubre los míos.
            return self._send_json(400, {"error": "Orden no válido."})
        con = db()
        con.executemany("UPDATE market_tickers SET position = ? "
                        "WHERE user_id = ? AND symbol = ?",
                        [(i, user["id"], s) for i, s in enumerate(symbols)])
        con.commit()
        con.close()
        self._audit("market_order", user["id"], "n=%d" % len(symbols))
        self._send_json(200, {"ok": True})

    def _api_market_del(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        qs = parse_qs(urlparse(self.path).query)
        symbol = normalize_symbol((qs.get("symbol") or [""])[0])
        con = db()
        con.execute("DELETE FROM market_tickers WHERE user_id = ? AND symbol = ?",
                    (user["id"], symbol))
        con.commit()
        con.close()
        self._audit("market_del", user["id"], symbol)
        self._send_json(200, {"ok": True})

    def _api_market_history(self):
        user = self._auth_user()
        if user is None:
            return self._send_json(401, {"error": "Sesión no válida."})
        qs = parse_qs(urlparse(self.path).query)
        symbol = normalize_symbol((qs.get("symbol") or [""])[0])
        force = (qs.get("refresh") or [""])[0] == "1"
        key = user_market_key(user["id"])
        if not key:
            return self._send_json(400, {"error": "Configura primero tu clave de Alpha Vantage."})
        code, obj = market_history(symbol, key, user["id"], force)
        self._send_json(code, obj)
