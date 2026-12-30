---
layout: page
title: Distribuzione
lang: it
ref: /despliegue/
permalink: /it/despliegue/
eyebrow: Documentazione
description: Docker, VPS con Python, variabili d’ambiente e backup.
---

<div class="quick-grid">
  <article class="code-card">
    <header>
      <h3>Docker</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-docker">Copia</button>
    </header>
    <p>L’immagine viene pubblicata su GHCR con ogni release. Il database resta nel volume <code>neverred-data</code>.</p>
    <pre id="snippet-docker"><code>docker run -d --name neverred -p 127.0.0.1:8000:8000 \
  -v neverred-data:/data --restart unless-stopped \
  ghcr.io/emilio-devesa/neverred:latest</code></pre>
  </article>

  <article class="code-card">
    <header>
      <h3>Server proprio</h3>
      <button class="copy-button" type="button" data-copy-target="snippet-vps">Copia</button>
    </header>
    <p>Avvia il server con Python e pubblicalo solo tramite HTTPS, dietro Caddy o con TLS diretto.</p>
    <pre id="snippet-vps"><code>python3 backend/server.py --host 127.0.0.1 --port 8000</code></pre>
  </article>
</div>

## Docker {#docker}

L’immagine la costruisce e la pubblica il workflow di Release a ogni tag (`ghcr.io/emilio-devesa/neverred:2.23.0`). `:2.23` e `:latest` passano a questa immagine quando la Release viene pubblicata. Puoi anche usare il `compose.yaml` incluso: `docker compose up -d --build`. Il database resta nel volume.

Dalla 2.19.0 l’immagine funziona anche su `arm64` (Raspberry Pi e server ARM, con un sistema a 64 bit). Inoltre, con `compose.yaml` il container può scrivere solo in `/data` e in `/tmp` e occupa al massimo 512 MB di memoria (`mem_limit`): se tieni le copie o la chiave in un’altra cartella, montala come volume. In un servizio pubblico, dove si possono salvare molti libri grandi insieme, porta quel limite a 1 GB.

L’esempio ascolta solo sul tuo computer. Per accedere da un altro, metti davanti un proxy con TLS: non esporre la porta in chiaro. Lascia la porta su `127.0.0.1` anche dietro Caddy: pubblicata su tutta la rete, si potrebbe entrare senza cifratura e senza passare da lui (né da `ufw`).

## VPS classico {#vps}

Servi sempre in **HTTPS**: dietro Caddy con TLS automatico (esempio in `Caddyfile`) o con TLS diretto tramite `NEVERRED_TLS_CERT`/`NEVERRED_TLS_KEY`.

## Il primo account {#primera-cuenta}

Dalla 2.22.0, il primo account creato è l’amministratore e non gli si può togliere il ruolo: crealo tu prima di dare l’indirizzo a qualcuno. Se in un server che avevi già il più vecchio non è il tuo, avvialo una volta con `NEVERRED_ADMIN` e l’email del tuo account; anche il primo continuerà a esserlo. [Che cosa può fare]({{ '/it/guia/' | relative_url }}#administrar-cuentas).

## Variabili d’ambiente {#variables}

| Variabile | Predefinito | A cosa serve |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `8000` | Ascolto |
| `NEVERRED_DB` | `backend/neverred.db` | Percorso del database (`/data/neverred.db` in Docker) |
| `NEVERRED_TLS_CERT`, `NEVERRED_TLS_KEY` | — | HTTPS diretto |
| `NEVERRED_SESSION_DAYS` | `30` | Durata delle sessioni |
| `NEVERRED_SESSION_IDLE_DAYS` | `7` | Scadenza per inattività |
| `NEVERRED_TRUST_PROXY` | — | `1` solo se il tuo proxy (Caddy, nginx) è affidabile e nessuno può raggiungere il server senza passare da lui: allora il limite si applica sull’IP reale, l’ultimo valore di `X-Forwarded-For` |
| `NEVERRED_METRICS` | — | `1` = metriche di latenza per richiesta (JSON in console); `NEVERRED_LOG_FILE` le scrive in un file. Senza corpi e senza `/api/ping` |
| `NEVERRED_ALPHA_VANTAGE_KEY` | — | Chiave del server per Strumenti → Mercato (ogni utente può anche salvare la propria) |
| `NEVERRED_QUIT_WHEN_IDLE` | — | `1` = ferma il server quando si chiude l’ultima scheda (modalità `.app` di macOS) |
| `NEVERRED_IDLE_TIMEOUT` | `20` | Secondi tra la chiusura dell’ultima scheda e l’arresto del server |
| `NEVERRED_NO_UPDATE` | — | `1` = l’app desktop non cerca aggiornamenti e nasconde questa opzione |
| `NEVERRED_RATE_MAX`, `NEVERRED_RATE_WINDOW` | `10`, `600` | Protezione dalla forza bruta, per IP e per azione (accedere, registrarsi, recuperare la password…). Una rete IPv6 /64 conta come un solo client |
| `NEVERRED_BACKUP_DIR` | — | Cartella in cui il server fa una copia giornaliera del database (ne tiene 14). Meglio fuori dal volume o dal disco del database. Dalla 2.17.0 controlla ogni copia prima di considerarla valida. Nell’app desktop prevale sull’impostazione **Backup automatici** (2.23.0) |
| `NEVERRED_SMTP_HOST/PORT/USER/PASS/FROM` | — | Email dell’account: recupero, conferma e, dalla 2.23.0, avvisi di sicurezza. Senza SMTP non se ne invia nessuna. Porta 587 (STARTTLS) o, dalla 2.23.0, 465 (cifrata fin dall’inizio) |
| `NEVERRED_DEBUG` | — | `1` = senza SMTP, mostra il link di recupero in console. Solo per uso locale |
| `NEVERRED_APP_URL` | `http://127.0.0.1:8000` | Link nelle email |
| `NEVERRED_VERIFY_EMAIL` | `0` | `1` = servizio pubblico: confermare l’email prima di creare l’account, accettare le condizioni, verifica in due passaggi obbligatoria (2.20.0) e quota per libro. Richiede SMTP e `NEVERRED_APP_URL` per avviarsi |
| `NEVERRED_LEGAL_NAME`, `NEVERRED_LEGAL_ID`, `NEVERRED_LEGAL_ADDRESS`, `NEVERRED_LEGAL_CONTACT`, `NEVERRED_LEGAL_HOSTING`, `NEVERRED_LEGAL_MAIL`, `NEVERRED_LEGAL_IP_DAYS`, `NEVERRED_LEGAL_BACKUP_DAYS` | — | Dalla 2.23.0, i dati di chi presta il servizio per l’informativa sulla privacy e le condizioni: nome, codice fiscale, indirizzo, contatto, fornitore e paese dell’hosting e dell’email, e giorni di conservazione del registro delle visite e dei backup. Con `NEVERRED_VERIFY_EMAIL=1`, l’avvio segnala quelli che mancano |
| `NEVERRED_REGISTER_PER_IP_DAY` | `5` | Nuovi account per IP e giorno con `NEVERRED_VERIFY_EMAIL=1` (`0` = senza limite). Aumentalo se molti utenti condividono lo stesso IP |
| `NEVERRED_USER_MAX_BYTES` | `0` (5 MB con `NEVERRED_VERIFY_EMAIL=1`) | Dimensione massima del libro di ogni utente. Un salvataggio che la supera viene rifiutato solo se fa crescere il libro |
| `NEVERRED_SNAPSHOT_TOTAL_MB` | `1024` | Dalla 2.17.0, MB che può occupare la cronologia delle versioni di tutto il server (`0` = senza limite). Oltre, si tolgono le versioni più vecchie di chi occupa di più, mai l’ultima di qualcuno |
| `NEVERRED_INACTIVE_DAYS` | `0` (mai) | Giorni senza accesso dopo i quali si avvisa per email; l’account viene eliminato 30 giorni dopo se nessuno accede. Non vale per gli amministratori (2.22.0) né per quelli sospesi (2.23.0) |
| `NEVERRED_SECRET_KEY`, `NEVERRED_SECRET_KEY_FILE` | `secret.key` accanto al database | Chiave che cifra nel database le chiavi di Alpha Vantage e, dalla 2.20.0, quelle della verifica in due passaggi. Tienila fuori dal volume dei backup e fanne una copia a parte: senza, si entra solo con un codice di recupero |
| `NEVERRED_2FA_OFF` | — | Dalla 2.20.0, e-mail dell’account a cui si toglie la verifica in due passaggi all’avvio. Poi togli la variabile. [Quando usarla]({{ '/it/guia/' | relative_url }}#sin-movil) |
| `NEVERRED_ADMIN` | — | Dalla 2.22.0, email dell’account che diventa amministratore all’avvio, se il primo non è il tuo. Poi togli la variabile. [Il primo account](#primera-cuenta) |
| `NEVERRED_VERSION` | (da `backend/config.py`) | Sostituisce la versione indicata da `/api/health`; meglio non toccarla |

Dalla 2.15.0 le email dell’account partono nella lingua di ogni utente (in spagnolo se non ne ha scelta una).

## Telemetria {#telemetria}

Un server avviato dal codice sorgente o con Docker non ha ricevitore di telemetria: non invia nulla. I pacchetti desktop ufficiali ne includono uno, ma non lo contattano finché qualcuno dell’installazione non lo accetta. Più dettagli nella [guida all’uso]({{ '/it/guia/' | relative_url }}#telemetria).

## Backup {#copias}

```bash
python3 backend/backup.py   # backend/backups/, tiene le ultime 14
```

Automatizzalo con cron ogni notte (vedi l’intestazione dello script) o lascia che lo faccia il server con `NEVERRED_BACKUP_DIR`. In Docker, fai puntare quella cartella a un secondo volume o a una cartella dell’host: dentro il volume del database andrebbe persa insieme a lui. L’app esporta anche JSON a mano.

La cronologia delle versioni dell’app non sostituisce questi backup: vive nello stesso database.

Fino alla 2.22.0, ciò che si eliminava poteva restare nel database e nei backup fatti dopo (con Docker no). Dalla 2.23.0 viene sovrascritto, e il primo avvio ripulisce quanto restava: serve su disco uno spazio libero pari al doppio di quello occupato dal database. I vecchi backup non cambiano: elimina quelli che non ti servono più.
