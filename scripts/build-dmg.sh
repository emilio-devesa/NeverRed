#!/bin/sh
# Genera el DMG para publicar y su suma SHA-256, en build/. No publica nada.
#
# Uso: scripts/build-dmg.sh [commit]
# Compila el commit indicado, o el último, y no lo que haya a medias en la
# carpeta de trabajo: así se puede saber qué contiene una versión publicada.
# Solo añade Config/Telemetry.local.xcconfig, que Git ignora.
#
# La app va firmada sin identidad (ad hoc) y sin notarizar: macOS la bloquea
# hasta que el usuario la autoriza.
set -eu

cd "$(dirname "$0")/.."
root="$PWD"
commit="$(git rev-parse --verify "${1:-HEAD}^{commit}")"

work="$(mktemp -d "${TMPDIR:-/tmp}/neverred-dmg.XXXXXX")"
mount="$work/montado"
cleanup() {
  if [ -d "$mount" ]; then hdiutil detach "$mount" -quiet || true; fi
  rm -rf "${work:?}"
}
trap cleanup EXIT

step() { printf '\n== %s\n' "$1"; }
fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

source="$work/codigo"
mkdir "$source"
git archive "$commit" | tar -x -C "$source"
if [ -f Config/Telemetry.local.xcconfig ]; then
  cp Config/Telemetry.local.xcconfig "$source/Config/"
fi
cd "$source"

step "Compilación"
# «archive» quita los símbolos de depuración, que llevan rutas de este equipo.
xcodebuild archive -quiet -project NeverRed.xcodeproj -scheme NeverRed-macOS \
  -configuration Release -destination 'generic/platform=macOS' \
  -derivedDataPath "$work/datos" -archivePath "$work/NeverRed.xcarchive"
app="$work/NeverRed.xcarchive/Products/Applications/NeverRed.app"

step "Comprobación de la app"
scripts/verify-mac-app.sh "$app"
if LC_ALL=C grep -rqaF -e "$HOME" -e "$work" "$app"; then
  fail "La app contiene rutas de este equipo."
fi
if LC_ALL=C grep -rqaF 'NEVERRED_TEST_' "$app"; then
  fail "La app contiene opciones que son solo para pruebas."
fi
info() { plutil -extract "$1" raw "$app/Contents/Info.plist"; }
version="$(info CFBundleShortVersionString)"
# El destino se puede leer en la app, pero no hace falta enseñarlo aquí.
if [ -n "$(info NeverRedTelemetryHost)" ]; then
  telemetry="sí, desactivada hasta que el usuario la acepte"
else
  telemetry="no: falta Config/Telemetry.local.xcconfig"
fi

step "DMG"
mkdir "$work/contenido"
ditto "$app" "$work/contenido/NeverRed.app"
ln -s /Applications "$work/contenido/Aplicaciones"
name="NeverRed-$version-macOS.dmg"
hdiutil create -quiet -volname "NeverRed $version" -srcfolder "$work/contenido" \
  -fs HFS+ -format UDZO "$work/$name"

step "Comprobación del DMG"
hdiutil verify -quiet "$work/$name"
mkdir "$mount"
hdiutil attach "$work/$name" -quiet -readonly -nobrowse -mountpoint "$mount"
scripts/verify-mac-app.sh "$mount/NeverRed.app"
diff -r "$app" "$mount/NeverRed.app"
hdiutil detach "$mount" -quiet
rmdir "$mount"

mkdir -p "$root/build"
cd "$root/build"
mv "$work/$name" "$name"
shasum -a 256 "$name" >"$name.sha256"

printf '\nDMG:         %s\n' "$root/build/$name"
printf 'SHA-256:     %s\n' "$(cut -d ' ' -f 1 "$name.sha256")"
printf 'Versión:     %s (%s)\n' "$version" "$(info CFBundleVersion)"
printf 'Commit:      %s\n' "$(git rev-parse --short "$commit")"
printf 'Telemetría:  %s\n' "$telemetry"
