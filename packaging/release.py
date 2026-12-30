#!/usr/bin/env python3
"""Comprobaciones al publicar una versión. Las llaman los flujos de GitHub.

    python3 packaging/release.py check v2.22.0
        Falla si la etiqueta no es la versión que dice la app (VERSION, en
        backend/config.py) o si el CHANGELOG no tiene su apartado (D-148).

    python3 packaging/release.py docker-tags v2.22.0 < publicadas.txt
        Qué etiquetas de Docker pasan a ser esta versión al publicarla: `X.Y` y
        `latest`, si no hay ya una más nueva (DP-36). La entrada son las etiquetas
        de todas las versiones publicadas, también esta, una por línea.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def check(tag):
    version = re.search(r'(?m)^VERSION = .*"(\d+\.\d+\.\d+)"\)$', read("backend/config.py")).group(1)
    if tag != "v" + version:
        sys.exit("La etiqueta es «%s», pero la app dice que es la %s (VERSION, en backend/config.py)."
                 % (tag, version))
    entry = re.search(r"(?ms)^## %s — \S[^\n]*\n(.*?)(?=^## |\Z)" % re.escape(tag), read("CHANGELOG.md"))
    if not (entry and entry.group(1).strip()):
        sys.exit("Falta en CHANGELOG.md el apartado «## %s — resumen», o está vacío." % tag)
    print("%s coincide con la versión de la app y tiene su apartado en el CHANGELOG." % tag)


def number(tag):
    """(X, Y, Z), o None si no es una versión de esta app (`native-v1.0.0`)."""
    found = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)
    return tuple(int(n) for n in found.groups()) if found else None


def docker_tags(tag, published):
    if tag not in published or not number(tag):
        sys.exit("«%s» no está entre las versiones publicadas: no se cambia ninguna etiqueta." % tag)
    versions = [number(t) for t in published if number(t)]
    this = number(tag)
    if this == max(v for v in versions if v[:2] == this[:2]):
        print("%d.%d" % this[:2])
    if this == max(versions):
        print("latest")


def main():
    command, tag = sys.argv[1:] if len(sys.argv) == 3 else ("", "")
    if command == "check":
        check(tag)
    elif command == "docker-tags":
        docker_tags(tag, sys.stdin.read().split())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
