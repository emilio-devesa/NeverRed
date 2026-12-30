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
- `backend/telemetry_sink.py`: monitor; solo necesita `telemetry_common.py`.

## Configuración

La app es local pura salvo que exista `telemetry.conf` junto a la BD o que se
definan variables de entorno. Prioridad: entorno > `telemetry.conf` > valor
inyectado en el build.

```ini
# Nunca versionar valores reales.
NEVERRED_TELEMETRY_SINK=https://<tu-destino>
NEVERRED_TELEMETRY_TOKEN=<secreto-opcional>
```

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
| Funciones | `simulador_prestamo`, `simulador_rendimiento`, `mercado_consultado`, `informe_exportado_csv`, `filtro_usado` (una vez por sesión), `cuenta_archivada`, `recurrente_configurado` | navegador |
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

### El mapa

Desde `monitor-v1.5.0` la sección empieza con un mapa del mundo que colorea cada
país según sus instalaciones activas en el periodo, de frío (pocas) a caliente
(muchas):

- Lo dibuja el propio monitor, sin bibliotecas y sin pedir nada a nadie: los
  contornos y los nombres están en `WORLD`, en `telemetry_sink.py`.
- Hay hasta cinco colores, que se reparten entre 1 y el recuento del país que más
  tiene. Los tramos crecen en proporción, para que ese país no deje a todos los
  demás del mismo color. La leyenda dice cuántas instalaciones es cada uno, y la
  lista de países usa los mismos colores.
- Un país que casi no se vería, como Andorra, lleva además un punto si tiene alguna.
- Lo que no se puede dibujar («Desconocido», la Antártida o un código que no es de
  la ISO 3166) sale solo en la lista.
- `backend/make_map.py` genera `WORLD` a partir de Natural Earth 5.1.2, que es de
  dominio público. Las fronteras solo sirven para situar cada código: Crimea está en
  Ucrania, y Chipre y Somalia, enteras. La proyección es Equal Earth, que conserva
  las superficies.

## Emparejamiento asimétrico

- Primer envío con consentimiento, con destino y sin token: la app genera
  `telemetry-key[.pub]` (Ed25519 con `ssh-keygen`, permisos `600`) junto a la
  BD y se enrola sola.
- Sin aprobar, el monitor responde `pending` y la app retiene los agregados
  (cursor intacto). Al aprobar, el siguiente envío los entrega en lotes de
  horas completas (como máximo 500 agregados por envío); un backlog mayor
  avanza en varios envíos en vez de quedar bloqueado.
- Aprobar, vetar o revocar:
  - desde el dashboard del monitor (los formularios llevan ya el token
    anti-CSRF oculto), o
  - por API en dos pasos (el endpoint exige token CSRF y valida Host de
    loopback + Origin/Referer propios, anti CSRF web y anti DNS-rebinding):

    ```bash
    CSRF=$(curl -s http://127.0.0.1:8140/api/sink-csrf | python3 -c "import json,sys; print(json.load(sys.stdin)['csrf'])")
    curl -s -X POST http://127.0.0.1:8140/api/sink-identity \
      -H "Content-Type: application/json" \
      -d "{\"install_id\": \"...\",
           \"action\": \"approve\",      # reject | revoke | clear
           \"csrf\": \"$CSRF\"}"
    ```
  `clear` quita todas las pendientes que aún no tienen datos y no lleva
  `install_id`.
- El bearer compartido sigue disponible como modo legacy si el monitor define
  `NEVERRED_SINK_TOKEN`; el camino recomendado es la firma.

## Monitor y dashboard

```bash
python3 backend/telemetry_sink.py --host 127.0.0.1 --port 8140
```

Todas las métricas salen de lo que la app ya envía: por instalación, día y hora
UTC, el recuento de cada evento con la versión y la plataforma, la hora de
llegada de cada lote y los envíos y fallos acumulados. Nada pide cambios en la
app ni en el contrato. Las fichas van ordenadas por utilidad:

- **Cabecera**: selector de periodo (7, 30 o 90 días, o todo; 30 por defecto,
  con enlaces GET `?periodo=`, que conservan el resto de la URL) y cuatro
  cifras con su variación frente al periodo anterior de la misma longitud:
  instalaciones activas, nuevas (primer dato en el periodo), fidelidad (media
  de activas al día ÷ activas del periodo) y eventos por instalación activa.
  Si hay instalaciones pendientes, la barra superior lo avisa y enlaza a su
  tabla.
- **Actividad** (periodo): línea de instalaciones activas por día y barras de
  altas por semana. Cuenta también las que llevan más de 30 días sin datos;
  no se distingue si dejaron la app o retiraron el consentimiento.
- **Retención** (todo el historial): cohortes por semana de alta, con el
  porcentaje de cada una que siguió enviando datos 0 a 7 semanas después, y
  el embudo enviar datos → abrir el diario → crear un asiento → asientos en
  2 días o más → exportar una copia, con la mediana de días hasta el primer
  asiento. Las cohortes de menos de 5 instalaciones salen atenuadas y con *.
  El embudo incluye la demo. Desde 2.13.0, debajo, los hitos de las
  instalaciones que empezaron con ella (bienvenida, primera cuenta, primer
  asiento, primera copia), la parte de los asientos que son de la demo y
  cuántas de las que la probaron crearon su primer asiento real.
- **Funciones más empleadas** (periodo): por eventos (la tarta de siempre) o
  por alcance (`?medida=alcance`: porcentaje de activas que usaron cada
  función), y cuatro indicadores: aperturas por día activo, vistas por
  apertura, asientos borrados por cada 100 creados y activas que exportaron
  una copia.
- **Cuándo se usa (UTC)** (todo el historial): día del mes, día de la semana y
  hora, más el pico en un día y en una hora.
- **Adopción de versiones** (periodo): áreas apiladas con el reparto diario
  de las activas por versión (siete más recientes y «Otras»; cada instalación
  cuenta una vez al día, con su versión más alta), días hasta que una versión
  (o una posterior) llega al 50 % y al 90 % de las activas de un día, las
  instalaciones activas en los últimos 14 días que siguen en una versión
  anterior a la más reciente y las que bajaron de versión alguna vez.
- **Fiabilidad y rendimiento** (periodo, desde 2.13.0): guardados fallidos por
  cada 100 intentos por versión (y por clase: red, servidor, rechazo),
  instalaciones con datos ilegibles, copias y CSV rechazados al importar, y el
  reparto de cargas y guardados por tramo de tiempo.
- **Entorno de las instalaciones** (periodo, desde 2.13.0): modo de
  instalación, sistema, tamaño del libro y cuentas por instalación (máximo de
  cuentas distintas en un día), cada instalación una vez con su último dato, y
  cuántas de servidor o Docker usan la aplicación web instalada.
- **Idioma y país** (periodo, desde 2.15.0): idioma de la interfaz, y país
  aproximado de las instalaciones activas, en un mapa del mundo (desde
  `monitor-v1.5.0`) y en una lista. Dice cuántas no lo tienen todavía,
  de qué fecha es la tabla del relay, por qué no se ha podido renovar y qué
  país se da a tu red privada. El relay deja esos datos en
  `relay-state.json`, junto a los módulos, porque el monitor es otro proceso.
- **Versiones** y **Plataformas** (periodo): las tartas de eventos.
- **Salud**: conflictos (409) por cada 100 asientos por versión y retraso de
  entrega de los lotes (del fin de su hora a su llegada) en el periodo, y
  fallos medios por envío por versión y por plataforma, acumulados porque la
  app solo comunica los totales. El retraso usa la hora de llegada guardada,
  que un reenvío actualiza; los lotes importados sin ella no cuentan.

Cada gráfico tiene su tabla en «Ver los valores» y el valor de cada día al
pasar el ratón. En «Adopción de versiones», pasar el ratón por una franja (o su
leyenda) resalta su versión en la leyenda y en «Velocidad de adopción» (todas
las agrupadas, si es «Otras») y oscurece el resto; pasar por una fila de la
tabla, o enfocarla con Tab, resalta esa fila y su franja. Es CSS (`:has()`),
como en las tartas.

Los clics en el periodo, el orden, la medida y el tema no recargan la página:
un pequeño script del propio panel pide la página nueva y sustituye la barra de
enlaces, la cabecera y el contenido, conservando la posición, las fichas
plegadas y el foco, y la URL cambia igual (Atrás y Adelante funcionan). Es una
mejora por encima: los enlaces son normales y, sin JavaScript o si algo falla,
el clic recarga la página como antes. Las descargas, los enlaces externos y los
formularios (aceptar, expulsar, importar) no pasan por él. Los de actividad, funciones, versiones,
plataformas y adopción se descargan en CSV (`/api/sink-csv?tabla=…&periodo=…`,
solo en loopback y desde el propio panel, como la copia; UTF-8 con BOM y sin
celdas que una hoja de cálculo ejecute como fórmula). En las tartas, las filas
de la lista también se recorren con el teclado (Tab) y el foco resalta igual
que el ratón. Las fechas de la tabla de instalaciones son relativas («hace
5 min»), con la exacta al pasar el ratón, y la barra superior queda fija al
desplazarse.

Límite común: en el modo servidor o Docker, todas las cuentas de un servidor
son una sola instalación.

Los eventos de sistema de 2.13.0 (guardados, errores, tiempos, modo, sistema,
libro, hitos, demo; `SYSTEM_EVENTS` en el monitor) no suman en «eventos», en
los mapas de calor ni en las tartas: así las cifras de la 2.13.0 se comparan
con las anteriores. Las funciones nuevas sí suman; en «Alcance», su porcentaje
es sobre las activas que ya tienen la versión que las envía. Las fichas de
fiabilidad y entorno solo usan instalaciones con la 2.13.0 o posterior, y la
CSV tiene también las tablas `fiabilidad` y `entorno`.

La ficha «Cuándo se usa (UTC)» dibuja cuadros de gris a verde, como el gráfico
de contribuciones de GitHub. Tiene dos columnas, instalaciones activas y
eventos; en cada una, el mes en dos filas (del 1 al 15 y del 16 al 31), la
semana de lunes a domingo y las 24 horas en 12 × 2. Usa solo lo que ya se
recibe (fecha y hora UTC de cada agregado), así que incluye el historial y la
app no envía nada nuevo.

- Es acumulado, desde el primer día con datos hasta el último.
- Una instalación activa cuenta una vez por día (u hora) en que usó la app.
- Cada día del mes (y de la semana) es la media de las veces que existió en ese periodo: el 31
  solo está en siete meses y el 29 de febrero, en los bisiestos. Un día que no
  existió en el periodo sale con borde discontinuo, distinto de «sin uso».
- Niveles: gris sin actividad; cuatro verdes por cuartiles de los valores no
  nulos, y el máximo siempre en el verde más intenso.
- El día y la hora son UTC: un uso a las 00:30 de España cuenta en el día
  anterior.
- Cada cuadro tiene el valor exacto al pasar el ratón, y «Ver los valores»
  abre la tabla. Los
totales se agregan en SQL y el listado de instalaciones se limita a las 100
más recientes (el encabezado muestra el total real). Las fichas de datos son
`<details>` nativos: se pliegan con ratón o teclado y no necesitan JavaScript.
La cabecera muestra la versión instalada del monitor (la etiqueta
`monitor-vX.Y.Z`, leída de `monitor-version.json`), también publicada como
`monitor_version` en `/api/sink-summary` y en la copia de seguridad (`null` si
el actualizador no está instalado). Hasta `monitor-v1.1.1` se mostraba además
una versión del panel, `PANEL_VERSION`, que ya no se mantenía y se retiró.
La cabecera sigue el estilo de la web de documentación, con dos bandas a
todo el ancho de la ventana. La primera es una barra con el icono de la app
(copia de `icon.svg` de `main`, incrustada en `telemetry_sink.py`), los chips
«GitHub» y «Documentación» y el botón cuadrado de tema, que muestra el icono
del tema actual y se anuncia como «Cambiar a tema claro» u «oscuro». La
segunda es una franja con los dos resplandores de la web (índigo y violeta),
la píldora «Solo agregados · actualizado …», el título y las cuatro fichas de
datos, cada una con un icono de trazo como las funciones de la web. Los
iconos son decorativos para los lectores de pantalla. El botón de tema es un
enlace GET (`?tema=claro` u
`?tema=oscuro`) que guarda la preferencia en la cookie `nr_monitor_tema`
(`HttpOnly`, `SameSite=Strict`) y vuelve al panel sin el parámetro; sin cookie,
el panel es oscuro.
Colores y accesibilidad del panel:

- Las tartas usan ocho tonos por tema, validados para daltonismo entre
  porciones contiguas. Con más de ocho categorías muestran las siete mayores y
  «Otros (n)» en gris, que suma el resto; ningún color se repite. Las porciones
  van separadas por una línea del color del fondo. Son decorativas para los
  lectores de pantalla: la leyenda y la lista tienen todos los nombres y
  valores. Las barras de la lista usan el color de su porción, o el gris si
  esa categoría entra en «Otros».
- Al pasar el ratón por una porción o por su elemento de la leyenda, se
  resaltan sus filas de la lista (todas las que suman en «Otros», si es esa
  porción) y se oscurecen las demás porciones, filas y elementos de la
  leyenda. Al pasarlo por una fila, se resaltan esa fila, su porción y su
  elemento de la leyenda, y se oscurece todo lo demás, también las otras
  filas de «Otros». Va solo
  con CSS (`:has()`, Safari 15.4, Chrome 105 y Firefox 121 en adelante); sin
  ese soporte, el panel se ve igual, sin resaltado.
- Todo el texto tiene un contraste de al menos 4,5:1 y los bordes de botones y
  campos, de al menos 3:1, en los dos temas. La prueba
  `test_monitor_activity.py` lo comprueba.
- Los números de las tarjetas no son encabezados, los botones de cada
  instalación dicen a cuál afectan, los enlaces externos avisan de que abren
  otra pestaña y, en pantallas estrechas, cada fila de los rankings ocupa dos
  líneas.

Los rankings se ordenan por nombre, total o porcentaje desde enlaces GET
(`sort_event`, `sort_version` y `sort_platform`, con valores como
`name:asc` o `count:desc`), sin JavaScript. Las instalaciones se ordenan por
nombre o por el último cambio de estado (`sort_install`). El orden es
compartible por URL y un valor inválido cae al orden por defecto.

La ficha de instalaciones es una tabla con, por instalación: el ID completo,
el estado (pendiente, aceptada o rechazada), la fecha y hora de aceptación, la
plataforma, la fecha y hora del último envío recibido y el botón que
corresponde (Aceptar y Rechazar, o Expulsar). La aceptación es la fecha del
cambio de estado de una instalación aceptada; la plataforma es la del lote más
reciente y el último envío sale de las estadísticas de cliente, que se
actualizan con cada lote. Las fechas van en la hora local del equipo del
monitor. Una instalación pendiente o rechazada no tiene envíos aceptados, así
que esas columnas quedan en «—». En pantallas estrechas la tabla se desplaza
en horizontal dentro de su ficha. Con dos pendientes o más, un botón las quita
todas a la vez, salvo las que ya tienen datos (las de una copia importada). No
las rechaza: una rechazada no puede volver a pedir el alta, y las que sean de
verdad la piden solas en un minuto.
Debe escucharse en loopback o en una red privada, nunca expuesto
directamente. Aunque se enlace a `0.0.0.0`, el panel y
`/api/sink-summary` solo responden a clientes cuya IP de origen sea
loopback (además de exigir `Host` de loopback).

### Copia de seguridad: exportación

`GET /api/sink-export` descarga un JSON con **todos** los lotes, identidades y
estadísticas del monitor (no solo las 100 instalaciones que muestra el panel),
en orden determinista. Cabeceras: `application/json`, `Content-Disposition:
attachment`, `Cache-Control: no-store`. La ruta exige loopback, `Host` de
loopback y `Origin`/`Referer` propio si el navegador los envía.

```json
{
  "format": "neverred-sink",
  "format_version": 1,
  "monitor_version": "1.1.2",
  "exported_at": "2026-12-14T18:30:00Z",
  "counts": {"batches": 1, "identities": 1, "stats": 1},
  "batches": [{"install_id": "...", "day": "2026-12-13", "hour": "10",
               "event": "vista_diario", "count": 3, "version": "2.9.0",
               "platform": "macOS", "updated_at": 1765631400}],
  "identities": [{"install_id": "...", "pubkey": "ssh-ed25519 ...",
                  "status": "approved", "first_seen": 1, "updated_at": 1}],
  "stats": [{"install_id": "...", "total_sends": 12, "total_fails": 1,
             "version": "2.9.0", "updated_at": 1}]
}
```

El fichero no contiene tokens, pero sí `install_id` y claves públicas: es
seudónimo, no anónimo, y debe guardarse como dato sensible.

Desde `monitor-v1.5.0` se prepara fila a fila en un archivo temporal, así que no
gasta más memoria cuantos más datos haya (`D-154`). Un millón de recuentos son
unos 200 MB. Si no queda sitio en el disco, responde `507` y lo dice.

```bash
curl -s http://127.0.0.1:8140/api/sink-export -o neverred-sink.json
```

### Copia de seguridad: importación

`POST /api/sink-import` **solo añade**: nunca sobrescribe lotes, estadísticas ni
estados de identidades existentes. Reimportar la misma copia no duplica nada
(las claves primarias son `install_id` para identidades y estadísticas y
`(install_id, day, hour, event)` para lotes); los choques se cuentan como
«ya existentes». Los lotes y estadísticas que falten sí se recuperan.

Las identidades de la copia entran **siempre en `pending`**, aunque el fichero
diga `approved` o `rejected`: la aprobación es una decisión manual del
operador. Mientras sigan pendientes, la app emisora no podrá enviar datos
nuevos, pero los lotes históricos recuperados sí aparecen en el panel (la
filtración por aprobación ocurre en la ingesta, no en la consulta).

Entradas admitidas, todas con token CSRF:

- **Fichero** (`multipart/form-data`, campo `backup`) o **pegado** (campo
  `payload`) desde la ficha «Copia de seguridad». Responden `303` al panel con
  el resumen de la importación en la URL (`imported=1&bi=…&bs=…&ii=…&is=…&si=…&ss=…`).
- **API JSON** (`application/json` con el mismo cuerpo que exporta la copia y
  `X-CSRF-Token`). Responde `{"ok": true, "inserted": {...}, "skipped": {...}}`.
- `application/x-www-form-urlencoded` con `csrf` y `payload` para el pegado sin
  fichero.

Orden de defensas: loopback, `Host` de loopback, `Origin`/`Referer` propio y
token CSRF (el token va en el formulario o en `X-CSRF-Token`). Un único campo
inválido rechaza la copia entera con `400` y un mensaje concreto: la validación
completa ocurre en tablas temporales antes de abrir la transacción, y la
escritura es `BEGIN IMMEDIATE` + rollback ante cualquier error. Desde el panel,
los avisos se leen en una página con un enlace para volver.

Un fichero no tiene límite de tamaño: se lee por partes y necesita libre en el
disco el triple de lo que ocupa. Hasta `monitor-v1.4.0` el límite era de 8 MiB,
que con datos de varios años no bastaba para volver a importar la propia copia
(`D-154`). Sí lo tienen lo que se pega (8 MiB) y cada fila (64 KiB). Un envío de
más de 8 MiB tiene que llevar el token al principio: en `X-CSRF-Token` o, con
`curl -F`, en el primer campo.

```bash
CSRF=$(curl -s http://127.0.0.1:8140/api/sink-csrf | python3 -c "import json,sys; print(json.load(sys.stdin)['csrf'])")
curl -s -X POST http://127.0.0.1:8140/api/sink-import \
  -H 'Content-Type: application/json' -H "X-CSRF-Token: $CSRF" \
  -T neverred-sink.json
```

**Hardening del panel (desde `d0e69ab`, 2026-10-24):** el panel no tiene
login, así que sus rutas de control (panel, `/api/sink-summary`,
`/api/sink-csrf`, `/api/sink-identity`, `/api/sink-export`, `/api/sink-csv` y
`/api/sink-import`) ejecutan tres defensas, por este orden:
1. **Host e IP de origen de loopback obligatorios** — mata el DNS-rebinding
   (el rebinding pide por el dominio del atacante) y evita que un cliente de
   la red lea el panel aunque el sink se enlace a `0.0.0.0`;
2. **`Origin`/`Referer` propios** si el navegador los manda — un
   formulario cruzado de otra web (CSRF a localhost) queda rechazado; el
   CLI sin cabeceras de navegador sigue admitido. Tolerancia para clientes
   reales: un `Origin` con valor `null` (Safari en modo privado, webviews)
   o sin puerto (quirk de Safari) se trata como «sin Origin» siempre que
   el `Host` sea loopback y el token CSRF sea válido — la barrera
   principal sigue siendo el token, y el DNS-rebinding queda cubierto por
   la defensa 1.
3. **Token anti-CSRF** (TTL 1 h, no de un solo uso, tope 1000 activos) —
   lo emite el propio HTML del panel (campo oculto `name=csrf` en
   approve/reject/revoke), `/api/sink-csrf` y `/api/sink-summary`; el POST lo
   exige.

Además ambos servicios (app y monitor) mandan `Referrer-Policy:
no-referrer` y `Permissions-Policy`
`camera=(), microphone=(), geolocation=()` en toda respuesta. Desde
`monitor-v1.5.0`, el monitor también manda `X-Frame-Options: DENY` y
`Content-Security-Policy: frame-ancestors 'none'`: sin ellas, otra web podía
mostrar el panel en un marco invisible y aprovechar un clic para aceptar una
instalación (S-81).

La copia desplegada en `~/Library/Application Support/NeverRed-monitor/` se
pone al día sola con cada etiqueta `monitor-vX.Y.Z` publicada (ver
[Actualización automática](#actualización-automática)).

### Cuánto se guardan los datos

El monitor guarda sin plazo lo que recibe: los recuentos por instalación, día y
hora, el país y los envíos acumulados (decisión del 30/12/2026, DP-34). No hay
limpieza automática, y retirar el permiso en la app o expulsar una instalación
no borra lo que ya envió. Las altas sin aprobar y sin datos sí caducan, a los 30
días.

## Despliegue permanente (monitor + relay + funnel)

Para recibir telemetría de máquinas externas sin depender de que una
instalación de la app esté abierta:

- **Monitor** (`telemetry_sink.py`, loopback 127.0.0.1:8140): la BD es
  `telemetry-sink.db` junto al propio script. Copia operativa en
  `~/Library/Application Support/NeverRed-monitor/` — los LaunchAgents
  no pueden leer `~/Documents` (TCC), así que allí se copian los módulos
  (`telemetry_common.py`, `telemetry_forward.py`, `telemetry_sink.py`,
  `telemetry_relay.py`, `monitor_update.py`) y la BD; el repo queda como
  fuente. Se pone al día solo (ver
  [Actualización automática](#actualización-automática)).
- **Relay público** (`telemetry_relay.py`, loopback 127.0.0.1:8082):
  servicio independiente, pequeño, que SOLO retransmite
  `POST /api/telemetry-ingest` y `/api/telemetry-enroll` al monitor
  (Authorization intacta; el monitor revalida todo). El dashboard,
  `/api/sink-identity` (aprobar/vetar) y `/api/sink-export`/`/api/sink-import`
  **no se exponen**: el proxy de Tailscale entra como 127.0.0.1 y el control
  «Solo local.» del monitor vendría de menos — por eso no sale por el funnel.
  Limita lo que puede enviar cada red (ver [Relay](#relay)) y admite un
  prefijo de camino por `NEVERRED_RELAY_PREFIX` (`/telemetry`).
  - Límite de confianza (auditoría 2.6.9, T-4; endurecido en 2.8.0): el
    rate-limit solo acepta `X-Forwarded-For` si el cliente directo es
    loopback (el proxy del funnel entra como 127.0.0.1). Cualquier otro
    cliente usa su IP remota real, así que no puede falsificar el XFF ni
    evadir el límite aunque el relay se exponga por error.
- **LaunchAgents** (`~/Library/LaunchAgents/io.github.emilio-devesa.
  neverred.telemetry-{sink,relay}.plist`): RunAtLoad + KeepAlive, logs
  en `~/Library/Logs/NeverRed/`. Un tercero, `telemetry-update`, ejecuta el
  actualizador. Los ajustes del relay van en su plist, y no basta con
  reiniciarlo: hay que volver a cargarlo. Para que tu red privada tenga país:

  ```bash
  P=~/Library/LaunchAgents/io.github.emilio-devesa.neverred.telemetry-relay.plist
  /usr/libexec/PlistBuddy -c "Add :EnvironmentVariables:NEVERRED_RELAY_LOCAL_COUNTRY string ES" "$P"
  launchctl bootout gui/$(id -u) "$P" && launchctl bootstrap gui/$(id -u) "$P"
  ```
- **Funnel** (Tailscale): publicado en la raíz del host público sin que
  la app esté abierta. Servir/revisión:

  ```bash
  /Applications/Tailscale.app/Contents/MacOS/Tailscale funnel --bg http://127.0.0.1:8082/telemetry
  /Applications/Tailscale.app/Contents/MacOS/Tailscale funnel status
  ```

Los clientes apuntan `NEVERRED_TELEMETRY_SINK` a la URL pública del host
(sin sufijo). End-to-end verificado desde una máquina Windows externa:
`ingest` inválido → 401 del monitor, `enroll` válido →
`{"enroll": "pending"}`; el `approve` sigue siendo solo local.

Nota Sybil: cualquiera puede pedir el alta, y nada se almacena como telemetría
hasta que la identidad esté aprobada y la firma verifique. Las altas en espera
tienen tres límites: 20 nuevas por red y día, 500 en total (al llegar una más,
sale la más antigua) y 30 días sin aprobar (S-29, S-73). Quien disponga de
muchas redes puede llenar la lista igualmente; el panel las quita de una vez y
las de verdad vuelven a pedirla solas.

> **Decisión 24/10/2026 (auditoría 2.6.9, D-13):** el riesgo se **acepta
> tal cual** — la barrera real es la aprobación manual y no cambia nada el
> que haya pendientes de más. El «pendiente de protocolo» (ventanas/
> límites) queda como opción futura si la superficie del funnel crece.
>
> Revisada en `monitor-v1.5.0` (S-73): sí cambiaba algo, porque con la lista
> llena no entraba ninguna alta nueva durante 30 días.

### Actualización automática

`backend/monitor_update.py` comprueba si hay una versión nueva del monitor y
la instala. Lo lanza el LaunchAgent
`io.github.emilio-devesa.neverred.telemetry-update` al iniciar sesión y cada
6 horas; registra en `~/Library/Logs/NeverRed/telemetry-update.log`.

Solo cuenta como publicada una **etiqueta anotada `monitor-vX.Y.Z` firmada con
la clave de release** de NeverRed, sobre un commit de la rama
`telemetry-monitor`. Un commit sin etiqueta no llega al Mac. Las etiquetas no
empiezan por `v`, así que no lanzan el workflow de release de la app.

En cada pasada:

1. Trae la rama y las etiquetas `monitor-v*` a `repo/` (repositorio propio,
   junto a los módulos). Sin red, termina sin cambios.
2. Toma la etiqueta más alta. Si no es más nueva que la instalada, termina; no
   instala nunca una versión anterior.
3. Verifica la firma con `git verify-tag` contra la clave pública de release,
   que va dentro del propio actualizador, y que el commit esté en la rama.
4. Extrae `backend/` en una carpeta temporal y pasa todas sus pruebas.
5. Si los módulos no cambian, solo anota la versión. Si cambian, guarda los
   módulos y una copia en caliente de la BD en `backups/` (las 5 últimas),
   instala los nuevos y reinicia monitor y relay con `launchctl kickstart -k`.
6. Si en 30 s el monitor (`127.0.0.1:8140/`) o el relay
   (`127.0.0.1:8082/health`) no responden, vuelve a los módulos anteriores y
   los reinicia. La BD no se restaura sola: la copia queda en `backups/`.
7. Baja de DB-IP la tabla de países del relay si no tiene la de este mes (unos
   5 MB). Comprueba el tamaño, el formato y que traiga al menos 100 000 rangos
   antes de cambiarla. Si falla, sigue la anterior y lo intenta en la pasada
   siguiente. No se envía ningún dato: es la descarga de un fichero público.

Cada éxito o fallo se notifica en macOS. Una etiqueta que falla (firma,
pruebas o arranque) se anota en `monitor-update-state.json` y no se vuelve a
intentar: se corrige y se publica la siguiente. No poder bajar la tabla de
países no se notifica: lo dice el panel. Si una etiqueta ya descargada
cambia en GitHub, las actualizaciones se **bloquean** hasta revisarlo; si el
cambio es legítimo, se borra `repo/`. La versión instalada está en
`monitor-version.json`. `backups/` contiene datos reales: no se comparte.

La cabecera del panel lo resume en una píldora, bajo la de «Solo agregados»:
versión del monitor, hora de la última comprobación y de la última
instalación. El punto es verde si la última
comprobación fue bien y hace menos de 13 h; ámbar, con el motivo en el texto, si
falló o es más antigua; gris si el actualizador no está instalado.

Publicar una versión (con las pruebas de la rama en verde):

```bash
git switch telemetry-monitor
git -c gpg.format=ssh -c user.signingkey=<ruta-a-la-clave-de-release> \
    tag -s monitor-vX.Y.Z -m "Monitor vX.Y.Z: resumen"
git push origin monitor-vX.Y.Z
```

Instalar, consultar y desinstalar el actualizador:

```bash
python3 backend/monitor_update.py --install-agent   # lo copia y crea el agente
python3 "$HOME/Library/Application Support/NeverRed-monitor/monitor_update.py" --check
launchctl kickstart gui/$(id -u)/io.github.emilio-devesa.neverred.telemetry-update
python3 "$HOME/Library/Application Support/NeverRed-monitor/monitor_update.py" --uninstall-agent
```

## Relay

Las betas sin acceso directo al monitor pueden enviar a
`POST /api/telemetry-ingest` o `/api/telemetry-enroll` del relay
(`telemetry_relay.py`, el funnel). Desde la 2.17.0 es el único: la app ya no
lleva uno dentro. El relay:

- valida tamaño (1 MB; 4 KB en un alta) y JSON,
- limita lo que puede enviar cada red (tabla de abajo),
- atiende una sola petición por conexión,
- reenvía al monitor local, siempre el mismo (`--sink`, por defecto
  `http://127.0.0.1:8140`),
- conserva la autenticación para que el monitor la valide.

El destino no lo elige el cliente: no hay SSRF.

Límites desde `monitor-v1.5.0` (S-73). Una red es una dirección IPv4 o una /48
de IPv6, que es lo máximo que recibe una línea; se recuerda solo en memoria.

| Límite | Valor | Al pasarse |
|---|---|---|
| Peticiones por red | 60 cada 600 s (`NEVERRED_RELAY_RATE_MAX/WINDOW`) | `429` |
| Altas nuevas por red | 20 al día; repetir la misma no cuenta | `429` |
| Peticiones a la vez por red | 8 | `503` |
| Peticiones a la vez en total | 128 | `503` |
| Tiempo para que llegue entera | 15 s | `408` |
| Redes que se recuerdan | 10 000; después se olvida la más antigua | — |

La app reintenta todas esas respuestas y no pierde nada; solo descarta un lote
con `400` o `413`. Las peticiones pasan al monitor de 4 en 4: solo guarda 5 en
espera y, en una ráfaga, cortaba la mitad.

Con 16 redes a la vez se puede llenar el relay un momento; mantenerlo lleno pide
unas 85, porque cada una tiene 60 peticiones cada 10 minutos y ninguna dura más
de 15 s. Mientras tanto, los demás reciben `503`; al parar, se recupera solo.

## Reintentos e idempotencia

- Backoff exponencial: 60 s, 120 s, 240 s… hasta 60 min.
- El monitor hace upsert por `(install_id, día, hora, evento)`.
- Solo se envían conteos agregados; nunca importes, textos ni datos
  contables.
- La cola no se pierde si el monitor no está disponible o una instalación
  está pendiente.

## Pendiente de protocolo

Ventanas de enrolamiento y alertas de lote para mitigar Sybil. Opción futura: el
límite de altas por periodo ya está en `monitor-v1.5.0` (ver la nota Sybil).
