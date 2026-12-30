---
layout: page
title: Desenvolvemento
lang: gl
ref: /desarrollo/
permalink: /gl/desarrollo/
eyebrow: Documentación
description: Estrutura do código, tests e proceso de release de NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend stdlib</h3>
    <p>Python sen dependencias de terceiros: servidor HTTP, autenticación, SQLite, mercado e telemetría.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend vanilla</h3>
    <p>HTML, CSS e JavaScript nativos, sen framework nin build. A lóxica contable pura compártese cos tests de Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistencia en SQLite con WAL, chaves foráneas e migracións. A base de datos créase soa e os datos sobreviven ás actualizacións.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>1227 tests</h3>
    <p>617 tests de backend, 555 de frontend e 55 no selftest de Windows. CI en cada push a <code>main</code> e ás ramas de desenvolvemento, e en pull requests.</p>
  </article>
</div>

## Estrutura {#estructura}

Sen dependencias de terceiros: stdlib de Python no backend e JS vanilla no frontend.

- `app.js` (composición e arranque) + `js/` (módulos ES: `core`, `views`, `data`, `ui` e `i18n`) + `lib/contabilidad.js` (lóxica pura compartida cos tests)
- `js/i18n/` — traducións (desde a 2.15.0): a chave é o texto en español e cada idioma é unha táboa JSON (`en.json`, `de.json`…); o que falte amósase en español
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — servidor HTTP (Handler, táboa de rutas, sesións) e arranque
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — rutas de conta, verificación en dous pasos, administración de contas, datos, mercado e telemetría
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — límites de intentos, rexistro de auditoría e correos da conta no idioma de cada usuario
  - `config.py` — rutas, directorios e a **versión única** (agora `2.23.0`)
  - `schema.py` — conexión SQLite (WAL, FKs), esquema e migracións
  - `auth.py` — contrasinais (PBKDF2) e usuarios
  - `twofactor.py` — verificación en dous pasos: códigos TOTP e de recuperación (desde a 2.20.0)
  - `validation.py` — validación e reparación dos datos contables (as mesmas regras que o frontend)
  - `static.py` — lista branca, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — importes exactos en céntimos e diagnóstico dos datos
  - `diagnose_data.py`, `migrate_data.py` — utilidades de revisión e migración
  - `market.py` — proxy de Alpha Vantage e caché por símbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — telemetría opt-in (almacén, envío asinado e contrato co receptor). O receptor (monitor e relay) desenvólvese na rama [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — tests de Node da lóxica, a sincronización, a telemetría, o service worker e a accesibilidade
- `e2e/` — un percorrido nun navegador Chromium real (non forma parte da app; a CI execútao)
- `packaging/macos/` (`.app` + `.dmg` universal), `packaging/linux/` (AppImage), `packaging/windows/` (instalador e ZIP) e `packaging/update-common.sh` (sinatura Ed25519, verificación e actualización compartidas)
- `packaging/i18n/` — textos dos lanzadores e das ventás de actualización nos dez idiomas (desde a 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI e workflows de release en `.github/workflows/`
- `docs/ops/` — operacións redactadas de telemetría e releases (sen segredos)

## Tests {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontend
python3 packaging/windows/selftest.py                              # paquete Windows
```

O glob `*.test.mjs` é necesario: `node --test frontend/tests/` falla en Node ≥ 22. A CI (`.github/workflows/ci.yml`) usa Python 3.9, 3.12 e 3.15, e Node 24.

## Releases {#releases}

Cada tag `v*` dispara os workflows de Release (suites completas, imaxe Docker en GHCR e notas desde o `CHANGELOG.md`), DMG de macOS, AppImage de Linux e Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Os paquetes saen sen destino de telemetría salvo que se indique `NEVERRED_BUILD_SINK` ao compilar; compilar o proxecto pola túa conta non envía nada a ninguén.

Tras publicar, asina os assets (`ssh-keygen -Y sign`, Ed25519) e sube os seus `.sig` á Release: sen sinatura a app non instala actualizacións (falla pechada). O procedemento completo está en `docs/ops/releases.md` do repositorio.

Código en [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licenza {#licencia}

NeverRed é software libre: podes usalo, estudalo, cambialo e compartilo coa [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), versión 3 ou calquera posterior. Non ten garantía. O que inclúe doutros autores está en [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md) (en español).
