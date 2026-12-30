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
    <h3>1227 tests</h3>
    <p>617 pruebas de backend, 555 de frontend y 55 del selftest de Windows. CI en push a <code>main</code> y a las ramas de desarrollo, y en pull requests.</p>
  </article>
</div>

## Estructura {#estructura}

Sin dependencias de terceros: Python stdlib en el backend y JS vainilla en el frontal.

- `app.js` (composición y arranque) + `js/` (módulos ES: `core`, `views`, `data`, `ui` e `i18n`) + `lib/contabilidad.js` (lógica pura compartida con los tests)
- `js/i18n/` — traducciones (desde la 2.15.0): la clave es el texto en español y cada idioma es una tabla JSON (`en.json`, `de.json`…); lo que falta se muestra en español
- `index.html`, `styles.css`, `icon.svg`, PWA (`manifest.webmanifest`, `sw.js`)
- `backend/`:
  - `server.py` — servidor HTTP (Handler, tabla de rutas, sesiones) y arranque
  - `routes_auth.py`, `routes_twofactor.py`, `routes_admin.py`, `routes_data.py`, `routes_market.py`, `routes_telemetry.py` — rutas de cuenta, verificación en dos pasos, administración de cuentas, datos, mercado y telemetría
  - `ratelimit.py`, `auditlog.py`, `mail.py`, `mail_i18n.py` — límites de intentos, registro de auditoría y correos de la cuenta en el idioma de cada usuario
  - `config.py` — rutas, directorios y la **versión única** (ahora `2.23.0`)
  - `schema.py` — conexión SQLite (WAL, FKs), esquema y migraciones
  - `auth.py` — contraseñas (PBKDF2) y usuarios
  - `twofactor.py` — verificación en dos pasos: códigos TOTP y de recuperación (desde la 2.20.0)
  - `validation.py` — validación y reparación de los datos contables (mismas reglas que el frontal)
  - `static.py` — lista blanca, ETag/gzip/304, CSP
  - `money.py`, `integrity.py` — importes exactos en céntimos y diagnóstico de datos
  - `diagnose_data.py`, `migrate_data.py` — utilidades de revisión y migración
  - `market.py` — proxy Alpha Vantage y caché por símbolo
  - `telemetry.py`, `telemetry_forward.py`, `telemetry_common.py` — telemetría opt-in (store, envío firmado y contrato con el receptor). El receptor (monitor y relay) se desarrolla en la rama [`telemetry-monitor`](https://github.com/emilio-devesa/NeverRed/tree/telemetry-monitor)
  - `backup.py`, `seed_demo.py`, `tests/`
- `frontend/tests/` — tests node de la lógica, la sincronización, la telemetría, el service worker y la accesibilidad
- `e2e/` — recorrido en un navegador Chromium real (no forma parte de la app; el CI lo ejecuta)
- `packaging/macos/` (`.app` + `.dmg` universal), `packaging/linux/` (AppImage), `packaging/windows/` (instalador y ZIP) y `packaging/update-common.sh` (firma Ed25519, verificación y actualización comunes)
- `packaging/i18n/` — textos de los lanzadores y de las ventanas de actualización en los diez idiomas (desde la 2.18.0)
- `Dockerfile`, `compose.yaml`, `Caddyfile`; CI y workflows de release en `.github/workflows/`
- `docs/ops/` — operación redactada de telemetría y releases (sin secretos)

## Tests {#tests}

```bash
for f in backend/tests/test_*.py; do python3 "$f" || break; done   # backend
node --test frontend/tests/*.test.mjs                              # frontal
python3 packaging/windows/selftest.py                              # paquete de Windows
```

El glob `*.test.mjs` es necesario: `node --test frontend/tests/` falla en Node ≥ 22. El CI (`.github/workflows/ci.yml`) usa Python 3.9, 3.12 y 3.15, y Node 24.

## Releases {#releases}

Cada tag `v*` dispara los workflows de Release (suites completas, imagen Docker en GHCR y notas del `CHANGELOG.md`), macOS DMG, Linux AppImage y Windows:

```bash
git tag -a vX.Y.Z -m "NeverRed vX.Y.Z" && git push origin vX.Y.Z
```

Los paquetes salen sin destino de telemetría salvo que se indique `NEVERRED_BUILD_SINK` al compilar; compilar el proyecto por tu cuenta no envía nada a nadie.

Tras publicar, firma los assets (`ssh-keygen -Y sign`, Ed25519) y sube sus `.sig` a la Release: sin firma la app no instala actualizaciones (falla cerrado). El procedimiento completo está en `docs/ops/releases.md` del repositorio.

Código en [github.com/emilio-devesa/NeverRed](https://github.com/emilio-devesa/NeverRed).

## Licencia {#licencia}

NeverRed es software libre: puedes usarlo, estudiarlo, cambiarlo y compartirlo con la [GNU GPL](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/LICENSE), versión 3 o cualquiera posterior. No tiene garantía. Lo que incluye de otros autores está en [`AVISOS.md`](https://github.com/emilio-devesa/NeverRed/blob/v2.23.0/AVISOS.md).
