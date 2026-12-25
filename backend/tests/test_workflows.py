"""Flujos de GitHub, imagen de Docker y dependencias fijadas.

Un fallo aquí solo se ve al publicar, cuando ya hay etiqueta: la 2.18.0 se quedó
sin paquetes de Windows por tres pruebas que solo corrían en Windows ese día
(D-137). Se miran los ficheros como texto: la biblioteca estándar no lee YAML.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLOWS = ROOT / ".github" / "workflows"
REQUIREMENTS = ROOT / "packaging" / "windows" / "requirements.txt"


def _flow(name):
    return (FLOWS / name).read_text(encoding="utf-8")


def _jobs(text):
    """{nombre: texto} de cada trabajo del flujo."""
    parts = re.split(r"(?m)^  ([\w-]+):\n(?=    )", text.split("\njobs:\n", 1)[1])
    return dict(zip(parts[1::2], parts[2::2]))


def server_limit():
    """Conexiones a la vez del servidor: cada una es un hilo, que cuenta como proceso."""
    text = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
    return int(re.search(r"(?m)^    MAX_CONNECTIONS = (\d+)$", text).group(1))


def _code(text):
    """Sin líneas de comentario."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


class PinnedActionsTest(unittest.TestCase):
    USES = re.compile(r"(?m)^\s*(?:- )?uses: (\S+?)@(\S+)(.*)$")

    def test_por_commit_y_con_su_version_al_final(self):
        """Dependabot solo pone al día el comentario si acaba en la versión: con
        otra cosa detrás, diría una versión que ya no es (D-119)."""
        pins = {}
        for path in sorted(FLOWS.glob("*.yml")):
            for action, ref, rest in self.USES.findall(path.read_text(encoding="utf-8")):
                if action.startswith("./"):
                    continue
                with self.subTest(path.name, action=action):
                    self.assertRegex(ref, r"^[0-9a-f]{40}$")
                    self.assertRegex(rest, r"^ # v\d+\.\d+\.\d+$")
                pins.setdefault(action, set()).add((ref, rest))
        self.assertGreaterEqual(len(pins), 6)
        self.assertEqual({a: p for a, p in pins.items() if len(p) > 1}, {}, "dos versiones a la vez")


class ReleaseTest(unittest.TestCase):
    PACKAGES = ("linux", "macos", "windows")

    def test_un_mac_que_falta_no_para_lo_demas(self):
        """D-121: release.yml espera a todos los trabajos de ci.yml, así que sin
        runner de macOS tampoco salían Linux, Windows ni Docker."""
        self.assertIn("uses: ./.github/workflows/ci.yml", _flow("release.yml"))
        self.assertNotIn("runs-on: macos", _flow("ci.yml"))
        # Lo que se probaba ahí se sigue probando: en cada cambio y antes del .dmg.
        check = "sh packaging/macos/selftest.sh"
        self.assertIn(check, _flow("ci-macos.yml"))
        dmg = _flow("packaging-macos.yml")
        self.assertIn(check, dmg)
        self.assertLess(dmg.index(check), dmg.index("packaging/macos/build.sh"))

    def test_cada_paquete_se_puede_repetir_solo(self):
        for name in self.PACKAGES:
            with self.subTest(name):
                text = _flow("packaging-%s.yml" % name)
                self.assertRegex(text, r"(?m)^  workflow_dispatch:\n    inputs:\n      tag:\n")
                tag = "${{ github.event.inputs.tag || github.ref_name }}"
                self.assertIn("ref: " + tag, text)
                self.assertIn("TAG: " + tag, text)
                # A mano, GITHUB_REF_NAME es la rama desde la que se lanza.
                self.assertNotRegex(_code(text), r"GITHUB_REF_NAME|: \$\{\{ github\.ref_name \}\}")

    def test_autoprueba_de_windows_en_windows(self):
        """D-137: en Linux y macOS, el idioma sale de LANG; en Windows, del
        sistema. Lo que solo falla allí se tiene que ver antes de la etiqueta."""
        check = "packaging/windows/selftest.py"
        jobs = [body for body in _jobs(_flow("ci.yml")).values() if "runs-on: windows" in body]
        self.assertTrue(any(check in body for body in jobs))
        # Y el detalle, en el registro: el resumen del trabajo no se puede leer
        # con `gh run view --log`.
        for text in jobs + [_flow("packaging-windows.yml")]:
            line = next(x for x in text.splitlines() if check in x)
            self.assertNotRegex(line, r">(?!&)", line)


class DockerImageTest(unittest.TestCase):
    def test_dos_arquitecturas(self):
        """D-118: en un servidor ARM (Raspberry Pi, VPS) la imagen no arrancaba."""
        self.assertRegex(_flow("release.yml"), r"(?m)^          platforms: linux/amd64,linux/arm64$")
        # Cada una se construye y arranca en una máquina suya, no emulada.
        docker = _jobs(_flow("ci.yml"))["docker"]
        self.assertRegex(docker, r"runner: \[ubuntu-latest, ubuntu-24\.04-arm\]")
        self.assertIn("runs-on: ${{ matrix.runner }}", docker)

    def test_compose_sin_permisos_de_mas(self):
        """D-123: solo escribe en /data y /tmp, sin capacidades y con límites. Que
        así funcione lo prueba el CI, con Docker."""
        text = _code((ROOT / "compose.yaml").read_text(encoding="utf-8"))
        for line in ("    read_only: true\n", "    tmpfs:\n      - /tmp\n", "    cap_drop:\n      - ALL\n",
                     "    security_opt:\n      - no-new-privileges:true\n"):
            self.assertIn(line, text)
        self.assertRegex(text, r"(?m)^    mem_limit: \d+m$")
        self.assertGreater(int(re.search(r"pids_limit: (\d+)", text).group(1)), server_limit())
        self.assertIn("docker compose up", _jobs(_flow("ci.yml"))["docker"])

    def test_imagen_base_y_emulador_por_digest(self):
        base = re.search(r"(?m)^FROM (\S+)$", (ROOT / "Dockerfile").read_text(encoding="utf-8")).group(1)
        # Con el parche en el nombre, Dependabot avisa de cada versión de Python.
        self.assertRegex(base, r"^python:3\.12\.\d+-slim@sha256:[0-9a-f]{64}$")
        emulator = re.search(r"(?m)^          image: (\S+)$", _flow("release.yml")).group(1)
        self.assertRegex(emulator, r"^tonistiigi/binfmt:\S+@sha256:[0-9a-f]{64}$")


class PyInstallerTest(unittest.TestCase):
    """D-122: PyInstaller iba fijado, pero no lo que instala, y sin hashes."""

    def _pins(self):
        text = _code(REQUIREMENTS.read_text(encoding="utf-8")).replace("\\\n", " ")
        return [line.split() for line in text.splitlines() if line.strip()]

    def test_version_y_hash_de_cada_paquete(self):
        names = set()
        for name, *hashes in self._pins():
            with self.subTest(name):
                self.assertRegex(name, r"^[a-z0-9-]+==[0-9.]+$")
                self.assertTrue(hashes)
                for h in hashes:
                    self.assertRegex(h, r"^--hash=sha256:[0-9a-f]{64}$")
            names.add(name.split("==")[0])
        # Lo que pide PyInstaller en Windows; pip se niega a instalar uno sin hash.
        self.assertEqual(names, {"altgraph", "packaging", "pefile", "pyinstaller",
                                 "pyinstaller-hooks-contrib", "pywin32-ctypes", "setuptools"})

    def test_los_dos_flujos_instalan_lo_mismo(self):
        install = ("python -m pip install --quiet --require-hashes --only-binary :all: "
                   "-r packaging/windows/requirements.txt")
        for name in ("ci.yml", "packaging-windows.yml"):
            text = _flow(name)
            self.assertIn(install, text, name)
            self.assertEqual(len(re.findall("pip install", text)), 1, name)
        inno = {re.search(r"choco install innosetup --version (\S+)", _flow(n)).group(1)
                for n in ("ci.yml", "packaging-windows.yml")}
        self.assertEqual(len(inno), 1, inno)


class DependabotTest(unittest.TestCase):
    def test_avisa_de_todo_lo_fijado(self):
        """D-119 (DP-22): acciones, imagen base y PyInstaller, una vez al mes."""
        text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        found = {}
        for block in text.split("  - package-ecosystem: ")[1:]:
            name = block.split("\n", 1)[0].strip()
            found[name] = re.search(r"(?m)^    directory: (\S+)$", block).group(1)
            self.assertRegex(block, r"(?m)^      interval: monthly$", name)
            self.assertIn("    groups:\n", block, name)
        self.assertEqual(found, {"github-actions": "/", "docker": "/", "pip": "/packaging/windows"})
        self.assertTrue(REQUIREMENTS.is_file())


if __name__ == "__main__":
    unittest.main()
