"""Notas de release: el ejemplo Docker no publica HTTP en claro (W-03).

Ejecuta el mismo bloque Python que `release.yml` usa para generar el cuerpo
de la release y comprueba que el comando publicado enlaza a loopback y que
la URL de apertura es local. No requiere Docker ni red.
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def _script():
    text = RELEASE.read_text(encoding="utf-8")
    match = re.search(
        r"<<'PYEOF'[^\n]*\n(.*?)\n\s*PYEOF", text, re.S)
    if not match:
        raise AssertionError("no se encontró el bloque PYEOF en release.yml")
    return "\n".join(line[10:] if line.startswith(" " * 10) else line
                     for line in match.group(1).splitlines())


class ReleaseNotesTest(unittest.TestCase):
    def test_ejemplo_docker_solo_en_loopback(self):
        script = _script()
        out = subprocess.run(
            [sys.executable, "-", "v9.9.9", "ghcr.io/example/neverred"],
            input=script, text=True, capture_output=True, check=True,
            cwd=str(ROOT),
        ).stdout
        self.assertIn("-p 127.0.0.1:8000:8000", out)
        self.assertIn("http://127.0.0.1:8000", out)
        self.assertNotIn("-p 8000:8000", out)
        self.assertNotIn("http://servidor:8000", out)
        self.assertIn("Caddy", out)

    def test_ninguna_guia_publica_el_puerto_en_toda_la_red(self):
        """S-65: tras Caddy, un puerto abierto a la red se salta el HTTPS y, con
        NEVERRED_TRUST_PROXY=1, deja inventarse la IP de los límites."""
        guides = [ROOT / n for n in ("README.md", "compose.yaml", "Caddyfile")]
        guides += sorted((ROOT / "docs" / "ops").glob("*.md"))
        for path in guides:
            text = path.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r".*(?<!127\.0\.0\.1:)\b8000:8000.*", text), [], path.name)
        self.assertIn('- "127.0.0.1:8000:8000"', (ROOT / "compose.yaml").read_text(encoding="utf-8"))

    def test_imagen_y_enlace_de_la_version(self):
        """La imagen se publica sin la «v» del tag; con ella, `docker run` falla."""
        out = subprocess.run(
            [sys.executable, "-", "v9.9.9", "ghcr.io/example/neverred"],
            input=_script(), text=True, capture_output=True, check=True,
            cwd=str(ROOT),
        ).stdout
        self.assertIn("ghcr.io/example/neverred:9.9.9\n", out)
        self.assertIn("/blob/v9.9.9/CHANGELOG.md", out)  # W-08


class ChangelogTest(unittest.TestCase):
    """Cada versión publicada tiene su apartado, uno solo y en orden (W-07)."""

    # Las 22 que faltaban: en CI el checkout no trae las etiquetas.
    RECOVERED = ["1.7.5", "1.8.0", "1.8.1", "2.0.0", "2.0.1",
                 *("2.1.%d" % n for n in range(4)),
                 *("2.2.%d" % n for n in range(3)),
                 *("2.3.%d" % n for n in range(10))]

    def test_una_seccion_por_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        found = re.findall(r"^## v(\d+\.\d+\.\d+) — \S", text, re.M)
        numbers = [tuple(map(int, v.split("."))) for v in found]
        self.assertEqual(numbers, sorted(set(numbers), reverse=True))
        wanted = set(self.RECOVERED)
        try:
            wanted |= {t[1:] for t in subprocess.run(
                ["git", "tag", "-l", "v*"], cwd=str(ROOT), text=True,
                capture_output=True, check=True).stdout.split()}
        except (OSError, subprocess.CalledProcessError):
            pass  # sin git: basta la lista fija
        self.assertEqual(sorted(wanted - set(found)), [])


if __name__ == "__main__":
    unittest.main()
