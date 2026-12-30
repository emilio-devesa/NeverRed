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


def foto(name, recorte=None, arriba=None):
    f = str(T / (name + ".jpg")); subprocess.run(["screencapture", "-x", "-t", "jpg", f]); subprocess.run(["sips", "-Z", "1400", f], stdout=subprocess.DEVNULL)
    if recorte: subprocess.run(["sips", "-c", str(recorte), "1400", "--cropOffset", str(recorte_y(f, recorte) - 1), "1", f], stdout=subprocess.DEVNULL)
    if arriba: subprocess.run(["sips", "-c", str(arriba), "1400", "--cropOffset", "0", "1", f], stdout=subprocess.DEVNULL)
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


PRIO = "<key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>"
NATIVA = "<key>LSRequiresNativeExecution</key><true/>"


def falsa(donde, bid, claves, guion, extra=()):
    """Una app mínima cuyo ejecutable es un guion, como NeverRed."""
    a = donde / "Contents/MacOS"; subprocess.run(["rm", "-rf", str(donde)]); a.mkdir(parents=True)
    (a / "NeverRed").write_text(guion); (a / "NeverRed").chmod(0o755)
    for f in extra: subprocess.run(["cp", "-R", str(f), str(a)])
    (donde / "Contents/Info.plist").write_text('<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict><key>CFBundleName</key><string>NeverRed</string><key>CFBundleIdentifier</key><string>%s</string><key>CFBundleExecutable</key><string>NeverRed</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>1.0</string><key>LSMinimumSystemVersion</key><string>11.0</string>%s</dict></plist>' % (bid, claves))
    subprocess.run(["/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister", "-f", str(donde)])


def arq():
    """¿Con qué arquitectura abre macOS una app cuyo ejecutable es un guion?"""
    sh("sw_vers -productVersion; uname -m; csrutil status; ls /Library/Apple/usr/share/rosetta /Library/Apple/usr/libexec/oah; pgrep -l oahd; arch -x86_64 /usr/bin/true; echo x86_64=$?")
    var = {"protocolo y tipos": ("protocols: ['NSApplicationDelegate'],", "{types: ['bool', ['id', 'bool']], implementation: function () { return false }}"),
           "solo tipos": ("", "{types: ['bool', ['id', 'bool']], implementation: function () { return false }}"),
           "solo protocolo": ("protocols: ['NSApplicationDelegate'],", "function () { return false }"),
           "protocolo y char": ("protocols: ['NSApplicationDelegate'],", "{types: ['char', ['id', 'char']], implementation: function () { return false }}")}
    for m in ("x86_64", "arm64"):
        for k, (pr, me) in var.items():
            r = subprocess.run(["arch", "-" + m, "osascript", "-l", "JavaScript", "-e", "ObjC.import('Cocoa'); ObjC.registerSubclass({name: 'P', %s methods: {'applicationShouldHandleReopen:hasVisibleWindows:': %s}}); var d = $.P.alloc.init, a = $.NSApplication.sharedApplication; a.delegate = d; 'bien, responde=' + d.respondsToSelector('applicationShouldHandleReopen:hasVisibleWindows:')" % (pr, me)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            print("%s · %s: %s %s" % (m, k, r.returncode, r.stdout.decode(errors="replace").strip()[:300]), flush=True)
        sh("arch -%s osascript -l JavaScript packaging/macos/dock.js /tmp packaging/i18n/es.txt & sleep 5; kill $! 2>&1; wait $!; echo salida=$?" % m)
    out = T / "arq.txt"
    guion = "#!/bin/sh\n%s\necho \"$(uname -m) traducido=$(sysctl -n sysctl.proc_translated 2>/dev/null)\" >> '" + str(out) + "'\nsleep 2\n"
    solo = "[ \"$(sysctl -n sysctl.proc_translated 2>/dev/null)\" = 1 ] && exec arch -arm64 /bin/sh \"$0\" \"$@\""
    def abre_falsa(k, donde, bid, claves, linea="", ver=False):
        out.write_text(""); falsa(donde, bid, claves, guion % linea); r = subprocess.run(["open", str(donde)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < 12 and not out.read_text(): time.sleep(.2)
        print("%s: %s %s (%.1f s)" % (k, out.read_text().strip() or "NO SE ABRE", r.stdout.decode().strip()[:200], time.time() - t0), flush=True); time.sleep(3 if out.read_text() else 0)
        if ver: foto("a" + "".join(c for c in k if c.isalnum()))
    for i, (k, c) in enumerate((("nada", ""), ("prioridad", PRIO), ("nativa", NATIVA), ("las dos", PRIO + NATIVA))):
        abre_falsa(k, T / ("Falsa%d.app" % i), "test.neverred.f%d" % i, c); abre_falsa(k + ", otra vez", T / ("Falsa%d.app" % i), "test.neverred.f%d" % i, c)
    abre_falsa("se vuelve a abrir sola", T / "Falsa9.app", "test.neverred.f9", "", solo)
    for k, c in (("prioridad", PRIO), ("las dos", PRIO + NATIVA)):  # quien ya la tenía: la misma app cambia de Info.plist
        d = T / ("Act%d.app" % len(c)); b = "test.neverred.act%d" % len(c)
        abre_falsa("actualizar, antes", d, b, ""); abre_falsa("actualizar, después: " + k, d, b, c)
    foto("arq")
    if os.uname().machine == "arm64":
        sh("sudo rm -rf /Library/Apple/usr/share/rosetta /Library/Apple/usr/libexec/oah; sudo launchctl bootout system/com.apple.oahd; sudo pkill oahd; sleep 2; ls /Library/Apple/usr/share/rosetta; arch -x86_64 /usr/bin/true; echo x86_64=$?")
        abre_falsa("sin Rosetta, nada", T / "FalsaA.app", "test.neverred.fa", "", ver=True)
        abre_falsa("sin Rosetta, prioridad", T / "FalsaB.app", "test.neverred.fb", PRIO, ver=True)
        abre_falsa("sin Rosetta, las dos", T / "FalsaC.app", "test.neverred.fc", PRIO + NATIVA, ver=True)


def nombre():
    """¿Cómo se consigue que la barra de menús diga «NeverRed» y no «osascript»?"""
    src = (ROOT / "packaging/macos/dock.js").read_text(); app0 = "  var app = $.NSApplication.sharedApplication;\n"; assert src.count(app0) == 1
    uno, dos = "  $.NSProcessInfo.processInfo.processName = 'NeverRed';\n", "  $.NSBundle.mainBundle.infoDictionary.setObjectForKey($('NeverRed'), $('CFBundleName'));\n"
    for i, (k, s) in enumerate((("como está", src), ("processName", src.replace(app0, uno + app0)), ("CFBundleName", src.replace(app0, dos + app0)), ("los dos", src.replace(app0, uno + dos + app0)), ("título del menú", src.replace("  item.submenu = menu;\n", "  item.title = 'NeverRed'; menu.title = 'NeverRed';\n  item.submenu = menu;\n")))):
        d = T / ("N%d.app" % i); (T / "dock.js").write_text(s)
        falsa(d, "com.neverred.n%d" % i, PRIO, "#!/bin/sh\nHERE=\"$(cd \"$(dirname \"$0\")\" && pwd)\"\nosascript -l JavaScript \"$HERE/dock.js\" /tmp \"$HERE/i18n/es.txt\" > '%s' 2>&1\necho \"termina $?\" >> '%s'\n" % (T / "n.txt", T / "n.txt"), (T / "dock.js", ROOT / "packaging/i18n"))
        (T / "n.txt").write_text(""); subprocess.run(["open", str(d)]); time.sleep(3)
        act = subprocess.run(["osascript", "-l", "JavaScript", "-e", "ObjC.import('AppKit'); var l = $.NSRunningApplication.runningApplicationsWithBundleIdentifier('com.neverred.n%d'); l.count ? l.objectAtIndex(0).activateWithOptions(3) + ' ' + ObjC.unwrap(l.objectAtIndex(0).localizedName) : 'no está'" % i], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode().strip(); time.sleep(1.5)
        print("==> %s: %s · delante %s · menús %s · AXTitle %s · %s" % (k, act, front(), ev("get name of menu bar items of menu bar 1 of (first process whose frontmost is true)"), ev('get value of attribute "AXTitle" of (first process whose frontmost is true)'), (T / "n.txt").read_text().strip()), flush=True); foto("n%d" % i, arriba=60)
        subprocess.run(["pkill", "-f", "N%d.app" % i]); time.sleep(1.5)


def red():
    """¿Quién provoca «Allow “Python” to find devices on local networks», y se cura sin buscar el nombre?"""
    instala(); (MAC / "check-update.sh").write_text("#!/bin/sh\nexit 0\n"); srv = APP / "Contents/Resources/app/backend/server.py"; src = srv.read_text()
    marca = "    def enter(self, client, n=1, limit=None):\n"; assert src.count(marca) == 1
    sin = src.replace(marca, "    def server_bind(self):\n        import socketserver\n        socketserver.TCPServer.server_bind(self)\n        self.server_name, self.server_port = self.server_address[:2]\n\n" + marca)
    mide = "import socket as _s, time as _t\n_g = _s.gethostbyaddr\ndef _m(n):\n    t = _t.time()\n    try: return _g(n)\n    finally: open('%s', 'a').write('gethostbyaddr(%%r) %%.2f s\\n' %% (n, _t.time() - t))\n_s.gethostbyaddr = _m\n" % (T / "nombres.txt")
    sh("command -v python3; python3 -V; launchctl getenv PATH")
    for name, code in (("sin buscar el nombre", sin), ("como ahora", src)):
        docs = code.index('"""', code.index('"""') + 3) + 3; srv.write_text(code[:docs] + "\n" + mide + code[docs:])
        for i in range(4):
            (T / "nombres.txt").write_text(""); subprocess.run("sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder", shell=True); time.sleep(1.5)
            t0 = time.time(); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True)
            while time.time() - t0 < 25 and not vivo(): time.sleep(.2)
            print("%s, arranque %d: responde=%s a los %.1f s · %s" % (name, i + 1, vivo(), time.time() - t0, todo()), flush=True); time.sleep(2)
            print("   ", (T / "nombres.txt").read_text().strip() or "no busca nombres", "· preguntas:", ev('tell process "UserNotificationCenter" to get {value of static texts, name of buttons} of windows')[:200], flush=True)
            if i == 3: foto("red" + name[:3])
            for w in ("MacOS/dock.js", "display alert", "NeverRed.app/Contents/MacOS/NeverRed", "Resources/app/backend/server.py"): subprocess.run(["pkill", "-f", w])
            subprocess.run(["pkill", "-x", "Safari"]); fin(); time.sleep(1)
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


{"dialogo": dialogo, "dock": dock, "red": red, "arq": arq, "nombre": nombre}[sys.argv[1]]()
