"""Publicación: notas, CHANGELOG y las comprobaciones de packaging/release.py.

Notas de release: el ejemplo Docker no publica HTTP en claro (W-03).

Ejecuta el mismo bloque Python que `release.yml` usa para generar el cuerpo
de la release y comprueba que el comando publicado enlaza a loopback y que
la URL de apertura es local. No requiere Docker ni red.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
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


class ReleaseScriptTest(unittest.TestCase):
    """El guion tal y como lo llaman los flujos, sobre una copia de lo que lee."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for name in ("packaging/release.py", "backend/config.py"):
            (self.tmp / name).parent.mkdir()
            shutil.copy(str(ROOT / name), str(self.tmp / name))
        # La versión de la app, tal y como la lee un servidor.
        self.version = subprocess.run(
            [sys.executable, "-c", "import config; print(config.VERSION)"], cwd=str(ROOT / "backend"), text=True,
            capture_output=True, check=True, env={k: v for k, v in os.environ.items() if k != "NEVERRED_VERSION"}).stdout.strip()
        self.changelog("## v%s — Resumen\n- **Algo:** cambia.\n\n## v1.0.0 — Primera\nTodo.\n" % self.version)

    def changelog(self, text):
        (self.tmp / "CHANGELOG.md").write_text("# Historial\n\n" + text, encoding="utf-8")

    def run_script(self, *args, published=""):
        return subprocess.run([sys.executable, str(self.tmp / "packaging" / "release.py"), *args],
                              input=published, text=True, capture_output=True, encoding="utf-8")

    def test_etiqueta_correcta(self):
        done = self.run_script("check", "v" + self.version)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_etiqueta_equivocada(self):
        """D-148: los paquetes habrían salido con un número y la app con otro."""
        for tag in ("v9.9.9", self.version, "v%s-beta" % self.version, "vprueba", "v", ""):
            with self.subTest(tag):
                self.changelog("## %s — Resumen\nAlgo.\n" % tag)  # lo único mal es el número
                done = self.run_script("check", tag)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn(self.version, done.stderr)

    def test_sin_apartado_en_el_changelog(self):
        """D-148: las notas salían con una frase genérica y sin error."""
        tag = "v" + self.version
        for text in ("", "## v1.0.0 — Primera\nTodo.\n", "## %s — Resumen\n\n## v1.0.0 — Primera\nTodo.\n" % tag,
                     "## %s\nSin resumen.\n" % tag, "## %s0 — Otra\nTodo.\n" % tag, "### %s — Otra\nTodo.\n" % tag):
            with self.subTest(text):
                self.changelog(text)
                done = self.run_script("check", tag)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("CHANGELOG.md", done.stderr)

    def test_etiquetas_moviles_de_docker(self):
        """DP-36: corregir una versión antigua devolvía a ella a quien usa `latest`."""
        published = ["v2.9.1", "v2.22.0", "v2.22.1", "v2.23.0", "native-v9.0.0", "monitor-v8.0.0", "v3.0"]
        for tag, moves in (("v2.23.0", ["2.23", "latest"]), ("v2.23.1", ["2.23", "latest"]),
                           ("v3.0.0", ["3.0", "latest"]), ("v2.22.1", ["2.22"]), ("v2.22.0", []),
                           ("v2.9.10", ["2.9"]), ("v2.10.0", ["2.10"])):
            with self.subTest(tag):
                done = self.run_script("docker-tags", tag, published="\n".join(published + [tag]) + "\n")
                self.assertEqual((done.returncode, done.stdout.split()), (0, moves), done.stderr)

    def test_sin_la_lista_de_versiones_no_se_mueve_nada(self):
        """Si GitHub no contesta bien, cualquier versión parecería la más nueva."""
        for published in ("", "v2.22.0\n"):
            done = self.run_script("docker-tags", "v2.22.1", published=published)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertIn("v2.22.1", done.stderr)

    def test_uso(self):
        for args in ((), ("check",), ("otra", "v1.0.0")):
            self.assertNotEqual(self.run_script(*args).returncode, 0)


# Un registro de imágenes de mentira: {nombre: resumen} en un fichero.
DOCKER = """#!%s
import json, os, sys
path, args = os.environ["REGISTRY"], sys.argv[1:]
images = json.load(open(path))
if args[:3] == ["buildx", "imagetools", "inspect"] and args[4:] == ["--format", "{{.Manifest.Digest}}"]:
    print(images[args[3]])
elif args[:4] == ["buildx", "imagetools", "create", "--tag"] and len(args) == 6:
    images[args[4]] = images[args[5]] if not os.environ.get("BROKEN") else "otra"
    json.dump(images, open(path, "w"))
else:
    sys.exit("docker %%s" %% args)
""" % sys.executable
GH = "#!/bin/sh\n[ -n \"$PUBLISHED\" ] && echo \"$PUBLISHED\"\n"


@unittest.skipUnless(shutil.which("bash"), "sin bash")
class DockerLatestTest(unittest.TestCase):
    """El paso de docker-latest.yml, con `docker` y `gh` de mentira: si fallara, solo
    se vería al publicar una versión (DP-36)."""
    IMAGE = "ghcr.io/example/neverred:"

    def publish(self, tag, published, images, **env):
        flow = (RELEASE.parent / "docker-latest.yml").read_text(encoding="utf-8")
        step = textwrap.dedent(flow.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("docker", DOCKER), ("gh", GH)):
                Path(tmp, name).write_text(text, encoding="utf-8")
                os.chmod(os.path.join(tmp, name), 0o755)
            registry = Path(tmp, "registry.json")
            registry.write_text(json.dumps({self.IMAGE + k: v for k, v in images.items()}), encoding="utf-8")
            # Como lo lanza GitHub si no se indica otra cosa.
            done = subprocess.run(["bash", "-e", "-c", step], cwd=str(ROOT), text=True, capture_output=True, env=dict(
                os.environ, PATH=tmp + os.pathsep + os.environ["PATH"], REGISTRY=str(registry), RUNNER_TEMP=tmp,
                GITHUB_REPOSITORY="Example/NeverRed", TAG=tag, PUBLISHED="\n".join(published), **env))
            return done.returncode, {k[len(self.IMAGE):]: v for k, v in json.loads(registry.read_text()).items()}

    def test_la_mas_nueva(self):
        before = {"2.22.0": "a", "2.22": "a", "latest": "a", "2.23.0": "b"}
        self.assertEqual(self.publish("v2.23.0", ["v2.23.0", "v2.22.0"], before),
                         (0, dict(before, **{"2.23": "b", "latest": "b"})))

    def test_corregir_una_antigua_no_hace_retroceder(self):
        before = {"2.22.0": "a", "2.22": "a", "2.23.0": "b", "2.23": "b", "latest": "b", "2.22.1": "c", "2.21.9": "d"}
        published = ["v2.22.1", "v2.23.0", "v2.22.0", "v2.21.9", "v2.21.10"]
        self.assertEqual(self.publish("v2.22.1", published, before), (0, dict(before, **{"2.22": "c"})))
        self.assertEqual(self.publish("v2.21.9", published, before), (0, before))

    def test_si_algo_falla_se_ve_y_no_se_cambia_nada(self):
        before = {"2.22.0": "a", "2.22": "a", "latest": "a", "2.23.0": "b"}
        for name, published, images in (
                ("GitHub no contesta", [], before),
                ("la lista no trae esta versión", ["v2.22.0"], before),
                ("falta la imagen", ["v2.23.0", "v2.22.0"], {k: v for k, v in before.items() if k != "2.23.0"})):
            with self.subTest(name):
                code, after = self.publish("v2.23.0", published, images)
                self.assertNotEqual(code, 0)
                self.assertEqual(after, images)
        # Y si el registro no guarda lo que se le pide, el flujo lo dice.
        self.assertNotEqual(self.publish("v2.23.0", ["v2.23.0"], before, BROKEN="1")[0], 0)


if __name__ == "__main__":
    unittest.main()
