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
    if recorte: subprocess.run(["sips", "-c", str(recorte), "1400", "--cropOffset", str(recorte_y(f, recorte)), "0", f], stdout=subprocess.DEVNULL)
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
    out = open(T / "salida.txt", "w"); p = subprocess.Popen(["osascript", "-l", "JavaScript", "packaging/macos/update-dialog.js", "v9.0.1", str(T / "notas.txt"), "9.0.0", "", "packaging/i18n/es.txt"], stdout=out, stderr=subprocess.STDOUT)
    time.sleep(6); foto("aviso"); print("pid", p.pid, "en marcha", p.poll() is None)
    se("get name of every process"); se('get {name, background only, visible, frontmost, unix id} of every process whose name contains "script"')
    one = "(first process whose unix id is %d)" % p.pid
    for q in ("get {name, background only, visible} of " + one, "get name of every window of " + one, "get value of every static text of window 1 of " + one, "get name of every button of window 1 of " + one, "get entire contents of window 1 of " + one):
        se(q)
    sh("lsappinfo list | grep -B2 -A8 -i osascript"); t = time.time(); print("PRESS sin pulsar:", E.osascript(look, wanted, "Instalar"), "· %.1f s" % (time.time() - t), flush=True)
    print("PRESS:", E.osascript(E.PRESS, wanted, "Instalar"), flush=True); time.sleep(2); print("en marcha", p.poll() is None, "· respuesta:", open(T / "salida.txt").read(), flush=True)
    if p.poll() is None: se("click button \"Instalar\" of window 1 of " + one); time.sleep(2); print("en marcha", p.poll() is None, "· respuesta:", open(T / "salida.txt").read(), flush=True); p.kill()
    print("==> Aviso de que ha fallado"); texto = "No se ha podido instalar la versión 9.0.2. Sigues con la 9.0.1 y tus datos no han cambiado.\n\nPuedes instalarla a mano desde\nhttps://github.com/emilio-devesa/NeverRed/releases/latest"
    p = subprocess.Popen(["osascript", "-e", "on run argv", "-e", "display alert (item 1 of argv) message (item 2 of argv) as warning giving up after 120", "-e", "end run", "Actualización de NeverRed", texto])
    time.sleep(5); foto("fallo"); one = "(first process whose unix id is %d)" % p.pid
    se("get {name, background only, visible} of " + one); se("get entire contents of window 1 of " + one); se("get value of every static text of window 1 of " + one)
    print("PRESS:", E.osascript(E.PRESS, "No se ha podido instalar la versión 9.0.2. Sigues con la 9.0.1", ""), flush=True); time.sleep(2); print("en marcha", p.poll() is None); p.poll() is None and p.kill()


def dock():
    data = Path.home() / "Library/Application Support/NeverRed"; sh("defaults write -g AppleLanguages -array es-ES; sh packaging/macos/build.sh 9.9.9 2>&1 | tail -3", 200)
    sh("hdiutil attach -quiet -nobrowse dist/NeverRed-macOS-9.9.9.dmg && cp -R /Volumes/NeverRed/NeverRed.app /Applications/ && hdiutil detach -quiet /Volumes/NeverRed; ls /Applications | grep -i never", 90)
    puerto = lambda: (data / "server.port").read_text() if (data / "server.port").exists() else ""
    vivo = lambda: subprocess.run("p=$(cat '%s/server.port' 2>/dev/null) && curl -sf --max-time 2 http://127.0.0.1:$p/api/health >/dev/null" % data, shell=True).returncode == 0
    lanzador = lambda: subprocess.run(["pgrep", "-f", "NeverRed.app/Contents/MacOS/NeverRed"], stdout=subprocess.PIPE).stdout.decode().split()
    def abre():
        subprocess.run("env -u LANG -u LC_ALL -u LC_CTYPE open /Applications/NeverRed.app", shell=True); t0 = time.time()
        while not vivo() and time.time() - t0 < 60: time.sleep(.3)
        print("abierta en %.1f s, puerto %s, lanzador %s" % (time.time() - t0, puerto(), lanzador()), flush=True); return t0
    print("==> El icono"); t0 = abre()
    for when in (4, 12, 25, 45, 75, 125):
        time.sleep(max(0, t0 + when - time.time()))
        for k in "abc": foto("dock%03d%s" % (when, k), 110); time.sleep(.17)
        sh("lsappinfo list | grep -A9 '\"NeverRed\"'")
    def salir(name, how):
        print("==> " + name); 
        if not vivo(): abre(); time.sleep(8)
        t = time.time(); how()
        for i in range(14):
            print("tras %.1f s: servidor %s, lanzador %s" % (time.time() - t, vivo(), lanzador()), flush=True)
            if not vivo() and not lanzador(): break
            time.sleep(2.5)
        foto("tras-" + name.split()[0].lower())
        subprocess.run(["pkill", "-f", "NeverRed.app/Contents/MacOS/NeverRed"]); subprocess.run(["pkill", "-f", "Resources/app/backend/server.py"]); time.sleep(3)
    icono = 'tell process "Dock" to tell (first UI element of list 1 whose name is "NeverRed") to '
    def menu():
        se('get name of UI elements of list 1 of process "Dock"'); se(icono + 'perform action "AXShowMenu"'); time.sleep(1.5); foto("menu"); se(icono + "get name of menu items of menu 1"); se(icono + "click (last menu item of menu 1)")
    salir("Menú del Dock", menu); salir("Quit de AppleScript", lambda: sh("osascript -e 'with timeout of 20 seconds' -e 'tell application \"NeverRed\" to quit' -e 'end timeout'", 40))
    salir("TERM al lanzador", lambda: sh("pkill -TERM -f NeverRed.app/Contents/MacOS/NeverRed")); salir("KILL al lanzador (forzar la salida)", lambda: sh("pkill -KILL -f NeverRed.app/Contents/MacOS/NeverRed"))


{"dialogo": dialogo, "dock": dock}[sys.argv[1]]()
