"""Configuración compartida del backend (sin dependencias)."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Ruta de la BD configurable (imprescindible para Docker/volúmenes).
DB_PATH = os.environ.get(
    "NEVERRED_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "neverred.db"),
)
VERSION = os.environ.get("NEVERRED_VERSION", "2.22.0")
# Identificador de la carcasa (assets del frontal), independiente de VERSION.
# Debe coincidir con NEVERRED_BUILD en app.js, con styles.css?v= en index.html y
# con CACHE en sw.js; /api/health lo publica para detectar carcasas mezcladas (RC-05).
# Súbelo al cambiar cualquier asset de la carcasa (ver docs/ops/releases.md).
SHELL = "2026-12-29.4"

# Ambas puertas están abiertas por defecto; en un servidor expuesto se pueden
# cerrar. Cerrar el registro no afecta a las cuentas que ya existen.
DEMO_ENABLED = os.environ.get("NEVERRED_DEMO", "1") != "0"
REGISTRATION_ENABLED = os.environ.get("NEVERRED_REGISTRATION", "1") != "0"
# Confirmar el correo al registrarse (S-44). Desactivado por defecto: la app
# de escritorio y los servidores propios siguen igual. En un servicio público
# se activa, y entonces exige SMTP y NEVERRED_APP_URL (check_public_setup).
VERIFY_EMAIL = os.environ.get("NEVERRED_VERIFY_EMAIL", "0") == "1"
VERIFY_TTL = 48 * 3600          # el enlace caduca y la cuenta sin confirmar se borra
# Cuentas nuevas por IP y día, solo con VERIFY_EMAIL. 0 = sin tope. Súbelo si
# muchos usuarios comparten IP (una oficina, un CGNAT).
REGISTER_PER_IP_DAY = int(os.environ.get("NEVERRED_REGISTER_PER_IP_DAY", "5"))
# Tamaño máximo del libro de cada usuario, en bytes del JSON guardado (S-46).
# 5 MB son unos 22 000 asientos de la demo (~220 bytes cada uno). Por defecto
# solo se aplica en el servicio público (VERIFY_EMAIL); en la app de escritorio
# y en un servidor propio no hay cuota (0), como en la 2.13.1. Un guardado que
# no hace crecer el libro nunca se rechaza: quien ya supera la cuota puede
# seguir editando y borrando.
USER_MAX_BYTES = int(os.environ.get(
    "NEVERRED_USER_MAX_BYTES", str(5 * 1024 * 1024) if VERIFY_EMAIL else "0"))
# Tamaño del historial de versiones de todo el servidor (S-41, D-102). 0 = sin
# tope. Aparte, cada usuario tiene el suyo: 20 versiones y 5 MB (routes_data).
SNAPSHOT_TOTAL_BYTES = int(os.environ.get("NEVERRED_SNAPSHOT_TOTAL_MB", "1024")) * 1024 * 1024
# Demo: una cuenta temporal por visitante (S-48), borrada a las 4 horas.
DEMO_TTL = 4 * 3600
DEMO_MAX = 1000                 # demos vivas a la vez; por encima, 503
# Condiciones de uso y política de privacidad (S-49): versión vigente de
# condiciones.html y privacidad.html. Subirla pide aceptarlas de nuevo al
# entrar. Solo se exigen en el servicio público (con VERIFY_EMAIL): en la app
# de escritorio y en un servidor propio no hay un tercero que trate los datos.
TERMS_VERSION = 3
# Lo que esos textos dicen de quien presta el servicio (W-21): cada hueco de las dos
# páginas y la variable que lo rellena. Los dos últimos son números de días.
LEGAL_VARS = {
    "url": "NEVERRED_APP_URL",
    "name": "NEVERRED_LEGAL_NAME",
    "id": "NEVERRED_LEGAL_ID",
    "address": "NEVERRED_LEGAL_ADDRESS",
    "contact": "NEVERRED_LEGAL_CONTACT",
    "hosting": "NEVERRED_LEGAL_HOSTING",
    "mail": "NEVERRED_LEGAL_MAIL",
    "ip_days": "NEVERRED_LEGAL_IP_DAYS",
    "backup_days": "NEVERRED_LEGAL_BACKUP_DAYS",
}
LEGAL = {field: os.environ.get(name, "").strip() for field, name in LEGAL_VARS.items()}

# Idiomas de la interfaz (2.15.0): los de js/i18n/i18n.mjs y backend/mail_i18n.py.
# Se guarda el de cada cuenta para los demás dispositivos y para los correos.
LANGS = ("es", "gl", "en", "pt", "de", "fr", "it", "ja", "zh", "ru")

# Carpeta de datos de la app de escritorio. Solo la ponen sus lanzadores, que leen de
# ahí en qué puerto escucha el servidor (server.port, U-47) y si la persona no quiere
# que busquen actualizaciones al abrir (no_updates, U-50). El ajuste de las copias
# automáticas (backups.json, N-23) solo lo lee el servidor.
DESKTOP_DIR = os.environ.get("NEVERRED_DESKTOP_DIR", "")


def text_with(template, field="error", **params):
    """Texto con datos para una respuesta de la API (U-33): completo en `field`, como
    siempre, y aparte la plantilla con sus valores. La app traduce la plantilla; el
    texto ya relleno no está en ninguna tabla."""
    return {field: template.format(**params), "i18n": {"text": template, "params": params}}


TERMS_REQUIRED = VERIFY_EMAIL
# Verificación en dos pasos (N-10): se ofrece a todas las cuentas, y en el servicio público
# es obligatoria. Sin activarla, la sesión solo sirve para activarla (Handler._auth_user).
SECOND_FACTOR_REQUIRED = VERIFY_EMAIL
# Cuentas inactivas (D-94): tras estos días sin entrar se avisa por correo y,
# si siguen sin entrar INACTIVE_GRACE días más, se borran. 0 = nunca (por
# defecto: la app de escritorio y los servidores propios no borran nada).
INACTIVE_DAYS = int(os.environ.get("NEVERRED_INACTIVE_DAYS", "0"))
INACTIVE_GRACE = 30
# Espacio libre mínimo en el disco de la BD (W-18). Por debajo, /api/health
# lo dice ("disk": "low") y, en el servicio público, responde 503 para que lo
# vean Docker y los monitores. En el escritorio sigue con 200: los lanzadores
# usan /api/health para saber si el servidor está en marcha.
DISK_MIN_BYTES = 500 * 1024 * 1024
# Días que dura una sesión con «recordarme».
SESSION_DAYS = int(os.environ.get("NEVERRED_SESSION_DAYS", "30"))


def check_public_setup():
    """Con VERIFY_EMAIL o INACTIVE_DAYS, el arranque falla si no se pueden
    enviar correos: abrir el registro sin confirmación (S-44) o borrar cuentas
    sin avisar (D-94) sería peor que no arrancar."""
    if INACTIVE_DAYS < 0:
        raise SystemExit("[neverred] NEVERRED_INACTIVE_DAYS no puede ser negativo.")
    if REGISTER_PER_IP_DAY < 0:
        raise SystemExit("[neverred] NEVERRED_REGISTER_PER_IP_DAY no puede ser negativo.")
    for field in ("ip_days", "backup_days"):
        if LEGAL[field] and not LEGAL[field].isdecimal():
            raise SystemExit("[neverred] %s tiene que ser un número de días." % LEGAL_VARS[field])
    needs = [name for name, on in (("NEVERRED_VERIFY_EMAIL=1", VERIFY_EMAIL),
                                   ("NEVERRED_INACTIVE_DAYS", INACTIVE_DAYS > 0)) if on]
    if not needs:
        return
    missing = [name for name in ("NEVERRED_SMTP_HOST", "NEVERRED_APP_URL")
               if not os.environ.get(name, "").strip()]
    if missing:
        raise SystemExit("[neverred] %s necesita %s." % (" y ".join(needs), " y ".join(missing)))
    if not VERIFY_EMAIL:
        return
    if os.environ.get("NEVERRED_TRUST_PROXY") != "1":
        # No se activa solo (es una decisión de despliegue, S-04), pero tras un
        # proxy todos los visitantes compartirían los límites por IP.
        print("[neverred] Aviso: si el servidor está detrás de un proxy (Caddy), activa "
              "NEVERRED_TRUST_PROXY=1; si no, los límites por IP (intentos de acceso y "
              "cuentas nuevas al día) serán para todos los visitantes juntos.")
    gaps = [LEGAL_VARS[field] for field, value in LEGAL.items() if not value]
    if gaps:
        print("[neverred] Aviso: a los textos legales les faltan datos de quien presta el "
              "servicio. Pon %s." % ", ".join(gaps))
