#!/usr/bin/env python3
"""Tests del emparejamiento asimétrico de telemetría (solo stdlib + ssh-keygen).

Uso desde la raíz del repo:
    python3 backend/tests/test_telemetry_pairing.py
"""
import json
import os
import shutil
import sqlite3
import http.client
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error

_tmpdir = tempfile.mkdtemp()
_sink = tempfile.NamedTemporaryFile(suffix=".db", delete=False, dir=_tmpdir)
_sink.close()
os.environ["NEVERRED_SINK_DB"] = _sink.name
os.environ["NEVERRED_SINK_TOKEN"] = "tok-legado-test"
os.environ["NEVERRED_TELEMETRY_SINK"] = "http://127.0.0.1:8161"
os.environ.pop("NEVERRED_TELEMETRY_TOKEN", None)
os.environ["NEVERRED_RATE_MAX"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import telemetry_sink as sink  # noqa: E402
import telemetry_forward as fwd  # noqa: E402
import telemetry_common as common  # noqa: E402

HAVE_SSH = shutil.which("ssh-keygen") is not None


def tearDownModule():
    shutil.rmtree(_tmpdir, ignore_errors=True)


class CatalogoTest(unittest.TestCase):
    def test_ampliacion_213_solo_recuentos_con_version(self):
        for name in common.TELEMETRY_EVENTS_2_13:
            self.assertEqual(common.TELEMETRY_EVENTS[name], {}, name)
            self.assertEqual(common.TELEMETRY_SINCE[name], "2.13.0")
        self.assertEqual(len(set(common.TELEMETRY_EVENTS_2_13)), len(common.TELEMETRY_EVENTS_2_13))
        self.assertTrue(all(common.EVENT_NAME_RE.match(n) for n in common.TELEMETRY_EVENTS))
        # Los eventos de antes no cambian.
        self.assertEqual(common.TELEMETRY_EVENTS["asiento_creado"], {"n_lineas": int})
        self.assertNotIn("app_opened", common.TELEMETRY_SINCE)

    def test_ampliacion_2142_vista_presupuestos(self):
        self.assertEqual(common.TELEMETRY_EVENTS_2_14_2, ("vista_presupuestos",))
        self.assertEqual(common.TELEMETRY_EVENTS["vista_presupuestos"], {})
        self.assertEqual(common.TELEMETRY_SINCE["vista_presupuestos"], "2.14.2")
        self.assertIsNone(common.validate_telemetry([{"event": "vista_presupuestos"}]))
        self.assertEqual(common.known_aggregates([{"event": "vista_presupuestos"}]),
                         [{"event": "vista_presupuestos"}])
        # Las vistas de antes siguen igual y sin versión mínima.
        for name in ("vista_inicio", "vista_diario", "vista_mayor", "vista_cuentas",
                     "vista_informes", "vista_herramientas"):
            self.assertEqual(common.TELEMETRY_EVENTS[name], {}, name)
            self.assertNotIn(name, common.TELEMETRY_SINCE)
        self.assertNotIn("vista_contabilidad", common.TELEMETRY_EVENTS)

    def test_ampliacion_215_idioma(self):
        self.assertEqual(len(common.TELEMETRY_EVENTS_2_15), 10)
        for name in common.TELEMETRY_EVENTS_2_15:
            self.assertTrue(name.startswith("idioma_"), name)
            self.assertEqual(common.TELEMETRY_EVENTS[name], {}, name)
            self.assertEqual(common.TELEMETRY_SINCE[name], "2.15.0")
            self.assertTrue(common.EVENT_NAME_RE.match(name))
        self.assertIsNone(common.validate_telemetry([{"event": "idioma_ja"}]))
        self.assertIsNotNone(common.validate_telemetry([{"event": "idioma_xx"}]))
        # El país no es un evento: viaja del relay al monitor en una cabecera.
        self.assertFalse(any(n.startswith(("pais", "country")) for n in common.TELEMETRY_EVENTS))
        for good in ("ES", "US", "ZZ"):
            self.assertTrue(common.COUNTRY_RE.match(good))
        for bad in ("es", "ESP", "E", "E1", "ES\n", ""):
            self.assertIsNone(common.COUNTRY_RE.match(bad), bad)

    def test_known_aggregates(self):
        aggs = [{"event": "app_opened"}, {"event": "evento_futuro"}]
        self.assertEqual(common.known_aggregates(aggs), [{"event": "app_opened"}])


def call(port, path, payload=None, raw=None):
    data = raw if raw is not None else (
        json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        method="POST" if data is not None else "GET", data=data,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode() or "{}")
        except Exception:
            body = {}
        return e.code, body


def signed_body(iid, priv, aggs, stats=None):
    stats = stats if stats is not None else {"total_sends": 1, "total_fails": 0}
    canon = common.canonical_envelope(iid, "t", "macOS", stats, aggs)
    sig = fwd.sign_envelope(priv, canon)
    return {"install_id": iid, "version": "t", "platform": "macOS",
            "client_stats": stats, "aggregates": aggs, "signature": sig}


def identity(port, iid, action):
    """Aprobar/vetar como el CLI documentado: 1) token CSRF de
    /api/sink-summary, 2) POST /api/sink-identity con él."""
    st, summ = call(port, "/api/sink-summary")
    assert st == 200 and summ.get("csrf"), "no se pudo obtener token CSRF: %s" % summ
    return call(port, "/api/sink-identity",
                {"install_id": iid, "action": action, "csrf": summ["csrf"]})


@unittest.skipUnless(HAVE_SSH, "sin ssh-keygen")
class PairingCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sink.init_db()
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        time.sleep(0.3)
        cls.keydir = tempfile.mkdtemp(prefix="nr-keys-", dir=_tmpdir)
        cls.priv, cls.pub = fwd.ensure_keypair(cls.keydir)
        assert cls.priv and cls.pub, "no se pudo generar el par"
        cls.iid = "p" * 32

    def agg(self, event="vista_diario", date="2026-09-29", count=2):
        # Con hora: el firmante canónico debe coincidir con lo que el sink
        # valida (build_batch siempre incluye hora).
        return [{"event": event, "date": date, "hour": "12", "count": count}]

    def test_01_keypair(self):
        st = os.stat(self.priv)
        self.assertEqual(oct(st.st_mode & 0o777), "0o600")
        self.assertIsNone(common.validate_pubkey(self.pub))
        priv2, pub2 = fwd.ensure_keypair(self.keydir)
        self.assertEqual((priv2, pub2), (self.priv, self.pub))  # idempotente

    def test_02_enroll_pending(self):
        st, body = call(self.port, "/api/telemetry-enroll",
                         {"install_id": self.iid, "pubkey": self.pub})
        self.assertEqual((st, body.get("enroll")), (200, "pending"))

    def test_03_ingest_pending_no_almacena(self):
        st, body = call(self.port, "/api/telemetry-ingest",
                         signed_body(self.iid, self.priv, self.agg()))
        self.assertEqual((st, body.get("enroll")), (403, "pending"))
        con = sqlite3.connect(_sink.name)
        n = con.execute("SELECT COUNT(*) FROM sink_batches WHERE install_id = ?",
                        (self.iid,)).fetchone()[0]
        con.close()
        self.assertEqual(n, 0)

    def test_04_approve_e_ingest(self):
        st, body = identity(self.port, self.iid, "approve")
        self.assertEqual((st, body.get("enroll")), (200, "approved"))
        st, body = call(self.port, "/api/telemetry-ingest",
                         signed_body(self.iid, self.priv, self.agg()))
        self.assertEqual(st, 200)
        self.assertEqual(body.get("stored"), 1)

    def test_04b_evento_de_una_app_mas_nueva_no_rechaza_el_lote(self):
        # Una app más nueva puede enviar eventos que este monitor no conoce:
        # el lote (firmado entero) se acepta y solo se guardan los conocidos.
        aggs = self.agg(date="2026-09-30") + [
            {"event": "evento_futuro_2099", "date": "2026-09-30", "hour": "12", "count": 4}]
        st, body = call(self.port, "/api/telemetry-ingest",
                         signed_body(self.iid, self.priv, aggs))
        self.assertEqual((st, body.get("stored")), (200, 1))
        con = sqlite3.connect(_sink.name)
        n = con.execute("SELECT COUNT(*) FROM sink_batches WHERE event = 'evento_futuro_2099'"
                        ).fetchone()[0]
        con.close()
        self.assertEqual(n, 0)
        # Un nombre mal formado sigue rechazando el lote entero.
        for bad in ("Evento-raro!", "a" * 49, "", ["app_opened"], None):
            aggs = self.agg() + [{"event": bad, "date": "2026-09-30", "hour": "12", "count": 1}]
            st, _ = call(self.port, "/api/telemetry-ingest",
                         signed_body(self.iid, self.priv, aggs))
            self.assertEqual(st, 400, bad)

    def test_04c_vista_presupuestos_se_guarda(self):
        aggs = [{"event": "vista_presupuestos", "date": "2026-12-23", "hour": "10", "count": 2}]
        st, body = call(self.port, "/api/telemetry-ingest", signed_body(self.iid, self.priv, aggs))
        self.assertEqual((st, body.get("stored")), (200, 1))
        con = sqlite3.connect(_sink.name)
        n = con.execute("SELECT SUM(count) FROM sink_batches WHERE event = 'vista_presupuestos'"
                        ).fetchone()[0]
        con.close()
        self.assertEqual(n, 2)

    def test_05_tamper_falla(self):
        aggs = self.agg(count=2)
        payload = signed_body(self.iid, self.priv, aggs)
        payload["aggregates"][0]["count"] = 999  # manipulado tras firmar
        st, body = call(self.port, "/api/telemetry-ingest", payload)
        self.assertEqual(st, 403)
        self.assertIn("Firma", body.get("error", ""))

    def test_06_desconocido_requiere_enroll(self):
        other = tempfile.mkdtemp(prefix="nr-keys2-", dir=_tmpdir)
        priv2, _ = fwd.ensure_keypair(other)
        st, body = call(self.port, "/api/telemetry-ingest",
                         signed_body("q" * 32, priv2, self.agg()))
        self.assertEqual((st, body.get("enroll")), (403, "required"))

    def test_07_cambio_pubkey_requiere_reaprobar(self):
        other = tempfile.mkdtemp(prefix="nr-keys3-", dir=_tmpdir)
        _, pub3 = fwd.ensure_keypair(other)
        st, body = call(self.port, "/api/telemetry-enroll",
                         {"install_id": self.iid, "pubkey": pub3})
        self.assertEqual(body.get("enroll"), "pending")

    def test_08_reject_bloquea(self):
        st, body = identity(self.port, self.iid, "reject")
        self.assertEqual(body.get("enroll"), "rejected")
        st, body = call(self.port, "/api/telemetry-ingest",
                         signed_body(self.iid, self.priv, self.agg()))
        self.assertEqual((st, body.get("enroll")), (403, "rejected"))

    def test_09_legado_sigue_valiendo(self):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/telemetry-ingest" % self.port,
            data=json.dumps({"install_id": "legado11", "version": "t",
                             "aggregates": self.agg()}).encode(), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer tok-legado-test"})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)


@unittest.skipUnless(HAVE_SSH, "sin ssh-keygen")
class DashboardCSRFCase(unittest.TestCase):
    """Defensas del panel local: token CSRF, Origin/Referer y Host."""
    @classmethod
    def setUpClass(cls):
        sink.init_db()
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), sink.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        time.sleep(0.3)

    def _post(self, path, body, headers=None):
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (self.port, path), method="POST",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers)

    def test_01_resumen_da_token(self):
        st, summ = call(self.port, "/api/sink-summary")
        self.assertEqual(st, 200)
        self.assertTrue(summ.get("csrf"))

    def test_01b_token_sin_el_resumen(self):
        # El resumen lleva todos los lotes: para pedir solo el token hay otra ruta (D-154).
        st, body = call(self.port, "/api/sink-csrf")
        self.assertEqual((st, list(body)), (200, ["csrf"]))
        st, _ = self._post("/api/sink-identity", {"install_id": "z" * 32, "action": "approve",
                                                  "csrf": body["csrf"]})
        self.assertEqual(st, 404)  # instalación desconocida: el token vale
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/sink-csrf", headers={"Host": "pagina-del-atacante.example"})
        r = conn.getresponse()
        self.assertEqual((r.status, b"csrf" in r.read()), (403, False))
        conn.close()

    def test_02_token_valido_aprueba_y_identities(self):
        kd = tempfile.mkdtemp(prefix="nr-csrf-", dir=_tmpdir)
        _, pub = fwd.ensure_keypair(kd)
        iid = "c" * 32
        st, _ = call(self.port, "/api/telemetry-enroll",
                     {"install_id": iid, "pubkey": pub})
        self.assertEqual(st, 200)
        st, body = identity(self.port, iid, "approve")
        self.assertEqual((st, body.get("enroll")), (200, "approved"))
        # y con la misma página (domacen token distinto) se puede expulsar:
        st, body = identity(self.port, iid, "revoke")
        self.assertEqual((st, body.get("enroll")), (200, "rejected"))

    def test_03_sin_token_rechazado(self):
        st, _ = self._post("/api/sink-identity",
                           {"install_id": "z" * 32, "action": "approve"})
        self.assertEqual(st, 403)

    def test_04_token_falso_rechazado(self):
        st, body = self._post("/api/sink-identity",
                              {"install_id": "z" * 32, "action": "approve",
                               "csrf": "no-es-mi-token"})
        self.assertEqual(st, 403)

    def test_05_origin_ajeno_rechazado(self):
        st, _ = self._post("/api/sink-identity",
                           {"install_id": "z" * 32, "action": "approve"},
                           headers={"Origin": "http://evil.example",
                                    "Referer": "http://evil.example/"})
        self.assertEqual(st, 403)

    def test_06_rebinding_host_rechazado(self):
        # El DNS-rebinding pide por el dominio del atacante (Host ajeno):
        # ni el GET del dashboard ni el POST de acciones han de salir.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/", headers={"Host": "pagina-del-atacante.example"})
        r = conn.getresponse(); r.read()
        self.assertEqual(r.status, 403)
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", "/api/sink-identity",
                     body=json.dumps({"install_id": "z" * 32,
                                      "action": "approve"}).encode(),
                     headers={"Host": "pagina-del-atacante.example",
                              "Content-Type": "application/json"})
        r = conn.getresponse(); j = json.loads(r.read().decode())
        self.assertEqual(r.status, 403)
        conn.close()
        self.assertIn("cruzada", j.get("error", ""))

    def test_07_host_loopback_aceptado(self):
        # Una identidad pendiente hace que el panel dibuje formularios.
        kd = tempfile.mkdtemp(prefix="nr-csrf2-", dir=_tmpdir)
        _, pub = fwd.ensure_keypair(kd)
        iid = "d" * 32
        st, _ = call(self.port, "/api/telemetry-enroll",
                     {"install_id": iid, "pubkey": pub})
        self.assertEqual(st, 200)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/", headers={"Host": "127.0.0.1:%d" % self.port})
        r = conn.getresponse(); texto = r.read().decode()
        self.assertEqual(r.status, 200)
        conn.close()
        self.assertIn("name=csrf", texto)   # los formularios llevan token
        self.assertEqual(r.headers.get("Referrer-Policy"), "no-referrer")
        self.assertIn("camera=()", r.headers.get("Permissions-Policy", ""))

    def test_08_origen_localhost_ok(self):
        # Formulario legítimo del panel: Origin del propio sink con puerto.
        st, summ = call(self.port, "/api/sink-summary")
        st, _ = self._post("/api/sink-identity",
                           {"install_id": "z" * 32, "action": "approve",
                            "csrf": summ["csrf"]},
                           headers={"Origin": "http://127.0.0.1:%d" % self.port})
        self.assertNotIn(st, (403,))  # 404 = instalación desconocida (token OK)
        self.assertEqual(st, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
