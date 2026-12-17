#!/usr/bin/env python3
"""Genera assets/icon.ico (icono de NeverRed.exe, del actualizador y del
instalador) a partir de icon.svg, con el mismo dibujo que el de macOS pero
con el margen de los iconos de Windows (casi ninguno) y sin sombra.

Solo en macOS: dibuja cada tamaño con packaging/macos/icon.js (AppKit, de
serie) y los empaqueta en un .ico con imágenes PNG (Windows Vista y
posteriores). En Windows no hay con qué dibujar el SVG sin dependencias, así
que el .ico va en el repositorio: vuelve a generarlo si cambia icon.svg.

Uso: python3 packaging/windows/make_icon.py
"""
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SIZES = (16, 24, 32, 48, 64, 128, 256)


def pack_ico(images):
    """images: [(lado, bytes PNG)] -> bytes del .ico."""
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = len(head) + 16 * len(images)
    entries, data = b"", b""
    for side, png in images:
        # 0 en ancho/alto significa 256 en el formato ICO.
        entries += struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32,
                               len(png), offset + len(data))
        data += png
    return head + entries + data


def main():
    if sys.platform != "darwin":
        raise SystemExit("make_icon.py necesita macOS (dibuja con AppKit).")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["osascript", "-l", "JavaScript",
                        os.path.join(ROOT, "packaging", "macos", "icon.js"),
                        os.path.join(ROOT, "icon.svg"), tmp,
                        ",".join(str(s) for s in SIZES), "windows"],
                       check=True, stdout=subprocess.DEVNULL)
        images = []
        for side in SIZES:
            with open(os.path.join(tmp, "%d.png" % side), "rb") as f:
                images.append((side, f.read()))
    out = os.path.join(ROOT, "assets", "icon.ico")
    with open(out, "wb") as f:
        f.write(pack_ico(images))
    print("%s: %d tamaños" % (os.path.relpath(out, ROOT), len(images)))


if __name__ == "__main__":
    main()
