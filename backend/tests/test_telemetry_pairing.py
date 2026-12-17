#!/usr/bin/env python3
"""Tests del emparejamiento asimétrico de telemetría, lado app (solo stdlib + ssh-keygen).

El monitor vive en la rama `telemetry-monitor`: aquí la app habla con
`fake_receiver.FakeReceiver`, que verifica la firma igual que él.

Uso desde la raíz del repo:
    python3 backend/tests/test_telemetry_pairing.py
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import urllib.error

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["NEVERRED_DB"] = _tmp.name
os.environ.pop("NEVERRED_TELEMETRY_TOKEN", None)
os.environ["NEVERRED_RATE_MAX"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
import telemetry  # noqa: E402
import telemetry_forward as fwd  # noqa: E402
import telemetry_common as common  # noqa: E402
from fake_receiver import FakeReceiver  # noqa: E402

HAVE_SSH = shutil.which("ssh-keygen") is not None


def call(port, path, payload):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path), method="POST",
        data=json.dumps(payload).encode(),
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


@unittest.skipUnless(HAVE_SSH, "sin ssh-keygen")
class KeypairCase(unittest.TestCase):
    def test_keypair(self):
        keydir = tempfile.mkdtemp(prefix="nr-keys-")
        self.addCleanup(shutil.rmtree, keydir, True)
        priv, pub = fwd.ensure_keypair(keydir)
        self.assertTrue(priv and pub, "no se pudo generar el par")
        st = os.stat(priv)
        self.assertEqual(oct(st.st_mode & 0o777), "0o600")
        self.assertIsNone(common.validate_pubkey(pub))
        priv2, pub2 = fwd.ensure_keypair(keydir)
        self.assertEqual((priv2, pub2), (priv, pub))  # idempotente


@unittest.skipUnless(HAVE_SSH, "sin ssh-keygen")
class ForwardPairingCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.rx = FakeReceiver()
        telemetry.TELEMETRY_SINK = cls.rx.url

    @classmethod
    def tearDownClass(cls):
        telemetry.TELEMETRY_SINK = ""
        cls.rx.close()

    def test_ida_completa(self):
        con = sqlite3.connect(_tmp.name)
        con.execute("INSERT INTO telemetry_consent (user_id, enabled) VALUES (1,1)"
                    " ON CONFLICT(user_id) DO UPDATE SET enabled=1")
        con.execute("INSERT INTO telemetry_events (ts, user_id, event, props)"
                    " VALUES (?,?,?,?)", (int(time.time()), 1, "vista_diario", "{}"))
        con.commit()
        con.close()
        # 1) sin aprobar: enrola en pendiente, no envía, no avanza watermark
        st = telemetry.forward_once(force=True)
        self.assertTrue(st["configured"])
        self.assertEqual(st["enroll"], "pending")
        self.assertFalse(st["sent"])
        # 2) el coordinador aprueba (viaja el install_id real de este equipo)
        iid = telemetry.get_install_id()
        self.assertIn(iid, self.rx.identities)
        self.rx.approve(iid)
        # 3) reintento: envía firmado, el receptor verifica la firma y avanza
        st = telemetry.forward_once(force=True)
        self.assertTrue(st["sent"])
        self.assertEqual(st["enroll"], "approved")
        self.assertIn(("vista_diario", 1), self.rx.rows(iid))


@unittest.skipUnless(HAVE_SSH, "sin ssh-keygen")
class EnrollRelayCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.init_db()
        cls.rx = FakeReceiver()
        os.environ["NEVERRED_SINK_LOCAL"] = cls.rx.url
        from http.server import ThreadingHTTPServer
        cls.app_srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.app_srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.app_srv.shutdown()
        cls.app_srv.server_close()
        cls.rx.close()
        os.environ.pop("NEVERRED_SINK_LOCAL", None)

    def test_enroll_por_relay(self):
        kd = tempfile.mkdtemp(prefix="nr-keys4-")
        self.addCleanup(shutil.rmtree, kd, True)
        _, pub = fwd.ensure_keypair(kd)
        st, body = call(self.app_srv.server_address[1], "/api/telemetry-enroll",
                        {"install_id": "r" * 32, "pubkey": pub})
        self.assertEqual((st, body.get("enroll")), (200, "pending"))
        self.assertEqual(self.rx.identities["r" * 32], [pub.strip(), "pending"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
