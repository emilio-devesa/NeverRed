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
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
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

    def test_los_workflows_pasan_el_destino(self):
        for name in ("linux", "macos", "windows"):
            text = (ROOT / ".github" / "workflows" / ("packaging-%s.yml" % name)
                    ).read_text(encoding="utf-8")
            self.assertIn("NEVERRED_BUILD_SINK: ${{ secrets.NEVERRED_BUILD_SINK }}", text)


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


class UpdateDialogTest(unittest.TestCase):
    """El aviso de actualización se ve en macOS y en Linux, con sus tildes.

    check-update.sh reales con `curl`, `osascript`, `zenity` y `defaults`
    simulados, que apuntan con qué se les llamó: no se abre ninguna ventana.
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
case "$1" in
  -l) printf '%s' "${JXA_ANSWER:-}" ;;
  *) echo "button returned:Más tarde, gave up:false" ;;
esac""")
        self._script("zenity", record + "\nexit ${ZENITY_RC:-1}")
        self._script("defaults", "echo 2.10.1")
        self._script("curl", "cat '%s'" % os.path.join(self.tmp, "release.json"))

    def _script(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def _run(self, system, suffix, **env):
        for src in ("%s/check-update.sh" % system, "update-common.sh"):
            shutil.copy(ROOT / "packaging" / src, self.app)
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
        full = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"], **env)
        full.pop("NEVERRED_NO_UPDATE", None)
        code = subprocess.run(
            ["sh", os.path.join(self.app, "check-update.sh"), self.app, self.data],
            env=full, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode
        try:
            with open(self.calls, encoding="utf-8") as f:
                calls = [c.split("\036")[:-1] for c in f.read().split("\035")[:-1]]
        except OSError:
            calls = []
        return code, calls

    def test_macos_usa_el_dialogo_nativo(self):
        code, calls = self._run("macos", "-macOS.dmg", JXA_ANSWER="skip")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1, "solo el diálogo nativo")
        args = calls[0]
        self.assertEqual(args[:3], ["-l", "JavaScript", os.path.join(self.app, "update-dialog.js")])
        self.assertEqual(args[3], "v2.10.2")  # el diálogo quita la «v» al mostrarla
        self.assertEqual(args[5], "2.10.1")
        with open(args[4], encoding="utf-8") as f:
            self.assertIn("Versión «v»", f.read())
        with open(os.path.join(self.data, "update.log"), encoding="utf-8") as f:
            self.assertIn("omitida por el usuario: v2.10.2", f.read())

    def test_macos_respaldo_con_tildes(self):
        # Si el nativo falla, el diálogo simple recibe las notas como
        # argumento: como variable de entorno AppleScript las leía en Mac
        # Roman («Versi√≥n»).
        code, calls = self._run("macos", "-macOS.dmg")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2)
        args = calls[1]
        self.assertEqual(args[0], "-e")
        self.assertNotIn("system attribute", args[1])
        self.assertEqual(args[2:4], ["2.10.2", "2.10.1"])
        self.assertIn("Versión «v» & <b>", args[4])

    def test_macos_avisa_si_falla_la_instalacion(self):
        """U-19: tras pulsar «Instalar», un fallo solo quedaba en update.log."""
        code, calls = self._run("macos", "-macOS.dmg", JXA_ANSWER="install")
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 2, "diálogo y aviso")
        self.assertIn("display alert", " ".join(calls[1]))
        self.assertIn("No se ha podido instalar la versión 2.10.2. Sigues con la 2.10.1",
                      calls[1][-1])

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
        self.assertIn("NeverRed 2.10.2 disponible (tienes 2.10.1).", text)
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
        out = subprocess.run(
            ["sh", "-c", '. "$1" && failure_text v9.9.9 9.9.8', "sh",
             str(ROOT / "packaging" / "update-common.sh")],
            stdout=subprocess.PIPE, check=True).stdout.decode("utf-8")
        self._windows()
        import update_run
        self.assertEqual(out, update_run.failure_text("9.9.9", "9.9.8"))

    def test_recorta_en_una_palabra(self):
        largo = "palabra " * 400
        for text in (self._shell(largo), self._windows()(largo)):
            self.assertLessEqual(len(text), 1501)
            self.assertTrue(text.endswith("palabra…"), text[-20:])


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
        for name in ("osascript", "zenity", "abre", "xdg-open"):
            self._script(name, 'echo "%s $*" >> "%s"' % (name, self.notes))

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

    def _launch(self, name, port, conf=None):
        if os.path.exists(self.notes):
            os.remove(self.notes)
        here = os.path.join(self.tmp, name, "Contents", "MacOS")
        app = os.path.join(self.tmp, name, "Contents", "Resources", "app") \
            if name == "macos" else os.path.join(here, "app")
        os.makedirs(here, exist_ok=True)
        os.makedirs(os.path.join(app, "backend"), exist_ok=True)
        with open(os.path.join(app, "backend", "server.py"), "w") as f:
            # Anota el destino de telemetría que recibe y sale.
            f.write("import os\nopen(%r, 'a').write('destino=[%%s]\\n' %% "
                    "os.environ.get('NEVERRED_TELEMETRY_SINK', ''))\n"
                    "raise SystemExit('puerto ocupado')" % self.notes)
        source = "macos/Launcher.sh" if name == "macos" else "linux/AppRun"
        text = (ROOT / "packaging" / source).read_text(encoding="utf-8")
        script = os.path.join(here, "lanzador")
        with open(script, "w", encoding="utf-8") as f:
            f.write(text.replace("/usr/bin/open", "abre")
                    .replace("__NEVERRED_BUILD_SINK__", "https://build.example/t"))
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"],
               "HOME": os.path.join(self.tmp, "casa"), "PORT": str(port)}
        os.makedirs(env["HOME"], exist_ok=True)
        data = os.path.join(env["HOME"], "Library", "Application Support", "NeverRed") \
            if name == "macos" else os.path.join(env["HOME"], ".local", "share", "NeverRed")
        os.makedirs(data, exist_ok=True)
        conf_path = os.path.join(data, "telemetry.conf")
        if conf is None:
            if os.path.exists(conf_path):
                os.remove(conf_path)  # el lanzador lo crea con el destino del build
        else:
            with open(conf_path, "w", encoding="utf-8") as f:
                f.write(conf)
        code = subprocess.run(["sh", script], env=env, timeout=40,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        try:
            with open(self.notes, encoding="utf-8") as f:
                return code, f.read()
        except OSError:
            return code, ""

    def test_puerto_ocupado_por_otro_programa(self):
        port = self._serve(b"<h1>Otro programa</h1>")
        for name, notice in (("macos", "osascript"), ("linux", "zenity")):
            with self.subTest(name):
                code, notes = self._launch(name, port)
                self.assertEqual(code, 1)
                self.assertIn(notice, notes)
                self.assertIn(str(port), notes)
                self.assertNotRegex(notes, "(?m)^(abre|xdg-open) ", "se abre otro programa")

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

    def test_si_ya_es_neverred_se_abre(self):
        port = self._serve(b'{"ok": true, "version": "x", "build": "y"}')
        for name, opener in (("macos", "abre"), ("linux", "xdg-open")):
            with self.subTest(name):
                _, notes = self._launch(name, port)
                self.assertIn("%s http://127.0.0.1:%d" % (opener, port), notes)

    def test_sin_python_se_explica(self):
        self._script("python3", "exit 1")  # el de Apple sin herramientas
        code, notes = self._launch("macos", 1)
        self.assertEqual(code, 1)
        self.assertIn("Python 3", notes)


if __name__ == "__main__":
    unittest.main()
