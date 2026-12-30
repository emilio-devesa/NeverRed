---
layout: page
title: Développement
lang: fr
ref: /desarrollo/
permalink: /fr/desarrollo/
eyebrow: Documentation
description: Structure du code, tests et processus de release de NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend stdlib</h3>
    <p>Python sans dépendances tierces : serveur HTTP, authentification, SQLite, marché et télémétrie.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend vanilla</h3>
    <p>HTML, CSS et JavaScript natifs, sans framework ni build. La logique comptable pure est partagée avec les tests Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistance dans SQLite avec WAL, clés étrangères et migrations. La base se crée seule et les données survivent aux mises à jour.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 tests</h3>
    <p>617 tests backend, 555 frontend et 55 dans le selftest Windows. CI à chaque push sur <code>main</code> et sur les branches de développement, et sur les pull requests.</p>
  </article>
</div>

## Structure {#estructura}

Sans dépendances tierces : stdlib Python côté backend et JS vanilla côté frontend.

- `app.js` (composition et démarrage) + `js/` (modules ES : `core`, `views`, `data`, `ui` et `i18n`) + `lib/contabilidad.js` (logique pure partagée avec les tests)
- `js/i18n/` — traductions (depuis la 2.15.0) : la clé est le texte espagnol et chaque langue est une table JSON (`en.json`, `de.json`…) ; ce qui manque s’affiche en espagnol
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/` :
  - `server.py` — serveur HTTP (Handler, table des routes, sessions) et démarrage
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — routes du compte, de la vérification en deux étapes, de l’administration des comptes, des données, du marché et de la télémétrie
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — limites de tentatives, journal d’audit et e-mails du compte dans la langue de chaque utilisateur
  - `config.py` — chemins, dossiers et la **version unique** (actuellement `2.23.0`)
  - `schema.py` — connexion SQLite (WAL, FK), schéma et migrations
  - `auth.py` — mots de passe (PBKDF2) et utilisateurs
  - `twofactor.py` — vérification en deux étapes : codes TOTP et de récupération (depuis la 2.20.0)
  - `validation.py` — validation et réparation des données comptables (mêmes règles que le frontend)
  - `static.py` — liste blanche, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — montants exacts en centimes et diagnostic des données
  - `diagnose_data.py`, `migrate_data.py` — utilitaires de vérification et de migration
  - `market.py` — proxy Alpha Vantage et cache par symbole
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — télémétrie opt-in (stockage, envoi signé et contrat avec le récepteur). Le récepteur (moniteur et relais) est développé dans la branche [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — tests Node de la logique, de la synchronisation, de la télémétrie, du service worker et de l’accessibilité
- `e2e/` — parcours dans un vrai navigateur Chromium (ne fait pas partie de l’app ; la CI l’exécute)
- `packaging/macos/` (`.app` + `.dmg` universel), `packaging/linux/` (AppImage), `packaging/windows/` (installeur et ZIP) et `packaging/update-common.sh` (signature Ed25519, vérification et mise à jour communes)
- `packaging/i18n/` — textes des lanceurs et des fenêtres de mise à jour dans les dix langues (depuis la 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile` ; CI et workflows de release dans `.github/workflows/`
- `docs/ops/` — exploitation expurgée de la télémétrie et des releases (sans secrets)

## Tests {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontend
python3 packaging/windows/selftest.py                              # paquet Windows
```

Le glob `*.test.mjs` est nécessaire : `node --test frontend/tests/` échoue avec Node ≥ 22. La CI (`.github/workflows/ci.yml`) utilise Python 3.9, 3.12 et 3.15, et Node 24.

## Releases {#releases}

Chaque tag `v*` déclenche les workflows de Release (suites complètes, image Docker sur GHCR et notes du `CHANGELOG.md`), DMG macOS, AppImage Linux et Windows :

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Les paquets sortent sans destination de télémétrie, sauf si `NEVERRED_BUILD_SINK` est indiqué à la compilation ; compiler le projet toi-même n’envoie rien à personne.

Après la publication, signe les assets (`ssh-keygen -Y sign`, Ed25519) et envoie leurs `.sig` dans la Release : sans signature, l’app n’installe aucune mise à jour (elle échoue en sécurité). La procédure complète est dans `docs/ops/releases.md` du dépôt.

Code sur [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licence {#licencia}

NeverRed est un logiciel libre : tu peux l’utiliser, l’étudier, le modifier et le partager selon la [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), version 3 ou ultérieure. Il est fourni sans garantie. Ce qu’il contient d’autres auteurs est indiqué dans [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (en espagnol).
