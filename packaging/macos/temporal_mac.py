"""TEMPORAL: el icono del Dock, sus ventanas y la arquitectura, en cada macOS."""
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


def instala():
    sh("sw_vers -productVersion; defaults write -g AppleLanguages -array es-ES; sh packaging/macos/build.sh 9.9.9 2>&1 | tail -2", 200)
    sh("hdiutil attach -quiet -nobrowse dist/NeverRed-macOS-9.9.9.dmg && cp -R /Volumes/NeverRed/NeverRed.app /Applications/ && hdiutil detach -quiet /Volumes/NeverRed; ls /Applications/NeverRed.app/Contents/MacOS", 90)


def abre(name, mira=0):
    print("==> " + name, flush=True); t0 = time.time(); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); vio = []
    while time.time() - t0 < mira:
        f = front(); vio and vio[-1][1] == f or vio.append(("%.1f" % (time.time() - t0), f)); time.sleep(.2)
    while not vivo() and not mira and time.time() - t0 < 40: time.sleep(.3)
    if not mira: print("   %s a los %.1f s" % ("responde" if vivo() else "NO RESPONDE", time.time() - t0), flush=True)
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


def traducido():
    """¿Va con Rosetta? P_TRANSLATED, de sys/proc.h."""
    r = []
    for k, w in (("lanzador", "NeverRed.app/Contents/MacOS/NeverRed"), ("dock", "osascript.*MacOS/dock.js"), ("servidor", "Resources/app/backend/server.py")):
        for p in pids(w):
            f = subprocess.run(["ps", "-o", "flags=", "-p", p], stdout=subprocess.PIPE).stdout.decode().strip()
            if f: r.append("%s=%s" % (k, "ROSETTA" if int(f, 16) & 0x20000 else "nativo"))
    return " ".join(sorted(set(r))) or "nada en marcha"


def cierra():
    for w in ("MacOS/dock.js", "NeverRed.app/Contents/MacOS/NeverRed", "Resources/app/backend/server.py", "display alert"): subprocess.run(["pkill", "-f", w])
    subprocess.run(["pkill", "-x", "Safari"]); limpia(); time.sleep(1.5)


def pide(que):
    """En lugar de buscar versiones, enseña una ventana y apunta qué contesta."""
    (T / "r.txt").write_text(""); (MAC / "check-update.sh").write_text('#!/bin/sh\nDATA="$2"\n. "$1/update-common.sh"\n' + {
        "nada": "exit 0", "espera": "sleep 6; echo \"$(ask_dock update v9.9.10 9.9.9 notas)\" > '%s/r.txt'" % T,
        "update": "echo \"$(ask_dock update v9.9.10 9.9.9 \"$(cat '%s/notas.txt')\")\" > '%s/r.txt'" % (T, T),
        "notice": "notice_macos 'Actualización de NeverRed' 'No se ha podido instalar.' 60; echo cerrado > '%s/r.txt'" % T}[que] + "\nexit 0\n")


def proc(): return "(first process whose frontmost is true)"


def ventana(name, que, codes=(36,), foto_=""):
    pide(que); print("==> " + name, flush=True); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); time.sleep(4)
    print("   delante=%s · foco=%s · ventanas=%s · desplazamiento=%s" % (front(), ev('get {role, name} of (value of attribute "AXFocusedUIElement" of %s)' % proc())[:90], ev("get {name, name of buttons} of windows of " + proc()),
          ev("get value of scroll bars of scroll area 1 of window 1 of " + proc())[:60] if que == "update" else "-"), flush=True)
    if foto_: foto(foto_)
    for c in codes: ev("key code %d" % c); time.sleep(.6)
    time.sleep(1); print("   → respuesta=%r" % (T / "r.txt").read_text().strip(), flush=True); cierra()


def ventanas():
    """¿Desde dónde se leen las novedades? ¿Salen los avisos y responden al teclado?"""
    instala(); largo = "Novedades\n\n- Una prueba con tildes: áéíóú\n" + "".join("- Línea %d\n" % i for i in range(40)); (T / "notas.txt").write_text(largo)
    src = (MAC / "dock.js").read_text(); pone = "    view.string = notes || texts.update_fallback;\n"; assert src.count(pone) == 1
    tk1, sel = "    view.layoutManager;\n", "    view.selectedRange = $.NSMakeRange(0, 0);\n"
    for name, code in (("tal cual", pone), ("selección", pone + sel), ("textkit1", tk1 + pone), ("las dos", tk1 + pone + sel)):
        (MAC / "dock.js").write_text(src.replace(pone, code)); ventana("%s · update · Intro" % name, "update", foto_="v" + name.replace(" ", "").replace("ó", "o"))
    parrafos = "Novedades\n\n" + "\n\n".join("• " + "Una explicación larga que ocupa varias líneas del campo de las novedades. " * 4 for _ in range(9)); (T / "notas.txt").write_text(parrafos)
    for name, code in (("tal cual", pone), ("las dos", tk1 + pone + sel)):
        (MAC / "dock.js").write_text(src.replace(pone, code)); ventana("%s · párrafos · Escape" % name, "update", (53,), "p" + name.replace(" ", ""))
    (MAC / "dock.js").write_text(src); (T / "notas.txt").write_text("Novedades\n\n- Una\n"); ventana("corta · update · espacio", "update", (49,))
    ventana("aviso · Intro", "notice", foto_="aviso"); ventana("aviso · Escape", "notice", (53,)); ventana("aviso · espacio", "notice", (49,))


def menu(*wanted):
    ev(ICONO + 'perform action "AXShowMenu"'); time.sleep(1.2); names = ev(ICONO + "get name of menu items of menu 1"); print("   menú:", names, flush=True)
    for w in wanted:
        if w in names.split(", "): return print("   pulsa", w, ev(ICONO + 'click menu item "%s" of menu 1' % w), flush=True)
    print("   NO ESTÁ", wanted, flush=True)


def dock():
    instala(); pide("nada"); (T / "notas.txt").write_text("Novedades\n\n- Una\n")
    abre("Forzar salida"); app("a.forceTerminate"); fin(); cierra()
    abre("Forzar salida desde el Dock"); time.sleep(1); menu("Force Quit", "Forzar salida"); time.sleep(1); print("   pregunta:", ev('get {name, name of buttons of windows} of (every process whose frontmost is true)')); foto("forzar"); fin(); cierra()
    pide("update"); abre("Salir con la ventana abierta: forzar", 4); app("a.forceTerminate"); fin(); print("   respuesta=%r" % (T / "r.txt").read_text(), "delante", front()); cierra()
    pide("nada"); subprocess.run(["osascript", "-e", 'tell application "Safari" to close every window']); abre("Se cierra la pestaña"); time.sleep(4); print("   ", E.osascript('tell application "Safari" to get URL of tabs of windows'), E.osascript('tell application "Safari" to close every window'), flush=True); fin(35); cierra()


def nativa():
    """Una instalación nueva en un Mac sin Rosetta."""
    if os.uname().machine != "arm64": return
    sh("sudo rm -rf /Library/Apple/usr/share/rosetta /Library/Apple/usr/libexec/oah; sudo launchctl bootout system/com.apple.oahd; sudo pkill oahd; sleep 2; arch -x86_64 /usr/bin/true; echo x86_64=$?")
    pide("nada"); abre("Sin Rosetta"); time.sleep(2); print("   ", traducido(), flush=True); app("a.terminate"); fin(); cierra()


{"ventanas": ventanas, "dock": dock, "nativa": nativa}[sys.argv[1]]()
