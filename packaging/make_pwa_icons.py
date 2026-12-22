#!/usr/bin/env python3
"""Genera los iconos PNG de la PWA a partir de icon.svg (U-25, U-26):

- assets/icon-192.png y assets/icon-512.png: el icono tal cual, con fondo
  transparente (`purpose: any` del manifiesto);
- assets/icon-maskable-512.png: fondo lleno y dibujo en la zona segura, para
  los iconos adaptables de Android (`purpose: maskable`);
- assets/apple-touch-icon.png (180 px): opaco y a sangre, porque iOS no admite
  SVG ni transparencia en la pantalla de inicio y redondea él las esquinas.

Solo en macOS: dibuja con packaging/macos/icon.js (AppKit, de serie). Los PNG
van en el repositorio, como assets/icon.ico: vuelve a generarlos si cambia
icon.svg.

Uso: python3 packaging/make_pwa_icons.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# (estilo de icon.js, lado, fichero en assets/)
ICONS = (
    ("windows", 192, "icon-192.png"),
    ("windows", 512, "icon-512.png"),
    ("maskable", 512, "icon-maskable-512.png"),
    ("opaque", 180, "apple-touch-icon.png"),
)


def main():
    if sys.platform != "darwin":
        raise SystemExit("make_pwa_icons.py necesita macOS (dibuja con AppKit).")
    for style, side, name in ICONS:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["osascript", "-l", "JavaScript",
                            os.path.join(ROOT, "packaging", "macos", "icon.js"),
                            os.path.join(ROOT, "icon.svg"), tmp, str(side), style],
                           check=True, stdout=subprocess.DEVNULL)
            out = os.path.join(ROOT, "assets", name)
            shutil.copyfile(os.path.join(tmp, "%d.png" % side), out)
        print("%s: %d px, %s" % (os.path.relpath(out, ROOT), side, style))


if __name__ == "__main__":
    main()
