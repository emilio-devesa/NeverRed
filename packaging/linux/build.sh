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
cp LICENSE AVISOS.md "$DIR/app/"
cp -R assets "$DIR/app/assets"
cp -R js "$DIR/app/js"
cp lib/contabilidad.js lib/served.js lib/theme.js "$DIR/app/lib/"
cp backend/server.py backend/auth.py backend/config.py backend/market.py \
  backend/demo.py backend/routes_data.py backend/routes_market.py backend/routes_telemetry.py \
  backend/schema.py backend/static.py backend/telemetry.py \
  backend/telemetry_common.py backend/telemetry_forward.py \
  backend/integrity.py backend/money.py backend/validation.py backend/backup.py \
  backend/routes_auth.py backend/ratelimit.py backend/auditlog.py backend/mail.py backend/mail_i18n.py backend/accounts.py backend/secretbox.py \
  backend/twofactor.py backend/routes_twofactor.py backend/routes_admin.py "$DIR/app/backend/"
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

# Versión fija + hash: las URL `continuous` cambian sin avisar. El runtime es lo
# primero que se ejecuta al abrir el AppImage; si no se le da, appimagetool se
# baja el de `continuous` sin comprobarlo (D-122). Dependabot no avisa de estos
# dos: se miran a mano antes de publicar (docs/ops/releases.md).
APPIMAGETOOL_VERSION="${APPIMAGETOOL_VERSION:-1.9.1}"
APPIMAGETOOL_SHA256="${APPIMAGETOOL_SHA256:-ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0}"
APPIMAGE_RUNTIME_VERSION="${APPIMAGE_RUNTIME_VERSION:-20251108}"
APPIMAGE_RUNTIME_SHA256="${APPIMAGE_RUNTIME_SHA256:-2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d}"
fijado() { # $1=fichero, $2=sha256, $3=url: lo baja si no está o es otro
  if echo "$2  $1" | sha256sum -c - >/dev/null 2>&1; then return 0; fi
  echo "Descargando $3"
  curl -fsSL -o "$1.tmp" "$3"
  echo "$2  $1.tmp" | sha256sum -c -
  chmod +x "$1.tmp"
  mv "$1.tmp" "$1"
}
trap 'rm -f ./appimagetool.tmp ./appimage-runtime.tmp' EXIT INT TERM
TOOL="${APPIMAGETOOL:-}"
if [ -z "$TOOL" ]; then
  TOOL=./appimagetool
  fijado "$TOOL" "$APPIMAGETOOL_SHA256" \
    "https://github.com/AppImage/appimagetool/releases/download/${APPIMAGETOOL_VERSION}/appimagetool-x86_64.AppImage"
fi
fijado ./appimage-runtime "$APPIMAGE_RUNTIME_SHA256" \
  "https://github.com/AppImage/type2-runtime/releases/download/${APPIMAGE_RUNTIME_VERSION}/runtime-x86_64"
mkdir -p "$ROOT/dist"
ARCH=x86_64 "$TOOL" --runtime-file ./appimage-runtime "$DIR" "$ROOT/dist/NeverRed-$VERSION-x86_64.AppImage"
echo "OK: dist/NeverRed-$VERSION-x86_64.AppImage"
