#!/usr/bin/env python3
"""Copia de seguridad de la base de datos de NeverRed.

Crea una copia con fecha en el directorio de destino y conserva
solo las N más recientes.

Uso:
    python3 backend/backup.py [--db backend/neverred.db] [--dest backend/backups] [--keep 14]

Para automatizarla cada noche (cron):
    0 3 * * * /usr/bin/python3 /ruta/a/neverred/backend/backup.py >> /var/log/neverred-backup.log 2>&1
"""
import argparse
import os
import sqlite3
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def create_backup(db_path, dest, keep=14):
    """Crea una copia consistente y devuelve su ruta.

    La API de backup de SQLite vuelca una foto transaccional (un cp del .db con
    WAL activo quedaría incompleto/corrupto). El temporal nace 0600 con
    `mkstemp` y el `umask` 077 cubre los ficheros auxiliares de SQLite (S-09).
    """
    if not os.path.isfile(db_path):
        raise FileNotFoundError(
            "No existe la BD: %s (¿arrancaste el servidor alguna vez?)" % db_path)
    os.makedirs(dest, exist_ok=True)
    name = "neverred-%s.db" % time.strftime("%Y%m%d-%H%M%S")
    out = os.path.join(dest, name)
    old_umask = os.umask(0o077)
    fd, tmp = tempfile.mkstemp(dir=dest, prefix=name + ".", suffix=".tmp")
    os.close(fd)
    renamed = False
    try:
        src = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(db_path),
                              uri=True, timeout=30)
        try:
            dst = sqlite3.connect(tmp)
            try:
                src.backup(dst)
                dst.execute("PRAGMA journal_mode=DELETE")
                dst.commit()
            finally:
                dst.close()
        finally:
            src.close()
        os.chmod(tmp, 0o600)
        os.rename(tmp, out)
        renamed = True

        snaps = sorted(f for f in os.listdir(dest)
                       if f.startswith("neverred-") and f.endswith(".db"))
        for old in snaps[:max(0, len(snaps) - keep)]:
            os.remove(os.path.join(dest, old))
        return out
    finally:
        os.umask(old_umask)
        if not renamed:
            try:
                os.remove(tmp)
            except OSError:
                pass


def main():
    ap = argparse.ArgumentParser(description="Backup de la BD de NeverRed.")
    ap.add_argument("--db", default=os.environ.get(
        "NEVERRED_DB", os.path.join(HERE, "neverred.db")))
    ap.add_argument("--dest", default=os.path.join(HERE, "backups"))
    ap.add_argument("--keep", type=int, default=14)
    args = ap.parse_args()
    try:
        out = create_backup(args.db, args.dest, args.keep)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    snaps = [f for f in os.listdir(args.dest)
             if f.startswith("neverred-") and f.endswith(".db")]
    print("Backup OK: %s (conservadas: %d)" % (out, min(len(snaps), args.keep)))


if __name__ == "__main__":
    main()
