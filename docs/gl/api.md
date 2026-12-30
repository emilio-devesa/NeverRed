---
layout: page
title: API
lang: gl
ref: /api/
permalink: /gl/api/
eyebrow: Documentación
description: Endpoints HTTP, autenticación por sesión, mercado, telemetría e códigos de resposta.
---

Sesión en cookie `HttpOnly`; para scripts tamén se acepta `Authorization: Bearer`. CORS restrinxido á mesma orixe. Desde a 2.17.0, con HTTPS a cookie chámase `__Host-nr_session`, e a app de escritorio responde `421` se o `Host` non é `127.0.0.1`, `localhost` ou `::1`. Desde a 2.18.0, a app envía `X-NeverRed-User` co `id` da conta cuxos datos ten: se a sesión é doutra, a resposta é `401`. É opcional.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Autenticación e conta</h3>
    <p>Rexistro, inicio de sesión, recuperación de contrasinal, demo e borrado da conta.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sesións</h3>
    <p>Consulta das sesións propias e rotación para pechar as demais.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Administración</h3>
    <p>Contas da instalación: lista, rol, contrasinal e verificación en dous pasos.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Contabilidade</h3>
    <p>Lectura e gardado de contas, asentos, orzamentos e recorrentes.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Mercado</h3>
    <p>Clave de Alpha Vantage, tickers, orde personalizada e histórico.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>Sistema e telemetría</h3>
    <p>Saúde do servizo, latido de lapela e consentimento de telemetría.</p>
    <span aria-hidden="true">Ver endpoints →</span>
  </a>
</div>

## Autenticación e conta {#autenticacion}

| Método | Ruta | Descrición |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (e, desde a 2.15.0, `lang` opcional) → `201 {token, user}` (409 se existe). Con `NEVERRED_VERIFY_EMAIL=1` só contan `{email, lang}` e a resposta é sempre `202 {pending: true}`, sen sesión: a ligazón chega por correo |
| POST | `/api/verify` | `{token}` da ligazón de confirmación → `200 {pending: true, email}`, sen cambiar nada. Con `{token, name, password, terms}` (e `lang` opcional) crea a conta con eses datos → `200 {token, user}` e abre sesión. `terms` é a versión de `/api/health`. 400 con `code: "link"` se a ligazón non vale e con `code: "terms"` se faltan as condicións |
| POST | `/api/terms` | `{version}` acepta as condicións vixentes; pídense cando `user.terms_required` trae a súa versión (409 se xa non é a vixente) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 se falla, 429 con límite; 403 con `code: "unverified"` nunha conta sen confirmar anterior á 2.16.0, e reenvíase a ligazón). Coa verificación en dous pasos (2.20.0), `401` con `code: "second_factor"` e un `ticket` de 5 minutos: falta o código. Desde a 2.23.0, `403` con `code: "suspended"` se a conta está suspendida. Se o servidor envía correos, entrar pon a cookie `nr_device`: un programa que non a garde é cada vez un navegador novo, e á conta chégalle un aviso (como moito 5 ao día) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` é o da aplicación ou un de recuperación; con este, `recovery_left` di cantos quedan. `403` con `code: "ticket"` se o permiso caducou |
| POST | `/api/logout` | Pecha a sesión actual |
| POST | `/api/password` | `{current, new, code}` cambia o contrasinal e pecha as demais sesións; desde a 2.23.0, anula tamén as ligazóns de recuperación pendentes |
| POST | `/api/email` | `{current, code, email}` cambia o correo da conta (2.23.0). Se o servidor envía correos, `202 {ticket}`: nada cambia aínda e chega un código de 6 cifras ao enderezo novo (`429` tras 5 nun día). Se non, `200 {user}` (`409` se é doutra conta) |
| POST | `/api/email/confirm` | `{ticket, code}` remata o cambio → `200 {user}`. `403` con `code: "mail_code"` se non é o código e con `code: "ticket"` se pasou máis dunha hora |
| GET | `/api/second-factor` | Estado da verificación en dous pasos (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, e `code` se xa está activada → `200 {secret, ticket}`: unha chave nova para a aplicación. Non cambia nada ata o paso seguinte |
| POST | `/api/second-factor/enable` | `{ticket, code}` actívaa, ou cambia a chave, cun código da aplicación → `200 {user, recovery_codes}`, e pecha as demais sesións |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: dez códigos novos; os anteriores deixan de valer |
| POST | `/api/second-factor/disable` | `{current, code}` quítaa (403 nun servidor público) |
| POST | `/api/second-factor/later` | Deixa de ofrecela ao entrar |
| POST | `/api/reset-request` | `{email}` envía unha ligazón de recuperación (1 h); a unha conta sen confirmar, a ligazón para creala |
| POST | `/api/reset-confirm` | `{token, new}` completa a recuperación |
| POST | `/api/demo` | Crea unha demo propia e temporal (`user.demo: true`) e abre sesión, sen rexistro; bórrase ás 4 h. `503` se hai demasiadas á vez. `{lang}`, opcional (2.18.0), é o idioma dos seus datos |
| DELETE | `/api/account` | `{current, code}`: borra o usuario e todos os seus datos (tamén sen rastro no rexistro interno de eventos). `409` se é a única administradora e hai máis contas (2.22.0) |
| GET | `/api/me` | Usuario actual + `last_export` (última copia manual). `user.remember` (2.17.0) é `false` se se entrou sen «Lémbrame». `user.tour` (2.21.0) é o paso do percorrido «Primeiros pasos»: `0` sen empezar, `-1` rematado ou deixado. `user.admin` (2.22.0) é `true` se a conta é administradora; se non o é, non aparece |
| PUT | `/api/me` | `{name}` cambia o nome da conta (de 1 a 40 caracteres); `{lang}` (2.15.0), o idioma da interface e dos correos: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` ou `ru` (400 con outro); `{tour}` (2.21.0), o paso do percorrido, un enteiro de -1 a 99 |

`code` só fai falta se a conta usa a verificación en dous pasos (2.20.0): é un código da aplicación ou un de recuperación, e vale unha soa vez. Se falta ou non vale, a resposta é `403` con `code: "second_factor"` (`429` tras demasiados fallos); se o que falla é o contrasinal, `403` sen `code`. Nun servidor público, ata que se activa, case todo responde `403` con `code: "second_factor_required"`.

## Sesións {#sesiones}

| Método | Ruta | Descrición |
|---|---|---|
| GET | `/api/sessions` | Sesións propias. `device` (2.18.0) é o seu navegador e o seu sistema, como `Firefox · Windows`, ou `""` se non se sabe |
| POST | `/api/sessions/rotate` | Pecha as outras sesións |

## Administración {#administracion}

Desde a 2.22.0 e só para contas administradoras: ás demais respóndenlles `403` con `code: "admin"`. `current` e `code` son os de quen administra.

| Método | Ruta | Descrición |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Contas da instalación, da máis antiga á máis nova e de 20 en 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` é o `after` da páxina seguinte, ou `null`; `book_max`, a cota (`0` = sen cota). Non saen as demos nin os rexistros sen confirmar. `suspended` (2.23.0) é desde cando está suspendida (`0` = non o está) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): o mesmo, só as que teñen `q` no nome ou no correo |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` dá (`true`) ou quita (`false`) o rol. `409` se é a primeira conta ou a única administradora |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` crea unha ligazón dun só uso para escoller contrasinal → `200 {sent: true}` se se enviou por correo (`502` se falla) ou `200 {link, expires_at}` se o servidor non ten correo |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` quita a esa conta a verificación en dous pasos (`409` se non a usa) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspende a conta (`true`) ou reactívaa (`false`). `409` se é administradora |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) elimina a conta e todos os seus datos. `409` se é administradora |

## Contabilidade {#contabilidad}

| Método | Ruta | Descrición |
|---|---|---|
| GET | `/api/data` | A contabilidade do usuario, con importes decimais e `ETag`. Se os datos gardados están danados, `500` con `code: "data_unreadable"`. Desde a 2.17.0 responde `{data, etag}`, comprimido se o admites, e `304` con `If-None-Match`. Usa o `etag` do corpo: un proxy que comprime cambia a cabeceira |
| PUT | `/api/data` | Garda `{accounts, entries, seq, currency, budgets, recurring}` enteiro ou nada (400 se algo non é válido). Con `If-Match`, 409 se outro dispositivo gardou antes ou, desde a 2.16.1, se borrou os datos. `413` con `code: "quota"` se supera `NEVERRED_USER_MAX_BYTES` e fai medrar o libro |
| DELETE | `/api/data` | `{current, code}`: co teu contrasinal, borra os teus datos contables e o teu historial; queda unha versión “Antes de borrar todo” que podes restaurar (403 se o contrasinal non é correcto) |
| GET | `/api/data/snapshots` | Historial de versións: data, motivo e tamaño |
| POST | `/api/data/snapshots` | `{reason: "import"}` garda unha copia antes de importar; desde a 2.16.1, `{reason: "conflict"}`, antes de resolver un conflito. Con `data` (2.17.0) garda eses datos en vez dos do servidor. Se o corpo non se pode ler ou pasa de 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: restaura esa versión; esixe `If-Match` e garda antes a actual |
| GET | `/api/data/snapshots/<id>/download` | Descarga esa versión en JSON |
| GET | `/api/diagnose` | Diagnóstico dos teus datos, só de lectura |
| POST | `/api/export-log` | Anota unha exportación manual (para o recordatorio de copia) |

Os importes escríbense con díxitos e punto decimal, con como moito dous decimais e ata `9999999999999.99`. Os expoñentes (`1e3`), os separadores de miles e os importes maiores reciben un 400.

Desde a 2.23.0, se o servidor está ocupado con outros libros grandes responde `503` con `Retry-After`: repite a petición pasados eses segundos.

## Mercado {#mercado}

| Método | Ruta | Descrición |
|---|---|---|
| GET | `/api/market/status` | Hai clave propia? + número de tickers + cota diaria restante |
| POST | `/api/market/key` | `{key}` garda a túa clave persoal de Alpha Vantage (só vive no servidor) |
| DELETE | `/api/market/key` | Esquece a túa clave de Alpha Vantage |
| GET | `/api/market/tickers` | Os teus tickers co último peche e tendencia (desde caché, sen gastar cota) |
| POST | `/api/market/tickers` | `{symbol}` engade un ticker (valídao e descarga a súa serie; se Alpha Vantage non responde, 429 “non responde”, sen gastar cota) |
| PUT | `/api/market/order` | `{order}` garda a túa orde personalizada dos tickers (lista dos teus símbolos) |
| DELETE | `/api/market/tickers?symbol=X` | Quita un ticker |
| GET | `/api/market/history?symbol=X` | Serie diaria de peche (~100 sesións; sen axustar, a axustada é premium) + mín/máx/variación + dividendos/splits (`&refresh=1` forza a descarga) |

## Sistema e telemetría {#sistema}

| Método | Ruta | Descrición |
|---|---|---|
| POST | `/api/ping` | `{tab}` latido de lapela para o autoapagado (sen autenticación). Desde a 2.16.1, tamén `hidden` e `closing` (opcionais): `true` se a lapela está oculta ou se está pechando. Responde `quit_when_idle` (2.17.0): con `false` non fan falta máis latidos |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` é `"low"` con menos de 500 MB libres; o servizo público responde entón `503` con `ok: false`. Con `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) di como foi a última copia: `ok`, `failed` ou `pending`. Desde a 2.18.0, `mail` di se pode enviar correos e, na app de escritorio, `updates`, se busca actualizacións ao abrirse. Desde a 2.23.0, na app de escritorio tamén sae `backup`, con `off` se as copias automáticas están apagadas, e `copies: true` se se poden configurar |
| POST | `/api/telemetry` | Rexistra o uso das funcións (403 sen consentimento; 400 cun evento fóra do catálogo ou reservado ao servidor, como `modo_*`, `so_*`, `libro_*` ou `cuenta_activa_dia`; 429 con máis de 2000 eventos por conta e día, desde a 2.17.0) |
| GET | `/api/telemetry-consent` | Estado da opción de telemetría |
| PUT | `/api/telemetry-consent` | `{enabled}` actívaa ou desactívaa. Desactivala borra o gardado no teu servidor, non o xa enviado |
| GET | `/api/telemetry-summary` | Os teus eventos dos últimos 30 días gardados neste servidor → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Estado dos envíos ao receptor: se hai destino, o último correcto, os fallos e o próximo intento |
| POST | `/api/telemetry-forward` | Envía agora o pendente → `200 {configured, pending, sent}` (403 na demo; 429 se se enviou hai menos dun minuto) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): se a app de escritorio busca actualizacións ao abrirse. Vale para toda a instalación. `404` fóra do escritorio. Desde a 2.23.0, só para administradoras (`403` con `code: "admin"`) |
| GET | `/api/backups` | Copias automáticas da app de escritorio (2.23.0), só para administradoras → `200 {enabled, folder, path, last, problem}`: o cartafol escollido (`""` = o dos teus datos), onde se gardan, a data da última (`0` = ningunha) e que falla (`""`, `missing` se non aparece o cartafol ou `failed`). `404` fóra do escritorio ou con `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` garda o axuste e responde o mesmo. Antes fai a copia que toque: se non pode, `400` con `code: "folder"` e non cambia nada |
