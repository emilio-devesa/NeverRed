---
layout: page
title: Sviluppo
lang: it
ref: /desarrollo/
permalink: /it/desarrollo/
eyebrow: Documentazione
description: Struttura del codice, test e processo di release di NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend stdlib</h3>
    <p>Python senza dipendenze di terze parti: server HTTP, autenticazione, SQLite, mercato e telemetria.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend vanilla</h3>
    <p>HTML, CSS e JavaScript nativi, senza framework né build. La logica contabile pura è condivisa con i test di Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistenza in SQLite con WAL, chiavi esterne e migrazioni. Il database si crea da solo e i dati sopravvivono agli aggiornamenti.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 test</h3>
    <p>617 test di backend, 555 di frontend e 55 nel selftest di Windows. CI a ogni push su <code>main</code> e sui rami di sviluppo, e nelle pull request.</p>
  </article>
</div>

## Struttura {#estructura}

Senza dipendenze di terze parti: stdlib di Python nel backend e JS vanilla nel frontend.

- `app.js` (composizione e avvio) + `js/` (moduli ES: `core`, `views`, `data`, `ui` e `i18n`) + `lib/contabilidad.js` (logica pura condivisa con i test)
- `js/i18n/` — traduzioni (dalla 2.15.0): la chiave è il testo spagnolo e ogni lingua è una tabella JSON (`en.json`, `de.json`…); ciò che manca appare in spagnolo
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — server HTTP (Handler, tabella delle rotte, sessioni) e avvio
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — rotte di account, verifica in due passaggi, amministrazione degli account, dati, mercato e telemetria
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — limiti dei tentativi, registro di audit ed email dell’account nella lingua di ogni utente
  - `config.py` — percorsi, cartelle e la **versione unica** (ora `2.23.0`)
  - `schema.py` — connessione SQLite (WAL, FK), schema e migrazioni
  - `auth.py` — password (PBKDF2) e utenti
  - `twofactor.py` — verifica in due passaggi: codici TOTP e di recupero (dalla 2.20.0)
  - `validation.py` — convalida e riparazione dei dati contabili (stesse regole del frontend)
  - `static.py` — allow-list, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — importi esatti in centesimi e diagnosi dei dati
  - `diagnose_data.py`, `migrate_data.py` — utilità di revisione e migrazione
  - `market.py` — proxy di Alpha Vantage e cache per simbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — telemetria opt-in (archivio, invio firmato e contratto con il ricevitore). Il ricevitore (monitor e relay) si sviluppa nel ramo [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — test di Node per la logica, la sincronizzazione, la telemetria, il service worker e l’accessibilità
- `e2e/` — un percorso in un vero browser Chromium (non fa parte dell’app; lo esegue la CI)
- `packaging/macos/` (`.app` + `.dmg` universale), `packaging/linux/` (AppImage), `packaging/windows/` (installer e ZIP) e `packaging/update-common.sh` (firma Ed25519, verifica e aggiornamento condivisi)
- `packaging/i18n/` — testi dei programmi di avvio e delle finestre di aggiornamento nelle dieci lingue (dalla 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI e workflow di release in `.github/workflows/`
- `docs/ops/` — operazioni redatte di telemetria e release (senza segreti)

## Test {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontend
python3 packaging/windows/selftest.py                              # pacchetto Windows
```

Il glob `*.test.mjs` è necessario: `node --test frontend/tests/` fallisce con Node ≥ 22. La CI (`.github/workflows/ci.yml`) usa Python 3.9, 3.12 e 3.15, e Node 24.

## Release {#releases}

Ogni tag `v*` avvia i workflow di Release (suite complete, immagine Docker su GHCR e note dal `CHANGELOG.md`), DMG di macOS, AppImage di Linux e Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

I pacchetti escono senza destinazione di telemetria a meno che non si indichi `NEVERRED_BUILD_SINK` in fase di build; compilare il progetto da soli non invia nulla a nessuno.

Dopo la pubblicazione, firma gli asset (`ssh-keygen -Y sign`, Ed25519) e carica i loro `.sig` nella Release: senza firma l’app non installa aggiornamenti (fallisce in modo sicuro). La procedura completa è in `docs/ops/releases.md` del repository.

Codice su [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licenza {#licencia}

NeverRed è software libero: puoi usarlo, studiarlo, modificarlo e condividerlo secondo la [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), versione 3 o successiva. Non ha garanzia. Ciò che include di altri autori è in [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (in spagnolo).
