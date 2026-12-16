#!/bin/sh
# Comprueba la firma y los permisos de una app de Mac ya compilada.
#
# Uso: scripts/verify-mac-app.sh <ruta de NeverRed.app>
set -eu

app="$1"
codesign --verify --deep --strict "$app"

# Uno por línea y ordenados: plutil no los devuelve siempre en el mismo orden.
granted="$(codesign -d --entitlements - --xml "$app" 2>/dev/null |
  plutil -convert json -o - - | tr -d '{}' | tr ',' '\n' | sort)"
# Solo el aislamiento, los archivos que elige el usuario y conexiones salientes.
expected='"com.apple.security.app-sandbox":true
"com.apple.security.files.user-selected.read-write":true
"com.apple.security.network.client":true'
if [ "$granted" != "$expected" ]; then
  printf 'Permisos inesperados: %s\n' "$granted" >&2
  exit 1
fi
