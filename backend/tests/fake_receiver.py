"""Receptor de telemetría de prueba con el contrato del monitor.

El monitor vive en la rama `telemetry-monitor`. Para probar aquí el envío
de la app de punta a punta, este receptor en memoria responde como él a
`/api/telemetry-ingest` y `/api/telemetry-enroll`: valida con
`telemetry_common`, exige bearer o firma Ed25519 de una identidad aprobada
y guarda una cuenta por (instalación, día, hora, evento), que se reemplaza
al recibir de nuevo la misma hora.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import telemetry_common as _tc


def verify(pubkey, install_id, canonical, signature):
    """True si la firma Ed25519 verifica, como en el monitor (ssh-keygen -Y)."""
    tmpd = tempfile.mkdtemp(prefix="nr-fake-verify-")
    try:
        sig, allow = os.path.join(tmpd, "s.sig"), os.path.join(tmpd, "allow")
        with open(sig, "w", encoding="utf-8") as f:
            f.write(signature if signature.endswith("\n") else signature + "\n")
        with open(allow, "w", encoding="utf-8") as f:
            f.write("%s %s\n" % (install_id, pubkey.strip()))
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", allow, "-I", install_id,
                            "-n", _tc.SIGN_NAMESPACE, "-s", sig],
                           input=canonical, capture_output=True, timeout=20)
        return r.returncode == 0
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


class FakeReceiver:
    def __init__(self, token=""):
        self.token = token
        self.lock = threading.Lock()
        self.batches = {}     # (install_id, date, hour, event) -> count
        self.platforms = {}   # install_id -> platform
        self.stats = {}       # install_id -> client_stats
        self.identities = {}  # install_id -> [pubkey, status]
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw.decode("utf-8"))
                except ValueError:
                    body = None
                auth = self.headers.get("Authorization") or ""
                code, resp = owner.handle(self.path, body, auth)
                data = json.dumps(resp).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.srv.server_address[1]
        self.url = "http://127.0.0.1:%d" % self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def handle(self, path, body, auth):
        if not isinstance(body, dict):
            return 400, {"error": "Cuerpo inválido."}
        if path == "/api/telemetry-enroll":
            err = _tc.validate_enroll(body)
            if err:
                return 400, {"error": err}
            with self.lock:
                ident = self.identities.setdefault(
                    body["install_id"], [body["pubkey"].strip(), "pending"])
                return 200, {"enroll": ident[1]}
        if path != "/api/telemetry-ingest":
            return 404, {"error": "Ruta no encontrada."}
        err = _tc.validate_payload(body)
        signed = isinstance(body.get("signature"), str)
        if not signed and not (self.token and auth == "Bearer " + self.token):
            return 401, {"error": "No autorizado."}
        if err:
            return 400, {"error": err}
        if signed:
            ident = self.identities.get(body["install_id"])
            if ident is None or ident[1] != "approved":
                return 403, {"enroll": ident[1] if ident else "required"}
            canonical = _tc.canonical_envelope(
                body["install_id"], body.get("version"), body.get("platform"),
                body.get("client_stats", {}), body["aggregates"])
            if not verify(ident[0], body["install_id"], canonical, body["signature"]):
                return 403, {"error": "Firma inválida."}
        return 200, {"ok": True, "stored": self.store(body)}

    def store(self, body):
        with self.lock:
            iid = body["install_id"]
            for a in _tc.known_aggregates(body["aggregates"]):
                self.batches[(iid, a["date"], a.get("hour"), a["event"])] = a["count"]
            self.platforms[iid] = body.get("platform")
            self.stats[iid] = body.get("client_stats", {})
        # Como el monitor: lo que no está en el catálogo no se guarda.
        return len(_tc.known_aggregates(body["aggregates"]))

    def approve(self, install_id):
        with self.lock:
            self.identities[install_id][1] = "approved"

    def rows(self, install_id):
        """[(evento, cuenta)] de una instalación."""
        with self.lock:
            return [(k[3], v) for k, v in self.batches.items() if k[0] == install_id]
