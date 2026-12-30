#!/bin/sh
# Lo que solo se puede probar en un Mac: la ventana de una versión nueva y el
# icono de la app. Uso: sh packaging/macos/selftest.sh
# Abre la ventana unos segundos. Lo usan ci-macos.yml, con cada cambio, y
# packaging-macos.yml, antes de construir el .dmg.
set -eu
cd "$(dirname "$0")/../.."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM

# La ventana se abre, lee las novedades con tildes y símbolos y se cierra sola. El programa
# termina cuando se acaban las peticiones.
ANSWER="$(printf 'update\037v2.10.2\0372.10.1\037## Novedades\036Versión «v» & <b>\037\n' \
  | NEVERRED_DIALOG_TIMEOUT_MS=3000 osascript -l JavaScript packaging/macos/dock.js "$TMP" packaging/i18n/ja.txt "")"
[ "$ANSWER" = later ] || { echo "ERROR: la ventana de una versión nueva responde «${ANSWER}»." >&2; exit 1; }

# El icono se genera, con las esquinas transparentes y el centro opaco.
osascript -l JavaScript packaging/macos/icon.js "$PWD/icon.svg" "$TMP/AppIcon.iconset"
iconutil -c icns "$TMP/AppIcon.iconset" -o "$TMP/AppIcon.icns"
ALPHA="$(osascript -l JavaScript -e "ObjC.import('Cocoa')
  var r = \$.NSBitmapImageRep.imageRepWithContentsOfFile('$TMP/AppIcon.iconset/icon_512x512@2x.png')
  r.colorAtXY(4, 4).alphaComponent + ' ' + r.colorAtXY(512, 512).alphaComponent")"
[ "$ALPHA" = "0 1" ] || { echo "ERROR: opacidad del icono «${ALPHA}», y debe ser «0 1»." >&2; exit 1; }
echo "OK: ventana de una versión nueva e icono"
