---
layout: page
title: API
permalink: /api/
eyebrow: Documentación
description: Endpoints HTTP, autenticación por sesión, mercado, telemetría y códigos de respuesta.
---

Sesión en cookie `HttpOnly`; para scripts también se acepta `Authorization: Bearer`. CORS restringido al mismo origen. Desde la 2.17.0, con HTTPS la cookie se llama `__Host-nr_session`, y la app de escritorio responde `421` si el `Host` no es `127.0.0.1`, `localhost` o `::1`. Desde la 2.18.0, la app envía `X-NeverRed-User` con el `id` de la cuenta cuyos datos tiene: si la sesión es de otra, la respuesta es `401`. Es opcional.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Autenticación y cuenta</h3>
    <p>Registro, acceso, recuperación de contraseña, demo y borrado de cuenta.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sesiones</h3>
    <p>Consulta de sesiones propias y rotación para cerrar las demás.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Administración</h3>
    <p>Cuentas de la instalación: lista, rol, contraseña y verificación en dos pasos.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Contabilidad</h3>
    <p>Lectura y guardado de cuentas, asientos, presupuestos y recurrentes.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Mercado</h3>
    <p>Clave de Alpha Vantage, tickers, orden personalizado e histórico.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>Sistema y telemetría</h3>
    <p>Salud del servicio, latido de pestaña y consentimiento de telemetría.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
</div>

## Autenticación y cuenta {#autenticacion}

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (y, desde la 2.15.0, `lang` opcional) → `201 {token, user}` (409 si existe). Con `NEVERRED_VERIFY_EMAIL=1` solo cuentan `{email, lang}` y la respuesta es siempre `202 {pending: true}`, sin sesión: el enlace llega por correo |
| POST | `/api/verify` | `{token}` del enlace de confirmación → `200 {pending: true, email}`, sin cambiar nada. Con `{token, name, password, terms}` (y `lang` opcional) crea la cuenta con esos datos → `200 {token, user}` y abre sesión. `terms` es la versión de `/api/health`. 400 con `code: "link"` si el enlace no vale y con `code: "terms"` si faltan las condiciones |
| POST | `/api/terms` | `{version}` acepta las condiciones vigentes; se piden cuando `user.terms_required` trae su versión (409 si ya no es la vigente) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 si falla, 429 con rate-limit; 403 con `code: "unverified"` en una cuenta sin confirmar anterior a la 2.16.0, y se reenvía el enlace). Con la verificación en dos pasos (2.20.0), `401` con `code: "second_factor"` y un `ticket` de 5 minutos: falta el código. Desde la 2.23.0, `403` con `code: "suspended"` si la cuenta está suspendida. Si el servidor envía correos, entrar pone la cookie `nr_device`: un programa que no la guarde es cada vez un navegador nuevo, y a la cuenta le llega un aviso (como mucho 5 al día) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` es el de la aplicación o uno de recuperación; con este, `recovery_left` dice cuántos quedan. `403` con `code: "ticket"` si el permiso ha caducado |
| POST | `/api/logout` | Cierra la sesión actual |
| POST | `/api/password` | `{current, new, code}` cambia la clave y cierra otras sesiones; desde la 2.23.0, anula también los enlaces de recuperación pendientes |
| POST | `/api/email` | `{current, code, email}` cambia el correo de la cuenta (2.23.0). Si el servidor envía correos, `202 {ticket}`: nada cambia todavía y llega un código de 6 cifras a la dirección nueva (`429` tras 5 en un día). Si no, `200 {user}` (`409` si es de otra cuenta) |
| POST | `/api/email/confirm` | `{ticket, code}` termina el cambio → `200 {user}`. `403` con `code: "mail_code"` si no es el código y con `code: "ticket"` si ha pasado más de una hora |
| GET | `/api/second-factor` | Estado de la verificación en dos pasos (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, y `code` si ya está activada → `200 {secret, ticket}`: una clave nueva para la aplicación. No cambia nada hasta el paso siguiente |
| POST | `/api/second-factor/enable` | `{ticket, code}` la activa, o cambia la clave, con un código de la aplicación → `200 {user, recovery_codes}`, y cierra las demás sesiones |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: diez códigos nuevos; los anteriores dejan de valer |
| POST | `/api/second-factor/disable` | `{current, code}` la quita (403 en un servidor público) |
| POST | `/api/second-factor/later` | Deja de ofrecerla al entrar |
| POST | `/api/reset-request` | `{email}` envía enlace de recuperación (1 h); a una cuenta sin confirmar, el enlace para crearla |
| POST | `/api/reset-confirm` | `{token, new}` completa la recuperación |
| POST | `/api/demo` | Crea una demo temporal propia (`user.demo: true`) y abre sesión, sin registro; se borra a las 4 h. `503` si hay demasiadas a la vez. `{lang}`, opcional (2.18.0), es el idioma de sus datos |
| DELETE | `/api/account` | `{current, code}`: elimina el usuario y todos sus datos (también sin rastro en el registro interno de eventos). `409` si es la única administradora y hay más cuentas (2.22.0) |
| GET | `/api/me` | Usuario actual + `last_export` (última copia manual). `user.remember` (2.17.0) es `false` si se entró sin «Recuérdame». `user.tour` (2.21.0) es el paso del recorrido «Primeros pasos»: `0` sin empezar, `-1` terminado o dejado. `user.admin` (2.22.0) es `true` si la cuenta es administradora; si no lo es, no aparece |
| PUT | `/api/me` | `{name}` cambia el nombre de la cuenta (de 1 a 40 caracteres); `{lang}` (2.15.0), el idioma de la interfaz y de los correos: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` o `ru` (400 con otro); `{tour}` (2.21.0), el paso del recorrido, un entero de -1 a 99 |

`code` solo hace falta si la cuenta usa la verificación en dos pasos (2.20.0): es un código de la aplicación o uno de recuperación, y vale una sola vez. Si falta o no vale, la respuesta es `403` con `code: "second_factor"` (`429` tras demasiados fallos); si lo que falla es la contraseña, `403` sin `code`. En un servidor público, hasta que se activa, casi todo responde `403` con `code: "second_factor_required"`.

## Sesiones {#sesiones}

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/sessions` | Sesiones propias. `device` (2.18.0) es su navegador y su sistema, como `Firefox · Windows`, o `""` si no se sabe |
| POST | `/api/sessions/rotate` | Cierra las demás sesiones |

## Administración {#administracion}

Desde la 2.22.0 y solo para cuentas administradoras: a las demás les responden `403` con `code: "admin"`. `current` y `code` son los de quien administra.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Cuentas de la instalación, de la más antigua a la más nueva y de 20 en 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` es el `after` de la página siguiente, o `null`; `book_max`, la cuota (`0` = sin cuota). No salen las demos ni los registros sin confirmar. `suspended` (2.23.0) es desde cuándo está suspendida (`0` = no lo está) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): lo mismo, solo las que tienen `q` en el nombre o en el correo |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` da (`true`) o quita (`false`) el rol. `409` si es la primera cuenta o la única administradora |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` crea un enlace de un solo uso para elegir contraseña → `200 {sent: true}` si se ha enviado por correo (`502` si falla) o `200 {link, expires_at}` si el servidor no tiene correo |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` quita a esa cuenta la verificación en dos pasos (`409` si no la usa) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspende la cuenta (`true`) o la reactiva (`false`). `409` si es administradora |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) elimina la cuenta y todos sus datos. `409` si es administradora |

## Contabilidad {#contabilidad}

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/data` | Contabilidad del usuario, con importes en decimal y `ETag`. Si lo guardado está dañado, `500` con `code: "data_unreadable"`. Desde la 2.17.0 responde `{data, etag}`, comprimido si lo admites, y `304` con `If-None-Match`. Usa el `etag` del cuerpo: un proxy que comprime cambia la cabecera |
| PUT | `/api/data` | Guarda `{accounts, entries, seq, currency, budgets, recurring}` completo o nada (400 si algo no es válido). Con `If-Match`, 409 si otro dispositivo guardó antes o, desde la 2.16.1, si borró los datos. `413` con `code: "quota"` si supera `NEVERRED_USER_MAX_BYTES` y hace crecer el libro |
| DELETE | `/api/data` | `{current, code}`: con tu contraseña, borra tus datos contables y tu historial; queda una versión «Antes de borrar todo» que puedes restaurar (403 si la contraseña no es correcta) |
| GET | `/api/data/snapshots` | Historial de versiones: fecha, motivo y tamaño |
| POST | `/api/data/snapshots` | `{reason: "import"}` guarda una copia antes de importar; desde la 2.16.1, `{reason: "conflict"}`, antes de resolver un conflicto. Con `data` (2.17.0) guarda esos datos en vez de los del servidor. Si el cuerpo no se puede leer o pasa de 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: restaura esa versión; exige `If-Match` y guarda antes la actual |
| GET | `/api/data/snapshots/<id>/download` | Descarga esa versión en JSON |
| GET | `/api/diagnose` | Diagnóstico de tus datos, solo lectura |
| POST | `/api/export-log` | Marca una exportación manual (para el aviso de copia) |

Los importes se escriben con cifras y punto decimal, con dos decimales como máximo y hasta `9999999999999.99`. Exponentes (`1e3`), separadores de miles y cantidades mayores reciben un 400.

Desde la 2.23.0, si el servidor está ocupado con otros libros grandes responde `503` con `Retry-After`: repite la petición pasados esos segundos.

## Mercado {#mercado}

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/market/status` | ¿Hay clave propia? + nº de tickers + cuota diaria restante |
| POST | `/api/market/key` | `{key}` guarda tu clave personal de Alpha Vantage (solo vive en el servidor) |
| DELETE | `/api/market/key` | Olvida tu clave de Alpha Vantage |
| GET | `/api/market/tickers` | Tus tickers con último cierre y tendencia (de caché, sin gastar cuota) |
| POST | `/api/market/tickers` | `{symbol}` añade un ticker (valida y descarga su serie; si Alpha Vantage no responde, 429 «no responde» — sin gastar cuota) |
| PUT | `/api/market/order` | `{order}` guarda tu orden personalizado de tickers (lista de tus símbolos) |
| DELETE | `/api/market/tickers?symbol=X` | Quita un ticker |
| GET | `/api/market/history?symbol=X` | Serie diaria de cierre (~100 sesiones; sin ajustar, la ajustada es premium) + mín/máx/variación + dividendos/splits (`&refresh=1` fuerza descarga) |

## Sistema y telemetría {#sistema}

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/ping` | `{tab}` latido de pestaña para el autoapagado (sin auth). Desde la 2.16.1, también `hidden` y `closing` (opcionales): `true` si la pestaña está oculta o se está cerrando. Responde `quit_when_idle` (2.17.0): con `false` no hacen falta más latidos |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` es `"low"` con menos de 500 MB libres; en el servicio público responde entonces `503` con `ok: false`. Con `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) dice cómo fue la última copia: `ok`, `failed` o `pending`. Desde la 2.18.0, `mail` dice si puede enviar correos y, en la app de escritorio, `updates`, si busca actualizaciones al abrirse. Desde la 2.23.0, en la app de escritorio también sale `backup`, con `off` si las copias automáticas están apagadas, y `copies: true` si se pueden configurar |
| POST | `/api/telemetry` | Registra el uso de funciones (403 sin consentimiento; 400 con un evento fuera del catálogo o reservado al servidor, como `modo_*`, `so_*`, `libro_*` o `cuenta_activa_dia`; 429 con más de 2000 eventos por cuenta y día, desde la 2.17.0) |
| GET | `/api/telemetry-consent` | Estado de la opción de telemetría |
| PUT | `/api/telemetry-consent` | `{enabled}` activa o desactiva. Desactivar borra lo guardado en tu servidor, no lo ya enviado |
| GET | `/api/telemetry-summary` | Tus eventos de los últimos 30 días guardados en este servidor → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Estado de los envíos al receptor: si hay destino, el último correcto, los fallos y el próximo intento |
| POST | `/api/telemetry-forward` | Envía ahora lo pendiente → `200 {configured, pending, sent}` (403 en la demo; 429 si se ha enviado hace menos de un minuto) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): si la app de escritorio busca actualizaciones al abrirse. Vale para toda la instalación. `404` fuera del escritorio. Desde la 2.23.0, solo para administradoras (`403` con `code: "admin"`) |
| GET | `/api/backups` | Copias automáticas de la app de escritorio (2.23.0), solo para administradoras → `200 {enabled, folder, path, last, problem}`: la carpeta elegida (`""` = la de tus datos), dónde se guardan, la fecha de la última (`0` = ninguna) y qué falla (`""`, `missing` si no aparece la carpeta o `failed`). `404` fuera del escritorio o con `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` guarda el ajuste y responde lo mismo. Antes hace la copia que toque: si no puede, `400` con `code: "folder"` y no cambia nada |
