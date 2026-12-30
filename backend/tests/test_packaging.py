"""Los empaquetados copian todos los módulos backend que importa el servidor.

Regresión de la 2.9.0: `money.py` e `integrity.py` pasaron a ser imports de
`server.py` (vía `auth.py` y el propio servidor) pero no se añadieron a las
listas de macOS, Linux y Windows. El paquete se construía sin error y fallaba
al arrancar con `ModuleNotFoundError`, algo que ninguna suite cubría porque
los workflows validan el repo, no el paquete.

La prueba copia exactamente los módulos declarados por cada script a un
directorio temporal e importa `server`, de modo que cualquier import nuevo
que se olvide en una lista hace fallar el test.
"""
import hashlib
import http.server
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
LICENSES = ("LICENSE", "AVISOS.md")
SH_SCRIPTS = {
    "linux": ROOT / "packaging" / "linux" / "build.sh",
    "macos": ROOT / "packaging" / "macos" / "build.sh",
}
PS1 = ROOT / "packaging" / "windows" / "build.ps1"


def _sh_modules(path):
    text = path.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"backend/([A-Za-z0-9_]+\.py)", text)))


def _ps1_modules(path):
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^\s*\$BackMods\s*=\s*(.+)$", text, re.M)
    if not match:
        raise AssertionError("no se encontró $BackMods en build.ps1")
    return sorted(set(re.findall(r'"([A-Za-z0-9_]+\.py)"', match.group(1))))


class PackagingModulesTest(unittest.TestCase):
    def _assert_imports(self, name, modules):
        self.assertIn("server.py", modules, "%s no copia server.py" % name)
        missing = [m for m in modules if not (BACKEND / m).is_file()]
        self.assertEqual([], missing, "%s: módulos inexistentes" % name)
        with tempfile.TemporaryDirectory() as tmp:
            for module in modules:
                shutil.copyfile(BACKEND / module, Path(tmp) / module)
            # Sin NEVERRED_*: el import no debe tocar la configuración del entorno.
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith("NEVERRED_")}
            proc = subprocess.run(
                [sys.executable, "-c", "import server"], cwd=tmp, env=env,
                text=True, capture_output=True)
            self.assertEqual(
                0, proc.returncode,
                "%s no arranca; falta un módulo en la lista: %s"
                % (name, (proc.stderr or "").strip()))

    def test_empaquetados_copian_los_imports_del_servidor(self):
        for name, path in SH_SCRIPTS.items():
            with self.subTest(paquete=name):
                self._assert_imports(name, _sh_modules(path))
        with self.subTest(paquete="windows"):
            self._assert_imports("windows", _ps1_modules(PS1))

    def test_llevan_los_textos_de_las_ventanas(self):
        """U-51: sin i18n/ junto a los lanzadores, los avisos salen vacíos. El de
        Windows lo mira packaging/windows/selftest.py."""
        for name, path in SH_SCRIPTS.items():
            self.assertRegex(path.read_text(encoding="utf-8"),
                             r'(?m)^cp -R packaging/i18n "\$(APP/Contents/MacOS|DIR)/i18n"$', name)


    def test_variables_pegadas_a_un_caracter_no_ascii(self):
        """El sh de macOS mete en el nombre el primer byte de lo que sigue: con
        «$VERSION…» el guion se para, porque esa variable no existe."""
        scripts = [p for p in (ROOT / "packaging").rglob("*") if p.suffix == ".sh" or p.name == "AppRun"]
        self.assertGreater(len(scripts), 5)
        for path in scripts:
            self.assertEqual(re.findall(r"\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f].*",
                                        path.read_text(encoding="utf-8")), [], path.name)


class LicenciaTest(unittest.TestCase):
    """W-23 y W-29: la licencia y los avisos de lo que es de otros van en cada paquete."""

    def test_es_el_texto_oficial(self):
        # https://www.gnu.org/licenses/gpl-3.0.txt: no se puede cambiar ni una coma.
        self.assertEqual(hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest(),
                         "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986")

    def test_van_en_todos_los_paquetes(self):
        for name, path in SH_SCRIPTS.items():
            self.assertRegex(path.read_text(encoding="utf-8"),
                             r'(?m)^cp LICENSE AVISOS\.md "\$(RES|DIR/app)/"$', name)
        self.assertIn("\nCOPY LICENSE AVISOS.md ./\n", (ROOT / "Dockerfile").read_text(encoding="utf-8"))
        windows = PS1.read_text(encoding="utf-8")
        for name in LICENSES:
            self.assertIn('"%s"' % name, re.search(r"\$AppFiles = @\((.+)\)", windows).group(1))
        # Los .exe llevan Python dentro, y su licencia pide que la acompañe.
        self.assertIn('"LICENSE-Python.txt"', windows)

    def test_los_avisos_nombran_lo_que_es_de_otros(self):
        notices = (ROOT / "AVISOS.md").read_text(encoding="utf-8")
        sun = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2'
        pages = [p.name for p in ROOT.glob("*.html") if sun in p.read_text(encoding="utf-8")]
        self.assertEqual(sorted(pages), ["condiciones.html", "index.html", "privacidad.html"])
        for name in pages + ["js/ui/qr.mjs", "packaging/windows/cacert.pem"]:
            self.assertTrue((ROOT / name).is_file(), name)
            self.assertIn("`%s`" % name, notices)


class BuildSinkTest(unittest.TestCase):
    """S-21: compilar sin variables no lleva destino; la versión oficial, sí."""

    def test_sin_direccion_por_defecto(self):
        for path in list(SH_SCRIPTS.values()) + [PS1]:
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.search("sink", line, re.I):
                    self.assertNotRegex(line, r"https?://", path.name)

    def test_valor_efectivo_en_los_scripts_de_shell(self):
        for name, path in SH_SCRIPTS.items():
            line = re.search(r"^NEVERRED_BUILD_SINK=.*$",
                             path.read_text(encoding="utf-8"), re.M).group(0)
            for value in (None, "", "https://receptor.invalid"):
                env = {k: v for k, v in os.environ.items()
                       if not k.startswith("NEVERRED_")}
                if value is not None:
                    env["NEVERRED_BUILD_SINK"] = value
                out = subprocess.run(
                    ["sh", "-euc", line + '\nprintf %s "$NEVERRED_BUILD_SINK"'],
                    env=env, text=True, capture_output=True, check=True).stdout
                self.assertEqual(out, value or "", name)

    def test_windows_conserva_las_tildes_al_ponerlo(self):
        """D-138: si no se le dice, Windows PowerShell no lee en UTF-8 y convierte cada
        tilde en dos caracteres. El paquete de verdad lo mira e2e_update.py."""
        read = re.findall(r"= Get-Content \$p .*", PS1.read_text(encoding="utf-8"))
        self.assertEqual(len(read), 1)
        self.assertIn("-Encoding UTF8", read[0])

    def test_los_workflows_pasan_el_destino(self):
        for name in ("linux", "macos", "windows"):
            text = (ROOT / ".github" / "workflows" / ("packaging-%s.yml" % name)
                    ).read_text(encoding="utf-8")
            self.assertIn("NEVERRED_BUILD_SINK: ${{ secrets.NEVERRED_BUILD_SINK }}", text)


class MacSelftestTest(unittest.TestCase):
    """D-121: packaging/macos/selftest.sh avisa cuando algo falla. Con `osascript`
    e `iconutil` simulados: la ventana de verdad solo se abre en el CI."""

    def _run(self, dialog="later", alpha="0 1", icns=0):
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("osascript", """case "$*" in
  *dock.js*) echo "%s" ;; *icon.js*) mkdir "$5" 2>/dev/null; : ;; *) echo "%s" ;;
esac""" % (dialog, alpha)), ("iconutil", "exit %d" % icns)):
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("#!/bin/sh\n%s\n" % body)
                os.chmod(path, 0o755)
            return subprocess.run(
                ["sh", str(ROOT / "packaging" / "macos" / "selftest.sh")], text=True,
                env=dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]),
                capture_output=True)

    def test_falla_si_algo_no_va(self):
        self.assertEqual(self._run().returncode, 0)
        for case in ({"dialog": ""}, {"dialog": "install"}, {"alpha": "1 1"}, {"alpha": ""}, {"icns": 1}):
            with self.subTest(**case):
                self.assertNotEqual(self._run(**case).returncode, 0)


class AppImageBuildTest(unittest.TestCase):
    """D-122: appimagetool iba fijado por hash, pero él bajaba el runtime (lo
    primero que se ejecuta al abrir el AppImage) de una dirección que cambia.

    El build.sh real sobre una copia del código, con `curl` simulado: ni red ni
    herramientas de verdad.
    """

    TOOL = '#!/bin/sh\necho "$@" > "$PWD/ordenes"\nfor f in "$@"; do :; done\necho imagen > "$f"\n'
    RUNTIME = "runtime de prueba\n"

    def setUp(self):
        if not shutil.which("sha256sum"):
            self.skipTest("sin sha256sum")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = self.tmp / "codigo"
        skip = shutil.ignore_patterns(".git", "dist", "tests", "backups", "__pycache__", "*.db*",
                                      "*.key", "appimagetool*", "appimage-runtime*")
        self.src.mkdir()
        for name in ("backend", "packaging", "js", "lib", "assets"):
            shutil.copytree(ROOT / name, self.src / name, ignore=skip)
        for path in ROOT.iterdir():
            if path.suffix in (".html", ".css", ".js", ".svg", ".webmanifest") or path.name in LICENSES:
                shutil.copy(path, self.src)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.tmp / "tool").write_text(self.TOOL, encoding="utf-8")
        (self.tmp / "runtime").write_text(self.RUNTIME, encoding="utf-8")
        curl = self.bin / "curl"
        curl.write_text("""#!/bin/sh
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; http*) url="$1" ;; esac
  shift
done
echo "$url" >> '%(t)s/descargas'
case "$url" in */appimagetool-*) cp '%(t)s/tool' "$out" ;; *) cp '%(t)s/runtime' "$out" ;; esac
""" % {"t": self.tmp}, encoding="utf-8")
        curl.chmod(0o755)

    def _build(self):
        sums = {name: hashlib.sha256(text.encode("utf-8")).hexdigest()
                for name, text in (("TOOL", self.TOOL), ("RUNTIME", self.RUNTIME))}
        env = dict(os.environ, PATH="%s%s%s" % (self.bin, os.pathsep, os.environ["PATH"]),
                   APPIMAGETOOL_SHA256=sums["TOOL"], APPIMAGE_RUNTIME_SHA256=sums["RUNTIME"])
        env.pop("APPIMAGETOOL", None)
        return subprocess.run(["sh", "packaging/linux/build.sh", "9.9.9"], cwd=str(self.src),
                              env=env, text=True, capture_output=True)

    def _downloads(self):
        path = self.tmp / "descargas"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def test_lleva_el_runtime_fijado(self):
        out = self._build()
        self.assertEqual(out.returncode, 0, out.stderr)
        order = (self.src / "ordenes").read_text(encoding="utf-8").split()
        self.assertEqual(order[0], "--runtime-file")
        self.assertEqual((self.src / order[1]).read_text(encoding="utf-8"), self.RUNTIME)
        self.assertTrue((self.src / "dist" / "NeverRed-9.9.9-x86_64.AppImage").is_file())
        for name in LICENSES:
            self.assertTrue((self.src / "dist/linux/NeverRed.AppDir/app" / name).is_file(), name)
        self.assertEqual(len(self._downloads()), 2)
        for url in self._downloads():
            self.assertNotIn("continuous", url)
        # Lo ya bajado se vuelve a usar, pero solo si es lo que tiene que ser.
        self.assertEqual(self._build().returncode, 0)
        self.assertEqual(len(self._downloads()), 2)
        (self.src / order[1]).write_text("otra versión", encoding="utf-8")
        self.assertEqual(self._build().returncode, 0)
        self.assertEqual(len(self._downloads()), 3)

    def test_si_no_es_el_esperado_no_se_construye(self):
        for name in ("tool", "runtime"):
            with self.subTest(name):
                self.setUp()
                (self.tmp / name).write_text("manipulado\n", encoding="utf-8")
                self.assertNotEqual(self._build().returncode, 0)
                self.assertEqual(list((self.src / "dist").glob("*.AppImage")), [])
                left = [p.name for p in self.src.iterdir() if p.name.startswith("appimage")]
                self.assertNotIn("appimage-runtime" if name == "runtime" else "appimagetool", left)
                self.assertFalse([n for n in left if n.endswith(".tmp")], left)


class LinuxUpdateTest(unittest.TestCase):
    """D-68: tras actualizar, el icono de siempre abre la versión nueva.

    Se ejecuta el check-update.sh real con `curl`, `ssh-keygen` y `sleep`
    simulados: ni red ni firmas auténticas.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.app, self.data, self.bin, self.home = (
            os.path.join(self.tmp, n) for n in ("app", "datos", "bin", "mis apps"))
        for d in (self.app, self.data, self.bin, self.home):
            os.mkdir(d)
        for src in ("linux/check-update.sh", "update-common.sh"):
            shutil.copy(ROOT / "packaging" / src, self.app)
        shutil.copytree(ROOT / "packaging" / "i18n", os.path.join(self.app, "i18n"))
        self._write(os.path.join(self.app, "VERSION"), "2.9.2\n")
        self._write(os.path.join(self.app, "update-dialog.py"), 'print("install")\n')
        self.image = os.path.join(self.home, "NeverRed.AppImage")
        self._write(self.image, "#!/bin/sh\necho antigua\n", 0o755)
        self._release("2.10.0")
        self._write(os.path.join(self.bin, "ssh-keygen"), "#!/bin/sh\nexit 0\n", 0o755)
        # La espera de 4 s tras abrir la nueva dura aquí hasta que se ha abierto o
        # ha muerto: con un tiempo fijo, un equipo lento la daba por viva (D-127).
        self._write(os.path.join(self.bin, "sleep"), """#!/bin/sh
[ "$1" = 4 ] || exec /bin/sleep 0.2
n=0
while [ $n -lt 400 ] && [ ! -e '%(t)s/abiertas' ]; do
  [ -s '%(t)s/pid' ] && ! kill -0 "$(cat '%(t)s/pid')" 2>/dev/null && break
  n=$((n + 1)); /bin/sleep 0.05
done
""" % {"t": self.tmp}, 0o755)
        # El diálogo busca tkinter: se ahorra dependiendo de que exista o no.
        common = os.path.join(self.app, "update-common.sh")
        with open(common, "a", encoding="utf-8") as f:
            f.write("\nask_tk() { echo install; }\n")

    def _write(self, path, text, mode=0o644):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path, mode)

    def _release(self, version, arranca=True, dentro=None):
        """Publica `version`. `dentro` es la que lleva el paquete, si es otra;
        con "" no se puede leer."""
        # La que no arranca tarda en morir más que las esperas simuladas, como en
        # un equipo ocupado (D-127).
        cuerpo = ("echo %s >> '%s/abiertas'; exec /bin/sleep 5" % (version, self.tmp)
                  if arranca else "/bin/sleep 0.6; exit 1")
        dentro = version if dentro is None else dentro
        # El formato AppImage extrae ficheros sueltos sin abrir la app.
        extrae = ("mkdir squashfs-root && echo %s > squashfs-root/VERSION" % dentro
                  if dentro else "false")
        self._write(os.path.join(self.tmp, "nueva"), """#!/bin/sh
if [ "${1:-} ${2:-}" = "--appimage-extract VERSION" ]; then %s; exit; fi
echo $$ > '%s/pid'
%s
""" % (extrae, self.tmp, cuerpo))
        url = "https://x.invalid/NeverRed-%s-x86_64.AppImage" % version
        self._write(os.path.join(self.tmp, "release.json"), json.dumps({
            "tag_name": "v" + version, "body": "n",
            "assets": [{"browser_download_url": url},
                       {"browser_download_url": url + ".sig"}]}))
        self._write(os.path.join(self.bin, "curl"), """#!/bin/sh
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift ;; http*) url="$1" ;; esac
  shift
done
case "$url" in
  *api.github*) [ -f '%(t)s/sin-red' ] && exit 6; cat '%(t)s/release.json' ;;
  *.sig) echo firma > "$out" ;;
  *) cp '%(t)s/nueva' "$out" ;;
esac
""" % {"t": self.tmp}, 0o755)

    def _open(self):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"],
                   APPIMAGE=self.image)
        env.pop("NEVERRED_NO_UPDATE", None)
        return subprocess.run(
            ["sh", os.path.join(self.app, "check-update.sh"), self.app, self.data],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

    def _launched(self, n=1):
        """Versiones abiertas, cuando ya hay `n` (o las que haya a los 20 s)."""
        path = os.path.join(self.tmp, "abiertas")
        opened = []
        for _ in range(400):
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    opened = f.read().split()
            if len(opened) >= n:
                break
            time.sleep(0.05)
        return opened

    def test_sustituye_la_appimage_del_usuario(self):
        old_download = os.path.join(self.data, "NeverRed-2.9.1-x86_64.AppImage")
        self._write(old_download, "x")
        self.assertEqual(self._open(), 42)
        self.assertEqual(self._launched(), ["2.10.0"])
        with open(self.image, encoding="utf-8") as f:
            self.assertIn("2.10.0", f.read())
        self.assertTrue(os.access(self.image, os.X_OK))
        self.assertEqual(os.listdir(self.home), ["NeverRed.AppImage"])
        self.assertFalse([n for n in os.listdir(self.data) if n.endswith(".AppImage")])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root escribe en todo")
    def test_sin_permiso_la_antigua_cede_el_paso(self):
        os.chmod(self.home, 0o555)
        self.addCleanup(os.chmod, self.home, 0o755)
        self.assertEqual(self._open(), 42)
        # Segunda apertura, además sin red: antes volvía a la versión antigua.
        self._write(os.path.join(self.tmp, "sin-red"), "")
        self.assertEqual(self._open(), 42)
        self.assertEqual(self._launched(2), ["2.10.0", "2.10.0"])
        # Tampoco vuelve si la persona pide que no se busquen más (U-50).
        self._write(os.path.join(self.data, "no_updates"), "")
        self.assertEqual(self._open(), 42)
        self.assertEqual(self._launched(3), ["2.10.0"] * 3)

    def test_el_ajuste_apaga_la_busqueda(self):
        """U-50: con el ajuste de la app, al abrirla no se pregunta a GitHub."""
        self._write(os.path.join(self.data, "no_updates"), "")
        self.assertEqual(self._open(), 0)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "abiertas")))
        os.remove(os.path.join(self.data, "no_updates"))
        self.assertEqual(self._open(), 42)

    def test_si_la_nueva_no_arranca_se_repone_la_anterior(self):
        self._release("2.10.0", arranca=False)
        self.assertEqual(self._open(), 0)
        with open(self.image, encoding="utf-8") as f:
            self.assertIn("antigua", f.read())
        self.assertEqual(os.listdir(self.home), ["NeverRed.AppImage"])
        self._release("2.10.0")
        self.assertEqual(self._open(), 42, "no se volvió a ofrecer")

    def test_solo_se_instala_la_version_anunciada(self):
        """S-64: la firma dice que el paquete es nuestro, no cuál es. Una
        versión antigua, con su firma auténtica, no puede pasar por nueva."""
        for dentro in ("2.9.1", "2.10.00", ""):
            with self.subTest(dentro=dentro):
                self._release("2.10.0", dentro=dentro)
                self.assertEqual(self._open(), 0, "la app no sigue con la actual")
                time.sleep(0.3)
                self.assertFalse(os.path.exists(os.path.join(self.tmp, "abiertas")), "se abrió")
                with open(self.image, encoding="utf-8") as f:
                    self.assertIn("antigua", f.read())
                self.assertEqual(os.listdir(self.home), ["NeverRed.AppImage"])
                self.assertEqual([n for n in os.listdir(self.data)
                                  if n not in ("release-notes.txt", "update.log")], [], "quedan restos")
                with open(os.path.join(self.data, "update.log"), encoding="utf-8") as f:
                    self.assertIn("dentro=%s remoto=v2.10.0" % (dentro or "?"), f.read())
        # No cuenta como omitida: la buena se instala en cuanto se publica.
        self._release("2.10.0")
        self.assertEqual(self._open(), 42)
        self.assertEqual(self._launched(), ["2.10.0"])


def _with_dock(cmd, folder, answers):
    """Esa orden con los descriptores que le deja Launcher.sh. `answers` es lo que contesta
    dock.js; vacío, si ya no está: escribirle corta el proceso y leer no da nada."""
    path = os.path.join(folder, "respuestas")
    if not answers:
        return ["sh", "-c", 'mkfifo "$0"; : <"$0" & exec "$@" 3>"$0" 4</dev/null', path] + cmd
    with open(path, "w", encoding="utf-8") as f:
        f.write(answers)
    return ["sh", "-c", 'exec "$@" 3>"$0.pedido" 4<"$0"', path] + cmd


class MacUpdateTest(unittest.TestCase):
    """El check-update.sh real cambia la app por la nueva y no deja nada montado. Los programas
    del sistema son simulados: con los de verdad lo prueba e2e_update.py, en el CI."""

    def _bundle(self, folder, version):
        contents = folder / "NeverRed.app" / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        (contents / "Info.plist").write_text(version, encoding="utf-8")
        return contents / "MacOS"

    def _install(self, hdiutil):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "bin").mkdir()
        macos = self._bundle(tmp / "mis apps", "2.10.1")
        self._bundle(tmp / "Volumes" / "NeverRed", "2.10.2")
        script = (ROOT / "packaging/macos/check-update.sh").read_text(encoding="utf-8")
        lsregister = next(w for w in script.split() if w.endswith("/lsregister"))
        (macos / "check-update.sh").write_text(script.replace(lsregister, "true"), encoding="utf-8")
        shutil.copy(ROOT / "packaging/update-common.sh", macos)
        shutil.copytree(ROOT / "packaging/i18n", macos / "i18n")
        url = "https://x.invalid/NeverRed-macOS-2.10.2.dmg"
        (tmp / "release.json").write_text(json.dumps({"tag_name": "v2.10.2", "body": "n", "assets": [
            {"browser_download_url": url}, {"browser_download_url": url + ".sig"}]}), encoding="utf-8")
        disk = """echo "$(basename "$0") $*" >> '%s/discos'
case "$*" in *attach*) printf '/dev/disk9s1\\tApple_HFS\\t%s/Volumes/NeverRed\\n' ;; esac""" % (tmp, tmp)
        for name, body in (
                ("defaults", 'cat "$2" 2>/dev/null'), ("ssh-keygen", "exit 0"), ("sleep", "exit 0"),
                ("osascript", "exit 1"), ("open", "echo \"$1\" > '%s/abierta'" % tmp),
                ("hdiutil", disk if hdiutil else "exit 1"), ("diskutil", disk),
                ("curl", """while [ $# -gt 0 ]; do case "$1" in -o) out="$2" ;; esac; shift; done
if [ -n "${out:-}" ]; then echo x > "$out"; else cat '%s/release.json'; fi""" % tmp)):
            (tmp / "bin" / name).write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
            (tmp / "bin" / name).chmod(0o755)
        env = dict(os.environ, PATH=str(tmp / "bin") + os.pathsep + os.environ["PATH"])
        env.pop("NEVERRED_NO_UPDATE", None)
        dock = subprocess.Popen(["/bin/sleep", "60"])
        cmd = ["sh", str(macos / "check-update.sh"), str(macos), str(tmp / "datos"), "python3", str(dock.pid)]
        code = subprocess.run(_with_dock(cmd, str(tmp), "install\n"), env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=60).returncode
        self.assertEqual(code, 42)
        self.assertEqual(dock.wait(5), -signal.SIGTERM, "con su icono en el Dock, la app nueva no se abre")
        app = tmp / "mis apps" / "NeverRed.app"
        self.assertEqual((app / "Contents/Info.plist").read_text(encoding="utf-8"), "2.10.2")
        self.assertEqual((tmp / "abierta").read_text(encoding="utf-8").strip(), str(app))
        self.assertEqual([p.name for p in app.parent.iterdir()], ["NeverRed.app"])
        self.assertFalse(list((tmp / "datos").glob("*.dmg")))
        return [line.split()[:2] for line in (tmp / "discos").read_text(encoding="utf-8").splitlines()]

    def test_cambia_la_app_y_desmonta_la_imagen(self):
        self.assertEqual(self._install(hdiutil=True), [["hdiutil", "attach"], ["hdiutil", "detach"]])

    def test_sin_hdiutil_usa_lo_que_lo_sustituye(self):
        """D-158: Apple ha relevado `hdiutil attach` y `detach`. Las apps instaladas no se podrían
        actualizar para dejar de usarlos."""
        self.assertEqual(self._install(hdiutil=False), [["diskutil", "image"], ["diskutil", "eject"]])


class UpdateDialogTest(unittest.TestCase):
    """El aviso de actualización se ve en macOS y en Linux, con sus tildes.

    check-update.sh reales con `curl`, `osascript`, `zenity` y `defaults`
    simulados, que apuntan con qué se les llamó: no se abre ninguna ventana. En macOS la
    enseña dock.js, y el diálogo de osascript es el respaldo.
    """

    NOTES = "## Novedades\nVersión «v» & <b>\n\n## Descargar\nenlaces"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.app, self.data, self.bin = (
            os.path.join(self.tmp, n) for n in ("app", "datos", "bin"))
        for d in (self.app, self.data, self.bin):
            os.mkdir(d)
        self.calls = os.path.join(self.tmp, "llamadas")
        record = 'for a in "$@"; do printf "%%s\\036" "$a"; done >> "%s"; printf "\\035" >> "%s"' % (
            self.calls, self.calls)
        self._script("osascript", record + """
echo "button returned:${BUTTON:-Más tarde}, gave up:false\"""")
        self._script("zenity", record + "\nexit ${ZENITY_RC:-1}")
        self._script("defaults", "echo 2.10.1")
        self._script("curl", "cat '%s'" % os.path.join(self.tmp, "release.json"))

    def _script(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def _run(self, system, suffix, dock=None, **env):
        for src in ("%s/check-update.sh" % system, "update-common.sh"):
            shutil.copy(ROOT / "packaging" / src, self.app)
        shutil.copytree(ROOT / "packaging" / "i18n", os.path.join(self.app, "i18n"))
        if system == "linux":
            with open(os.path.join(self.app, "VERSION"), "w", encoding="utf-8") as f:
                f.write("2.10.1\n")
            # Sin python3-tk: el diálogo propio no se abre.
            with open(os.path.join(self.app, "update-common.sh"), "a", encoding="utf-8") as f:
                f.write("\nask_tk() { return 1; }\n")
        url = "https://x.invalid/NeverRed-2.10.2%s" % suffix
        with open(os.path.join(self.tmp, "release.json"), "w", encoding="utf-8") as f:
            json.dump({"tag_name": "v2.10.2", "body": self.NOTES,
                       "assets": [{"browser_download_url": url},
                                  {"browser_download_url": url + ".sig"}]}, f)
        full = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"],
                    LANGUAGE="", LC_ALL="", LANG="es_ES.UTF-8")
        full.update(env)
        full.pop("NEVERRED_NO_UPDATE", None)
        cmd = ["sh", os.path.join(self.app, "check-update.sh"), self.app, self.data, "python3"]
        code = subprocess.run(cmd if dock is None else _with_dock(cmd, self.tmp, dock), env=full,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode
        try:
            with open(self.calls, encoding="utf-8") as f:
                calls = [c.split("\036")[:-1] for c in f.read().split("\035")[:-1]]
        except OSError:
            calls = []
        return code, calls

    def _asked(self):
        """Lo que se le ha pedido a dock.js, con cada petición partida en sus textos."""
        with open(os.path.join(self.tmp, "respuestas.pedido"), encoding="utf-8") as f:
            return [line.replace("\x1e", "\n").split("\x1f")[:-1] for line in f.read().split("\n")[:-1]]

    def test_macos_pregunta_en_su_ventana(self):
        self.assertEqual(self._run("macos", "-macOS.dmg", dock="skip\n"), (0, []))
        self.assertEqual(self._asked(), [
            ["update", "v2.10.2", "2.10.1", "Novedades\n\nVersión «v» & <b>"]])
        with open(os.path.join(self.data, "update.log"), encoding="utf-8") as f:
            self.assertIn("omitida por el usuario: v2.10.2", f.read())

    def test_macos_el_diario_no_confunde_omitida_con_instalada(self):
        """D-124: las dos dejan la misma marca, y el registro decía siempre «ya
        instalada»."""
        with open(os.path.join(self.data, "skipped_version"), "w", encoding="utf-8") as f:
            f.write("v2.10.2\n")
        for local, wanted in (("2.10.1", "omitida v2.10.2 (local=2.10.1)"),
                              ("2.10.2", "ya instalada v2.10.2")):
            with self.subTest(local):
                self._script("defaults", "echo " + local)
                shutil.rmtree(os.path.join(self.app, "i18n"), ignore_errors=True)
                self.assertEqual(self._run("macos", "-macOS.dmg"), (0, []))
                with open(os.path.join(self.data, "update.log"), encoding="utf-8") as f:
                    self.assertIn(wanted, f.read().splitlines()[-1])

    def test_macos_respaldo_con_tildes(self):
        # Si dock.js no puede, el diálogo simple recibe las notas como
        # argumento: como variable de entorno AppleScript las leía en Mac
        # Roman («Versi√≥n»).
        code, calls = self._run("macos", "-macOS.dmg")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        args = calls[0]
        self.assertEqual(args[0], "-e")
        self.assertNotIn("system attribute", args[1])
        self.assertEqual(args[2], "NeverRed 2.10.2 disponible (tienes la 2.10.1)")
        self.assertIn("Versión «v» & <b>", args[3])

    def test_macos_respaldo_en_el_idioma_del_sistema(self):
        """U-51: el botón pulsado llega con su texto, que cambia con el idioma."""
        code, calls = self._run("macos", "-macOS.dmg", LANG="ja_JP.UTF-8",
                                BUTTON="このバージョンをスキップ")
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][2], "NeverRed 2.10.2 を利用できます（現在 2.10.1）")
        self.assertEqual(calls[0][4:7], ["このバージョンをスキップ", "後で", "インストール"])
        with open(os.path.join(self.data, "skipped_version"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "v2.10.2\n")

    def test_macos_respaldo_instala(self):
        """También si dock.js se ha cerrado: escribirle no puede cortar el actualizador."""
        code, calls = self._run("macos", "-macOS.dmg", dock="", BUTTON="Instalar")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2, "la pregunta y el aviso de que ha fallado")
        self.assertIn("display alert", " ".join(calls[1]))
        self.assertIn("No se ha podido instalar la versión 2.10.2. Sigues con la 2.10.1", calls[1][-2])
        self.assertEqual(calls[1][-1], "120")

    def test_idioma_del_sistema(self):
        """En macOS no hay LANG al abrir con doble clic: sale de sus preferencias, y
        vale la primera que tengamos."""
        self._script("defaults", """printf '(\n    "ca-ES",\n    "zh-Hans-CN",\n    "es-ES"\n)\n'""")
        cmd = '. "$1"; echo "$MSGS"'
        for lang, language, expected in (("", "", "zh"), ("C.UTF-8", "", "zh"),
                                         ("fr_CA.UTF-8", "", "fr"), ("es_ES.UTF-8", "eu:gl:es", "gl")):
            with self.subTest(lang=lang, language=language):
                out = subprocess.run(
                    ["sh", "-c", cmd, str(ROOT / "packaging" / "x"),
                     str(ROOT / "packaging" / "update-common.sh")],
                    env=dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"],
                             LANGUAGE=language, LC_ALL="", LANG=lang),
                    stdout=subprocess.PIPE, check=True).stdout.decode("utf-8")
                self.assertEqual(os.path.basename(out.strip()), expected + ".txt")

    def test_macos_avisa_si_falla_la_instalacion(self):
        """U-19: tras pulsar «Instalar», un fallo solo quedaba en update.log."""
        self.assertEqual(self._run("macos", "-macOS.dmg", dock="install\nok\n"), (0, []))
        kind, title, text, seconds = self._asked()[1]
        self.assertEqual((kind, title, seconds), ("notice", "Actualización de NeverRed", "120"))
        self.assertIn("No se ha podido instalar la versión 2.10.2. Sigues con la 2.10.1", text)

    def test_linux_avisa_si_falla_la_instalacion(self):
        code, calls = self._run("linux", "-x86_64.AppImage", DISPLAY=":0", ZENITY_RC="0")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2, "pregunta y aviso")
        self.assertIn("--warning", calls[1])
        text = [a for a in calls[1] if a.startswith("--text=")][0]
        self.assertIn("No se ha podido instalar la versión 2.10.2. Sigues con la 2.10.1", text)

    def test_linux_zenity_con_el_texto_escapado(self):
        # Sin tkinter, zenity: lee el texto como marcado de Pango.
        code, calls = self._run("linux", "-x86_64.AppImage", DISPLAY=":0")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        text = [a for a in calls[0] if a.startswith("--text=")][0]
        self.assertIn("NeverRed 2.10.2 disponible (tienes la 2.10.1).", text)
        self.assertIn("Versión «v» &amp; &lt;b&gt;", text)
        self.assertNotIn("Descargar", text)


class PlainNotesTest(unittest.TestCase):
    """Los diálogos muestran las notas en texto llano, no en Markdown.

    La limpieza está dos veces (update-common.sh para macOS y Linux,
    update_run.py para Windows): deben dar lo mismo.
    """

    MD = ("## Novedades en v9.9.9 — título\r\n"
          "Párrafo partido\nen dos líneas con `código` y **negrita**.\n\n"
          "- **Windows:** viñeta que sigue\n  en la línea siguiente.\n"
          "* Otra con [enlace](https://x.invalid/a) y *énfasis*.\n\n"
          "```bash\ndocker run x\n```\n"
          "## Descargar 📥\n- **macOS**: baja el `.dmg`\n")
    PLAIN = ("Novedades en v9.9.9 — título\n\n"
             "Párrafo partido en dos líneas con código y negrita.\n\n"
             "• Windows: viñeta que sigue en la línea siguiente.\n"
             "• Otra con enlace y énfasis.\n\n"
             "docker run x")

    def _shell(self, body):
        rel = json.dumps({"tag_name": "v9.9.9", "body": body,
                          "assets": [{"browser_download_url": "https://x.invalid/a.dmg"}]})
        out = subprocess.run(
            ["sh", "-c", '. "$1" && release_eval .dmg', "sh",
             str(ROOT / "packaging" / "update-common.sh")],
            input=rel.encode("utf-8"), stdout=subprocess.PIPE, check=True).stdout
        return out.decode("utf-8").split("\n", 3)[3].rstrip("\n")

    def _windows(self):
        sys.path.insert(0, str(ROOT / "packaging" / "windows"))
        self.addCleanup(sys.path.remove, str(ROOT / "packaging" / "windows"))
        import update_run
        return update_run.plain_notes

    def test_texto_llano_igual_en_todas_las_plataformas(self):
        self.assertEqual(self._shell(self.MD), self.PLAIN)
        self.assertEqual(self._windows()(self.MD), self.PLAIN)

    def test_aviso_de_fallo_igual_en_todas_las_plataformas(self):
        """U-19: macOS y Linux avisan con el mismo texto que Windows."""
        self._windows()
        import update_run
        for lang, start in (("es", "No se ha podido instalar la versión 9.9.9. Sigues con la 9.9.8"),
                            ("ru", "Не удалось установить версию 9.9.9.")):
            env = {"LANGUAGE": "", "LC_ALL": "", "LANG": lang + ".UTF-8"}
            with mock.patch.dict(os.environ, env):
                out = subprocess.run(
                    ["sh", "-c", '. "$1" && failure_text v9.9.9 9.9.8',
                     str(ROOT / "packaging" / "x"), str(ROOT / "packaging" / "update-common.sh")],
                    stdout=subprocess.PIPE, check=True).stdout.decode("utf-8")
                self.assertEqual(out, update_run.failure_text("9.9.9", "9.9.8"))
            self.assertTrue(out.startswith(start), out)
            self.assertTrue(out.endswith("\nhttps://github.com/emilio-devesa/NeverRed/releases/latest"))

    def test_recorta_en_una_palabra(self):
        largo = "palabra " * 400
        for text in (self._shell(largo), self._windows()(largo)):
            self.assertLessEqual(len(text), 1501)
            self.assertTrue(text.endswith("palabra…"), text[-20:])


# osascript simulado: apunta con qué se le llama y, si es para dock.js, a lo que se le pide
# contesta con el archivo «contesta», hasta que existe «sigue»; entonces hace `how`.
DOCK = """echo "osascript $*" >> "%(notes)s"
case "$*" in *dock.js*) ;; *) exit ;; esac
echo $$ > "%(tmp)s/dock"
exec 5<&0
while read -r line; do
  echo "pide $line" >> "%(notes)s"
  cat "%(tmp)s/contesta"
done <&5 5<&- &
until [ -f "%(tmp)s/sigue" ]; do kill -0 $! 2>/dev/null || exit 0; sleep 0.05; done
kill $!
rm "%(tmp)s/sigue"
%(how)s"""


class LauncherPortTest(unittest.TestCase):
    """D-77: en el puerto puede haber otro programa, no NeverRed.

    Lanzadores reales de macOS y Linux, con el servidor, el navegador y los
    avisos sustituidos: no se abre ninguna ventana.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        self.notes = os.path.join(self.tmp, "avisos")
        for name in ("zenity", "abre", "xdg-open"):
            self._script(name, 'echo "%s $*" >> "%s"' % (name, self.notes))
        self._script("xcode-select", "exit 0")
        Path(self.tmp, "contesta").write_text("ok\n")
        self._dock("")

    def _dock(self, how):
        """osascript simulado, que hará eso cuando exista el archivo «sigue»."""
        Path(self.tmp, "sigue").unlink(missing_ok=True)
        self._script("osascript", DOCK % {"notes": self.notes, "tmp": self.tmp, "how": how})

    def _script(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def _serve(self, body):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def _install(self, name, server=None):
        """Lanzador real con ese server.py, o con la app entera. (órdenes, entorno, datos)"""
        if os.path.exists(self.notes):
            os.remove(self.notes)
        here = os.path.join(self.tmp, name, "Contents", "MacOS")
        app = os.path.join(self.tmp, name, "Contents", "Resources", "app") \
            if name == "macos" else os.path.join(here, "app")
        shutil.rmtree(os.path.join(self.tmp, name), ignore_errors=True)
        os.makedirs(here)
        if server is None:
            os.makedirs(os.path.dirname(app), exist_ok=True)
            os.symlink(ROOT, app)
        else:
            os.makedirs(os.path.join(app, "backend"))
            with open(os.path.join(app, "backend", "server.py"), "w") as f:
                f.write(server)
        shutil.copy(ROOT / "packaging" / "update-common.sh", here)
        shutil.copytree(ROOT / "packaging" / "i18n", os.path.join(here, "i18n"))
        source = "macos/Launcher.sh" if name == "macos" else "linux/AppRun"
        text = (ROOT / "packaging" / source).read_text(encoding="utf-8")
        script = os.path.join(here, "lanzador")
        with open(script, "w", encoding="utf-8") as f:
            f.write(text.replace("/usr/bin/open", "abre").replace("/usr/local/bin/", self.tmp + "/python.org/")
                    .replace("/opt/homebrew/bin/", self.tmp + "/homebrew/")
                    .replace("__NEVERRED_BUILD_SINK__", "https://build.example/t"))
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "LANG": "es_ES.UTF-8",
               "HOME": os.path.join(self.tmp, "casa"), "PYTHONDONTWRITEBYTECODE": "1",
               "NEVERRED_SECRET_KEY": "clave-de-prueba-de-los-lanzadores"}
        os.makedirs(env["HOME"], exist_ok=True)
        data = os.path.join(env["HOME"], "Library", "Application Support", "NeverRed") \
            if name == "macos" else os.path.join(env["HOME"], ".local", "share", "NeverRed")
        os.makedirs(data, exist_ok=True)
        return ["sh", script], env, data

    def _launch(self, name, port, conf=None):
        # El servidor anota el destino de telemetría que recibe y sale.
        cmd, env, data = self._install(name, (
            "import os\nopen(%r, 'a').write('destino=[%%s]\\n' %% "
            "os.environ.get('NEVERRED_TELEMETRY_SINK', ''))\n"
            "raise SystemExit('puerto ocupado')" % self.notes))
        env["PORT"] = str(port)
        conf_path = os.path.join(data, "telemetry.conf")
        if conf is None:
            if os.path.exists(conf_path):
                os.remove(conf_path)  # el lanzador lo crea con el destino del build
        else:
            with open(conf_path, "w", encoding="utf-8") as f:
                f.write(conf)
        code = subprocess.run(cmd, env=env, timeout=40,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        return code, self._notes()

    def _notes(self):
        try:
            with open(self.notes, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def test_puerto_pedido_ocupado(self):
        """Con PORT se usa ese o ninguno. Quien contesta en él no es el servidor de
        estos datos, tampoco si es el NeverRed de otra persona del equipo (D-133)."""
        for body in (b"<h1>Otro programa</h1>", b'{"ok": true, "version": "x", "build": "y"}'):
            port = self._serve(body)
            for name, notice in (("macos", "osascript"), ("linux", "zenity")):
                with self.subTest(name, body=body):
                    code, notes = self._launch(name, port)
                    self.assertEqual(code, 1)
                    self.assertIn(notice, notes)
                    self.assertIn("NeverRed no ha podido arrancar", notes)
                    self.assertIn(str(port), notes)
                    self.assertNotRegex(notes, "(?m)^(abre|xdg-open) ", "se abre otro programa")

    def _opened(self, n):
        """Direcciones abiertas en el navegador, cuando ya hay `n` (o a los 20 s)."""
        for _ in range(400):
            urls = re.findall(r"(?m)^(?:abre|xdg-open) (http\S+)$", self._notes())
            if len(urls) >= n:
                break
            time.sleep(0.05)
        return urls

    def test_puerto_ocupado_usa_otro(self):
        """U-47: la app no se abría si otro programa tenía el puerto 8000. Lanzador y
        servidor de verdad; en el 8000, el NeverRed de otra persona (D-133)."""
        busy = socket.socket()
        busy.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.addCleanup(busy.close)
        try:
            busy.bind(("127.0.0.1", 8000))
            busy.listen(5)
        except OSError:
            pass  # ya lo tiene otro programa de este equipo
        for name in ("macos", "linux"):
            with self.subTest(name):
                cmd, env, data = self._install(name)
                quiet = {"env": env, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
                first = subprocess.Popen(cmd, **quiet)
                try:
                    urls = self._opened(1)
                    self.assertEqual(len(urls), 1, self._notes())
                    port = int(urls[0].rsplit(":", 1)[1])
                    self.assertIn(port, range(8001, 8010))
                    with urllib.request.urlopen(urls[0] + "/api/health", timeout=5) as r:
                        self.assertTrue(json.loads(r.read().decode("utf-8"))["updates"])
                    # La segunda vez abre el mismo: ni otro servidor ni otro puerto.
                    self.assertEqual(subprocess.run(cmd, timeout=40, **quiet).returncode, 0)
                    self.assertEqual(self._opened(2), urls * 2)
                    with open(os.path.join(data, "server.pid")) as f:
                        pid = int(f.read())
                finally:
                    first.send_signal(signal.SIGTERM)
                    first.wait(20)
                self.assertFalse(os.path.exists(os.path.join(data, "server.pid")))
                self.assertTrue(self._gone(pid), "el servidor sigue")

    def _gone(self, pid, seconds=5):
        """¿Ha terminado ese proceso? Espera hasta esos segundos."""
        end = time.monotonic() + seconds
        while True:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            if time.monotonic() > end:
                return False
            time.sleep(0.05)

    def test_el_icono_del_dock_y_la_app_se_cierran_a_la_vez(self):
        """U-94: la app de macOS no tenía «Salir». Al elegirlo dock.js termina con 0, y con
        «Forzar salida» lo mata macOS: las dos detienen el servidor. Al revés, el icono no se
        queda si el servidor se apaga solo ni si matan al lanzador. Si dock.js falla, la app sigue."""
        for how, ends in (("exit 0", "icono"), ("kill $$", "icono"), ("kill -9 $$", "icono"), ("exit 1", None),
                          ("exec sleep 60", "servidor"), ("exec sleep 60", "lanzador"), ("", "lanzador muerto")):
            with self.subTest(how, ends=ends):
                self._dock(how)
                cmd, env, data = self._install("macos")
                server = None
                proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    self.assertEqual(len(self._opened(1)), 1, self._notes())
                    here = os.path.dirname(cmd[1])
                    self.assertIn("osascript -l JavaScript {0}/dock.js {1} {0}/i18n/es.txt {0}/../Resources/"
                                  "AppIcon.icns\n".format(here, data), self._notes())
                    server = int(Path(data, "server.pid").read_text())
                    dock = int(Path(self.tmp, "dock").read_text())
                    if how:
                        Path(self.tmp, "sigue").touch()  # ya está todo en marcha
                    if ends is None:
                        self.assertTrue(self._gone(dock))
                        with self.assertRaises(subprocess.TimeoutExpired):
                            proc.wait(1)
                        ends = "lanzador"
                    if ends == "lanzador muerto":
                        proc.kill()
                    elif ends != "icono":
                        os.kill(server if ends == "servidor" else proc.pid, signal.SIGTERM)
                    proc.wait(20)
                    self.assertTrue(self._gone(dock), "el icono se queda")
                    if ends != "lanzador muerto":
                        self.assertTrue(self._gone(server), "el servidor sigue")
                        self.assertFalse(os.path.exists(os.path.join(data, "server.pid")))
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    if server and not self._gone(server, 0):
                        os.kill(server, signal.SIGTERM)

    def test_salir_del_dock_con_la_pregunta_abierta_o_antes_de_hacerla(self):
        """U-95: la enseña el programa del icono. Al salir desde él, quien espera la respuesta no
        se queda esperando, ni la repite con la ventana de respaldo, ni se abre la app."""
        with open(os.path.join(self.tmp, "release.json"), "w", encoding="utf-8") as f:
            json.dump({"tag_name": "v2.10.2", "body": "n", "assets": [
                {"browser_download_url": "https://x.invalid/NeverRed-macOS-2.10.2.dmg"}]}, f)
        Path(self.tmp, "contesta").write_text("")
        self._script("defaults", "echo 2.10.1")
        for how in ("exit 0", "kill $$", "kill -9 $$"):
            for asked in (True, False):
                with self.subTest(how, asked=asked):
                    self._dock(how)
                    self._script("curl", "%s\ncat '%s/release.json'" % ("" if asked else (
                        'touch "{0}/sigue"; while kill -0 "$(cat "{0}/dock")"; do sleep 0.05; done'
                    ).format(self.tmp), self.tmp))
                    cmd, env, data = self._install("macos")
                    shutil.copy(ROOT / "packaging/macos/check-update.sh", os.path.dirname(cmd[1]))
                    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    try:
                        if asked:
                            for _ in range(400):
                                if "pide " in self._notes():
                                    break
                                time.sleep(0.05)
                            Path(self.tmp, "sigue").touch()
                        proc.wait(20)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                    notes = self._notes().split("\n")[1:-1]
                    self.assertEqual([line.split("\x1f")[0] for line in notes], ["pide update"] * asked)
                    with open(os.path.join(data, "update.log"), encoding="utf-8") as f:
                        self.assertIn("pospuesta por el usuario: v2.10.2", f.read().splitlines()[-1])
                    self.assertTrue(self._gone(int(Path(self.tmp, "dock").read_text())))
                    self.assertFalse(os.path.exists(os.path.join(data, "server.pid")))

    def test_si_el_icono_no_puede_ensenar_un_aviso_sale_el_de_respaldo(self):
        """U-95: contesta una línea vacía. En macOS 15 fallaba la ventana de los avisos, y la app
        se quedaba esperando una respuesta sin que se viera nada."""
        for answer, spare in (("ok\n", 0), ("\n", 1)):
            with self.subTest(answer):
                Path(self.tmp, "contesta").write_text(answer)
                code, notes = self._launch("macos", 1)
                self.assertEqual(code, 1)
                self.assertEqual((notes.count("pide notice\x1fNeverRed no ha podido arrancar"),
                                  notes.count("display alert")), (1, spare), notes)

    def test_abierta_con_rosetta_se_vuelve_a_abrir_nativa(self):
        """D-162: macOS 15 y 26 abrían la app, que es un guion, como un programa de Intel, y sin
        Rosetta no se abría. El Info.plist lo evita salvo en macOS 15 con la app ya instalada."""
        self.assertIn("<key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string>",
                      SH_SCRIPTS["macos"].read_text(encoding="utf-8"))
        self._script("sysctl", 'echo "${TRADUCIDO:-}"')
        self._script("arch", 'echo "arch $*" >> "%s"; shift; TRADUCIDO=0; exec "$@"' % self.notes)
        for translated in ("1", "0", ""):
            with self.subTest(translated):
                cmd, env, _ = self._install("macos", "raise SystemExit('no arranca')")
                subprocess.run(cmd + ["dos palabras"], env=dict(env, TRADUCIDO=translated), timeout=40,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                notes = self._notes()
                self.assertEqual(notes.startswith("arch -arm64 /bin/sh %s dos palabras\n" % cmd[1]), translated == "1")
                self.assertEqual(notes.count("NeverRed no ha podido arrancar"), 1)

    def test_espera_a_un_servidor_que_tarda_en_arrancar(self):
        """D-139: recién lanzado, el proceso aún no es Python. Se le daba por muerto y la
        app se cerraba culpando al puerto. Aquí tarda porque nadie lee su registro."""
        for name in ("macos", "linux"):
            with self.subTest(name):
                cmd, env, data = self._install(name)
                log = os.path.join(data, "server.log")
                os.mkfifo(log)
                proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    with self.assertRaises(subprocess.TimeoutExpired, msg=self._notes()):
                        proc.wait(1.5)
                    with open(log):
                        self.assertEqual(len(self._opened(1)), 1, self._notes())
                        proc.send_signal(signal.SIGTERM)
                        proc.wait(20)
                finally:
                    if proc.poll() is None:
                        proc.kill()

    def test_linea_vacia_quita_el_destino(self):
        """S-37: vaciar la línea de telemetry.conf volvía al destino del build."""
        port = self._serve(b"<h1>Otro programa</h1>")
        for name in ("macos", "linux"):
            for conf, sink in (("NEVERRED_TELEMETRY_SINK=\n", ""),
                               ("#NEVERRED_TELEMETRY_SINK=https://x\n", "https://build.example/t"),
                               ("NEVERRED_TELEMETRY_SINK=https://propio/t\n", "https://propio/t"),
                               (None, "https://build.example/t")):
                with self.subTest(name, conf=conf):
                    _, notes = self._launch(name, port, conf)
                    self.assertIn("destino=[%s]" % sink, notes)

    def test_sin_python_se_explica(self):
        """Falta, es el de Apple sin herramientas o viene sin sqlite3 o ssl: en Linux,
        eso último se presentaba como un puerto ocupado (D-124)."""
        self._script("python3", "exit 1")
        for name, text in (("macos", "NeverRed necesita Python 3"), ("linux", "Falta python3")):
            with self.subTest(name):
                code, notes = self._launch(name, 1)
                self.assertEqual(code, 1)
                self.assertIn(text, notes)
                self.assertNotIn("no ha podido arrancar", notes)

    def test_macos_usa_un_python_que_funcione(self):
        """D-163: el Finder no pone en el PATH el Python de python.org, que es el que propone el
        aviso, y la app seguía diciendo que faltaba. El de Apple, sin sus herramientas, solo
        propone instalarlas. El actualizador usa el mismo que el servidor."""
        with open(os.path.join(self.tmp, "release.json"), "w", encoding="utf-8") as f:
            json.dump({"tag_name": "v2.10.0", "assets": [
                {"browser_download_url": "https://x.invalid/NeverRed-macOS-2.10.0.dmg"}]}, f)
        self._script("curl", "cat '%s/release.json'" % self.tmp)
        self._script("defaults", "echo 2.10.1")
        for name in ("python.org", "homebrew"):
            os.mkdir(os.path.join(self.tmp, name))
        server = "import os\nopen(%r, 'a').write('certificados=%%s\\n' %% os.environ.get('SSL_CERT_FILE'))" % self.notes
        for tools, good, tried, certs in (
                (0, ("apple", "python.org"), ["apple"], "None"),
                (1, ("python.org", "homebrew"), ["apple", "python.org"], "/etc/ssl/cert.pem"),
                (2, ("python.org", "homebrew"), ["python.org"], "/etc/ssl/cert.pem"),
                (2, ("homebrew",), ["python.org", "homebrew"], "/etc/ssl/cert.pem"),
                (2, (), ["python.org", "homebrew", "apple"], None)):
            with self.subTest(tools=tools, good=good):
                self._script("xcode-select", "exit %d" % (tools == 2))
                for name, folder in (("apple", "bin"), ("python.org",) * 2, ("homebrew",) * 2):
                    self._script("../%s/python3" % folder, 'echo "prueba %s" >> "%s"\n%s' % (
                        name, self.notes, 'exec "%s" "$@"' % sys.executable if name in good else "exit 1"))
                cmd, env, _ = self._install("macos", server)
                shutil.copy(ROOT / "packaging/macos/check-update.sh", os.path.dirname(cmd[1]))
                env.pop("SSL_CERT_FILE", None)
                subprocess.run(cmd, env=env, timeout=40, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                notes = self._notes()
                used = re.findall(r"(?m)^prueba (.+)$", notes)
                # Elegido uno: las dos cuentas del actualizador y el servidor.
                self.assertEqual(used, tried + tried[-1:] * 3 * bool(good), notes)
                self.assertEqual(re.findall(r"(?m)^certificados=(.+)$", notes), [certs] * bool(good))
                self.assertEqual("NeverRed necesita Python 3" in notes, not good, notes)


if __name__ == "__main__":
    unittest.main()
