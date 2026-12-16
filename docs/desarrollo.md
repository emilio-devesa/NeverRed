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
    <h3>367 tests</h3>
    <p>236 pruebas de backend, 103 de frontend y 28 del selftest de Windows. CI en push a <code>main</code> y a las ramas de desarrollo, y en pull requests.</p>
  </article>
</div>

## Estructura {#estructura}

Sin dependencias de terceros: Python stdlib en el backend y JS vainilla en el frontal.

- `app.js` (composición y arranque) + `js/` (módulos ES: `core`, `views`, `data` y `ui`) + `lib/contabilidad.js` (lógica pura compartida con los tests)
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — API HTTP (Handler, rutas, sesiones) y arranque
  - `config.py` — rutas, directorios y la **versión única** (ahora `2.9.2`)
  - `schema.py` — conexión SQLite (WAL, FKs), esquema y migraciones
  - `auth.py` — contraseñas (PBKDF2), usuarios y validación
  - `static.py` — lista blanca, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — importes exactos en céntimos y diagnóstico de datos
  - `diagnose_data.py`, `migrate_data.py` — utilidades de revisión y migración
  - `market.py` — proxy Alpha Vantage y caché por símbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_sink.py` — telemetría opt-in (store, envío firmado y dashboard)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — tests node de la lógica, la sincronización, la telemetría, el service worker y la accesibilidad
- `e2e/` — recorrido en un navegador Chromium real (no forma parte de la app ni del CI)
- `packaging/macos/` (`.app` + `.dmg` universal), `packaging/linux/` (AppImage), `packaging/windows/` (instalador y ZIP) y `packaging/update-common.sh` (firma Ed25519, verificación y actualización comunes)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI y workflows de release en `.github/workflows/`
- `docs/ops/` — operación redactada de telemetría y releases (sin secretos)

## Tests {#tests}

```bash
python3 backend/tests/test_server.py               # 61
python3 backend/tests/test_telemetry_forward.py    # 35
python3 backend/tests/test_snapshots.py            # 21 (historial de versiones)
python3 backend/tests/test_market.py               # 20
python3 backend/tests/test_integrity.py            # 20
python3 backend/tests/test_telemetry_pairing.py    # 19
python3 backend/tests/test_migrate.py              # 19
python3 backend/tests/test_money.py                # 13
python3 backend/tests/test_diagnose.py             # 10
python3 backend/tests/test_docker_context.py       # 6
python3 backend/tests/test_packaging.py            # 4
python3 backend/tests/test_docs_env.py             # 3
python3 backend/tests/test_integration.py          # 2 (integración HTTP)
python3 backend/tests/test_backup.py               # 2
python3 backend/tests/test_release_notes.py        # 1
node --test frontend/tests/*.test.mjs              # 103
python3 packaging/windows/selftest.py              # 28
```

Total: **367 tests** (236 en backend, 103 en frontend y 28 del selftest de Windows). El glob `*.test.mjs` es necesario: `node --test frontend/tests/` falla en Node ≥ 22. El CI (`.github/workflows/ci.yml`) usa Python 3.12 y Node 20.

## Releases {#releases}

Cada tag `v*` dispara los workflows de Release (suites completas, imagen Docker en GHCR y notas del `CHANGELOG.md`), macOS DMG, Linux AppImage y Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Los paquetes salen sin destino de telemetría salvo que se indique `NEVERRED_BUILD_SINK` al compilar; compilar el proyecto por tu cuenta no envía nada a nadie.

Tras publicar, firma los assets (`ssh-keygen -Y sign`, Ed25519) y sube sus `.sig` a la Release: sin firma la app no instala actualizaciones (falla cerrado). El procedimiento completo está en `docs/ops/releases.md` del repositorio.

Código en [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).
