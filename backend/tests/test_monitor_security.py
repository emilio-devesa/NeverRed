#!/usr/bin/env python3
"""Regresiones de seguridad del monitor (S-29, S-30 y conexiones a medias).

Monitor y relay locales con BD temporal: nada sale del equipo.
"""
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

_sink_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_sink_db.close()
os.environ["NEVERRED_SINK_DB"] = _sink_db.name

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import telemetry_common as common  # noqa: E402
import telemetry_relay as relay  # noqa: E402
import telemetry_sink as sink  # noqa: E402


def serve(srv):
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


class MonitorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        sink.init_db()
        cls.sink_srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        cls.sink_port = serve(cls.sink_srv)

    @classmethod
    def tearDownClass(cls):
        cls.sink_srv.shutdown()
        cls.sink_srv.server_close()

    def call(self, method, path, body=None, port=None):
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        con.request(method, path, json.dumps(body) if body is not None else None,
                    {"Content-Type": "application/json"})
        res = con.getresponse()
        raw = res.read()
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, res.headers, data

    KEY = "ssh-ed25519 " + "A" * 68
    OTHER = "ssh-ed25519 " + "B" * 68

    def enroll(self, iid, key=None):
        st, _, data = self.call("POST", "/api/telemetry-enroll",
                                {"install_id": iid, "pubkey": key or self.KEY},
                                port=self.sink_port)
        return st, data.get("enroll")

    def identity(self, iid):
        con = sink.db()
        row = con.execute("SELECT pubkey, status FROM sink_identities"
                          " WHERE install_id = ?", (iid,)).fetchone()
        con.close()
        return tuple(row) if row else None

    def execute(self, sql, *args):
        con = sink.db()
        con.execute(sql, args)
        con.commit()
        con.close()

    def test_un_tercero_no_revoca_una_instalacion(self):
        """S-29: bastaba el identificador para cambiarle la clave."""
        self.assertEqual(self.enroll("instalacion-1"), (200, "pending"))
        self.execute("UPDATE sink_identities SET status = 'approved'"
                     " WHERE install_id = 'instalacion-1'")
        self.assertEqual(self.enroll("instalacion-1", self.OTHER), (200, "pending"))
        self.assertEqual(self.identity("instalacion-1"), (self.KEY, "approved"))
        self.assertEqual(self.enroll("instalacion-1"), (200, "approved"))
        # Revocada por el coordinador, la clave nueva sí puede pedir el alta.
        self.execute("UPDATE sink_identities SET status = 'rejected'"
                     " WHERE install_id = 'instalacion-1'")
        self.enroll("instalacion-1", self.OTHER)
        self.assertEqual(self.identity("instalacion-1"), (self.OTHER, "pending"))

    def test_altas_en_espera_acotadas(self):
        self.execute("DELETE FROM sink_identities")
        with mock.patch.object(sink, "PENDING_MAX", 2):
            self.assertEqual(self.enroll("espera-01")[0], 200)
            self.assertEqual(self.enroll("espera-02")[0], 200)
            self.assertEqual(self.enroll("espera-03")[0], 503)
            self.assertEqual(self.enroll("espera-01")[0], 200)
            old = int(time.time()) - (sink.PENDING_DAYS + 1) * 86400
            self.execute("UPDATE sink_identities SET updated_at = ?"
                         " WHERE install_id = 'espera-01'", old)
            self.assertEqual(self.enroll("espera-03")[0], 200)

    def test_datos_extranos_reciben_400(self):
        """S-30: tipos inesperados o enteros enormes daban un error interno."""
        good = {"event": "vista_diario", "date": "2026-12-16", "hour": "10", "count": 1}
        def payload(stats=None, **change):
            return {"install_id": "instalacion-9", "signature": "x",
                    "aggregates": [dict(good, **change)], "client_stats": stats or {}}
        self.assertIsNone(common.validate_payload(payload()))
        for bad in (payload(event=["a"]), payload(event={"a": 1}),
                    payload(date="2026-02-30"), payload(date="2026-12-16\n"),
                    payload(date="２０２６-12-16"), payload(hour="10\n"),
                    payload(stats={"total_sends": 10 ** 30})):
            with self.subTest(bad=bad):
                st, _, _ = self.call("POST", "/api/telemetry-ingest", bad, port=self.sink_port)
                self.assertEqual(st, 400)

    def test_conexion_a_medias_se_corta(self):
        srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler, "http://127.0.0.1:1")
        port = serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        for handler, p in ((sink.Handler, self.sink_port), (relay.RelayHandler, port)):
            self.assertLessEqual(handler.timeout, 30)
            with self.subTest(p=p), mock.patch.object(handler, "timeout", 0.5):
                s = socket.create_connection(("127.0.0.1", p))
                s.settimeout(5)
                s.sendall(b"POST /api/telemetry-ingest HTTP/1.1\r\nHost: x\r\n"
                          b"Content-Length: 100\r\n\r\n{")
                while s.recv(4096):
                    pass
                s.close()


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(_sink_db.name + suffix):
            os.unlink(_sink_db.name + suffix)


if __name__ == "__main__":
    unittest.main()
