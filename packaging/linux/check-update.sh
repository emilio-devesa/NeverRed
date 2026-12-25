#!/bin/sh
# NeverRed — comprobación de actualizaciones en Linux.
# Uso: check-update.sh <dir-app> <dir-datos>
# Salida: 0 = seguir normal; 42 = actualización instalada (salir).
# Diálogo con changelog desplazable (Tkinter); respaldo con zenity o kdialog;
# si no hay entorno gráfico, avisa por consola y sigue.
set -u
APP_DIR="$1"
DATA="$2"
# Funciones comunes (constantes de release, firma, descarga, versiones).
. "$(dirname "$0")/update-common.sh" 2>/dev/null || exit 0

[ "${NEVERRED_NO_UPDATE:-0}" = "1" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0
command -v curl >/dev/null 2>&1 || exit 0

LOCAL="$(cat "$APP_DIR/VERSION" 2>/dev/null || echo 0.0.0)"

# Si la AppImage del usuario no se pudo sustituir (carpeta sin permiso de
# escritura), la versión nueva quedó en la carpeta de datos, ya verificada.
# La antigua le cede el paso en cada apertura, también sin conexión (D-68).
CURRENT="$DATA/.appimage_current"   # línea 1: versión; línea 2: ruta
if [ -f "$CURRENT" ]; then
  CURV="$(sed -n 1p "$CURRENT")"
  CURF="$(sed -n 2p "$CURRENT")"
  if [ -x "$CURF" ] && [ "$(version_newer "$CURV" "$LOCAL")" = "1" ]; then
    ulog "se abre la $CURV descargada (esta AppImage es la $LOCAL)"
    "$CURF" &
    exit 42
  fi
fi

[ -f "$DATA/no_updates" ] && exit 0  # ajuste de la app: no buscar al abrir (U-50)
# Plazo corto: la app no se abre hasta que esto termina.
JSON="$(curl -fsSL --connect-timeout 3 -m 6 "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null)" || exit 0

EVAL="$(printf '%s' "$JSON" | release_eval .AppImage)" || exit 0
REMOTE="$(printf '%s' "$EVAL" | sed -n 1p)"
ASSET="$(printf '%s' "$EVAL" | sed -n 2p)"
ASSET_SIG="$(printf '%s' "$EVAL" | sed -n 3p)"
NOTES="$(printf '%s' "$EVAL" | tail -n +4)"
[ -z "$REMOTE" ] || [ -z "$ASSET" ] && exit 0

mkdir -p "$DATA"

# Protocolo del intercambio (portado de Windows): si un intento anterior
# quedó a medias (.update_pending sin .update_ok), se borra la marca de
# «omitir versión» para que esa versión vuelva a ofertarse. `.update_ok`
# guarda la última versión que arrancó bien.
PEND="$DATA/.update_pending"
OKF="$DATA/.update_ok"
if [ -f "$OKF" ]; then
  rm -f "$PEND"
elif [ -f "$PEND" ]; then
  echo "[neverred] intercambio anterior no concluido: se reofrece $REMOTE" >&2
  rm -f "$DATA/skipped_version" "$PEND"
fi
if is_skipped "$REMOTE"; then exit 0; fi

NEWER="$(version_newer "$REMOTE" "$LOCAL")"
[ "$NEWER" = "1" ] || exit 0

CHOICE=""
# 1) Diálogo propio con changelog desplazable (un Python con Tkinter)
NOTES_FILE="$DATA/release-notes.txt"
printf '%s' "$NOTES" > "$NOTES_FILE"
TK="$(ask_tk "$(dirname "$0")/update-dialog.py" "$REMOTE" "$NOTES_FILE" "$LOCAL")"
case "$TK" in
  install) CHOICE='Instalar' ;;
  skip) mark_skipped "$REMOTE"; exit 0 ;;
  later) exit 0 ;;
esac
# 2) Respaldo con zenity (GNOME) o kdialog (KDE) si hay entorno gráfico:
#    sin python3-tk, el diálogo propio no se puede abrir.
if [ -z "$CHOICE" ]; then
  # Novedades sin el bloque de descarga y recortadas a lo que cabe.
  SHORT="$(printf '%s' "$NOTES" | python3 -c '
import sys
t = sys.stdin.buffer.read().decode("utf-8", "replace")
sys.stdout.write(t.split("## Descargar")[0].strip()[:600])')"
  HEAD="$(msg update_head remote "${REMOTE#v}" local "$LOCAL")."
  SKIP="$(msg skip)"
  GUI="${DISPLAY:-}${WAYLAND_DISPLAY:-}"
  if [ -n "$GUI" ] && command -v zenity >/dev/null 2>&1; then
    # zenity lee el texto como marcado de Pango: un & o un < en las notas
    # lo estropeaban. Se escapan, igual que las barras.
    MARKUP="$(printf '%s\n\n%s' "$HEAD" "$SHORT" | sed 's/\\/\\\\/g; s/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g')"
    CHOICE="$(zenity --question --title="$(msg update_title)" --width=520 \
      --text="$MARKUP" \
      --ok-label="$(msg install)" --cancel-label="$(msg later)" \
      --extra-button="$SKIP" 2>/dev/null; echo "rc=$?")"
    case "$CHOICE" in
      *"$SKIP"*) mark_skipped "$REMOTE"; exit 0 ;;
      *"rc=0"*) ;; # Instalar
      *) exit 0 ;; # Más tarde o cerrado
    esac
  elif [ -n "$GUI" ] && command -v kdialog >/dev/null 2>&1; then
    if kdialog --title "$(msg update_title)" --yes-label "$(msg install)" --no-label "$(msg later)" \
      --yesno "$(printf '%s\n\n%s' "$HEAD" "$SHORT")" 2>/dev/null; then
      CHOICE='Instalar'
    else
      exit 0 # Más tarde o cerrado
    fi
  else
    echo "[neverred] $HEAD https://github.com/$REPO/releases"
    exit 0
  fi
fi

# Descarga la nueva AppImage, verifica su firma y la pone en el sitio de la
# que abrió el usuario ($APPIMAGE lo define el propio formato AppImage): así
# su icono de siempre abre la versión nueva. Se puede sustituir en marcha
# porque el sistema mantiene abierto el archivo antiguo. La anterior se
# guarda hasta comprobar que la nueva arranca.
# A partir de aquí el usuario pidió instalar: si algo falla se le dice y la
# app sigue con la versión actual (U-19). Mismo texto que en Windows.
fallo() { # $1=motivo para update.log
  ulog "$1"
  TEXT="$(failure_text "$REMOTE" "$LOCAL")"
  echo "[neverred] $TEXT" >&2
  ask_notice "$TEXT"
  exit 0
}

# Versión que lleva dentro una AppImage. La extrae el propio formato: no monta
# nada ni abre la app.
inner_version() { # $1=AppImage (ruta absoluta)
  _dir="$(mktemp -d "$DATA/.version.XXXXXX")" || return 0
  (cd "$_dir" && "$1" --appimage-extract VERSION) >/dev/null 2>&1
  cat "$_dir/squashfs-root/VERSION" 2>/dev/null
  rm -rf "$_dir"
}

NEW="$DATA/$(basename "$ASSET")"
download_signed "$ASSET" "$NEW" "$ASSET_SIG" 300 || fallo "no se pudo descargar o verificar la $REMOTE"
chmod +x "$NEW"
# La firma dice que el paquete es nuestro, no cuál es: una versión antigua, con
# su firma auténtica, podría anunciarse como nueva (S-64). Como en macOS y
# Windows, sin la versión anunciada dentro no se instala.
INNER="$(inner_version "$NEW")"
if [ "$INNER" != "${REMOTE#v}" ]; then
  rm -f "$NEW"
  fallo "descarga no verificada (dentro=${INNER:-?} remoto=$REMOTE); se conserva la $LOCAL"
fi
rm -f "$OKF"
printf '%s\n' "$REMOTE" > "$PEND"

RUN="$NEW"
OLD=""
TARGET="${APPIMAGE:-}"
if [ -n "$TARGET" ] && [ -f "$TARGET" ] && [ "$TARGET" != "$NEW" ]; then
  # La copia va primero a la misma carpeta: el cambio de nombre es atómico.
  STAGE="$TARGET.nueva"
  if cp "$NEW" "$STAGE" 2>/dev/null && chmod +x "$STAGE" 2>/dev/null \
     && mv -f "$TARGET" "$TARGET.anterior" 2>/dev/null; then
    if mv -f "$STAGE" "$TARGET" 2>/dev/null; then
      RUN="$TARGET"
      OLD="$TARGET.anterior"
    else
      mv -f "$TARGET.anterior" "$TARGET"
    fi
  fi
  rm -f "$STAGE" 2>/dev/null
fi

if [ -f "$DATA/server.pid" ]; then stop_server "$DATA/server.pid"; fi
sleep 1
"$RUN" &
NPID=$!
sleep 4
if kill -0 "$NPID" 2>/dev/null; then
  if [ -n "$OLD" ]; then
    rm -f "$OLD" "$NEW" "$CURRENT"
    ulog "instalada la $REMOTE en $TARGET"
  else
    printf '%s\n%s\n' "$REMOTE" "$NEW" > "$CURRENT"
    ulog "sin permiso para sustituir la AppImage: la $REMOTE queda en $NEW y se abrirá desde la antigua"
    echo "[neverred] No se ha podido sustituir tu AppImage. La $REMOTE queda en: $NEW" >&2
  fi
  # AppImages de actualizaciones anteriores que ya no usa nadie.
  for f in "$DATA"/NeverRed-*.AppImage; do
    [ "$f" = "$NEW" ] || [ "$f" = "$TARGET" ] || rm -f "$f"
  done
  printf '%s\n' "$REMOTE" > "$OKF"
  rm -f "$PEND"
  exit 42
fi
# La nueva murió al arrancar: se repone la anterior y se volverá a ofrecer.
[ -n "$OLD" ] && mv -f "$OLD" "$TARGET"
rm -f "$PEND" "$NEW"
fallo "la $REMOTE no arrancó; se conserva la $LOCAL"
