"""Configuración compartida del backend (sin dependencias)."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Ruta de la BD configurable (imprescindible para Docker/volúmenes).
DB_PATH = os.environ.get(
    "NEVERRED_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "neverred.db"),
)
VERSION = os.environ.get("NEVERRED_VERSION", "2.11.0")
# Identificador de la carcasa (assets del frontal), independiente de VERSION.
# Debe coincidir con NEVERRED_BUILD en app.js y con styles.css?v= en
# index.html; /api/health lo publica para detectar carcasas mezcladas (RC-05).
# Súbelo al cambiar cualquier asset de la carcasa (ver docs/ops/releases.md).
SHELL = "2026-12-16.3"

# Ambas puertas están abiertas por defecto; en un servidor expuesto se pueden
# cerrar. Cerrar el registro no afecta a las cuentas que ya existen.
DEMO_ENABLED = os.environ.get("NEVERRED_DEMO", "1") != "0"
REGISTRATION_ENABLED = os.environ.get("NEVERRED_REGISTRATION", "1") != "0"
# Días que dura una sesión con «recordarme».
SESSION_DAYS = int(os.environ.get("NEVERRED_SESSION_DAYS", "30"))
