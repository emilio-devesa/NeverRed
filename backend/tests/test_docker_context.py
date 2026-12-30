"""Contexto de build Docker: allowlist y denylist de datos/secretos (AD-19).

No necesita Docker. Comprueba que:
- el Dockerfile no copia el árbol completo;
- `.dockerignore` excluye bases de datos, backups y secretos en cualquier
  subdirectorio (patrones `**/`);
- los archivos de runtime siguen incluidos.

La comprobación real con `docker build` y ficheros señuelo es manual
(ver `docs/ops/releases.md` y el informe de auditoría).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"

RUNTIME = [
    "backend/server.py",
    "backend/auth.py",
    "backend/config.py",
    "backend/schema.py",
    "backend/static.py",
    "backend/market.py",
    "backend/backup.py",
    "backend/secretbox.py",
    "backend/telemetry.py",
    "backend/telemetry_common.py",
    "backend/telemetry_forward.py",
    "index.html",
    "privacidad.html",
    "condiciones.html",
    "styles.css",
    "app.js",
    "sw.js",
    "manifest.webmanifest",
    "icon.svg",
    "LICENSE",
    "AVISOS.md",
    "lib/contabilidad.js",
    "lib/served.js",
    "js/main.mjs",
    "assets/avatars/default.svg",
]

SENSITIVE = [
    "neverred.db",
    "backend/neverred.db",
    "backend/neverred.db-wal",
    "backend/neverred.db-shm",
    "backend/neverred.db-journal",
    "backend/backups/2026-01-01.db",
    "market.key",
    "backend/market.key",
    "secret.key",
    "backend/secret.key",
    "backend/install.id",
    "telemetry.conf",
    "backend/telemetry.conf",
    "backend/telemetry-key",
    "backend/telemetry-key.pub",
    ".env",
    "backend/.env.local",
    "packaging/release-key",
    "REPORT.MD",
    "TELEMETRY-OPS.MD",
]


def _patterns():
    lines = DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines
            if line.strip() and not line.lstrip().startswith("#")]


def _glob_to_regex(pattern):
    """Semántica de Docker: `*` no cruza `/`; `**` sí."""
    p = pattern.strip().lstrip("./")
    if p.endswith("/"):
        p += "**"
    out = []
    i = 0
    while i < len(p):
        c = p[i]
        if c == "*":
            if i + 1 < len(p) and p[i + 1] == "*":
                i += 2
                if i < len(p) and p[i] == "/":
                    out.append("(?:.*/)?")
                    i += 1
                else:
                    out.append(".*")
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = p.find("]", i + 1)
            if j == -1:
                out.append(r"\[")
                i += 1
            else:
                cls = p[i + 1:j]
                if cls.startswith("!"):
                    cls = "^" + cls[1:]
                out.append("[" + cls + "]")
                i = j + 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("^" + "".join(out) + "$")


def _matches(path, pattern):
    return _glob_to_regex(pattern).match(path) is not None


def _is_sensitive(rel):
    name = Path(rel).name
    if name in {"market.key", "install.id", "telemetry.conf", "release-key"}:
        return True
    if name.startswith(("telemetry-key", ".env")):
        return True
    if name.endswith((".db", "-shm", "-wal", "-journal")):
        return True
    if name in {"REPORT.MD", "REPORT.DOCX"} or name.endswith("-OPS.MD"):
        return True
    return Path(rel).parent.name == "backups"


def _walk():
    skip = {".git", "dist", "node_modules", "__pycache__"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(part in skip for part in Path(rel).parts):
            continue
        yield rel


class DockerContextTest(unittest.TestCase):
    def test_dockerfile_no_copia_el_arbol(self):
        text = DOCKERFILE.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s*(COPY|ADD)\s+\.\s+\.\s*$")
        self.assertIn("COPY backend/*.py backend/", text)
        self.assertIn("COPY index.html", text)
        self.assertIn("COPY lib/ lib/", text)
        self.assertIn("COPY js/ js/", text)
        self.assertIn("COPY assets/ assets/", text)

    def test_patrones_obligatorios(self):
        patterns = set(_patterns())
        for required in ("**/*.db", "**/*.key", "**/market.key",
                         "**/install.id", "**/telemetry.conf",
                         "**/telemetry-key*", "**/.env*", "**/backups/"):
            self.assertIn(required, patterns)

    def test_secretos_siempre_excluidos(self):
        patterns = _patterns()
        for path in SENSITIVE:
            self.assertTrue(
                any(_matches(path, p) for p in patterns),
                "el contexto incluiría un archivo sensible: %s" % path,
            )

    def test_runtime_no_excluido(self):
        patterns = _patterns()
        for path in RUNTIME:
            self.assertFalse(
                any(_matches(path, p) for p in patterns),
                "el contexto excluiría un archivo necesario: %s" % path,
            )

    def test_monitor_fuera_de_la_imagen(self):
        # Desde 2.11.0 el monitor vive en la rama `telemetry-monitor`: el
        # `COPY backend/*.py` no debe volver a meterlo en la imagen.
        for name in ("telemetry_sink.py", "telemetry_relay.py"):
            self.assertFalse((ROOT / "backend" / name).exists(),
                             "la imagen incluiría el monitor: backend/%s" % name)

    def test_e2e_fuera_del_contexto(self):
        # El arnés e2e es solo de desarrollo (AD-21): no entra en la imagen.
        patterns = _patterns()
        for path in ("e2e/e2e.mjs", "e2e/README.md"):
            self.assertTrue(
                any(_matches(path, p) for p in patterns),
                "el contexto incluiría el arnés e2e: %s" % path,
            )

    def test_arbol_actual_sin_secretos_en_contexto(self):
        patterns = _patterns()
        for path in _walk():
            if _is_sensitive(path):
                self.assertTrue(
                    any(_matches(path, p) for p in patterns),
                    "archivo sensible no ignorado por .dockerignore: %s" % path,
                )


if __name__ == "__main__":
    unittest.main()
