# Telemetría — operación (copia redactada)

> Copia pública y redactada de las notas privadas de operación. No contiene
> hostnames, URLs reales, tokens ni claves. La versión completa sigue fuera
> del repositorio.

## Arquitectura

- `backend/telemetry_common.py`: contrato compartido (catálogo, validadores,
  lectura de `telemetry.conf`, sobre canónico). Sin E/S ni BD.
- `backend/routes_telemetry.py`: consentimiento y eventos de la app.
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

## Catálogo ampliado (2.13.0)

La 2.13.0 añade al catálogo cerrado (`TELEMETRY_EVENTS_2_13` en
`telemetry_common.py`) 44 eventos, todos recuentos sin props. Lo que antes
sería una prop (un tramo, un sistema) es un evento con nombre propio, porque el
monitor guarda un valor por (instalación, día, hora, evento) y dos agregados
del mismo evento se pisarían. Ningún campo nuevo en el sobre firmado.

| Grupo | Eventos | Quién lo pone |
|---|---|---|
| Fiabilidad | `guardado_error_red`, `guardado_error_servidor`, `guardado_rechazado`, `datos_ilegibles`, `import_rechazado`, `csv_rechazado` | navegador (solo la clase, nunca el mensaje) |
| Demo | `demo_asiento_creado` (además de `asiento_creado`, que desde la 2.17.0 ya no cuenta editar un asiento) | navegador |
| Hitos | `hito_bienvenida_completada`, `hito_primera_cuenta`, `hito_primer_asiento`, `hito_primera_copia` | navegador; el servidor guarda solo el primero de cada cuenta (`telemetry_milestones`), nunca de la demo |
| Funciones | `simulador_prestamo` y `simulador_rendimiento` (una vez por sesión desde la 2.14.2, que recalcula sola al cambiar un dato), `mercado_consultado`, `informe_exportado_csv`, `filtro_usado` (una vez por sesión), `cuenta_archivada`, `recurrente_configurado` | navegador |
| Rendimiento | `carga_rapida/media/lenta` (< 1 s, 1-3 s, > 3 s), `guardado_rapido/medio/lento` (< 0,5 s, 0,5-2 s, > 2 s) | navegador |
| Aplicación instalada | `pwa_instalada` | navegador; el servidor la deja una vez al día y nunca en el escritorio |
| Modo | `modo_escritorio` (lanzador con `NEVERRED_QUIT_WHEN_IDLE=1`), `modo_docker` (`/.dockerenv` o `/run/.containerenv` de Podman), `modo_servidor` | servidor, con el primer `app_opened` del día |
| Sistema | `so_macos_11`…`so_macos_27`, `so_macos_otra`, `so_windows_10/11/otra`, `so_linux`: solo la versión principal; nada en Docker | servidor, una vez al día |
| Cuentas | `cuenta_activa_dia`: una por cuenta que abre la app ese día (no la demo) | servidor |
| Libro | `libro_hasta_100`, `libro_hasta_1000`, `libro_mas_1000`: tramo de asientos (no la demo) | servidor, una vez al día por cuenta |

El navegador no puede enviar los eventos que pone el servidor (`SERVER_EVENTS`
en `telemetry.py`; 400). `TELEMETRY_SINCE` dice desde qué versión llega cada
evento: el monitor calcula sus métricas solo con las instalaciones que ya la
tienen, porque las anteriores no lo envían.

Por estos datos nuevos, `CONSENT_NOTICE` pasa a 2: quien aceptó con la 2.12.0
o antes vuelve a ver la pregunta y, hasta que responda, no se registra nada
suyo. Retirar el consentimiento borra también sus hitos.

**Orden de despliegue:** primero el monitor (rama `telemetry-monitor`), después
la app. Un monitor anterior a esta versión rechaza el lote entero si trae un
evento que no conoce; desde esta versión, el monitor acepta los eventos
desconocidos con nombre bien formado y los descarta al guardar, así que las
próximas ampliaciones no exigirán coordinar el orden.

## Catálogo ampliado (2.14.2)

`TELEMETRY_EVENTS_2_14_2` añade `vista_presupuestos` (recuento sin props;
`TELEMETRY_SINCE` 2.14.2): Presupuestos pasa a ser una pestaña propia en vez
de una tarjeta de Informes. Contabilidad no tiene evento propio: envía el de la
subpestaña que se abre (`vista_diario`, `vista_mayor`, `vista_cuentas` o
`vista_informes`), así que las métricas de vistas siguen siendo comparables.
No es una categoría de datos nueva: `CONSENT_NOTICE` no cambia. Un monitor
anterior acepta el lote y descarta este evento; para contarlo, despliega antes
el monitor que lo conoce.

## Idioma y país (2.15.0)

`TELEMETRY_EVENTS_2_15` añade `idioma_es`, `idioma_gl`, `idioma_en`,
`idioma_pt`, `idioma_de`, `idioma_fr`, `idioma_it`, `idioma_ja`, `idioma_zh` e
`idioma_ru` (recuentos sin props; `TELEMETRY_SINCE` 2.15.0). El navegador envía
el del idioma de la interfaz con `app_opened`, y el servidor guarda como mucho
uno por cuenta y día (también de la demo). No son funciones: no suman en
«eventos» ni en las funciones del panel.

El país no es un evento ni viaja en el lote firmado:

- El relay público (`telemetry_relay.py`) lo deduce de la IP de cada envío de
  `ingest` (la de `X-Forwarded-For` del funnel, solo si el cliente directo es
  loopback) con una tabla de rangos en CSV `inicio,fin,país`: «IP to Country
  Lite» de DB-IP (licencia CC BY 4.0: cítala si publicas las cifras). Desde
  `monitor-v1.4.0` la baja y la renueva cada mes el actualizador del monitor,
  en `ip-country.csv`, junto a los módulos; `NEVERRED_RELAY_GEOIP` apunta a
  otro fichero. Se vuelve a leer si cambia (como mucho cada 5 minutos). Sin
  ella, o con una IP que no está, el envío sigue igual, sin país.
- Una dirección privada (la red de casa, Tailscale) no es de ningún país, y es
  la que tiene el propio Mac del monitor cuando envía. Con
  `NEVERRED_RELAY_LOCAL_COUNTRY` en el relay (`ES`), cuenta como de ese.
- El relay pasa al monitor solo el código ISO de dos letras, en la cabecera
  `X-NeverRed-Country` (`COUNTRY_HEADER` y `COUNTRY_RE` en
  `telemetry_common.py`; `relay_ingest(..., country=)` en
  `telemetry_forward.py`). La cabecera que mande un cliente no se reenvía.
- El monitor la acepta solo de un cliente loopback y en un lote aceptado, y
  guarda el último país de cada instalación en `sink_countries`. La IP no se
  guarda en ninguna tabla, y desde la 2.15.0 el relay tampoco la escribe en
  su log. Los logs de versiones anteriores sí la tienen.
- Un servidor o un Docker envían desde la IP del servidor: cuentan el país del
  servidor, no el de quien lo usa. La copia de seguridad del monitor no incluye `sink_countries`: tras
  restaurarla, cada instalación recupera su país con su siguiente envío.

Por ser una categoría de datos nueva, `CONSENT_NOTICE` pasa a 3. Un monitor
anterior acepta el lote, descarta estos eventos e ignora la cabecera.
Despliega antes el monitor y el relay que los conocen.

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

La app solo envía lo suyo. Desde la 2.17.0 ya no lleva un relay dentro
(`POST /api/telemetry-ingest` y `/api/telemetry-enroll` responden 404 y
`NEVERRED_SINK_LOCAL` ya no se usa): reenviaba al monitor lo que mandara
cualquiera. El único relay es el público (`telemetry_relay.py`), en la rama
`telemetry-monitor`.

## Topes de cada servidor (2.17.0)

- Cada cuenta puede guardar 2000 eventos al día y cada IP, mandar 600 lotes
  cada 10 minutos. Por encima, 429: el navegador conserva los 500 últimos
  eventos y los vuelve a mandar más tarde, sin avisar a nadie.
- «Enviar ahora» sale como mucho una vez por minuto en todo el servidor, y la
  demo no puede usarlo.

## Reintentos e idempotencia

- Backoff exponencial: 60 s, 120 s, 240 s… hasta 60 min.
- El monitor hace upsert por `(install_id, día, hora, evento)`.
- Solo se envían conteos agregados; nunca importes, textos ni datos
  contables.
- La cola no se pierde si el monitor no está disponible o una instalación
  está pendiente.
