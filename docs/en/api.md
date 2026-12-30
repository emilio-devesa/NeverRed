---
layout: page
title: API
lang: en
ref: /api/
permalink: /en/api/
eyebrow: Documentation
description: HTTP endpoints, session authentication, market data, telemetry and response codes.
---

Session in an `HttpOnly` cookie; scripts can also use `Authorization: Bearer`. CORS restricted to the same origin. Since 2.17.0, over HTTPS the cookie is called `__Host-nr_session`, and the desktop app answers `421` if the `Host` is not `127.0.0.1`, `localhost` or `::1`. Since 2.18.0, the app sends `X-NeverRed-User` with the `id` of the account whose data it holds: if the session belongs to another one, the answer is `401`. It is optional.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Authentication and account</h3>
    <p>Sign-up, sign-in, password recovery, demo and account deletion.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sessions</h3>
    <p>Listing your own sessions and rotating them to sign out the others.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Administration</h3>
    <p>The installation’s accounts: list, role, password and two-step verification.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Bookkeeping</h3>
    <p>Reading and saving accounts, entries, budgets and recurring entries.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Market</h3>
    <p>Alpha Vantage key, tickers, custom order and history.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>System and telemetry</h3>
    <p>Service health, tab heartbeat and telemetry consent.</p>
    <span aria-hidden="true">See endpoints →</span>
  </a>
</div>

## Authentication and account {#autenticacion}

| Method | Path | Description |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (and, since 2.15.0, an optional `lang`) → `201 {token, user}` (409 if it exists). With `NEVERRED_VERIFY_EMAIL=1` only `{email, lang}` count and the answer is always `202 {pending: true}`, with no session: the link arrives by email |
| POST | `/api/verify` | `{token}` from the confirmation link → `200 {pending: true, email}`, without changing anything. With `{token, name, password, terms}` (and an optional `lang`) it creates the account with that data → `200 {token, user}` and opens a session. `terms` is the version from `/api/health`. 400 with `code: "link"` if the link is not valid and with `code: "terms"` if the terms are missing |
| POST | `/api/terms` | `{version}` accepts the current terms; they are requested when `user.terms_required` carries their version (409 if it is no longer current) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 on failure, 429 when rate limited; 403 with `code: "unverified"` for an unconfirmed account from before 2.16.0, and the link is sent again). With two-step verification (2.20.0), `401` with `code: "second_factor"` and a 5-minute `ticket`: the code is still missing. Since 2.23.0, `403` with `code: "suspended"` if the account is suspended. If the server sends emails, signing in sets the `nr_device` cookie: a program that does not keep it counts as a new browser every time, and the account gets a notice (5 a day at most) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` is the one from the app or a recovery code; with the latter, `recovery_left` says how many remain. `403` with `code: "ticket"` if the ticket has expired |
| POST | `/api/logout` | Ends the current session |
| POST | `/api/password` | `{current, new, code}` changes the password and ends the other sessions; since 2.23.0 it also cancels pending recovery links |
| POST | `/api/email` | `{current, code, email}` changes the account’s email (2.23.0). If the server sends emails, `202 {ticket}`: nothing changes yet and a 6-digit code goes to the new address (`429` after 5 in one day). If not, `200 {user}` (`409` if it belongs to another account) |
| POST | `/api/email/confirm` | `{ticket, code}` completes the change → `200 {user}`. `403` with `code: "mail_code"` if the code is wrong and with `code: "ticket"` after more than one hour |
| GET | `/api/second-factor` | Two-step verification status (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, plus `code` if it is already on → `200 {secret, ticket}`: a new key for the app. Nothing changes until the next step |
| POST | `/api/second-factor/enable` | `{ticket, code}` turns it on, or replaces the key, with a code from the app → `200 {user, recovery_codes}`, and ends the other sessions |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: ten new codes; the previous ones stop working |
| POST | `/api/second-factor/disable` | `{current, code}` turns it off (403 on a public server) |
| POST | `/api/second-factor/later` | Stops offering it when signing in |
| POST | `/api/reset-request` | `{email}` sends a recovery link (1 h); for an unconfirmed account, the link to create it |
| POST | `/api/reset-confirm` | `{token, new}` completes the recovery |
| POST | `/api/demo` | Creates your own temporary demo (`user.demo: true`) and opens a session, without signing up; it is deleted after 4 h. `503` if there are too many at once. `{lang}`, optional (2.18.0), is the language of its data |
| DELETE | `/api/account` | `{current, code}`: deletes the user and all their data (also without a trace in the internal event log). `409` if it is the only administrator and there are other accounts (2.22.0) |
| GET | `/api/me` | Current user + `last_export` (last manual backup). `user.remember` (2.17.0) is `false` if you signed in without “Remember me”. `user.tour` (2.21.0) is the step of the “Getting started” tour: `0` not started, `-1` finished or left. `user.admin` (2.22.0) is `true` if the account is an administrator; otherwise it is not present |
| PUT | `/api/me` | `{name}` changes the account name (1 to 40 characters); `{lang}` (2.15.0), the language of the interface and emails: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` or `ru` (400 with any other); `{tour}` (2.21.0), the step of the tour, an integer from -1 to 99 |

`code` is only needed if the account uses two-step verification (2.20.0): it is a code from the app or a recovery code, and it works once. If it is missing or wrong, the response is `403` with `code: "second_factor"` (`429` after too many failures); if the password is wrong, `403` without `code`. On a public server, until it is turned on, almost everything responds `403` with `code: "second_factor_required"`.

## Sessions {#sesiones}

| Method | Path | Description |
|---|---|---|
| GET | `/api/sessions` | Your own sessions. `device` (2.18.0) is their browser and system, such as `Firefox · Windows`, or `""` if unknown |
| POST | `/api/sessions/rotate` | Ends the other sessions |

## Administration {#administracion}

Since 2.22.0 and only for administrator accounts: any other gets `403` with `code: "admin"`. `current` and `code` are the administrator’s own.

| Method | Path | Description |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | The installation’s accounts, from oldest to newest, 20 at a time → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` is the `after` of the next page, or `null`; `book_max`, the quota (`0` = no quota). Demos and unconfirmed sign-ups are not listed. `suspended` (2.23.0) is when it was suspended (`0` = it is not) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): the same, only those with `q` in the name or email |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` gives (`true`) or removes (`false`) the role. `409` if it is the first account or the only administrator |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` creates a one-time link to choose a password → `200 {sent: true}` if it was sent by email (`502` if that fails) or `200 {link, expires_at}` if the server has no email |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` turns off two-step verification for that account (`409` if it does not use it) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) suspends the account (`true`) or reactivates it (`false`). `409` if it is an administrator |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) deletes the account and all its data. `409` if it is an administrator |

## Bookkeeping {#contabilidad}

| Method | Path | Description |
|---|---|---|
| GET | `/api/data` | The user's books, with decimal amounts and an `ETag`. If the stored data is damaged, `500` with `code: "data_unreadable"`. Since 2.17.0 it answers `{data, etag}`, compressed if you accept it, and `304` with `If-None-Match`. Use the `etag` from the body: a compressing proxy changes the header |
| PUT | `/api/data` | Saves `{accounts, entries, seq, currency, budgets, recurring}` in full or not at all (400 if anything is invalid). With `If-Match`, 409 if another device saved first or, since 2.16.1, deleted the data. `413` with `code: "quota"` if it exceeds `NEVERRED_USER_MAX_BYTES` and makes the book grow |
| DELETE | `/api/data` | `{current, code}`: with your password, deletes your bookkeeping data and your history; a "Before deleting everything" version remains that you can restore (403 if the password is wrong) |
| GET | `/api/data/snapshots` | Version history: date, reason and size |
| POST | `/api/data/snapshots` | `{reason: "import"}` saves a copy before importing; since 2.16.1, `{reason: "conflict"}`, before resolving a conflict. With `data` (2.17.0) it saves that data instead of the server's. If the body cannot be read or is over 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: restores that version; requires `If-Match` and saves the current one first |
| GET | `/api/data/snapshots/<id>/download` | Downloads that version as JSON |
| GET | `/api/diagnose` | Diagnosis of your data, read-only |
| POST | `/api/export-log` | Records a manual export (for the backup reminder) |

Amounts are written with digits and a decimal point, with at most two decimals and up to `9999999999999.99`. Exponents (`1e3`), thousands separators and larger amounts get a 400.

Since 2.23.0, if the server is busy with other large books it answers `503` with `Retry-After`: repeat the request after that many seconds.

## Market {#mercado}

| Method | Path | Description |
|---|---|---|
| GET | `/api/market/status` | Is there a personal key? + number of tickers + remaining daily quota |
| POST | `/api/market/key` | `{key}` saves your personal Alpha Vantage key (it only lives on the server) |
| DELETE | `/api/market/key` | Forgets your Alpha Vantage key |
| GET | `/api/market/tickers` | Your tickers with last close and trend (from cache, without spending quota) |
| POST | `/api/market/tickers` | `{symbol}` adds a ticker (validates it and downloads its series; if Alpha Vantage does not respond, 429 "not responding", without spending quota) |
| PUT | `/api/market/order` | `{order}` saves your custom ticker order (a list of your symbols) |
| DELETE | `/api/market/tickers?symbol=X` | Removes a ticker |
| GET | `/api/market/history?symbol=X` | Daily closing series (~100 sessions; unadjusted, the adjusted one is premium) + min/max/change + dividends/splits (`&refresh=1` forces a download) |

## System and telemetry {#sistema}

| Method | Path | Description |
|---|---|---|
| POST | `/api/ping` | `{tab}` tab heartbeat for auto-shutdown (no auth). Since 2.16.1, also `hidden` and `closing` (optional): `true` if the tab is hidden or closing. It answers `quit_when_idle` (2.17.0): if `false`, no more heartbeats are needed |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` is `"low"` with less than 500 MB free; the public service then answers `503` with `ok: false`. With `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) tells how the last copy went: `ok`, `failed` or `pending`. Since 2.18.0, `mail` tells whether it can send emails and, in the desktop app, `updates` whether it checks for updates when opening. Since 2.23.0 the desktop app also shows `backup`, with `off` if automatic backups are turned off, and `copies: true` if they can be configured |
| POST | `/api/telemetry` | Records feature usage (403 without consent; 400 with an event outside the catalog or reserved for the server, such as `modo_*`, `so_*`, `libro_*` or `cuenta_activa_dia`; 429 above 2000 events per account and day, since 2.17.0) |
| GET | `/api/telemetry-consent` | State of the telemetry option |
| PUT | `/api/telemetry-consent` | `{enabled}` turns it on or off. Turning it off deletes what is stored on your server, not what has already been sent |
| GET | `/api/telemetry-summary` | Your events of the last 30 days stored on this server → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | State of the deliveries to the receiver: whether there is a destination, the last successful one, the failures and the next attempt |
| POST | `/api/telemetry-forward` | Sends what is pending now → `200 {configured, pending, sent}` (403 in the demo; 429 if something was sent less than a minute ago) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): whether the desktop app checks for updates when opening. It applies to the whole installation. `404` outside the desktop app. Since 2.23.0, administrators only (`403` with `code: "admin"`) |
| GET | `/api/backups` | Automatic backups of the desktop app (2.23.0), administrators only → `200 {enabled, folder, path, last, problem}`: the chosen folder (`""` = the one with your data), where they are saved, the date of the last one (`0` = none) and what is wrong (`""`, `missing` if the folder is not there or `failed`). `404` outside the desktop app or with `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` saves the setting and answers the same. It makes the backup that is due first: if it cannot, `400` with `code: "folder"` and nothing changes |
