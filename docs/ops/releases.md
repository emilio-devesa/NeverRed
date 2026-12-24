# Publicación de releases (copia redactada)

> Copia pública y redactada del procedimiento privado. No contiene claves,
> tokens ni URLs de infraestructura. La versión completa sigue fuera del
> repositorio.

## Checklist

1. **Carcasa y versión son identificadores distintos:**
   - `VERSION` en `backend/config.py` — versión de release (`X.Y.Z`).
   - `SHELL` en `backend/config.py` — identificador de carcasa; debe ser el
     mismo que `NEVERRED_BUILD` en `app.js` y que `styles.css?v=` en
     `index.html`, `privacidad.html` y `condiciones.html`. `/api/health` lo
     publica como `build` y el frontal refresca la carcasa si no coincide.
   - Subir `SHELL`, `NEVERRED_BUILD` y `styles.css?v=` siempre que cambie
     cualquier asset de la carcasa, aunque no cambie la versión.
   - Subir `CACHE` en `sw.js` (por ejemplo `neverred-v15`) si cambian la
     carcasa o el propio service worker. Sin esto se puede servir CSS viejo
     con HTML nuevo.

   `frontend/tests/shell.test.mjs` falla si los tres valores divergen.

2. **CHANGELOG:** añadir una entrada `## vX.Y.Z — resumen` en
   `CHANGELOG.md`. El workflow de release la usa para las notas.

3. **Tests (backend, frontal, selftest y recorrido e2e):**

   ```bash
   for f in backend/tests/test_*.py; do python3 "$f" || break; done
   node --test frontend/tests/*.test.mjs
   python3 packaging/windows/selftest.py
   node e2e/e2e.mjs      # necesita Chrome y Node 22 o posterior
   ```

   El CI ejecuta además `packaging/e2e_update.py`, que instala y actualiza
   paquetes reales en Windows y Linux con una clave temporal. No se puede lanzar
   en un equipo de uso: instala y desinstala NeverRed. El recuento de cada
   versión se anota en `CHANGELOG.md`.

4. **Migración de datos (solo si cambia el formato):** con el servidor
   detenido, revisar y migrar los importes al formato en céntimos (2.9.0):

   ```bash
   python3 backend/diagnose_data.py --db backend/neverred.db
   python3 backend/migrate_data.py  --db backend/neverred.db            # dry-run
   python3 backend/migrate_data.py  --db backend/neverred.db --apply
   ```

   `--apply` crea una copia verificada en `backend/backups/` antes de tocar
   nada. Los subcéntimos y descuadres se resuelven por terminal y nunca se
   redondean solos; si aparecen cuentas duplicadas o datos ilegibles, el
   usuario se deja intacto y hay que revisarlo a mano. Restaurar la copia es
   el rollback (un blob v2 no lo lee una versión anterior del servidor).

5. **Commit y tag:**

   ```bash
   git add -A
   git commit -m "vX.Y.Z: resumen"
   git push origin main
   git tag -a vX.Y.Z -m "NeverRed vX.Y.Z: resumen"
   git push origin vX.Y.Z
   ```

6. **Workflow del tag:** `release.yml` ejecuta las pruebas del CI y, solo si
   pasan, crea la Release **en borrador** y lanza el DMG de macOS, el AppImage de
   Linux, los paquetes de Windows y la imagen Docker. Comprobar que todos
   terminan en `success` y que el borrador tiene el `.dmg`, el `.AppImage`, los
   zips de Windows y el instalador `NeverRed-setup-<v>.exe`.
   - Los usuarios y los actualizadores no ven el borrador. Primero se firma
     (ver «Firma de los assets») y después se publica:

     ```bash
     gh release edit vX.Y.Z --draft=false --latest
     ```

   - La imagen Docker sí queda publicada, con `latest`, al terminar el workflow.
     Sus etiquetas no llevan la «v»: `neverred:X.Y.Z`. Las notas enlazan al
     `CHANGELOG.md` de la propia etiqueta, no al de `main`.
   - Si un paquete o una prueba falla por un problema del equipo de GitHub, se
     repite solo ese trabajo desde GitHub («Re-run failed jobs»). El DMG también se puede lanzar a mano indicando el tag; no
     hay que moverlo.
   - Las versiones de PyInstaller y de Inno Setup están fijadas en
     `packaging-windows.yml`. Se suben a propósito, probando el instalador.
   - Tras publicar, comprobar que `releases/latest` es la nueva versión.

7. **Landing de la web (rama `docs`):** la portada no se genera desde el
   tag. Actualizar a mano en `docs/index.md` el badge de versión y la
   tarjeta de novedades de la nueva release, y comprobar que el enlace
   apunta a `releases/tag/vX.Y.Z`. Si solo cambia la web, no hace falta
   publicar una release nueva: basta con el commit en `docs`. El código del
   sitio vive en la rama `docs`; `main` solo conserva `docs/` (capturas) y
   `docs/ops/`. No fusionar ambas ramas sin una decisión explícita.

## Firma de los assets

La app solo instala actualizaciones con firma Ed25519 válida. Con la Release
aún en borrador, firmar cada asset y subir el `.sig`:

```bash
# El asset exacto depende de la versión: dmg, AppImage, ambos zips de
# Windows y el instalador NeverRed-setup-<v>.exe. Para cada uno:
ssh-keygen -Y sign -f <ruta-de-la-clave-privada> -n neverred-update <asset>
gh release upload vX.Y.Z <asset>.sig
```

- La clave privada no está en git ni en la carpeta del proyecto; la pública sí y va embebida en los
  scripts de actualización.
- Guardar una copia cifrada de la privada fuera del equipo.
- Si se pierde, no se pueden firmar más actualizaciones. Si se filtra, rotar
  el par y mantener ambas firmas durante una versión de gracia.
- Sin `.sig` no hay auto-update: el actualizador falla cerrado.
- El paquete tiene que llevar dentro la misma versión que el tag (en Linux se
  comprueba desde la 2.16.0): si no, no se instala aunque la firma sea buena.

### Sin firma de plataforma (codesign / Authenticode)

Decisión deliberada, paridad con el DMG (no codesign): los binarios
Windows van **sin Authenticode**. El equivalente Windows del "Abrir
igualmente" de Gatekeeper es el aviso de SmartScreen
("Windows protegió tu PC → Más información → Ejecutar de todas formas"),
que se atenua con la prevalencia del binario. Si algún día se compra un
certificado Authenticode, configurarlo en `installer.iss` con `SignTool`
y **`SignedUninstaller=yes`** (los desinstaladores/temporales sin firmar
pueden ser bloqueados por el Attack Surface Reduction de Defender). La
confianza la sigue dando la `.sig` Ed25519, no el certificado.

## Destino de telemetría del build

`packaging/macos/build.sh`, `packaging/linux/build.sh` y
`packaging/windows/build.ps1` aceptan `NEVERRED_BUILD_SINK` y
`NEVERRED_BUILD_TOKEN` (token vacío por defecto). Sustituyen los marcadores
en `Launcher.sh` / `AppRun` / `launcher.py`; el lanzador escribe
`telemetry.conf` en el primer arranque. Sin esas variables el paquete sale
**sin destino** y el script lo avisa: compilar el proyecto no envía nada a
nadie.

Para la versión oficial, los workflows leen el secreto de Actions
`NEVERRED_BUILD_SINK` del repositorio (Settings → Secrets and variables →
Actions → Secrets), que no aparece en los registros. Debe existir **antes**
de subir la etiqueta. En local:

```bash
NEVERRED_BUILD_SINK=https://<tu-destino> ./packaging/macos/build.sh X.Y.Z
NEVERRED_BUILD_SINK=https://<tu-destino> ./packaging/linux/build.sh X.Y.Z
```

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 -SinkUrl 'https://<tu-destino>'
```

Verificar en un paquete instalado que `telemetry.conf` contiene lo esperado.

## Verificación del contexto Docker

El contexto de build tiene dos barreras: la allowlist de `COPY` en
`Dockerfile` y los patrones `**/` de `.dockerignore`. El test
`backend/tests/test_docker_context.py` comprueba ambas sin necesitar Docker.

Con Docker instalado, validar con ficheros señuelo en una copia aislada:

```bash
mkdir -p backend/backups
printf 'x' > backend/neverred.db
printf 'x' > backend/backups/x.db
printf 'x' > backend/market.key
printf 'x' > backend/telemetry.conf
printf 'x' > backend/telemetry-key
docker build -t neverred-context-test .
docker run --rm --entrypoint sh neverred-context-test -c \
  'find /app \( -name "*.db" -o -name "market.key" -o -name "telemetry.conf" -o -name "telemetry-key*" \) -print'
```

La salida no debe listar ningún señuelo. Borrar los señuelos al terminar y no
ejecutar la prueba sobre la base de datos de uso real.

## Límites conocidos de este equipo

- Docker no está instalado: la imagen y `.dockerignore` no se construyen aquí.
- El AppImage y los paquetes de Windows no se prueban aquí, sino en el CI
  (trabajos `update-linux` y `update-windows`).
- La instalación real de una actualización macOS requiere una Release firmada
  y la clave privada; la prueba positiva usa una clave temporal.
