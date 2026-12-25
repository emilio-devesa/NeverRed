#!/bin/sh
# Lo que solo se puede probar en un Mac: el diálogo nativo de actualización y el
# icono de la app. Uso: sh packaging/macos/selftest.sh
# Abre el diálogo unos segundos. Lo usan ci-macos.yml, con cada cambio, y
# packaging-macos.yml, antes de construir el .dmg.
set -eu
cd "$(dirname "$0")/../.."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM

# El diálogo se abre, lee las notas con tildes y símbolos y se cierra solo.
printf '## Novedades\nVersión «v» & <b>\n' > "$TMP/notas.txt"
ANSWER="$(NEVERRED_DIALOG_TIMEOUT_MS=3000 osascript -l JavaScript \
  packaging/macos/update-dialog.js v2.10.2 "$TMP/notas.txt" 2.10.1 "" packaging/i18n/ja.txt)"
[ "$ANSWER" = later ] || { echo "ERROR: el diálogo de actualización responde «${ANSWER}»." >&2; exit 1; }

# El icono se genera, con las esquinas transparentes y el centro opaco.
osascript -l JavaScript packaging/macos/icon.js "$PWD/icon.svg" "$TMP/AppIcon.iconset"
iconutil -c icns "$TMP/AppIcon.iconset" -o "$TMP/AppIcon.icns"
ALPHA="$(osascript -l JavaScript -e "ObjC.import('Cocoa')
  var r = \$.NSBitmapImageRep.imageRepWithContentsOfFile('$TMP/AppIcon.iconset/icon_512x512@2x.png')
  r.colorAtXY(4, 4).alphaComponent + ' ' + r.colorAtXY(512, 512).alphaComponent")"
[ "$ALPHA" = "0 1" ] || { echo "ERROR: opacidad del icono «${ALPHA}», y debe ser «0 1»." >&2; exit 1; }
echo "OK: diálogo de actualización e icono"
