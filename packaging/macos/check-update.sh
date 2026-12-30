#!/bin/sh
# NeverRed — comprobación de actualizaciones (solo herramientas de macOS).
# Uso: check-update.sh <dir-MacOS> <dir-datos> <proceso del icono del Dock>
# Salida: 0 = seguir con el arranque normal; 42 = actualización instalada
# (la nueva app ya se ha abierto, hay que salir sin arrancar nada).
set -u
MACOS_DIR="$1"
DATA="$2"
# Funciones comunes (constantes de release, firma, descarga, versiones).
. "$(dirname "$0")/update-common.sh" 2>/dev/null || exit 0

[ "${NEVERRED_NO_UPDATE:-0}" = "1" ] && exit 0
[ -f "$DATA/no_updates" ] && exit 0  # ajuste de la app: no buscar al abrir (U-50)
command -v python3 >/dev/null 2>&1 || exit 0

LOCAL="$(defaults read "$MACOS_DIR/../Info.plist" CFBundleShortVersionString 2>/dev/null || echo 0.0.0)"
# Plazo corto: la app no se abre hasta que esto termina.
JSON="$(curl -fsSL --connect-timeout 3 -m 6 "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null)" || { ulog "sin red (local=$LOCAL)"; exit 0; }

EVAL="$(printf '%s' "$JSON" | release_eval .dmg)" || exit 0
REMOTE="$(printf '%s' "$EVAL" | sed -n 1p)"
ASSET="$(printf '%s' "$EVAL" | sed -n 2p)"
ASSET_SIG="$(printf '%s' "$EVAL" | sed -n 3p)"
NOTES="$(printf '%s' "$EVAL" | tail -n +4)"
[ -z "$REMOTE" ] || [ -z "$ASSET" ] && exit 0

mkdir -p "$DATA"
if is_skipped "$REMOTE"; then # la marca la dejan «Omitir» y una instalación buena
  if [ "${REMOTE#v}" = "$LOCAL" ]; then ulog "ya instalada $REMOTE"; else ulog "omitida $REMOTE (local=$LOCAL)"; fi
  exit 0
fi

NEWER="$(version_newer "$REMOTE" "$LOCAL")"
[ "$NEWER" = "1" ] || { ulog "al día ($LOCAL)"; exit 0; }
ulog "nueva $REMOTE (local=$LOCAL)"

# Diálogo: pregunta separada del changelog (campo con scroll), nativo de
# AppKit. Antes era de Tkinter, pero el Tk del Python de Apple se cierra de
# golpe en macOS recientes. Si falla, se recurre al diálogo simple.
NOTES_FILE="$DATA/release-notes.txt"
printf '%s' "$NOTES" | tr -d '\r' > "$NOTES_FILE"
ulog "notas: ${#NOTES} caracteres"
CHOICE="$(osascript -l JavaScript "$MACOS_DIR/update-dialog.js" "$REMOTE" "$NOTES_FILE" "$LOCAL" \
  "$MACOS_DIR/../Resources/AppIcon.icns" "$MSGS" 2>/dev/null)"
[ -n "$CHOICE" ] && ulog "diálogo: $CHOICE"
if [ -z "$CHOICE" ]; then
  ulog "diálogo sistema"
  # Los textos van como argumentos: AppleScript lee las variables de entorno
  # como Mac Roman y las tildes salían rotas («Versi√≥n»). Recorte a lo que cabe.
  ANSWER="$(osascript -e '
on run argv
set {head, notes, skip, later, install} to items 1 thru 5 of argv
if length of notes > 400 then set notes to text 1 thru 400 of notes
display dialog head & "." & return & return & notes buttons {skip, later, install} default button install cancel button later with title (item 6 of argv) giving up after 120
end run' "$(msg update_head remote "${REMOTE#v}" local "$LOCAL")" "$NOTES" \
    "$(msg skip)" "$(msg later)" "$(msg install)" "$(msg update_title)" 2>/dev/null \
    | sed -n 's/^button returned:\(.*\), gave up:.*/\1/p')"
  case "$ANSWER" in
    "$(msg install)") CHOICE=install ;;
    "$(msg skip)") CHOICE=skip ;;
  esac
fi

case "$CHOICE" in
  skip) mark_skipped "$REMOTE"; ulog "omitida por el usuario: $REMOTE"; exit 0 ;;
  install) ;;
  *) ulog "pospuesta por el usuario: $REMOTE"; exit 0 ;; # Más tarde, abandono o error: seguir normal
esac

# A partir de aquí el usuario pidió instalar: si algo falla se le dice, con
# el aviso del sistema, y la app sigue con la versión actual (U-19).
fallo() { # $1=motivo para update.log
  ulog "$1"
  osascript -e 'on run argv' \
    -e 'display alert (item 1 of argv) message (item 2 of argv) as warning giving up after 120' \
    -e 'end run' "$(msg update_title)" "$(failure_text "$REMOTE" "$LOCAL")" >/dev/null 2>&1 || true
  exit 0
}

# Descarga e instalación silenciosa, luego reabre la app nueva
DMG="$DATA/NeverRed-update.dmg"
if ! download_signed "$ASSET" "$DMG" "$ASSET_SIG" 120; then
  if [ "$DOWNLOAD_ERR" = "signature" ]; then fallo "firma inválida $REMOTE"; else fallo "falló descarga $REMOTE"; fi
fi
# Apple ha relevado estas órdenes de hdiutil por las de diskutil: se usan si un día faltan,
# porque a una app instalada no se le puede cambiar el actualizador sin él (D-158).
MNT="$({ hdiutil attach -nobrowse -readonly "$DMG" || diskutil image attach --nobrowse --readOnly "$DMG"
  } 2>/dev/null | awk -F'\t' '/Volumes/ {print $3; exit}')"
unmount() { hdiutil detach "$MNT" >/dev/null 2>&1 || diskutil eject "$MNT" >/dev/null 2>&1; }
[ -z "$MNT" ] || [ ! -d "$MNT/NeverRed.app" ] && { rm -f "$DMG"; fallo "montaje fallido $REMOTE"; }
# Destino: el bundle que ejecuta este actualizador (respeta dónde lo puso
# el usuario en su día; antes iba fijo a /Applications).
TARGET="$(cd "$MACOS_DIR/../.." && pwd)"
PARENT="$(dirname "$TARGET")"
BASE="$(basename "$TARGET")"
# Restos huérfanos de un intento anterior cuyo proceso murió a mitad de
# swap (el rm -rf por $$ de cada ejecución solo cubre su propio PID).
rm -rf "$PARENT/.$BASE.nuevo."* "$PARENT/.$BASE.viejo."* 2>/dev/null
STAGE="$PARENT/.$BASE.nuevo.$$"
OLD="$PARENT/.$BASE.viejo.$$"

# 1) Copia aparte y verificada. Si algo falla aquí, la app actual no se toca:
#    antes un `rm -rf` previo dejaba al usuario sin aplicación.
rm -rf "$STAGE"
if ! cp -R "$MNT/NeverRed.app" "$STAGE" 2>/dev/null; then
  rm -rf "$STAGE"
  unmount
  rm -f "$DMG"
  fallo "copia fallida (destino=$PARENT); se conserva la versión actual"
fi
STAGED="$(defaults read "$STAGE/Contents/Info.plist" CFBundleShortVersionString 2>/dev/null || echo ?)"
unmount
rm -f "$DMG"
if [ "${REMOTE#v}" != "$STAGED" ]; then
  rm -rf "$STAGE"
  fallo "copia no verificada (copiado=$STAGED remoto=$REMOTE); se conserva la actual"
fi

# 2) Intercambio con vuelta atrás: apartar la vieja, poner la nueva y solo
#    entonces borrar la vieja. Si el segundo paso falla, se restaura.
rm -rf "$OLD"
if ! mv "$TARGET" "$OLD" 2>/dev/null; then
  rm -rf "$STAGE"
  fallo "no se pudo apartar la app actual (¿permisos en $PARENT?)"
fi
if ! mv "$STAGE" "$TARGET" 2>/dev/null; then
  mv "$OLD" "$TARGET" 2>/dev/null
  rm -rf "$STAGE"
  fallo "intercambio fallido; restaurada la versión anterior"
fi
rm -rf "$OLD"
# Refresca Launch Services: sin esto el Finder sigue mostrando la versión
# vieja (misma ruta + mismo identificador = metadatos cacheados).
touch "$TARGET" 2>/dev/null
if /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$TARGET" >/dev/null 2>&1; then
  ulog "Launch Services re-registrado"
else
  ulog "aviso: lsregister falló"
fi
# Solo se marca y reabre si la copia instalada trae la versión esperada
# (si se ejecutaba desde el DMG u otro sitio no escribible, no se finge éxito).
INSTALLED="$(defaults read "$TARGET/Contents/Info.plist" CFBundleShortVersionString 2>/dev/null || echo ?)"
if [ "${REMOTE#v}" != "$INSTALLED" ]; then
  fallo "instalación no verificada (instalado=$INSTALLED remoto=$REMOTE)"
fi
ulog "instalada $REMOTE"
mark_skipped "$REMOTE"
# Detiene el servidor viejo para que la app nueva arranque limpia, y cierra el icono del Dock:
# con él, «open» daría la app por abierta y no arrancaría la nueva (U-94).
if [ -f "$DATA/server.pid" ]; then stop_server "$DATA/server.pid"; fi
[ -z "${3:-}" ] || kill "$3" 2>/dev/null
sleep 1
open "$TARGET"
exit 42
