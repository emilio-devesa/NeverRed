#!/bin/sh
# NeverRed — utilidades comunes de los lanzadores y actualizadores de macOS y Linux.
# Se copia junto a ellos dentro del paquete, con i18n/. No se ejecuta suelto.
# Requiere que DATA esté definido antes de cargarlo.

REPO="emilio-devesa/NeverRed"
# Clave pública de release: solo se instala lo firmado con su privada
# (packaging/release-key, fuera del repo). Sin firma válida no hay update.
RELEASE_PUBKEY="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBXSqPW7x7HSHNj8akFRTv2dX7dUq1ZGnxwO5x3yRkCM"
SIGN_ID="neverred-release"
SIGN_NS="neverred-update"
PY=python3  # en macOS puede ser otro: lo elige Launcher.sh (D-163)

# Idioma de las ventanas (U-51): el del sistema, si está en i18n/, o español, como la
# app. En macOS no hay LANG cuando se abre con doble clic.
I18N="$(dirname "$0")/i18n"
system_lang() {
  for _l in $({ echo "${LANGUAGE:-} ${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}"
                defaults read -g AppleLanguages 2>/dev/null; } | tr ':"(),' ' '); do
    _l="${_l%%[-_.@]*}"  # sin la región: «pt_BR.UTF-8», «zh-Hans-CN»
    if [ -f "$I18N/$_l.txt" ]; then echo "$_l"; return; fi
  done
  echo es
}
MSGS="$I18N/$(system_lang).txt"

# Texto de una clave, con sus huecos {…} rellenos: msg clave [hueco valor]…
msg() {
  _t="$(printf '%b' "$(sed -n "s/^$1=//p" "$MSGS")")"
  shift
  while [ $# -ge 2 ]; do
    _k="{$1}"
    case "$_t" in *"$_k"*) _t="${_t%%$_k*}$2${_t#*$_k}" ;; esac
    shift 2
  done
  printf '%s' "$_t"
}

# Diario de a bordo: cada arranque del actualizador deja rastro (la 2.3.3
# enseñó que un actualizador silencioso es imposible de diagnosticar).
ulog() {
  [ -n "${DATA:-}" ] || return 0
  mkdir -p "$DATA" 2>/dev/null
  printf '%s %s\n' "$(date '+%F %T')" "$*" >>"$DATA/update.log" 2>/dev/null
  tail -n 200 "$DATA/update.log" 2>/dev/null > "$DATA/update.log.tmp" \
    && mv "$DATA/update.log.tmp" "$DATA/update.log" 2>/dev/null
}

# ¿Sigue en marcha el servidor de ese pidfile? Uno rancio podría apuntar a otro
# programa, porque los números de proceso se reutilizan.
server_alive() { # $1=pidfile
  PID="$(cat "$1" 2>/dev/null)"
  case "$PID" in ''|*[!0-9]*) return 1 ;; esac
  ps -p "$PID" -o command= 2>/dev/null | grep -q 'server\.py'
}

stop_server() { # $1=pidfile
  [ -f "$1" ] || return 1
  if server_alive "$1"; then kill "$PID" 2>/dev/null; fi
  rm -f "$1"
}

# Espera a que responda el servidor de estos datos y deja su dirección en URL. El
# puerto lo elige él, porque el 8000 puede estar ocupado, y lo escribe en server.port
# (U-47). Preguntar solo al 8000 abría el NeverRed de otra persona del mismo equipo
# (D-133), o cualquier otro programa (D-77).
server_wait() {
  _i=0
  while [ $_i -lt 20 ]; do
    _port="$(cat "$DATA/server.port" 2>/dev/null)"
    URL="http://127.0.0.1:$_port"
    if [ -n "$_port" ] && curl -sf --max-time 2 "$URL/api/health" 2>/dev/null \
        | grep -q '"build"'; then return 0; fi
    # Basta con que exista: recién lanzado, ps aún no dice que es server.py (D-139).
    kill -0 "$(cat "$DATA/server.pid" 2>/dev/null)" 2>/dev/null || return 1
    sleep 0.5; _i=$((_i + 1))
  done
  return 1
}

verify_sig() { # $1=fichero $2=url-de-su-.sig — 0=válido, 1=rechazado
  [ -n "${2:-}" ] || return 1
  command -v ssh-keygen >/dev/null 2>&1 || return 1
  SIG="$DATA/.$(basename "$1").sig"
  curl -fsSL -m 60 -o "$SIG" "$2" 2>/dev/null || { rm -f "$SIG"; return 1; }
  ALLOW="$DATA/.allowed_signers"
  printf '%s %s\n' "$SIGN_ID" "$RELEASE_PUBKEY" > "$ALLOW"
  chmod 600 "$ALLOW"
  if ssh-keygen -Y verify -f "$ALLOW" -I "$SIGN_ID" -n "$SIGN_NS" \
      -s "$SIG" < "$1" >/dev/null 2>&1; then
    rm -f "$SIG" "$ALLOW"
    return 0
  fi
  rm -f "$SIG" "$ALLOW"
  return 1
}

# JSON de la última release → tag, URL del activo y URL de su .sig, notas
# en texto llano (sin Markdown). $1 = sufijo del activo (.dmg o .AppImage).
# Lee el JSON por stdin. plain_notes es la misma que en update_run.py.
release_eval() {
  RELEASE_SUFFIX="$1" "$PY" -c '
import json, os, re, sys

def plain_notes(md, limit=1500):
    """Notas de la release (Markdown) en texto llano para los diálogos."""
    md = re.split(r"(?m)^##\s*Descargar", md.replace("\r\n", "\n").replace("\r", "\n"))[0]
    out, joinable, code = [], False, False
    for line in md.split("\n"):
        s = line.strip()
        if s.startswith("```"):
            code, joinable = not code, False
            continue
        if not s:
            if out and out[-1]:
                out.append("")
            joinable = False
            continue
        item = re.match(r"[-*+]\s+", s)
        if code:
            out.append(line.rstrip())
        elif s.startswith("#"):
            out += [s.lstrip("#").strip(), ""]
            joinable = False
        elif item:
            out.append("\u2022 " + s[item.end():])
            joinable = True
        elif joinable:
            out[-1] += " " + s
        else:
            out.append(s)
            joinable = True
    text = "\n".join(out).strip()
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]*)`", r"\1", text).replace("**", "").replace("__", "")
    text = re.sub(r"(?<![\w*])\*(\S[^*\n]*?)\*(?!\w)", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip() + "\u2026"
    return text


try:
    rel = json.loads(sys.stdin.read())
except Exception:
    sys.exit(1)
tag = str(rel.get("tag_name") or "")
assets = [a.get("browser_download_url", "") for a in rel.get("assets", [])]
suffix = os.environ.get("RELEASE_SUFFIX", "")
asset = next((u for u in assets if u.endswith(suffix)), "")
sig = next((u for u in assets if u.endswith(suffix + ".sig")), "")
body = plain_notes(str(rel.get("body") or ""))
print(tag)
print(asset)
print(sig)
print(body)
'
}

# ¿La versión remota es mayor que la local? Imprime 1 o 0.
version_newer() { # $1=remota $2=local
  REMOTE="$1" LOCAL="$2" "$PY" -c '
import os
def v(s):
    return [int(x) for x in s.lstrip("v").split(".") if x.isdigit()]
try:
    print("1" if v(os.environ.get("REMOTE", "")) > v(os.environ.get("LOCAL", "")) else "0")
except Exception:
    print("0")
'
}

# Texto del aviso cuando falla una instalación aceptada: el mismo que en
# Windows (update_run.py, failure_text). Antes solo quedaba en update.log (U-19).
failure_text() { # $1=versión remota $2=local
  msg update_failed remote "${1#v}" local "$2" url "https://github.com/$REPO/releases/latest"
}

is_skipped() { # $1=versión remota
  [ -f "$DATA/skipped_version" ] && [ "$(cat "$DATA/skipped_version" 2>/dev/null)" = "$1" ]
}

mark_skipped() { # $1=versión
  printf '%s\n' "$1" > "$DATA/skipped_version"
}

# Descarga y verifica la firma; si algo falla, no deja el archivo a medias.
download_signed() { # $1=url $2=destino $3=url-firma $4=timeout
  DOWNLOAD_ERR=""
  curl -fsSL -m "$4" -o "$2" "$1" 2>/dev/null || { DOWNLOAD_ERR="download"; return 1; }
  if ! verify_sig "$2" "$3"; then
    rm -f "$2"
    DOWNLOAD_ERR="signature"
    return 1
  fi
  return 0
}

# Diálogo Tkinter compartido: imprime install/skip/later (o nada si no hay Tk).
ask_tk() { # $1=update-dialog.py $2=remota $3=notas $4=local
  for p in /usr/bin/python3 python3; do
    if $p -c 'import tkinter' 2>/dev/null; then
      "$p" "$1" "$2" "$3" "$4" "$MSGS" 2>/dev/null
      return 0
    fi
  done
  return 1
}

# Ventanas de macOS: las enseña macos/dock.js, que Launcher.sh deja escuchando en el
# descriptor 3 y contestando en el 4. Imprime lo elegido, o nada si no ha podido. La
# petición se escribe en un proceso aparte, porque si dock.js ya no está se corta; y se
# lee igual, porque si se ha salido desde el Dock hay una respuesta: «más tarde».
ask_dock() { # $1=update|notice y, detrás, sus textos
  (printf '%s\037' "$@" | LC_ALL=C tr '\n' '\036'; echo) >&3
  read -r _a <&4 && printf '%s' "$_a"
}

notice_macos() { # $1=título $2=texto $3=segundos hasta que se cierra solo
  [ -n "$(ask_dock notice "$@" 2>/dev/null)" ] || osascript -e 'on run argv' \
    -e 'display alert (item 1 of argv) message (item 2 of argv) as warning giving up after ((item 3 of argv) as integer)' \
    -e 'end run' "$@" >/dev/null 2>&1 || true
}

# Aviso de fallo en Linux con zenity (GNOME) o kdialog (KDE), si hay entorno
# gráfico (U-19).
ask_notice() { # $1=texto
  GUI="${DISPLAY:-}${WAYLAND_DISPLAY:-}"
  if [ -n "$GUI" ] && command -v zenity >/dev/null 2>&1; then
    zenity --warning --title="$(msg update_title)" --width=460 --timeout=120 \
      --text="$(printf '%s' "$1" | sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g')" >/dev/null 2>&1
  elif [ -n "$GUI" ] && command -v kdialog >/dev/null 2>&1; then
    kdialog --title "$(msg update_title)" --sorry "$1" >/dev/null 2>&1
  fi
  return 0
}
