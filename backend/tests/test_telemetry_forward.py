#!/usr/bin/env python3
"""Tests del forward de telemetría (solo stdlib).

Uso desde la raíz del repo:
    python3 backend/tests/test_telemetry_forward.py
"""
import http.client
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error
import uuid

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
_sink = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_sink.close()
os.environ["NEVERRED_DB"] = _tmp.name
os.environ["NEVERRED_SINK_DB"] = _sink.name
os.environ["NEVERRED_SINK_TOKEN"] = "tok-secreto-test"
os.environ["NEVERRED_RATE_MAX"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
import telemetry  # noqa: E402
import telemetry_common as _tc  # noqa: E402
import telemetry_forward  # noqa: E402
import telemetry_relay as relay  # noqa: E402
import telemetry_sink as sink  # noqa: E402


def sink_call(port, path, payload=None, token="tok-secreto-test"):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method="POST" if payload is not None else "GET",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, body


def non_loopback_ip():
    """IP local no loopback, o None si el entorno no tiene una."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1; no envía tráfico
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if ip.startswith("127.") else ip


class ForwardCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        sink.init_db()
        from http.server import ThreadingHTTPServer
        cls.port = 8151
        cls.srv = ThreadingHTTPServer(("127.0.0.1", cls.port), sink.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    def test_backoff(self):
        self.assertEqual(telemetry.backoff_delay(0), 60)
        self.assertEqual(telemetry.backoff_delay(1), 120)
        self.assertEqual(telemetry.backoff_delay(10), 3600)  # tope

    def test_forward_loop_pasa_key_dir(self):
        calls = []

        class Cfg:
            sink = "http://127.0.0.1:1"

        class Con:
            def close(self):
                pass

        def fake_forward(con, iid, version, cfg, key_dir, force=False):
            calls.append(key_dir)
            raise KeyboardInterrupt  # corta el bucle infinito sin simular un fallo

        orig_sleep, orig_forward = telemetry_forward.time.sleep, telemetry_forward.forward_once
        telemetry_forward.time.sleep = lambda _: None
        telemetry_forward.forward_once = fake_forward
        try:
            with self.assertRaises(KeyboardInterrupt):
                telemetry_forward.forward_loop(
                    lambda: Con(), lambda: "iid", "2.6.8", lambda: Cfg(),
                    lambda: "/tmp/keydir")
        finally:
            telemetry_forward.time.sleep = orig_sleep
            telemetry_forward.forward_once = orig_forward
        self.assertEqual(calls, ["/tmp/keydir"])

    def test_sink_auth_y_allowlist(self):
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16, "aggregates": []}, token="malo")
        self.assertEqual(st, 401)
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16,
                           "aggregates": [{"event": "euros", "date": "2026-01-01",
                                           "hour": "10", "count": 1}]})
        self.assertEqual(st, 400)
        st, _ = sink_call(self.port, "/api/telemetry-ingest",
                          {"install_id": "x" * 16,
                           "aggregates": [{"event": "vista_diario",
                                           "date": "2026-01-01",
                                           "hour": "99", "count": 1}]})
        self.assertEqual(st, 400)

    def test_ida_y_vuelta_idempotente(self):
        telemetry.TELEMETRY_SINK = "http://127.0.0.1:%d" % self.port
        telemetry.TELEMETRY_TOKEN = "tok-secreto-test"
        try:
            con = sqlite3.connect(_tmp.name)
            now = int(time.time())
            con.execute("INSERT INTO telemetry_consent (user_id, enabled) VALUES (1,1)"
                        " ON CONFLICT(user_id) DO UPDATE SET enabled=1")
            con.executemany(
                "INSERT INTO telemetry_events (ts, user_id, event, props)"
                " VALUES (?,?,?,?)",
                [(now, 1, "vista_diario", "{}"), (now, 1, "vista_diario", "{}"),
                 (now, 1, "asiento_creado", '{"n_lineas": 2}')])
            con.execute("UPDATE telemetry_forward SET last_id = 0, watermark = 0, fails = 0,"
                        " next_retry = 0 WHERE id = 1")
            con.commit()
            con.close()
            st = telemetry.forward_once(force=True)
            self.assertEqual(st.get("pending"), 0)
            st, body = sink_call(self.port, "/api/sink-summary")
            got = {(b["event"], b["count"]) for b in body["batches"]}
            self.assertIn(("vista_diario", 2), got)
            self.assertIn(("asiento_creado", 1), got)
            # hora, plataforma y stats viajan con el lote
            b0 = body["batches"][0]
            self.assertIn("hour", b0)
            self.assertEqual(b0["platform"], telemetry.TELEMETRY_PLATFORM)
            self.assertTrue(any(s["total_sends"] >= 1 for s in body["stats"]))
            # reintento: idempotente, sin duplicados
            con = sqlite3.connect(_tmp.name)
            con.execute("UPDATE telemetry_forward SET last_id = 0, watermark = 0 WHERE id = 1")
            con.commit()
            con.close()
            telemetry.forward_once(force=True)
            st, body = sink_call(self.port, "/api/sink-summary")
            mine = [b for b in body["batches"]
                    if b["install_id"] == telemetry.get_install_id()]
            self.assertEqual(sum(b["count"] for b in mine), 3)
            # token malo con trabajo pendiente: falla y programa backoff
            con = sqlite3.connect(_tmp.name)
            con.execute("UPDATE telemetry_forward SET last_id = 0, watermark = 0 WHERE id = 1")
            con.commit()
            con.close()
            telemetry.TELEMETRY_TOKEN = "otro"
            st = telemetry.forward_once(force=True)
            self.assertGreater(st["fails"], 0)
            self.assertGreater(st["next_retry_in"], 0)
        finally:
            telemetry.TELEMETRY_SINK = ""
            telemetry.TELEMETRY_TOKEN = ""

    def _fake_sink(self, code, reply=b"{}"):
        """Receptor que responde siempre lo mismo y anota lo que recibe."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        seen = []

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path, json.loads(body.decode())))
                self.send_response(fake.code)
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args):
                pass

        fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        fake.code = code
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        self.addCleanup(fake.server_close)
        self.addCleanup(fake.shutdown)
        return fake, seen

    def _telemetry_db(self, consent):
        """Deja una sola instalación con o sin consentimiento y un evento."""
        con = sqlite3.connect(_tmp.name)
        con.execute("INSERT OR IGNORE INTO users"
                    " (id,name,email,password_hash,created_at)"
                    " VALUES (1,'u','u@t.local','x',1)")
        con.execute("DELETE FROM telemetry_events")
        con.execute("DELETE FROM telemetry_consent")
        con.execute("INSERT INTO telemetry_consent (user_id, enabled, asked)"
                    " VALUES (1,?,1)", (consent,))
        con.execute("INSERT INTO telemetry_events (ts,user_id,event,props)"
                    " VALUES (?,1,'vista_diario','{}')", (int(time.time()),))
        con.execute("INSERT OR IGNORE INTO telemetry_forward (id) VALUES (1)")
        con.execute("UPDATE telemetry_forward SET last_id = 0, fails = 0,"
                    " next_retry = 0")
        con.commit()
        con.close()

    def test_sin_consentimiento_no_hay_trafico_ni_identidad(self):
        """S-15: ni registro, ni clave, ni identificador, tampoco forzando."""
        fake, seen = self._fake_sink(200, b'{"enroll": "pending"}')
        orig = telemetry.DB_PATH
        with tempfile.TemporaryDirectory() as data:
            telemetry.DB_PATH = os.path.join(data, "app.db")
            telemetry.TELEMETRY_SINK = "http://127.0.0.1:%d" % fake.server_port
            try:
                for token in ("", "tok"):
                    telemetry.TELEMETRY_TOKEN = token
                    self._telemetry_db(0)
                    for force in (False, True):
                        st = telemetry.forward_once(force=force)
                        self.assertFalse(st["consent"])
                        self.assertFalse(st["sent"])
                self.assertEqual(seen, [])
                self.assertEqual(os.listdir(data), [])
                # Con consentimiento se contacta; al retirarlo, se deja.
                self._telemetry_db(1)
                telemetry.forward_once(force=True)
                self.assertEqual(len(seen), 1)
                self.assertTrue(os.path.exists(os.path.join(data, "install.id")))
                self._telemetry_db(0)
                telemetry.forward_once(force=True)
                self.assertEqual(len(seen), 1)
            finally:
                telemetry.DB_PATH = orig
                telemetry.TELEMETRY_SINK = telemetry.TELEMETRY_TOKEN = ""

    def test_lote_rechazado_no_bloquea_los_siguientes(self):
        """D-57: 400 y 413 descartan y avanzan; un 500 o un 401 se reintentan."""
        fake, seen = self._fake_sink(400)
        cfg = telemetry_forward.ForwardConfig(
            sink="http://127.0.0.1:%d" % fake.server_port, token="tok")
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        self.addCleanup(con.close)
        cursor = lambda: con.execute(  # noqa: E731
            "SELECT last_id FROM telemetry_forward WHERE id = 1").fetchone()[0]
        for code in (500, 401, 403):
            self._telemetry_db(1)
            fake.code = code
            st = telemetry_forward.forward_once(con, "i" * 16, "t", cfg, "/x", True)
            self.assertEqual((cursor(), st["fails"]), (0, 1), code)
        for code in (400, 413):
            self._telemetry_db(1)
            fake.code = code
            st = telemetry_forward.forward_once(con, "i" * 16, "t", cfg, "/x", True)
            self.assertTrue(st["discarded"])
            self.assertFalse(st["sent"])
            self.assertGreater(cursor(), 0)
        before = cursor()
        con.execute("INSERT INTO telemetry_events (ts,user_id,event,props)"
                    " VALUES (?,1,'app_opened','{}')", (int(time.time()) + 7200,))
        con.commit()
        fake.code = 200
        st = telemetry_forward.forward_once(con, "i" * 16, "t", cfg, "/x", True)
        self.assertTrue(st["sent"])
        self.assertGreater(cursor(), before)
        self.assertEqual([a["event"] for a in seen[-1][1]["aggregates"]], ["app_opened"])

    @unittest.skipUnless(telemetry_forward.have_signer(), "sin ssh-keygen")
    def test_lote_firmado_rechazado_tambien_avanza(self):
        fake, seen = self._fake_sink(400)
        self._telemetry_db(1)
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        self.addCleanup(con.close)
        telemetry_forward.set_identity(con, "approved")
        self.addCleanup(telemetry_forward.set_identity, con, "none")
        cfg = telemetry_forward.ForwardConfig(
            sink="http://127.0.0.1:%d" % fake.server_port)
        with tempfile.TemporaryDirectory() as keys:
            st = telemetry_forward.forward_once(con, "i" * 16, "t", cfg, keys, True)
        self.assertTrue(st["discarded"])
        self.assertIn("signature", seen[0][1])

    def test_plataformas_del_monitor(self):
        """D-65: la app nativa envía `iOS` y `macOS`."""
        for name in ("iOS", "macOS", "Linux", "Windows"):
            self.assertEqual(sink._norm_platform(name), name)
        for name in ("ios", "Android", "", None):
            self.assertEqual(sink._norm_platform(name), "desconocida")

    def test_sin_receptor(self):
        telemetry.TELEMETRY_SINK = ""
        try:
            st = telemetry.forward_once(force=True)
            self.assertEqual(st["configured"], False)
        finally:
            pass

    def test_install_id_lista_blanca(self):
        """S-03: el install_id solo admite el alfabeto que genera la App."""
        base = {"aggregates": [{"event": "vista_diario", "date": "2026-12-01",
                                "hour": "10", "count": 1}]}
        for bad in ("corto", "con espacio", "linea\nnueva", "nulo\x00x",
                    "a1b2c3d4e5f60718\n", "a1b2c3d4e5f60718\r\n",
                    "<script>alert(1)</script>", "á" * 16):
            self.assertIsNotNone(
                _tc.validate_payload(dict(base, install_id=bad)), repr(bad))
            self.assertIsNotNone(
                _tc.validate_enroll({"install_id": bad,
                                     "pubkey": "ssh-ed25519 " + "A" * 40}), repr(bad))
        good = "a1b2c3d4e5f60718"
        self.assertIsNone(_tc.validate_payload(dict(base, install_id=good)))
        self.assertIsNone(_tc.validate_enroll(
            {"install_id": good, "pubkey": "ssh-ed25519 " + "A" * 40}))

    def test_cursor_mismo_segundo_y_hora_completa(self):
        """D-05: el cursor por id no pierde eventos y reagrupa la hora."""
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        con.execute("INSERT OR IGNORE INTO users"
                    " (id,name,email,password_hash,created_at)"
                    " VALUES (1,'u','u@t.local','x',1)")
        base = con.execute(
            "SELECT COALESCE(MAX(id), 0) FROM telemetry_events").fetchone()[0]
        t = int(time.time())
        t -= t % 3600  # inicio de la hora actual: los dos lotes caen en ella
        try:
            con.executemany(
                "INSERT INTO telemetry_events (ts,user_id,event,props)"
                " VALUES (?,?,?,?)",
                [(t, 1, "d05_test", "{}"), (t, 1, "d05_test", "{}")])
            con.commit()
            aggs, cursor = telemetry_forward.build_batch(con, base)
            self.assertEqual([a["count"] for a in aggs
                              if a["event"] == "d05_test"], [2])
            self.assertGreater(cursor, base)
            # Mismo segundo que el lote anterior: el antiguo `ts > watermark`
            # lo perdía; el cursor por id lo recoge.
            con.execute("INSERT INTO telemetry_events"
                        " (ts,user_id,event,props) VALUES (?,?,?,?)",
                        (t, 1, "d05_test", "{}"))
            con.commit()
            aggs2, cursor2 = telemetry_forward.build_batch(con, cursor)
            # La hora completa (2 + 1), no solo el delta: el sink reemplaza.
            self.assertEqual([a["count"] for a in aggs2
                              if a["event"] == "d05_test"], [3])
            self.assertEqual(telemetry_forward.build_batch(con, cursor2),
                             ([], cursor2))
            # Extremo a extremo: dos lotes de la misma hora dejan 3, no 1.
            iid = "d05-" + uuid.uuid4().hex
            sc = sink.db()
            try:
                sink._store_aggregates(
                    sc, {"install_id": iid, "aggregates": aggs,
                         "client_stats": {}}, t)
                sink._store_aggregates(
                    sc, {"install_id": iid, "aggregates": aggs2,
                         "client_stats": {}}, t + 1)
                row = sc.execute(
                    "SELECT count FROM sink_batches WHERE install_id = ?"
                    " AND event = 'd05_test'", (iid,)).fetchone()
            finally:
                sc.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
                sc.commit()
                sc.close()
            self.assertEqual(row["count"], 3)
        finally:
            con.execute("DELETE FROM telemetry_events WHERE id > ?", (base,))
            con.commit()
            con.close()

    def test_backlog_troceado_por_horas(self):
        """D-10: un backlog > límite avanza por lotes; el fallo intermedio no duplica."""
        con = sqlite3.connect(_tmp.name)
        con.row_factory = sqlite3.Row
        con.execute("INSERT OR IGNORE INTO users"
                    " (id,name,email,password_hash,created_at)"
                    " VALUES (1,'u','u@t.local','x',1)")
        base = con.execute(
            "SELECT COALESCE(MAX(id), 0) FROM telemetry_events").fetchone()[0]
        orig_last = con.execute(
            "SELECT last_id FROM telemetry_forward WHERE id = 1").fetchone()
        orig_last = orig_last[0] if orig_last else 0
        con.execute("INSERT INTO telemetry_consent (user_id, enabled) VALUES (1,1)"
                    " ON CONFLICT(user_id) DO UPDATE SET enabled=1")
        start = int(time.time()) - 600 * 3600
        start -= start % 3600
        con.executemany(
            "INSERT INTO telemetry_events (ts,user_id,event,props)"
            " VALUES (?,?,?,?)",
            [(start + i * 3600, 1, "vista_diario", "{}") for i in range(600)])
        end_id = con.execute(
            "SELECT MAX(id) FROM telemetry_events").fetchone()[0]
        con.execute("UPDATE telemetry_forward SET last_id = ?, watermark = 0,"
                    " fails = 0, next_retry = 0 WHERE id = 1", (base,))
        con.commit()
        iid = "d10-" + uuid.uuid4().hex
        sc = sink.db()
        calls = []

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(req, timeout=15):
            payload = json.loads(req.data.decode())
            self.assertLessEqual(len(payload["aggregates"]),
                                 _tc.AGGREGATE_MAX_BATCH)
            self.assertIsNone(_tc.validate_payload(
                {"install_id": iid, "aggregates": payload["aggregates"],
                 "client_stats": payload.get("client_stats", {})}))
            calls.append(payload)
            if len(calls) == 2:
                raise RuntimeError("fallo simulado")  # no se almacena
            sink._store_aggregates(
                sc, {"install_id": iid, "aggregates": payload["aggregates"],
                     "client_stats": payload.get("client_stats", {})},
                int(time.time()))
            return FakeResp()

        orig_open = telemetry_forward.urllib.request.urlopen
        telemetry_forward.urllib.request.urlopen = fake_urlopen
        cfg = telemetry_forward.ForwardConfig(
            sink="http://receptor.invalido", token="tok", platform="test")
        try:
            telemetry_forward.forward_once(con, iid, "test", cfg, "/tmp", True)
            # Segundo lote: falla y no debe avanzar el cursor.
            st = telemetry_forward.forward_once(con, iid, "test", cfg, "/tmp", True)
            self.assertGreater(st["fails"], 0)
            last = con.execute(
                "SELECT last_id FROM telemetry_forward WHERE id = 1").fetchone()[0]
            self.assertGreater(last, base)       # el primer lote sí avanzó
            self.assertLess(last, end_id)        # el segundo quedó pendiente
            # Reintento del lote fallido: avanza hasta el final.
            st = telemetry_forward.forward_once(con, iid, "test", cfg, "/tmp", True)
            self.assertEqual(st["pending"], 0)
            last = con.execute(
                "SELECT last_id FROM telemetry_forward WHERE id = 1").fetchone()[0]
            self.assertEqual(last, end_id)
            # Sin más pendientes: no se envía nada y el cursor no cambia.
            before = len(calls)
            telemetry_forward.forward_once(con, iid, "test", cfg, "/tmp", True)
            self.assertEqual(len(calls), before)
            self.assertEqual(len(calls), 3)  # lote 1, lote 2 (falla) y su reintento
            total = sc.execute(
                "SELECT COALESCE(SUM(count), 0) FROM sink_batches"
                " WHERE install_id = ?", (iid,)).fetchone()[0]
            hours = sc.execute(
                "SELECT COUNT(*) FROM sink_batches WHERE install_id = ?",
                (iid,)).fetchone()[0]
            self.assertEqual((total, hours), (600, 600))
        finally:
            telemetry_forward.urllib.request.urlopen = orig_open
            con.execute("DELETE FROM telemetry_events WHERE id > ?", (base,))
            con.execute("UPDATE telemetry_forward SET last_id = ? WHERE id = 1",
                        (orig_last,))
            con.commit()
            con.close()
            sc.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            sc.commit()
            sc.close()

    def test_dashboard(self):
        sink_call(self.port, "/api/telemetry-ingest",
                  {"install_id": "d" * 16, "version": "t", "platform": "macOS",
                   "aggregates": [{"event": "vista_diario", "date": "2026-09-29",
                                   "hour": "10", "count": 3}]})
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        for needle in ("instalaciones totales", "pico en un día", "pico en una hora",
                       "fallos medios por envío", "Funciones más empleadas",
                       "Versiones", "Plataformas", "<svg"):
            self.assertIn(needle, html)

    def test_dashboard_fichas_colapsables_y_version(self):
        """Fase 1 de 2.9.1: fichas nativas abiertas y versión en el pie."""
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        for title in ("Funciones más empleadas", "Versiones", "Plataformas"):
            self.assertIn("<summary><span class=chev aria-hidden=true>▸</span>"
                          "<h2>%s</h2>" % title, html)
        self.assertGreaterEqual(html.count("<details class=block open>"), 3)
        self.assertIn("panel v" + sink.PANEL_VERSION, html)
        self.assertIn("</footer>", html)
        # Un único campo oculto por formulario (el token va una sola vez).
        form = html[html.index("<form class=importform"):]
        form = form[:form.index("</form>")]
        self.assertEqual(form.count("name=csrf"), 1)
        self.assertNotIn("value='<input", html)

    def test_resumen_publica_version_panel(self):
        st, body = sink_call(self.port, "/api/sink-summary")
        self.assertEqual(st, 200)
        self.assertEqual(body.get("panel_version"), sink.PANEL_VERSION)
        # El monitor no importa config.py, pero en el repositorio ambas
        # versiones deben subir juntas para no olvidar el bump.
        self.assertEqual(sink.PANEL_VERSION, server.VERSION)

    def test_orden_pares_y_parametros(self):
        pairs = [("b", 2), ("a", 5), ("c", 1)]
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "name", "asc")],
                         ["a", "b", "c"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "name", "desc")],
                         ["c", "b", "a"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "count", "desc")],
                         ["a", "b", "c"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "count", "asc")],
                         ["c", "b", "a"])
        self.assertEqual([p[0] for p in sink._sorted_pairs(pairs, "pct", "desc")],
                         ["a", "b", "c"])
        default = ("count", "desc")
        self.assertEqual(sink._sort_state({}, "sort_x", sink._RANK_SORTS, default),
                         default)
        self.assertEqual(
            sink._sort_state({"sort_x": ["otro:desc"]}, "sort_x",
                             sink._RANK_SORTS, default), default)
        self.assertEqual(
            sink._sort_state({"sort_x": ["name:desc"]}, "sort_x",
                             sink._RANK_SORTS, default), ("name", "desc"))
        self.assertEqual(
            sink._sort_state({"sort_x": ["count"]}, "sort_x",
                             sink._RANK_SORTS, default), ("count", "desc"))

    def test_dashboard_ordena_versiones(self):
        """Orden por nombre/total y barras relativas al máximo real."""
        import re
        import urllib.request
        iid = "sortvers-0001"
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-01-01", "00", "vista_inicio", 1, "sort-aaa",
                 "macOS", 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-01-01", "00", "vista_diario", 9, "sort-zzz",
                 "macOS", 1))
            con.commit()

            def rows_for(query):
                with urllib.request.urlopen(
                        "http://127.0.0.1:%d/%s" % (self.port, query)) as r:
                    html = r.read().decode()
                block = html[html.index("<h2>Versiones</h2>"):]
                block = block[:block.index("</details>")]
                return html, block[block.index("<div class=ranking>"):]

            _, rows_default = rows_for("")
            color_default = re.search(
                r"<span class=name>sort-aaa</span><span class=bar>"
                r"<i style='width:[0-9.]+%;background:([^']+)'",
                rows_default).group(1)

            html, rows = rows_for("?sort_version=name:asc")
            self.assertLess(rows.index("sort-aaa"), rows.index("sort-zzz"))
            match = re.search(
                r"<span class=name>sort-aaa</span><span class=bar>"
                r"<i style='width:([0-9.]+)%;background:([^']+)'", rows)
            self.assertIsNotNone(match)
            self.assertEqual(match.group(1), "11.1")
            # La fila reordenada conserva el color que tenía por defecto.
            self.assertEqual(match.group(2), color_default)
            self.assertIn("aria-current=true", html)
            self.assertIn("sort_version=count%3Adesc", html)

            _, rows = rows_for("?sort_version=count:desc")
            self.assertLess(rows.index("sort-zzz"), rows.index("sort-aaa"))

            # Un valor inválido no rompe ni se refleja: cae al orden por total.
            html, rows = rows_for("?sort_version=otro:desc")
            self.assertLess(rows.index("sort-zzz"), rows.index("sort-aaa"))
            self.assertNotIn("otro:desc", html)
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.commit()
            con.close()

    @staticmethod
    def _backup(iid, status="approved"):
        """Copia mínima y válida con un lote, una identidad y unas stats."""
        return {
            "format": sink.EXPORT_FORMAT,
            "format_version": sink.EXPORT_FORMAT_VERSION,
            "panel_version": sink.PANEL_VERSION,
            "exported_at": "2026-12-14T00:00:00Z",
            "counts": {"batches": 1, "identities": 1, "stats": 1},
            "batches": [{"install_id": iid, "day": "2099-03-01", "hour": "09",
                         "event": "vista_inicio", "count": 4,
                         "version": "2.9.0", "platform": "macOS",
                         "updated_at": 10}],
            "identities": [{"install_id": iid, "pubkey": "", "status": status,
                            "first_seen": 5, "updated_at": 10}],
            "stats": [{"install_id": iid, "total_sends": 4, "total_fails": 0,
                       "version": "2.9.0", "updated_at": 10}],
        }

    def _post_raw(self, path, body, ctype, headers=None):
        """POST sin seguir redirecciones: devuelve (estado, cabeceras, cuerpo)."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", path, body=body,
                     headers=dict({"Content-Type": ctype}, **(headers or {})))
        r = conn.getresponse()
        data = r.read()
        result = (r.status, dict(r.getheaders()), data)
        conn.close()
        return result

    def test_clean_import_valida(self):
        """El fichero se valida entero antes de escribir una sola fila."""
        ok = self._backup("validacion-0001")

        def falla(payload, needle):
            with self.assertRaises(ValueError) as ctx:
                sink.clean_import(payload)
            self.assertIn(needle, str(ctx.exception))

        falla([], "objeto JSON")
        falla({"format": "otro", "format_version": 1}, "Formato")
        bad = dict(ok, format_version=99)
        falla(bad, "Versión de formato")
        bad = dict(ok, format_version=True)
        falla(bad, "Versión de formato")
        bad = dict(ok, batches=None)
        falla(bad, "Falta la lista batches")
        bad = dict(ok, counts={"batches": 2, "identities": 1, "stats": 1})
        falla(bad, "contadores")

        for field, value, needle in (
                ("install_id", "corto", "install_id inválido"),
                ("count", True, "count"),
                ("count", -1, "count"),
                ("count", 10 ** 7, "count"),
                ("event", "evento_inventado", "Evento no catalogado"),
                ("day", "2099-3-1", "Fecha inválida"),
                ("hour", "24", "Hora inválida"),
                ("updated_at", 10 ** 12, "updated_at")):
            row = dict(ok["batches"][0])
            row[field] = value
            falla(dict(ok, batches=[row]), needle)

        row = dict(ok["identities"][0], status="banneado")
        falla(dict(ok, identities=[row]), "Estado inválido")
        row = dict(ok["identities"][0], install_id="mal id")
        falla(dict(ok, identities=[row]), "install_id inválido")
        row = dict(ok["stats"][0], total_sends=-1)
        falla(dict(ok, stats=[row]), "total_sends")
        falla(dict(ok, stats=[{"install_id": "validacion-0001"}] * 20001),
              "Demasiadas filas")

        # Una identidad aprobada en el fichero entra igualmente pendiente.
        data = sink.clean_import(dict(ok, identities=[
            dict(ok["identities"][0], status="approved")]))
        self.assertEqual(data["identities"][0][2], "pending")

    def test_import_json_anade_y_no_sobrescribe(self):
        iid = "importado-0001"
        prev = "importado-prev-0002"
        token = sink.csrf_issue()
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                (prev, "", "approved", 1, 1))
            con.commit()
        finally:
            con.close()
        try:
            payload = self._backup(iid)
            payload["identities"].append(
                dict(payload["identities"][0], install_id=prev,
                     status="approved"))
            payload["counts"]["identities"] = 2
            body = json.dumps(payload).encode()
            st, headers, raw = self._post_raw(
                "/api/sink-import", body, "application/json",
                {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            out = json.loads(raw.decode())
            self.assertTrue(out["ok"])
            self.assertEqual(out["inserted"],
                             {"batches": 1, "identities": 1, "stats": 1})
            self.assertEqual(out["skipped"],
                             {"batches": 0, "identities": 1, "stats": 0})
            self.assertEqual(headers.get("Cache-Control"), "no-store")

            con = sink.db()
            try:
                status = con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (iid,)).fetchone()[0]
                self.assertEqual(status, "pending")
                self.assertEqual(con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (prev,)).fetchone()[0], "approved")
                self.assertEqual(con.execute(
                    "SELECT count FROM sink_batches WHERE install_id = ?",
                    (iid,)).fetchone()[0], 4)
            finally:
                con.close()

            # Repetir la misma copia no duplica nada ni cambia estados.
            st, _, raw = self._post_raw("/api/sink-import", body,
                                        "application/json",
                                        {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            out = json.loads(raw.decode())
            self.assertEqual(out["inserted"],
                             {"batches": 0, "identities": 0, "stats": 0})
            self.assertEqual(out["skipped"],
                             {"batches": 1, "identities": 2, "stats": 1})
            con = sink.db()
            try:
                self.assertEqual(con.execute(
                    "SELECT status FROM sink_identities WHERE install_id = ?",
                    (prev,)).fetchone()[0], "approved")
            finally:
                con.close()
        finally:
            con = sink.db()
            try:
                for table in ("sink_batches", "sink_identities", "sink_stats"):
                    con.execute("DELETE FROM %s WHERE install_id IN (?,?)"
                                % table, (iid, prev))
                con.commit()
            finally:
                con.close()

    def test_import_atomico_revierte(self):
        """Si una fila falla a mitad, la transacción entera se deshace."""
        iid = "importado-atom-0006"
        row = (iid, "2099-04-01", "00", "vista_inicio", 1, "", "macOS", 1)
        con = sink.db()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                sink.apply_import(con, {
                    "batches": [row, (None,) + row[1:]],
                    "identities": [(iid, "", "pending", 1, 1)],
                    "stats": [(iid, 1, 0, "", 1)]})
            for table in ("sink_batches", "sink_identities", "sink_stats"):
                self.assertIsNone(con.execute(
                    "SELECT 1 FROM %s WHERE install_id = ?" % table,
                    (iid,)).fetchone(), table)
            self.assertFalse(con.in_transaction)
        finally:
            con.close()

    def test_panel_escapa_version_importada(self):
        """Una versión con etiquetas entra como dato y sale escapada."""
        iid = "importado-xss-0007"
        token = sink.csrf_issue()
        payload = {
            "format": sink.EXPORT_FORMAT,
            "format_version": sink.EXPORT_FORMAT_VERSION,
            "counts": {"batches": 1, "identities": 0, "stats": 0},
            "batches": [{"install_id": iid, "day": "2099-05-01", "hour": "08",
                         "event": "vista_inicio", "count": 1,
                         "version": "<img src=x>", "platform": "macOS",
                         "updated_at": 1}],
            "identities": [],
            "stats": [],
        }
        try:
            st, _, _ = self._post_raw("/api/sink-import",
                                      json.dumps(payload).encode(),
                                      "application/json",
                                      {"X-CSRF-Token": token})
            self.assertEqual(st, 200)
            import urllib.request
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
            self.assertNotIn("<img src=x>", html)
            self.assertIn("&lt;img src=x&gt;", html)
        finally:
            con = sink.db()
            try:
                con.execute("DELETE FROM sink_batches WHERE install_id = ?",
                            (iid,))
                con.commit()
            finally:
                con.close()

    def test_import_formulario_multipart_y_textarea(self):
        """La ficha acepta fichero o pegado y redirige con el resumen."""
        iid = "importado-form-0003"
        token = sink.csrf_issue()
        boundary = "----neverredtest"
        payload = json.dumps(self._backup(iid)).encode()
        body = (
            ("--%s\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n"
             "%s\r\n" % (boundary, token)).encode()
            + ("--%s\r\nContent-Disposition: form-data; name=\"backup\";"
               " filename=\"copia.json\"\r\nContent-Type: application/json"
               "\r\n\r\n" % boundary).encode()
            + payload + ("\r\n--%s--\r\n" % boundary).encode())
        try:
            st, headers, _ = self._post_raw(
                "/api/sink-import", body,
                "multipart/form-data; boundary=" + boundary)
            self.assertEqual(st, 303)
            location = headers.get("Location") or ""
            self.assertIn("imported=1", location)
            self.assertIn("bi=1", location)
            self.assertIn("ii=1", location)

            import urllib.parse
            import urllib.request
            with urllib.request.urlopen("http://127.0.0.1:%d%s"
                                        % (self.port, location)) as r:
                html = r.read().decode()
            self.assertIn("Importación completada: 1 lotes nuevos", html)
            self.assertIn("pendientes", html)

            # El pegado usa un formulario urlencoded con el campo payload.
            iid2 = "importado-form-0004"
            body = ("csrf=%s&payload=%s"
                    % (token, urllib.parse.quote(
                        json.dumps(self._backup(iid2))))).encode()
            st, headers, _ = self._post_raw(
                "/api/sink-import", body,
                "application/x-www-form-urlencoded")
            self.assertEqual(st, 303)
            self.assertIn("bi=1", headers.get("Location") or "")
        finally:
            con = sink.db()
            try:
                for table in ("sink_batches", "sink_identities", "sink_stats"):
                    con.execute("DELETE FROM %s WHERE install_id IN (?,?)"
                                % table, (iid, "importado-form-0004"))
                con.commit()
            finally:
                con.close()

    def test_import_defensas(self):
        body = json.dumps(self._backup("importado-def-0005")).encode()
        token = sink.csrf_issue()

        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json")
        self.assertEqual(st, 403)
        st, _, raw = self._post_raw("/api/sink-import", body,
                                    "application/json",
                                    {"X-CSRF-Token": "inventado"})
        self.assertEqual(st, 403)
        self.assertIn("CSRF", json.loads(raw.decode())["error"])

        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json",
                                  {"X-CSRF-Token": token,
                                   "Host": "pagina-del-atacante.example"})
        self.assertEqual(st, 403)
        st, _, _ = self._post_raw("/api/sink-import", body,
                                  "application/json",
                                  {"X-CSRF-Token": token,
                                   "Origin": "http://evil.example"})
        self.assertEqual(st, 403)

        st, _, _ = self._post_raw("/api/sink-import", b"basura",
                                  "multipart/form-data; boundary=x",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        self.assertIsNone(sink._multipart_fields(b"x",
                                                 "multipart/form-data\r\nX: y"))
        st, _, _ = self._post_raw("/api/sink-import", b"{no json",
                                  "application/json",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        st, _, _ = self._post_raw("/api/sink-import", body, "text/plain",
                                  {"X-CSRF-Token": token})
        self.assertEqual(st, 415)
        st, _, _ = self._post_raw(
            "/api/sink-import", b"{}", "application/json",
            {"X-CSRF-Token": token,
             "Content-Length": str(sink.IMPORT_MAX_BYTES + 1)})
        self.assertEqual(st, 413)

        # Una fila inválida no deja nada escrito (validación antes del commit).
        bad = self._backup("importado-def-0005")
        bad["batches"][0]["day"] = "ayer"
        st, _, raw = self._post_raw("/api/sink-import",
                                    json.dumps(bad).encode(),
                                    "application/json",
                                    {"X-CSRF-Token": token})
        self.assertEqual(st, 400)
        self.assertIn("Fecha inválida", json.loads(raw.decode())["error"])
        con = sink.db()
        try:
            self.assertIsNone(con.execute(
                "SELECT 1 FROM sink_batches WHERE install_id = ?",
                ("importado-def-0005",)).fetchone())
        finally:
            con.close()

    def test_tarta_conserva_orden_y_colores(self):
        """La tarta y la leyenda mantienen el orden descendente original."""
        pairs = [("b", 2), ("a", 5)]
        svg = sink.pie_svg(pairs)
        self.assertLess(svg.index("b: 2"), svg.index("a: 5"))
        self.assertLess(svg.index(sink.PALETTE[0]), svg.index(sink.PALETTE[1]))
        # Ordenar las filas no reconstruye la tarta ni cambia sus colores.
        ordenado = sink._sorted_pairs(pairs, "name", "asc")
        self.assertEqual([p[0] for p in ordenado], ["a", "b"])

    def test_export_vacio(self):
        """El formato también es válido sin ninguna fila."""
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        try:
            con.execute(
                "CREATE TABLE sink_batches (install_id TEXT, day TEXT, hour TEXT,"
                " event TEXT, count INTEGER, version TEXT, platform TEXT,"
                " updated_at INTEGER)")
            con.execute(
                "CREATE TABLE sink_identities (install_id TEXT, pubkey TEXT,"
                " status TEXT, first_seen INTEGER, updated_at INTEGER)")
            con.execute(
                "CREATE TABLE sink_stats (install_id TEXT, total_sends INTEGER,"
                " total_fails INTEGER, version TEXT, updated_at INTEGER)")
            payload = sink.export_payload(con)
        finally:
            con.close()
        self.assertEqual(payload["format"], sink.EXPORT_FORMAT)
        self.assertEqual(payload["format_version"], 1)
        self.assertEqual(payload["counts"],
                         {"batches": 0, "identities": 0, "stats": 0})
        self.assertEqual((payload["batches"], payload["identities"],
                          payload["stats"]), ([], [], []))

    def test_export_json_y_defensas(self):
        import re
        import urllib.request
        iid = "export-0001"
        con = sink.db()
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_batches (install_id, day, hour,"
                " event, count, version, platform, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (iid, "2099-02-01", "10", "vista_inicio", 2, "2.9.0",
                 "macOS", 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid, "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest", "approved",
                 1, 1))
            con.execute(
                "INSERT OR REPLACE INTO sink_stats (install_id, total_sends,"
                " total_fails, version, updated_at) VALUES (?,?,?,?,?)",
                (iid, 7, 1, "2.9.0", 1))
            con.commit()

            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/sink-export" % self.port) as r:
                raw = r.read()
                headers = r.headers
            payload = json.loads(raw.decode())
            self.assertEqual(headers.get("Content-Type"),
                             "application/json; charset=utf-8")
            self.assertRegex(headers.get("Content-Disposition", ""),
                             r'attachment; filename="neverred-sink-'
                             r'\d{8}-\d{6}\.json"')
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            self.assertEqual(payload["counts"]["batches"],
                             len(payload["batches"]))
            self.assertEqual(payload["counts"]["identities"],
                             len(payload["identities"]))
            self.assertEqual(payload["counts"]["stats"], len(payload["stats"]))
            self.assertTrue(any(b["install_id"] == iid
                                for b in payload["batches"]))
            self.assertTrue(any(i["install_id"] == iid
                                for i in payload["identities"]))
            self.assertNotIn(b"tok-secreto-test", raw)
            keys = [(b["install_id"], b["day"], b["hour"], b["event"])
                    for b in payload["batches"]]
            self.assertEqual(keys, sorted(keys))

            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
                self.assertEqual(r.headers.get("Cache-Control"), "no-store")
            self.assertIn("/api/sink-export", html)
            self.assertIn("Descargar copia (JSON)", html)

            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/sink-export" % self.port,
                headers={"Origin": "http://127.0.0.1:%d" % self.port})
            with urllib.request.urlopen(req) as r:
                self.assertEqual(r.status, 200)

            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/sink-export" % self.port,
                headers={"Origin": "http://evil.example"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)

            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.request("GET", "/api/sink-export",
                         headers={"Host": "pagina-del-atacante.example"})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 403)
            conn.close()
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.execute("DELETE FROM sink_identities WHERE install_id = ?", (iid,))
            con.execute("DELETE FROM sink_stats WHERE install_id = ?", (iid,))
            con.commit()
            con.close()

    def test_dashboard_ordena_instalaciones(self):
        import urllib.request
        con = sink.db()
        ids = ("sortinst-a-0001", "sortinst-z-0002")
        try:
            for i, iid in enumerate(ids):
                con.execute(
                    "INSERT OR REPLACE INTO sink_identities (install_id, pubkey,"
                    " status, first_seen, updated_at) VALUES (?,?,?,?,?)",
                    (iid, "", "approved", 1, 100 + i))
            con.commit()
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/?sort_install=name:asc" % self.port) as r:
                html = r.read().decode()
            block = html[html.index("<h2>Instalaciones"):]
            block = block[:block.index("</details>")]
            rows = block[block.index("<div class=ranking>"):]
            self.assertLess(rows.index(ids[0][:12]), rows.index(ids[1][:12]))
            # Las cuatro fichas de datos (funciones, versiones, plataformas e
            # instalaciones) van en <details> abiertos.
            self.assertGreaterEqual(html.count("<details class=block open>"), 4)
            self.assertIn("<summary><span class=chev aria-hidden=true>▸</span>"
                          "<h2>Instalaciones (", html)
        finally:
            con.executemany("DELETE FROM sink_identities WHERE install_id = ?",
                            [(iid,) for iid in ids])
            con.commit()
            con.close()

    def test_dashboard_limita_instalaciones(self):
        """R-02: el panel no carga un número ilimitado de instalaciones."""
        iid_old = "dashcap-oldest-0001"
        iid_new = "dashcap-newest-0105"
        con = sink.db()
        before = con.execute("SELECT COUNT(*) FROM sink_identities").fetchone()[0]
        try:
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                " first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid_old, "", "approved", 1, 1))
            for i in range(104):
                con.execute(
                    "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                    " first_seen, updated_at) VALUES (?,?,?,?,?)",
                    ("dashcap-%04d" % i, "", "approved", 1, 100 + i))
            con.execute(
                "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
                " first_seen, updated_at) VALUES (?,?,?,?,?)",
                (iid_new, "", "approved", 1, int(time.time()) + 100000))
            con.commit()
            import urllib.request
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % self.port) as r:
                html = r.read().decode()
            self.assertIn("Instalaciones (%d)" % (before + 106), html)
            self.assertIn("Mostrando las 100 más recientes.", html)
            self.assertIn(iid_new[:12], html)
            self.assertNotIn(iid_old[:12], html)
        finally:
            con.execute("DELETE FROM sink_identities WHERE install_id LIKE 'dashcap-%'")
            con.commit()
            con.close()

    def test_dashboard_escapa_html_y_atributos(self):
        self.assertEqual(sink._esc("a'b\"c<&"),
                         "a&#x27;b&quot;c&lt;&amp;")
        iid = "x' onmouseover='alert(1)"
        version = '<img src=x onerror=alert(1)>'
        con = sink.db()
        con.execute(
            "INSERT OR REPLACE INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-10-20", "10", "vista_diario", 1, version, "macOS",
             int(time.time())))
        con.execute(
            "INSERT OR REPLACE INTO sink_identities (install_id, pubkey, status,"
            " first_seen, updated_at) VALUES (?,?,?,?,?)",
            (iid, "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest", "pending",
             int(time.time()), int(time.time())))
        con.commit()
        con.close()
        import urllib.request
        with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % self.port) as r:
            html = r.read().decode()
        self.assertNotIn(version, html)
        self.assertNotIn(iid, html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("x&#x27; onmouseover=&#x27;alert(1)", html)

    def test_init_db_conserva_horas(self):
        """D-02: un segundo init_db no debe colapsar el detalle horario."""
        iid = "d02-" + uuid.uuid4().hex
        con = sink.db()
        con.execute(
            "INSERT INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-12-01", "09", "app_opened", 5, "2.7.0", "macOS", 1))
        con.execute(
            "INSERT INTO sink_batches (install_id, day, hour, event, count,"
            " version, platform, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (iid, "2026-12-01", "10", "app_opened", 7, "2.7.0", "macOS", 1))
        con.commit()
        con.close()
        sink.init_db()  # segundo arranque: no debe re-migrar
        con = sink.db()
        try:
            rows = con.execute(
                "SELECT hour, count FROM sink_batches WHERE install_id = ?"
                " ORDER BY hour", (iid,)).fetchall()
        finally:
            con.execute("DELETE FROM sink_batches WHERE install_id = ?", (iid,))
            con.commit()
            con.close()
        self.assertEqual([(r["hour"], r["count"]) for r in rows],
                         [("09", 5), ("10", 7)])

    def test_loopback_addr(self):
        self.assertTrue(sink._tc.is_loopback_addr("127.0.0.1"))
        self.assertTrue(sink._tc.is_loopback_addr("127.0.0.2"))
        self.assertTrue(sink._tc.is_loopback_addr("::1"))
        self.assertTrue(sink._tc.is_loopback_addr("::ffff:127.0.0.1"))
        self.assertFalse(sink._tc.is_loopback_addr("10.0.0.1"))
        self.assertFalse(sink._tc.is_loopback_addr("172.20.10.13"))
        self.assertFalse(sink._tc.is_loopback_addr(""))
        self.assertFalse(sink._tc.is_loopback_addr("no-es-ip"))

    def test_get_rechaza_cliente_de_red(self):
        """S-01: con Host loopback, un cliente de red tampoco puede leer."""
        ip = non_loopback_ip()
        if not ip:
            self.skipTest("sin IP no loopback disponible")
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(("0.0.0.0", 0), sink.Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        time.sleep(0.2)
        try:
            # Loopback: el dashboard responde.
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 200)
            conn.close()
            # Cliente de red con Host loopback: se rechaza.
            conn = http.client.HTTPConnection(ip, port, timeout=5)
            conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % port})
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.status, 403)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()


class RelayCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        sink.init_db()
        os.environ["NEVERRED_SINK_LOCAL"] = "http://127.0.0.1:8152"
        from http.server import ThreadingHTTPServer
        cls.sink_srv = ThreadingHTTPServer(("127.0.0.1", 8152), sink.Handler)
        threading.Thread(target=cls.sink_srv.serve_forever, daemon=True).start()
        cls.app_srv = ThreadingHTTPServer(("127.0.0.1", 8153), server.Handler)
        threading.Thread(target=cls.app_srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    def _relay(self, payload, token="tok-secreto-test"):
        req = urllib.request.Request(
            "http://127.0.0.1:8153/api/telemetry-ingest",
            data=json.dumps(payload).encode(), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode() or "{}")
            except Exception:
                body = {}
            return e.code, body

    def test_relay_ok_y_auth(self):
        st, body = self._relay({"install_id": "r" * 16, "version": "t",
                                "aggregates": [{"event": "vista_diario",
                                                "date": "2026-09-29", "count": 2}]})
        self.assertEqual(st, 200)
        self.assertEqual(body.get("stored"), 1)
        st, _ = self._relay({"install_id": "r" * 16, "version": "t",
                             "aggregates": [{"event": "vista_diario",
                                             "date": "2026-09-29", "count": 2}]},
                            token="malo")
        self.assertEqual(st, 401)  # el sink manda; el relay no abre nada
        st, _ = self._relay({"install_id": "r" * 16, "version": "t",
                             "aggregates": [{"event": "euros",
                                             "date": "2026-09-29", "count": 1}]})
        self.assertEqual(st, 400)

    def test_relay_sink_caido(self):
        os.environ["NEVERRED_SINK_LOCAL"] = "http://127.0.0.1:8199"
        try:
            st, body = self._relay({"install_id": "r" * 16, "version": "t",
                                    "aggregates": [{"event": "vista_diario",
                                                    "date": "2026-09-29",
                                                    "count": 1}]})
            self.assertEqual(st, 502)  # la beta reintentará con backoff
        finally:
            os.environ["NEVERRED_SINK_LOCAL"] = "http://127.0.0.1:8152"


class RelayIpCase(unittest.TestCase):
    """S-02: X-Forwarded-For solo se acepta del proxy local (funnel)."""

    class Req:
        def __init__(self, addr, xff=None):
            self.client_address = (addr, 1234)
            self.headers = {"X-Forwarded-For": xff} if xff else {}

    def test_xff_solo_desde_loopback(self):
        self.assertEqual(relay.client_ip(self.Req("127.0.0.1", "203.0.113.9")),
                         "203.0.113.9")
        self.assertEqual(relay.client_ip(self.Req("::ffff:127.0.0.1", "203.0.113.7")),
                         "203.0.113.7")
        # Un cliente de red no puede falsificar su IP para evadir el límite.
        self.assertEqual(relay.client_ip(self.Req("192.168.1.20", "203.0.113.9")),
                         "192.168.1.20")
        self.assertEqual(relay.client_ip(self.Req("::1")), "::1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
