---
layout: page
title: Deployment
lang: en
ref: /despliegue/
permalink: /en/despliegue/
eyebrow: Documentation
description: Docker, a VPS with Python, environment variables and backups.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copy</button>
    </header>
    <p>The image is published on GHCR with every release. The database persists in the <code>neverred-data</code> volume.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Your own server</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copy</button>
    </header>
    <p>Start the server with Python and publish it over HTTPS only, behind Caddy or with direct TLS.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

The image is built and published by the Release workflow for every tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` and `:latest` move to that image when the Release is published. You can also use the bundled `compose.yaml`: `docker compose up -d --build`. The database persists in the volume.

Since 2.19.0 the image also runs on `arm64` (Raspberry Pi and ARM servers, with a 64-bit system). With `compose.yaml`, the container can only write to `/data` and `/tmp` and uses at most 512 MB of memory (`mem_limit`): if you keep the backups or the key in another folder, mount it as a volume. On a public service, where many large books may be saved at once, raise that limit to 1 GB.

The example only listens on your computer. To reach it from another one, put a proxy with TLS in front: do not expose the port in plain text. Keep the port on `127.0.0.1` behind Caddy too: published to the whole network, it could be reached unencrypted and without going through Caddy (or `ufw`).

## Classic VPS {#vps}

Always serve it over **HTTPS**: behind Caddy with automatic TLS (example in `Caddyfile`) or with direct TLS through `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## The first account {#primera-cuenta}

Since 2.22.0, the first account created is the administrator and cannot lose the role: create it yourself before giving anyone the address. If the oldest account on a server you already had is not yours, start it once with `NEVERRED_ADMIN` and your account’s email; the first one will remain an administrator too. [What it can do]({{ '/en/guia/' | relative_url }}#administrar-cuentas).

## Environment variables {#variables}

| Variable | Default | Purpose |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Listening address |
| `NEVERRED_DB` | `backend/neverred.db` | Database path (`/data/neverred.db` in Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | Direct HTTPS |
| `NEVERRED_SESSION_DAYS` | `30` | Session lifetime |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Expiry after inactivity |
| `NEVERRED_TRUST_PROXY` | — | `1` only if your proxy (Caddy, nginx) is trusted and nobody can reach the server without going through it: rate limiting then uses the real IP, the last value of `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = per-request latency metrics (JSON on the console); `NEVERRED_LOG_FILE` writes them to a file. No bodies and no `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Server key for Tools → Market (each user can also save their own) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = stop the server when the last tab closes (macOS `.app` mode) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Seconds between closing the last tab and stopping the server |
| `NEVERRED_NO_UPDATE` | — | `1` = the desktop app does not check for updates and hides that setting |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Brute-force protection, per IP and per action (signing in, signing up, recovering the password…). An IPv6 /64 network counts as one client |
| `NEVERRED_BACKUP_DIR` | — | Folder where the server makes a daily copy of the database (keeps 14). Best outside the database's volume or disk. Since 2.17.0 it checks each copy before accepting it. In the desktop app it overrides the **Automatic backups** setting (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | The account’s emails: recovery, confirmation and, since 2.23.0, security notices. Without SMTP none are sent. Port 587 (STARTTLS) or, since 2.23.0, 465 (encrypted from the start) |
| `NEVERRED_DEBUG` | — | `1` = without SMTP, prints the recovery link on the console. Local use only |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Links in emails |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = public service: confirm the email before creating the account, accept the terms, mandatory two-step verification (2.20.0) and a quota per book. Requires SMTP and `NEVERRED_APP_URL` to start |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Since 2.23.0, the details of whoever provides the service, for the privacy policy and the terms: name, tax ID, address, contact, provider and country of the hosting and of the email, and days that the visit log and the backups are kept. With `NEVERRED_VERIFY_EMAIL=1`, the server warns at startup about the missing ones |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | New accounts per IP and day with `NEVERRED_VERIFY_EMAIL=1` (`0` = no limit). Raise it if many users share the same IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB with `NEVERRED_VERIFY_EMAIL=1`) | Maximum size of each user's book. A save above it is rejected only if it makes the book grow |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Since 2.17.0, MB the version history of the whole server may take up (`0` = no limit). Above that, the oldest versions of whoever uses the most are removed, never anyone's latest |
| `NEVERRED_INACTIVE_DAYS` | `0` (never) | Days without signing in after which an email warning is sent; the account is deleted 30 days later if nobody signs in. Does not apply to administrators (2.22.0) or suspended accounts (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` next to the database | Key that encrypts the Alpha Vantage keys in the database and, since 2.20.0, those of two-step verification. Keep it outside the backup volume and back it up separately: without it, only a recovery code lets you in |
| `NEVERRED_2FA_OFF` | — | Since 2.20.0, email of the account whose two-step verification is turned off at start-up. Remove the variable afterwards. [When to use it]({{ '/en/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Since 2.22.0, email of the account that becomes an administrator at start-up, if the first one is not yours. Remove the variable afterwards. [The first account](#primera-cuenta) |
| `NEVERRED_VERSION` | (from `backend/config.py`) | Overrides the version reported by `/api/health`; best left alone |

Since 2.15.0 account emails go out in each user's language (Spanish if they have not chosen one).

## Telemetry {#telemetria}

A server started from the source code or with Docker has no telemetry receiver: it sends nothing. The official desktop packages do include one, but they do not contact it until someone in the installation accepts it. More details in the [user guide]({{ '/en/guia/' | relative_url }}#telemetria).

## Backups {#copias}

```bash
python3 backend/backup.py   # backend/backups/, keeps the last 14
```

Automate it with cron every night (see the script's header) or let the server do it with `NEVERRED_BACKUP_DIR`. In Docker, point that folder to a second volume or a host folder: inside the database volume it would be lost along with it. The app can also export JSON by hand.

The app's version history does not replace these backups: it lives in the same database.

Up to 2.22.0, deleted data could remain inside the database and in backups made afterwards (not with Docker). Since 2.23.0 it is overwritten, and the first start cleans up what was left: it needs free disk space for twice the size of the database. Old backups do not change: delete the ones you no longer need.
