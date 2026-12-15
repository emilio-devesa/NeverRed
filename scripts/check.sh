#!/bin/sh
# Comprobación completa antes de cada commit: estilo, pruebas en Mac y en el
# simulador de iPhone, compilación de publicación y permisos de la app de Mac.
# Sustituye a la CI mientras GitHub no ofrezca una máquina con Xcode 27.3.
#
# Uso: scripts/check.sh
# Otro simulador: NEVERRED_SIMULATOR="iPhone Air" scripts/check.sh
set -eu

cd "$(dirname "$0")/.."
simulator="${NEVERRED_SIMULATOR:-iPhone 18 Pro}"

# Los productos de publicación se generan en una carpeta temporal propia.
build="$(mktemp -d "${TMPDIR:-/tmp}/neverred-check.XXXXXX")"
trap 'rm -rf "${build:?}"' EXIT

step() { printf '\n== %s\n' "$1"; }

step "Estilo"
xcrun swift-format lint --strict --recursive --configuration .swift-format \
  Apps NeverRedKit/Package.swift NeverRedKit/Sources NeverRedKit/Tests

step "Pruebas en Mac"
xcodebuild test -quiet -project NeverRed.xcodeproj -scheme NeverRed-macOS \
  -destination 'platform=macOS,arch=arm64'

step "Pruebas en iPhone ($simulator)"
xcodebuild test -quiet -project NeverRed.xcodeproj -scheme NeverRed-iOS \
  -destination "platform=iOS Simulator,name=$simulator"

step "Compilación de publicación para Mac"
xcodebuild build -quiet -project NeverRed.xcodeproj -scheme NeverRed-macOS \
  -configuration Release -destination 'generic/platform=macOS' \
  -derivedDataPath "$build"

step "Permisos de la app de Mac"
app="$build/Build/Products/Release/NeverRed.app"
codesign --verify --strict "$app"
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

step "Compilación de publicación para iPhone (sin firmar)"
xcodebuild build -quiet -project NeverRed.xcodeproj -scheme NeverRed-iOS \
  -configuration Release -destination 'generic/platform=iOS' \
  CODE_SIGNING_ALLOWED=NO

printf '\nTodo correcto.\n'
