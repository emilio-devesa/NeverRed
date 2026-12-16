"""HEALTHCHECK del contenedor (D-78): HTTP, otro puerto y TLS, sin Docker."""
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class HealthTest(unittest.TestCase):
    def _serve(self, body=b'{"ok": true}', cert=None):
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        srv = HTTPServer(("127.0.0.1", 0), H)
        if cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(*cert)
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return str(srv.server_address[1])

    def _check(self, **env):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("NEVERRED_") and k not in ("HOST", "PORT")}
        return subprocess.run([sys.executable, str(ROOT / "backend" / "healthcheck.py")],
                              env=dict(base, **env), capture_output=True).returncode

    def test_puerto_configurado(self):
        port = self._serve()
        self.assertEqual(self._check(HOST="0.0.0.0", PORT=port), 0)
        self.assertEqual(self._check(HOST="127.0.0.1", PORT=port), 0)
        self.assertEqual(self._check(PORT="1"), 1)
        self.assertEqual(self._check(PORT=self._serve(b"<h1>otro</h1>")), 1)

    @unittest.skipUnless(shutil.which("openssl"), "sin openssl")
    def test_tls_directo(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        cert, key = os.path.join(folder, "c"), os.path.join(folder, "k")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", key, "-out", cert, "-days", "2",
                        "-subj", "/CN=contabilidad.example"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port = self._serve(cert=(cert, key))
        self.assertEqual(self._check(PORT=port, NEVERRED_TLS_CERT=cert), 0)

    def test_la_imagen_lo_usa(self):
        self.assertIn('CMD ["python3", "backend/healthcheck.py"]',
                      (ROOT / "Dockerfile").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
