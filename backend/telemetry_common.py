#!/usr/bin/env python3
"""NeverRed — contrato compartido App <-> Monitor de telemetría.

Frontera entre los dos mundos: el catálogo cerrado de eventos, los
validadores puros (sin E/S, sin BD), el protocolo de emparejamiento
asimétrico (Ed25519 vía ssh-keygen) y la lectura del fichero de
configuración del destino (`telemetry.conf`).

Lo importan `server.py` (lado App), `telemetry_forward.py` y
`telemetry_sink.py` (lado Monitor). El monitor NO importa `server`:
se despliega copiando `telemetry_sink.py` + este fichero. Desde 2.11.0
el monitor vive en la rama `telemetry-monitor`; este fichero debe ser
idéntico en las dos ramas.

NOTA: importar siempre como `import telemetry_common as _tc` (nunca
`from telemetry_common import ...` en cascada): el Python del sistema
provoca pérdidas de nombres con la segunda forma tras varias importaciones.
"""

import datetime
import ipaddress
import json
import os
import re


# ---------------- Utilidades de red ----------------
def is_loopback_addr(addr):
    """True si la IP es loopback (incluye IPv4 mapeada en IPv6).

    Se usa en las rutas de control locales del monitor y en el relay: un
    cliente de red no debe poder leerlas ni falsificar X-Forwarded-For.
    """
    try:
        ip = ipaddress.ip_address(str(addr or "").split("%", 1)[0])
    except ValueError:
        return False
    if getattr(ip, "ipv4_mapped", None) is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback

# ---------------- Catálogo cerrado ----------------
# Solo estos eventos con solo estas props (conteos) se aceptan. Nada de
# importes, textos, nombres ni identificadores: por construcción es
# imposible que se cuele contenido contable.
TELEMETRY_EVENTS = {
    "app_opened": {},
    "vista_inicio": {}, "vista_diario": {}, "vista_mayor": {},
    "vista_cuentas": {}, "vista_informes": {}, "vista_herramientas": {},
    "asiento_creado": {"n_lineas": int},
    "asiento_eliminado": {},
    "csv_importado": {"n_filas": int},
    "import_json": {"n_asientos": int},
    "recurrentes_generados": {"n": int},
    "demo_entrada": {},
    "export_json": {},
    "conflicto_409": {},
}

# Ampliación de 2.13.0. Siguen siendo solo recuentos, sin props: lo que antes
# sería una prop (un tramo, un sistema) es un evento con nombre propio, porque
# el monitor guarda un valor por (instalación, día, hora, evento) y dos
# agregados del mismo evento se pisarían.
TELEMETRY_EVENTS_2_13 = (
    # Fiabilidad: la clase del error, nunca el mensaje.
    "guardado_error_red", "guardado_error_servidor", "guardado_rechazado",
    "datos_ilegibles", "import_rechazado", "csv_rechazado",
    # Demo: `asiento_creado` la sigue incluyendo; esto permite restarla.
    "demo_asiento_creado",
    # Hitos: la primera vez de cada cuenta (no la demo).
    "hito_bienvenida_completada", "hito_primera_cuenta", "hito_primer_asiento",
    "hito_primera_copia",
    # Funciones.
    "simulador_prestamo", "simulador_rendimiento", "mercado_consultado",
    "informe_exportado_csv", "filtro_usado", "cuenta_archivada",
    "recurrente_configurado",
    # Modo de instalación (una vez al día) y aplicación web instalada.
    "modo_escritorio", "modo_docker", "modo_servidor", "pwa_instalada",
    # Cuentas distintas que abrieron la app ese día (no la demo).
    "cuenta_activa_dia",
    # Rendimiento por tramos: carga (< 1 s, 1-3 s, > 3 s) y guardado
    # (< 0,5 s, 0,5-2 s, > 2 s).
    "carga_rapida", "carga_media", "carga_lenta",
    "guardado_rapido", "guardado_medio", "guardado_lento",
    # Tamaño del libro por tramos de asientos (una vez al día, no la demo).
    "libro_hasta_100", "libro_hasta_1000", "libro_mas_1000",
    # Versión principal del sistema (una vez al día; no en Docker).
    "so_macos_11", "so_macos_12", "so_macos_13", "so_macos_14", "so_macos_15",
    "so_macos_26", "so_macos_27", "so_macos_otra",
    "so_windows_10", "so_windows_11", "so_windows_otra", "so_linux",
)
TELEMETRY_EVENTS.update((name, {}) for name in TELEMETRY_EVENTS_2_13)
# Versión de la app que empieza a enviar cada evento. El monitor calcula las
# métricas de un evento nuevo solo con las instalaciones que ya la tienen: las
# anteriores no lo envían y bajarían cualquier porcentaje.
TELEMETRY_SINCE = {name: "2.13.0" for name in TELEMETRY_EVENTS_2_13}
# Ampliación de 2.14.2: la pestaña Presupuestos, que antes era una tarjeta de
# Informes. Las demás vistas conservan su evento: Contabilidad envía el de su
# subpestaña (Diario, Mayor, Cuentas o Informes).
TELEMETRY_EVENTS_2_14_2 = ("vista_presupuestos",)
TELEMETRY_EVENTS.update((name, {}) for name in TELEMETRY_EVENTS_2_14_2)
TELEMETRY_SINCE.update((name, "2.14.2") for name in TELEMETRY_EVENTS_2_14_2)
# Ampliación de 2.15.0: el idioma de la interfaz, una vez al día por cuenta.
# Solo el código del idioma; el país no es un evento: lo deduce el relay
# público de la IP de cada envío y el monitor lo guarda por instalación.
TELEMETRY_EVENTS_2_15 = tuple("idioma_" + c for c in
                              ("es", "gl", "en", "pt", "de", "fr", "it", "ja", "zh", "ru"))
TELEMETRY_EVENTS.update((name, {}) for name in TELEMETRY_EVENTS_2_15)
TELEMETRY_SINCE.update((name, "2.15.0") for name in TELEMETRY_EVENTS_2_15)
# País aproximado (2.15.0): el relay público lo deduce de la IP de cada envío
# y solo pasa al monitor el código ISO 3166-1 de dos letras en esta cabecera.
# La IP no sale del relay, que no la guarda ni la registra.
COUNTRY_HEADER = "X-NeverRed-Country"
COUNTRY_RE = re.compile(r"\A[A-Z]{2}\Z")
# Nombre aceptable para un evento que este monitor aún no conoce (de una app
# más nueva): se valida la forma y se descarta al guardar, sin rechazar el lote.
EVENT_NAME_RE = re.compile(r"\A[a-z][a-z0-9_]{0,47}\Z")
TELEMETRY_DAYS = 90
TELEMETRY_MAX_BATCH = 100
AGGREGATE_MAX_BATCH = 500
COUNT_MAX = 1_000_000
STAT_MAX = 1_000_000_000_000

# Emparejamiento asimétrico (v1): la App genera un par Ed25519 y el Monitor
# aprueba su pubkey. Espacio de nombres de firma (ssh-keygen -Y).
SIGN_NAMESPACE = "neverred-telemetry-v1"
PUBKEY_RE = re.compile(r"^ssh-ed25519 [A-Za-z0-9+/]+={0,2}( .*)?$")
# El install_id lo genera la App con secrets.token_hex(16) (32 hex). La lista
# blanca evita saltos de línea, espacios y NUL en allowed_signers y en la BD.
# \A...\Z y no ^...$: en Python `$` también casa antes de un \n final.
INSTALL_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{8,128}\Z")
ENROLL_STATES = ("none", "pending", "approved", "rejected", "unavailable", "legacy")

# Claves permitidas en telemetry.conf (nada más se lee de ese fichero).
CONF_SINK = "NEVERRED_TELEMETRY_SINK"
CONF_TOKEN = "NEVERRED_TELEMETRY_TOKEN"


def validate_telemetry(events):
    """None = lote válido; str = error. Normaliza props a enteros acotados."""
    if not isinstance(events, list) or not events or len(events) > TELEMETRY_MAX_BATCH:
        return "Lote de telemetría inválido."
    for e in events:
        if not isinstance(e, dict):
            return "Evento de telemetría inválido."
        name = e.get("event")
        spec = TELEMETRY_EVENTS.get(name) if isinstance(name, str) else None
        if spec is None:
            return "Evento no catalogado: %r." % (name,)
        props = e.get("props", {})
        if not isinstance(props, dict):
            return "Props de telemetría inválidas."
        clean = {}
        for k, v in props.items():
            if k not in spec or not isinstance(v, int) or isinstance(v, bool):
                return "Prop no permitida en %s: %r." % (name, k)
            clean[k] = max(0, min(v, COUNT_MAX))
        e["props"] = clean
    return None


def _real_date(text):
    """True si es una fecha AAAA-MM-DD que existe en el calendario."""
    if not isinstance(text, str) or not re.match(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", text):
        return False
    try:
        datetime.date(int(text[:4]), int(text[5:7]), int(text[8:]))
    except ValueError:
        return False
    return True


def validate_payload(body):
    """None = lote de agregados válido; str = error. Usado por el monitor."""
    if not isinstance(body, dict):
        return "Cuerpo JSON inválido."
    iid = body.get("install_id")
    if not isinstance(iid, str) or not INSTALL_ID_RE.match(iid):
        return "install_id inválido."
    aggs = body.get("aggregates")
    if not isinstance(aggs, list) or not aggs or len(aggs) > AGGREGATE_MAX_BATCH:
        return "Lote inválido."
    for a in aggs:
        if not isinstance(a, dict):
            return "Agregado inválido."
        # Primero el tipo: una lista o un objeto no se pueden buscar (S-30).
        # Un evento fuera del catálogo con nombre bien formado viene de una app
        # más nueva: se acepta aquí (va firmado con el resto) y se descarta al
        # guardar con known_aggregates(). Sin esto, un solo evento nuevo hacía
        # rechazar el lote entero.
        if not isinstance(a.get("event"), str) or not EVENT_NAME_RE.match(a["event"]):
            return "Evento no catalogado: %r." % (str(a.get("event"))[:40],)
        if not _real_date(a.get("date")):
            return "Fecha inválida."
        # Tolerancia con emisores de la primera beta (sin hora): hora 00.
        a["hour"] = a.get("hour") or "00"
        if not isinstance(a["hour"], str) or \
                not re.match(r"\A([01][0-9]|2[0-3])\Z", a["hour"]):
            return "Hora inválida."
        if not isinstance(a.get("count"), int) or isinstance(a.get("count"), bool) \
                or not 0 <= a["count"] <= COUNT_MAX:
            return "Conteo inválido."
    stats = body.get("client_stats", {})
    if not isinstance(stats, dict):
        return "Stats inválidas."
    for k in ("total_sends", "total_fails"):
        v = stats.get(k, 0)
        # SQLite guarda enteros de 64 bits: uno mayor hacía fallar la escritura.
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= STAT_MAX:
            return "Stat inválida: %s." % k
    return None


def known_aggregates(aggregates):
    """Solo los agregados de eventos del catálogo; el resto no se guarda."""
    return [a for a in aggregates if a.get("event") in TELEMETRY_EVENTS]


def validate_pubkey(pubkey):
    """None = pubkey Ed25519 con formato válido; str = error."""
    if not isinstance(pubkey, str) or not PUBKEY_RE.match(pubkey.strip()):
        return "Pubkey inválida (se espera ssh-ed25519)."
    return None


def validate_enroll(body):
    """None = solicitud de enrolamiento válida; str = error."""
    if not isinstance(body, dict):
        return "Cuerpo JSON inválido."
    iid = body.get("install_id")
    if not isinstance(iid, str) or not INSTALL_ID_RE.match(iid):
        return "install_id inválido."
    return validate_pubkey(body.get("pubkey"))


def canonical_envelope(install_id, version, platform, client_stats, aggregates):
    """Bytes canónicos que firma la App y verifica el Monitor (JSON ordenado)."""
    stats = client_stats if isinstance(client_stats, dict) else {}
    env = {"install_id": install_id, "version": str(version or "")[:16],
           "platform": str(platform or ""),
           "client_stats": {"total_sends": int(stats.get("total_sends", 0)),
                            "total_fails": int(stats.get("total_fails", 0))},
           "aggregates": aggregates if isinstance(aggregates, list) else []}
    return json.dumps(env, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_telemetry_conf(path):
    """Lee telemetry.conf (formato CLAVE=valor, una por línea).

    Solo reconoce NEVERRED_TELEMETRY_SINK y NEVERRED_TELEMETRY_TOKEN;
    ignora comentarios (#), líneas vacías y cualquier otra clave.
    Devuelve {} si el fichero no existe. Nunca ejecuta nada.
    """
    conf = {}
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("\"'")
        if key in (CONF_SINK, CONF_TOKEN) and value:
            conf[key] = value.rstrip("/") if key == CONF_SINK else value
    return conf


def resolve_sink(env=os.environ, conf_path=None):
    """Destino de telemetría efectivo: entorno primero, telemetry.conf después.

    Devuelve (sink_url, token), vacíos si no hay nada configurado (modo
    local puro: la app no envía nada a ningún sitio).
    """
    sink = (env.get(CONF_SINK) or "").rstrip("/")
    token = env.get(CONF_TOKEN) or ""
    if (not sink or not token) and conf_path:
        conf = read_telemetry_conf(conf_path)
        sink = sink or conf.get(CONF_SINK, "")
        token = token or conf.get(CONF_TOKEN, "")
    return sink, token
