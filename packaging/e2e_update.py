#!/usr/bin/env python3
"""Actualización completa con paquetes reales, en el CI (D-67, D-68, D-77 y U-19).

Construye dos versiones de prueba en una copia del código, firmadas con una clave
temporal, instala la primera y la actualiza desde un servidor local. En la copia
solo cambian la clave pública, la dirección de la release y la versión: todo lo
demás es lo que recibe el usuario. No usa la clave de firma del proyecto ni toca
GitHub.

Instala, desinstala y cierra NeverRed en el equipo donde corre, así que solo
funciona en una máquina desechable del CI:

    python packaging/e2e_update.py windows|linux|macos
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
OLD, NEW, NEXT = "9.0.0", "9.0.1", "9.0.2"
LICENSES = ("LICENSE", "AVISOS.md")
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


def picture(name, command):  # TEMPORAL: para ver las ventanas una vez (U-19)
    import base64
    time.sleep(1.5)
    shot = str(WORK / (name + ".jpg"))
    for args in command:
        subprocess.run([a.replace("SHOT", shot) for a in args])
    data = base64.b64encode(open(shot, "rb").read()).decode() if os.path.exists(shot) else ""
    for i in range(0, len(data), 2000):
        print("CAPTURA %s %s" % (name, data[i:i + 2000]), flush=True)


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
    for system in ("linux", "macos"):
        replace(src / "packaging" / system / "check-update.sh",
                "https://api.github.com/repos/$REPO/releases/latest", url + "latest")
    with open(str(sh), "a", encoding="utf-8", newline="\n") as f:
        f.write("\nask_tk() { echo install; }  # la prueba acepta la actualización\n")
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

    def call(self, method, path, body=None, headers=None, timeout=10):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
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

    def check_copies(self, disk):
        """Las copias automáticas, en otro disco (N-23)."""
        folder = Path(tempfile.mkdtemp(prefix="Copias ñ ", dir=str(disk)))
        st, saved = self.call("PUT", "/api/backups", {
            "enabled": True, "folder": str(folder), "current": LOGIN["password"]}, timeout=90)
        check(st == 200 and list(Path(saved["path"]).glob("neverred-*.db")), "copia hecha en %s" % folder)

    def wait(self, version, seconds=90):
        until(lambda: self.version() == version, "responde la %s" % version, seconds)

    def wait_stopped(self):
        until(lambda: self.version() is None, "detenida", 30)


def busy_port(port=0):
    """Otro programa, que no es NeverRed, en un puerto."""
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "4")
            self.end_headers()
            self.wfile.write(b"otro")

        def log_message(self, *args):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------- Windows ----------
def ventanas_temporal(keep, root):  # TEMPORAL
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    ps = ("Add-Type -Namespace N -Name W -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool SetProcessDPIAware();'; "
          "[void][N.W]::SetProcessDPIAware(); Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.SystemInformation]::VirtualScreen; "
          "$i=New-Object System.Drawing.Bitmap $b.Width,$b.Height; $g=[System.Drawing.Graphics]::FromImage($i); "
          "$g.CopyFromScreen($b.Left,$b.Top,0,0,$i.Size); $i.Save('SHOT',[System.Drawing.Imaging.ImageFormat]::Jpeg)")
    kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def name(h, f=u.GetClassNameW):
        b = ctypes.create_unicode_buffer(300)
        f(h, b, 300)
        return b.value

    def said(h):
        b = ctypes.create_unicode_buffer(2048)
        u.SendMessageW(h, 0x000D, 2048, b)
        return b.value

    def kids(h):
        out = []
        cb = kind(lambda c, _: out.append(c) or True)
        u.EnumChildWindows(h, cb, 0)
        return [c for c in out if u.IsWindowVisible(c)]

    def top(cls):
        out = []
        cb = kind(lambda c, _: (out.append(c) if name(c) == cls and u.IsWindowVisible(c) else None) or True)
        u.EnumWindows(cb, 0)
        return out[0] if out else 0

    def rect(h):
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def wizard(lang, tag):
        p = subprocess.Popen([str(keep / ("NeverRed-setup-%s.exe" % OLD)), "/LANG=" + lang, "/DIR=%s" % (WORK / "nada")])
        try:
            end = time.time() + 40
            while not top("TWizardForm") and time.time() < end:
                time.sleep(.3)
            h = top("TWizardForm")
            for page in (1, 2):
                time.sleep(1)
                print("TEMPORAL asistente", lang, page, ascii([said(c) for c in [h] + kids(h) if said(c)]), rect(h), "dpi", u.GetDpiForWindow(h), flush=True)
                picture("win%s%s%d" % (tag, lang, page), [["powershell", "-NoProfile", "-Command", ps]])
                buttons = sorted((c for c in kids(h) if name(c) == "TNewButton"), key=lambda c: rect(c)[0])
                low = max(rect(b)[3] for b in buttons)
                row = [b for b in buttons if abs(rect(b)[3] - low) < 6]
                u.PostMessageW(row[-2], 0x00F5, 0, 0)
        except Exception as e:
            print("TEMPORAL falla el asistente", lang, repr(e), flush=True)
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["taskkill", "/F", "/IM", "NeverRed-setup-%s.tmp" % OLD], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def dialog(tag):
        notes = WORK / "notas-t.txt"
        notes.write_text("## Novedades\nVersión «v» & <b>\n" + "Una línea de novedades algo más larga que las otras, para ver cómo se parte.\n" * 8, encoding="utf-8")
        p = subprocess.Popen([str(root / "NeverRed-Update.exe"), "--dialog", NEW, str(notes), OLD],
                             env=dict(os.environ, NEVERRED_DIALOG_TIMEOUT_MS="9000"), stdout=subprocess.DEVNULL)
        end = time.time() + 30
        while not top("TkTopLevel") and time.time() < end:
            time.sleep(.2)
        h = top("TkTopLevel")
        pid, aware = wintypes.DWORD(), ctypes.c_int(-1)
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        ph = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)
        ctypes.windll.shcore.GetProcessDpiAwareness(ph, ctypes.byref(aware))
        print("TEMPORAL diálogo", tag, rect(h), "dpi de la ventana", u.GetDpiForWindow(h), "conciencia", aware.value, flush=True)
        picture("win" + tag + "dialogo", [["powershell", "-NoProfile", "-Command", ps]])
        p.wait(30)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception as e:
        print("TEMPORAL conciencia", repr(e))
    print("TEMPORAL pantalla", u.GetSystemMetrics(0), u.GetSystemMetrics(1), "dpi", u.GetDpiForSystem(), flush=True)
    for lang in ("ja", "ru", "de", "gl", "zh"):
        wizard(lang, "a")
    dialog("a")
    subprocess.run(["powershell", "-NoProfile", "-Command", "Set-DisplayResolution -Width 1920 -Height 1080 -Force"])
    print("TEMPORAL al 150 %:", u.SystemParametersInfoW(0x009F, 2, None, 1), flush=True)
    time.sleep(3)
    f = ctypes.c_int()
    ctypes.windll.shcore.GetScaleFactorForMonitor(u.MonitorFromWindow(0, 1), ctypes.byref(f))
    print("TEMPORAL pantalla", u.GetSystemMetrics(0), u.GetSystemMetrics(1), "escala", f.value, flush=True)
    dialog("b")
    for lang in ("de", "ja"):
        wizard(lang, "b")
    u.SystemParametersInfoW(0x009F, 0, None, 1)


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
        def check_licenses():
            names = LICENSES + (() if suffix else ("LICENSE-Python.txt",))
            check(all((root / n).exists() for n in names), "lleva la licencia y los avisos")
        check_licenses()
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
            try:  # TEMPORAL
                ventanas_temporal(keep, root)
            except Exception as e:
                print("TEMPORAL falla", repr(e), flush=True)
        app = App(free_port())
        env = dict(os.environ, PORT=str(app.port), NEVERRED_BROWSER="none",
                   NEVERRED_UPDATE_CHOICE="install")
        start = ["cmd", "/c", str(root / "NeverRed.bat")] if suffix else [str(root / "NeverRed.exe")]

        def launch(**extra):
            return subprocess.Popen(start, env=dict(env, **extra), cwd=str(WORK))

        def stop(by_hand=False):
            # Cerrarlo antes de que el lanzador lo confirme parecería un fallo.
            pid, log = data / "server.pid", data / "update.log"
            until(lambda: pid.exists() and log.exists() and "arrancado pid=%s " % pid.read_text() in
                  log.read_text(encoding="utf-8", errors="replace"), "arranque confirmado", 30)
            if by_hand:
                said = [subprocess.run(["cmd", "/c", str(root / "NeverRed-stop.bat")], stdout=subprocess.PIPE).stdout
                        for _ in range(2)]
                print("TEMPORAL", said)
                check(b"detenido" in said[0] and b"no estaba en marcha" in said[1], "NeverRed-stop.bat lo dice")
                app.wait_stopped()
                check(not pid.exists(), "y no deja el PID")
                until(lambda: subprocess.run(["powershell", "-NoProfile", "-Command",
                                              "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'py*' "
                                              "-and $_.CommandLine -like '*launcher.py*' }).Count"],
                                             stdout=subprocess.PIPE).stdout.strip() == b"0", "ni el lanzador", 30)
                return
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
            app.check_copies(ROOT.anchor)  # el código está en D: y la app, en C:
            stop()

            say("Windows, %s: actualizar a la %s" % (kind, NEW))
            release.publish(NEW, package(NEW), key)
            launch()
            app.wait(NEW, 150)
            app.check_data()
            until(lambda: (data / ".update_ok").exists(), "actualización confirmada", 20)
            check(not [p for p in root.parent.iterdir() if "update-" in p.name], "sin restos de la antigua")
            check_licenses()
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
            stop(by_hand=bool(suffix))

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

    def window(name):
        """Espera a una ventana de zenity, la cierra y devuelve lo que dice."""
        until(lambda: subprocess.run(["xdotool", "search", "--name", name], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL).stdout.split(), "aparece la ventana del aviso", 60)
        picture("linux%d" % time.monotonic(), [["import", "-window", "root", "-quality", "60", "SHOT"]])
        text = subprocess.run(["ps", "-C", "zenity", "-o", "args="], stdout=subprocess.PIPE).stdout.decode("utf-8")
        subprocess.run(["pkill", "zenity"])
        return text

    def notice():
        check("No se ha podido instalar la versión %s. Sigues con la %s" % (NEXT, NEW)
              in window("Actualizaci.+n de NeverRed"), "dice que no se ha podido instalar")
    try:
        for writable in (True, False):
            say("Linux: actualizar con la carpeta %s" % ("normal" if writable else "sin permiso de escritura"))
            apps, icon, app = session("Mis apps")
            launch(icon, app, NEVERRED_NO_UPDATE="1")
            app.wait(OLD)
            app.fill()
            app.check_copies("/dev/shm")  # otro sistema de archivos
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
                notice()
                app.wait(NEW)
                stop(app)
                say("Linux: una versión antigua con firma válida no pasa por nueva")
                broken = WORK / built[NEXT].name
                shutil.copy2(str(built[OLD]), str(broken))
                release.publish(NEXT, [broken], key)
                launch(icon, app)
                notice()
                app.wait(NEW)
                stop(app)
                check("dentro=%s remoto=v%s" % (OLD, NEXT) in (data / "update.log").read_text(),
                      "por la versión que lleva dentro")
                say("Linux: si la nueva no arranca se repone la anterior")
                broken.write_text("""#!/bin/sh
[ "${1:-}" = --appimage-extract ] || exit 1
mkdir squashfs-root && echo %s > squashfs-root/VERSION
""" % NEXT)
                release.publish(NEXT, [broken], key)
                launch(icon, app)
                notice()
                app.wait(NEW)
                app.check_data()
                stop(app)
            else:
                apps.chmod(0o755)

        say("Linux: puerto ocupado por otro programa, en un escritorio")
        apps, icon, app = session("Mis apps")
        app.port = busy_port()
        proc = launch(icon, app, NEVERRED_NO_UPDATE="1", NEVERRED_NO_BROWSER="0")
        check(str(app.port) in window("^NeverRed$"), "nombra el puerto")
        check(proc.wait(30) == 1, "la app termina sin abrir el navegador")
    except BaseException:
        for name in ("update.log", "server.log"):
            if (data / name).exists():
                print("--- %s\n%s" % (name, (data / name).read_text(errors="replace")[-3000:]), flush=True)
        raise


# ---------- macOS ----------
# Las ventanas de NeverRed las abre osascript. Con el permiso de accesibilidad que tiene el CI, se
# busca la que dice `wanted` y se pulsa su botón `label` o, sin él, el primero.
PRESS = """
on run {wanted, label}
  tell application "System Events"
    repeat with p in (every process whose name is "osascript")
      repeat with w in (every window of p)
        set said to (name of w) as text
        repeat with t in (every static text of w)
          set said to said & linefeed & ((value of t) as text)
        end repeat
        if said contains wanted then
          if label is "" then
            click button 1 of w
          else
            click button label of w
          end if
          return said
        end if
      end repeat
    end repeat
  end tell
  return ""
end run"""


class MacApp(App):
    """Se abre como desde el Finder, así que el puerto lo elige ella."""

    def __init__(self, data):
        self.data, self.cookie = data, ""

    @property
    def port(self):
        try:
            return int((self.data / "server.port").read_text())
        except (OSError, ValueError):
            return 0


def osascript(script, *args):
    r = subprocess.run(["osascript", "-e", script] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.stdout.decode("utf-8").strip() or (r.stderr and "error: " + r.stderr.decode("utf-8").strip()) or ""


def macos(release, src, key, wrong_key):
    built = {}
    for version in (OLD, NEW, NEXT):
        say("Construir %s" % version)
        set_version(src, version)
        run(["sh", "packaging/macos/build.sh", version], cwd=str(src))
        built[version] = src / "dist" / ("NeverRed-macOS-%s.dmg" % version)
    run(["defaults", "write", "-g", "AppleLanguages", "-array", "es-ES"])
    apps = Path.home() / "Íñigo Peña"
    icon = apps / "NeverRed.app"
    data = Path.home() / "Library/Application Support/NeverRed"
    app, seen = MacApp(data), []

    def launch():
        run(["open", icon])

    def closed():
        return subprocess.run(["pgrep", "-f", "NeverRed.app/Contents/MacOS/NeverRed"],
                              stdout=subprocess.DEVNULL).returncode != 0

    def stop():
        subprocess.run(["kill", (data / "server.pid").read_text().strip()])
        app.wait_stopped()
        until(closed, "la app se cierra", 30)

    def press(wanted, label=""):
        def done():
            seen[:] = [osascript(PRESS, wanted, label)]
            return wanted in seen[0] and not seen[0].startswith("error: ")
        look = PRESS.replace("click button", "-- click button")
        until(lambda: wanted in osascript(look, wanted, label), "a la vista: «%s»" % wanted, 60)
        picture("macos%d" % time.monotonic(), [["screencapture", "-x", "-t", "jpg", "SHOT"],
                                               ["sips", "-Z", "1300", "-s", "formatOptions", "50", "SHOT"]])
        until(done, "ventana: «%s»" % wanted, 60)

    def mounted(image, name):
        run(["hdiutil", "attach", "-quiet", "-nobrowse", image])
        return Path("/Volumes") / name
    try:
        say("macOS: instalar la %s" % OLD)
        disk = mounted(built[OLD], "NeverRed")
        apps.mkdir()
        run(["cp", "-R", disk / "NeverRed.app", apps])
        run(["hdiutil", "detach", "-quiet", disk])
        check(all((icon / "Contents/Resources/app" / n).exists() for n in LICENSES), "lleva la licencia y los avisos")
        release.online = False
        launch()
        app.wait(OLD)
        app.fill()
        # Un disco externo con el formato habitual, que se desconecta de golpe.
        run(["hdiutil", "create", "-quiet", "-size", "60m", "-fs", "ExFAT", "-volname", "Externo", WORK / "externo.dmg"])
        disk = mounted(WORK / "externo.dmg", "Externo")
        def mira():  # TEMPORAL
            for i in range(5):
                time.sleep(4)
                print("TEMPORAL ventanas", i, osascript('tell application "System Events" to get {name, name of windows} of (every process whose (count of windows) > 0)')[:600], flush=True)
                picture("disco%d" % i, [["screencapture", "-x", "-t", "jpg", "SHOT"], ["sips", "-Z", "1300", "-s", "formatOptions", "50", "SHOT"]])
        threading.Thread(target=mira, daemon=True).start()
        t0 = time.time()
        shutil.copy2(str(data / "neverred.db"), str(WORK / "n.db"))
        subprocess.run([sys.executable, str(ROOT / "backend/backup.py"), "--db", str(WORK / "n.db"), "--dest", str(disk / "directa")])
        print("TEMPORAL copia directa: %.1f s" % (time.time() - t0), flush=True)
        t0 = time.time()
        app.check_copies(disk)
        print("TEMPORAL copia de la app: %.1f s" % (time.time() - t0), flush=True)
        print("TEMPORAL TCC", subprocess.run(["log", "show", "--last", "2m", "--style", "compact", "--predicate",
              'process == "tccd" AND (eventMessage CONTAINS[c] "Removable" OR eventMessage CONTAINS "SystemPolicy")'],
              stdout=subprocess.PIPE).stdout.decode("utf-8", "replace")[-6000:], flush=True)
        until(lambda: subprocess.run(["hdiutil", "detach", "-quiet", "-force", str(disk)]).returncode == 0,
              "disco desconectado", 30)  # recién escrito, a veces macOS dice que está ocupado
        check(app.call("GET", "/api/backups")[1]["problem"] == "missing" and not disk.exists(),
              "sin el disco, avisa y no crea nada en su sitio")
        stop()

        say("macOS: actualizar a la %s" % NEW)
        release.online = True
        release.publish(NEW, [built[NEW]], key)
        launch()
        press("NeverRed %s disponible (tienes la %s)" % (NEW, OLD), "Instalar")
        app.wait(NEW)
        app.check_data()
        check([p.name for p in apps.iterdir()] == ["NeverRed.app"], "sin restos de la antigua")
        stop()

        broken = WORK / built[NEXT].name
        shutil.copy2(str(built[OLD]), str(broken))
        for title, package, signer, mode in (
                ("una firma ajena no se instala", built[NEXT], wrong_key, 0o755),
                ("una versión antigua con firma válida no pasa por nueva", broken, key, 0o755),
                ("en una carpeta sin permiso de escritura no se puede", built[NEXT], key, 0o555)):
            say("macOS: " + title)
            release.publish(NEXT, [package], signer)
            apps.chmod(mode)
            launch()
            press("NeverRed %s disponible (tienes la %s)" % (NEXT, NEW), "Instalar")
            press("No se ha podido instalar la versión %s. Sigues con la %s" % (NEXT, NEW))
            apps.chmod(0o755)
            app.wait(NEW)
            app.check_data()
            check([p.name for p in apps.iterdir()] == ["NeverRed.app"], "sin restos")
            stop()

        say("macOS: con la pestaña oculta en Safari, la app sigue (D-113)")
        release.online = False
        tell = 'tell application "Safari" to '
        osascript(tell + "close every window")
        launch()
        app.wait(NEW)
        tab = '(first tab of front window whose URL starts with "http://127.0.0.1:%d")' % app.port
        until(lambda: "Entrar" in osascript(tell + "get text of " + tab), "Safari abre la app", 60)
        osascript(tell + "set current tab of front window to (make new tab at end of tabs of front window "
                         "with properties {URL:\"about:blank\"})")
        time.sleep(150)  # más que el plazo de una pestaña visible (VISIBLE_TIMEOUT)
        check(osascript(tell + "get visible of " + tab) == "false", "la pestaña está oculta")
        check(app.version() == NEW, "sigue en marcha")
        osascript(tell + "set current tab of front window to " + tab)
        check("Entrar" in osascript(tell + "get text of " + tab), "y al volver, ahí está")
        osascript(tell + "close " + tab)
        until(lambda: app.version() is None and closed(), "se cierra sola al cerrar la pestaña", 60)

        say("macOS: puertos ocupados por otros programas")
        for port in range(8000, 8010):
            busy_port(port)
        launch()
        press("Puede que otro programa esté usando el puerto 8000-8009")
        until(closed, "la app termina", 30)
    except BaseException:
        print("--- ventana: %s\n--- %s: %s" % (seen, apps, [p.name for p in apps.glob("*")]))
        print(osascript('tell application "System Events" to get entire contents of windows of '
                        '(every process whose background only is false)'))
        for name in ("update.log", "server.log"):
            if (data / name).exists():
                print("--- %s\n%s" % (name, (data / name).read_text(errors="replace")[-3000:]), flush=True)
        raise


SYSTEMS = {"windows": ("win32", windows), "linux": ("linux", linux), "macos": ("darwin", macos)}


def main():
    name = sys.argv[1] if len(sys.argv) == 2 else ""
    if os.environ.get("CI") != "true" or name not in SYSTEMS:
        raise SystemExit("Instala y desinstala NeverRed: solo para una máquina desechable del CI.")
    platform, test = SYSTEMS[name]
    if sys.platform != platform:
        raise SystemExit("Esta prueba necesita %s." % name)
    release = Release()
    key, pub = new_key("clave")
    wrong_key, _ = new_key("ajena")
    src = source_copy(pub, release.url)
    test(release, src, key, wrong_key)
    say("Actualización completa: correcta")


if __name__ == "__main__":
    main()
