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
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Servidor propio</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copiar</button>
    </header>
    <p>Arranca el servidor con Python y publícalo solo por HTTPS, detrás de Caddy o con TLS directo.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

La imagen la construye y publica el workflow de Release a cada tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` y `:latest` pasan a ser esa imagen cuando se publica la Release. También puedes usar el `compose.yaml` incluido: `docker compose up -d --build`. La base de datos persiste en el volumen.

Desde la 2.19.0, la imagen vale también para `arm64` (Raspberry Pi y servidores ARM, con un sistema de 64 bits). Además, con `compose.yaml` el contenedor solo puede escribir en `/data` y en `/tmp` y ocupa como mucho 512 MB de memoria (`mem_limit`): si guardas las copias o la clave en otra carpeta, móntala como volumen. En un servicio público, donde pueden guardarse muchos libros grandes a la vez, sube ese límite a 1 GB.

El ejemplo solo escucha en tu equipo. Para acceder desde otro, pon delante un proxy con TLS: no expongas el puerto en claro. Deja el puerto en `127.0.0.1` también detrás de Caddy: publicado en toda la red se podría entrar sin cifrar y sin pasar por él (ni por `ufw`).

## VPS clásico {#vps}

Sirve siempre por **HTTPS**: tras Caddy con TLS automático (ejemplo en `Caddyfile`) o TLS directo con `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## La primera cuenta {#primera-cuenta}

Desde la 2.22.0, la primera cuenta que se crea es la administradora y no se le puede quitar el rol: créala tú antes de dar la dirección a nadie. Si en un servidor que ya tenías la más antigua no es la tuya, arráncalo una vez con `NEVERRED_ADMIN` y el correo de tu cuenta; la primera también lo seguirá siendo. [Qué puede hacer]({{ '/guia/' | relative_url }}#administrar-cuentas).

## Variables de entorno {#variables}

| Variable | Defecto | Para qué |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Escucha |
| `NEVERRED_DB` | `backend/neverred.db` | Ruta de la BD (`/data/neverred.db` en Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS directo |
| `NEVERRED_SESSION_DAYS` | `30` | Caducidad de sesiones |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Caducidad por inactividad |
| `NEVERRED_TRUST_PROXY` | — | `1` solo si tu proxy (Caddy, nginx) es de confianza y nadie puede llegar al servidor sin pasar por él: hace el rate-limit por la IP real, el último valor de `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = métricas de latencia por petición (JSON por consola); `NEVERRED_LOG_FILE` las escribe a fichero. Sin cuerpos y sin `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Clave del servidor para Herramientas → Mercado (cada usuario también puede guardar la suya) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = apaga el servidor al cerrar la última pestaña (modo `.app` macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Segundos entre cerrarse la última pestaña y apagarse el servidor |
| `NEVERRED_NO_UPDATE` | — | `1` = la app de escritorio no busca actualizaciones y oculta ese ajuste |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Anti fuerza bruta, por IP y por acción (entrar, registrarse, recuperar la contraseña…). Una red IPv6 /64 cuenta como un cliente |
| `NEVERRED_BACKUP_DIR` | — | Carpeta donde el servidor hace una copia de la BD al día (conserva 14). Mejor fuera del volumen o el disco de la BD. Desde la 2.17.0 comprueba cada copia antes de darla por buena. En la app de escritorio manda sobre el ajuste **Copias automáticas** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Correos de la cuenta: recuperación, confirmación y, desde la 2.23.0, avisos de seguridad. Sin SMTP no se envía ninguno. Puerto 587 (STARTTLS) o, desde la 2.23.0, 465 (cifrado desde el principio) |
| `NEVERRED_DEBUG` | — | `1` = sin SMTP, muestra el enlace de recuperación en la consola. Solo para uso local |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Enlaces del correo |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = servicio público: confirmar el correo antes de crear la cuenta, aceptar las condiciones, verificación en dos pasos obligatoria (2.20.0) y cuota por libro. Exige SMTP y `NEVERRED_APP_URL` para arrancar |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Desde la 2.23.0, los datos de quien presta el servicio para la política de privacidad y las condiciones: nombre, NIF, dirección, contacto, proveedor y país del alojamiento y del correo, y días que se guardan el registro de visitas y las copias. Con `NEVERRED_VERIFY_EMAIL=1`, el arranque avisa de los que falten |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Cuentas nuevas por IP y día con `NEVERRED_VERIFY_EMAIL=1` (`0` = sin tope). Súbelo si muchos usuarios salen por la misma IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB con `NEVERRED_VERIFY_EMAIL=1`) | Tamaño máximo del libro de cada usuario. Un guardado que lo supera se rechaza solo si hace crecer el libro |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Desde la 2.17.0, MB que puede ocupar el historial de versiones de todo el servidor (`0` = sin tope). Al superarlos se quitan las versiones más antiguas de quien más ocupa, nunca la última de nadie |
| `NEVERRED_INACTIVE_DAYS` | `0` (nunca) | Días sin entrar tras los que se avisa por correo; la cuenta se borra 30 días después si nadie entra. No se aplica a las administradoras (2.22.0) ni a las suspendidas (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` junto a la BD | Clave que cifra en la BD las claves de Alpha Vantage y, desde la 2.20.0, las de la verificación en dos pasos. Guárdala fuera del volumen de las copias y haz una copia aparte: sin ella solo se entra con un código de recuperación |
| `NEVERRED_2FA_OFF` | — | Desde la 2.20.0, correo de la cuenta a la que se quita la verificación en dos pasos al arrancar. Quita la variable después. [Cuándo usarla]({{ '/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Desde la 2.22.0, correo de la cuenta que se hace administradora al arrancar, si la primera no es la tuya. Quita la variable después. [La primera cuenta](#primera-cuenta) |
| `NEVERRED_VERSION` | (de `backend/config.py`) | Anula la versión que informa `/api/health`; mejor no tocarla |

Desde la 2.15.0 los correos de la cuenta salen en el idioma de cada usuario (en español si no ha elegido ninguno).

## Telemetría {#telemetria}

Un servidor arrancado desde el código o con Docker no tiene receptor de telemetría: no envía nada. Los paquetes de escritorio oficiales sí lo traen, pero no contactan con él hasta que alguien de la instalación lo acepta. Más detalles en la [guía de uso]({{ '/guia/' | relative_url }}#telemetria).

## Copias de seguridad {#copias}

```bash
python3 backend/backup.py   # backend/backups/, conserva las 14 últimas
```

Automatízala por cron cada noche (ver cabecera del script) o deja que la haga el servidor con `NEVERRED_BACKUP_DIR`. En Docker, apunta esa carpeta a un segundo volumen o a una carpeta del host: dentro del volumen de la BD se perdería con ella. La app también exporta JSON manualmente.

El historial de versiones de la app no sustituye a estas copias: vive en la misma base de datos.

Hasta la 2.22.0, lo que se borraba podía seguir dentro de la base de datos y de las copias hechas después (con Docker, no). Desde la 2.23.0 se sobrescribe, y el primer arranque limpia lo anterior: necesita libre en el disco el doble de lo que ocupa la base de datos. Las copias antiguas no cambian: borra las que ya no necesites.
