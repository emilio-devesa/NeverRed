#!/bin/sh
# Construye NeverRed-<versión>-x86_64.AppImage (en CI sobre Ubuntu).
# Uso: ./packaging/linux/build.sh [versión]   (por defecto: último tag sin la v)
set -eu
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if [ "${1:-}" != "" ]; then VERSION="$1";
elif git describe --tags --abbrev=0 >/dev/null 2>&1; then VERSION="$(git describe --tags --abbrev=0 | sed 's/^v//')";
else
  echo "ERROR: no se pudo deducir la versión (¿sin tags git?)." >&2
  echo "Pasa la versión explícita: ./packaging/linux/build.sh X.Y.Z" >&2
  exit 1
fi
# Destino de telemetría: vacío salvo que se indique (ver build.sh de macOS).
NEVERRED_BUILD_SINK="${NEVERRED_BUILD_SINK:-}"
[ -n "$NEVERRED_BUILD_SINK" ] || echo "AVISO: paquete sin destino de telemetría (NEVERRED_BUILD_SINK vacío)." >&2

DIR="$ROOT/dist/linux/NeverRed.AppDir"
rm -rf "$DIR"
mkdir -p "$DIR/app/backend" "$DIR/app/lib"
cp index.html privacidad.html condiciones.html styles.css app.js icon.svg manifest.webmanifest sw.js "$DIR/app/"
cp -R assets "$DIR/app/assets"
cp -R js "$DIR/app/js"
cp lib/contabilidad.js lib/served.js lib/theme.js "$DIR/app/lib/"
cp backend/server.py backend/auth.py backend/config.py backend/market.py \
  backend/demo.py backend/routes_data.py backend/routes_market.py backend/routes_telemetry.py \
  backend/schema.py backend/static.py backend/telemetry.py \
  backend/telemetry_common.py backend/telemetry_forward.py \
  backend/integrity.py backend/money.py backend/validation.py backend/backup.py \
  backend/routes_auth.py backend/ratelimit.py backend/auditlog.py backend/mail.py backend/mail_i18n.py backend/accounts.py backend/secretbox.py "$DIR/app/backend/"
cp packaging/linux/AppRun packaging/linux/check-update.sh "$DIR/"
cp packaging/update-common.sh "$DIR/"
cp -R packaging/i18n "$DIR/i18n"
# Destino de telemetría del build (vacío = local pura; ver build.sh de macOS).
_telemetry_sub() {
  _esc() { printf '%s' "$1" | sed 's/[&\\|]/\\&/g'; }
  sed "s|__NEVERRED_BUILD_SINK__|$(_esc "${NEVERRED_BUILD_SINK:-}")|g; s|__NEVERRED_BUILD_TOKEN__|$(_esc "${NEVERRED_BUILD_TOKEN:-}")|g" \
    "$1" > "$DIR/apprun.tmp" && mv "$DIR/apprun.tmp" "$1"
}
_telemetry_sub "$DIR/AppRun"
cp packaging/update-dialog.py "$DIR/"
cp packaging/linux/NeverRed.desktop "$DIR/"
# Icono PNG para el lanzador (rsvg-convert; si no está, el SVG como respaldo)
if command -v rsvg-convert >/dev/null 2>&1; then
  rsvg-convert -w 256 -h 256 icon.svg -o "$DIR/neverred.png"
  cp "$DIR/neverred.png" "$DIR/.DirIcon"
else
  cp icon.svg "$DIR/.DirIcon"
fi
cp icon.svg "$DIR/neverred.svg"
echo "$VERSION" > "$DIR/VERSION"
chmod +x "$DIR/AppRun" "$DIR/check-update.sh"

TOOL="${APPIMAGETOOL:-./appimagetool}"
# Versión fija + hash: la URL `continuous` era mutable y no se verificaba nada.
APPIMAGETOOL_VERSION="${APPIMAGETOOL_VERSION:-1.9.1}"
APPIMAGETOOL_SHA256="${APPIMAGETOOL_SHA256:-ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0}"
if [ ! -x "$TOOL" ]; then
  echo "Descargando appimagetool $APPIMAGETOOL_VERSION…"
  trap 'rm -f ./appimagetool.tmp' EXIT INT TERM
  curl -fsSL -o ./appimagetool.tmp \
    "https://github.com/AppImage/appimagetool/releases/download/${APPIMAGETOOL_VERSION}/appimagetool-x86_64.AppImage"
  echo "${APPIMAGETOOL_SHA256}  ./appimagetool.tmp" | sha256sum -c -
  mv ./appimagetool.tmp ./appimagetool
  chmod +x ./appimagetool
  trap - EXIT INT TERM
fi
mkdir -p "$ROOT/dist"
ARCH=x86_64 "$TOOL" "$DIR" "$ROOT/dist/NeverRed-$VERSION-x86_64.AppImage"
echo "OK: dist/NeverRed-$VERSION-x86_64.AppImage"
