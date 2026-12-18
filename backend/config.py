"""Configuración compartida del backend (sin dependencias)."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Ruta de la BD configurable (imprescindible para Docker/volúmenes).
DB_PATH = os.environ.get(
    "NEVERRED_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "neverred.db"),
)
VERSION = os.environ.get("NEVERRED_VERSION", "2.13.1")
# Identificador de la carcasa (assets del frontal), independiente de VERSION.
# Debe coincidir con NEVERRED_BUILD en app.js y con styles.css?v= en
# index.html; /api/health lo publica para detectar carcasas mezcladas (RC-05).
# Súbelo al cambiar cualquier asset de la carcasa (ver docs/ops/releases.md).
SHELL = "2026-12-18.3"

# Ambas puertas están abiertas por defecto; en un servidor expuesto se pueden
# cerrar. Cerrar el registro no afecta a las cuentas que ya existen.
DEMO_ENABLED = os.environ.get("NEVERRED_DEMO", "1") != "0"
REGISTRATION_ENABLED = os.environ.get("NEVERRED_REGISTRATION", "1") != "0"
# Confirmar el correo al registrarse (S-44). Desactivado por defecto: la app
# de escritorio y los servidores propios siguen igual. En un servicio público
# se activa, y entonces exige SMTP y NEVERRED_APP_URL (check_public_setup).
VERIFY_EMAIL = os.environ.get("NEVERRED_VERIFY_EMAIL", "0") == "1"
VERIFY_TTL = 48 * 3600          # el enlace caduca y la cuenta sin confirmar se borra
REGISTER_PER_IP_DAY = 5         # cuentas nuevas por IP y día, solo con VERIFY_EMAIL
# Tamaño máximo del libro de cada usuario, en bytes del JSON guardado (S-46).
# 5 MB son unos 22 000 asientos de la demo (~220 bytes cada uno).
USER_MAX_BYTES = int(os.environ.get("NEVERRED_USER_MAX_BYTES", str(5 * 1024 * 1024)))
# Demo: una cuenta temporal por visitante (S-48), borrada a las 4 horas.
DEMO_TTL = 4 * 3600
DEMO_MAX = 1000                 # demos vivas a la vez; por encima, 503
# Días que dura una sesión con «recordarme».
SESSION_DAYS = int(os.environ.get("NEVERRED_SESSION_DAYS", "30"))


def check_public_setup():
    """Con VERIFY_EMAIL, el arranque falla si no se pueden enviar los enlaces:
    abrir el registro sin confirmación sería peor que no arrancar (S-44)."""
    if not VERIFY_EMAIL:
        return
    missing = [name for name in ("NEVERRED_SMTP_HOST", "NEVERRED_APP_URL")
               if not os.environ.get(name, "").strip()]
    if missing:
        raise SystemExit("[neverred] NEVERRED_VERIFY_EMAIL=1 necesita %s." % " y ".join(missing))
    if os.environ.get("NEVERRED_TRUST_PROXY") != "1":
        # No se activa solo (es una decisión de despliegue, S-04), pero tras un
        # proxy todos los visitantes compartirían el tope diario de registros.
        print("[neverred] Aviso: si el servidor está detrás de un proxy (Caddy), activa "
              "NEVERRED_TRUST_PROXY=1; si no, el tope de %d cuentas nuevas al día será "
              "para todos los visitantes juntos." % REGISTER_PER_IP_DAY)
