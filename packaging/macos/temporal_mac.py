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


def desplaza(): return ev("get value of scroll bars of scroll area 1 of window 1 of " + proc())[:60]


def ventana(name, que, codes=(36,), foto_=""):
    pide(que); print("==> " + name, flush=True); subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); time.sleep(4)
    print("   delante=%s · foco=%s · ventanas=%s · desplazamiento=%s" % (front(), ev('get {role, name} of (value of attribute "AXFocusedUIElement" of %s)' % proc())[:90], ev("get {name, name of buttons} of windows of " + proc()),
          desplaza() if que == "update" else "-"), flush=True)
    if foto_: foto(foto_)
    for i, c in enumerate(codes):
        ev("key code %d" % c); time.sleep(.6)
        if i < len(codes) - 1: print("   tecla %d → desplazamiento=%s" % (c, desplaza()), flush=True)
    time.sleep(1); print("   → respuesta=%r" % (T / "r.txt").read_text().strip(), flush=True); cierra()


def ventanas():
    """¿Desde dónde se leen las novedades? ¿Responde todo al teclado?"""
    instala(); (T / "notas.txt").write_text("Novedades\n\n- Una prueba con tildes: áéíóú\n" + "".join("- Línea %d\n" % i for i in range(40)))
    src = (MAC / "dock.js").read_text(); pone = "    view.string = notes || texts.update_fallback;\n"; fin_ = "    alert.window.title = texts.update_title;\n"; assert src.count(pone) == src.count(fin_) == 1
    tk1 = src.replace(pone, "    view.layoutManager;\n" + pone)
    baja = src.replace(fin_, fin_ + "    view.performSelectorWithObjectAfterDelayInModes('scrollToBeginningOfDocument:', $(), 0.5, modes);\n")
    boton = src.replace(fin_, fin_ + "    alert.window.performSelectorWithObjectAfterDelayInModes('makeFirstResponder:', alert.buttons.objectAtIndex(0), 0.5, modes);\n")
    ventana("elegida · Intro", "update", foto_="velegida"); ventana("elegida · av pág, Intro", "update", (121, 36)); ventana("elegida · Escape", "update", (53,)); ventana("elegida · Intro numérico", "update", (76,))
    for name, code in (("textkit1", tk1), ("desplaza", baja), ("botón", boton)): (MAC / "dock.js").write_text(code); ventana(name + " · Intro", "update", foto_="v" + name.replace("ó", "o"))
    (T / "notas.txt").write_text("Novedades\n\n" + "\n\n".join("• " + "Una explicación larga que ocupa varias líneas del campo de las novedades. " * 4 for _ in range(9)))
    for name, code in (("textkit1", tk1), ("elegida", src)): (MAC / "dock.js").write_text(code); ventana(name + " · párrafos · flecha, Intro", "update", (125, 36), "p" + name)
    ventana("aviso · Intro", "notice", foto_="aviso")


def menu(*wanted):
    ev(ICONO + 'perform action "AXShowMenu"'); time.sleep(1.2); names = ev(ICONO + "get name of menu items of menu 1"); print("   menú:", names, flush=True)
    for w in wanted:
        if w in names.split(", "): return print("   pulsa", w, ev(ICONO + 'click menu item "%s" of menu 1' % w), flush=True)
    print("   NO ESTÁ", wanted, flush=True)


def dock():
    if subprocess.run(["sw_vers", "-productVersion"], stdout=subprocess.PIPE).stdout.startswith(b"15"): return
    instala(); pide("nada"); (T / "notas.txt").write_text("Novedades\n\n- Una\n")
    abre("Se abre", 8); estado("abierta"); print("   ", traducido(), flush=True); foto("a1")
    subprocess.run(["open", str(APP)]); time.sleep(3); estado("abierta otra vez"); print("pulsar el icono:", ev(ICONO + 'perform action "AXPress"')); time.sleep(3); estado("pulsado el icono")
    print("delante", front(), app("a.activateWithOptions(3)")); time.sleep(1.5); print("delante", front(), "· menús", ev("get name of menu bar items of menu bar 1 of " + proc()), ev("get name of menu items of menu 1 of menu bar item 2 of menu bar 1 of " + proc()), ev('get value of attribute "AXTitle" of ' + proc()), flush=True); foto("amenu", arriba=60)
    menu("Quit", "Salir"); fin(); cierra()
    abre("Cmd+Q"); time.sleep(1); app("a.activateWithOptions(3)"); time.sleep(1.5); ev('keystroke "q" using command down'); fin(); cierra()
    abre("Quit"); app("a.terminate"); fin(); cierra()
    abre("Forzar salida"); app("a.forceTerminate"); fin(); cierra()
    abre("Forzar salida desde el Dock"); time.sleep(1); menu("Force Quit", "Forzar salida"); time.sleep(1); fin(); cierra()
    print("==> Dos veces seguidas"); [subprocess.run(["open", str(APP)]) for _ in range(2)]; time.sleep(9); estado("abierta dos veces"); cierra()
    abre("TERM al lanzador"); subprocess.run(["pkill", "-TERM", "-f", "NeverRed.app/Contents/MacOS/NeverRed"]); fin(); cierra()
    abre("KILL al lanzador"); subprocess.run(["pkill", "-KILL", "-f", "NeverRed.app/Contents/MacOS/NeverRed"]); time.sleep(2); print("  ", todo(), flush=True); cierra()
    js = (MAC / "dock.js").read_text(); (MAC / "dock.js").write_text("esto no es un programa"); abre("dock.js no vale"); time.sleep(2); estado("abierta"); cierra()
    pide("notice"); print("==> dock.js no vale, y hay un aviso"); subprocess.run(["open", str(APP)]); time.sleep(5); print("  ", ev('get {name, name of windows, name of buttons of windows} of (every process whose name is "NeverRed" or name is "osascript")')); cierra(); (MAC / "dock.js").write_text(js)
    pide("espera"); abre("Salir mientras busca versiones", 3); app("a.terminate"); fin(); print("   respuesta=%r" % (T / "r.txt").read_text()); cierra()
    for k, f in (("Dock", lambda: menu("Quit", "Salir")), ("terminate", lambda: app("a.terminate")), ("forzar", lambda: app("a.forceTerminate"))):
        pide("update"); abre("Salir con la ventana abierta: " + k, 4); f(); fin(); print("   respuesta=%r" % (T / "r.txt").read_text(), "delante", front()); cierra()



def pestana():
    """D-113: ¿se puede ocultar y cerrar la pestaña con el teclado?"""
    instala(); pide("nada"); subprocess.run(["pkill", "-x", "Safari"]); abre("Pestaña oculta")
    teclas = lambda k: E.osascript('tell application "System Events" to tell process "Safari"\nset frontmost to true\ndelay 1\n%s\ndelay 2\nget name of front window\nend tell' % k)
    for _ in range(20):
        if teclas("").startswith("NeverRed"): break
    print("   al abrir:", teclas(""), "· ventanas:", ev('get name of windows of process "Safari"'), flush=True); foto("p1", arriba=300)
    print("   ⌘T:", teclas('keystroke "t" using command down'), flush=True); foto("p2", arriba=300); time.sleep(45); print("   a los 45 s:", todo(), flush=True)
    print("   ⌃⇥:", teclas("key code 48 using control down"), flush=True); foto("p3", arriba=300)
    print("   ⌘W:", teclas('keystroke "w" using command down'), flush=True); foto("p4", arriba=300); fin(14); cierra()


PAGINA = b"""<!doctype html><title>prueba</title><p>prueba</p><script>
const via = new URLSearchParams(location.search).get('v');
const manda = ev => { const body = JSON.stringify({ ev, hidden: document.hidden });
  if (via === 'fetch') fetch('/p', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, keepalive: true }).catch(() => {});
  else navigator.sendBeacon('/p', new Blob([body], { type: 'application/json' })); };
for (const [t, ev] of [[document, 'visibilitychange'], [window, 'pagehide'], [window, 'beforeunload'], [window, 'unload'], [window, 'blur']]) t.addEventListener(ev, () => manda(ev));
setInterval(() => manda('late'), 2000);
</script>"""


def cierre():
    """D-113: que llega al servidor cuando Safari cierra una pestana."""
    import http.server, json, threading
    instala(); pide("nada"); log = DATA / "server.log"; visto = []
    s = APP / "Contents/Resources/app/backend/server.py"; t = s.read_text(encoding="utf-8"); a = '        tab_seen(tab, hidden=body.get("hidden") is True,'
    assert t.count(a) == 1
    s.write_text(t.replace(a, '        print("PING %.2f %s hidden=%s closing=%s" % (time.time(), tab[:6], body.get("hidden"), body.get("closing")), flush=True)\n' + a), encoding="utf-8")

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def responde(self, tipo, b): self.send_response(200); self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self.responde("text/html", PAGINA)
        def do_POST(self): b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); visto.append((time.time(), "%(ev)s hidden=%(hidden)s" % b)); self.responde("application/json", b"{}")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
    teclas = lambda k: E.osascript('tell application "System Events" to tell process "Safari"\nset frontmost to true\ndelay 1\n%s\ndelay 2\nget name of front window\nend tell' % k)
    W, NUEVA, ATRAS, Q = 'keystroke "w" using command down', 'keystroke "t" using command down', "key code 48 using control down", 'keystroke "q" using command down'

    def cierra_con(orden, title):
        for _ in range(12):
            if teclas("").startswith(title): break
        time.sleep(3)
        for k in orden[:-1]: teclas(k)
        t0 = time.time(); print("   queda a la vista:", teclas(orden[-1])[:70], flush=True); return t0
    def lista(items, t0):
        for at, x in items:
            if at > t0 - 3: print("     %+7.2f s  %s" % (at - t0, x), flush=True)

    for via in ("fetch", "beacon"):
        print("==> Página de prueba, sin service worker: " + via, flush=True); subprocess.run(["pkill", "-x", "Safari"]); time.sleep(1.5); del visto[:]
        subprocess.run(["open", "-a", "Safari", "http://127.0.0.1:%d/?v=%s" % (srv.server_port, via)]); t0 = cierra_con((NUEVA, ATRAS, W), "prueba"); time.sleep(25); lista(visto, t0)
    for name, orden, seconds in (("la única pestaña, Cmd+W", (W,), 40), ("dos pestañas, Cmd+W", (NUEVA, ATRAS, W), 150), ("salir de Safari, Cmd+Q", (Q,), 60)):
        subprocess.run(["pkill", "-x", "Safari"]); time.sleep(1.5); abre(name); t0 = cierra_con(orden, "NeverRed")
        while time.time() - t0 < seconds and vivo(): time.sleep(.5)
        print("   servidor %s a los %.1f s" % ("VIVO" if vivo() else "parado", time.time() - t0), flush=True)
        lista([(float(l.split(" ", 2)[1]), l.split(" ", 2)[2]) for l in log.read_text(errors="replace").splitlines() if l.startswith("PING")], t0); cierra()


VIEJA = Path("/Applications/Anterior/NeverRed.app")


def como_finder(name, app_, foto_, seconds=14):
    """«open» pasa a la app sus variables: se le dejan las que da el Finder."""
    print("==> " + name, flush=True); t0 = time.time(); subprocess.run(["env", "-i", "HOME=" + str(Path.home()), "USER=runner", "PATH=/usr/bin:/bin:/usr/sbin:/sbin", "/usr/bin/open", str(app_)])
    while not vivo() and time.time() - t0 < seconds: time.sleep(.3)
    print("   %s a los %.1f s" % ("RESPONDE" if vivo() else "NO RESPONDE", time.time() - t0), flush=True)
    for p_ in pids("NeverRed.app/Contents/MacOS/NeverRed")[:1]:
        e = subprocess.run(["ps", "eww", "-o", "command=", "-p", p_], stdout=subprocess.PIPE).stdout.decode(errors="replace").split()
        print("   lanzador:", [x for x in e if x.startswith(("PATH=", "LANG=", "DEVELOPER_DIR="))], flush=True)
    for p_ in pids("Resources/app/backend/server.py")[:1]:
        e = subprocess.run(["ps", "eww", "-o", "command=", "-p", p_], stdout=subprocess.PIPE).stdout.decode(errors="replace").split()
        print("   servidor:", e[0], [x for x in e if x.startswith("SSL_CERT_FILE=")], flush=True)
    print("   avisos:", ev('get {name, name of windows, value of static texts of windows, name of buttons of windows} of (every process whose name is "osascript" or name is "NeverRed")')[:500], "· herramientas de Apple:", ev('get name of every process whose name contains "Developer Tools"'), flush=True)
    sh("tail -3 '%s/update.log'" % DATA); foto(foto_)
    subprocess.run(["pkill", "-f", "Install Command Line Developer Tools"]); cierra(); sh("cat '%s/server.log' | grep -v GET | tail -5" % DATA)


def limpio():
    """D-163: un Mac sin las herramientas de Apple y con el Python que se baja de python.org."""
    instala()
    sh("git fetch -q --depth 1 origin tag v2.22.0 && rm -rf /tmp/v222 && mkdir /tmp/v222 && git archive v2.22.0 | tar -x -C /tmp/v222 && cd /tmp/v222 && sh packaging/macos/build.sh 2.22.0 2>&1 | tail -1 && hdiutil attach -quiet -nobrowse dist/NeverRed-macOS-2.22.0.dmg && mkdir -p '%s' && cp -R /Volumes/NeverRed/NeverRed.app '%s' && hdiutil detach -quiet /Volumes/NeverRed; ls '%s/Contents/MacOS'" % (VIEJA.parent, VIEJA.parent, VIEJA), 200)
    sh("curl -fsSL -o /tmp/python.pkg https://www.python.org/ftp/python/3.14.6/python-3.14.6-macos11.pkg; pkgutil --check-signature /tmp/python.pkg | head -4; ls -la /usr/local/bin/python3* /opt/homebrew/bin/python3 /Library/Frameworks/Python.framework/Versions; xcode-select -p", 150)
    quita = "for f in /Applications/Xcode*.app; do sudo mv \"$f\" \"$f.quitada\"; done; sudo mv /Library/Developer/CommandLineTools /Library/Developer/CommandLineTools.quitada; for f in /usr/local/bin/python3 /opt/homebrew/bin/python3; do [ -L $f ] && sudo mv $f $f.quitado; done; ls -la /var/db/xcode_select_link; sudo rm -f /var/db/xcode_select_link"
    pone = "for f in /Applications/Xcode*.quitada /Library/Developer/CommandLineTools.quitada; do sudo mv \"$f\" \"${f%.quitada}\"; done; sudo xcode-select -r; xcode-select -p"
    try:
        sh(quita); sh("xcode-select -p; echo rc=$?; ls /usr/local/bin /opt/homebrew/bin | grep -i python", 20)
        como_finder("sin ningún Python", APP, "limpio0", 8)
        sh("sudo installer -pkg /tmp/python.pkg -target /; ls -la /usr/local/bin/python3; /usr/local/bin/python3 -V", 200)
        como_finder("2.22.0 con el Python de python.org", VIEJA, "limpio1", 12)
        como_finder("esta versión con el Python de python.org", APP, "limpio2")
        web = "/usr/local/bin/python3 -c \"import urllib.request as u; print(u.urlopen('https://www.python.org/', timeout=10).status)\" 2>&1 | tail -1"
        sh("env -u SSL_CERT_FILE " + web); sh("SSL_CERT_FILE=/etc/ssl/cert.pem " + web); sh("ls -la /etc/ssl/cert.pem")
    finally:
        sh(pone)


{"ventanas": ventanas, "dock": dock, "limpio": limpio, "pestana": pestana, "cierre": cierre}[sys.argv[1]]()
