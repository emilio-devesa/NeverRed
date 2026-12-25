#!/usr/bin/env python3
"""Actualización completa con paquetes reales, en el CI (D-67, D-68 y D-77).

Construye dos versiones de prueba en una copia del código, firmadas con una clave
temporal, instala la primera y la actualiza desde un servidor local. En la copia
solo cambian la clave pública, la dirección de la release y la versión: todo lo
demás es lo que recibe el usuario. No usa la clave de firma del proyecto ni toca
GitHub.

Instala, desinstala y cierra NeverRed en el equipo donde corre, así que solo
funciona en una máquina desechable del CI:

    python packaging/e2e_update.py windows|linux
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="nr-e2e-"))
WIN = os.name == "nt"
OLD, NEW, NEXT = "9.0.0", "9.0.1", "9.0.2"
SINK = "https://receptor.invalid"  # no existe, y sin permiso no se envía nada
PUBKEY = "AAAAC3NzaC1lZDI1NTE5AAAAIBXSqPW7x7HSHNj8akFRTv2dX7dUq1ZGnxwO5x3yRkCM"
LOGIN = {"email": "prueba@neverred.test", "password": "Prueba-2026-e2e"}
LEDGER = {
    "accounts": [{"id": "a", "code": "570", "name": "Caja", "type": "Activo", "archived": False},
                 {"id": "b", "code": "700", "name": "Sueldo", "type": "Ingreso", "archived": False}],
    "entries": [{"id": "e1", "n": 1, "date": "2026-01-02", "desc": "Antes de actualizar",
                 "lines": [{"accountId": "a", "debit": 12.34, "credit": 0},
                           {"accountId": "b", "debit": 0, "credit": 12.34}]}],
    "seq": 2, "currency": "EUR", "budgets": {}, "recurring": []}


def say(text):
    print("==> " + text, flush=True)


def check(ok, text):
    if not ok:
        raise AssertionError(text)
    print("    ok: " + text, flush=True)


def run(args, **kw):
    print("    $ " + " ".join(map(str, args)), flush=True)
    return subprocess.run([str(a) for a in args], check=True, **kw)


def until(fn, text, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        if fn():
            return check(True, text)
        time.sleep(0.5)
    check(False, text)


# ---------- release de prueba ----------
class Release:
    """`releases/latest` y sus ficheros, servidos desde este equipo."""

    def __init__(self):
        self.files, self.latest, self.online = {}, None, True
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.strip("/")
                body = outer.latest if name == "latest" else outer.files.get(name)
                if body is None or not outer.online:
                    return self.send_error(503)
                if isinstance(body, Path):
                    body = body.read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/" % srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def publish(self, version, paths, key):
        self.files = {}
        for path in paths:
            sig = Path(str(path) + ".sig")
            if sig.exists():
                sig.unlink()
            run(["ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", "neverred-update", path])
            self.files[path.name] = path
            self.files[sig.name] = sig
        self.latest = json.dumps({
            "tag_name": "v" + version, "body": "Versión de prueba",
            "assets": [{"browser_download_url": self.url + n} for n in self.files]}).encode()


def new_key(name):
    path = WORK / name
    run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "prueba", "-f", path])
    return path, Path(str(path) + ".pub").read_text().split()[1]


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    check(old in text, "%s: se adapta la copia de prueba" % path.name)
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def source_copy(pubkey, url):
    """Copia del código que ve la clave y el servidor de prueba."""
    src = WORK / "src"
    names = subprocess.run(["git", "ls-files", "-z"], cwd=str(ROOT), check=True,
                           stdout=subprocess.PIPE).stdout.decode("utf-8").split("\0")
    for name in filter(None, names):
        dest = src / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(ROOT / name), str(dest))
    win, sh = src / "packaging/windows/update_run.py", src / "packaging/update-common.sh"
    replace(win, PUBKEY, pubkey)
    replace(sh, PUBKEY, pubkey)
    replace(win, '"https://api.github.com/repos/%s/releases/latest" % REPO', '"%slatest"' % url)
    replace(src / "packaging/linux/check-update.sh",
            "https://api.github.com/repos/$REPO/releases/latest", url + "latest")
    with open(str(sh), "a", encoding="utf-8", newline="\n") as f:
        f.write("\nask_tk() { echo install; }  # la prueba acepta la actualización\n")
        # El aviso de fallo (U-19) se anota en vez de abrir una ventana que
        # bloquearía el arranque hasta 120 s.
        f.write('ask_notice() { printf \'%s\\n\' "$1" > "$DATA/aviso-fallo"; }\n')
    return src


def set_version(src, version):
    path = src / "backend/config.py"
    text = path.read_text(encoding="utf-8")
    head, tail = text.split('"NEVERRED_VERSION", "', 1)
    path.write_text(head + '"NEVERRED_VERSION", "' + version + tail[tail.index('"'):],
                    encoding="utf-8", newline="\n")


# ---------- la app ----------
class App:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def call(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            h = {"Content-Type": "application/json", "Cookie": self.cookie}
            h.update(headers or {})
            con.request(method, path, json.dumps(body) if body is not None else None, h)
            r = con.getresponse()
            if r.getheader("Set-Cookie"):
                self.cookie = r.getheader("Set-Cookie").split(";")[0]
            return r.status, json.loads(r.read() or b"{}")
        finally:
            con.close()

    def version(self):
        try:
            return self.call("GET", "/api/health")[1].get("version")
        except (OSError, ValueError, http.client.HTTPException):
            return None

    def fill(self):
        check(self.call("POST", "/api/register", dict(LOGIN, name="Prueba"))[0] == 201, "cuenta creada")
        check(self.call("PUT", "/api/data", LEDGER)[0] == 200, "asiento guardado")

    def check_data(self):
        self.cookie = ""
        check(self.call("POST", "/api/login", LOGIN)[0] == 200, "la cuenta sigue entrando")
        data = self.call("GET", "/api/data")[1]["data"]
        check(data["entries"] == LEDGER["entries"], "el asiento está intacto")

    def wait(self, version, seconds=90):
        until(lambda: self.version() == version, "responde la %s" % version, seconds)

    def wait_stopped(self):
        until(lambda: self.version() is None, "detenida", 30)


def busy_port():
    """Otro programa, que no es NeverRed, en un puerto."""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"otro")

        def log_message(self, *args):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------- Windows ----------
def windows_notice(expected):
    """Texto del aviso de NeverRed en pantalla; lo cierra si ya dice `expected`.
    Al abrirse, la ventana existe un instante antes que su texto."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = []

    def text_of(hwnd):
        buf = ctypes.create_unicode_buffer(2048)
        u.SendMessageW(hwnd, 0x000D, 2048, buf)  # WM_GETTEXT
        return buf.value
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    hwnd = u.FindWindowW("#32770", "NeverRed")
    if not hwnd:
        return ""
    each = kind(lambda h, _: found.append(text_of(h)) or True)
    u.EnumChildWindows(hwnd, each, 0)
    text = " ".join(found)
    if expected in text:
        u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return text


def rezip(source, dest, version):
    """Mismo paquete con otra versión: evita compilar una tercera vez."""
    with zipfile.ZipFile(str(source)) as a, zipfile.ZipFile(str(dest), "w", zipfile.ZIP_DEFLATED) as b:
        for item in a.infolist():
            body = a.read(item)
            if item.filename.replace("\\", "/") == "backend/config.py":
                check(NEW.encode() in body, "versión del paquete")
                body = body.replace(NEW.encode(), version.encode())
            b.writestr(item, body)


def check_launcher(package, source):
    """Al poner el destino, el lanzador no pierde las tildes (D-138)."""
    want = source.read_text(encoding="utf-8").replace("__NEVERRED_BUILD_SINK__", SINK)
    want = want.replace("__NEVERRED_BUILD_TOKEN__", "").rstrip()
    with zipfile.ZipFile(str(package)) as z:
        found = [z.read(n).decode("utf-8-sig").replace("\r\n", "\n").rstrip()
                 for n in z.namelist() if n.replace("\\", "/").split("/")[-1] == "launcher.py"]
    check(found == [want, want], "el lanzador empaquetado es el del código")


def windows(release, src, key, wrong_key):
    dist = src / "dist/windows"
    keep = WORK / "paquetes"
    keep.mkdir()
    for version in (OLD, NEW):
        say("Construir %s" % version)
        set_version(src, version)
        run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             src / "packaging/windows/build.ps1", "-Version", version, "-SinkUrl", SINK])
        for f in list(dist.glob("*.zip")) + list(dist.glob("*.exe")):
            shutil.copy2(str(f), str(keep))
        check_launcher(keep / ("NeverRed-windows-%s-portable.zip" % version),
                       src / "packaging/windows/launcher.py")
    for suffix in ("", "-portable"):
        rezip(keep / ("NeverRed-windows-%s%s.zip" % (NEW, suffix)),
              keep / ("NeverRed-windows-%s%s.zip" % (NEXT, suffix)), NEXT)

    # Carpeta con espacios y tildes, como la de muchos usuarios.
    base = Path(os.environ["LOCALAPPDATA"]) / "Íñigo Peña"
    data = Path(os.environ["APPDATA"]) / "NeverRed"
    for kind, suffix in (("instalador", ""), ("portable", "-portable")):
        say("Windows, %s: instalar la %s" % (kind, OLD))
        shutil.rmtree(str(data), ignore_errors=True)
        root = base / ("NeverRed " + kind)
        if suffix:
            with zipfile.ZipFile(str(keep / ("NeverRed-windows-%s-portable.zip" % OLD))) as z:
                z.extractall(str(root))
        else:
            run([keep / ("NeverRed-setup-%s.exe" % OLD), "/VERYSILENT", "/SUPPRESSMSGBOXES",
                 "/NORESTART", "/DIR=%s" % root])
        if not suffix:
            # El resto de la prueba responde por el usuario: aquí se abre de
            # verdad el diálogo del actualizador, que se cierra solo.
            say("Windows: el diálogo de actualización se abre")
            notes = WORK / "notas.txt"
            notes.write_text("## Novedades\nVersión «v» & <b>", encoding="utf-8")
            shown = subprocess.run([str(root / "NeverRed-Update.exe"), "--dialog", NEW, str(notes), OLD],
                                   env=dict(os.environ, NEVERRED_DIALOG_TIMEOUT_MS="3000"),
                                   stdout=subprocess.PIPE, timeout=90).stdout
            check(shown.strip() == b"later", "el diálogo se abre y se cierra solo")
        app = App(free_port())
        env = dict(os.environ, PORT=str(app.port), NEVERRED_BROWSER="none",
                   NEVERRED_UPDATE_CHOICE="install")
        start = ["cmd", "/c", str(root / "NeverRed.bat")] if suffix else [str(root / "NeverRed.exe")]

        def launch(**extra):
            return subprocess.Popen(start, env=dict(env, **extra), cwd=str(WORK))

        def stop():
            # Cerrarlo antes de que el lanzador lo confirme parecería un fallo.
            pid, log = data / "server.pid", data / "update.log"
            until(lambda: pid.exists() and log.exists() and "arrancado pid=%s " % pid.read_text() in
                  log.read_text(encoding="utf-8", errors="replace"), "arranque confirmado", 30)
            if suffix:
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid.read_text().strip()],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["taskkill", "/F", "/T", "/IM", "NeverRed.exe"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            app.wait_stopped()
            time.sleep(2)

        def package(version):
            return [keep / ("NeverRed-windows-%s%s.zip" % (version, suffix))]
        try:
            launch(NEVERRED_NO_UPDATE="1")
            app.wait(OLD)
            app.fill()
            stop()

            say("Windows, %s: actualizar a la %s" % (kind, NEW))
            release.publish(NEW, package(NEW), key)
            launch()
            app.wait(NEW, 150)
            app.check_data()
            until(lambda: (data / ".update_ok").exists(), "actualización confirmada", 20)
            check(not [p for p in root.parent.iterdir() if "update-" in p.name], "sin restos de la antigua")
            consoles = subprocess.run(["powershell", "-NoProfile", "-Command",
                                       "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "
                                       "'cmd.exe' -and $_.CommandLine -like '*/K*NeverRed*' }).Count"], stdout=subprocess.PIPE).stdout
            check(consoles.strip() == b"0", "no queda ninguna consola abierta")
            if not suffix:
                check(list(root.glob("unins*.exe")), "conserva el desinstalador")
            stop()

            say("Windows, %s: una firma ajena no se instala" % kind)
            release.publish(NEXT, package(NEXT), wrong_key)
            launch()
            app.wait(NEW, 150)
            check("firma rechazada" in (data / "update.log").read_text(encoding="utf-8", errors="replace"),
                  "firma rechazada")
            stop()

            say("Windows, %s: si la carpeta está en uso se vuelve a la anterior" % kind)
            release.publish(NEXT, package(NEXT), key)
            with open(str(root / "index.html"), "rb"):
                launch()
                app.wait(NEW, 180)
                app.check_data()
            stop()
            say("Windows, %s: y la siguiente vez se actualiza" % kind)
            launch()
            app.wait(NEXT, 150)
            app.check_data()
            check(not [p for p in root.parent.iterdir() if "update-" in p.name], "sin restos de la antigua")
            stop()

            say("Windows, %s: puerto ocupado por otro programa" % kind)
            port = busy_port()
            proc = launch(PORT=str(port))
            until(lambda: str(port) in windows_notice(str(port)), "aparece un aviso que nombra el puerto", 60)
            proc.wait(30)

            if not suffix:
                say("Windows: desinstalar conserva los datos")
                run([next(root.glob("unins*.exe")), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
                until(lambda: not (root / "NeverRed.exe").exists(), "programa eliminado", 60)
                check((data / "neverred.db").exists(), "los datos siguen")
        except BaseException:
            for folder in (root.parent, data):
                print("--- %s: %s" % (folder, sorted(p.name for p in folder.iterdir())))
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | Where-Object Name -match "
                            "'NeverRed|cmd|ping|taskkill|py' | Format-List ProcessId, "
                            "ParentProcessId, Name, CommandLine"])
            for name in ("update.log", "server.log"):
                if (data / name).exists():
                    print("--- %s\n%s" % (name, (data / name).read_text(
                        encoding="utf-8", errors="replace")[-3000:]), flush=True)
            raise


# ---------- Linux ----------
def linux(release, src, key, wrong_key):
    built = {}
    for version in (OLD, NEW, NEXT):
        say("Construir %s" % version)
        set_version(src, version)
        run(["sh", "packaging/linux/build.sh", version], cwd=str(src))
        built[version] = src / "dist" / ("NeverRed-%s-x86_64.AppImage" % version)
    home = WORK / "casa"
    data = home / "datos" / "NeverRed"
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEVERRED_")}
    env.update(HOME=str(home), XDG_DATA_HOME=str(home / "datos"), NEVERRED_NO_BROWSER="1")

    def session(folder):
        shutil.rmtree(str(home), ignore_errors=True)
        apps = home / folder
        apps.mkdir(parents=True)
        icon = apps / "NeverRed.AppImage"
        shutil.copy2(str(built[OLD]), str(icon))
        icon.chmod(0o755)
        return apps, icon, App(free_port())

    def launch(icon, app, **extra):
        return subprocess.Popen([str(icon)], env=dict(env, PORT=str(app.port), **extra),
                                cwd=str(WORK), stdin=subprocess.DEVNULL)

    def stop(app):
        pid = data / "server.pid"
        if pid.exists():
            subprocess.run(["kill", pid.read_text().strip()])
        app.wait_stopped()
        time.sleep(2)
    try:
        for writable in (True, False):
            say("Linux: actualizar con la carpeta %s" % ("normal" if writable else "sin permiso de escritura"))
            apps, icon, app = session("Mis apps")
            launch(icon, app, NEVERRED_NO_UPDATE="1")
            app.wait(OLD)
            app.fill()
            stop(app)
            if not writable:
                apps.chmod(0o555)
            release.online = True
            release.publish(NEW, [built[NEW]], key)
            launch(icon, app)
            app.wait(NEW)
            app.check_data()
            until(lambda: (data / ".update_ok").exists(), "actualización confirmada", 30)
            stop(app)
            release.online = False
            launch(icon, app)
            app.wait(NEW)
            check(True, "la segunda apertura del mismo icono, sin red, abre la nueva")
            app.check_data()
            stop(app)
            if writable:
                check([p.name for p in apps.iterdir()] == ["NeverRed.AppImage"], "sin restos")
                release.online = True
                say("Linux: una firma ajena no se instala")
                release.publish(NEXT, [built[NEXT]], wrong_key)
                launch(icon, app)
                app.wait(NEW)
                stop(app)
                check((data / "aviso-fallo").exists(), "avisa de que no se pudo instalar")
                (data / "aviso-fallo").unlink()
                say("Linux: una versión antigua con firma válida no pasa por nueva")
                broken = WORK / built[NEXT].name
                shutil.copy2(str(built[OLD]), str(broken))
                release.publish(NEXT, [broken], key)
                launch(icon, app)
                app.wait(NEW)
                stop(app)
                check((data / "aviso-fallo").exists(), "avisa de que no se pudo instalar")
                check("dentro=%s remoto=v%s" % (OLD, NEXT) in (data / "update.log").read_text(),
                      "por la versión que lleva dentro")
                (data / "aviso-fallo").unlink()
                say("Linux: si la nueva no arranca se repone la anterior")
                broken.write_text("""#!/bin/sh
[ "${1:-}" = --appimage-extract ] || exit 1
mkdir squashfs-root && echo %s > squashfs-root/VERSION
""" % NEXT)
                release.publish(NEXT, [broken], key)
                launch(icon, app)
                app.wait(NEW)
                check((data / "aviso-fallo").exists(), "avisa de que la nueva no arrancó")
                app.check_data()
                stop(app)
            else:
                apps.chmod(0o755)

        say("Linux: puerto ocupado por otro programa, en un escritorio")
        apps, icon, app = session("Mis apps")
        app.port = busy_port()
        proc = launch(icon, app, NEVERRED_NO_UPDATE="1", NEVERRED_NO_BROWSER="0")

        def window():
            r = subprocess.run(["xdotool", "search", "--name", "^NeverRed$"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
            return r.stdout.split()
        until(window, "aparece la ventana del aviso", 60)
        subprocess.run(["pkill", "zenity"])
        check(proc.wait(30) == 1, "la app termina sin abrir el navegador")
    except BaseException:
        for name in ("update.log", "server.log"):
            if (data / name).exists():
                print("--- %s\n%s" % (name, (data / name).read_text(errors="replace")[-3000:]), flush=True)
        raise


def main():
    if os.environ.get("CI") != "true" or sys.argv[1:] not in (["windows"], ["linux"]):
        raise SystemExit("Instala y desinstala NeverRed: solo para una máquina desechable del CI.")
    if (sys.argv[1] == "windows") != WIN:
        raise SystemExit("Esta prueba necesita %s." % sys.argv[1])
    release = Release()
    key, pub = new_key("clave")
    wrong_key, _ = new_key("ajena")
    src = source_copy(pub, release.url)
    (windows if WIN else linux)(release, src, key, wrong_key)
    say("Actualización completa: correcta")


if __name__ == "__main__":
    main()
