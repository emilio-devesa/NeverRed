#!/usr/bin/env python3
"""Tests de Mercado (Herramientas): parser Alpha Vantage + /api/market/*.

Sin red: la llamada saliente se sustituye por un fixture. Sin cuota.

Uso desde la raíz del repo:
    python3 backend/tests/test_market.py
"""
import datetime
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
from unittest import mock

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
# Clave de secretbox fija: sin ella crearía secret.key en la carpeta temporal.
os.environ["NEVERRED_SECRET_KEY"] = "clave-de-pruebas-de-neverred-0123456789"
os.environ["NEVERRED_RATE_MAX"] = "1000"
KEY = "TESTKEY123456789"
os.environ["NEVERRED_ALPHA_VANTAGE_KEY"] = KEY

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import market  # noqa: E402
import server  # noqa: E402
import ratelimit  # noqa: E402


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(_tmp.name + suffix)
        except OSError:
            pass


def call(port, path, method="GET", payload=None, token=None):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, body


def mkuser(port, tag):
    st, data = call(port, "/api/register", "POST",
                    {"name": tag, "email": "%s@m.local" % tag, "password": "secreta123"})
    assert st == 201, (st, data)
    return data["token"]


def fixture_series(n=250, start_price=100.0):
    """Payload TIME_SERIES_DAILY compact con n sesiones terminando hoy."""
    today = datetime.date.today()
    ts = {}
    for i in range(n):
        d = (today - datetime.timedelta(days=i)).isoformat()
        c = start_price + i * 0.1
        ts[d] = {"1. open": str(c), "2. high": str(c + 1),
                 "3. low": str(c - 1), "4. close": "%.4f" % c,
                 "5. volume": "1000"}
    return {"Meta Data": {"2. Symbol": "TEST"}, "Time Series (Daily)": ts}


class ParseCase(unittest.TestCase):
    def test_ventana_180_dias(self):
        data, err = market.parse_av_daily(fixture_series(250))
        self.assertIsNone(err)
        cutoff = (datetime.date.today() - datetime.timedelta(days=180)).isoformat()
        self.assertTrue(all(d >= cutoff for d in data["dates"]))
        self.assertEqual(len(data["dates"]), len(data["closes"]))
        self.assertGreater(len(data["dates"]), 100)

    def test_rate_reason(self):
        self.assertEqual(market.rate_reason(None), "net")
        self.assertEqual(market.rate_reason(
            {"Information": "Please consider spreading out (1 request per second)."}),
            "burst")
        self.assertEqual(market.rate_reason(
            {"Information": "Our standard API rate limit is 25 requests per day."}),
            "daily")

    def test_simbolo_invalido(self):
        _, err = market.parse_av_daily({"Error Message": "Invalid API call."})
        self.assertEqual(err, "invalid")

    def test_cuota(self):
        _, err = market.parse_av_daily(
            {"Information": "Thank you... 25 requests per day..."})
        self.assertEqual(err, "rate")
        _, err = market.parse_av_daily({"Note": "Thank you..."})
        self.assertEqual(err, "rate")
        _, err = market.parse_av_daily(None)
        self.assertEqual(err, "rate")

    def test_pocos_datos_usa_todo(self):
        old = (datetime.date.today() - datetime.timedelta(days=400)).isoformat()
        ts = {d: {"4. close": "10.0"} for d in
              [(datetime.date.fromisoformat(old) - datetime.timedelta(days=i)).isoformat()
               for i in range(60)]}
        data, err = market.parse_av_daily({"Time Series (Daily)": ts})
        self.assertIsNone(err)
        self.assertEqual(len(data["dates"]), 60)

    def test_causa_del_fallo(self):
        """Textos reales del proveedor; cada causa es distinta (D-58)."""
        for payload, cause in (
            ({"Error Message": "the parameter apikey is invalid or missing. Please "
              "claim your free API key on (https://www.alphavantage.co/support/)."}, "key"),
            ({"Information": "The **demo** API key is for demo purposes only. Please "
              "claim your free API key at (https://www.alphavantage.co/support/)"}, "key"),
            ({"Error Message": "Invalid API call. Please retry or visit the "
              "documentation for TIME_SERIES_DAILY."}, "invalid"),
            ({"Information": "Thank you for using Alpha Vantage! This is a premium "
              "endpoint. You may subscribe to any of the premium plans."}, "premium"),
            ({"Information": "Please consider spreading out your free API requests more "
              "sparingly (1 request per second). Subscribe to lift the free key rate "
              "limit (25 requests per day) and unlock all premium endpoints"}, "burst"),
            ({"Information": "We have detected your API key as ABCDEF123456 and our "
              "standard API rate limit is 25 requests per day."}, "daily"),
            (None, "net"),
            ({"Time Series (Daily)": {"2026-01-02": {"4. close": "-5"}}}, "empty"),
        ):
            self.assertEqual(market.failure_cause(payload), cause, payload)
            # Nunca se repite el texto del proveedor: puede llevar la clave.
            code, text = market.failure_message(cause)
            self.assertNotIn("ABCDEF123456", text)
            self.assertNotEqual(code, 401)  # cerraría la sesión del usuario
        texts = {market.failure_message(c)[1]
                 for c in ("key", "invalid", "premium", "burst", "daily", "net", "empty")}
        self.assertEqual(len(texts), 7)

    def test_precios_no_positivos_se_descartan(self):
        closes = {"2026-01-02": "-5", "2026-01-05": "0", "2026-01-06": "3",
                  "2026-01-07": "NaN", "2026-01-08": "x"}
        ts = {d: {"4. close": c} for d, c in closes.items()}
        self.assertEqual(market.valid_points(ts), [("2026-01-06", 3.0)])

    def test_normaliza(self):
        self.assertEqual(market.normalize_symbol(" aapl "), "AAPL")
        self.assertEqual(market.normalize_symbol("brk.b"), "BRK.B")


class MarketApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.srv = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()
        time.sleep(0.2)
        cls._orig_av = market._av_get
        cls.calls = []
        cls.payload = fixture_series()

        def fake_av(symbol, key):
            cls.calls.append((symbol,))
            assert key, "la llamada saliente necesita clave del servidor"
            return cls.payload

        market._av_get = fake_av

    @classmethod
    def tearDownClass(cls):
        market._av_get = cls._orig_av
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        ratelimit._rate.clear()
        market._market_calls.clear()
        type(self).calls.clear()

    def test_sin_sesion(self):
        st, _ = call(self.port, "/api/market/status")
        self.assertEqual(st, 401)

    def test_status_no_filtra_clave(self):
        tok = mkuser(self.port, "mkt1")
        st, body = call(self.port, "/api/market/status", token=tok)
        self.assertEqual(st, 200)
        self.assertTrue(body["configured"])
        self.assertNotIn("TESTKEY", json.dumps(body))

    def test_clave_por_usuario(self):
        tokA = mkuser(self.port, "mktk1")
        tokB = mkuser(self.port, "mktk2")
        st, _ = call(self.port, "/api/market/key", "POST", {"key": "corta"}, token=tokA)
        self.assertEqual(st, 400)
        saved = os.environ.pop("NEVERRED_ALPHA_VANTAGE_KEY")
        try:
            # A configura la suya; B sigue sin clave.
            st, body = call(self.port, "/api/market/key", "POST",
                            {"key": "ClaveDeA12345678"}, token=tokA)
            self.assertEqual(st, 200)
            _, sA = call(self.port, "/api/market/status", token=tokA)
            _, sB = call(self.port, "/api/market/status", token=tokB)
            self.assertTrue(sA["configured"])
            self.assertFalse(sB["configured"])
            # B no puede añadir sin clave; A sí.
            market._market_calls.clear()
            st, _ = call(self.port, "/api/market/tickers", "POST",
                         {"symbol": "KEYA"}, token=tokB)
            self.assertEqual(st, 400)
            market._market_calls.clear()
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": "KEYA"}, token=tokA)
            self.assertEqual(st, 200, body)
            # A la borra y se queda sin clave (sin defecto de instalación).
            st, _ = call(self.port, "/api/market/key", "DELETE", token=tokA)
            self.assertEqual(st, 200)
            _, sA = call(self.port, "/api/market/status", token=tokA)
            self.assertFalse(sA["configured"])
        finally:
            os.environ["NEVERRED_ALPHA_VANTAGE_KEY"] = saved

    def test_una_clave_que_no_es_texto_se_rechaza(self):
        """D-146: un número o una lista eran un error interno (500)."""
        tok = mkuser(self.port, "mktipo")
        for key in (1234567890123456, 1.5, True, ["ABCDEFGH12345678"], {"key": "x"}, None, ""):
            st, body = call(self.port, "/api/market/key", "POST", {"key": key}, token=tok)
            self.assertEqual((st, body["error"]), (400, "Clave no válida."), key)

    def test_borrado_cuenta_limpia_mercado(self):
        tok = mkuser(self.port, "mkdel")
        market._market_calls.clear()
        st, _ = call(self.port, "/api/market/tickers", "POST",
                     {"symbol": "BYE"}, token=tok)
        self.assertEqual(st, 200)
        st, _ = call(self.port, "/api/market/key", "POST",
                     {"key": "ClaveBye12345678"}, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        uid = con.execute("SELECT id FROM users WHERE email = ?",
                          ("mkdel@m.local",)).fetchone()["id"]
        con.close()
        st, _ = call(self.port, "/api/account", "DELETE",
                     {"current": "secreta123"}, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        try:
            self.assertEqual(con.execute(
                "SELECT COUNT(*) FROM market_tickers WHERE user_id = ?",
                (uid,)).fetchone()[0], 0)
            self.assertEqual(con.execute(
                "SELECT COUNT(*) FROM market_keys WHERE user_id = ?",
                (uid,)).fetchone()[0], 0)
        finally:
            con.close()

    def test_add_lista_historial_borrado(self):
        tok = mkuser(self.port, "mkt3")
        st, body = call(self.port, "/api/market/tickers", "POST",
                        {"symbol": "aapl"}, token=tok)
        self.assertEqual(st, 200, body)
        h = body["history"]
        self.assertEqual(h["symbol"], "AAPL")
        self.assertIn(h["trend"], ("up", "down", "flat"))
        self.assertGreaterEqual(h["min"], 0)
        self.assertLessEqual(h["min"], h["max"])
        self.assertEqual(len(h["dates"]), len(h["closes"]))
        self.assertFalse(h["stale"])
        # La lista no gasta cuota: sirvió de caché
        st, body = call(self.port, "/api/market/tickers", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(len(body["tickers"]), 1)
        self.assertEqual(body["tickers"][0]["symbol"], "AAPL")
        self.assertIsNotNone(body["tickers"][0]["last"])
        n_calls = len(type(self).calls)
        st, body = call(self.port, "/api/market/history?symbol=AAPL", token=tok)
        self.assertEqual(st, 200)
        self.assertEqual(len(type(self).calls), n_calls)  # caché fresca: 0 llamadas
        # Refresh forzado con guard activo → sirve caducada marcada stale
        market._market_calls[market._key_mark(KEY)] = int(time.time())
        st, body = call(self.port, "/api/market/history?symbol=AAPL&refresh=1",
                        token=tok)
        self.assertEqual(st, 200)
        self.assertTrue(body["stale"])
        # Borrar
        st, _ = call(self.port, "/api/market/tickers?symbol=AAPL", "DELETE",
                     token=tok)
        self.assertEqual(st, 200)
        st, body = call(self.port, "/api/market/tickers", token=tok)
        self.assertEqual(body["tickers"], [])

    def test_ticker_inexistente(self):
        tok = mkuser(self.port, "mkt4")
        cls_payload = type(self).payload
        type(self).payload = {"Error Message": "Invalid API call."}
        try:
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": "ZZZZ"}, token=tok)
            self.assertEqual(st, 404, body)
        finally:
            type(self).payload = cls_payload

    def _with_payload(self, payload, path, *args, **kw):
        market._market_calls.clear()
        saved, type(self).payload = type(self).payload, payload
        try:
            return call(self.port, path, *args, **kw)
        finally:
            type(self).payload = saved

    def test_fallos_con_su_mensaje(self):
        tok = mkuser(self.port, "mktcausa")
        add = ("/api/market/tickers", "POST", {"symbol": "FALLA"})
        for payload, status, text in (
            ({"Error Message": "the parameter apikey is invalid or missing."}, 400, "clave"),
            ({"Error Message": "Invalid API call."}, 404, "FALLA"),
            ({"Information": "This is a premium endpoint."}, 403, "pago"),
            ({"Information": "rate limit is 25 requests per day."}, 429, "diaria"),
            ({"Information": "more sparingly (1 request per second)"}, 429, "minuto"),
            (None, 429, "no responde"),
        ):
            st, body = self._with_payload(payload, *add, token=tok)
            self.assertEqual(st, status, body)
            self.assertIn(text, body["error"])
        # Con precios guardados se sirven, diciendo por qué no son de hoy.
        self.assertEqual(self._with_payload(type(self).payload, *add, token=tok)[0], 200)
        st, body = self._with_payload(
            {"Error Message": "the parameter apikey is invalid or missing."},
            "/api/market/history?symbol=FALLA&refresh=1", token=tok)
        self.assertEqual(st, 200)
        self.assertTrue(body["stale"])
        self.assertIn("clave", body["notice"])
        self.assertNotIn("retry_after", body)

    def test_la_pausa_dice_cuando_reintentar(self):
        tok = mkuser(self.port, "mktgap")
        for sym in ("COLA1", "COLA2", "COLA3"):
            market._market_calls.clear()
            self.assertEqual(call(self.port, "/api/market/tickers", "POST",
                                  {"symbol": sym}, token=tok)[0], 200)
        con = server.db()
        con.execute("UPDATE market_cache SET fetched_at = 1000 WHERE symbol LIKE 'COLA%'")
        con.commit()
        con.close()
        market._market_calls.clear()
        _, first = call(self.port, "/api/market/history?symbol=COLA1", token=tok)
        self.assertFalse(first["stale"])
        for sym in ("COLA2", "COLA3"):
            st, body = call(self.port, "/api/market/history?symbol=" + sym, token=tok)
            self.assertEqual(st, 200)
            self.assertTrue(body["stale"])
            self.assertTrue(1 <= body["retry_after"] <= market.MARKET_MIN_GAP)
            market._market_calls.clear()  # ha pasado la pausa
            _, body = call(self.port, "/api/market/history?symbol=" + sym, token=tok)
            self.assertFalse(body["stale"])

    def test_maximo_de_valores(self):
        tok = mkuser(self.port, "mktmax")
        con = server.db()
        uid = con.execute("SELECT id FROM users WHERE email = 'mktmax@m.local'").fetchone()["id"]
        # Quien ya tenga más los conserva, pero no puede añadir otros.
        con.executemany("INSERT INTO market_tickers (user_id, symbol, added_at, position)"
                        " VALUES (?,?,1,?)", [(uid, "M%d" % i, i) for i in range(23)])
        con.commit()
        con.close()
        type(self).calls.clear()
        st, body = call(self.port, "/api/market/tickers", "POST", {"symbol": "OTRO"}, token=tok)
        self.assertEqual(st, 409)
        self.assertIn("20", body["error"])
        self.assertEqual(type(self).calls, [])  # sin gastar cuota
        self.assertEqual(len(call(self.port, "/api/market/tickers", token=tok)[1]["tickers"]), 23)
        for i in range(4):
            call(self.port, "/api/market/tickers?symbol=M%d" % i, "DELETE", token=tok)
        st, _ = call(self.port, "/api/market/tickers", "POST", {"symbol": "OTRO"}, token=tok)
        self.assertEqual(st, 200)

    def test_daily_compact_una_llamada(self):
        # Serie diaria en compact: 1 sola llamada por ticker nuevo.
        tok = mkuser(self.port, "mkt6")
        calls = type(self).calls
        calls.clear()
        market._market_calls.clear()
        st, body = call(self.port, "/api/market/tickers", "POST",
                        {"symbol": "DAILY"}, token=tok)
        self.assertEqual(st, 200, body)
        self.assertEqual(len(calls), 1)
        h = body["history"]
        self.assertEqual(len(h["dates"]), len(h["closes"]))
        self.assertFalse(h["stale"])

    def test_usuarios_aislados(self):
        # Los tickers de A jamás aparecen en la lista de B.
        tokA = mkuser(self.port, "mkta")
        tokB = mkuser(self.port, "mktb")
        st, _ = call(self.port, "/api/market/tickers", "POST",
                     {"symbol": "AISLA"}, token=tokA)
        self.assertEqual(st, 200)
        st, body = call(self.port, "/api/market/tickers", token=tokB)
        self.assertEqual(st, 200)
        self.assertEqual(body["tickers"], [])
        st, body = call(self.port, "/api/market/status", token=tokB)
        self.assertEqual(body["tickers"], 0)
        st, body = call(self.port, "/api/market/status", token=tokA)
        self.assertEqual(body["tickers"], 1)

    def test_cuota_contador(self):
        # Autosuficiente: resetea el contador y gasta 2 llamadas.
        market._market_set_meta(market._av_today_key(KEY), "0")
        tok = mkuser(self.port, "mktq")
        for sym in ("QUOTA", "QUOTB"):
            market._market_calls.clear()  # el guard de cuota no pinta aquí
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": sym}, token=tok)
            self.assertEqual(st, 200, body)
        st, body = call(self.port, "/api/market/status", token=tok)
        q = body["quota"]
        self.assertEqual((q["used"], q["limit"]), (2, 25))

    def test_cuota_y_pausa_por_clave(self):
        # D-79: lo que consulta un usuario ni frena ni gasta la cuota de otro.
        toks = [mkuser(self.port, "mkq%d" % i) for i in (1, 2)]
        for tok, key in zip(toks, ("ClavePrimera1234", "ClaveSegunda1234")):
            call(self.port, "/api/market/key", "POST", {"key": key}, token=tok)
        market._market_calls.clear()
        for tok, sym in zip(toks, ("PKEYA", "PKEYB")):  # seguidas, sin esperar
            st, body = call(self.port, "/api/market/tickers", "POST", {"symbol": sym}, token=tok)
            self.assertEqual(st, 200, body)
            _, body = call(self.port, "/api/market/status", token=tok)
            self.assertEqual(body["quota"]["used"], 1)
        con = server.db()
        stored = "".join(r[0] for r in con.execute("SELECT key FROM market_meta"))
        con.close()
        self.assertNotIn("ClavePrimera", stored)

    def test_cambiar_de_clave_no_salta_la_pausa(self):
        """S-77: la pausa era solo por clave: con una inventada en cada petición, la misma cuenta
        consultaba a Alpha Vantage sin parar desde este servidor."""
        tok = mkuser(self.port, "mkprisa")
        waits = []
        for i in range(3):
            self.assertEqual(call(self.port, "/api/market/key", "POST",
                                  {"key": "ClaveInventada%04d" % i}, token=tok)[0], 200)
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": "PRISA%d" % i}, token=tok)
            waits.append((st, body.get("retry_after", 0) > 0))
        self.assertEqual(waits, [(200, False), (429, True), (429, True)])
        # Y dos cuentas con la misma clave la comparten también al esperar.
        for name in ("mkprisa2", "mkprisa3"):
            tok = mkuser(self.port, name)
            call(self.port, "/api/market/key", "POST", {"key": "ClaveCompartida1"}, token=tok)
            waits.append(call(self.port, "/api/market/tickers", "POST", {"symbol": name.upper()}, token=tok)[0])
        self.assertEqual((waits[3:], len(type(self).calls)), ([200, 429], 2))

    def test_los_cambios_de_clave_tienen_tope(self):
        """S-77: y cada cuenta puede cambiarla unas cuantas veces, sin frenar a las demás."""
        one, other = mkuser(self.port, "mktope1"), mkuser(self.port, "mktope2")
        with mock.patch.object(ratelimit, "RATE_MAX", 3):
            codes = [call(self.port, "/api/market/key", "POST", {"key": "ClaveCualquiera%d" % i},
                          token=tok)[0] for tok in (one, other) for i in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429] * 2)

    def test_limpieza_de_restos(self):
        # D-79: 30 días de contadores y valores que ya no sigue nadie.
        tok = mkuser(self.port, "mkclean")
        call(self.port, "/api/market/tickers", "POST", {"symbol": "SIGUE"}, token=tok)
        con = server.db()
        con.executemany("INSERT INTO market_meta (key, value) VALUES (?, '3')",
                        [("av_used_2026-01-%02d" % d,) for d in range(1, 31)])
        con.execute("INSERT INTO market_meta (key, value) VALUES ('otra_cosa', 'x')")
        con.execute("UPDATE market_cache SET fetched_at = 1 WHERE symbol = 'SIGUE'")
        con.execute("INSERT INTO market_cache (symbol, fetched_at, points) VALUES ('NADIE', 1, '{}')")
        con.commit()
        market._av_count_call(KEY)
        keys = [r[0] for r in con.execute("SELECT key FROM market_meta")]
        cached = [r[0] for r in con.execute("SELECT symbol FROM market_cache")]
        con.close()
        self.assertFalse([k for k in keys if k.startswith("av_used_2026-01")])
        self.assertIn(market._av_today_key(KEY), keys)
        self.assertIn("otra_cosa", keys)
        self.assertIn("SIGUE", cached)
        self.assertNotIn("NADIE", cached)

    def test_cuota_fallo_red_no_cuenta(self):
        # Si la petición a Alpha Vantage no llega a salir (_av_get → None,
        # p. ej. timeout), el contador NO se incrementa: antes se computaba
        # siempre y un fallo de red quemaba cómputo del día.
        market._market_set_meta(market._av_today_key(KEY), "0")
        market._market_calls.clear()
        orig = market._av_get
        market._av_get = lambda symbol, key: None
        try:
            tok = mkuser(self.port, "mktfail")
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": "FDNET"}, token=tok)
            self.assertEqual(st, 429, body)
        finally:
            market._av_get = orig
        used, limit = market._av_quota(KEY)
        self.assertEqual(used, 0, "el fallo de red no debe computar cuota")
        self.assertEqual(limit, 25)

    def test_demo_limpia_mercado(self):
        # La demo es efímera: entrar restablece tickers y clave.
        tok = mkuser(self.port, "mkdemo")
        market._market_calls.clear()
        st, _ = call(self.port, "/api/market/tickers", "POST",
                     {"symbol": "DEMOT"}, token=tok)
        self.assertEqual(st, 200)
        st, _ = call(self.port, "/api/market/key", "POST",
                     {"key": "ClaveDemo1234567"}, token=tok)
        self.assertEqual(st, 200)
        con = server.db()
        uid = con.execute("SELECT id FROM users WHERE email = ?",
                          ("mkdemo@m.local",)).fetchone()["id"]
        con.execute("UPDATE users SET email = ? WHERE id = ?",
                    (server.DEMO_EMAIL, uid))
        con.commit()
        con.close()
        st, _ = call(self.port, "/api/demo", "POST")
        self.assertEqual(st, 200)
        con = server.db()
        try:
            self.assertEqual(con.execute(
                "SELECT COUNT(*) FROM market_tickers WHERE user_id = ?",
                (uid,)).fetchone()[0], 0)
            self.assertEqual(con.execute(
                "SELECT COUNT(*) FROM market_keys WHERE user_id = ?",
                (uid,)).fetchone()[0], 0)
        finally:
            con.close()

    def test_export_log(self):
        tok = mkuser(self.port, "mkexp")
        st, body = call(self.port, "/api/me", token=tok)
        self.assertEqual(st, 200)
        # Registrarse no es exportar: el aviso no puede contar 30 días (D-55).
        self.assertEqual(body["last_export"], 0)
        before = int(time.time())
        st, _ = call(self.port, "/api/export-log", "POST", {}, token=tok)
        self.assertEqual(st, 200)
        st, body = call(self.port, "/api/me", token=tok)
        self.assertGreaterEqual(body["last_export"], before)

    def test_orden_manual(self):
        tokA = mkuser(self.port, "mkord1")
        tokB = mkuser(self.port, "mkord2")
        for sym in ("ORD1", "ORD2", "ORD3"):
            market._market_calls.clear()
            st, _ = call(self.port, "/api/market/tickers", "POST",
                         {"symbol": sym}, token=tokA)
            self.assertEqual(st, 200)
        market._market_calls.clear()
        st, _ = call(self.port, "/api/market/tickers", "POST",
                     {"symbol": "OTRO"}, token=tokB)
        self.assertEqual(st, 200)
        st, body = call(self.port, "/api/market/tickers", token=tokA)
        self.assertEqual([t["symbol"] for t in body["tickers"]],
                         ["ORD1", "ORD2", "ORD3"])
        # Reordena los suyos.
        st, _ = call(self.port, "/api/market/order", "PUT",
                     {"order": ["ORD3", "ORD1", "ORD2"]}, token=tokA)
        self.assertEqual(st, 200)
        st, body = call(self.port, "/api/market/tickers", token=tokA)
        self.assertEqual([t["symbol"] for t in body["tickers"]],
                         ["ORD3", "ORD1", "ORD2"])
        # B no se ve afectado.
        st, body = call(self.port, "/api/market/tickers", token=tokB)
        self.assertEqual([t["symbol"] for t in body["tickers"]], ["OTRO"])
        # Órdenes inválidas: vacía, con duplicados, incompleta y con ticker ajeno.
        for bad in ([], ["ORD3", "ORD3"], ["ORD3", "ORD1"],
                    ["ORD3", "ORD1", "ORD2", "OTRO"]):
            st, _ = call(self.port, "/api/market/order", "PUT",
                         {"order": bad}, token=tokA)
            self.assertEqual(st, 400, bad)
        # Tras los rechazos, el orden sigue intacto.
        st, body = call(self.port, "/api/market/tickers", token=tokA)
        self.assertEqual([t["symbol"] for t in body["tickers"]],
                         ["ORD3", "ORD1", "ORD2"])

    def test_sin_clave(self):
        tok = mkuser(self.port, "mkt5")
        saved = os.environ.pop("NEVERRED_ALPHA_VANTAGE_KEY")
        try:
            st, body = call(self.port, "/api/market/tickers", "POST",
                            {"symbol": "AAPL"}, token=tok)
            self.assertEqual(st, 400)
        finally:
            os.environ["NEVERRED_ALPHA_VANTAGE_KEY"] = saved


class MarketStatsTest(unittest.TestCase):
    """Tendencia y extremos: la app solo usa el cálculo del servidor."""

    def test_tendencia(self):
        for last, trend in ((100.2, "up"), (99.8, "down"), (100.05, "flat"),
                            (100, "flat"), (99.95, "flat")):
            self.assertEqual(market._market_stats([100, last])["trend"], trend, last)
        self.assertEqual(market._market_stats([0, 50])["trend"], "flat")

    def test_extremos(self):
        s = market._market_stats([100, 120, 90, 110])
        self.assertEqual((s["first"], s["last"], s["min"], s["max"], s["change_pct"], s["points"]),
                         (100, 110, 90, 120, 10, 4))


if __name__ == "__main__":
    unittest.main(verbosity=1)
