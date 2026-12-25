"""Documentación de variables: todo NEVERRED_* de uso público está en README.

Evita que una variable nueva quede sin documentar (W-06). Las internas o de
operación (receptor de telemetría, tuning, arranque) se listan explícitamente.
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
VAR = re.compile(r"NEVERRED_[A-Z0-9_]+")

# Variables internas o documentadas en docs/ops: no se exigen en el README.
INTERNAL = {
    "NEVERRED_AUDIT_MAX",
    "NEVERRED_DEBUG",
    "NEVERRED_FAST_HASH",
    "NEVERRED_FORWARD_EVERY",
    "NEVERRED_LOG_FILE",       # sí está, pero es operación avanzada
    "NEVERRED_MAX_TABS",
    "NEVERRED_PING_MAX",
    "NEVERRED_RATE_MAX_KEYS",
    "NEVERRED_RESET_TTL",
    "NEVERRED_SMTP_",
    "NEVERRED_TELEMETRY_SINK",
    "NEVERRED_TELEMETRY_TOKEN",
    "NEVERRED_VERSION",
}


GROUP = re.compile(r"(NEVERRED_[A-Z0-9_]*_)([A-Z0-9_]+(?:/[A-Z0-9_]+)+)")


def _documented():
    """README con las formas abreviadas `NEVERRED_SMTP_HOST/PORT/...` expandidas."""
    names = set(VAR.findall(README))
    for prefix, suffixes in GROUP.findall(README):
        names.update(prefix + s for s in suffixes.split("/"))
    return names


def _backend_vars():
    found = set()
    for path in sorted((ROOT / "backend").glob("*.py")):
        found.update(VAR.findall(path.read_text(encoding="utf-8")))
    return found


class ReadmeVariablesTest(unittest.TestCase):
    def test_variables_publicas_documentadas(self):
        documented = _documented()
        missing = sorted(v for v in _backend_vars()
                         if v not in INTERNAL and v not in documented)
        self.assertFalse(missing, "variables sin documentar en README: %s" % missing)

    def test_variables_clave_explicitas(self):
        # Regresiones concretas de W-06 y de la clave de mercado compartida.
        for name in ("NEVERRED_SESSION_IDLE_DAYS",
                     "NEVERRED_SESSION_DAYS",
                     "NEVERRED_ALPHA_VANTAGE_KEY",
                     "NEVERRED_TRUST_PROXY",
                     "NEVERRED_DB"):
            self.assertIn(name, README, "falta %s en README" % name)

    def test_modo_archivo_exige_http(self):
        # ESM no funciona con file://: el README debe pedir HTTP y no prometer
        # que abrir index.html como archivo siga sirviendo.
        self.assertIn("módulos ES", README)
        self.assertIn("file://", README)
        self.assertIn("http://127.0.0.1:8000", README)
        self.assertNotIn("solo funciona si el servidor sigue arrancado", README)
        self.assertNotIn("no puede guardar en la base de datos", README)


class ArranqueDePruebasTest(unittest.TestCase):
    """W-20: el arranque de docs/ops/navegadores.md salía con un error."""

    def test_el_servidor_publico_arranca_con_esas_variables(self):
        text = (ROOT / "docs" / "ops" / "navegadores.md").read_text(encoding="utf-8")
        command = text.split("```sh\n", 1)[1].split("```", 1)[0]
        self.assertIn("backend/server.py", command)
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if not k.startswith("NEVERRED_")}
            env.update((k, v.replace("$D", tmp)) for k, v in re.findall(r"(NEVERRED_[A-Z_]+)=(\S+)", command))
            self.assertEqual(env.get("NEVERRED_VERIFY_EMAIL"), "1")
            run = subprocess.run([sys.executable, "-c", "import config; config.check_public_setup()"],
                                 cwd=str(ROOT / "backend"), env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        # El enlace conocido que propone: el hash de su token.
        self.assertIn("#verify=prueba", text)
        self.assertIn(hashlib.sha256(b"prueba").hexdigest(), text)


if __name__ == "__main__":
    unittest.main()
