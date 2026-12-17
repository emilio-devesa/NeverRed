#!/bin/sh
# NeverRed — lanzador macOS. Arranca el servidor (o lo reutiliza) y abre la app.
# Sin dependencias: usa el python3 del sistema (solo stdlib) y el navegador.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/../Resources/app"
DATA="$HOME/Library/Application Support/NeverRed"
PORT="${PORT:-8000}"
URL="http://127.0.0.1:$PORT"
PIDF="$DATA/server.pid"
mkdir -p "$DATA"

# ¿Responde NeverRed? Cualquier otro programa puede contestar en ese puerto.
salud() {
  curl -sf --max-time 2 "$URL/api/health" 2>/dev/null | grep -q '"build"'
}
avisa() {  # $1: título; $2: texto
  echo "[neverred] $1. $2" >&2
  osascript -e 'on run argv' -e 'display alert (item 1 of argv) message (item 2 of argv)' \
    -e 'end run' "$1" "$2" >/dev/null 2>&1 || true
}

# Actualizaciones: si instala una nueva, ya reabre la app y salimos
if [ -x "$HERE/check-update.sh" ]; then
  UPD=0
  "$HERE/check-update.sh" "$HERE" "$DATA" || UPD=$?
  if [ "$UPD" -eq 42 ]; then exit 0; fi
fi

if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null \
   && salud; then
  /usr/bin/open "$URL"  # ya estaba en marcha: solo abre el navegador
  exit 0
fi
# Pidfile rancio (p. ej. tras el autoapagado por inactividad): si el proceso
# ya no existe, se elimina para no arrastrar estado muerto al arranque.
if [ -f "$PIDF" ] && ! kill -0 "$(cat "$PIDF")" 2>/dev/null; then
  rm -f "$PIDF"
fi

if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=/usr/bin/python3; fi
# En un Mac sin las herramientas de desarrollo, /usr/bin/python3 existe pero no
# funciona: sin esta prueba la app se cerraba sin decir nada (W-11).
if ! "$PY" -c 'import sqlite3, ssl' >/dev/null 2>&1; then
  avisa "NeverRed necesita Python 3" "Instálalo desde python.org o escribe en Terminal: xcode-select --install. Después vuelve a abrir NeverRed."
  exit 1
fi
export NEVERRED_DB="$DATA/neverred.db" HOST=127.0.0.1 PORT="$PORT"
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
# Al salir de la app (Dock → Salir) se detiene el servidor: sin actividad oculta.
trap 'kill $SRV 2>/dev/null; rm -f "$PIDF"; exit 0' TERM INT
i=0
while [ $i -lt 20 ]; do
  salud && break
  kill -0 $SRV 2>/dev/null || break
  sleep 0.5; i=$((i + 1))
done
if ! salud; then
  kill $SRV 2>/dev/null; rm -f "$PIDF"
  avisa "NeverRed no ha podido arrancar" "Puede que otro programa esté usando el puerto $PORT. Ciérralo y vuelve a abrir NeverRed. Detalles: $DATA/server.log"
  exit 1
fi
/usr/bin/open "$URL"
wait $SRV
