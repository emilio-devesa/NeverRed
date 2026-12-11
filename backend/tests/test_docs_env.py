"""Documentación de variables: todo NEVERRED_* de uso público está en README.

Evita que una variable nueva quede sin documentar (W-06). Las internas o de
operación (sink/relay, tuning, arranque) se listan explícitamente.
"""
import re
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
    "NEVERRED_RELAY_PREFIX",
    "NEVERRED_RELAY_RATE_KEYS",
    "NEVERRED_RELAY_RATE_MAX",
    "NEVERRED_RELAY_RATE_WINDOW",
    "NEVERRED_RESET_TTL",
    "NEVERRED_SINK_DB",
    "NEVERRED_SINK_LOCAL",
    "NEVERRED_SINK_TOKEN",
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


if __name__ == "__main__":
    unittest.main()
