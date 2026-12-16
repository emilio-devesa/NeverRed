# Publicar una versión

La publicación es manual. No hay CI ni actualizador.

**Lo más importante:** una versión nativa nunca puede ser la «Latest release» de
GitHub. Los actualizadores de la 2.9.1 instalan lo que encuentran ahí.

## 1. Preparar

1. Sube `MARKETING_VERSION` y `CURRENT_PROJECT_VERSION` en `Config/Shared.xcconfig`.
   El segundo aumenta en cada compilación publicada.
2. Completa la entrada de `CHANGELOG.md` y cambia la versión en los enlaces del
   `README.md`.
3. Pasa la comprobación completa y haz el commit:

   ```bash
   scripts/check.sh
   ```

## 2. Generar el DMG

```bash
scripts/build-dmg.sh
```

Compila el último commit, no los cambios a medias, y deja en `build/` el DMG y su
suma SHA-256. Debe indicar la versión y el commit esperados, y si lleva telemetría.

El DMG no está firmado con un certificado de Apple ni notarizado. No lo presentes
como si lo estuviera.

## 3. Probar antes de publicar

Con el DMG recién descargado, en un Mac que no lo haya compilado:

1. macOS bloquea la app, pero **no** dice que esté dañada.
2. **Abrir igualmente** aparece en Ajustes del Sistema → Privacidad y seguridad, y la
   app se abre.
3. Instalada sobre la versión anterior, conserva los datos.

Para repetir la prueba en el Mac que lo ha compilado, marca el DMG como descargado:

```bash
xattr -w com.apple.quarantine "0083;$(printf %x $(date +%s));Safari;$(uuidgen)" build/NeverRed-3.0.0-macOS.dmg
```

En el iPhone, instala desde Xcode sobre la versión anterior y comprueba los datos.

## 4. Publicar en GitHub

La etiqueta es `native-vX.Y.Z`. Las `v*` son de la 2.9.1 y activan sus flujos de
trabajo.

1. Sube la rama y crea un borrador de versión con esa etiqueta sobre el commit del
   DMG.
2. Marca **Set as a pre-release**. No marques **Set as the latest release**.
3. Adjunta el DMG y el archivo `.sha256`.
4. En las notas, copia la entrada del `CHANGELOG.md`, la suma SHA-256 y los pasos de
   instalación del `README.md`.
5. Publica.

## 5. Comprobar después

Debe seguir respondiendo `v2.9.1`:

```bash
curl -s https://api.github.com/repos/emilio-devesa/NeverRed/releases/latest | grep tag_name
```

Si responde otra cosa, edita la versión nueva y márcala como preliminar cuanto
antes. Después descarga el DMG publicado y compara su suma.
