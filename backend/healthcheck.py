#!/usr/bin/env python3
"""Comprobación de salud del contenedor (la usa el HEALTHCHECK del Dockerfile).

Pregunta al servidor con el mismo puerto y esquema con los que arrancó: con TLS
directo u otro PORT, una dirección fija daría por averiado un contenedor sano.
Sale con 0 si responde NeverRed y con 1 en cualquier otro caso.
"""
import json
import os
import ssl
import sys
import urllib.request


def target():
    host = os.environ.get("HOST", "")
    if host in ("", "0.0.0.0", "::"):
        host = "127.0.0.1"
    if ":" in host:
        host = "[%s]" % host
    scheme = "https" if os.environ.get("NEVERRED_TLS_CERT") else "http"
    return "%s://%s:%s/api/health" % (scheme, host, os.environ.get("PORT") or "8000")


def main():
    # El certificado es de un dominio público, no de 127.0.0.1. No se manda
    # nada y la conexión no sale del contenedor: basta con saber que responde.
    context = ssl._create_unverified_context()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
    try:
        with opener.open(target(), timeout=4) as r:
            return 0 if json.load(r).get("ok") else 1
    except Exception as e:
        print("[neverred] sin respuesta: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
