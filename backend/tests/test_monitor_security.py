#!/usr/bin/env python3
"""Regresiones de seguridad del monitor (S-29, S-30 y conexiones a medias).

Monitor y relay locales con BD temporal: nada sale del equipo.
"""
import http.client
import json
import os
import shutil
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

    def test_una_respuesta_por_conexion(self):
        """S-68: el cuerpo de un GET, que nadie lee, pasaba por otra petición."""
        srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler, "http://127.0.0.1:1")
        port = serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        body = b"GET /otra HTTP/1.1\r\nHost: x\r\n\r\n"
        for path in (b"/health", b"/nada"):
            with self.subTest(path=path):
                s = socket.create_connection(("127.0.0.1", port), timeout=5)
                self.addCleanup(s.close)
                s.sendall(b"GET %s HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n%s"
                          % (path, len(body), body))
                got = b""
                try:
                    while True:
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        got += chunk
                except ConnectionResetError:
                    pass  # cerrar con datos sin leer
                self.assertEqual(got.count(b"HTTP/1.1 "), 1, got)
                self.assertIn(b"Connection: close", got)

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


class PaisTest(unittest.TestCase):
    """País aproximado (2.15.0): el relay lo deduce de la IP y el monitor solo
    guarda el código; la IP no aparece en ningún registro."""

    # El mismo monitor que MonitorTest, sin repetir sus pruebas.
    setUpClass = MonitorTest.__dict__["setUpClass"]
    tearDownClass = MonitorTest.__dict__["tearDownClass"]

    CSV = ("1.0.0.0,1.0.0.255,AU\n"
           "8.8.8.0,8.8.8.255,US\n"
           "2a00:1450::,2a00:1450:ffff:ffff:ffff:ffff:ffff:ffff,IE\n"
           "basura,de,XX\n9.9.9.9,9.9.9.9,usa\n")

    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.csv = os.path.join(tmp, "paises.csv")
        with open(self.csv, "w") as f:
            f.write(self.CSV)
        self.addCleanup(lambda: (os.remove(self.csv), os.rmdir(tmp)))
        p = mock.patch.object(sink, "TOKEN", "token-de-prueba")
        p.start()
        self.addCleanup(p.stop)

    def test_tabla_de_rangos(self):
        geo = relay.GeoIP(self.csv)
        self.assertEqual(geo.load(), 3)  # las dos filas malas se ignoran
        self.assertEqual(geo.country("8.8.8.8"), "US")
        self.assertEqual(geo.country("1.0.0.1"), "AU")
        self.assertEqual(geo.country("::ffff:8.8.8.8"), "US")
        self.assertEqual(geo.country("2a00:1450:4003::1"), "IE")
        for addr in ("8.8.9.1", "9.9.9.9", "192.168.1.2", "127.0.0.1", "nada", ""):
            self.assertIsNone(geo.country(addr), addr)
        self.assertIsNone(relay.GeoIP("").country("8.8.8.8"))
        self.assertIsNone(relay.GeoIP(self.csv + ".no").country("8.8.8.8"))

    def test_red_privada(self):
        """D-144: tu propia red llega con una dirección que no es de ningún país."""
        private = ("192.168.1.2", "10.0.0.7", "100.101.102.103", "127.0.0.1", "::1",
                   "fd7a:115c:a1e0::1", "::ffff:192.168.1.2")
        with_table, without = relay.GeoIP(self.csv, "ES"), relay.GeoIP("", "ES")
        for addr in private:
            self.assertEqual((with_table.country(addr), without.country(addr)), ("ES", "ES"), addr)
        self.assertEqual(with_table.country("8.8.8.8"), "US")
        self.assertIsNone(with_table.country("8.8.9.1"))  # pública y fuera de la tabla
        self.assertIsNone(without.country("8.8.8.8"))
        for bad in ("", "es", "ESP", "España"):
            self.assertIsNone(relay.GeoIP(self.csv, bad).country("192.168.1.2"), bad)

    def test_estado_para_el_panel(self):
        """D-144: el panel dice la tabla que usa el relay, también cuando cambia."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        table = os.path.join(tmp, "ip-country.csv")
        geo = relay.GeoIP(table, "ES")
        geo.on_load = lambda: relay.write_state(tmp)

        def read():
            with open(os.path.join(tmp, relay.STATE_FILE), encoding="utf-8") as f:
                return json.load(f)

        with mock.patch.object(relay, "_geoip", geo), \
                mock.patch.object(sink, "UPDATE_DIR", tmp):
            self.assertIn("no tiene la tabla de países", sink.country_table_note())
            self.assertNotIn("red privada", sink.country_table_note())  # aún no se sabe
            relay.write_state(tmp)
            self.assertEqual(read(), {"ranges": 0, "date": None, "local": "ES"})
            self.assertIn("no tiene la tabla de países", sink.country_table_note())
            shutil.copy(self.csv, table)
            os.utime(table, (1796000000, 1796000000))  # 30/11/2026
            self.assertIsNone(geo.country("8.8.9.1"))  # el siguiente envío la carga
            self.assertEqual(read(), {"ranges": 3, "date": 1796000000, "local": "ES"})
            note = sink.country_table_note()
            self.assertIn("Tabla de países del relay: fichero del 30/11/2026", note)
            self.assertIn(">IP Geolocation by DB-IP<", note)
            self.assertIn("red privada cuentan como ES", note)
            geo.local = ""
            relay.write_state(tmp)
            self.assertIn("NEVERRED_RELAY_LOCAL_COUNTRY", sink.country_table_note())
            # Lo que anota el actualizador: descargada y sin leer, o sin renovar.
            os.remove(os.path.join(tmp, relay.STATE_FILE))
            state = {"countries": {"month": "2026-12", "error": {
                "at": "2026-12-29T13:05:00", "reason": "<b>sin conexión"}}}
            with open(os.path.join(tmp, "monitor-update-state.json"), "w") as f:
                json.dump(state, f)
            note = sink.country_table_note()
            self.assertIn("ya está descargada", note)
            self.assertIn("No se pudo renovar (29/12/2026 13:05): &lt;b&gt;sin conexión.", note)

    def batch(self, iid):
        return {"install_id": iid, "version": "2.15.0", "platform": "macOS",
                "aggregates": [{"event": "idioma_de", "date": "2026-12-16",
                                "hour": "10", "count": 1}], "client_stats": {}}

    def post(self, port, path, body, headers):
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        con.request("POST", path, json.dumps(body),
                    dict({"Content-Type": "application/json"}, **headers))
        res = con.getresponse()
        res.read()
        con.close()
        return res.status

    def country_of(self, iid):
        con = sink.db()
        row = con.execute("SELECT country FROM sink_countries WHERE install_id = ?",
                          (iid,)).fetchone()
        con.close()
        return row[0] if row else None

    def test_del_relay_al_monitor_sin_la_ip(self):
        import contextlib
        import io
        srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler,
                                "http://127.0.0.1:%d" % self.sink_port)
        port = serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        out = io.StringIO()
        auth = {"Authorization": "Bearer token-de-prueba"}
        with mock.patch.object(relay, "_geoip", relay.GeoIP(self.csv)), \
                contextlib.redirect_stdout(out):
            # El funnel entra como loopback con la IP real en X-Forwarded-For;
            # un país que mande el propio cliente no se cree.
            st = self.post(port, "/api/telemetry-ingest", self.batch("pais-uno"),
                           dict(auth, **{"X-Forwarded-For": "8.8.8.8",
                                         common.COUNTRY_HEADER: "FR"}))
            self.assertEqual(st, 200)
            self.assertEqual(self.country_of("pais-uno"), "US")
            # Una IP que no está en la tabla: sin país, y el envío no falla.
            st = self.post(port, "/api/telemetry-ingest", self.batch("pais-dos"),
                           dict(auth, **{"X-Forwarded-For": "203.0.113.9",
                                         common.COUNTRY_HEADER: "FR"}))
            self.assertEqual((st, self.country_of("pais-dos")), (200, None))
            # El país se actualiza con cada envío.
            self.post(port, "/api/telemetry-ingest", self.batch("pais-uno"),
                      dict(auth, **{"X-Forwarded-For": "1.0.0.7"}))
            self.assertEqual(self.country_of("pais-uno"), "AU")
        log = out.getvalue()
        self.assertIn("200 /api/telemetry-ingest", log)
        for ip in ("8.8.8.8", "203.0.113.9", "1.0.0.7", "127.0.0.1"):
            self.assertNotIn(ip, log)

    def test_el_monitor_solo_acepta_codigos(self):
        auth = {"Authorization": "Bearer token-de-prueba"}
        for i, bad in enumerate(("es", "ESP", "E1", "")):
            iid = "pais-malo-%d" % i
            st = self.post(self.sink_port, "/api/telemetry-ingest", self.batch(iid),
                           dict(auth, **{common.COUNTRY_HEADER: bad}))
            self.assertEqual((st, self.country_of(iid)), (200, None), bad)
        # Sin autorización no se guarda nada, tampoco el país.
        st = self.post(self.sink_port, "/api/telemetry-ingest", self.batch("pais-sin"),
                       {common.COUNTRY_HEADER: "ES"})
        self.assertEqual((st, self.country_of("pais-sin")), (401, None))


def tearDownModule():
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(_sink_db.name + suffix):
            os.unlink(_sink_db.name + suffix)


if __name__ == "__main__":
    unittest.main()
