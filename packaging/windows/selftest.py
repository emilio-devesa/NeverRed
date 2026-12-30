#!/usr/bin/env python3
"""Pruebas del paquete Windows de NeverRed (nivel 2).

Se ejecutan igual en macOS/Linux que en Windows: solo prueban la lógica
Python (versiones, selección de activo, firma, zip, generación del
update.cmd, telemetría). Las piezas que renuncio a validar aquí —el .cmd
real, PyInstaller, el swap con cmd.exe— solo se pueden probar en Windows: ver
packaging/windows/README.md ("Pendiente de probar en Windows").

Uso: python3 packaging/windows/selftest.py    (unittest, sin dependencias)
"""
import ctypes
import glob
import http.server
import os
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # packaging/windows -> repo
sys.path.insert(0, HERE)

import launcher      # noqa: E402
import update_run    # noqa: E402


class CAs(unittest.TestCase):
    """ca_context(): bundle de CAs para TLS en Windows viejo (XP sin roots)."""

    def test_bundle_junto_al_script(self):
        if not os.path.isfile(os.path.join(HERE, "cacert.pem")):
            self.skipTest("sin cacert.pem en packaging/windows/")
        ctx = update_run.ca_context()
        self.assertIsNotNone(ctx)
        # Un bundle válido chequea hostname/CN: sin ese ajuste no verificaría.
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)

    def test_env_ruta_explicita(self):
        pem = os.path.join(HERE, "cacert.pem")
        if not os.path.isfile(pem):
            self.skipTest("sin cacert.pem en packaging/windows/")
        tmp = os.path.join(tempfile.mkdtemp(), "ca-bundle.pem")
        shutil.copyfile(pem, tmp)
        viejo = os.environ.get("NEVERRED_CA")
        os.environ["NEVERRED_CA"] = tmp
        try:
            self.assertIsNotNone(update_run.ca_context())
        finally:
            if viejo is None:
                os.environ.pop("NEVERRED_CA", None)
            else:
                os.environ["NEVERRED_CA"] = viejo
            shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


class Versiones(unittest.TestCase):
    def test_version_oficial(self):
        self.assertEqual(launcher.config_version(REPO), "2.23.0")
        self.assertEqual(update_run.read_installed_version(REPO), "2.23.0")

    def test_version_otro_arbol(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "backend"))
            with open(os.path.join(d, "backend", "config.py"), "w") as f:
                f.write('VERSION = os.environ.get("NEVERRED_VERSION", "3.0.1")')
            self.assertEqual(update_run.read_installed_version(d), "3.0.1")
            self.assertEqual(launcher.config_version(d), "3.0.1")

    def test_version_newer(self):
        self.assertTrue(update_run.version_newer("2.6.9", "2.6.8"))
        self.assertTrue(update_run.version_newer("2.7.0", "2.6.9"))
        self.assertFalse(update_run.version_newer("2.6.8", "2.6.8"))
        self.assertFalse(update_run.version_newer("2.6.7", "2.6.10"))
        self.assertFalse(update_run.version_newer("v2.6.8", "2.6.8"))

    def test_app_root(self):
        # Desde packaging/windows la raíz real del repo (2 niveles arriba).
        self.assertEqual(launcher.app_root(), REPO)
        self.assertEqual(update_run.app_root(), REPO)


class ActivoWindows(unittest.TestCase):
    """Selección del activo en la release: zipfile del .exe o del -portable."""

    def _rel(self):
        ASSETS = ["NeverRed-windows-2.6.9.zip",
                  "NeverRed-windows-2.6.9.zip.sig",
                  "NeverRed-windows-2.6.9-portable.zip",
                  "NeverRed-windows-2.6.9-portable.zip.sig",
                  "NeverRed-macOS-2.6.9.dmg"]
        return {"tag_name": "v2.6.9", "body": "Notas\n## Descargar\n...",
                "assets": [{"name": n,
                            "browser_download_url":
                                "https://ejemplo/download/v2.6.9/" + n}
                           for n in ASSETS]}

    def test_para_exe(self):
        tag, asset, sig, notes = update_run.release_eval(self._rel(), True)
        self.assertEqual(tag, "v2.6.9")
        self.assertTrue(asset.endswith("/NeverRed-windows-2.6.9.zip"))
        self.assertTrue(sig.endswith(".zip.sig"))
        self.assertNotIn("portable", asset)
        # Texto llano y sin el bloque de Descargar (plain_notes).
        self.assertEqual(notes, "Notas")

    def test_para_portable(self):
        _, asset, sig, _ = update_run.release_eval(self._rel(), False)
        self.assertTrue(asset.endswith("-portable.zip"))
        self.assertTrue(sig.endswith("-portable.zip.sig"))

    def test_sin_activo(self):
        rel = {"tag_name": "v1.0.0",
               "assets": [{"name": "viejo.dmg",
                           "browser_download_url": "https://x/viejo.dmg"}]}
        _, asset, sig, _ = update_run.release_eval(rel, True)
        self.assertEqual((asset, sig), ("", ""))


class Firma(unittest.TestCase):
    """Firma Ed25519 con un par generado al vuelo (no toca release-key)."""

    @staticmethod
    def _run(args):
        # py3.4-safe: subprocess.run no existe (3.5+).
        proc = subprocess.Popen(args, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        out, err = proc.communicate()
        if proc.returncode != 0:
            raise subprocess.CalledProcessError(
                proc.returncode, args, err.decode("utf-8", "replace").strip())

    def _clave(self, d):
        key = os.path.join(d, "test-key")
        self._run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key,
             "-C", "neverred-test"])
        return key

    def test_firma_valida_e_invalida(self):
        if shutil.which("ssh-keygen") is None:
            self.skipTest("sin ssh-keygen (Windows sin OpenSSH >= 8.9)")
        prev = (update_run.RELEASE_PUBKEY, update_run.SIGN_ID)
        try:
            with tempfile.TemporaryDirectory() as d:
                key = self._clave(d)
                with open(key + ".pub", encoding="utf-8") as f:
                    parts = f.read().split()
                update_run.RELEASE_PUBKEY = parts[0] + " " + parts[1]
                update_run.SIGN_ID = "neverred-test"
                target = os.path.join(d, "paquete.zip")
                with open(target, "wb") as f:
                    f.write(b"contenido de prueba" * 64)
                self._run(
                    ["ssh-keygen", "-Y", "sign", "-f", key,
                     "-n", update_run.SIGN_NS, target])
                # URL canónica del fichero (en Windows path absoluto lleva
                # unidad: file://C:\... es mala forma; file:///C:/.QRect es
                # lo que urllib espera).
                if sys.platform == "win32":
                    sig_url = "file:///" + target.replace("\\", "/") + ".sig"
                else:
                    sig_url = "file://" + target + ".sig"
                ok = update_run.verify_sig(d, target, sig_url)
                if not ok:
                    try:
                        with open(os.path.join(d, "update.log"),
                                  encoding="utf-8", errors="replace") as f:
                            log = f.read()
                    except OSError:
                        log = "(sin log)"
                    self.fail("firma íntegra rechazada; ulog:\n" + log)
                # Un byte cambiado: rechazada.
                with open(target, "rb+") as f:
                    f.seek(0)
                    f.write(b"t")
                ok = update_run.verify_sig(d, target, sig_url)
                if ok:
                    self.fail("firma manipulada aceptada; ver '%s'"
                              % os.path.join(d, "update.log"))
                self.assertFalse(ok)
        finally:
            (update_run.RELEASE_PUBKEY, update_run.SIGN_ID) = prev

    def test_sin_ssh_keygen_falla_cerrado(self):
        env_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = os.pathsep.join(
                [p for p in env_path.split(os.pathsep)
                 if "ssh" not in p.lower()] + ["/no-hay-ssh"])
            with tempfile.TemporaryDirectory() as d:
                target = os.path.join(d, "paquete.zip")
                with open(target, "wb") as f:
                    f.write(b"x")
                self.assertFalse(
                    update_run.verify_sig(d, target, "https://nada/f.sig"))
        finally:
            os.environ["PATH"] = env_path

    def test_sin_url_firma(self):
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "paquete.zip")
            with open(target, "wb") as f:
                f.write(b"x")
            self.assertFalse(update_run.verify_sig(d, target, ""))


class ZipYStage(unittest.TestCase):
    def _zip(self, d, remote="2.6.9", with_exe=True):
        tree = os.path.join(d, "tree")
        os.makedirs(os.path.join(tree, "backend"))
        with open(os.path.join(tree, "backend", "config.py"), "w") as f:
            f.write('VERSION = os.environ.get("NEVERRED_VERSION", "%s")' % remote)
        open(os.path.join(tree, "backend", "server.py"), "w").close()
        open(os.path.join(tree, "index.html"), "w").close()
        if with_exe:
            with open(os.path.join(tree, "NeverRed.exe"), "wb") as f:
                f.write(b"MZ")
        zap = os.path.join(d, "paquete.zip")
        with zipfile.ZipFile(zap, "w") as z:
            for base, _, files in os.walk(tree):
                for n in files:
                    p = os.path.join(base, n)
                    z.write(p, os.path.relpath(p, tree))
        return zap

    def test_extract_y_stage_valido(self):
        with tempfile.TemporaryDirectory() as d:
            zap = self._zip(d, with_exe=True)
            stage = os.path.join(d, "stage")
            update_run.extract_zip(zap, stage)
            self.assertTrue(update_run.valid_stage(stage, "2.6.9", True))
            # árbol de .exe no vale como portable: le falta el .bat
            self.assertFalse(update_run.valid_stage(stage, "2.6.9", False))
            self.assertFalse(update_run.valid_stage(stage, "3.0.0", True))

    def test_extract_stage_portable(self):
        with tempfile.TemporaryDirectory() as d:
            zap = self._zip_portable(d)
            stage = os.path.join(d, "stage")
            update_run.extract_zip(zap, stage)
            self.assertTrue(update_run.valid_stage(stage, "2.6.9", False))
            # sin NeverRed.exe no vale para la variante .exe
            self.assertFalse(update_run.valid_stage(stage, "2.6.9", True))

    def _zip_portable(self, d):
        tree = os.path.join(d, "portable-tree")
        os.makedirs(os.path.join(tree, "backend"))
        with open(os.path.join(tree, "backend", "config.py"), "w") as f:
            f.write('VERSION = os.environ.get("NEVERRED_VERSION", "2.6.9")')
        open(os.path.join(tree, "backend", "server.py"), "w").close()
        open(os.path.join(tree, "launcher.py"), "w").close()
        open(os.path.join(tree, "NeverRed.bat"), "w").close()
        zap = os.path.join(d, "portable.zip")
        with zipfile.ZipFile(zap, "w") as z:
            for base, _, files in os.walk(tree):
                for n in files:
                    p = os.path.join(base, n)
                    z.write(p, os.path.relpath(p, tree))
        return zap

    def test_zip_traversing_rechazado(self):
        with tempfile.TemporaryDirectory() as d:
            mal = os.path.join(d, "traversal.zip")
            with zipfile.ZipFile(mal, "w") as z:
                z.writestr("../maligno.txt", "boom")
            stage = os.path.join(d, "stage")
            with self.assertRaises(ValueError):
                update_run.extract_zip(mal, stage)
            self.assertFalse(os.path.isfile(
                os.path.join(d, "maligno.txt")))


class Arranque(unittest.TestCase):
    """D-77: el navegador se abre cuando NeverRed responde, y solo él."""

    def _responde(self, body):
        return mock.patch.object(launcher.urllib.request, "urlopen", lambda *a, **k: _Resp(body))

    def test_solo_vale_neverred(self):
        with self._responde(b'{"ok": true, "build": "x"}'):
            self.assertTrue(launcher.health_ok("http://x"))
        for body in (b"<h1>Otro</h1>", b'{"ok": true}', b"[]"):
            with self._responde(body):
                self.assertFalse(launcher.health_ok("http://x"))

    def test_si_no_arranca_avisa_y_no_abre(self):
        with tempfile.TemporaryDirectory() as d:
            vistos = []
            with mock.patch.object(launcher, "health_ok", lambda url: False), \
                    mock.patch.object(launcher.subprocess, "Popen", lambda *a, **k: _Muerto()), \
                    mock.patch.object(launcher, "open_browser", lambda *a: vistos.append("navegador")), \
                    mock.patch.object(launcher, "warn", vistos.append):
                self.assertEqual(launcher.run_server_child(d, d, False), 1)
            self.assertEqual(len(vistos), 1, vistos)
            self.assertIn("8000", vistos[0])
            self.assertFalse(os.path.exists(os.path.join(d, "server.pid")))

    def _abierto(self, d, pid=None, port="8003"):
        """Carpeta de datos con un servidor ya arrancado: el propio proceso de la prueba."""
        for name, value in (("server.pid", pid or os.getpid()), ("server.port", port)):
            with open(os.path.join(d, name), "w") as f:
                f.write(str(value))

    def test_abre_el_servidor_de_estos_datos(self):
        """U-47 y D-133: vale el puerto que ha escrito él, no quien conteste en el 8000."""
        with tempfile.TemporaryDirectory() as d:
            vistos = []
            with mock.patch.object(launcher, "health_ok", lambda url: True), \
                    mock.patch.object(launcher.subprocess, "Popen", lambda *a, **k: _Muerto()), \
                    mock.patch.object(launcher, "open_browser", lambda url, *a: vistos.append(url)), \
                    mock.patch.object(launcher, "warn", lambda t: vistos.append("aviso")):
                self._abierto(d)
                self.assertEqual(launcher.run_server_child(d, d, False), 0)
                # Sin servidor propio, el NeverRed de otra persona del equipo no se abre.
                launcher.forget_server(d)
                self.assertEqual(launcher.run_server_child(d, d, False), 1)
            self.assertEqual(vistos, ["http://127.0.0.1:8003", "aviso"])

    def test_espera_al_que_acaba_de_arrancar(self):
        """Un doble clic de más no abre un segundo servidor con los mismos datos."""
        with tempfile.TemporaryDirectory() as d:
            self._abierto(d, port="")
            intentos = []

            def responde(url):
                intentos.append(url)
                return len(intentos) > 1
            with mock.patch.object(launcher, "health_ok", responde), \
                    mock.patch.object(launcher.time, "sleep", lambda s: self._abierto(d)):
                self.assertEqual(launcher.running_url(d), "http://127.0.0.1:8003")
            # Un número de proceso de otro día puede ser ya de otro programa: no se espera.
            os.utime(os.path.join(d, "server.pid"), (1, 1))
            with mock.patch.object(launcher, "health_ok", lambda url: False), \
                    mock.patch.object(launcher.time, "sleep", self.fail):
                self.assertIsNone(launcher.running_url(d))

    def test_el_ajuste_apaga_la_busqueda_de_actualizaciones(self):
        """U-50: lo escribe la app en su carpeta (PUT /api/updates)."""
        for apagada in (True, False):
            with tempfile.TemporaryDirectory() as d:
                if apagada:
                    open(os.path.join(d, "no_updates"), "w").close()
                buscan = []
                with mock.patch.object(launcher, "data_dir", lambda: d), \
                        mock.patch.object(launcher, "updater_command", lambda root: ["u"]), \
                        mock.patch.object(launcher.subprocess, "run",
                                          lambda *a, **k: buscan.append(1) or mock.Mock(returncode=0)), \
                        mock.patch.object(launcher, "run_server_child", lambda *a: 0), \
                        mock.patch.dict(os.environ, {"NEVERRED_NO_UPDATE": ""}), \
                        mock.patch.object(sys, "argv", ["launcher"]):
                    self.assertEqual(launcher.main(), 0)
                self.assertEqual(buscan, [] if apagada else [1])

    def test_el_actualizador_no_recibe_un_pid_caducado(self):
        for vivo in (True, False):  # D-82
            with tempfile.TemporaryDirectory() as d:
                pid = os.path.join(d, "server.pid")
                self._abierto(d)
                os.utime(pid, (1, 1))
                vistos = []

                def actualizador(*a, **k):
                    vistos.append(os.path.exists(pid))
                    return mock.Mock(returncode=launcher.UPDATED_EXIT)
                with mock.patch.object(launcher, "data_dir", lambda: d), \
                        mock.patch.object(launcher, "health_ok", lambda url: vivo), \
                        mock.patch.object(launcher, "updater_command", lambda root: ["u"]), \
                        mock.patch.object(launcher.subprocess, "run", actualizador), \
                        mock.patch.dict(os.environ, {"NEVERRED_NO_UPDATE": ""}), \
                        mock.patch.object(sys, "argv", ["launcher"]):
                    self.assertEqual(launcher.main(), 0)
                self.assertEqual(vistos, [vivo])

    def test_el_registro_no_crece_sin_limite(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "server.log")
            with open(p, "w") as f:
                f.write("x" * 50)
            launcher.rotate_log(p, limit=100)
            self.assertTrue(os.path.exists(p))
            launcher.rotate_log(p, limit=10)
            self.assertEqual(os.listdir(d), ["server.log.1"])


class _Resp:
    status = 200

    def __init__(self, body):
        self.body = body

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Muerto:
    pid = 1

    def poll(self):
        return 1


class Textos(unittest.TestCase):
    """U-51: las ventanas de los lanzadores, en el idioma del sistema."""

    def _textos(self, lang):
        with open(os.path.join(REPO, "packaging", "i18n", lang + ".txt"), encoding="utf-8") as f:
            return dict(line.rstrip("\n").split("=", 1) for line in f)

    def test_los_diez_idiomas_dicen_lo_mismo(self):
        sys.path.insert(0, os.path.join(REPO, "backend"))
        import config
        self.assertEqual(sorted(launcher.LANG_IDS.values()), sorted(config.LANGS))
        self.assertEqual(sorted(os.listdir(os.path.join(REPO, "packaging", "i18n"))),
                         sorted(lang + ".txt" for lang in config.LANGS))
        es = self._textos("es")
        for lang in config.LANGS:
            with self.subTest(lang):
                textos = self._textos(lang)
                self.assertEqual(list(textos), list(es))
                for key, value in textos.items():
                    self.assertEqual(sorted(re.findall(r"{\w+}", value)),
                                     sorted(re.findall(r"{\w+}", es[key])), key)
                    self.assertEqual(value.count("\\n"), es[key].count("\\n"), key)

    def test_idioma_del_sistema(self):
        for lang, titulo in (("de_DE.UTF-8", "NeverRed-Update"), ("ja_JP.UTF-8", "NeverRed のアップデート"),
                             ("nl_NL.UTF-8", "Actualización de NeverRed"), ("", "Actualización de NeverRed")):
            # LANG solo manda en macOS y Linux: en un Windows de verdad hay que fingirlos.
            with mock.patch.object(launcher.os, "name", "posix"), \
                    mock.patch.dict(os.environ, {"LC_ALL": "", "LANG": lang}):
                self.assertEqual(launcher.text("update_title"), titulo)
        import ctypes  # antes de fingir Windows: al importarlo mira el sistema
        windll = mock.Mock()
        for langid, lang in ((0x0C0A, "es"), (0x0416, "pt"), (0x0804, "zh"), (0x0456, "gl"), (0x0413, "es")):
            windll.kernel32.GetUserDefaultUILanguage = lambda v=langid: v
            with mock.patch.object(ctypes, "windll", windll, create=True), \
                    mock.patch.object(launcher.os, "name", "nt"):
                self.assertEqual(launcher.system_lang(), lang)

    def test_el_instalador_habla_los_mismos(self):
        with open(os.path.join(HERE, "installer.iss"), encoding="utf-8") as f:
            iss = f.read()
        langs = re.findall(r'(?m)^Name: "(\w\w)"; MessagesFile', iss)
        self.assertEqual(sorted(langs), sorted(launcher.LANG_IDS.values()))
        self.assertEqual(sorted(re.findall(r"(?m)^(\w\w)\.StartMenuIcon=", iss)), sorted(langs))


class Descargas(unittest.TestCase):
    """D-126: una respuesta a cuentagotas o enorme no acababa nunca."""

    def setUp(self):
        fin = self.fin = threading.Event()

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"  # no cierra al terminar: hay que contar

            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/gotas":
                    self.send_response(200)
                    self.end_headers()
                    try:
                        while not fin.wait(0.05):
                            self.wfile.write(b"x")
                    except OSError:
                        pass
                    self.close_connection = True
                    return
                self.send_response(200)
                self.send_header("Content-Length", "300000")
                self.end_headers()
                self.wfile.write(b"z" * 300000)
                fin.wait(5)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.addCleanup(fin.set)
        self.url = "http://127.0.0.1:%d" % srv.server_port

    def test_completa_sin_esperar_al_cierre(self):
        with tempfile.TemporaryDirectory() as d:
            ruta, inicio = os.path.join(d, "x.zip"), time.monotonic()
            self.assertEqual(update_run.download(self.url + "/zip", ruta), 300000)
            self.assertLess(time.monotonic() - inicio, 3)
            self.assertEqual(os.path.getsize(ruta), 300000)

    def test_plazo_total(self):
        inicio = time.monotonic()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(update_run, "DOWNLOAD_SECONDS", 0.5), \
                self.assertRaises(TimeoutError):
            update_run.download(self.url + "/gotas", os.path.join(d, "x.zip"))
        self.assertLess(time.monotonic() - inicio, 3)

    def test_tamano_maximo(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(update_run, "MAX_SMALL", 1000), \
                mock.patch.object(update_run, "MAX_PACKAGE", 1000):
            with self.assertRaises(ValueError):
                update_run.download(self.url + "/zip", os.path.join(d, "x.zip"))
            if shutil.which("ssh-keygen"):
                self.assertFalse(update_run.verify_sig(d, os.path.join(d, "x.zip"), self.url + "/zip"))
                with open(os.path.join(d, "update.log"), encoding="utf-8") as f:
                    self.assertIn("pesa demasiado", f.read())


class ActualizacionCompleta(unittest.TestCase):
    """D-67: do_check() de principio a fin con la etiqueta real (`vX.Y.Z`)."""

    _zip = ZipYStage._zip
    _zip_portable = ZipYStage._zip_portable

    def _check(self, d, root, zap, so="nt", firma=True):
        data = os.path.join(d, "datos con espacios y ñ")
        nombre = "NeverRed-windows-2.6.9%s.zip" % (
            "" if os.path.isfile(os.path.join(root, "NeverRed.exe")) else "-portable")
        rel = {"tag_name": "v2.6.9", "body": "notas", "assets": [
            {"browser_download_url": "https://x.invalid/" + nombre},
            {"browser_download_url": "https://x.invalid/" + nombre + ".sig"}]}

        def descarga(url, dest):
            shutil.copyfile(zap, dest)
            return 1
        lanzado = []
        # swap_and_relaunch mira el sistema; el resto corre con el real.
        real = update_run.swap_and_relaunch

        def swap(command, datos):
            with mock.patch.object(update_run.os, "name", so), \
                    mock.patch.object(update_run.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
                    mock.patch.object(update_run.subprocess, "Popen",
                                      lambda *a, **k: lanzado.append((a[0], k))):
                return real(command, datos)
        with mock.patch.object(sys, "argv", ["u", "--check", "--root", root, "--data", data]), \
                mock.patch.object(update_run, "fetch_latest_release", lambda: rel), \
                mock.patch.object(update_run, "download", descarga), \
                mock.patch.object(update_run, "verify_sig", lambda *a: firma), \
                mock.patch.object(update_run, "run_dialog", lambda *a: "install"), \
                mock.patch.object(update_run, "swap_and_relaunch", swap), \
                mock.patch.object(update_run, "notify_failure",
                                  lambda *a: lanzado.append(a)):
            code = update_run.do_check()
        return code, lanzado, data

    def _instalada(self, d, portable=False):
        root = os.path.join(d, "NeverRed")
        os.makedirs(os.path.join(root, "backend"))
        with open(os.path.join(root, "backend", "config.py"), "w") as f:
            f.write('VERSION = os.environ.get("NEVERRED_VERSION", "2.6.8")')
        open(os.path.join(root, "NeverRed.bat" if portable else "NeverRed.exe"), "w").close()
        return root

    def test_instala_con_etiqueta_v(self):
        for portable in (False, True):
            with self.subTest(portable=portable), tempfile.TemporaryDirectory() as d:
                root = self._instalada(d, portable)
                zap = self._zip_portable(d) if portable else self._zip(d)
                code, lanzado, data = self._check(d, root, zap)
                self.assertEqual(code, update_run.UPDATED_EXIT)
                (command, kw), = lanzado
                # Siete argumentos tras el script, todos entrecomillados.
                args = command[len('cmd /d /s /c "'):-1].strip('"').split('" "')
                self.assertEqual(args[1:], [
                    root, os.path.join(d, ".NeverRed.update-old"),
                    os.path.join(d, ".NeverRed.update-new"), data,
                    "NeverRed.bat" if portable else "NeverRed.exe", "2.6.9",
                    ".NeverRed.update-old"])
                # La carpeta de trabajo no puede ser la que se va a renombrar.
                self.assertEqual(kw["cwd"], data)
                with open(os.path.join(args[3], ".update_version")) as f:
                    self.assertEqual(f.read(), args[6])

    def test_fallo_avisa_y_vuelve_a_ofrecer(self):
        for caso in ({"firma": False}, {"so": "posix"}):
            with self.subTest(**caso), tempfile.TemporaryDirectory() as d:
                root = self._instalada(d)
                code, lanzado, data = self._check(d, root, self._zip(d), **caso)
                self.assertEqual(code, 0)
                self.assertEqual(lanzado, [("2.6.9", "2.6.8")], "no se avisó")
                self.assertFalse(update_run.is_skipped(data, "2.6.9"))
                self.assertFalse(os.path.exists(os.path.join(data, ".update_pending")))
                self.assertFalse(os.path.exists(os.path.join(d, ".NeverRed.update-new")))

    def test_omitida_con_el_formato_anterior(self):
        with tempfile.TemporaryDirectory() as d:
            update_run.mark_skipped(d, "v2.6.9")   # así lo escribía la 2.9.2
            self.assertTrue(update_run.is_skipped(d, "2.6.9"))

    def test_el_portable_encuentra_su_actualizador(self):
        # Tal como lo monta build.ps1.
        with open(os.path.join(HERE, "build.ps1"), encoding="utf-8") as f:
            self.assertIn(r'"packaging\windows\update_run.py"', f.read())
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(launcher.updater_command(d))
            upd = os.path.join(d, "packaging", "windows", "update_run.py")
            os.makedirs(os.path.dirname(upd))
            open(upd, "w").close()
            self.assertEqual(launcher.updater_command(d)[1], upd)


class UpdateCmd(unittest.TestCase):
    """El .cmd es la pieza más delicada: comprobamos el texto resultante."""

    def test_render_completo(self):
        data = tempfile.mkdtemp()
        try:
            cmd = update_run.build_update_cmd(
                r"C:\App\NeverRed", r"C:\App\.NeverRed.update-old",
                r"C:\App\.NeverRed.update-new",
                data,   # dir real: en POSIX un path tipo C:\ crearía carpetas raras
                "NeverRed.exe", "2.6.9")
            with open(cmd, encoding="utf-8", newline="") as f:
                text = f.read()
        finally:
            shutil.rmtree(data, ignore_errors=True)
        self.assertIn("\r\n", text)               # CRLF (cmd)
        self.assertNotIn("\r\r\n", text)
        # Un .bat abierto con `start` a secas deja una consola en la carpeta (D-84).
        for line in text.splitlines():
            if line.startswith("start") or " start " in line:
                self.assertIn('"%~x5"==".bat"', line)
        # el ren de cmd exige SOLO el nombre: ren "%~1" "%~7".
        self.assertIn('ren "%~1" "%~7"', text)
        self.assertNotIn('ren "%~1" "%~2"', text)
        # vuelta atrás: restaurar el nombre original vía %~nx1
        self.assertIn('ren "%~2" "%~nx1"', text)
        self.assertIn("/T /F", text)              # parada del servidor
        self.assertIn("instalada %~6", text)
        self.assertIn("(goto) 2>nul", text)       # se borra a sí mismo al acabar
        self.assertIn('.update_version', text)
        self.assertIn(".update_ok", text)
        self.assertIn(".update_pending", text)
        # El desinstalador no viaja en el ZIP: se conserva el instalado.
        self.assertLess(text.index('copy /y "%~2\\unins*"'),
                        text.index('del "%~1\\.update_version"'))
        # Todo final, bueno o malo, reabre la aplicación.
        finales = text.count("exit /b 1") - 3   # 3 salidas previas al cambio
        self.assertEqual(text.count('start "" "%~1\\%~5"'), finales + 1)

    def test_oldname_es_basename(self):
        import ntpath
        self.assertEqual(
            ntpath.basename(r"C:\App\.NeverRed.update-old"),
            ".NeverRed.update-old")


class SkipYPendiente(unittest.TestCase):
    def test_marcar_y_omitir(self):
        with tempfile.TemporaryDirectory() as d:
            update_run.mark_skipped(d, "2.6.9")
            self.assertTrue(update_run.is_skipped(d, "2.6.9"))
            self.assertFalse(update_run.is_skipped(d, "2.7.0"))

    def test_swap_fallido_re_ofrece(self):
        with tempfile.TemporaryDirectory() as d:
            update_run.mark_skipped(d, "2.6.9")
            with open(os.path.join(d, ".update_pending"), "w") as f:
                f.write("t|o|s|d|NeverRed.bat|2.6.9")
            update_run.unskip_if_failed_swap(d, local="2.6.8")
            self.assertFalse(update_run.is_skipped(d, "2.6.9"))
            self.assertFalse(os.path.exists(
                os.path.join(d, ".update_pending")))

    def test_un_exito_anterior_no_tapa_el_fallo(self):
        with tempfile.TemporaryDirectory() as d:  # D-83
            root = os.path.join(d, "app")
            os.makedirs(os.path.join(root, "backend"))
            with open(os.path.join(root, "backend", "config.py"), "w") as f:
                f.write('os.environ.get("NEVERRED_VERSION", "2.6.8")')
            with open(os.path.join(d, ".update_ok"), "w") as f:
                f.write("2.6.8")
            with open(os.path.join(d, ".update_pending"), "w") as f:
                f.write("t|o|s|d|NeverRed.bat|2.6.9")
            update_run.mark_skipped(d, "2.6.9")
            rel = {"tag_name": "v2.6.9", "assets": [
                {"browser_download_url": "https://x/NeverRed-windows-2.6.9-portable.zip"}]}
            avisos, ofertas = [], []
            with mock.patch.object(sys, "argv", ["u", "--root", root, "--data", d]), \
                    mock.patch.dict(os.environ, {"NEVERRED_NO_UPDATE": ""}), \
                    mock.patch.object(update_run, "fetch_latest_release", lambda: rel), \
                    mock.patch.object(update_run, "notify_failure", lambda *a: avisos.append(a)), \
                    mock.patch.object(update_run, "run_dialog", lambda *a: ofertas.append(a) or "later"):
                update_run.do_check()
                self.assertEqual((avisos, len(ofertas)), ([("2.6.9", "2.6.8")], 0))
                update_run.do_check()  # la siguiente apertura la ofrece
            self.assertEqual((len(avisos), len(ofertas)), (1, 1))

    def test_swap_reducido_deja_marcas(self):
        # .update_ok con versión verifica: cierre normal (solo queda pending por limpiar).
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ".update_ok"), "w") as f:
                f.write("2.6.9")
            with open(os.path.join(d, ".update_pending"), "w") as f:
                f.write("x")
            update_run.unskip_if_failed_swap(d, local="2.6.9")
            self.assertFalse(os.path.exists(
                os.path.join(d, ".update_pending")))
            # y el skip, si existía, ya no bloquea una siguiente oferta
            update_run.mark_skipped(d, "2.6.9")
            self.assertTrue(update_run.is_skipped(d, "2.6.9"))


class DialogoDeRespaldo(unittest.TestCase):
    """Si el diálogo de tkinter no se abre, se pregunta con el de Windows:
    antes contaba como «Más tarde» y el usuario no veía nada."""

    def setUp(self):
        # Las ventanas salen en el idioma del equipo; aquí se miran en español.
        idioma = mock.patch.object(launcher, "system_lang", lambda: "es")
        idioma.start()
        self.addCleanup(idioma.stop)

    def _notas(self, d, texto):
        path = os.path.join(d, "notas.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(texto)
        return path

    def test_el_cuadro_lleva_las_notas_y_mapea_la_respuesta(self):
        with tempfile.TemporaryDirectory() as d:
            notas = self._notas(d, "## Novedades\nVersión «v» & <b>\n\n## Descargar\nenlaces")
            vistos = []
            for respuesta, esperada in ((6, "install"), (7, "later"), (0, "later")):
                def caja(_h, texto, titulo, tipo, r=respuesta):
                    vistos.append((texto, titulo, tipo))
                    return r
                self.assertEqual(update_run.ask_box("2.10.2", "2.10.1", notas, caja), esperada)
            texto, titulo, tipo = vistos[0]
            self.assertIn("NeverRed 2.10.2 disponible (tienes la 2.10.1)", texto)
            self.assertIn("Versión «v» & <b>", texto)
            self.assertNotIn("Descargar", texto)
            self.assertEqual(titulo, "Actualización de NeverRed")
            self.assertEqual(tipo & 0xF, 0x4)  # MB_YESNO: sin «Omitir» por accidente

    def test_la_ventana_se_ve_nitida_no_parte_palabras_y_lleva_el_icono(self):
        """U-93, sin abrir ninguna: un tkinter de mentira apunta lo que se le pide."""
        pedido = []

        class Pieza:
            def __init__(self, *a, **k):
                pedido.append(("nueva", a, k))

            def __getattr__(self, nombre):
                return lambda *a, **k: pedido.append((nombre, a, k))
        tk = types.ModuleType("tkinter")
        tk.Tk = tk.Label = tk.Frame = tk.Button = Pieza
        tk.scrolledtext = types.SimpleNamespace(ScrolledText=Pieza)
        windows = types.SimpleNamespace(shcore=types.SimpleNamespace(
            SetProcessDpiAwareness=lambda n: pedido.append(("escala", (n,), {}))))
        with mock.patch.dict(sys.modules, {"tkinter": tk}), mock.patch("builtins.print"), \
                mock.patch.object(ctypes, "windll", windows, create=True), \
                mock.patch.object(update_run, "app_root", lambda: REPO), \
                mock.patch.object(update_run.os, "name", "nt"):
            update_run.run_dialog_inline("2.10.2", None, "2.10.1")
        self.assertEqual(pedido[0], ("escala", (1,), {}), "antes de crear la ventana")
        self.assertIn("word", [k.get("wrap") for _, _, k in pedido])
        self.assertIn(("iconbitmap", (os.path.join(REPO, "assets", "icon.ico"),), {}), pedido)

    def test_sin_notas_ni_cuadro_sigue_como_mas_tarde(self):
        def rota(*a):
            raise OSError("sin user32")
        self.assertEqual(update_run.ask_box("2", "1", None, rota), "later")
        self.assertIn("Mejoras internas", update_run.read_notes(None))

    def test_el_proceso_del_dialogo_distingue_fallo_y_espera(self):
        def falla(*a, **k):
            raise OSError("no arranca")

        def espera(*a, **k):
            raise subprocess.TimeoutExpired("x", 125)
        with mock.patch.dict(os.environ, {"NEVERRED_UPDATE_CHOICE": ""}):
            with mock.patch.object(update_run.subprocess, "run", falla):
                self.assertEqual(update_run.run_dialog("py", "2", "1", "n"), "")
            with mock.patch.object(update_run.subprocess, "run", espera):
                self.assertEqual(update_run.run_dialog("py", "2", "1", "n"), "later")

    def test_si_el_dialogo_falla_se_pregunta_con_el_cuadro(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "app")
            os.makedirs(os.path.join(root, "backend"))
            with open(os.path.join(root, "backend", "config.py"), "w") as f:
                f.write('os.environ.get("NEVERRED_VERSION", "2.10.1")')
            rel = {"tag_name": "v2.10.2", "body": "Versión «v»", "assets": [
                {"browser_download_url": "https://x/NeverRed-windows-2.10.2-portable.zip"},
                {"browser_download_url": "https://x/NeverRed-windows-2.10.2-portable.zip.sig"}]}
            cajas = []
            with mock.patch.object(sys, "argv", ["u", "--root", root, "--data", d]), \
                    mock.patch.dict(os.environ, {"NEVERRED_NO_UPDATE": ""}), \
                    mock.patch.object(update_run, "fetch_latest_release", lambda: rel), \
                    mock.patch.object(update_run, "run_dialog", lambda *a: ""), \
                    mock.patch.object(update_run, "ask_box",
                                      lambda *a: cajas.append(a) or "later"):
                self.assertEqual(update_run.do_check(), 0)
            self.assertEqual([c[:2] for c in cajas], [("2.10.2", "2.10.1")])
            with open(os.path.join(d, "update.log"), encoding="utf-8") as f:
                self.assertIn("cuadro del sistema", f.read())


class Telemetria(unittest.TestCase):
    def setUp(self):
        self.claves = ("NEVERRED_TELEMETRY_SINK", "NEVERRED_TELEMETRY_TOKEN")
        self.guardadas = {k: os.environ.get(k) for k in self.claves}
        for k in self.claves:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self.guardadas.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_entorno_pisa_todo(self):
        with tempfile.TemporaryDirectory() as d:
            launcher.telemetry_from_conf(
                d, "https://conf/ejemplo", "TOK-CONF")
            for k in self.claves:              # el primer arranque ya exportó
                os.environ.pop(k, None)
            os.environ["NEVERRED_TELEMETRY_SINK"] = "https://entorno/cero"
            sink = launcher.telemetry_from_conf(d, "https://conf/x", "TOK")
            self.assertEqual(sink, "https://entorno/cero")
            self.assertEqual(os.environ["NEVERRED_TELEMETRY_TOKEN"], "TOK-CONF")

    def test_conf_pisa_defecto_build(self):
        with tempfile.TemporaryDirectory() as d:
            launcher.telemetry_from_conf(d, "https://build/x", "TOK-B")
            for k in self.claves:              # limpiar la exportación del arranque
                os.environ.pop(k, None)
            # tras el primer arranque, un conf reescrito por el usuario gana
            with open(os.path.join(d, "telemetry.conf"), "w", encoding="utf-8") as f:
                f.write("NEVERRED_TELEMETRY_SINK=https://usuario/y\n")
            sink = launcher.telemetry_from_conf(d, "https://build/x", "TOK-B")
            self.assertEqual(sink, "https://usuario/y")

    def test_linea_vacia_quita_el_destino(self):
        """S-37: vaciar la línea volvía al destino del build."""
        with tempfile.TemporaryDirectory() as d:
            launcher.telemetry_from_conf(d, "https://build/x", "TOK-B")
            for k in self.claves:
                os.environ.pop(k, None)
            with open(os.path.join(d, "telemetry.conf"), "w", encoding="utf-8") as f:
                f.write("NEVERRED_TELEMETRY_SINK=\n")
            self.assertFalse(launcher.telemetry_from_conf(d, "https://build/x", "TOK-B"))
            self.assertNotIn("NEVERRED_TELEMETRY_SINK", os.environ)
            with open(os.path.join(d, "telemetry.conf"), "w", encoding="utf-8") as f:
                f.write("#NEVERRED_TELEMETRY_SINK=https://usuario/y\n")
            self.assertEqual(launcher.telemetry_from_conf(d, "https://build/x", "TOK-B"),
                             "https://build/x")

    def test_sin_nada_local_pura(self):
        with tempfile.TemporaryDirectory() as d:
            sink = launcher.telemetry_from_conf(d, "", "")
            self.assertFalse(sink)
            for k in self.claves:              # no exporta nada
                self.assertNotIn(k, os.environ)
            with open(os.path.join(d, "telemetry.conf"), encoding="utf-8") as f:
                c = f.read()
            self.assertIn("#NEVERRED_TELEMETRY_SINK", c)

    def test_conf_0600(self):
        """S-04: telemetry.conf no debe quedar legible por otros usuarios."""
        with tempfile.TemporaryDirectory() as d:
            launcher.telemetry_from_conf(d, "https://build/x", "TOK-B")
            mode = os.stat(os.path.join(d, "telemetry.conf")).st_mode & 0o777
            if os.name == "posix":
                self.assertEqual(mode, 0o600)
            else:  # Windows: ACL del perfil; solo comprobamos que no es RO
                self.assertTrue(mode & 0o200)


class Consola(unittest.TestCase):
    def test_los_bat_solo_escriben_ascii(self):
        """La consola de Windows no lee los .bat en UTF-8: «cerró» salía como «cerr├│»."""
        for path in glob.glob(os.path.join(HERE, "*.bat")):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    self.assertTrue(line.startswith("rem ") or line.isascii(), "%s: %s" % (path, line))


class Instalador(unittest.TestCase):
    """installer.iss (Inno Setup): invariantes verificadas en Windows 11."""

    def setUp(self):
        iss = os.path.join(HERE, "installer.iss")
        self.assertTrue(os.path.isfile(iss), "falta packaging/windows/installer.iss")
        with open(iss, encoding="utf-8") as f:
            self.iss = f.read()

    def test_por_usuario_sin_elevacion(self):
        # per-usuario en %LOCALAPPDATA% sin UAC: el auto-update necesita
        # renombrar su propio directorio, lo que Program Files no permitiría
        self.assertIn("PrivilegesRequired=lowest", self.iss)
        self.assertIn("DefaultDirName={localappdata}", self.iss)

    def test_el_exe_embebe_lo_que_importa_el_backend(self):
        # PyInstaller solo mete en el .exe lo que launcher.py importa; el
        # servidor se carga desde disco. En 2.13.0 faltó `platform` y el
        # paquete no arrancaba: cada import del backend tiene que estar aquí.
        import ast

        def imports(path):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        yield alias.name
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    yield node.module
        backend = os.path.join(REPO, "backend")
        local = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(backend, "*.py"))}
        have = set(imports(os.path.join(HERE, "launcher.py")))
        tops = {m.split(".")[0] for m in have}
        missing = sorted({m for p in glob.glob(os.path.join(backend, "*.py"))
                          for m in imports(p)
                          if m.split(".")[0] not in local and m not in have
                          and m.split(".")[0] not in tops})
        self.assertEqual(missing, [])

    def test_app_mutex_coincide_con_launcher(self):
        # el .iss y el launcher deben usar el MISMO nombre de mutex
        self.assertIn("AppMutex=NeverRedAppMutex", self.iss)
        with open(os.path.join(HERE, "launcher.py"), encoding="utf-8") as f:
            l = f.read()
        self.assertIn('"NeverRedAppMutex"', l)

    def test_desinstalacion_cierra_la_app(self):
        # el desinstalador de Inno no aplica CloseApplications (solo el
        # setup): sin taskkill en [UninstallRun] aborta rc=1 en VERYSILENT
        self.assertIn("[UninstallRun]", self.iss)
        self.assertIn("taskkill", self.iss)

    def test_lleva_el_icono(self):
        # NeverRed.exe, el actualizador y el instalador usan assets/icon.ico.
        self.assertIn('SetupIconFile={#Payload}\\assets\\icon.ico', self.iss)
        with open(os.path.join(HERE, "build.ps1"), encoding="utf-8") as f:
            self.assertIn('"assets\\icon.ico"', f.read())
        import make_icon
        with open(os.path.join(REPO, "assets", "icon.ico"), "rb") as f:
            ico = f.read()
        reserved, kind, count = struct.unpack("<HHH", ico[:6])
        self.assertEqual((reserved, kind), (0, 1))
        sides = []
        for i in range(count):
            w, h, _, _, _, bpp, size, offset = struct.unpack(
                "<BBBBHHII", ico[6 + 16 * i:22 + 16 * i])
            png = ico[offset:offset + size]
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            side, alto = struct.unpack(">II", png[16:24])
            self.assertEqual((w or 256, h or 256, alto, bpp), (side, side, side, 32))
            self.assertEqual(png[25], 6, "PNG sin canal alfa")  # RGBA
            sides.append(side)
        self.assertEqual(tuple(sides), make_icon.SIZES)
        self.assertEqual(make_icon.pack_ico([(256, b"x")])[6:8], b"\x00\x00")

    def test_build_ps1_compila_el_instalador(self):
        with open(os.path.join(HERE, "build.ps1"), encoding="utf-8") as f:
            b = f.read()
        self.assertIn('"packaging\\i18n"', b)  # los textos de launcher.text
        self.assertIn("installer.iss", b)
        self.assertIn("ISCC", b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
