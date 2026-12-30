"""TEMPORAL: qué ve System Events del aviso de actualización, y qué hace el icono del Dock."""
import base64, os, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "packaging"))
import e2e_update as E
T = Path(tempfile.mkdtemp())


def sh(cmd, seconds=40, limit=2500, **kw):
    print("$ " + cmd[:230], flush=True)
    try:
        out = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=seconds, **kw).stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as e:
        out = "SIN RESPUESTA en %s s. %s" % (seconds, (e.stdout or b"").decode(errors="replace"))
    print("   " + out.strip()[:limit].replace("\n", "\n   "), flush=True)
    return out


def foto(name, recorte=None):
    f = str(T / (name + ".jpg")); subprocess.run(["screencapture", "-x", "-t", "jpg", f]); subprocess.run(["sips", "-Z", "1400", f], stdout=subprocess.DEVNULL)
    if recorte: subprocess.run(["sips", "-c", str(recorte), "1400", "--cropOffset", str(recorte_y(f, recorte) - 1), "1", f], stdout=subprocess.DEVNULL)
    subprocess.run(["sips", "-s", "formatOptions", "50", f], stdout=subprocess.DEVNULL)
    data = base64.b64encode(open(f, "rb").read()).decode() if os.path.exists(f) else ""
    for i in range(0, len(data), 2000): print("CAPTURA %s %s" % (name, data[i:i + 2000]), flush=True)


def recorte_y(f, alto):
    return int(subprocess.run(["sips", "-g", "pixelHeight", f], stdout=subprocess.PIPE).stdout.split()[-1]) - alto


def se(texto, seconds=40):  # System Events
    r = subprocess.run(["osascript", "-e", 'with timeout of %d seconds\ntell application "System Events" to %s\nend timeout' % (seconds, texto)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print("SE> %s\n   %s" % (texto[:200].replace("\n", " ⏎ "), r.stdout.decode(errors="replace").strip()[:2600]), flush=True)
    return r.stdout.decode(errors="replace").strip()


DATA = Path.home() / "Library/Application Support/NeverRed"; APP = Path("/Applications/NeverRed.app"); MAC = APP / "Contents/MacOS"
ev = lambda s: E.osascript('tell application "System Events" to ' + s)
front = lambda: ev("get name of first process whose frontmost is true")
vivo = lambda: subprocess.run("p=$(cat '%s/server.port' 2>/dev/null) && curl -sf --max-time 2 http://127.0.0.1:$p/api/health >/dev/null" % DATA, shell=True).returncode == 0
ICONO = 'tell process "Dock" to tell (first UI element of list 1 whose name is "NeverRed") to '


def app(orden):
    """terminate es lo que envía «Salir» del Dock, sin el permiso que pide AppleScript."""
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", "ObjC.import('AppKit'); var l = $.NSRunningApplication.runningApplicationsWithBundleIdentifier('com.neverred.app'), r = []; for (var i = 0; i < l.count; i++) { var a = l.objectAtIndex(i); r.push([a.processIdentifier, 'abierta=' + a.finishedLaunching, 'activa=' + a.active, 'orden=' + (" + orden + ")].join(' ')); } r.join(' | ')"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.stdout.decode().strip()


def pids(what): return subprocess.run(["pgrep", "-f", what], stdout=subprocess.PIPE).stdout.decode().split()
def todo(): return "servidor %s, lanzador %s, dock %s" % (vivo(), pids("NeverRed.app/Contents/MacOS/NeverRed"), pids("MacOS/dock.js"))
def iconos(): return ev('get name of UI elements of list 1 of process "Dock"').split(", ")[-7:]


def paginas():
    """Veces que se ha cargado la página en este arranque, y lo que enseña Safari."""
    log = DATA / "server.log"
    return "%d · %s" % (log.read_text(errors="replace").count('"GET / HTTP') if log.exists() else -1, ev('get name of windows of process "Safari"'))


def limpia():
    """Acepta las preguntas del sistema, que taparían lo demás."""
    for _ in range(3):
        r = ev('tell process "UserNotificationCenter" to get {value of static texts, name of buttons} of windows')
        if "error" in r or not r.strip(", "): return
        print("   PREGUNTA DEL SISTEMA:", r[:300], "→", ev('tell process "UserNotificationCenter" to click last button of window 1'), flush=True); time.sleep(1)


def red():
    """¿Quién provoca «Allow “Python” to find devices on local networks», y por qué el servidor se queda mudo?"""
    sh("sw_vers -productVersion; cat /etc/hosts; hostname; scutil --dns | head -8; for i in 1 2 3; do /usr/bin/python3 -c \"import socket, time; t = time.time(); print(socket.getfqdn('127.0.0.1'), round(time.time() - t, 3))\"; done", 200); foto("r0")
    instala(); (MAC / "check-update.sh").write_text("#!/bin/sh\nexit 0\n"); srv = APP / "Contents/Resources/app/backend/server.py"; src = srv.read_text()
    marca = "    def enter(self, client, n=1, limit=None):\n"; assert src.count(marca) == 1
    sin = src.replace(marca, "    def server_bind(self):\n        import socketserver\n        socketserver.TCPServer.server_bind(self)\n        self.server_name, self.server_port = self.server_address[:2]\n\n" + marca)
    for name, code in (("como ahora", src), ("sin buscar el nombre", sin)):
        srv.write_text(code)
        for i in range(4):
            t0 = time.time(); print("==> %s, arranque %d" % (name, i + 1), flush=True); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); mudo = False
            while time.time() - t0 < 25 and not vivo():
                if time.time() - t0 > 7 and not mudo:
                    mudo = True; sh("p=$(pgrep -f backend/server.py | head -1); ps -o pid,etime,stat,command -p $p; sudo sample $p 1 -mayDie 2>/dev/null | sed -n '/Call graph/,/Total number/p' | cut -c1-150 | head -70", 40, 7000)
                time.sleep(.2)
            print("   responde=%s a los %.1f s · %s" % (vivo(), time.time() - t0, todo()), flush=True); time.sleep(4)
            print("   preguntas:", ev('tell process "UserNotificationCenter" to get {value of static texts, name of buttons} of windows')[:300], flush=True)
            if i in (0, 3): foto("r%d%s" % (i + 1, name[:3]))
            if i == 3: sh("tail -c 700 '%s/server.log'" % DATA)
            for w in ("MacOS/dock.js", "NeverRed.app/Contents/MacOS/NeverRed", "Resources/app/backend/server.py"): subprocess.run(["pkill", "-f", w])
            subprocess.run(["pkill", "-x", "Safari"]); time.sleep(2)
        sh("sudo log show --last 3m --info --style compact --predicate '(eventMessage CONTAINS[c] \"local network\" OR eventMessage CONTAINS[c] \"LocalNetwork\" OR eventMessage CONTAINS[c] \"in-addr.arpa\") AND NOT process == \"kernel\"' | cut -c1-330 | head -45", 90, 12000)
    srv.write_text(src); limpia()


def instala():
    sh("sw_vers -productVersion; defaults write -g AppleLanguages -array es-ES; sh packaging/macos/build.sh 9.9.9 2>&1 | tail -2", 200)
    sh("hdiutil attach -quiet -nobrowse dist/NeverRed-macOS-9.9.9.dmg && cp -R /Volumes/NeverRed/NeverRed.app /Applications/ && hdiutil detach -quiet /Volumes/NeverRed; ls /Applications/NeverRed.app/Contents/MacOS", 90)


def abre(name, mira=0):
    print("==> " + name, flush=True); t0 = time.time(); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); vio = []
    while time.time() - t0 < mira:
        f = front(); vio and vio[-1][1] == f or vio.append(("%.1f" % (time.time() - t0), f)); time.sleep(.2)
    while not vivo() and not mira and time.time() - t0 < 40: time.sleep(.3)
    if mira: print("   delante:", vio, flush=True)
    return t0


def estado(k):
    print("ESTADO %s: %s · %s · delante %s · iconos %s · pestañas %s" % (k, todo(), app("''"), front(), iconos(), paginas()), flush=True)
    sh("lsappinfo list | grep -A8 -E '\"(NeverRed|osascript)\"' | grep -E 'ASN|pid|checkin|launch'", 20)


def fin(n=10):
    t = time.time()
    for i in range(n * 4):
        s = todo()
        if s == "servidor False, lanzador [], dock []": return print("   TODO CERRADO a los %.1f s" % (time.time() - t), flush=True)
        time.sleep(.5)
    print("   SIN CERRAR a los %.1f s: %s" % (time.time() - t, s), flush=True)


def cierra():
    for w in ("MacOS/dock.js", "NeverRed.app/Contents/MacOS/NeverRed", "Resources/app/backend/server.py", "update-dialog", "display alert"): subprocess.run(["pkill", "-f", w])
    subprocess.run(["pkill", "-x", "Safari"]); limpia(); time.sleep(1.5)


def dialogo():
    """Las ventanas con el icono ya puesto: ¿tienen el foco?, ¿responden a Intro, a Escape y al tabulador? Y el icono, después."""
    instala(); (T / "notas.txt").write_text("## Novedades\n- Una prueba con tildes: áéíóú\n" + "".join("- Línea %d\n" % i for i in range(40)))
    act = (MAC / "check-update.sh").read_text(); src = (MAC / "update-dialog.js").read_text(); nivel, activa, politica = "  alert.window.level = $.NSFloatingWindowLevel;\n", "  app.activateIgnoringOtherApps(true);\n", "$.NSApplicationActivationPolicyAccessory"
    VAR = {"tal cual": [], "sin activar app": [(nivel, nivel + "  alert.window.styleMask = alert.window.styleMask | 128;\n")], "activate": [(activa, "  app.activate;\n")],
           "por NSRunningApplication": [(activa, "  $.NSRunningApplication.currentApplication.activateWithOptions(3);\n")], "normal": [(politica, "$.NSApplicationActivationPolicyRegular")],
           "aviso": None, "aviso con activate": None}
    alerta = "osascript -e 'on run argv' %s-e 'display alert (item 1 of argv) message (item 2 of argv) as warning giving up after 60' -e 'end run' 'Actualización de NeverRed' 'No se ha podido instalar.'"
    for name, cambios in VAR.items():
        if cambios is None: orden = alerta % ("-e 'activate' " if "activate" in name else "")
        else:
            s = src
            for a, b in cambios: assert s.count(a) == 1, (name, a); s = s.replace(a, b)
            (T / "update-dialog.js").write_text(s); orden = "osascript -l JavaScript '%s/update-dialog.js' v9.9.10 '%s/notas.txt' 9.9.9 \"$1/../Resources/AppIcon.icns\" \"$1/i18n/es.txt\"" % (T, T)
        for tecla, codes in (("Intro", (36,)), ("Escape", (53,)), ("Tab, Tab y espacio", (48, 48, 49))):
            (T / "r.txt").write_text(""); (MAC / "check-update.sh").write_text("#!/bin/sh\n" + orden + " > '%s/r.txt' 2>&1\nexit 0\n" % T)
            print("==> %s · %s" % (name, tecla), flush=True); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); time.sleep(5.5)
            print("   delante=%s · foco=%s · ventanas=%s · iconos=%s" % (ev("get {name, unix id} of first process whose frontmost is true"), ev('get {role, name} of (value of attribute "AXFocusedUIElement" of (first process whose frontmost is true))')[:90],
                  ev('get {name, name of windows, name of buttons of windows} of (every process whose name is "NeverRed" or name is "osascript")'), iconos()), flush=True); tecla == "Intro" and foto("v" + "".join(c for c in name if c.isalnum()))
            for c in codes: ev("key code %d" % c); time.sleep(.6)
            time.sleep(1.2); print("   → respuesta=%r, abierta=%s" % ((T / "r.txt").read_text().strip(), pids("update-dialog.js") or pids("display alert")), flush=True)
            if tecla == "Intro" and name in ("tal cual", "aviso"):
                for w in ("update-dialog.js", "display alert"): subprocess.run(["pkill", "-f", w])
                time.sleep(5); estado("después"); foto("d" + "".join(c for c in name if c.isalnum()), 110)
            cierra()


def dock():
    instala(); (MAC / "check-update.sh").write_text("#!/bin/sh\nexit 0\n")
    abre("Se abre", 9); estado("abierta"); foto("a1", 110); time.sleep(3); foto("a2", 110)
    subprocess.run(["open", str(APP)]); time.sleep(3); estado("abierta otra vez"); print("pulsar el icono:", ev(ICONO + 'perform action "AXPress"')); time.sleep(3); estado("pulsado el icono")
    ev(ICONO + 'perform action "AXShowMenu"'); time.sleep(1.5); foto("amenu"); print("menú:", ev(ICONO + "get name of menu items of menu 1")); print(ev(ICONO + "click (last menu item of menu 1)")); fin(); estado("tras Salir"); cierra()
    abre("Quit"); t = time.time(); print(app("a.terminate"), "%.1f s" % (time.time() - t)); fin(); cierra()
    abre("Cmd+Q"); time.sleep(1); print(app("a.activateWithOptions(3)")); time.sleep(1.5); print("delante", front(), "· menús", ev("get name of menu bar items of menu bar 1 of (first process whose frontmost is true)"), ev("get name of menu items of menu 1 of menu bar item 2 of menu bar 1 of (first process whose frontmost is true)")); foto("acmdq"); ev('keystroke "q" using command down'); fin(); cierra()
    abre("Forzar salida"); print(ev(ICONO + 'perform action "AXShowMenu"')); subprocess.run(["pkill", "-KILL", "-f", "MacOS/dock.js"]); fin(); cierra()
    abre("Se cierra la pestaña"); time.sleep(3); subprocess.run(["pkill", "-x", "Safari"]); fin(20); estado("al final"); cierra()
    print("==> Dos veces seguidas"); [subprocess.run(["open", str(APP)]) for _ in range(2)]; time.sleep(9); estado("abierta dos veces"); cierra()
    abre("TERM al lanzador"); subprocess.run(["pkill", "-TERM", "-f", "NeverRed.app/Contents/MacOS/NeverRed"]); fin(); cierra()
    subprocess.run(["open", "-a", "Safari"]); time.sleep(4); abre("Con Safari ya abierto", 9); estado("abierta"); cierra()
    js = (MAC / "dock.js").read_text(); (MAC / "dock.js").write_text("esto no es un programa"); abre("dock.js no vale"); time.sleep(2); estado("abierta"); (MAC / "dock.js").write_text(js); cierra()
    (MAC / "check-update.sh").write_text("#!/bin/sh\nsleep 6\nexit 0\n"); abre("Salir mientras busca versiones", 3); print(app("a.terminate")); print("  ", todo()); fin(); cierra()


{"dialogo": dialogo, "dock": dock, "red": red}[sys.argv[1]]()
