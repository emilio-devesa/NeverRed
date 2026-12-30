---
layout: page
title: API
lang: it
ref: /api/
permalink: /it/api/
eyebrow: Documentazione
description: Endpoint HTTP, autenticazione con sessione, mercato, telemetria e codici di risposta.
---

Sessione in un cookie `HttpOnly`; per gli script si accetta anche `Authorization: Bearer`. CORS limitato alla stessa origine. Dalla 2.17.0, con HTTPS il cookie si chiama `__Host-nr_session`, e l’app desktop risponde `421` se l’`Host` non è `127.0.0.1`, `localhost` o `::1`. Dalla 2.18.0, l’app invia `X-NeverRed-User` con l’`id` dell’account di cui ha i dati: se la sessione è di un altro, la risposta è `401`. È facoltativo.

<div class="doc-grid">
  <a class="doc-card" href="#autenticacion">
    <h3>Autenticazione e account</h3>
    <p>Registrazione, accesso, recupero della password, demo ed eliminazione dell’account.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
  <a class="doc-card" href="#sesiones">
    <h3>Sessioni</h3>
    <p>Consultare le proprie sessioni e ruotarle per chiudere le altre.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
  <a class="doc-card" href="#administracion">
    <h3>Amministrazione</h3>
    <p>Account dell’installazione: elenco, ruolo, password e verifica in due passaggi.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
  <a class="doc-card" href="#contabilidad">
    <h3>Contabilità</h3>
    <p>Lettura e salvataggio di conti, scritture, budget e ricorrenti.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
  <a class="doc-card" href="#mercado">
    <h3>Mercato</h3>
    <p>Chiave di Alpha Vantage, ticker, ordine personalizzato e storico.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
  <a class="doc-card" href="#sistema">
    <h3>Sistema e telemetria</h3>
    <p>Stato del servizio, segnale della scheda e consenso alla telemetria.</p>
    <span aria-hidden="true">Vedi gli endpoint →</span>
  </a>
</div>

## Autenticazione e account {#autenticacion}

| Metodo | Percorso | Descrizione |
|---|---|---|
| POST | `/api/register` | `{name, email, password}` (e, dalla 2.15.0, `lang` facoltativo) → `201 {token, user}` (409 se esiste). Con `NEVERRED_VERIFY_EMAIL=1` contano solo `{email, lang}` e la risposta è sempre `202 {pending: true}`, senza sessione: il link arriva per email |
| POST | `/api/verify` | `{token}` del link di conferma → `200 {pending: true, email}`, senza cambiare nulla. Con `{token, name, password, terms}` (e `lang` facoltativo) crea l’account con quei dati → `200 {token, user}` e apre una sessione. `terms` è la versione di `/api/health`. 400 con `code: "link"` se il link non è valido e con `code: "terms"` se mancano le condizioni |
| POST | `/api/terms` | `{version}` accetta le condizioni in vigore; vengono richieste quando `user.terms_required` porta la loro versione (409 se non è più in vigore) |
| POST | `/api/login` | `{email, password}` → `200 {token, user}` (401 se fallisce, 429 con il limite; 403 con `code: "unverified"` per un account non confermato precedente alla 2.16.0, e il link viene reinviato). Con la verifica in due passaggi (2.20.0), `401` con `code: "second_factor"` e un `ticket` di 5 minuti: manca il codice. Dalla 2.23.0, `403` con `code: "suspended"` se l’account è sospeso. Se il server invia email, l’accesso imposta il cookie `nr_device`: un programma che non lo conserva è ogni volta un browser nuovo, e all’account arriva un avviso (al massimo 5 al giorno) |
| POST | `/api/login/code` | `{ticket, code}` (2.20.0) → `200 {token, user}`. `code` è quello dell’app o uno di recupero; con quest’ultimo, `recovery_left` dice quanti ne restano. `403` con `code: "ticket"` se l’autorizzazione è scaduta |
| POST | `/api/logout` | Chiude la sessione corrente |
| POST | `/api/password` | `{current, new, code}` cambia la password e chiude le altre sessioni; dalla 2.23.0 annulla anche i link di recupero in sospeso |
| POST | `/api/email` | `{current, code, email}` cambia l’email dell’account (2.23.0). Se il server invia email, `202 {ticket}`: ancora non cambia nulla e arriva un codice di 6 cifre al nuovo indirizzo (`429` dopo 5 in un giorno). Altrimenti `200 {user}` (`409` se è di un altro account) |
| POST | `/api/email/confirm` | `{ticket, code}` completa la modifica → `200 {user}`. `403` con `code: "mail_code"` se non è il codice e con `code: "ticket"` se è passata più di un’ora |
| GET | `/api/second-factor` | Stato della verifica in due passaggi (2.20.0) → `200 {on, required, recovery_left}` |
| POST | `/api/second-factor/setup` | `{current}`, e `code` se è già attiva → `200 {secret, ticket}`: una nuova chiave per l’app. Non cambia nulla fino al passaggio seguente |
| POST | `/api/second-factor/enable` | `{ticket, code}` la attiva, o cambia la chiave, con un codice dell’app → `200 {user, recovery_codes}`, e chiude le altre sessioni |
| POST | `/api/second-factor/recovery` | `{current, code}` → `200 {recovery_codes}`: dieci codici nuovi; i precedenti non valgono più |
| POST | `/api/second-factor/disable` | `{current, code}` la toglie (403 su un server pubblico) |
| POST | `/api/second-factor/later` | Smette di proporla all’accesso |
| POST | `/api/reset-request` | `{email}` invia un link di recupero (1 h); a un account non confermato, il link per crearlo |
| POST | `/api/reset-confirm` | `{token, new}` completa il recupero |
| POST | `/api/demo` | Crea una demo propria e temporanea (`user.demo: true`) e apre una sessione, senza registrazione; viene cancellata dopo 4 h. `503` se ce ne sono troppe contemporaneamente. `{lang}`, facoltativo (2.18.0), è la lingua dei suoi dati |
| DELETE | `/api/account` | `{current, code}`: elimina l’utente e tutti i suoi dati (anche senza traccia nel registro interno degli eventi). `409` se è l’unico amministratore e ci sono altri account (2.22.0) |
| GET | `/api/me` | Utente corrente + `last_export` (ultimo backup manuale). `user.remember` (2.17.0) vale `false` se si è entrati senza «Ricordami». `user.tour` (2.21.0) è il passo del tour «Primi passi»: `0` non iniziato, `-1` finito o lasciato. `user.admin` (2.22.0) vale `true` se l’account è amministratore; altrimenti non compare |
| PUT | `/api/me` | `{name}` cambia il nome dell’account (da 1 a 40 caratteri); `{lang}` (2.15.0), la lingua dell’interfaccia e delle email: `es`, `gl`, `en`, `pt`, `de`, `fr`, `it`, `ja`, `zh` o `ru` (400 con un’altra); `{tour}` (2.21.0), il passo del tour, un intero da -1 a 99 |

`code` serve solo se l’account usa la verifica in due passaggi (2.20.0): è un codice dell’app o uno di recupero, e vale una sola volta. Se manca o non è valido, la risposta è `403` con `code: "second_factor"` (`429` dopo troppi errori); se è sbagliata la password, `403` senza `code`. Su un server pubblico, finché non viene attivata, quasi tutto risponde `403` con `code: "second_factor_required"`.

## Sessioni {#sesiones}

| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/sessions` | Le proprie sessioni. `device` (2.18.0) è il loro browser e sistema, come `Firefox · Windows`, o `""` se non si sa |
| POST | `/api/sessions/rotate` | Chiude le altre sessioni |

## Amministrazione {#administracion}

Dalla 2.22.0 e solo per gli account amministratore: gli altri ricevono `403` con `code: "admin"`. `current` e `code` sono quelli di chi amministra.

| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/admin/accounts?after=<id>` | Account dell’installazione, dal più vecchio al più nuovo e di 20 in 20 → `200 {accounts: [{id, name, email, admin, first, second_factor, suspended, book_bytes, history_bytes}], next, book_max}`. `next` è l’`after` della pagina successiva, o `null`; `book_max`, la quota (`0` = senza quota). Non compaiono le demo né le registrazioni non confermate. `suspended` (2.23.0) è da quando è sospeso (`0` = non lo è) |
| POST | `/api/admin/accounts` | `{q, after}` (2.23.0): lo stesso, solo quelli che hanno `q` nel nome o nell’email |
| POST | `/api/admin/accounts/<id>/role` | `{admin, current, code}` dà (`true`) o toglie (`false`) il ruolo. `409` se è il primo account o l’unico amministratore |
| POST | `/api/admin/accounts/<id>/reset` | `{current, code}` crea un link monouso per scegliere la password → `200 {sent: true}` se è stato inviato per email (`502` se non riesce) o `200 {link, expires_at}` se il server non ha la posta |
| POST | `/api/admin/accounts/<id>/second-factor-off` | `{current, code}` toglie a quell’account la verifica in due passaggi (`409` se non la usa) |
| POST | `/api/admin/accounts/<id>/suspend` | `{suspended, current, code}` (2.23.0) sospende l’account (`true`) o lo riattiva (`false`). `409` se è amministratore |
| POST | `/api/admin/accounts/<id>/delete` | `{current, code}` (2.23.0) elimina l’account e tutti i suoi dati. `409` se è amministratore |

## Contabilità {#contabilidad}

| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/data` | La contabilità dell’utente, con importi decimali ed `ETag`. Se i dati salvati sono danneggiati, `500` con `code: "data_unreadable"`. Dalla 2.17.0 risponde `{data, etag}`, compresso se lo accetti, e `304` con `If-None-Match`. Usa l’`etag` del corpo: un proxy che comprime cambia l’intestazione |
| PUT | `/api/data` | Salva `{accounts, entries, seq, currency, budgets, recurring}` per intero o niente (400 se qualcosa non è valido). Con `If-Match`, 409 se un altro dispositivo ha salvato prima o, dalla 2.16.1, ha cancellato i dati. `413` con `code: "quota"` se supera `NEVERRED_USER_MAX_BYTES` e fa crescere il libro |
| DELETE | `/api/data` | `{current, code}`: con la tua password, cancella i tuoi dati contabili e la tua cronologia; resta una versione “Prima di cancellare tutto” che puoi ripristinare (403 se la password è sbagliata) |
| GET | `/api/data/snapshots` | Cronologia delle versioni: data, motivo e dimensione |
| POST | `/api/data/snapshots` | `{reason: "import"}` salva una copia prima di importare; dalla 2.16.1, `{reason: "conflict"}`, prima di risolvere un conflitto. Con `data` (2.17.0) salva quei dati al posto di quelli del server. Se il corpo non è leggibile o supera 10 MB, `400` (2.23.0) |
| POST | `/api/data/snapshots/<id>/restore` | `{code}`: ripristina quella versione; richiede `If-Match` e salva prima quella attuale |
| GET | `/api/data/snapshots/<id>/download` | Scarica quella versione in JSON |
| GET | `/api/diagnose` | Diagnosi dei tuoi dati, in sola lettura |
| POST | `/api/export-log` | Annota un’esportazione manuale (per il promemoria del backup) |

Gli importi si scrivono con cifre e punto decimale, con al massimo due decimali e fino a `9999999999999.99`. Gli esponenti (`1e3`), i separatori delle migliaia e gli importi maggiori ricevono un 400.

Dalla 2.23.0, se il server è occupato con altri libri grandi risponde `503` con `Retry-After`: ripeti la richiesta dopo quei secondi.

## Mercato {#mercado}

| Metodo | Percorso | Descrizione |
|---|---|---|
| GET | `/api/market/status` | C’è una chiave personale? + numero di ticker + quota giornaliera rimasta |
| POST | `/api/market/key` | `{key}` salva la tua chiave personale di Alpha Vantage (vive solo sul server) |
| DELETE | `/api/market/key` | Dimentica la tua chiave di Alpha Vantage |
| GET | `/api/market/tickers` | I tuoi ticker con l’ultima chiusura e la tendenza (dalla cache, senza consumare quota) |
| POST | `/api/market/tickers` | `{symbol}` aggiunge un ticker (lo convalida e scarica la sua serie; se Alpha Vantage non risponde, 429 “non risponde”, senza consumare quota) |
| PUT | `/api/market/order` | `{order}` salva il tuo ordine personalizzato dei ticker (elenco dei tuoi simboli) |
| DELETE | `/api/market/tickers?symbol=X` | Rimuove un ticker |
| GET | `/api/market/history?symbol=X` | Serie giornaliera di chiusura (~100 sedute; non rettificata, quella rettificata è premium) + min/max/variazione + dividendi/frazionamenti (`&refresh=1` forza il download) |

## Sistema e telemetria {#sistema}

| Metodo | Percorso | Descrizione |
|---|---|---|
| POST | `/api/ping` | `{tab}` segnale della scheda per lo spegnimento automatico (senza autenticazione). Dalla 2.16.1, anche `hidden` e `closing` (facoltativi): `true` se la scheda è nascosta o si sta chiudendo. Risponde `quit_when_idle` (2.17.0): con `false` non servono altri segnali |
| GET | `/api/health` | `200 {ok: true, disk, version, build, demo, registration, verify_email, mail, terms}`. `disk` vale `"low"` con meno di 500 MB liberi; il servizio pubblico allora risponde `503` con `ok: false`. Con `NEVERRED_BACKUP_DIR`, `backup` (2.17.0) dice com’è andata l’ultima copia: `ok`, `failed` o `pending`. Dalla 2.18.0, `mail` dice se può inviare email e, nell’app desktop, `updates` se cerca aggiornamenti all’apertura. Dalla 2.23.0, nell’app desktop compare anche `backup`, con `off` se i backup automatici sono disattivati, e `copies: true` se si possono configurare |
| POST | `/api/telemetry` | Registra l’uso delle funzioni (403 senza consenso; 400 con un evento fuori catalogo o riservato al server, come `modo_*`, `so_*`, `libro_*` o `cuenta_activa_dia`; 429 oltre 2000 eventi per account al giorno, dalla 2.17.0) |
| GET | `/api/telemetry-consent` | Stato dell’opzione di telemetria |
| PUT | `/api/telemetry-consent` | `{enabled}` la attiva o la disattiva. Disattivarla cancella ciò che è salvato sul tuo server, non ciò che è già stato inviato |
| GET | `/api/telemetry-summary` | I tuoi eventi degli ultimi 30 giorni salvati su questo server → `200 {summary: [{event, count}]}` |
| GET | `/api/telemetry-forward-status` | Stato degli invii al ricevitore: se c’è una destinazione, l’ultimo riuscito, gli errori e il prossimo tentativo |
| POST | `/api/telemetry-forward` | Invia subito ciò che è in sospeso → `200 {configured, pending, sent}` (403 nella demo; 429 se è stato inviato qualcosa da meno di un minuto) |
| PUT | `/api/updates` | `{enabled}` (2.18.0): se l’app desktop cerca aggiornamenti all’apertura. Vale per tutta l’installazione. `404` fuori dall’app desktop. Dalla 2.23.0, solo per gli amministratori (`403` con `code: "admin"`) |
| GET | `/api/backups` | Backup automatici dell’app desktop (2.23.0), solo per gli amministratori → `200 {enabled, folder, path, last, problem}`: la cartella scelta (`""` = quella dei tuoi dati), dove si salvano, la data dell’ultimo (`0` = nessuno) e che cosa non va (`""`, `missing` se la cartella non si trova o `failed`). `404` fuori dall’app desktop o con `NEVERRED_BACKUP_DIR` |
| PUT | `/api/backups` | `{enabled, folder, current, code}` salva l’impostazione e risponde lo stesso. Prima fa il backup dovuto: se non può, `400` con `code: "folder"` e non cambia nulla |
