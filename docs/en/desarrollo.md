---
layout: page
title: Development
lang: en
ref: /desarrollo/
permalink: /en/desarrollo/
eyebrow: Documentation
description: NeverRed's code structure, tests and release process.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Stdlib backend</h3>
    <p>Python without third-party dependencies: HTTP server, authentication, SQLite, market data and telemetry.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Vanilla frontend</h3>
    <p>Native HTML, CSS and JavaScript, with no framework or build step. The pure accounting logic is shared with the Node tests.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistence in SQLite with WAL, foreign keys and migrations. The database creates itself and the data survives updates.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 tests</h3>
    <p>617 backend tests, 555 frontend tests and 55 in the Windows selftest. CI on pushes to <code>main</code> and the development branches, and on pull requests.</p>
  </article>
</div>

## Structure {#estructura}

No third-party dependencies: Python stdlib on the backend and vanilla JS on the frontend.

- `app.js` (composition and start-up) + `js/` (ES modules: `core`, `views`, `data`, `ui` and `i18n`) + `lib/contabilidad.js` (pure logic shared with the tests)
- `js/i18n/` — translations (since 2.15.0): the key is the Spanish text and each language is a JSON table (`en.json`, `de.json`…); anything missing is shown in Spanish
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — HTTP server (Handler, route table, sessions) and start-up
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — account, two-step verification, account administration, data, market and telemetry routes
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — attempt limits, audit log and account emails in each user's language
  - `config.py` — paths, directories and the **single version** (now `2.23.0`)
  - `schema.py` — SQLite connection (WAL, FKs), schema and migrations
  - `auth.py` — passwords (PBKDF2) and users
  - `twofactor.py` — two-step verification: TOTP and recovery codes (since 2.20.0)
  - `validation.py` — validation and repair of the bookkeeping data (same rules as the frontend)
  - `static.py` — allow-list, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — exact amounts in cents and data diagnosis
  - `diagnose_data.py`, `migrate_data.py` — review and migration utilities
  - `market.py` — Alpha Vantage proxy and per-symbol cache
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — opt-in telemetry (store, signed sending and the contract with the receiver). The receiver (monitor and relay) is developed in the [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor) branch
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — Node tests for the logic, sync, telemetry, the service worker and accessibility
- `e2e/` — a walk-through in a real Chromium browser (not part of the app; CI runs it)
- `packaging/macos/` (`.app` + universal `.dmg`), `packaging/linux/` (AppImage), `packaging/windows/` (installer and ZIP) and `packaging/update-common.sh` (shared Ed25519 signing, verification and update)
- `packaging/i18n/` — texts of the launchers and update windows in the ten languages (since 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI and release workflows in `.github/workflows/`
- `docs/ops/` — redacted operations for telemetry and releases (no secrets)

## Tests {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontend
python3 packaging/windows/selftest.py                              # Windows package
```

The `*.test.mjs` glob is required: `node --test frontend/tests/` fails on Node ≥ 22. CI (`.github/workflows/ci.yml`) uses Python 3.9, 3.12 and 3.15, and Node 24.

## Releases {#releases}

Each `v*` tag triggers the Release workflows (full suites, Docker image on GHCR and notes from `CHANGELOG.md`), macOS DMG, Linux AppImage and Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Packages ship without a telemetry destination unless `NEVERRED_BUILD_SINK` is given at build time; building the project yourself sends nothing to anyone.

After publishing, sign the assets (`ssh-keygen -Y sign`, Ed25519) and upload their `.sig` files to the Release: without a signature the app installs no updates (it fails closed). The full procedure is in the repository's `docs/ops/releases.md`.

Code at [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licence {#licencia}

NeverRed is free software: you can use, study, change and share it under the [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), version 3 or any later version. It comes with no warranty. What it includes from other authors is listed in [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (in Spanish).
