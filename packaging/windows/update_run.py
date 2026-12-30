"""NeverRed — actualizador de Windows (equivalente a check-update.sh + update-common.sh).

Uso (invocado por launcher.py, no a mano):
  update_run.py --check [--root DIR] [--data DIR]
  update_run.py --dialog REMOTA FICHERO-NOTAS [local]

Salidas (como el bash):
  0  = seguir con el arranque normal
  42 = actualización instalada: la nueva versión ya se reabrió sola

Flujo del intercambio (Windows no permite tocar un .exe en ejecución, y un
directorio con un .exe abierto tampoco se renombra):
  1. Descarga el ZIP firmado y lo comprueba con ssh-keygen -Y verify.
  2. Lo extrae en un directorio a HERMANA de la instalación (nunca dentro),
     valida la versión y escribe el fichero update.cmd al directorio de datos.
  3. Lanza ese .cmd desvinculado y sale (42). El launcher sale y el .cmd,
     ya sin nada bloqueado: para el servidor por PID, renombra la vieja
     instalación a *.update-old, pone la nueva, verifica, relanza y se borra.
  Todo con vuelta atrás: si el intercambio falla, la instalación actual queda
  intacta y el siguiente arranque reintentará la oferta.
"""
import json
import ntpath
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
import zipfile

REPO = "emilio-devesa/NeverRed"
# Clave pública de release: solo se instala lo firmado con su privada
# (packaging/release-key, fuera del repo). Sin firma válida no hay update.
RELEASE_PUBKEY = ("ssh-ed25519 "
                  "AAAAC3NzaC1lZDI1NTE5AAAAIBXSqPW7x7HSHNj8akFRTv2dX7dUq1ZGnxwO5x3yRkCM")
SIGN_ID = "neverred-release"
SIGN_NS = "neverred-update"
UPDATED_EXIT = 42

# ── Helpers compartidos con launcher.py ────────────────────────────────
# app_root/data_dir/ulog vivían por partida doble (launcher.py y aquí).
# Ahora la fuente es launcher.py; queda un respaldo local mínimo para el
# caso improbable de que el import falle (p. ej. un empaquetado que no
# embeba launcher en el exe del actualizador).
try:
    import launcher as _launcher
except ImportError:  # pragma: no cover - solo en empaquetados recortados
    _launcher = None


def data_dir():
    """Igual que launcher.data_dir (con gancho NEVERRED_APPDATA_DATA)."""
    if _launcher is not None:
        return _launcher.data_dir()
    if os.environ.get("NEVERRED_APPDATA_DATA"):
        return os.environ["NEVERRED_APPDATA_DATA"]
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "NeverRed")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/NeverRed")
    return os.path.expanduser("~/.local/share/NeverRed")


def app_root():
    """Igual que launcher.app_root, con el gancho NEVERRED_APPDATA_ROOT."""
    if os.environ.get("NEVERRED_APPDATA_ROOT"):
        return os.environ["NEVERRED_APPDATA_ROOT"]
    if _launcher is not None:
        return _launcher.app_root()
    return os.path.dirname(os.path.abspath(__file__))


def text(key, **values):
    """Igual que launcher.text."""
    return _launcher.text(key, **values) if _launcher is not None else key


def parse_args(argv):
    root, data, args = None, None, []
    it = iter(argv)
    for a in it:
        if a == "--root":
            root = next(it, None)
        elif a == "--data":
            data = next(it, None)
        else:
            args.append(a)
    return root, data, args


def ulog(data, msg):
    """Igual que launcher.ulog (log con cola de 200 líneas)."""
    if _launcher is not None:
        return _launcher.ulog(data, msg)
    try:
        os.makedirs(data, exist_ok=True)
        log = os.path.join(data, "update.log")
        # %F no existe en el strftime de Windows: fecha completa explícita.
        with open(log, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
        with open(log, encoding="utf-8", errors="replace") as f:
            tail = f.readlines()[-200:]
        tmp = log + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(tail)
        os.replace(tmp, log)
    except OSError:
        pass


# ---------- utilidades de release (paridad con update-common.sh) ----------

def version_newer(remote, local):
    def v(s):
        return [int(x) for x in s.lstrip("v").split(".") if x.isdigit()]
    return v(remote) > v(local)


def plain_version(tag):
    """Versión sin la «v» de la etiqueta: es como la escribe backend/config.py."""
    tag = str(tag or "").strip()
    return tag[1:] if tag[:1] in ("v", "V") else tag


def read_installed_version(root):
    path = os.path.join(root, "backend", "config.py")
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'"NEVERRED_VERSION",\s*"([0-9][0-9.]*)"', f.read())
        return m.group(1) if m else "0.0.0"
    except OSError:
        return "0.0.0"


def ca_context():
    """Contexto TLS con CAs razonables.

    En Windows moderno el almacén del sistema basta. En XP (y Python viejo) el
    almacén carece de los roots TLS actuales (p. ej. los de api.github.com), y
    la verificación fallaría cerrada; si existe un cacert.pem junto al exe o en
    la raíz del portable se usa. Sin bundle y sin almacén válido: falla cerrado,
    como todo el resto del flujo. NEVERRED_CA fuerza una ruta de bundle."""
    candidates = []
    env = os.environ.get("NEVERRED_CA")
    if env:
        candidates.append(env)
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(
            os.path.dirname(os.path.abspath(sys.executable)), "cacert.pem"))
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        candidates.append(os.path.join(here, "cacert.pem"))
        candidates.append(os.path.join(here, os.pardir, os.pardir, "cacert.pem"))
    for path in candidates:
        try:
            if path and os.path.isfile(path):
                return ssl.create_default_context(cafile=path)
        except (OSError, ssl.SSLError):
            continue  # bundle ilegible o inválido: se prueba el siguiente
    return None  # urllib usará el almacén del sistema (o fallará cerrado)


MAX_PACKAGE = 200 * 1024 * 1024  # el ZIP pesa 24 MB
MAX_SMALL = 2 * 1024 * 1024      # la respuesta de GitHub y la firma
DOWNLOAD_SECONDS = 600           # 24 MB a 40 KB/s; con menos, una conexión lenta no acaba


def read_chunks(url, limit, seconds, wait=30):
    """Trozos de una descarga, con tope de tamaño y de tiempo total (D-126).
    `read1` devuelve lo que haya llegado: `read` espera a llenar el trozo, y una
    respuesta a cuentagotas no acababa nunca."""
    end = time.monotonic() + seconds
    total = 0
    with urllib.request.urlopen(url, timeout=wait, context=ca_context()) as r:
        size = r.headers.get("Content-Length") or ""
        # Se cuenta lo que falta: si no, tras el último trozo se esperaría al cierre.
        while not size.isdigit() or total < int(size):
            chunk = r.read1(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError("la descarga pesa demasiado")
            if time.monotonic() > end:
                raise TimeoutError("la descarga no ha terminado a tiempo")
            yield chunk


def fetch_latest_release():
    req = urllib.request.Request(
        "https://api.github.com/repos/%s/releases/latest" % REPO,
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "NeverRed-Windows-Update"})
    # Plazo corto: la app no se abre hasta que esto termina (U-50).
    return json.loads(b"".join(read_chunks(req, MAX_SMALL, 6, 3)).decode("utf-8"))


def plain_notes(md, limit=1500):
    """Notas de la release (Markdown) en texto llano para los diálogos.
    Misma función en update-common.sh: la prueba las compara."""
    md = re.split(r"(?m)^##\s*Descargar", md.replace("\r\n", "\n").replace("\r", "\n"))[0]
    out, joinable, code = [], False, False
    for line in md.split("\n"):
        s = line.strip()
        if s.startswith("```"):
            code, joinable = not code, False
            continue
        if not s:
            if out and out[-1]:
                out.append("")
            joinable = False
            continue
        item = re.match(r"[-*+]\s+", s)
        if code:
            out.append(line.rstrip())
        elif s.startswith("#"):
            out += [s.lstrip("#").strip(), ""]
            joinable = False
        elif item:
            out.append("\u2022 " + s[item.end():])
            joinable = True
        elif joinable:
            out[-1] += " " + s
        else:
            out.append(s)
            joinable = True
    text = "\n".join(out).strip()
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text).replace("**", "").replace("__", "")
    text = re.sub(r"(?<![\w*])\*(\S[^*\n]*?)\*(?!\w)", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip() + "\u2026"
    return text


def release_eval(rel, asset_hint_on_windows):
    """Selección del activo de la release.
    Con .exe instalado se busca el ZIP del exe (sin 'portable'); si corre la
    variante portable, el -portable. Devuelve (tag, url_asset, url_sig, notas)."""
    tag = str(rel.get("tag_name") or "")
    assets = [str(a.get("browser_download_url") or "")
              for a in rel.get("assets", [])]
    names = [u.rsplit("/", 1)[-1] for u in assets]

    def pick(pred):
        cands = [u for u, n in zip(assets, names) if pred(n, u)]
        return cands[-1] if cands else ""
    exe_mode = asset_hint_on_windows
    if exe_mode:
        asset = pick(lambda n, u: n.startswith("NeverRed-windows-")
                     and n.endswith(".zip") and "portable" not in n)
    else:
        asset = pick(lambda n, u: n.startswith("NeverRed-windows-")
                     and n.endswith("-portable.zip"))
    if not asset:
        return tag, "", "", ""
    sig = pick(lambda n, u: u == asset + ".sig")
    body = plain_notes(str(rel.get("body") or ""))
    return tag, asset, sig, body


def verify_sig(data, file_path, sig_url):
    """Comprobación de firma con el ssh-keygen de serie (OpenSSH >= 8.9).
    Falla cerrado como update-common.sh: sin ssh-keygen o sin firma no hay update."""
    if not sig_url:
        return False
    if shutil.which("ssh-keygen") is None:
        ulog(data, "ssh-keygen no disponible (se necesita OpenSSH >= 8.9)")
        return False
    sig = os.path.join(data, ".%s.sig" % os.path.basename(file_path))
    try:
        body = b"".join(read_chunks(sig_url, MAX_SMALL, 60))
        with open(sig, "wb") as f:
            f.write(body)
    except Exception as e:
        ulog(data, "descarga de firma falló: %s" % e)
        try:
            os.remove(sig)
        except OSError:
            pass
        return False
    allow = os.path.join(data, ".allowed_signers")
    try:
        with open(allow, "w", encoding="utf-8") as f:
            f.write("%s %s\n" % (SIGN_ID, RELEASE_PUBKEY))
        with open(file_path, "rb") as stdin:
            proc = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", allow,
                 "-I", SIGN_ID, "-n", SIGN_NS, "-s", sig],
                stdin=stdin, capture_output=True)
        if proc.returncode == 0:
            return True
        ulog(data, "firma rechazada: %s" % proc.stderr.decode("utf-8", "replace").strip())
        return False
    except OSError as e:
        ulog(data, "verificación falló: %s" % e)
        return False
    finally:
        for p in (sig, allow):
            try:
                os.remove(p)
            except OSError:
                pass


def is_skipped(data, remote):
    try:
        with open(os.path.join(data, "skipped_version"), encoding="utf-8") as f:
            # Hasta la 2.9.2 se guardaba la etiqueta, con la «v».
            return plain_version(f.read()) == plain_version(remote)
    except OSError:
        return False


def mark_skipped(data, remote):
    try:
        os.makedirs(data, exist_ok=True)
        with open(os.path.join(data, "skipped_version"), "w", encoding="utf-8") as f:
            f.write(remote)
    except OSError:
        pass


def unskip_if_failed_swap(data, local):
    """True si el intercambio anterior no llegó a instalarse. Borra la marca de
    «omitido» para que la versión vuelva a ofrecerse.

    update.cmd quita `.update_pending` al terminar bien. Se compara la versión
    que anota, y no `.update_ok`: ese puede ser de una actualización anterior y
    daría por bueno el fallo (D-83)."""
    pend = os.path.join(data, ".update_pending")
    try:
        with open(pend, encoding="utf-8") as f:
            fields = f.read().split("|")
    except OSError:
        return False
    failed = len(fields) == 6 and plain_version(fields[5]) != local
    if failed:
        ulog(data, "intercambio anterior no concluido: se volverá a ofrecer la %s" % fields[5])
    # Windows no deja borrar un fichero abierto: aquí ya está cerrado.
    for path in (pend,) + ((os.path.join(data, "skipped_version"),)
                           if failed and is_skipped(data, fields[5]) else ()):
        try:
            os.remove(path)
        except OSError:
            pass
    return failed


def download(url, dest):
    with open(dest, "wb") as out:
        for chunk in read_chunks(url, MAX_PACKAGE, DOWNLOAD_SECONDS):
            out.write(chunk)
        return out.tell()


def extract_zip(zip_path, stage):
    """Extrae si y solo si el árbol contiene lo mínimo vital en la raíz."""
    lite = {"NeverRed.exe", "backend", "launcher.py", "NeverRed.bat"}
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        if any(n.startswith("/") or ".." in n for n in names):
            raise ValueError("zip con rutas peligrosas")
        mk = {n.split("/")[0] for n in names if n}
        if not (mk & lite):
            raise ValueError("zip no reconoce estructura de NeverRed")
        z.extractall(stage)
    for root_, dirs, files in os.walk(stage):
        os.chmod(root_, 0o755)
    return stage


def valid_stage(stage, remote, wants_exe):
    if read_installed_version(stage) != remote:
        return False
    if wants_exe and not os.path.isfile(os.path.join(stage, "NeverRed.exe")):
        return False
    wants_rel = "NeverRed.exe" if wants_exe else "NeverRed.bat"
    if not os.path.isfile(os.path.join(stage, wants_rel)):
        return False
    if not os.path.isfile(os.path.join(stage, "backend", "server.py")):
        return False
    return True


def build_update_cmd(target, old, stage, data, relauncher, remote):
    """Genera el .cmd que hace el swap sin dejar la instalación a medias:
    1) para el servidor (PID del pidfile), 2) renombra la instalación actual
    a un directorio oculto hermano (`ren` en cmd exige solo el nombre, no ruta),
    3) mueve la nueva a la ruta original, 4) verifica `.update_version` y
    relanza, 5) borra la vieja y el propio .cmd. Con vuelta atrás en 3) y 4).

    El launcher y el actualizador pueden tardar en cerrarse y mientras tanto
    Windows no deja renombrar su carpeta: el paso 2 se reintenta 20 veces. Si
    algo falla se reabre la versión anterior. El desinstalador de Inno Setup
    (unins*) no viaja en el ZIP, así que se conserva el de la instalación."""
    oldname = os.path.basename(old)
    cmd = os.path.join(data, "update.cmd")
    os.makedirs(data, exist_ok=True)
    # newline="": el texto ya lleva CRLF y no hay que traducirlo otra vez.
    with open(cmd, "w", encoding="utf-8", newline="") as f:
        f.write(
            "@echo off\r\n"
            "rem NeverRed — intercambio de actualización (creado por NeverRed-Update).\r\n"
            "rem Uso: update.cmd <target> <old> <new> <data> <relauncher> <version> <oldname>\r\n"
            'if x%~6==x exit /b 1\r\n'
            'if not exist "%~1" exit /b 1\r\n'
            'if not exist "%~3" exit /b 1\r\n'
            ":para_servidor\r\n"
            'if not exist "%~4\\server.pid" goto sin_pid\r\n'
            'set /p PID=<"%~4\\server.pid"\r\n'
            'taskkill /PID %PID% /T /F >nul 2>&1\r\n'
            'ping -n 3 127.0.0.1 >nul\r\n'
            'del "%~4\\server.pid" >nul 2>&1\r\n'
            ":sin_pid\r\n"
            'if exist "%~2" rmdir /s /q "%~2"\r\n'
            "set INTENTOS=0\r\n"
            ":aparta\r\n"
            'ren "%~1" "%~7" >nul 2>&1\r\n'
            "if not errorlevel 1 goto apartada\r\n"
            "set /a INTENTOS+=1\r\n"
            "if %INTENTOS% GEQ 20 (\r\n"
            '  >>"%~4\\update.log" echo %date% %time% fallo ren a update-old\r\n'
            "  goto reabre\r\n"
            ")\r\n"
            "ping -n 2 127.0.0.1 >nul\r\n"
            "goto aparta\r\n"
            ":apartada\r\n"
            'move "%~3" "%~1" >nul 2>&1\r\n'
            'if errorlevel 1 (\r\n'
            '  >>"%~4\\update.log" echo %date% %time% fallo move nueva\r\n'
            '  ren "%~2" "%~nx1"\r\n'
            "  goto reabre\r\n"
            ")\r\n"
            'if not exist "%~1\\.update_version" (\r\n'
            '  >>"%~4\\update.log" echo %date% %time% verificacion ausente\r\n'
            '  rmdir /s /q "%~1"\r\n'
            '  ren "%~2" "%~nx1"\r\n'
            "  goto reabre\r\n"
            ")\r\n"
            'set /p INST=<"%~1\\.update_version"\r\n'
            'if not "%INST%"=="%~6" (\r\n'
            '  >>"%~4\\update.log" echo %date% %time% copia no verificada %INST%\r\n'
            '  rmdir /s /q "%~1"\r\n'
            '  ren "%~2" "%~nx1"\r\n'
            "  goto reabre\r\n"
            ")\r\n"
            'if exist "%~2\\unins*" copy /y "%~2\\unins*" "%~1\\" >nul 2>&1\r\n'
            # Windows puede retener un momento algún fichero de la versión antigua
            # (antivirus, un proceso que se cierra): sin reintentos quedaba ahí
            # hasta la siguiente actualización.
            "set INTENTOS=0\r\n"
            ":limpia\r\n"
            'rmdir /s /q "%~2" >nul 2>&1\r\n'
            'if not exist "%~2" goto limpiada\r\n'
            "set /a INTENTOS+=1\r\n"
            "if %INTENTOS% GEQ 10 goto limpiada\r\n"
            "ping -n 2 127.0.0.1 >nul\r\n"
            "goto limpia\r\n"
            ":limpiada\r\n"
            'del "%~1\\.update_version" >nul 2>&1\r\n'
            '>>"%~4\\update.log" echo %date% %time% instalada %~6\r\n'
            '>"%~4\\.update_ok" echo %~6\r\n'
            'del "%~4\\.update_pending" >nul 2>&1\r\n'
            ":reabre\r\n"
            # `start` abre los .bat con `cmd /K`: esa consola se quedaba abierta
            # con la carpeta de la app en uso y bloqueaba la siguiente
            # actualización del portable (D-84).
            'if /i "%~x5"==".bat" start "" /min /d "%~1" cmd /d /c "%~5"\r\n'
            'if /i not "%~x5"==".bat" start "" "%~1\\%~5"\r\n'
            '(goto) 2>nul & del "%~f0"\r\n'
        )
    return cmd


def stage_relauncher(stage):
    """Qué reabrir tras el swap: el .exe si existe; si no, el .bat portable."""
    for n in ("NeverRed.exe", "NeverRed.bat"):
        if os.path.isfile(os.path.join(stage, n)):
            return n
    return None


def pendiente_marker(data, target, old, stage, relauncher, remote):
    try:
        with open(os.path.join(data, ".update_pending"), "w", encoding="utf-8") as f:
            f.write("%s|%s|%s|%s|%s|%s" % (target, old, stage, data,
                                           relauncher, remote))
    except OSError:
        pass


def swap_command(cmd, target, old, stage, data, relauncher, remote):
    """Línea de órdenes de update.cmd con sus siete argumentos.

    Van como argumentos y no escritos en el .cmd porque así viajan en Unicode:
    el fichero se leería en la página de códigos de la consola y una carpeta
    de usuario con tildes dejaría de existir. Con `/s`, cmd quita solo el
    primer y el último entrecomillado, y los interiores protegen los espacios."""
    args = (cmd, target, old, stage, data, relauncher, remote,
            ntpath.basename(old))
    return 'cmd /d /s /c "%s"' % " ".join('"%s"' % a for a in args)


def swap_and_relaunch(command, data):
    """Arranca update.cmd desvinculado y termina este proceso (el .cmd ya
    relanza la nueva; el launcher responde con 42 y sale)."""
    if os.name != "nt":
        ulog(data, "el swap real solo puede ejecutarse en Windows")
        return False
    # cwd fuera de la instalación: Windows no renombra una carpeta que es el
    # directorio de trabajo de un proceso, y este la heredaría del launcher.
    # CREATE_NO_WINDOW y no DETACHED_PROCESS: sin consola, cmd aborta después de
    # mover las carpetas y no reabre nada (D-67).
    subprocess.Popen(command, cwd=data,
                     creationflags=subprocess.CREATE_NO_WINDOW,
                     close_fds=True)
    return True


def do_check():
    root, data, extra = parse_args(sys.argv[1:])
    root = root or app_root()
    data = data or data_dir()
    root, data = os.path.abspath(root), os.path.abspath(data)
    if os.environ.get("NEVERRED_NO_UPDATE") == "1":
        return 0
    local = read_installed_version(root)
    stage = None
    ulog(data, "check: arranque (local=%s)" % local)
    try:
        rel = fetch_latest_release()
    except Exception as e:
        ulog(data, "sin red (%s; local=%s)" % (e, local))
        return 0
    wants_exe = os.path.isfile(os.path.join(root, "NeverRed.exe"))
    remote, asset, sig, notes = release_eval(rel, wants_exe)
    remote = plain_version(remote)  # en adelante, siempre sin la «v»
    ulog(data, "check: release leída (remota=%s asset=%s)" % (remote, "sí" if asset else "no"))
    if not remote or not asset:
        ulog(data, "sin activo de Windows para %s" % (remote or "?"))
        return 0
    try:
        os.makedirs(data, exist_ok=True)
    except OSError:
        return 0
    if unskip_if_failed_swap(data, local):
        # update.cmd acaba de reabrir la versión anterior: se explica y se ofrece
        # en la siguiente apertura, en vez de repetir el intento sin más.
        notify_failure(remote, local)
        return 0
    if is_skipped(data, remote) or not version_newer(remote, local):
        ulog(data, "al día (local=%s remota=%s)" % (local, remote))
        return 0
    ulog(data, "nueva %s (local=%s)" % (remote, local))

    notas_file = write_notes(data, notes)
    choice = run_dialog(sys.executable, remote, local, notas_file)
    if choice not in ("install", "skip", "later"):
        # El diálogo no llegó a abrirse: antes contaba como «Más tarde» y el
        # usuario no veía nada. Se pregunta con el cuadro de Windows.
        ulog(data, "diálogo fallido, cuadro del sistema")
        choice = ask_box(remote, local, notas_file)
    try:
        os.remove(notas_file)
    except OSError:
        pass
    if choice == "skip":
        mark_skipped(data, remote)
        ulog(data, "omitida por el usuario: %s" % remote)
        return 0
    if choice != "install":
        ulog(data, "pospuesta por el usuario o diálogo fallido: %s" % remote)
        return 0

    parent = os.path.dirname(root)
    base = os.path.basename(root)
    old = os.path.join(parent, "." + base + ".update-old")
    stage = os.path.join(parent, "." + base + ".update-new")
    pkg = os.path.join(data, "NeverRed-update.zip")
    try:
        if download(asset, pkg) < 1:
            raise RuntimeError("descarga vacía")
        if not verify_sig(data, pkg, sig):
            raise RuntimeError("firma no válida o no verificable")
        if os.path.isdir(stage):
            shutil.rmtree(stage, ignore_errors=True)
        extract_zip(pkg, stage)
        if not valid_stage(stage, remote, wants_exe):
            raise RuntimeError("árbol extraído no coincide con la %s" % remote)
        marker = os.path.join(stage, ".update_version")
        with open(marker, "w", encoding="utf-8") as f:
            f.write(remote)
        relauncher = stage_relauncher(stage)
        if not relauncher:
            raise RuntimeError("sin lanzador en el árbol nuevo")
        mark_skipped(data, remote)  # evita doble oferta hasta confirmar el swap
        pendiente_marker(data, root, old, stage, relauncher, remote)
        cmd = build_update_cmd(root, old, stage, data, relauncher, remote)
        if not swap_and_relaunch(swap_command(cmd, root, old, stage, data,
                                              relauncher, remote), data):
            raise RuntimeError("no se pudo lanzar el intercambio")
        ulog(data, "intercambio programado para %s" % remote)
        return UPDATED_EXIT
    except Exception as e:
        ulog(data, "update de %s falló: %s" % (remote, e))
        for p in (pkg,):
            try:
                os.remove(p)
            except OSError:
                pass
        if stage and os.path.isdir(stage):
            shutil.rmtree(stage, ignore_errors=True)
        # Que se vuelva a ofrecer en la próxima apertura.
        for name in (".update_pending",) + (
                ("skipped_version",) if is_skipped(data, remote) else ()):
            try:
                os.remove(os.path.join(data, name))
            except OSError:
                pass
        notify_failure(remote, local)
        return 0


def notify_failure(remote, local):
    """Dice que la actualización ha fallado: antes solo quedaba en update.log."""
    if os.environ.get("NEVERRED_UPDATE_CHOICE"):
        return  # pruebas automatizadas, sin ventanas
    exe = [sys.executable]
    if not getattr(sys, "frozen", False):
        exe.append(os.path.abspath(__file__))
    try:
        subprocess.run(
            exe + ["--notice", remote, local], timeout=125,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except Exception:
        pass


def failure_text(remote, local):
    return text("update_failed", remote=remote, local=local,
                url="https://github.com/%s/releases/latest" % REPO)


def sharp():
    """Sin esto, con la pantalla al 150 % Windows amplía la ventana y sale borrosa."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def run_notice_inline(remote, local):
    import tkinter as tk
    from tkinter import messagebox
    sharp()
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.after(120000, root.destroy)
    messagebox.showwarning(text("update_title"), failure_text(remote, local),
                           parent=root)


def write_notes(data, notes):
    path = os.path.join(data, "release-notes.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(notes.replace("\r\n", "\n").replace("\r", "\n"))
    except OSError:
        return None
    return path


def run_dialog(exe, remote, local, notas_file):
    """Lanza el diálogo tkinter en un proceso aparte; devuelve install|skip|later,
    o nada si no se pudo abrir.
    NEVERRED_UPDATE_CHOICE lo salta (única vía de automatizar en pruebas)."""
    if os.environ.get("NEVERRED_UPDATE_CHOICE"):
        return os.environ["NEVERRED_UPDATE_CHOICE"]
    if not notas_file:
        return "later"
    if getattr(sys, "frozen", False):
        args = [exe, "--dialog", remote, notas_file, local]
    else:
        args = [exe, os.path.abspath(__file__), "--dialog", remote, notas_file, local]
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW
        p = subprocess.run(args, capture_output=True, timeout=125,
                           creationflags=creation)
        return p.stdout.decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired:
        return "later"  # sin respuesta en dos minutos
    except Exception:
        return ""


def read_notes(notes_path):
    try:
        with open(notes_path, encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except (OSError, TypeError):
        raw = ""
    return raw.split("## Descargar")[0].strip()[:2000] or text("update_fallback")


def ask_box(remote, local, notes_path, box=None):
    """Respaldo del diálogo: el cuadro de mensajes de Windows, sin tkinter.
    Sí instala y No lo deja para más tarde; devuelve install|later."""
    if box is None:
        if os.name != "nt":
            return "later"
        import ctypes
        box = ctypes.windll.user32.MessageBoxW
    body = "\n\n".join((
        text("update_head", remote=remote, local=local) + ".",
        read_notes(notes_path)[:600], text("update_safe"), text("update_ask")))
    # MB_YESNO | MB_ICONINFORMATION | MB_SETFOREGROUND | MB_TOPMOST
    try:
        answer = box(None, body, text("update_title"), 0x4 | 0x40 | 0x10000 | 0x40000)
    except Exception:
        return "later"
    return "install" if answer == 6 else "later"  # IDYES


def run_dialog_inline(remote, notes_path, local):
    """Ventana de actualización. Misma experiencia que el de macOS."""
    import tkinter as tk
    from tkinter import scrolledtext
    notas = read_notes(notes_path)
    choice = {"v": "later"}
    sharp()
    root = tk.Tk()
    root.title(text("update_title"))
    icon = os.path.join(app_root(), "assets", "icon.ico")
    if os.name == "nt" and os.path.isfile(icon):
        root.iconbitmap(icon)
    root.geometry("+250+250")
    root.attributes("-topmost", True)
    tk.Label(root, text=text("update_head", remote=remote, local=local),
             font=("TkDefaultFont", 11, "bold")).grid(
        row=0, column=0, sticky="w", padx=12, pady=(12, 4))
    tk.Label(root, text=text("update_safe")).grid(
        row=1, column=0, sticky="w", padx=12)
    box = scrolledtext.ScrolledText(root, width=64, height=12, wrap="word")
    box.insert("1.0", notas)
    box.config(state="disabled")
    box.grid(row=2, column=0, padx=12, pady=8, sticky="nsew")
    row3 = tk.Frame(root)
    row3.grid(row=3, column=0, sticky="e", padx=12, pady=(0, 12))

    def ci(v):
        choice["v"] = v
        root.destroy()
    tk.Button(row3, text=text("skip"), command=lambda: ci("skip")).grid(
        row=0, column=0, padx=6)
    tk.Button(row3, text=text("later"), command=lambda: ci("later")).grid(
        row=0, column=1, padx=6)
    tk.Button(row3, text=text("install"), command=lambda: ci("install")).grid(
        row=0, column=2, padx=6)
    root.protocol("WM_DELETE_WINDOW", lambda: ci("later"))
    root.grab_set()
    root.after(1, lambda: None)
    try:  # autocierre como «Más tarde», para pruebas
        timeout = int(os.environ.get("NEVERRED_DIALOG_TIMEOUT_MS", "0"))
    except ValueError:
        timeout = 0
    if timeout > 0:
        root.after(timeout, lambda: ci("later"))
    root.mainloop()
    print("%s" % choice["v"])


def main():
    root, data, rest = parse_args(sys.argv[1:])
    if "--dialog" in rest:
        i = rest.index("--dialog")
        # argv originales preservados tras --dialog
        try:
            _, remote, notas, local = rest[i], rest[i + 1], rest[i + 2], rest[i + 3]
        except IndexError:
            print("later")
            return 1
        try:
            run_dialog_inline(remote, notas, local)
        except Exception:
            # Sin tkinter utilizable: se pregunta con el cuadro de Windows.
            print(ask_box(remote, local, notas))
        return 0
    if "--notice" in rest:
        try:
            i = rest.index("--notice")
            run_notice_inline(rest[i + 1], rest[i + 2])
        except Exception:
            # Sin tkinter utilizable: el aviso sale en el cuadro de Windows.
            if os.name == "nt" and len(rest) > i + 2:
                import ctypes
                # MB_ICONWARNING | MB_SETFOREGROUND | MB_TOPMOST
                ctypes.windll.user32.MessageBoxW(
                    None, failure_text(rest[i + 1], rest[i + 2]),
                    text("update_title"), 0x30 | 0x10000 | 0x40000)
            return 1
        return 0
    if "--check" in rest:
        return do_check()
    if "--version" in rest:
        print(read_installed_version(root or app_root()))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
