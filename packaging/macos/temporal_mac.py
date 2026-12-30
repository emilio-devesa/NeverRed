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


def dialogo():
    print("==> Entorno"); sh("sw_vers; env | grep -E '^(LANG|LC_|LANGUAGE)'; for v in LANG LC_ALL LC_CTYPE; do echo \"launchctl $v=$(launchctl getenv $v)\"; done; defaults read -g AppleLanguages")
    app = T / "Entorno.app/Contents/MacOS"; app.mkdir(parents=True)
    (app / "Entorno").write_text("#!/bin/sh\nenv | grep -E '^(LANG|LC_|LANGUAGE)' > '%s/entorno.txt'; echo fin >> '%s/entorno.txt'\n" % (T, T)); (app / "Entorno").chmod(0o755)
    (app.parent / "Info.plist").write_text('<?xml version="1.0"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict><key>CFBundleExecutable</key><string>Entorno</string><key>CFBundleIdentifier</key><string>test.entorno</string></dict></plist>')
    for how in ("open", "env -u LANG -u LC_ALL -u LC_CTYPE open"):
        sh("rm -f '%s/entorno.txt'; %s '%s/Entorno.app'; for i in 1 2 3 4 5 6 7 8 9 10; do grep -q fin '%s/entorno.txt' 2>/dev/null && break; sleep 1; done; cat '%s/entorno.txt'" % (T, how, T, T, T))
    sh("defaults write -g AppleLanguages -array es-ES")
    print("==> Aviso de una versión nueva"); (T / "notas.txt").write_text("## Novedades\n- Una prueba con tildes: áéíóú\n")
    wanted = "NeverRed 9.0.1 disponible (tienes la 9.0.0)"; look = E.PRESS.replace("click button", "-- click button")
    src = (ROOT / "packaging/macos/update-dialog.js").read_text()
    nivel, activa, vista, titulo, politica = "  alert.window.level = $.NSFloatingWindowLevel;\n", "  app.activateIgnoringOtherApps(true);\n", "  alert.accessoryView = scroll;\n", "  alert.window.title = texts.update_title;\n", "$.NSApplicationActivationPolicyAccessory"
    modal = "  var answer = alert.runModal;\n"
    VAR = {"tal cual": [], "sin nivel": [(nivel, "")], "sin activar": [(activa, "")], "sin nivel ni activar": [(nivel, ""), (activa, "")], "sin notas": [(vista, "")], "sin título": [(titulo, "")],
           "política normal": [(politica, "$.NSApplicationActivationPolicyRegular")], "finishLaunching": [(activa, "  app.finishLaunching;\n" + activa)],
           "layout antes": [(activa, "  alert.layout;\n" + activa)], "nivel modal": [(nivel, "  alert.window.level = $.NSModalPanelWindowLevel;\n")],
           "al frente": [(modal, "  alert.window.makeKeyAndOrderFront($());\n" + modal)], "pump": [(modal, "  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.3));\n" + modal)]}
    print("==> Variantes")
    for name, cambios in VAR.items():
        s = src
        for a, b in cambios: assert s.count(a) >= 1, (name, a); s = s.replace(a, b)

        f = T / "v.js"; f.write_text(s); p = subprocess.Popen(["osascript", "-l", "JavaScript", str(f), "v9.0.1", str(T / "notas.txt"), "9.0.0", "", "packaging/i18n/es.txt"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        time.sleep(3.5); r = subprocess.run(["osascript", "-e", 'tell application "System Events" to tell (first process whose unix id is %d) to get {count of windows, name of every window, role of every UI element, name of every UI element, frontmost}' % p.pid], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode().strip()
        print("VARIANTE %-22s viva=%s · %s" % (name, p.poll() is None, r[:300]), flush=True); p.kill(); p.wait(); time.sleep(.5)
    print("==> El mismo aviso, abierto por una app"); falsa = T / "Falsa.app/Contents/MacOS"; falsa.mkdir(parents=True)
    (falsa / "Falsa").write_text("#!/bin/sh\nosascript -l JavaScript '%s/packaging/macos/update-dialog.js' v9.0.1 '%s/notas.txt' 9.0.0 '' '%s/packaging/i18n/es.txt' > '%s/falsa.txt'\nsleep 40\n" % (ROOT, T, ROOT, T)); (falsa / "Falsa").chmod(0o755)
    (falsa.parent / "Info.plist").write_text((app.parent / "Info.plist").read_text().replace("Entorno", "Falsa").replace("entorno", "falsa")); sh("open '%s/Falsa.app'; sleep 6" % T); foto("falsa0")
    se("get name of every process"); se('get {name, background only, unix id} of every process whose name is "Falsa" or name contains "script"'); sh("lsappinfo list | grep -A9 '\"Falsa\"'"); se('get name of UI elements of list 1 of process "Dock"')
    print("PRESS:", E.osascript(E.PRESS.replace("NeverRed\"", "Falsa\""), wanted, "Instalar"), flush=True); time.sleep(2); print("respuesta:", open(T / "falsa.txt").read(), flush=True)
    for k in (1, 2): foto("falsa%d" % k, 110); sh("lsappinfo list | grep -A9 '\"Falsa\"'; pgrep -fl Falsa"); se('get name of UI elements of list 1 of process "Dock"'); time.sleep(8)
    print("==> Aviso de que ha fallado"); texto = "No se ha podido instalar la versión 9.0.2. Sigues con la 9.0.1 y tus datos no han cambiado.\n\nPuedes instalarla a mano desde\nhttps://github.com/emilio-devesa/NeverRed/releases/latest"
    p = subprocess.Popen(["osascript", "-e", "on run argv", "-e", "display alert (item 1 of argv) message (item 2 of argv) as warning giving up after 120", "-e", "end run", "Actualización de NeverRed", texto])
    time.sleep(5); foto("fallo"); one = "(first process whose unix id is %d)" % p.pid
    se("get {name, background only, visible} of " + one); se("get entire contents of window 1 of " + one); se("get value of every static text of window 1 of " + one)
    print("PRESS:", E.osascript(E.PRESS, "No se ha podido instalar la versión 9.0.2. Sigues con la 9.0.1", ""), flush=True); time.sleep(2); print("en marcha", p.poll() is None); p.poll() is None and p.kill()


def dock():
    data = Path.home() / "Library/Application Support/NeverRed"; app = Path("/Applications/NeverRed.app"); mac = app / "Contents/MacOS"
    sh("sw_vers -productVersion; defaults write -g AppleLanguages -array es-ES; sh packaging/macos/build.sh 9.9.9 2>&1 | tail -2", 200)
    sh("hdiutil attach -quiet -nobrowse dist/NeverRed-macOS-9.9.9.dmg && cp -R /Volumes/NeverRed/NeverRed.app /Applications/ && hdiutil detach -quiet /Volumes/NeverRed; ls /Applications/NeverRed.app/Contents/MacOS", 90)
    bueno = (mac / "NeverRed").read_text(); linea = [l for l in bueno.splitlines() if "dock.js" in l][0] + "\n"; act = (mac / "check-update.sh").read_text()
    vivo = lambda: subprocess.run("p=$(cat '%s/server.port' 2>/dev/null) && curl -sf --max-time 2 http://127.0.0.1:$p/api/health >/dev/null" % data, shell=True).returncode == 0
    def pids(what): return subprocess.run(["pgrep", "-f", what], stdout=subprocess.PIPE).stdout.decode().split()
    todo = lambda: "servidor %s, lanzador %s, dock %s" % (vivo(), pids("NeverRed.app/Contents/MacOS/NeverRed"), pids("MacOS/dock.js"))
    ev = lambda s: E.osascript('tell application "System Events" to ' + s)
    front = lambda: ev("get name of first process whose frontmost is true")
    def estado(k):
        iconos = ev('get name of UI elements of list 1 of process "Dock"').split(", ")
        print("ESTADO %s: %s · delante %s · iconos tras los fijos %s · pestañas %s" % (k, todo(), front(), iconos[18:], E.osascript('tell application "Safari" to get count of tabs of windows')), flush=True)
        sh("lsappinfo list | grep -A8 -E '\"(NeverRed|osascript)\"' | grep -E 'ASN|pid|checkin|launch'", 20)
    def cierra():
        for w in ("MacOS/dock.js", "NeverRed.app/Contents/MacOS/NeverRed", "Resources/app/backend/server.py"): subprocess.run(["pkill", "-f", w])
        E.osascript('tell application "Safari" to close every window'); time.sleep(2)
    def abre(name, lanzador=bueno, busca=act, mira=7):
        print("==> " + name, flush=True); (mac / "NeverRed").write_text(lanzador); (mac / "check-update.sh").write_text(busca)
        t0 = time.time(); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); vio = []
        while time.time() - t0 < mira:
            f = front(); vio and vio[-1][1] == f or vio.append(("%.1f" % (time.time() - t0), f)); time.sleep(.25)
        while not vivo() and time.time() - t0 < 60: time.sleep(.3)
        print("   delante:", vio, flush=True)
    def fin(n=14):
        t = time.time()
        for i in range(n):
            s = todo(); print("   tras %.1f s: %s" % (time.time() - t, s), flush=True)
            if s == "servidor False, lanzador [], dock []": return print("   TODO CERRADO", flush=True)
            time.sleep(2)
    icono = 'tell process "Dock" to tell (first UI element of list 1 whose name is "NeverRed") to '
    sin = bueno.replace(linea, "sleep 0 &\n")
    abre("Antes: sin dock.js", sin); estado("abierta"); subprocess.run(["open", str(app)]); time.sleep(4); estado("abierta otra vez"); print("pulsar el icono:", ev(icono + 'perform action "AXPress"')); time.sleep(4); estado("pulsado el icono"); cierra()
    abre("Ahora"); estado("abierta"); foto("a1", 110); time.sleep(4); foto("a2", 110); foto("a3", 110)
    subprocess.run(["open", str(app)]); time.sleep(4); estado("abierta otra vez"); print("pulsar el icono:", ev(icono + 'perform action "AXPress"')); time.sleep(4); estado("pulsado el icono")
    ev(icono + 'perform action "AXShowMenu"'); time.sleep(1.5); foto("amenu"); print("menú:", ev(icono + "get name of menu items of menu 1")); print(ev(icono + "click (last menu item of menu 1)")); fin(); estado("tras Salir"); cierra()
    abre("Quit de AppleScript"); t = time.time(); print(E.osascript('tell application "NeverRed" to quit'), "%.1f s" % (time.time() - t)); fin(); cierra()
    abre("Cmd+Q"); print(E.osascript('tell application "NeverRed" to activate')); time.sleep(1.5); print("delante", front(), "· menús", ev("get name of menu bar items of menu bar 1 of (first process whose frontmost is true)")); foto("acmdq"); ev('keystroke "q" using command down'); fin(); cierra()
    abre("Se cierra la pestaña"); E.osascript('tell application "Safari" to close every window'); fin(22); estado("al final"); cierra()
    abre("TERM al lanzador"); subprocess.run(["pkill", "-TERM", "-f", "NeverRed.app/Contents/MacOS/NeverRed"]); fin(); cierra()
    abre("Muere dock.js"); subprocess.run(["pkill", "-KILL", "-f", "MacOS/dock.js"]); time.sleep(3); estado("sin él"); E.osascript('tell application "Safari" to close every window'); fin(22); cierra()
    abre("dock.js no arranca", bueno.replace("$HERE/dock.js", "$HERE/no-existe.js")); estado("abierta"); cierra()
    orden = bueno.replace('/usr/bin/open "$URL"\nwait $SRV', "wait $SRV").replace("# El icono del Dock", '/usr/bin/open "$URL"\n# El icono del Dock'); assert orden != bueno
    abre("Primero el navegador, con Safari cerrado", orden); estado("abierta"); cierra()
    E.osascript('tell application "Safari" to quit'); time.sleep(3); abre("Con Safari sin abrir"); estado("abierta"); cierra()
    aviso = act.replace("#!/bin/sh\n", "#!/bin/sh\necho nota > /tmp/n.txt; NEVERRED_DIALOG_TIMEOUT_MS=3000 osascript -l JavaScript \"$1/update-dialog.js\" v9.9.10 /tmp/n.txt 9.9.9 \"\" \"$1/i18n/es.txt\"\n", 1); assert aviso != act
    abre("Con el aviso de una versión antes", busca=aviso, mira=12); estado("tras el aviso"); foto("b1", 110); time.sleep(5); foto("b2", 110); print("menú:", ev(icono + 'perform action "AXShowMenu"')); time.sleep(1.5); foto("bmenu"); print(ev(icono + "get name of menu items of menu 1")); ev(icono + "click (last menu item of menu 1)"); fin(); cierra()


{"dialogo": dialogo, "dock": dock}[sys.argv[1]]()
