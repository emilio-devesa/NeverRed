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


def backup_names(dest):
    """Copias de `dest`, de la más antigua a la más reciente."""
    # Sin la extensión: así `…-101500-2` va detrás de `…-101500`.
    return sorted((f for f in os.listdir(dest)
                   if f.startswith("neverred-") and f.endswith(".db")),
                  key=lambda f: f[:-3])


def create_backup(db_path, dest, keep=14):
    """Crea una copia consistente y devuelve su ruta.

    Conserva las `keep` más recientes; con None no elimina ninguna.

    La API de backup de SQLite vuelca una foto transaccional (un cp del .db con
    WAL activo quedaría incompleto/corrupto). El temporal nace 0600 con
    `mkstemp` y el `umask` 077 cubre los ficheros auxiliares de SQLite (S-09).
    """
    if not os.path.isfile(db_path):
        raise FileNotFoundError(
            "No existe la BD: %s (¿arrancaste el servidor alguna vez?)" % db_path)
    if keep is not None and keep < 1:
        raise ValueError("Hay que conservar al menos 1 copia.")
    old_umask = os.umask(0o077)
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError:
        os.umask(old_umask)
        raise
    stem = name = "neverred-%s" % time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while os.path.exists(os.path.join(dest, name + ".db")):
        n += 1
        name = "%s-%d" % (stem, n)
    name += ".db"
    out = os.path.join(dest, name)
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

        if keep is not None:
            for old in backup_names(dest)[:-keep]:
                if old != name:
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
    if args.keep < 1:
        ap.error("--keep debe ser 1 o más")
    try:
        out = create_backup(args.db, args.dest, args.keep)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    print("Backup OK: %s (conservadas: %d)" % (out, len(backup_names(args.dest))))


if __name__ == "__main__":
    main()
