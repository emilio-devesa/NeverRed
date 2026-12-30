#!/bin/sh
# Construye NeverRed.app + NeverRed-macOS-<versión>.dmg solo con herramientas de macOS.
# Uso: ./packaging/macos/build.sh [versión] [sufijo]   (p. ej. 1.2.0 -arm64)
# Por defecto: último tag git sin la v, sin sufijo.
set -eu
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if [ "${1:-}" != "" ]; then VERSION="$1";
elif git describe --tags --abbrev=0 >/dev/null 2>&1; then VERSION="$(git describe --tags --abbrev=0 | sed 's/^v//')";
else
  echo "ERROR: no se pudo deducir la versión (¿sin tags git?)." >&2
  echo "Pasa la versión explícita: ./packaging/macos/build.sh X.Y.Z" >&2
  exit 1
fi
SUFFIX="${2:-}"
DMG="NeverRed-macOS-$VERSION$SUFFIX.dmg"
# Destino de telemetría de los paquetes: vacío salvo que se indique al compilar
# (S-21). Las versiones oficiales lo reciben en NEVERRED_BUILD_SINK.
NEVERRED_BUILD_SINK="${NEVERRED_BUILD_SINK:-}"
[ -n "$NEVERRED_BUILD_SINK" ] || echo "AVISO: paquete sin destino de telemetría (NEVERRED_BUILD_SINK vacío)." >&2

STAGE="$ROOT/dist/macos"
APP="$STAGE/NeverRed.app"
RES="$APP/Contents/Resources/app"
rm -rf "$STAGE"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$RES/backend" "$RES/lib"

# Ficheros de la app (solo lo necesario para correr)
cp index.html privacidad.html condiciones.html styles.css app.js icon.svg manifest.webmanifest sw.js "$RES/"
cp LICENSE AVISOS.md "$RES/"
cp -R assets "$RES/assets"
cp -R js "$RES/js"
cp lib/contabilidad.js lib/served.js lib/theme.js "$RES/lib/"
cp backend/server.py backend/auth.py backend/config.py backend/market.py \
  backend/demo.py backend/routes_data.py backend/routes_market.py backend/routes_telemetry.py \
  backend/schema.py backend/static.py backend/telemetry.py \
  backend/telemetry_common.py backend/telemetry_forward.py \
  backend/integrity.py backend/money.py backend/validation.py backend/backup.py \
  backend/routes_auth.py backend/ratelimit.py backend/auditlog.py backend/mail.py backend/mail_i18n.py backend/accounts.py backend/secretbox.py \
  backend/twofactor.py backend/routes_twofactor.py backend/routes_admin.py "$RES/backend/"
cp packaging/macos/Launcher.sh "$APP/Contents/MacOS/NeverRed"
# Destino de telemetría del build (vacío = local pura). El coordinador lo
# rellena con NEVERRED_BUILD_SINK / NEVERRED_BUILD_TOKEN para builds beta.
_telemetry_sub() {
  _esc() { printf '%s' "$1" | sed 's/[&\\|]/\\&/g'; }
  sed "s|__NEVERRED_BUILD_SINK__|$(_esc "${NEVERRED_BUILD_SINK:-}")|g; s|__NEVERRED_BUILD_TOKEN__|$(_esc "${NEVERRED_BUILD_TOKEN:-}")|g" \
    "$1" > "$STAGE/launcher.tmp" && mv "$STAGE/launcher.tmp" "$1"
}
_telemetry_sub "$APP/Contents/MacOS/NeverRed"
cp packaging/macos/check-update.sh "$APP/Contents/MacOS/check-update.sh"
cp packaging/update-common.sh "$APP/Contents/MacOS/update-common.sh"
cp -R packaging/i18n "$APP/Contents/MacOS/i18n"
cp packaging/macos/dock.js "$APP/Contents/MacOS/dock.js"
chmod +x "$APP/Contents/MacOS/NeverRed" "$APP/Contents/MacOS/check-update.sh"

# Icono .icns a partir del SVG (AppKit + iconutil, todo de serie): fondo
# transparente y la retícula de los iconos de macOS (packaging/macos/icon.js).
ICONSET="$STAGE/AppIcon.iconset"
if osascript -l JavaScript packaging/macos/icon.js "$PWD/icon.svg" "$ICONSET" >/dev/null &&
   iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"; then
  rm -rf "$ICONSET"
  ICONKEY="  <key>CFBundleIconFile</key><string>AppIcon</string>"
else
  echo "Aviso: no se pudo generar el icono, se sigue sin él."
  ICONKEY=""
fi

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>NeverRed</string>
  <key>CFBundleIdentifier</key><string>com.neverred.app</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleExecutable</key><string>NeverRed</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
$ICONKEY
</dict></plist>
PLIST

# Sin firma de bundle a propósito (paridad 2.3.3): en macOS actual, un
# sello ad-hoc válido deja la evaluación sin autoridad ("dañado" sin
# apelación); sin firmar, Gatekeeper dice "desarrollador no identificado"
# con "Abrir igualmente". La confianza del update la da la firma .sig
# separada (Ed25519), no el codesign. Solo limpieza de xattrs.
xattr -cr "$APP" 2>/dev/null || true
if [ -e "$APP/Contents/_CodeSignature" ]; then
  echo "Error: ha aparecido un _CodeSignature inesperado." >&2
  exit 1
fi

# DMG arrastrable (app + enlace a Aplicaciones)
ln -s /Applications "$STAGE/Aplicaciones"
mkdir -p "$ROOT/dist"
hdiutil create -volname NeverRed -srcfolder "$STAGE" -ov -format UDZO \
  "$ROOT/dist/$DMG" >/dev/null
rm "$STAGE/Aplicaciones"
echo "OK: dist/$DMG"
