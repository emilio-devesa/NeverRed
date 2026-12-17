# Telemetría — operación (copia redactada)

> Copia pública y redactada de las notas privadas de operación. No contiene
> hostnames, URLs reales, tokens ni claves. La versión completa sigue fuera
> del repositorio.

## Arquitectura

- `backend/telemetry_common.py`: contrato compartido (catálogo, validadores,
  lectura de `telemetry.conf`, sobre canónico). Sin E/S ni BD.
- `backend/server.py`: store de la app, consentimiento y relay.
- `backend/telemetry.py`: conexión entre la infraestructura de envío y la BD
  de esta instalación.
- `backend/telemetry_forward.py`: forward, enrolamiento y firma Ed25519.

El receptor (monitor `telemetry_sink.py` y relay permanente
`telemetry_relay.py`) se desarrolla desde 2.11.0 en la rama
`telemetry-monitor`, con su propia copia de esta guía para la operación del
panel, las copias de seguridad y el despliegue. `telemetry_common.py` y
`telemetry_forward.py` son el contrato entre las dos ramas y deben ser
idénticos en ambas. El CI de `main` falla si difieren: cambia primero la rama del
monitor y después `main`.

## Configuración

La app es local pura salvo que exista `telemetry.conf` junto a la BD o que se
definan variables de entorno. Prioridad: entorno > `telemetry.conf` > valor
inyectado en el build.

```ini
# Nunca versionar valores reales.
NEVERRED_TELEMETRY_SINK=https://<tu-destino>
NEVERRED_TELEMETRY_TOKEN=<secreto-opcional>
```

En los paquetes de escritorio, `NEVERRED_TELEMETRY_SINK=` con el valor vacío
quita el destino inyectado en el build. Sin esa línea, o comentada, se usa el
del build.

Ubicaciones habituales:

- macOS: `~/Library/Application Support/NeverRed/telemetry.conf`
- Linux: `~/.local/share/NeverRed/telemetry.conf`
- Manual: junto a `NEVERRED_DB`

Sin destino configurado no sale nada del servidor. Con destino, tampoco hasta
que al menos un usuario da su consentimiento: antes no se crean `install.id` ni
la clave, ni se contacta con el receptor. Si se retira el último
consentimiento, los envíos cesan; lo ya recibido permanece en el monitor.

`CONSENT_NOTICE` (`backend/schema.py`) es la versión del texto de
consentimiento. Al subirla, quien aceptó uno anterior vuelve a ser preguntado:
hasta que responda no se registra ni se envía nada suyo, y se borran de la BD
local sus eventos. Quien había dicho que no, no vuelve a ser preguntado.

Un `400` o `413` del receptor es definitivo: el lote se descarta, se anota en
el registro y el cursor avanza. El resto de fallos se reintenta con espera
creciente.

## Emparejamiento asimétrico

- Primer envío con consentimiento, con destino y sin token: la app genera
  `telemetry-key[.pub]` (Ed25519 con `ssh-keygen`, permisos `600`) junto a la
  BD y se enrola sola.
- Sin aprobar, el monitor responde `pending` y la app retiene los agregados
  (cursor intacto). Al aprobar, el siguiente envío los entrega en lotes de
  horas completas (como máximo 500 agregados por envío); un backlog mayor
  avanza en varios envíos en vez de quedar bloqueado.
- Aprobar, vetar o revocar se hace en el monitor (rama `telemetry-monitor`).
- El bearer compartido sigue disponible como modo legacy si el monitor define
  `NEVERRED_SINK_TOKEN` y la app el mismo valor en `NEVERRED_TELEMETRY_TOKEN`;
  el camino recomendado es la firma.

## Relay

Las betas sin acceso directo al monitor pueden enviar a
`POST /api/telemetry-ingest` o `/api/telemetry-enroll`. El relay de la app
(`routes_telemetry.py`, vivo mientras la app corre) es el que queda en esta
rama; el permanente (`telemetry_relay.py`, el funnel) está en
`telemetry-monitor`. El de la app:

- valida tamaño y JSON,
- aplica rate-limit,
- reenvía al sink local fijo (`NEVERRED_SINK_LOCAL`, por defecto
  `http://127.0.0.1:8140`),
- conserva la autenticación para que el monitor la valide.

El destino no lo elige el cliente: no hay SSRF.

## Reintentos e idempotencia

- Backoff exponencial: 60 s, 120 s, 240 s… hasta 60 min.
- El monitor hace upsert por `(install_id, día, hora, evento)`.
- Solo se envían conteos agregados; nunca importes, textos ni datos
  contables.
- La cola no se pierde si el monitor no está disponible o una instalación
  está pendiente.
