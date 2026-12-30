"""Esquema SQLite y conexiones del backend."""
import hashlib
import json
import os
import shutil
import sqlite3
import time

import secretbox
from config import DB_PATH
from demo import DEMO_DOMAIN, DEMO_EMAIL

# Versión del texto de consentimiento de telemetría. Subirla vuelve a preguntar
# a quien aceptó uno anterior: solo si cambia qué se envía, a quién o cómo.
# 2 (2.13.0): se añaden errores, tiempos, modo, versión principal del sistema y
# tamaño del libro por tramos.
# 3 (2.15.0): se añaden el idioma de la interfaz y el país aproximado, que el
# receptor deduce de la dirección IP de la petición sin guardarla.
CONSENT_NOTICE = 3

# Tablas con datos de un usuario (columna user_id). Borrar una cuenta y
# restablecer la demo las recorren desde aquí, para que una tabla nueva no se
# quede fuera (S-36: la demo heredaba el consentimiento de telemetría).
# test_security falla si aparece una tabla con user_id sin clasificar.
USER_TABLES = ("user_data", "data_snapshots", "sessions", "password_resets",
               "email_verifications", "recovery_codes", "known_devices", "user_flags",
               "market_tickers", "market_keys",
               "telemetry_consent", "telemetry_events", "telemetry_milestones")
# audit_log no se borra: se anonimiza y conserva el recuento de hechos.
USER_TABLES_KEPT = ("audit_log",)


# Cuentas de personas: ni demos ni registros sin confirmar.
REAL_ACCOUNT_SQL = "email_verified = 1 AND email != '%s' AND email NOT LIKE '%%@%s'" % (
    DEMO_EMAIL, DEMO_DOMAIN)
# Rol de cada cuenta (N-21), en users.admin: 0, normal; 1, administradora; 2, la primera
# de la instalación, que lo es siempre.
FIRST_ADMIN = 2
# El de una cuenta que nace. Va dentro del propio INSERT o UPDATE: de dos altas a la vez,
# solo una encuentra la instalación sin administrador.
NEW_ADMIN_SQL = "CASE WHEN EXISTS (SELECT 1 FROM users WHERE admin > 0) THEN 0 ELSE 2 END"


def etag_of(data):
    """ETag canónico de los datos contables (misma forma que el frontal)."""
    return etag_of_text(json.dumps(data, ensure_ascii=False, sort_keys=True))


def etag_of_text(payload):
    """El de unos datos ya serializados con `money.dump_blob` (D-110)."""
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


# ---------------- Base de datos ----------------


def delete_user_rows(con, user_id, keep=()):
    """Borra las filas del usuario en USER_TABLES, salvo las de `keep`.
    No confirma: va dentro de la transacción del llamante."""
    for table in USER_TABLES:
        if table not in keep:
            con.execute("DELETE FROM %s WHERE user_id = ?" % table, (user_id,))
def erase_user(con, user_id, email):
    """Borra una cuenta y todo lo suyo; el registro de auditoría se anonimiza
    y conserva el recuento de hechos. Lo usan «Eliminar mi cuenta» y la
    limpieza de demos y cuentas sin confirmar. No confirma la transacción."""
    delete_user_rows(con, user_id)
    con.execute("DELETE FROM users WHERE id = ?", (user_id,))
    con.execute("UPDATE audit_log SET user_id = NULL, detail = ''"
                " WHERE user_id = ?", (user_id,))
    # Los accesos fallidos guardan el correo sin user_id (S-20).
    con.execute("UPDATE audit_log SET detail = '' WHERE action = 'login_fail'"
                " AND detail = ?", (email[:200],))


DB_BUSY_SECONDS = 30


def db():
    # SQLite admite una escritura a la vez y su espera no es equitativa: con
    # 5 s, una ráfaga de guardados e inicios de sesión acababa en 500 «database
    # is locked» (D-96, medido con e2e/carga.py). Mejor lento que fallido.
    con = sqlite3.connect(DB_PATH, timeout=DB_BUSY_SECONDS)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=%d" % (DB_BUSY_SECONDS * 1000))
    # Las FK del esquema (CASCADE) solo se aplican si se activan por conexión.
    con.execute("PRAGMA foreign_keys=ON")
    # Lo que se borra se sobrescribe. Si no, los asientos de una cuenta eliminada seguían
    # en páginas libres del archivo y pasaban a las copias posteriores (S-71).
    con.execute("PRAGMA secure_delete=ON")
    return con


# PRAGMA user_version del archivo. 1: ya se le ha quitado lo que dejaron sin sobrescribir
# las versiones anteriores a la 2.22.1.
FILE_VERSION = 1


def _erases_by_default():
    """¿Este SQLite ya borraba así? Debian lo compila de ese modo, y con ella la imagen de
    Docker. El de macOS responde 2: no toca las páginas libres."""
    con = sqlite3.connect(":memory:")
    try:
        return con.execute("PRAGMA secure_delete").fetchone()[0] == 1
    finally:
        con.close()


def _wipe_leftovers(con):
    """Reescribe el archivo entero, una sola vez, para que no quede nada de lo borrado con
    versiones anteriores (S-71). Si no puede, el servidor arranca igual y lo intenta en el
    siguiente arranque. Donde no hace falta se evita: el archivo temporal de VACUUM iría a
    /tmp, que en el contenedor es memoria."""
    if con.execute("PRAGMA user_version").fetchone()[0] >= FILE_VERSION:
        return
    if not _erases_by_default():
        size = (con.execute("PRAGMA page_count").fetchone()[0]
                * con.execute("PRAGMA page_size").fetchone()[0])
        problem = ""
        try:
            # Una copia temporal y otra en el -wal hasta que termina.
            if shutil.disk_usage(os.path.dirname(os.path.abspath(DB_PATH))).free < 2 * size:
                problem = "faltan %d MB de espacio libre" % (2 * size // 10 ** 6 + 1)
            else:
                con.execute("PRAGMA busy_timeout=2000")  # si otro proceso la usa, no se espera
                con.execute("VACUUM")
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except (OSError, sqlite3.Error) as e:
            problem = type(e).__name__
        if problem:
            print("[neverred] Aviso: no se ha podido limpiar la base de datos (%s). "
                  "Se intentará la próxima vez que arranque." % problem)
            return
    con.execute("PRAGMA user_version=%d" % FILE_VERSION)
    con.commit()


def init_db():
    con = db()
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS user_data (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            data TEXT NOT NULL DEFAULT '{}',
            updated_at INTEGER NOT NULL,
            etag TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS data_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            reason TEXT NOT NULL DEFAULT 'auto',
            etag TEXT NOT NULL DEFAULT '',
            data TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS password_resets (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        );
        -- Enlaces para confirmar el correo al registrarse (S-44).
        CREATE TABLE IF NOT EXISTS email_verifications (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        );
        -- Códigos de recuperación de la verificación en dos pasos (N-10): solo su
        -- huella. Al usar uno se borra su fila.
        CREATE TABLE IF NOT EXISTS recovery_codes (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            code_hash TEXT NOT NULL,
            PRIMARY KEY (user_id, code_hash)
        );
        -- Navegadores desde los que ya se ha entrado en cada cuenta (N-11): solo una huella de
        -- su cookie, que no dice cuál es. Al entrar desde otro se avisa por correo.
        CREATE TABLE IF NOT EXISTS known_devices (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            device_hash TEXT NOT NULL,
            seen_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, device_hash)
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            user_id INTEGER,
            action TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS telemetry_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            event TEXT NOT NULL,
            props TEXT NOT NULL DEFAULT '{}'
        );
        -- Hitos ya registrados de cada cuenta (2.13.0): el primero se envía,
        -- los siguientes no. Solo el nombre del hito y cuándo.
        CREATE TABLE IF NOT EXISTS telemetry_milestones (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            event TEXT NOT NULL,
            ts INTEGER NOT NULL,
            PRIMARY KEY (user_id, event)
        );
        CREATE TABLE IF NOT EXISTS telemetry_consent (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            enabled INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS telemetry_forward (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            watermark INTEGER NOT NULL DEFAULT 0,
            last_id INTEGER NOT NULL DEFAULT 0,
            last_ok INTEGER NOT NULL DEFAULT 0,
            fails INTEGER NOT NULL DEFAULT 0,
            next_retry INTEGER NOT NULL DEFAULT 0,
            total_sends INTEGER NOT NULL DEFAULT 0,
            total_fails INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS telemetry_identity (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            status TEXT NOT NULL DEFAULT 'none',
            updated_at INTEGER NOT NULL DEFAULT 0
        );
        -- sessions.token_hash ya es PRIMARY KEY (índice propio); el índice
        -- redundante idx_sessions_token se retiró (migración abajo).
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_resets_user ON password_resets(user_id);
        CREATE INDEX IF NOT EXISTS idx_verifications_user ON email_verifications(user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
        CREATE INDEX IF NOT EXISTS idx_snapshots_user ON data_snapshots(user_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_telemetry_user ON telemetry_events(user_id);
        CREATE INDEX IF NOT EXISTS idx_telemetry_event ON telemetry_events(event, ts);
        CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry_events(ts);
        CREATE TABLE IF NOT EXISTS market_tickers (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            symbol TEXT NOT NULL,
            added_at INTEGER NOT NULL,
            PRIMARY KEY (user_id, symbol)
        );
        CREATE TABLE IF NOT EXISTS market_cache (
            symbol TEXT PRIMARY KEY,
            fetched_at INTEGER NOT NULL,
            points TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS market_keys (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            api_key TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS user_flags (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            last_export INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS market_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        );
        """
    )
    con.commit()
    # Migración S-06: los tokens de sesión se guardan solo como hash SHA-256.
    # No se puede derivar el hash sin el token en claro, así que al migrar se
    # invalidan las sesiones existentes (decisión aprobada en la Fase 3). El
    # DROP/CREATE es idempotente: si se interrumpe, el siguiente arranque
    # vuelve a crear la tabla vacía y nadie conserva una sesión en claro.
    cols = [r[1] for r in con.execute("PRAGMA table_info(sessions)")]
    if "token" in cols:
        con.execute("DROP TABLE sessions")
        con.execute(
            """CREATE TABLE sessions (
                   token_hash TEXT PRIMARY KEY,
                   user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                   created_at INTEGER NOT NULL,
                   expires_at INTEGER NOT NULL,
                   last_seen INTEGER NOT NULL DEFAULT 0)""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
        con.commit()
    # Migración: actividad de sesión para la caducidad por inactividad.
    cols = [r[1] for r in con.execute("PRAGMA table_info(sessions)")]
    if "last_seen" not in cols:
        con.execute("ALTER TABLE sessions ADD COLUMN last_seen INTEGER NOT NULL DEFAULT 0")
    # Repara también una migración interrumpida entre el ALTER (DDL, en
    # autocommit) y el UPDATE: sin esto, last_seen=0 invalidaba todas las
    # sesiones existentes. Es idempotente y no afecta a filas ya migradas.
    con.execute("UPDATE sessions SET last_seen = created_at WHERE last_seen = 0")
    con.commit()
    # Migración (2.18.0): navegador y sistema de cada sesión (U-48). Vacío en las
    # que ya estaban abiertas: no se sabe.
    if "device" not in [r[1] for r in con.execute("PRAGMA table_info(sessions)")]:
        con.execute("ALTER TABLE sessions ADD COLUMN device TEXT NOT NULL DEFAULT ''")
        con.commit()
    # Migración: ETag persistido para escrituras condicionales atómicas.
    cols = [r[1] for r in con.execute("PRAGMA table_info(user_data)")]
    if "etag" not in cols:
        con.execute("ALTER TABLE user_data ADD COLUMN etag TEXT NOT NULL DEFAULT ''")
        for row in con.execute("SELECT user_id, data FROM user_data").fetchall():
            try:
                data = json.loads(row["data"])
            except Exception:
                data = {}
            con.execute("UPDATE user_data SET etag = ? WHERE user_id = ?",
                        (etag_of(data), row["user_id"]))
        con.commit()
    # Migración: saber si al usuario ya se le preguntó por la telemetría.
    cols = [r[1] for r in con.execute("PRAGMA table_info(telemetry_consent)")]
    if "asked" not in cols:
        con.execute("ALTER TABLE telemetry_consent ADD COLUMN asked INTEGER NOT NULL DEFAULT 0")
        con.commit()
    # Migración: versión del texto que aceptó cada usuario (S-17).
    if "notice" not in cols:
        con.execute("ALTER TABLE telemetry_consent ADD COLUMN notice INTEGER NOT NULL DEFAULT 0")
        con.commit()
    # Quien aceptó un texto anterior debe volver a responder. Hasta entonces
    # cuenta como retirado: sin permiso no se registra, ni se conserva lo
    # pendiente, que saldría si otro usuario de la instalación aceptara. Todo
    # va en una transacción y es idempotente; quien dijo que no, no se toca.
    for table in ("telemetry_events", "telemetry_milestones"):
        con.execute("DELETE FROM %s WHERE user_id IN (SELECT user_id"
                    " FROM telemetry_consent WHERE enabled = 1 AND notice < ?)" % table,
                    (CONSENT_NOTICE,))
    con.execute("UPDATE telemetry_consent SET enabled = 0, asked = 0"
                " WHERE enabled = 1 AND notice < ?", (CONSENT_NOTICE,))
    con.commit()
    # Migración: contadores acumulados de envíos para la media de reintentos.
    cols = [r[1] for r in con.execute("PRAGMA table_info(telemetry_forward)")]
    for col in ("total_sends", "total_fails"):
        if col not in cols:
            con.execute("ALTER TABLE telemetry_forward ADD COLUMN %s INTEGER NOT NULL DEFAULT 0" % col)
            con.commit()
    # Migración: cursor monotónico por id (D-05). Arranca justo antes del
    # watermark temporal para no reenviar el historial ya enviado, pero
    # conservando los eventos del mismo segundo que el antiguo `ts > ?`
    # podía perder (se reenvían una vez; el sink reagrupa la hora completa).
    cols = [r[1] for r in con.execute("PRAGMA table_info(telemetry_forward)")]
    if "last_id" not in cols:
        con.execute("ALTER TABLE telemetry_forward ADD COLUMN last_id INTEGER NOT NULL DEFAULT 0")
        con.commit()
    # Repara una migración interrumpida entre el ALTER y el UPDATE. Con
    # watermark > 0 ya hubo un envío, así que last_id=0 solo es posible si
    # la migración quedó a medias; recalcularlo evita reenviar todo el
    # historial (y superar el límite de lote del receptor). Idempotente.
    con.execute("UPDATE telemetry_forward SET last_id = COALESCE("
                "(SELECT MAX(id) FROM telemetry_events WHERE ts < watermark), 0)"
                " WHERE last_id = 0 AND watermark > 0")
    con.commit()
    # Migración: orden manual de tickers (los existentes, por añadido).
    cols = [r[1] for r in con.execute("PRAGMA table_info(market_tickers)")]
    if "position" not in cols:
        con.execute("ALTER TABLE market_tickers ADD COLUMN position INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE market_tickers SET position = added_at")
        con.commit()
    # Migración (2.14.0): correo confirmado (S-44). Un solo ALTER con valor por
    # defecto 1: las cuentas que ya existían quedan confirmadas y nadie se
    # queda fuera. Las nuevas nacen sin confirmar solo con
    # NEVERRED_VERIFY_EMAIL=1. Idempotente: si la columna ya está, no se toca.
    cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    if "email_verified" not in cols:
        con.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1")
        con.commit()
    # Migración (2.14.0): condiciones aceptadas (S-49) y actividad de la cuenta
    # (D-94). Cada ALTER es su propio paso: si se interrumpe, el siguiente
    # arranque añade las que falten.
    for col, ddl in (("terms_version", "INTEGER NOT NULL DEFAULT 0"),
                     ("terms_at", "INTEGER NOT NULL DEFAULT 0"),
                     ("last_active", "INTEGER NOT NULL DEFAULT 0"),
                     ("inactive_warned", "INTEGER NOT NULL DEFAULT 0")):
        if col not in [r[1] for r in con.execute("PRAGMA table_info(users)")]:
            con.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
            con.commit()
    # Migración (2.15.0): idioma de la cuenta. Vacío = sin elegir: la
    # interfaz usa el del navegador y los correos salen en español.
    if "lang" not in [r[1] for r in con.execute("PRAGMA table_info(users)")]:
        con.execute("ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT ''")
        con.commit()
    # Migración (2.20.0): verificación en dos pasos (N-10). La clave cifrada (vacía =
    # desactivada), el periodo del último código usado y si ya se le ofreció. Cada
    # ALTER es su propio paso, como los de la 2.14.0.
    for col, ddl in (("totp_secret", "TEXT NOT NULL DEFAULT ''"),
                     ("totp_step", "INTEGER NOT NULL DEFAULT 0"),
                     ("totp_asked", "INTEGER NOT NULL DEFAULT 0")):
        if col not in [r[1] for r in con.execute("PRAGMA table_info(users)")]:
            con.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, ddl))
            con.commit()
    # Migración (2.22.0): administradores (N-21). Si no hay ninguno, lo es la cuenta más
    # antigua: al actualizar, o si una versión anterior borró al último. Va en cada
    # arranque, así que también repara una migración cortada entre los dos pasos.
    if "admin" not in [r[1] for r in con.execute("PRAGMA table_info(users)")]:
        con.execute("ALTER TABLE users ADD COLUMN admin INTEGER NOT NULL DEFAULT 0")
        con.commit()
    # Migración (2.23.0): cuentas suspendidas (N-22), con la fecha; 0 = puede entrar.
    if "suspended" not in [r[1] for r in con.execute("PRAGMA table_info(users)")]:
        con.execute("ALTER TABLE users ADD COLUMN suspended INTEGER NOT NULL DEFAULT 0")
        con.commit()
    con.execute("UPDATE users SET admin = ? WHERE id = (SELECT MIN(id) FROM users WHERE suspended = 0"
                " AND " + REAL_ACCOUNT_SQL + ") AND NOT EXISTS (SELECT 1 FROM users WHERE admin > 0)",
                (FIRST_ADMIN,))
    con.commit()
    # Migración (2.21.0): paso del recorrido de primeros pasos (N-19). 0 = sin empezar;
    # -1 = terminado o dejado, y ya no se abre solo.
    if "tour" not in [r[1] for r in con.execute("PRAGMA table_info(user_flags)")]:
        con.execute("ALTER TABLE user_flags ADD COLUMN tour INTEGER NOT NULL DEFAULT 0")
        con.commit()
    # Sin actividad conocida (cuentas anteriores a 2.14.0, o una migración
    # interrumpida) cuenta desde ahora: nadie recibe el aviso de inactividad
    # por haber actualizado. Las cuentas sin confirmar tienen su propia limpieza.
    con.execute("UPDATE users SET last_active = ? WHERE last_active = 0 AND email_verified = 1",
                (int(time.time()),))
    con.commit()
    # Migración (2.14.0): las claves de Mercado se cifran con la clave del
    # servidor (S-47). Solo las que siguen en claro; es idempotente.
    rows = con.execute("SELECT user_id, api_key FROM market_keys WHERE api_key != ''").fetchall()
    try:
        for row in rows:
            if not secretbox.is_encrypted(row["api_key"]):
                con.execute("UPDATE market_keys SET api_key = ? WHERE user_id = ?",
                            (secretbox.encrypt(row["api_key"]), row["user_id"]))
    except secretbox.SecretKeyError:
        pass  # secretbox.check() ya ha avisado; se cifran en el primer arranque con clave
    con.commit()
    # Migración: el índice redundante idx_sessions_token (token_hash ya es
    # PRIMARY KEY de sessions) se quitó del esquema; se limpia de BDs anteriores.
    con.execute("DROP INDEX IF EXISTS idx_sessions_token")
    con.commit()
    _wipe_leftovers(con)
    con.close()
