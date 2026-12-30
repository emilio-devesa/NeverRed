#!/usr/bin/env python3
"""Regresiones de seguridad del monitor y del relay (S-29, S-30, S-73, S-81).

Monitor y relay locales con BD temporal: nada sale del equipo.
"""
import contextlib
import http.client
import io
import json
import os
import shutil
import socket
import struct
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

    def waiting(self):
        con = sink.db()
        rows = con.execute("SELECT install_id FROM sink_identities WHERE status = 'pending'"
                           " ORDER BY install_id").fetchall()
        con.close()
        return [r[0] for r in rows]

    def with_data(self, iid):
        """Una instalación pendiente que ya tiene datos, como las de una copia importada."""
        self.enroll(iid)
        self.execute("INSERT INTO sink_batches (install_id, day, event, count, updated_at)"
                     " VALUES (?, '2026-12-16', 'vista_diario', 1, 0)", iid)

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
        """S-29: nunca hay más de PENDING_MAX. S-73: con la lista llena, la que sale es la
        más antigua; antes se rechazaban las nuevas durante 30 días."""
        self.execute("DELETE FROM sink_identities")
        self.with_data("espera-00")
        with mock.patch.object(sink, "PENDING_MAX", 2):
            for iid in ("espera-01", "espera-02", "espera-03", "espera-03"):
                self.assertEqual(self.enroll(iid), (200, "pending"))
            self.assertEqual(self.waiting(), ["espera-00", "espera-02", "espera-03"])
            # La que salió vuelve sola cuando su app lo reintenta.
            self.assertEqual(self.enroll("espera-01"), (200, "pending"))
            self.assertEqual(self.waiting(), ["espera-00", "espera-01", "espera-03"])
            # Si el máximo bajara con la lista llena, se ajusta de una vez.
            with mock.patch.object(sink, "PENDING_MAX", 1):
                self.enroll("espera-04")
            self.assertEqual(self.waiting(), ["espera-00", "espera-04"])
        old = int(time.time()) - (sink.PENDING_DAYS + 1) * 86400
        self.execute("UPDATE sink_identities SET updated_at = ?", old)
        self.enroll("espera-05")
        self.assertEqual(self.waiting(), ["espera-00", "espera-05"])

    def test_quitar_todas_las_pendientes(self):
        """S-73: con cientos en espera, el panel solo dejaba rechazarlas una a una."""
        self.execute("DELETE FROM sink_identities")
        self.with_data("quitar-00")
        for iid, status in (("quitar-01", "approved"), ("quitar-02", "rejected")):
            self.enroll(iid)
            self.execute("UPDATE sink_identities SET status = ? WHERE install_id = ?", status, iid)

        def page():
            con = http.client.HTTPConnection("127.0.0.1", self.sink_port, timeout=10)
            con.request("GET", "/")
            text = con.getresponse().read().decode()
            con.close()
            return text

        def post(csrf, form=False):
            body = {"action": "clear", "csrf": csrf}
            con = http.client.HTTPConnection("127.0.0.1", self.sink_port, timeout=10)
            con.request("POST", "/api/sink-identity",
                        "&".join("%s=%s" % x for x in body.items()) if form else json.dumps(body),
                        {"Content-Type": "application/x-www-form-urlencoded" if form
                         else "application/json"})
            res = con.getresponse()
            raw = res.read()
            con.close()
            return res.status, res.headers.get("Location") if form else json.loads(raw)

        self.enroll("quitar-03")
        self.assertNotIn("value=clear", page())  # con una basta su propio botón
        self.enroll("quitar-04")
        self.assertIn(">Quitar las 2 pendientes</button>", page())
        self.assertEqual(post("no-es-mi-token")[0], 403)
        self.assertEqual(self.waiting(), ["quitar-00", "quitar-03", "quitar-04"])
        self.assertEqual(post(sink.csrf_issue()), (200, {"removed": 2}))
        self.assertEqual(self.waiting(), ["quitar-00"])
        self.assertEqual((self.identity("quitar-01")[1], self.identity("quitar-02")[1]),
                         ("approved", "rejected"))
        self.assertNotIn("value=clear", page())
        # Quitadas, no rechazadas: las de verdad pueden volver a pedir el alta.
        self.assertEqual(self.enroll("quitar-03"), (200, "pending"))
        self.assertEqual(post(sink.csrf_issue(), form=True), (303, "/"))
        self.assertEqual(self.waiting(), ["quitar-00"])

    def test_el_panel_no_se_deja_enmarcar(self):
        """S-81: otra web podía mostrarlo en un marco y aprovechar un clic."""
        def raw(data):
            with socket.create_connection(("127.0.0.1", self.sink_port), timeout=10) as s:
                s.sendall(data)
                got = b""
                while True:
                    chunk = s.recv(65536)
                    if not chunk:
                        return got
                    got += chunk
        form = b"action=clear&csrf=no"
        for name, data, code in (
                ("panel", b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n", b"200"),
                ("tema", b"GET /?tema=claro HTTP/1.0\r\nHost: localhost\r\n\r\n", b"303"),
                ("copia", b"GET /api/sink-export HTTP/1.0\r\nHost: localhost\r\n\r\n", b"200"),
                ("tabla", b"GET /api/sink-csv?tabla=idioma HTTP/1.0\r\nHost: localhost\r\n\r\n",
                 b"200"),
                ("otro host", b"GET / HTTP/1.0\r\nHost: otra.example\r\n\r\n", b"403"),
                ("formulario caducado", b"POST /api/sink-identity HTTP/1.0\r\nHost: localhost\r\n"
                 b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n\r\n%s"
                 % (len(form), form), b"403"),
                ("error de la stdlib", b"PUT / HTTP/1.0\r\nHost: localhost\r\n\r\n", b"501")):
            with self.subTest(name):
                head = raw(data).split(b"\r\n\r\n")[0]
                self.assertEqual(head.split()[1], code)
                self.assertEqual(head.count(b"\r\nX-Frame-Options: DENY"), 1)
                self.assertEqual(
                    head.count(b"\r\nContent-Security-Policy: frame-ancestors 'none'"), 1)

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


class ArranqueTest(unittest.TestCase):
    def test_no_busca_nombres_en_la_red(self):
        """D-161: http.server busca cómo se llama la dirección en la que escucha."""
        with mock.patch("socket.gethostbyaddr", side_effect=AssertionError("busca un nombre")):
            for srv in (sink.SinkServer(("127.0.0.1", 0), sink.Handler),
                        relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler, "http://127.0.0.1:1")):
                self.addCleanup(srv.server_close)
                self.assertEqual((srv.server_name, srv.server_port), srv.server_address)


class TopesDelRelayTest(unittest.TestCase):
    """S-73: nadie puede acaparar el relay. Quien envía de más recibe 408, 429 o 503, que
    la app reintenta; un 400 o un 413 le harían descartar el lote (REJECTED)."""

    # El mismo monitor que MonitorTest, sin repetir sus pruebas.
    setUpClass = MonitorTest.__dict__["setUpClass"]
    tearDownClass = MonitorTest.__dict__["tearDownClass"]
    ENROLL = "/api/telemetry-enroll"
    OTHER = "203.0.113.9"

    def setUp(self):
        self.log = io.StringIO()
        for patch in (mock.patch.dict(relay._rate, clear=True),
                      mock.patch.dict(relay._enrolls, clear=True),
                      contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log)):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def start(self, **limits):
        """Un relay con estos topes; los demás, los de verdad."""
        for name, value in limits.items():
            p = mock.patch.object(relay, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler,
                                     "http://127.0.0.1:%d" % self.sink_port)
        self.port = serve(self.srv)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def open(self, ip, body=b"{", length=100, path=ENROLL):
        """Una petición a la que le falta parte del cuerpo, salvo que se diga otra cosa."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.sendall(b"POST %s HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: %s\r\nContent-Length: %d"
                  b"\r\n\r\n%s" % (path.encode(), ip.encode(), length, body))
        return s

    def code(self, s):
        """Lo que responde, o None si corta sin responder."""
        try:
            head = s.recv(4096)
        except ConnectionError:
            return None
        return int(head.split()[1]) if head else None

    def send(self, ip, iid="instalacion-nueva", path=ENROLL, key=MonitorTest.KEY):
        body = json.dumps({"install_id": iid, "pubkey": key}).encode()
        s = self.open(ip, body, len(body), path)
        try:
            return self.code(s)
        finally:
            s.close()

    def wait(self, what):
        for _ in range(500):
            if what():
                return
            time.sleep(0.02)
        self.fail("no llega")

    def test_red_de_una_direccion(self):
        for ip, net in (("198.51.100.7", "198.51.100.7"), ("::ffff:198.51.100.7", "198.51.100.7"),
                        ("2001:db8:1:2::3", "2001:db8:1::/48"),
                        ("2001:db8:1:ffff::1%en0", "2001:db8:1::/48"),
                        ("2001:db8:2::1", "2001:db8:2::/48"), ("::1", "::/48"),
                        ("lo que sea", ""), ("", "")):
            self.assertEqual(relay.network_of(ip), net, ip)

    def test_una_linea_no_se_salta_el_limite_cambiando_de_direccion(self):
        self.start(RATE_MAX=3)
        codes = [self.send("2001:db8:1:%x::%x" % (i, i)) for i in range(5)]
        self.assertEqual(codes, [200, 200, 200, 429, 429])
        self.assertEqual(self.send("2001:db8:2::1"), 200)
        # Las rutas que no existen también cuentan.
        codes = [self.send(self.OTHER, path="/nada") for _ in range(4)]
        self.assertEqual(codes, [404, 404, 404, 429])

    def test_llenar_la_tabla_no_deja_fuera_a_los_demas(self):
        now = 1000.0
        with mock.patch.object(relay, "RATE_MAX_KEYS", 3), mock.patch.object(relay, "RATE_MAX", 2), \
                mock.patch.object(relay.time, "monotonic", lambda: now):
            for net in ("a", "b", "c"):
                self.assertFalse(relay.rate_limited(net))
            self.assertFalse(relay.rate_limited("d"))
            self.assertEqual(list(relay._rate), ["b", "c", "d"])  # sale la más antigua
            # Las que siguen no pierden su cuenta.
            self.assertFalse(relay.rate_limited("b"))
            self.assertEqual([relay.rate_limited("b") for _ in range(2)], [1, 2])
            self.assertEqual(list(relay._rate), ["b", "c", "d"])
            now += relay.RATE_WINDOW - 1
            self.assertTrue(relay.rate_limited("b"))
            now += 1  # al acabar la ventana, se empieza de cero y se olvida a todas
            self.assertFalse(relay.rate_limited("b"))
            self.assertEqual(list(relay._rate), ["b"])

    def test_una_red_no_ocupa_todos_los_sitios(self):
        self.start()
        slow = [self.open("2001:db8:1:%x::1" % i) for i in range(relay.MAX_PER_NETWORK)]
        self.wait(lambda: sum(self.srv._busy.values()) == len(slow))
        self.assertEqual(self.code(self.open("2001:db8:1:ffff::1")), 503)
        self.assertEqual(self.send(self.OTHER), 200)
        slow[0].close()  # al terminar una, su sitio queda libre
        self.wait(lambda: self.send("2001:db8:1:ffff::1") == 200)
        for s in slow[1:]:
            s.close()
        self.wait(lambda: not self.srv._busy)

    def test_tope_total(self):
        self.start(MAX_CONNECTIONS=3)
        idle = [socket.create_connection(("127.0.0.1", self.port), timeout=10) for _ in range(3)]
        for s in idle:
            self.addCleanup(s.close)
        self.wait(lambda: self.srv._slots._value == 0)
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        self.assertEqual(self.code(s), 503)
        for s in idle:
            s.close()
        self.wait(lambda: self.srv._slots._value == 3)
        self.assertEqual(self.send(self.OTHER), 200)

    def test_el_plazo_es_para_la_peticion_entera(self):
        """El de la stdlib empieza de nuevo con cada byte: a cuentagotas no acababa nunca."""
        self.start()
        with mock.patch.object(relay.RelayHandler, "timeout", 0.8):
            for name, first in (("cuerpo", None), ("cabeceras", b"POST /x HTTP/1.1\r\nX: ")):
                with self.subTest(name):
                    if first is None:
                        s = self.open(self.OTHER, length=1000)
                    else:
                        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
                        self.addCleanup(s.close)
                        s.sendall(first)
                    s.settimeout(0.1)
                    got, start = None, time.monotonic()
                    while got is None and time.monotonic() - start < 10:
                        try:
                            got = s.recv(4096)
                        except socket.timeout:
                            with contextlib.suppress(OSError):
                                s.sendall(b" ")
                        except ConnectionError:
                            got = b""
                    self.assertIsNotNone(got, "sigue abierta")
                    # Un lote que no llega entero no está mal: se pide que lo repita.
                    self.assertEqual(got.split()[1:2], [b"408"] if first is None else [])

    def test_un_lote_cortado_no_se_da_por_rechazado(self):
        self.start()
        s = self.open(self.OTHER, b'{"a": 1}', 100)
        s.shutdown(socket.SHUT_WR)
        self.assertEqual(self.code(s), 408)

    def test_altas_por_red(self):
        self.start(ENROLL_MAX=2)
        codes = [self.send("198.51.100.7", "alta-0000%d" % i) for i in (1, 2, 1, 3, 2, 4)]
        self.assertEqual(codes, [200, 200, 200, 429, 200, 429])  # repetir una no cuenta
        self.assertEqual(self.send(self.OTHER, "alta-00003"), 200)
        con = sink.db()
        n = con.execute("SELECT COUNT(*) FROM sink_identities WHERE install_id LIKE 'alta-0000_'"
                        ).fetchone()[0]
        con.close()
        self.assertEqual(n, 3)
        # Al día siguiente vuelve a haber sitio.
        real = time.monotonic
        with mock.patch.object(relay.time, "monotonic", lambda: real() + relay.ENROLL_WINDOW):
            self.assertFalse(relay.enroll_limited("198.51.100.7", "alta-00004"))

    def test_un_alta_no_puede_ser_enorme(self):
        """La lista de espera guarda la clave: con las de 1 MB ocupaba 500 MB."""
        self.start()
        self.assertEqual(self.send(self.OTHER, "alta-enorme", key="ssh-ed25519 " + "A" * 5000), 400)
        # Un lote sí puede: la app manda hasta 500 recuentos.
        body = b'{"a": "%s"}' % (b"a" * 60000)
        self.assertEqual(self.code(self.open(self.OTHER, body, len(body),
                                             "/api/telemetry-ingest")), 401)

    def test_el_registro_no_crece_sin_fin(self):
        """Cada petición de más dejaba una línea, y las de ruta desconocida, la ruta entera."""
        self.start(RATE_MAX=3)
        for _ in range(2):
            self.send(self.OTHER, path="/" + "A" * 50000)
        for _ in range(20):
            self.send(self.OTHER)
        self.assertLess(len(self.log.getvalue()), 400)
        self.assertEqual(self.log.getvalue().count(" 429 "), 1)
        self.assertEqual(self.log.getvalue().count(" 404 "), 2)
        before = self.log.getvalue()
        for i in range(3):  # quien corta a medias no deja la traza de un error
            s = self.open("198.51.100.%d" % i)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            s.close()
        self.wait(lambda: self.srv._slots._value == relay.MAX_CONNECTIONS)
        self.assertEqual(self.log.getvalue(), before)

    def test_cabe_en_los_archivos_que_da_macos(self):
        """256 por proceso: uno por petición, más los que hablan con el monitor."""
        self.assertLess(relay.MAX_CONNECTIONS + relay.MONITOR_AT_ONCE, 200)
        self.assertLess(8 * relay.MAX_PER_NETWORK, relay.MAX_CONNECTIONS)

    def test_una_rafaga_no_pierde_a_nadie(self):
        """Las que llegan mientras no puede aceptarlas esperan; la stdlib solo guarda 5."""
        srv = relay.RelayServer(("127.0.0.1", 0), relay.RelayHandler, "http://127.0.0.1:1")
        self.addCleanup(srv.server_close)
        burst = []
        for _ in range(60):
            s = socket.create_connection(srv.server_address, timeout=10)
            self.addCleanup(s.close)
            s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            burst.append(s)
        serve(srv)
        self.addCleanup(srv.shutdown)
        self.assertEqual({self.code(s) for s in burst}, {200})

    def test_el_monitor_las_recibe_por_turnos(self):
        """El monitor solo guarda 5 en espera: en una ráfaga cortaba la mitad."""
        self.start()
        now, most, free = [], [], threading.Event()

        def monitor(*args, **kw):
            now.append(1)
            most.append(len(now))
            free.wait(10)
            now.pop()
            return 200, b"{}"
        with mock.patch.object(relay._fwd, "relay_ingest", monitor):
            sent = [self.open("198.18.%d.1" % i, b"{}", 2) for i in range(12)]
            self.wait(lambda: len(now) == relay.MONITOR_AT_ONCE and len(self.srv._busy) == 12)
            free.set()
            self.assertEqual([self.code(s) for s in sent], [200] * 12)
            self.assertEqual(max(most), relay.MONITOR_AT_ONCE)
            # Si se queda colgado, quien espera recibe un error que la app reintenta.
            free.clear()
            stuck = [self.open("198.19.%d.1" % i, b"{}", 2)
                     for i in range(relay.MONITOR_AT_ONCE)]
            self.wait(lambda: len(now) == len(stuck))
            with mock.patch.object(relay.RelayHandler, "timeout", 0.2):
                self.assertEqual(self.code(self.open(self.OTHER, b"{}", 2)), 502)
            free.set()
            self.assertEqual([self.code(s) for s in stuck], [200] * len(stuck))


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
