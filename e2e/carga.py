#!/usr/bin/env python3
"""Medición de capacidad de NeverRed (D-95). Solo para desarrollo.

Arranca un servidor local con una BD temporal y usuarios sintéticos (nunca
datos reales ni servicios externos), mide y lo borra todo al terminar:

1. inicios de sesión por segundo, con PBKDF2 real (600 000 iteraciones);
2. guardados de libros de unos 1000 asientos, varios usuarios a la vez;
3. los mismos guardados durante una ráfaga de inicios de sesión;
4. guardados de libros de 9 MB, de doce equipos a la vez (S-70).

Al final dice cuánta memoria ha llegado a ocupar el servidor.

Uso:
    python3 e2e/carga.py [--segundos 10] [--usuarios 20] [--rafaga 64] [--solo-grandes]

Los resultados dependen de la máquina: mídelo también en el servidor de
destino y anota las cifras en docs/ops/produccion.md.
"""
import argparse
import http.client
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from demo import demo_data  # noqa: E402

try:
    import resource
except ImportError:  # Windows
    resource = None

PASSWORD = "carga-secreta-123"
BIG = 12  # equipos que guardan un libro de 9 MB a la vez


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ledger(entries=1000):
    """Libro sintético válido: las cuentas de la demo y sus asientos repetidos."""
    base = demo_data()
    out = []
    for i in range(entries):
        src = base["entries"][i % len(base["entries"])]
        out.append(dict(src, id="c%05d" % i, n=i + 1,
                        date="2026-%02d-%02d" % (i % 12 + 1, i % 28 + 1),
                        desc="Asiento sintético %d" % i))
    return dict(base, entries=out, seq=entries + 1, recurring=[], budgets={})


def big_ledger(entries=45000):
    """El texto de un libro de unos 9 MB, cerca del máximo que acepta el servidor."""
    base = ledger(1000)
    rows = [json.dumps(dict(base["entries"][i % 1000], id="g%05d" % i, n=i + 1))
            for i in range(entries)]
    head = json.dumps(dict(base, entries=[], seq=entries + 1))
    return head.replace('"entries": []', '"entries": [' + ", ".join(rows) + "]").encode()


class Client:
    def __init__(self, port):
        self.port = port

    def call(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(headers or {})
        start = time.perf_counter()
        if not isinstance(body, (bytes, type(None))):
            body = json.dumps(body)
        con.request(method, path, body, hdrs)
        res = con.getresponse()
        raw = res.read()
        ms = (time.perf_counter() - start) * 1000
        etag = res.headers.get("ETag")
        con.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        return res.status, data, ms, etag


def summary(name, times, statuses, seconds):
    ok = sum(1 for s in statuses if s == 200)
    busy = sum(1 for s in statuses if s == 503)
    other = len(statuses) - ok - busy
    q = sorted(times)
    p = (lambda f: q[min(len(q) - 1, int(f * len(q)))]) if q else (lambda f: float("nan"))
    codes = sorted({st for st in statuses if st not in (200, 503)})
    detail = " (%s)" % ", ".join("%d×%d" % (statuses.count(c), c) for c in codes) if codes else ""
    print("| %s | %d | %.1f | %.0f | %.0f | %.0f | %d | %d%s |" % (
        name, ok, ok / seconds, statistics.median(q) if q else float("nan"),
        p(0.95), max(q) if q else float("nan"), busy, other, detail))


def run_for(seconds, worker, n):
    times, statuses, lock = [], [], threading.Lock()
    stop = time.monotonic() + seconds

    def loop(i):
        while time.monotonic() < stop:
            status, ms = worker(i)
            with lock:
                times.append(ms)
                statuses.append(status)
    threads = [threading.Thread(target=loop, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    return threads, times, statuses


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--segundos", type=int, default=10)
    ap.add_argument("--usuarios", type=int, default=20)
    ap.add_argument("--rafaga", type=int, default=64, help="clientes iniciando sesión a la vez")
    ap.add_argument("--solo-grandes", action="store_true", help="solo los libros de 9 MB")
    ap.add_argument("--registro", metavar="FICHERO", help="guarda aquí la salida del servidor")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="neverred-carga-")
    port = free_port()
    env = dict(os.environ, NEVERRED_DB=os.path.join(tmp, "neverred.db"),
               NEVERRED_RATE_MAX="1000000", NEVERRED_PING_MAX="1000000",
               NEVERRED_SECRET_KEY="clave-de-la-prueba-de-carga-0123456789",
               NEVERRED_TRUST_PROXY="1",  # para poder ser doce equipos distintos
               # macOS se guarda bloques ya liberados, y contarían como del servidor.
               MallocLargeCache="0",
               PYTHONDONTWRITEBYTECODE="1")
    for name in ("NEVERRED_VERIFY_EMAIL", "NEVERRED_INACTIVE_DAYS", "NEVERRED_FAST_HASH",
                 "NEVERRED_TELEMETRY_SINK", "NEVERRED_BACKUP_DIR"):
        env.pop(name, None)
    log = open(args.registro, "w") if args.registro else subprocess.DEVNULL
    server = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "backend", "server.py"),
         "--host", "127.0.0.1", "--port", str(port)],
        env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        c = Client(port)
        for _ in range(100):
            try:
                if c.call("GET", "/api/health")[0] == 200:
                    break
            except OSError:
                time.sleep(0.1)
        doc = ledger()
        size = len(json.dumps(doc))
        users = BIG if args.solo_grandes else max(BIG, args.usuarios)
        savers, logins = [], []
        for i in range(users):
            st, data, _, _ = c.call("POST", "/api/register", {
                "name": "Carga", "email": "guarda-%d@carga.invalid" % i, "password": PASSWORD})
            assert st == 201, (st, data)
            st, _, _, etag = c.call("PUT", "/api/data", doc,
                                    {"Authorization": "Bearer " + data["token"]})
            assert st == 200, st
            savers.append({"token": data["token"], "etag": etag, "n": 0})
        for i in range(0 if args.solo_grandes else args.rafaga):
            email = "entra-%d@carga.invalid" % i
            st, _, _, _ = c.call("POST", "/api/register",
                                 {"name": "Carga", "email": email, "password": PASSWORD})
            assert st == 201, st
            logins.append(email)

        def login(i):
            st, _, ms, _ = c.call("POST", "/api/login",
                                  {"email": logins[i % len(logins)], "password": PASSWORD})
            return st, ms

        def save(i):
            s = savers[i]
            s["n"] += 1
            body = dict(doc, entries=[dict(doc["entries"][0], desc="Cambio %d" % s["n"])]
                        + doc["entries"][1:])
            st, _, ms, etag = c.call("PUT", "/api/data", body, {
                "Authorization": "Bearer " + s["token"], "If-Match": s["etag"]})
            if st == 200 and etag:
                s["etag"] = etag
            return st, ms

        print("Máquina: %s, %d núcleos, Python %s" % (
            sys.platform, os.cpu_count() or 0, sys.version.split()[0]))
        print("Libro: %d asientos, %d KB por guardado\n" % (len(doc["entries"]), size // 1024))
        print("| Escenario | Correctas | Por segundo | p50 ms | p95 ms | máx. ms | 503 | Otros |")
        print("|---|---|---|---|---|---|---|---|")
        sec = args.segundos

        if not args.solo_grandes:
            threads, times, statuses = run_for(sec, login, os.cpu_count() or 2)
            for t in threads:
                t.join()
            summary("Inicios de sesión (%d a la vez)" % (os.cpu_count() or 2), times, statuses, sec)

            threads, times, statuses = run_for(sec, save, args.usuarios)
            for t in threads:
                t.join()
            summary("Guardados (%d usuarios a la vez)" % args.usuarios, times, statuses, sec)

            lt, ltimes, lstatuses = run_for(sec, login, args.rafaga)
            st_, stimes, sstatuses = run_for(sec, save, args.usuarios)
            for t in lt + st_:
                t.join()
            summary("Guardados durante la ráfaga", stimes, sstatuses, sec)
            summary("Ráfaga de inicios (%d a la vez)" % args.rafaga, ltimes, lstatuses, sec)

        book = big_ledger()

        def save_big(i):
            st, _, ms, _ = c.call("PUT", "/api/data", book, {
                "Authorization": "Bearer " + savers[i]["token"],
                "X-Forwarded-For": "10.0.0.%d" % (i + 1)})
            return st, ms

        start = time.monotonic()  # los últimos esperan su turno bastante después de `sec`
        threads, times, statuses = run_for(sec, save_big, BIG)
        for t in threads:
            t.join()
        summary("Guardados de %.0f MB (%d a la vez)" % (len(book) / 1e6, BIG),
                times, statuses, time.monotonic() - start)
        # Sin memoria, el sistema mata al servidor a mitad de los guardados.
        if server.poll() is not None or not statuses or set(statuses) - {200, 503}:
            sys.exit("El servidor no ha aguantado (%s)." % server.poll())
    finally:
        server.terminate()
        server.wait(timeout=10)
        if resource:
            peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            print("\nMemoria máxima del servidor: %d MB"
                  % (peak / (1e6 if sys.platform == "darwin" else 1e3)))
        shutil.rmtree(tmp, ignore_errors=True)
        if args.registro:
            log.close()


if __name__ == "__main__":
    main()
