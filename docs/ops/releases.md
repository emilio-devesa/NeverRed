# Publicación de releases (copia redactada)

> Copia pública y redactada del procedimiento privado. No contiene claves,
> tokens ni URLs de infraestructura. La versión completa sigue fuera del
> repositorio.

## Checklist

1. **Carcasa y versión son identificadores distintos:**
   - `VERSION` en `backend/config.py` — versión de release (`X.Y.Z`).
   - `SHELL` en `backend/config.py` — identificador de carcasa; debe ser el
     mismo que `NEVERRED_BUILD` en `app.js`, que `styles.css?v=` en
     `index.html`, `privacidad.html` y `condiciones.html` y que `CACHE` en
     `sw.js` (`neverred-<SHELL>`). `/api/health` lo publica como `build` y el
     frontal refresca la carcasa si no coincide.
   - Subir los cuatro siempre que cambie cualquier asset de la carcasa o el
     propio service worker, aunque no cambie la versión. Sin una `CACHE` nueva,
     quien abre la app con mala conexión se queda con la carcasa guardada.

   `frontend/tests/shell.test.mjs` falla si los cuatro valores divergen.

2. **CHANGELOG:** añadir una entrada `## vX.Y.Z — resumen` en
   `CHANGELOG.md`. El workflow de release la usa para las notas y, si falta, no
   publica nada.

3. **Tests (backend, frontal, selftest y recorrido e2e):**

   ```bash
   for f in backend/tests/test_*.py; do python3 "$f" || break; done
   node --test frontend/tests/*.test.mjs
   python3 packaging/windows/selftest.py
   node e2e/e2e.mjs      # necesita Chrome y Node 22 o posterior
   ```

   El CI ejecuta además `packaging/e2e_update.py`, que instala y actualiza
   paquetes reales en Windows, Linux y macOS con una clave temporal. No se puede
   lanzar en un equipo de uso: instala y desinstala NeverRed. El recuento de pruebas se
   pone al día en la página «Desarrollo» de la web, en los diez idiomas.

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

5. **Rama, PR y tag:** a `main` no se sube nada directamente.

   ```bash
   git push -u origin vX.Y.Z-development   # pasa «CI» y «CI macOS»
   gh pr create --base main                # título y texto en inglés
   ```

   Con los dos flujos en verde y el PR revisado, se fusiona con un commit de
   fusión y se etiqueta ese commit. Una etiqueta subida no se mueve:

   ```bash
   gh pr merge --merge
   git fetch origin main
   git tag -a vX.Y.Z -m "NeverRed vX.Y.Z: resumen" origin/main
   git push origin vX.Y.Z
   ```

   - El PR de una rama `v*-development` no repite las pruebas que ya pasó al subirse:
     las de «CI de pull requests» salen como omitidas. Son pruebas de la rama, no de su
     mezcla con `main`: si `main` ha cambiado, hay que traerlo antes a la rama.
   - Subir otro cambio cancela las pruebas del anterior, salvo en `main` y al publicar.
   - GitHub rechaza reescribir o borrar `main` y mover o borrar las etiquetas `v*` y
     `monitor-v*` (Settings → Rules → Rulesets). Para quitar una etiqueta equivocada,
     que no llega a construir nada, se desactiva un momento la regla de las etiquetas.

6. **Workflow del tag:** `release.yml` comprueba primero que la etiqueta coincida con
   `VERSION` y tenga su apartado en el CHANGELOG (`packaging/release.py`). Después
   ejecuta las pruebas del CI y, solo si pasan, crea la Release **en borrador** y
   lanza el DMG de macOS, el AppImage de Linux, los paquetes de Windows y la imagen
   Docker. Comprobar que todos terminan en `success` y que el borrador tiene el
   `.dmg`, el `.AppImage`, los zips de Windows y el instalador
   `NeverRed-setup-<v>.exe`.
   - Los usuarios y los actualizadores no ven el borrador. Primero se firma
     (ver «Firma de los assets») y después se publica:

     ```bash
     gh release edit vX.Y.Z --draft=false --latest
     ```

   - La imagen Docker sí queda publicada al terminar el workflow, pero solo con su
     número exacto y sin la «v»: `neverred:X.Y.Z`. Al publicar la Release,
     `docker-latest.yml` hace que `X.Y` y `latest` sean esa misma imagen, si no hay ya
     publicada una versión más nueva. Comprobar que termina en `success`; si falla,
     «Re-run jobs» lo repite. Las notas enlazan al `CHANGELOG.md` de la propia
     etiqueta, no al de `main`. Sale para `linux/amd64` y `linux/arm64`:
     `docker buildx imagetools inspect <imagen>:X.Y.Z` tiene que listar las dos.
   - Si un paquete o una prueba falla por un problema del equipo de GitHub, se
     repite solo ese trabajo («Re-run failed jobs»). Sin runner de macOS libre
     solo falta el `.dmg`: su autoprueba (`packaging/macos/selftest.sh`) corre en
     ese mismo trabajo, antes de construirlo.
   - Cada paquete se puede lanzar también a mano, sin mover el tag. Sustituye al
     que hubiera en la Release: si ya estaba firmado, hay que firmarlo otra vez.

     ```bash
     gh workflow run packaging-macos.yml -f tag=vX.Y.Z
     gh workflow run packaging-linux.yml -f tag=vX.Y.Z
     gh workflow run packaging-windows.yml -f tag=vX.Y.Z   # desde la 2.19.0
     ```

   - Tras publicar, comprobar que `releases/latest` es la nueva versión.

7. **Web (rama `docs`):** la portada no se genera desde el tag. Actualizar a mano
   la tarjeta de la versión y su enlace a `releases/tag/vX.Y.Z` en
   `docs/_includes/home.html`, sus textos en los diez `docs/_data/home/<idioma>.json`
   y las páginas que citen la versión. Si solo cambia la web, no hace falta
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

## Dependencias fijadas

Lo que se descarga para construir un paquete va fijado por commit, digest o hash. No
cambia solo, así que hay que enterarse de las versiones nuevas. Lo que ya trae el equipo
de GitHub no se fija: el Python 3.12 del instalador de Windows es el último parche que
haya ese día.

| Qué | Dónde | Quién avisa |
|---|---|---|
| Acciones de GitHub | `.github/workflows/*.yml` | Dependabot |
| Imagen base de Docker | `Dockerfile` | Dependabot, solo parches de Python 3.12 |
| PyInstaller y lo que instala | `packaging/windows/requirements.txt` | Dependabot |
| appimagetool y el runtime de AppImage | `packaging/linux/build.sh` | Nadie |
| Inno Setup | `packaging/windows/innosetup.ps1` | Nadie |
| Certificados raíz del paquete de Windows | `packaging/windows/cacert.pem` | Nadie |
| Emulador de ARM (`tonistiigi/binfmt`) | `release.yml` | Nadie |
| Python y Node de las pruebas | `ci.yml` | Nadie |

- Dependabot (`.github/dependabot.yml`) abre como mucho un PR al mes por cada grupo,
  contra `main`. El CI lo prueba, también con paquetes reales de Windows y Linux, y
  se fusiona a mano. Mejor al empezar una versión que el día de publicarla: un
  PyInstaller nuevo pide además probar el instalador en un Windows de verdad.
- El comentario de cada acción tiene que acabar en su versión (`# v7.0.1`): con otra
  cosa detrás, Dependabot cambia el commit y deja la versión antigua.
- Lo que no avisa nadie se mira al empezar cada versión. Del runtime de AppImage
  vale la última etiqueta con fecha, nunca `continuous`, que cambia sin avisar:

  ```bash
  gh api repos/AppImage/appimagetool/releases --jq '.[].tag_name'
  gh api repos/AppImage/type2-runtime/releases --jq '.[].tag_name'
  gh api repos/AppImage/type2-runtime/releases/tags/<etiqueta> \
    --jq '.assets[] | "\(.name) \(.digest)"'
  ```

- Inno Setup se baja de las releases de su autor, porque Chocolatey ofrece cada versión
  meses después. Se cambian a la vez la versión y el hash de `innosetup.ps1`:

  ```bash
  gh api repos/jrsoftware/issrc/releases \
    --jq '.[] | .tag_name, (.assets[] | select(.name | endswith(".exe")) | "  \(.name) \(.digest)")'
  ```

- Los certificados raíz son los de [curl.se](https://curl.se/docs/caextract.html), que
  publica también su hash. Se baja el fichero entero, nunca se edita:

  ```bash
  curl -o packaging/windows/cacert.pem https://curl.se/ca/cacert.pem
  curl https://curl.se/ca/cacert.pem.sha256
  shasum -a 256 packaging/windows/cacert.pem
  ```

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
  (trabajos `update-linux` y `update-windows`). La autoprueba de Windows pasa en
  cualquier sistema, pero solo allí el idioma y las rutas son los de verdad: por
  eso el CI la repite en Windows (`D-137`).
- La instalación real de una actualización macOS requiere una Release firmada
  y la clave privada; la prueba positiva usa una clave temporal.
