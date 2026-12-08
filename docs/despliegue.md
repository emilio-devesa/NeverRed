---
layout: page
title: Despliegue
permalink: /despliegue/
eyebrow: Documentación
description: Docker, VPS con Python, variables de entorno y copias de seguridad.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copiar</button>
    </header>
    <p>La imagen se publica en GHCR con cada release. La base de datos persiste en el volumen <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Servidor propio</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copiar</button>
    </header>
    <p>Arranca el servidor con Python y sírvelo siempre por HTTPS, directamente o detrás de Caddy.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 0.0.0.0 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

La imagen la construye y publica el workflow de Release a cada tag (`ghcr.io/emilio-devesa/neverred:2.8.0`, con también `:2.8` y `:latest`). También puedes usar el `compose.yaml` incluido: `docker compose up -d --build`. La base de datos persiste en el volumen.

## VPS clásico {#vps}

Sirve siempre por **HTTPS**: tras Caddy con TLS automático (ejemplo en `Caddyfile`) o TLS directo con `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## Variables de entorno {#variables}

| Variable | Defecto | Para qué |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Escucha |
| `NEVERRED_DB` | `backend/neverred.db` | Ruta de la BD (`/data/neverred.db` en Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS directo |
| `NEVERRED_SESSION_DAYS` | `30` | Caducidad de sesiones |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Caducidad por inactividad |
| `NEVERRED_TRUST_PROXY` | — | `1` solo si tu proxy (Caddy, nginx) es de confianza: hace el rate-limit por IP real vía `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = métricas de latencia por petición (JSON por consola); `NEVERRED_LOG_FILE` las escribe a fichero. Sin cuerpos y sin `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Clave del servidor para Herramientas → Mercado (cada usuario también puede guardar la suya) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = apaga el servidor al cerrar la última pestaña (modo `.app` macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Segundos sin latidos antes de apagar |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Anti fuerza bruta |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Correos de recuperación |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Enlaces del correo |
| `NEVERRED_VERSION` | (de `backend/config.py`, p. ej. `2.6.8`) | Anula la versión que informa `/api/health`; mejor no tocarla |

## Copias de seguridad {#copias}

```bash
python3 backend/backup.py   # backend/backups/, conserva las 14 últimas
```

Automatízala por cron cada noche (ver cabecera del script). La app también exporta JSON manualmente.
