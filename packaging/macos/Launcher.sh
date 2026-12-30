#!/bin/sh
# NeverRed — lanzador macOS. Arranca el servidor (o lo reutiliza) y abre la app.
# Sin dependencias: usa el python3 que haya (solo stdlib) y el navegador.
set -u
# macOS 26 y anteriores toman por programa de Intel una app cuyo ejecutable es un guion y la abren
# con Rosetta. El Info.plist les dice que no, pero en macOS 15 no vale para quien ya la había
# abierto con una versión sin ese dato: se vuelve a abrir sola, nativa (D-162).
[ "$(sysctl -n sysctl.proc_translated 2>/dev/null)" = 1 ] && exec arch -arm64 /bin/sh "$0" "$@"
HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/../Resources/app"
DATA="$HOME/Library/Application Support/NeverRed"
PIDF="$DATA/server.pid"
mkdir -p "$DATA"
. "$HERE/update-common.sh"
server_alive "$PIDF" || rm -f "$PIDF" "$DATA/server.port"  # de un arranque anterior que ya terminó

avisa() {  # $1: título; $2: texto
  echo "[neverred] $1. $2" >&2
  notice_macos "$1" "$2" 3600
}

# El icono del Dock y las ventanas (U-94, U-95). Va lo primero: macOS da el nombre y el icono de
# la app al primer programa con ventanas que ella abre. Se le pide una por el descriptor 3 y
# contesta por el 4 (ask_dock). Al salir desde él (0) o con «Forzar salida» (143, y 137 desde el
# Monitor de Actividad) termina todo esto, y a quien esperase una respuesta le llega «más tarde».
# Si falla, la app sigue sin icono.
# El «cat» es para que se cierre si algo mata a este proceso: osascript no se entera de que se
# acaba la entrada si la lee de un FIFO.
DOCK=
if PIPES="$(mktemp -d)" && mkfifo "$PIPES/in" "$PIPES/out"; then
  cat "$PIPES/in" | {
    exec 5<&0  # a lo que va con «&» el shell le quita la entrada
    trap 'kill $! 2>/dev/null; exit' TERM
    osascript -l JavaScript "$HERE/dock.js" "$DATA" "$MSGS" "$HERE/../Resources/AppIcon.icns" \
      <&5 2>/dev/null &
    wait $!
    case $? in 0|137|143) echo later; kill $$ ;; esac
  } >"$PIPES/out" &
  DOCK=$!
  exec 4<"$PIPES/out" 3>"$PIPES/in"
  rm -rf "$PIPES"
fi
SRV=
# Al salir se cierran también el icono y el servidor: sin actividad oculta.
trap 'kill $DOCK 2>/dev/null; [ -z "$SRV" ] || { kill $SRV 2>/dev/null; rm -f "$PIDF"; }' EXIT
trap 'exit 0' TERM INT

# El Python de Apple necesita sus herramientas de desarrollo: sin ellas existe, pero solo propone
# instalarlas (W-11), así que se prueba el último. Los otros son los de python.org y Homebrew, que
# el Finder no pone en el PATH: la app decía que faltaba Python recién instalado (D-163).
elige_python() {
  for PY in $(xcode-select -p >/dev/null 2>&1 && echo python3) \
    /usr/local/bin/python3 /opt/homebrew/bin/python3 python3; do
    "$PY" -c 'import sqlite3, ssl, sys; sys.exit(sys.version_info < (3, 7))' >/dev/null 2>&1 && return
  done
  return 1
}
if ! elige_python; then
  avisa "$(msg python_title)" "$(msg python_macos)"
  exit 1
fi
# El de python.org viene sin certificados raíz: se le dan los de macOS.
case $PY in /*) export SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/cert.pem}" ;; esac

# Actualizaciones: si instala una nueva, ya reabre la app y salimos
if [ -x "$HERE/check-update.sh" ]; then
  UPD=0
  "$HERE/check-update.sh" "$HERE" "$DATA" "$PY" $DOCK || UPD=$?
  if [ "$UPD" -eq 42 ]; then exit 0; fi
fi

if server_alive "$PIDF" && server_wait; then
  /usr/bin/open "$URL"  # ya estaba en marcha: solo abre el navegador
  exit 0
fi
rm -f "$PIDF" "$DATA/server.port"

export NEVERRED_DB="$DATA/neverred.db" NEVERRED_DESKTOP_DIR="$DATA" HOST=127.0.0.1
# Telemetría: destino por defecto inyectado al construir el paquete. En el
# primer arranque se escribe telemetry.conf junto a los datos para que el
# destino quede visible y editable. Prioridad: entorno > telemetry.conf >
# defecto del build. Sin destino: local pura, nada sale de este equipo.
_SINK_DEF="__NEVERRED_BUILD_SINK__"
_TOKEN_DEF="__NEVERRED_BUILD_TOKEN__"
case "$_SINK_DEF" in __*) _SINK_DEF="";; esac
case "$_TOKEN_DEF" in __*) _TOKEN_DEF="";; esac
if [ ! -f "$DATA/telemetry.conf" ]; then
  (
    # Puede contener el token de telemetría del build: crear 0600 desde el
    # principio, sin ventana con permisos heredados (0644 con umask 022).
    umask 077
    {
      echo "# Destino de telemetría (opcional). Sin destino, nada sale de este equipo."
      echo "# Prioridad: entorno > este fichero > defecto del build."
      if [ -n "$_SINK_DEF" ]; then echo "NEVERRED_TELEMETRY_SINK=$_SINK_DEF"; else echo "#NEVERRED_TELEMETRY_SINK=https://..."; fi
      if [ -n "$_TOKEN_DEF" ]; then echo "NEVERRED_TELEMETRY_TOKEN=$_TOKEN_DEF"; else echo "#NEVERRED_TELEMETRY_TOKEN=..."; fi
    } > "$DATA/telemetry.conf"
  )
fi
# Repara también ficheros creados por versiones anteriores (0644).
chmod 600 "$DATA/telemetry.conf" 2>/dev/null || true
if [ -z "${NEVERRED_TELEMETRY_SINK:-}" ] && [ -f "$DATA/telemetry.conf" ]; then
  # Una línea vacía (NEVERRED_TELEMETRY_SINK=) quita el destino del build;
  # sin la línea se usa ese destino (S-37).
  if grep -q '^NEVERRED_TELEMETRY_SINK=' "$DATA/telemetry.conf"; then
    NEVERRED_TELEMETRY_SINK="$(sed -n 's/^NEVERRED_TELEMETRY_SINK=//p' "$DATA/telemetry.conf" | head -1)"
  else
    NEVERRED_TELEMETRY_SINK="$_SINK_DEF"
  fi
  export NEVERRED_TELEMETRY_SINK
fi
if [ -z "${NEVERRED_TELEMETRY_TOKEN:-}" ] && [ -f "$DATA/telemetry.conf" ]; then
  NEVERRED_TELEMETRY_TOKEN="$(sed -n 's/^NEVERRED_TELEMETRY_TOKEN=//p' "$DATA/telemetry.conf" | head -1)"
  : "${NEVERRED_TELEMETRY_TOKEN:=$_TOKEN_DEF}"
  export NEVERRED_TELEMETRY_TOKEN
fi
export NEVERRED_QUIT_WHEN_IDLE=1 NEVERRED_IDLE_TIMEOUT=20
"$PY" "$RES/backend/server.py" >"$DATA/server.log" 2>&1 3>&- 4<&- &
SRV=$!
echo $SRV > "$PIDF"
if ! server_wait; then
  kill $SRV 2>/dev/null; rm -f "$PIDF"
  avisa "$(msg start_title)" "$(msg start_text port "${PORT:-8000-8009}" log "$DATA/server.log")"
  exit 1
fi
/usr/bin/open "$URL"
wait $SRV
