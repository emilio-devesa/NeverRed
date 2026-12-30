---
layout: page
title: Despregamento
lang: gl
ref: /despliegue/
permalink: /gl/despliegue/
eyebrow: Documentación
description: Docker, VPS con Python, variables de contorno e copias de seguridade.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copiar</button>
    </header>
    <p>A imaxe publícase en GHCR con cada release. A base de datos persiste no volume <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Servidor propio</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copiar</button>
    </header>
    <p>Arrinca o servidor con Python e publícao só por HTTPS, detrás de Caddy ou con TLS directo.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

A imaxe constrúea e publícaa o workflow de Release en cada tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` e `:latest` pasan a ser esa imaxe cando se publica a Release. Tamén podes usar o `compose.yaml` incluído: `docker compose up -d --build`. A base de datos persiste no volume.

Desde a 2.19.0, a imaxe vale tamén para `arm64` (Raspberry Pi e servidores ARM, cun sistema de 64 bits). Ademais, con `compose.yaml` o contedor só pode escribir en `/data` e en `/tmp` e ocupa como moito 512 MB de memoria (`mem_limit`): se gardas as copias ou a clave noutro cartafol, móntao como volume. Nun servizo público, onde se poden gardar moitos libros grandes á vez, sube ese límite a 1 GB.

O exemplo só escoita no teu equipo. Para acceder desde outro, pon diante un proxy con TLS: non expoñas o porto en claro. Deixa o porto en `127.0.0.1` tamén detrás de Caddy: publicado en toda a rede poderíase entrar sen cifrar e sen pasar por el (nin por `ufw`).

## VPS clásico {#vps}

Serve sempre por **HTTPS**: detrás de Caddy con TLS automático (exemplo en `Caddyfile`) ou con TLS directo mediante `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## A primeira conta {#primera-cuenta}

Desde a 2.22.0, a primeira conta que se crea é a administradora e non se lle pode quitar o rol: créaa ti antes de dar o enderezo a ninguén. Se nun servidor que xa tiñas a máis antiga non é a túa, arríncao unha vez con `NEVERRED_ADMIN` e o correo da túa conta; a primeira tamén o seguirá sendo. [Que pode facer]({{ '/gl/guia/' | relative_url }}#administrar-cuentas).

## Variables de contorno {#variables}

| Variable | Por defecto | Para que |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Escoita |
| `NEVERRED_DB` | `backend/neverred.db` | Ruta da BD (`/data/neverred.db` en Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS directo |
| `NEVERRED_SESSION_DAYS` | `30` | Vixencia das sesións |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Caducidade por inactividade |
| `NEVERRED_TRUST_PROXY` | — | `1` só se o teu proxy (Caddy, nginx) é de confianza e ninguén pode chegar ao servidor sen pasar por el: entón o límite faise sobre a IP real, o último valor de `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = métricas de latencia por petición (JSON na consola); `NEVERRED_LOG_FILE` escríbeas nun ficheiro. Sen corpos e sen `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Clave do servidor para Ferramentas → Mercado (cada usuario tamén pode gardar a súa) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = detén o servidor ao pechar a última lapela (modo `.app` de macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Segundos entre pecharse a última lapela e deterse o servidor |
| `NEVERRED_NO_UPDATE` | — | `1` = a app de escritorio non busca actualizacións e oculta ese axuste |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Protección contra forza bruta, por IP e por acción (entrar, rexistrarse, recuperar o contrasinal…). Unha rede IPv6 /64 conta como un só cliente |
| `NEVERRED_BACKUP_DIR` | — | Cartafol onde o servidor fai unha copia diaria da BD (garda 14). Mellor fóra do volume ou do disco da BD. Desde a 2.17.0 comproba cada copia antes de dala por boa. Na app de escritorio manda sobre o axuste **Copias automáticas** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Correos da conta: recuperación, confirmación e, desde a 2.23.0, avisos de seguridade. Sen SMTP non se envía ningún. Porto 587 (STARTTLS) ou, desde a 2.23.0, 465 (cifrado desde o principio) |
| `NEVERRED_DEBUG` | — | `1` = sen SMTP, amosa a ligazón de recuperación na consola. Só para uso local |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Ligazóns nos correos |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = servizo público: confirmar o correo antes de crear a conta, aceptar as condicións, verificación en dous pasos obrigatoria (2.20.0) e cota por libro. Esixe SMTP e `NEVERRED_APP_URL` para arrincar |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Desde a 2.23.0, os datos de quen presta o servizo para a política de privacidade e as condicións: nome, NIF, enderezo, contacto, provedor e país do aloxamento e do correo, e días que se gardan o rexistro de visitas e as copias. Con `NEVERRED_VERIFY_EMAIL=1`, o arranque avisa dos que falten |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Contas novas por IP e día con `NEVERRED_VERIFY_EMAIL=1` (`0` = sen tope). Súbeo se moitos usuarios saen pola mesma IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB con `NEVERRED_VERIFY_EMAIL=1`) | Tamaño máximo do libro de cada usuario. Un gardado que o supere só se rexeita se fai medrar o libro |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Desde a 2.17.0, MB que pode ocupar o historial de versións de todo o servidor (`0` = sen tope). Ao superalos quítanse as versións máis antigas de quen máis ocupa, nunca a última de ninguén |
| `NEVERRED_INACTIVE_DAYS` | `0` (nunca) | Días sen entrar tras os que se avisa por correo; a conta bórrase 30 días despois se ninguén entra. Non se aplica ás administradoras (2.22.0) nin ás suspendidas (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` xunto á BD | Chave que cifra na BD as claves de Alpha Vantage e, desde a 2.20.0, as da verificación en dous pasos. Gárdaa fóra do volume das copias e fai unha copia á parte: sen ela só se entra cun código de recuperación |
| `NEVERRED_2FA_OFF` | — | Desde a 2.20.0, correo da conta á que se quita a verificación en dous pasos ao arrincar. Quita a variable despois. [Cando usala]({{ '/gl/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Desde a 2.22.0, correo da conta que se fai administradora ao arrincar, se a primeira non é a túa. Quita a variable despois. [A primeira conta](#primera-cuenta) |
| `NEVERRED_VERSION` | (de `backend/config.py`) | Anula a versión que informa `/api/health`; mellor non tocala |

Desde a 2.15.0 os correos da conta saen no idioma de cada usuario (en español se non escolleu ningún).

## Telemetría {#telemetria}

Un servidor arrincado desde o código ou con Docker non ten receptor de telemetría: non envía nada. Os paquetes oficiais de escritorio traen un, pero non o contactan ata que alguén da instalación o acepta. Máis detalles na [guía de uso]({{ '/gl/guia/' | relative_url }}#telemetria).

## Copias de seguridade {#copias}

```bash
python3 backend/backup.py   # backend/backups/, garda as últimas 14
```

Automatízao con cron cada noite (ver a cabeceira do script) ou deixa que o faga o servidor con `NEVERRED_BACKUP_DIR`. En Docker, apunta ese cartafol a un segundo volume ou a un cartafol do anfitrión: dentro do volume da BD perderíase con ela. A app tamén exporta JSON a man.

O historial de versións da app non substitúe estas copias: vive na mesma base de datos.

Ata a 2.22.0, o que se borraba podía seguir dentro da base de datos e das copias feitas despois (con Docker, non). Desde a 2.23.0 sobrescríbese, e o primeiro arranque limpa o anterior: precisa libre no disco o dobre do que ocupa a base de datos. As copias antigas non cambian: borra as que xa non precises.
