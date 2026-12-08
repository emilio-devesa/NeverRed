---
layout: page
title: Desarrollo
permalink: /desarrollo/
eyebrow: Documentación
description: Estructura del código, pruebas y proceso de release de NeverRed.
---

<div class="feature-grid">
  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><circle cx="7" cy="7.5" r="0.8"/><circle cx="7" cy="16.5" r="0.8"/></svg>
    </span>
    <h3>Backend stdlib</h3>
    <p>Python sin dependencias de terceros: servidor HTTP, autenticación, SQLite, mercado y telemetría.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m8 6-6 6 6 6M16 6l6 6-6 6"/></svg>
    </span>
    <h3>Frontend vainilla</h3>
    <p>HTML, CSS y JavaScript nativos, sin framework ni build. La lógica contable pura se comparte con los tests de Node.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>
    </span>
    <h3>SQLite</h3>
    <p>Persistencia en SQLite con WAL, claves foráneas y migraciones. La base se crea sola y los datos sobreviven a las actualizaciones.</p>
  </article>

  <article class="feature">
    <span class="feature-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24"><path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
    </span>
    <h3>151 tests</h3>
    <p>106 pruebas de backend y 45 de frontend; el selftest de Windows se ejecuta en su máquina. CI en push a <code>main</code> y en pull requests.</p>
  </article>
</div>

## Estructura {#estructura}

Sin dependencias de terceros: Python stdlib en el backend y JS vainilla en el frontal.

- `app.js` + `lib/contabilidad.js` (lógica pura compartida con los tests)
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — API HTTP (Handler, rutas, sesiones) y arranque
  - `config.py` — rutas, directorios y la **versión única** (ahora `2.8.0`)
  - `schema.py` — conexión SQLite (WAL, FKs), esquema y migraciones
  - `auth.py` — contraseñas (PBKDF2), usuarios y validación
  - `static.py` — lista blanca, ETag/gzip/304, CSP
  - `market.py` — proxy Alpha Vantage y caché por símbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_sink.py` — telemetría opt-in (store, envío firmado y dashboard)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — tests node de la lógica pura (contabilidad, mercado, simuladores y SW)
- `packaging/macos/` (`.app` + `.dmg` universal), `packaging/linux/` (AppImage) y `packaging/update-common.sh` (firma Ed25519, verificación y actualización comunes)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI y workflows de release en `.github/workflows/`
- `docs/ops/` — operación redactada de telemetría y releases (sin secretos)

## Tests {#tests}

```bash
python3 backend/tests/test_server.py               # 48
python3 backend/tests/test_market.py               # 20
python3 backend/tests/test_telemetry_forward.py    # 17
python3 backend/tests/test_telemetry_pairing.py    # 19
python3 backend/tests/test_integration.py          # 2 (integración HTTP)
node --test frontend/tests/*.test.js               # 45
```

Total: **151 tests** (106 en backend, 45 en frontend; además el selftest de Windows, 28, se ejecuta en su máquina). El glob `*.test.js` es necesario: `node --test frontend/tests/` falla en Node ≥ 22. CI en push a `main` y en PR (`.github/workflows/ci.yml`).

## Releases {#releases}

Cada tag `v*` dispara los workflows de Release (suites completas, imagen Docker en GHCR y notas del `CHANGELOG.md`), macOS DMG, Linux AppImage y Windows:

```bash
git tag -a v2.8.0 -m "NeverRed v2.8.0" && git push origin v2.8.0
```

Tras publicar, firma los assets (`ssh-keygen -Y sign`, Ed25519) y sube sus `.sig` a la Release: sin firma la app no instala actualizaciones (falla cerrado). El procedimiento completo está en `docs/ops/releases.md` del repositorio.

Código en [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).
