#!/bin/sh
# NeverRed — lanzador macOS. Arranca el servidor (o lo reutiliza) y abre la app.
# Sin dependencias: usa el python3 del sistema (solo stdlib) y el navegador.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/../Resources/app"
DATA="$HOME/Library/Application Support/NeverRed"
PIDF="$DATA/server.pid"
mkdir -p "$DATA"
. "$HERE/update-common.sh"
server_alive "$PIDF" || rm -f "$PIDF" "$DATA/server.port"  # de un arranque anterior que ya terminó

avisa() {  # $1: título; $2: texto
  echo "[neverred] $1. $2" >&2
  osascript -e 'on run argv' -e 'display alert (item 1 of argv) message (item 2 of argv)' \
    -e 'end run' "$1" "$2" >/dev/null 2>&1 || true
}

# El icono del Dock (U-94). Va lo primero: macOS da el nombre y el icono de la app al primer
# programa con ventanas que ella abre, y se los quedaba el aviso de una versión nueva. Al salir
# desde él (0) o con «Forzar salida» (137) termina todo esto. Si falla, la app sigue sin icono.
( trap 'kill $! 2>/dev/null; exit' TERM
  osascript -l JavaScript "$HERE/dock.js" "$DATA" "$MSGS" >/dev/null 2>&1 &
  wait $!
  case $? in 0|137) kill $$ ;; esac ) &
DOCK=$!
SRV=
# Al salir se cierran también el icono y el servidor: sin actividad oculta.
trap 'kill $DOCK 2>/dev/null; [ -z "$SRV" ] || { kill $SRV 2>/dev/null; rm -f "$PIDF"; }' EXIT
trap 'exit 0' TERM INT

# Actualizaciones: si instala una nueva, ya reabre la app y salimos
if [ -x "$HERE/check-update.sh" ]; then
  UPD=0
  "$HERE/check-update.sh" "$HERE" "$DATA" $DOCK || UPD=$?
  if [ "$UPD" -eq 42 ]; then exit 0; fi
fi

if server_alive "$PIDF" && server_wait; then
  /usr/bin/open "$URL"  # ya estaba en marcha: solo abre el navegador
  exit 0
fi
rm -f "$PIDF" "$DATA/server.port"

if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=/usr/bin/python3; fi
# En un Mac sin las herramientas de desarrollo, /usr/bin/python3 existe pero no
# funciona: sin esta prueba la app se cerraba sin decir nada (W-11).
if ! "$PY" -c 'import sqlite3, ssl' >/dev/null 2>&1; then
  avisa "$(msg python_title)" "$(msg python_macos)"
  exit 1
fi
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
"$PY" "$RES/backend/server.py" >"$DATA/server.log" 2>&1 &
SRV=$!
echo $SRV > "$PIDF"
if ! server_wait; then
  kill $SRV 2>/dev/null; rm -f "$PIDF"
  avisa "$(msg start_title)" "$(msg start_text port "${PORT:-8000-8009}" log "$DATA/server.log")"
  exit 1
fi
/usr/bin/open "$URL"
wait $SRV
