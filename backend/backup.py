#!/usr/bin/env python3
"""Copia de seguridad de la base de datos de NeverRed.

Crea una copia con fecha en el directorio de destino y conserva
solo las N más recientes.

Uso:
    python3 backend/backup.py [--db backend/neverred.db] [--dest backend/backups] [--keep 14]

Para automatizarla cada noche (cron):
    0 3 * * * /usr/bin/python3 /ruta/a/neverred/backend/backup.py >> /var/log/neverred-backup.log 2>&1

Para comprobar una copia antes de fiarse de ella (simulacro de restauración):
    python3 backend/backup.py --verify backend/backups/neverred-AAAAMMDD-HHMMSS.db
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
                # Con la BD dañada, cada copia nueva echaría a una buena (D-101).
                check = dst.execute("PRAGMA integrity_check").fetchone()[0]
                if check != "ok":
                    raise sqlite3.DatabaseError("integrity_check = %s" % check)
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
        # Con una BD en WAL, SQLite deja el índice `-shm` del temporal aunque
        # la copia ya esté en modo DELETE: sobraba uno por copia (D-90).
        for leftover in ((tmp,) if not renamed else ()) + (tmp + "-shm", tmp + "-wal"):
            try:
                os.remove(leftover)
            except OSError:
                pass


# Copias automáticas del servidor (N-8): con NEVERRED_BACKUP_DIR, una al día.
BACKUP_EVERY = 86400
BACKUP_CHECK = 3600
state = "pending"  # cómo fue la última pasada (ok o failed); sale en /api/health


def backup_due(dest, now=None, every=BACKUP_EVERY):
    """¿Toca copia? Sí si no hay ninguna o la última tiene `every` segundos."""
    try:
        names = backup_names(dest)
    except OSError:
        return True
    if not names:
        return True
    newest = os.path.getmtime(os.path.join(dest, names[-1]))
    return (time.time() if now is None else now) - newest >= every


def scheduled_backup(db_path, dest, keep=14, now=None):
    """Una pasada del programador: crea la copia si toca. Ruta o None."""
    if not backup_due(dest, now):
        return None
    return create_backup(db_path, dest, keep)


def backup_loop(db_path, dest, keep=14, log=print, check_every=BACKUP_CHECK):
    """Bucle del hilo de copias. Un fallo se anota y se reintenta en la
    siguiente pasada; nunca detiene el servidor."""
    global state
    while True:
        try:
            out = scheduled_backup(db_path, dest, keep)
            state = "ok"
            if out:
                log("[neverred] Copia de seguridad creada: %s" % os.path.basename(out))
        except Exception as exc:
            state = "failed"
            log("[neverred] La copia de seguridad automática ha fallado (%s)."
                % type(exc).__name__)
        time.sleep(check_every)


def verify_backup(path):
    """Comprueba una copia sin modificarla (W-18): integridad de SQLite y que
    cada libro se lea como lo lee el servidor. Devuelve un informe con
    recuentos e identificadores de usuario; nunca datos ni correos."""
    from money import blob_to_api, parse_json_exact
    from validation import repair_data, validate_data
    if not os.path.isfile(path):
        raise FileNotFoundError("No existe la copia: %s" % path)
    con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(path), uri=True)
    try:
        check = con.execute("PRAGMA integrity_check").fetchone()[0]
        report = {"integrity": check, "users": 0, "ledgers": 0,
                  "unreadable": [], "invalid": []}
        if check != "ok":
            return report
        report["users"] = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        for user_id, payload in con.execute("SELECT user_id, data FROM user_data"):
            report["ledgers"] += 1
            try:
                blob = repair_data(parse_json_exact(payload))
                api = blob_to_api(blob)
            except Exception:
                report["unreadable"].append(user_id)
                continue
            if validate_data(api):
                # Legible pero con algo que corregir: la app lo señala al entrar.
                report["invalid"].append(user_id)
        return report
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser(description="Backup de la BD de NeverRed.")
    ap.add_argument("--verify", metavar="COPIA",
                    help="comprueba una copia en vez de crear otra (no la modifica)")
    ap.add_argument("--db", default=os.environ.get(
        "NEVERRED_DB", os.path.join(HERE, "neverred.db")))
    ap.add_argument("--dest", default=os.path.join(HERE, "backups"))
    ap.add_argument("--keep", type=int, default=14)
    args = ap.parse_args()
    if args.verify:
        try:
            r = verify_backup(args.verify)
        except (FileNotFoundError, sqlite3.DatabaseError) as exc:
            raise SystemExit("Copia NO válida: %s" % exc)
        if r["integrity"] != "ok":
            raise SystemExit("Copia NO válida: integrity_check = %s" % r["integrity"])
        print("Integridad: ok · usuarios: %d · libros: %d" % (r["users"], r["ledgers"]))
        if r["invalid"]:
            print("Libros con algo que corregir (se abren y la app lo señala): usuarios %s"
                  % ", ".join(map(str, r["invalid"])))
        if r["unreadable"]:
            raise SystemExit("Copia NO válida: libros ilegibles de los usuarios %s"
                             % ", ".join(map(str, r["unreadable"])))
        print("Copia válida.")
        return
    if args.keep < 1:
        ap.error("--keep debe ser 1 o más")
    try:
        out = create_backup(args.db, args.dest, args.keep)
    except FileNotFoundError as exc:
        raise SystemExit(str(exc))
    except sqlite3.DatabaseError as exc:
        raise SystemExit("La base de datos está dañada y no se ha hecho la copia; las "
                         "anteriores siguen ahí: %s" % exc)
    print("Backup OK: %s (conservadas: %d)" % (out, len(backup_names(args.dest))))


if __name__ == "__main__":
    main()
