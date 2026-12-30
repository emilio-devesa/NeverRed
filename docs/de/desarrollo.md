---
layout: page
title: Entwicklung
lang: de
ref: /desarrollo/
permalink: /de/desarrollo/
eyebrow: Dokumentation
description: Codestruktur, Tests und Release-Prozess von NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend mit Stdlib</h3>
    <p>Python ohne Abhängigkeiten von Dritten: HTTP-Server, Authentifizierung, SQLite, Markt und Telemetrie.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend in reinem JavaScript</h3>
    <p>Natives HTML, CSS und JavaScript, ohne Framework und ohne Build. Die reine Buchungslogik teilen sich App und Node-Tests.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Speicherung in SQLite mit WAL, Fremdschlüsseln und Migrationen. Die Datenbank legt sich selbst an, und die Daten überstehen Updates.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 Tests</h3>
    <p>617 Backend-Tests, 555 Frontend-Tests und 55 im Windows-Selbsttest. CI bei Push auf <code>main</code> und die Entwicklungszweige sowie bei Pull Requests.</p>
  </article>
</div>

## Struktur {#estructura}

Ohne Abhängigkeiten von Dritten: Python-Stdlib im Backend und reines JS im Frontend.

- `app.js` (Zusammensetzung und Start) + `js/` (ES-Module: `core`, `views`, `data`, `ui` und `i18n`) + `lib/contabilidad.js` (reine Logik, die sich App und Tests teilen)
- `js/i18n/` — Übersetzungen (seit 2.15.0): Der Schlüssel ist der spanische Text, und jede Sprache ist eine JSON-Tabelle (`en.json`, `de.json`…); was fehlt, erscheint auf Spanisch
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — HTTP-Server (Handler, Routentabelle, Sitzungen) und Start
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — Routen für Konto, Bestätigung in zwei Schritten, Kontenverwaltung, Daten, Markt und Telemetrie
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — Begrenzung der Versuche, Audit-Protokoll und E-Mails des Kontos in der Sprache jedes Nutzers
  - `config.py` — Pfade, Verzeichnisse und die **einzige Version** (derzeit `2.23.0`)
  - `schema.py` — SQLite-Verbindung (WAL, FKs), Schema und Migrationen
  - `auth.py` — Passwörter (PBKDF2) und Nutzer
  - `twofactor.py` — Bestätigung in zwei Schritten: TOTP- und Wiederherstellungscodes (seit 2.20.0)
  - `validation.py` — Prüfung und Reparatur der Buchhaltungsdaten (dieselben Regeln wie im Frontend)
  - `static.py` — Positivliste, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — exakte Beträge in Cent und Diagnose der Daten
  - `diagnose_data.py`, `migrate_data.py` — Werkzeuge für Prüfung und Migration
  - `market.py` — Proxy für Alpha Vantage und Cache je Symbol
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — Opt-in-Telemetrie (Speicher, signiertes Senden und Vertrag mit dem Empfänger). Der Empfänger (Monitor und Relay) wird im Zweig [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor) entwickelt
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — Node-Tests für Logik, Synchronisierung, Telemetrie, Service Worker und Barrierefreiheit
- `e2e/` — ein Durchlauf in einem echten Chromium-Browser (nicht Teil der App; die CI führt ihn aus)
- `packaging/macos/` (`.app` + universelles `.dmg`), `packaging/linux/` (AppImage), `packaging/windows/` (Installer und ZIP) und `packaging/update-common.sh` (gemeinsame Ed25519-Signatur, Prüfung und Aktualisierung)
- `packaging/i18n/` — Texte der Startprogramme und Update-Fenster in den zehn Sprachen (seit 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI und Release-Workflows in `.github/workflows/`
- `docs/ops/` — redigierte Betriebsdoku zu Telemetrie und Releases (ohne Geheimnisse)

## Tests {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # Backend
node --test frontend/tests/*.test.mjs                              # Frontend
python3 packaging/windows/selftest.py                              # Windows-Paket
```

Das Glob `*.test.mjs` ist nötig: `node --test frontend/tests/` schlägt ab Node 22 fehl. Die CI (`.github/workflows/ci.yml`) nutzt Python 3.9, 3.12 und 3.15 sowie Node 24.

## Releases {#releases}

Jedes Tag `v*` löst die Release-Workflows aus (vollständige Testsuites, Docker-Image auf GHCR und Hinweise aus dem `CHANGELOG.md`), macOS-DMG, Linux-AppImage und Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Die Pakete erscheinen ohne Telemetrie-Ziel, sofern beim Bauen nicht `NEVERRED_BUILD_SINK` angegeben wird; wenn du das Projekt selbst baust, wird nichts an niemanden gesendet.

Nach dem Veröffentlichen signierst du die Assets (`ssh-keygen -Y sign`, Ed25519) und lädst ihre `.sig` in das Release hoch: Ohne Signatur installiert die App keine Updates (sie schlägt sicher fehl). Das vollständige Verfahren steht in `docs/ops/releases.md` im Repository.

Code auf [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Lizenz {#licencia}

NeverRed ist freie Software: Du darfst es nutzen, untersuchen, ändern und weitergeben, unter der [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), Version 3 oder einer späteren. Es gibt keine Gewährleistung. Was von anderen Autoren enthalten ist, steht in [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (auf Spanisch).
