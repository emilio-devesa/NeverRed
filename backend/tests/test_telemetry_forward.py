#!/usr/bin/env python3
"""Tests del forward de telemetría (solo stdlib).

El monitor vive en la rama `telemetry-monitor`: aquí la app envía a
`fake_receiver.FakeReceiver`, que aplica el mismo contrato.

Uso desde la raíz del repo:
    python3 backend/tests/test_telemetry_forward.py
"""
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
os.environ["NEVERRED_DB"] = _tmp.name
os.environ["NEVERRED_RATE_MAX"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
import telemetry  # noqa: E402
import telemetry_common as _tc  # noqa: E402
import telemetry_forward  # noqa: E402
from fake_receiver import FakeReceiver  # noqa: E402


class ForwardCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.rx = FakeReceiver(token="tok-secreto-test")

    @classmethod
    def tearDownClass(cls):
        cls.rx.close()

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

    def test_ida_y_vuelta_idempotente(self):
        telemetry.TELEMETRY_SINK = self.rx.url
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
            iid = telemetry.get_install_id()
            got = set(self.rx.rows(iid))
            self.assertIn(("vista_diario", 2), got)
            self.assertIn(("asiento_creado", 1), got)
            # hora, plataforma y stats viajan con el lote
            self.assertTrue(all(k[2] for k in self.rx.batches if k[0] == iid))
            self.assertEqual(self.rx.platforms[iid], telemetry.TELEMETRY_PLATFORM)
            self.assertGreaterEqual(self.rx.stats[iid]["total_sends"], 1)
            # reintento: idempotente, sin duplicados
            con = sqlite3.connect(_tmp.name)
            con.execute("UPDATE telemetry_forward SET last_id = 0, watermark = 0 WHERE id = 1")
            con.commit()
            con.close()
            telemetry.forward_once(force=True)
            self.assertEqual(sum(n for _, n in self.rx.rows(iid)), 3)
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
                [(t, 1, "simulador_rendimiento", "{}"), (t, 1, "simulador_rendimiento", "{}")])
            con.commit()
            aggs, cursor = telemetry_forward.build_batch(con, base)
            self.assertEqual([a["count"] for a in aggs
                              if a["event"] == "simulador_rendimiento"], [2])
            self.assertGreater(cursor, base)
            # Mismo segundo que el lote anterior: el antiguo `ts > watermark`
            # lo perdía; el cursor por id lo recoge.
            con.execute("INSERT INTO telemetry_events"
                        " (ts,user_id,event,props) VALUES (?,?,?,?)",
                        (t, 1, "simulador_rendimiento", "{}"))
            con.commit()
            aggs2, cursor2 = telemetry_forward.build_batch(con, cursor)
            # La hora completa (2 + 1), no solo el delta: el sink reemplaza.
            self.assertEqual([a["count"] for a in aggs2
                              if a["event"] == "simulador_rendimiento"], [3])
            self.assertEqual(telemetry_forward.build_batch(con, cursor2),
                             ([], cursor2))
            # Extremo a extremo: dos lotes de la misma hora dejan 3, no 1.
            iid = "d05-" + uuid.uuid4().hex
            self.rx.store({"install_id": iid, "aggregates": aggs, "client_stats": {}})
            self.rx.store({"install_id": iid, "aggregates": aggs2, "client_stats": {}})
            self.assertEqual([n for e, n in self.rx.rows(iid) if e == "simulador_rendimiento"], [3])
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
        rx = FakeReceiver()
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
            rx.store({"install_id": iid, "aggregates": payload["aggregates"],
                      "client_stats": payload.get("client_stats", {})})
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
            rows = rx.rows(iid)
            self.assertEqual((sum(n for _, n in rows), len(rows)), (600, 600))
        finally:
            telemetry_forward.urllib.request.urlopen = orig_open
            con.execute("DELETE FROM telemetry_events WHERE id > ?", (base,))
            con.execute("UPDATE telemetry_forward SET last_id = ? WHERE id = 1",
                        (orig_last,))
            con.commit()
            con.close()
            rx.close()

    def test_loopback_addr(self):
        self.assertTrue(_tc.is_loopback_addr("127.0.0.1"))
        self.assertTrue(_tc.is_loopback_addr("127.0.0.2"))
        self.assertTrue(_tc.is_loopback_addr("::1"))
        self.assertTrue(_tc.is_loopback_addr("::ffff:127.0.0.1"))
        self.assertFalse(_tc.is_loopback_addr("10.0.0.1"))
        self.assertFalse(_tc.is_loopback_addr("172.20.10.13"))
        self.assertFalse(_tc.is_loopback_addr(""))
        self.assertFalse(_tc.is_loopback_addr("no-es-ip"))


class RelayCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.rx = FakeReceiver(token="tok-secreto-test")
        os.environ["NEVERRED_SINK_LOCAL"] = cls.rx.url
        from http.server import ThreadingHTTPServer
        cls.app_srv = ThreadingHTTPServer(("127.0.0.1", 8153), server.Handler)
        threading.Thread(target=cls.app_srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    @classmethod
    def tearDownClass(cls):
        cls.app_srv.shutdown()
        cls.app_srv.server_close()
        cls.rx.close()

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
        self.assertEqual(st, 401)  # el receptor manda; el relay no abre nada
        # Un evento que el receptor no conoce (de una app más nueva) no rechaza
        # el lote ni se guarda; un nombre mal formado sí lo rechaza.
        st, body = self._relay({"install_id": "r" * 16, "version": "t",
                                "aggregates": [{"event": "euros",
                                                "date": "2026-09-29", "count": 1}]})
        self.assertEqual((st, body.get("stored")), (200, 0))
        st, _ = self._relay({"install_id": "r" * 16, "version": "t",
                             "aggregates": [{"event": "Euros €",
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
            os.environ["NEVERRED_SINK_LOCAL"] = self.rx.url


if __name__ == "__main__":
    unittest.main(verbosity=2)
