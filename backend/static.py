"""Estáticos de la app: lista blanca, caché, ETag/gzip y respuestas HTTP."""
import gzip
import hashlib
import html
import json
import os
import re
import threading
from email.utils import formatdate, mktime_tz, parsedate_tz
from urllib.parse import parse_qs, unquote, urlsplit

from config import BASE_DIR, LANGS, LEGAL

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}

# Caché de estáticos: se relee solo si cambia (mtime+tamaño). El gzip se
# calcula una vez por versión del archivo y se guarda junto al original.
_STATIC_CACHE = {}
_STATIC_CACHE_LOCK = threading.Lock()
# Tope de entradas (S-53). La app tiene menos de cien ficheros: solo se llega
# pidiendo variantes de mayúsculas en un disco que no las distingue (macOS,
# Windows). Al llenarse se vacía; volver a leer un fichero cuesta poco.
STATIC_CACHE_MAX = 200
GZIP_MIN_BYTES = 1024

# Lista blanca: solo se sirve lo que la app necesita. Todo lo demás
# (markdown, informes, scripts de empaquetado, CI, tests…) queda fuera por
# defecto, aunque esté en el árbol o dentro de la imagen Docker.
STATIC_FILES = {
    "index.html", "styles.css", "app.js", "sw.js",
    "icon.svg", "manifest.webmanifest",
    "privacidad.html", "condiciones.html",  # textos legales (S-49)
}
STATIC_DIRS = ("lib/", "js/", "assets/")
STATIC_EXT = {".css", ".js", ".mjs", ".json", ".svg", ".png", ".ico",
              ".webmanifest", ".jpg", ".jpeg", ".webp", ".woff", ".woff2"}


def _compressible(ctype):
    return (ctype.startswith("text/") or
            ctype.startswith("application/javascript") or
            ctype.startswith("application/json") or
            ctype.startswith("application/manifest") or
            ctype.startswith("image/svg"))


def _static_asset(rel):
    """Entrada cacheada de un estático: bytes, gzip perezoso, ETag y fecha."""
    full = os.path.join(BASE_DIR, rel)
    st = os.stat(full)
    key = (st.st_mtime_ns, st.st_size)
    with _STATIC_CACHE_LOCK:
        entry = _STATIC_CACHE.get(rel)
        if entry and entry["key"] == key:
            return entry
        with open(full, "rb") as f:
            raw = f.read()
        ext = os.path.splitext(full)[1].lower()
        entry = {
            "key": key,
            "raw": raw,
            "gzip": None,
            "etag": '"' + hashlib.sha256(raw).hexdigest()[:32] + '"',
            "last_modified": formatdate(st.st_mtime, usegmt=True),
            "mtime": int(st.st_mtime),
            "ctype": MIME.get(ext, "application/octet-stream"),
        }
        if rel not in _STATIC_CACHE and len(_STATIC_CACHE) >= STATIC_CACHE_MAX:
            _STATIC_CACHE.clear()
        _STATIC_CACHE[rel] = entry
        return entry


def lang_table(lang):
    """Traducciones de la interfaz (js/i18n) en `lang`; vacía en español, que es la
    clave de cada texto, o si no se puede leer."""
    if lang not in LANGS[1:]:
        return {}
    try:
        return json.loads(_static_asset("js/i18n/%s.json" % lang)["raw"].decode("utf-8"))
    except (OSError, ValueError):
        return {}


def _with_body(base, text):
    """El mismo fichero con otro contenido, que no se guarda en la caché."""
    raw = text.encode("utf-8")
    return dict(base, raw=raw, gzip=None,
                etag='"' + hashlib.sha256(raw).hexdigest()[:32] + '"')


def _manifest_asset(rel, lang):
    """El manifiesto en `lang` (U-33). Lo lee el navegador al instalar la aplicación,
    así que sus textos no pasan por el traductor de la página."""
    base = _static_asset(rel)
    table = lang_table(lang)
    if not table:
        return base
    data = json.loads(base["raw"].decode("utf-8"))
    data["lang"] = lang
    for item, key in [(data, "name"), (data, "description")] + [
            (shot, "label") for shot in data.get("screenshots", ())] + [
            (link, "name") for link in data.get("shortcuts", ())]:
        item[key] = table.get(item[key], item[key])
    return _with_body(base, json.dumps(data, ensure_ascii=False, indent=2))


_LEGAL_GAP = re.compile(r'<span class="todo" translate="no" data-legal="(\w+)">[^<]*</span>')
_LEGAL_IP_LOG = re.compile(r'\n *<li id="ipLog">.*?</li>', re.S)


def _legal_asset(rel):
    """Los textos legales con los datos de quien presta el servicio (W-21). El hueco de lo
    que no esté en la configuración se queda, para que se vea."""
    base = _static_asset(rel)
    text = base["raw"].decode("utf-8")
    if LEGAL["ip_days"] == "0":  # el proxy no guarda las visitas: no hay nada que contar
        text = _LEGAL_IP_LOG.sub("", text)

    def fill(gap):
        value = LEGAL[gap.group(1)]
        return '<span translate="no">%s</span>' % html.escape(value) if value else gap.group(0)
    return _with_body(base, _LEGAL_GAP.sub(fill, text))


class StaticMixin:
    """Métodos de servido de estáticos; se mezclan en el Handler HTTP."""

    def _static_rel(self, path):
        """Ruta relativa servible, o None si no está en la lista blanca."""
        rel = "index.html" if path in ("/", "") else unquote(path).lstrip("/")
        # Una sola forma de escribir cada ruta: `js/./x.mjs` o `js//x.mjs` son el
        # mismo fichero, pero ocuparían otra entrada de la caché (S-53).
        if any(part in ("", ".", "..") for part in rel.split("/")) or "\\" in rel:
            return None
        if os.path.basename(rel).startswith("."):
            return None
        if rel in STATIC_FILES:
            return rel
        if rel.startswith(STATIC_DIRS) and \
                os.path.splitext(rel)[1].lower() in STATIC_EXT:
            return rel
        return None

    def _serve_static(self, path):
        rel = self._static_rel(path)
        if rel is None:
            raw = unquote(path).lstrip("/")
            if ".." in raw or raw.startswith(("backend/", ".git/")):
                return self._send_json(403, {"error": "Acceso denegado."})
            return self._send_json(404, {"error": "No encontrado."})
        full = os.path.join(BASE_DIR, rel)
        if not os.path.isfile(full):
            return self._send_json(404, {"error": "No encontrado."})
        try:
            if rel == "manifest.webmanifest":
                lang = parse_qs(urlsplit(self.path).query).get("lang", [""])[0]
                entry = _manifest_asset(rel, lang)
            elif rel in ("privacidad.html", "condiciones.html"):
                entry = _legal_asset(rel)
            else:
                entry = _static_asset(rel)
        except OSError:
            return self._send_json(404, {"error": "No encontrado."})
        ctype = entry["ctype"]
        etag = entry["etag"]
        compressible = _compressible(ctype)
        is_html = ctype.startswith("text/html")

        def common_headers():
            self.send_header("Content-Type", ctype)
            self.send_header("ETag", etag)
            self.send_header("Last-Modified", entry["last_modified"])
            # Revalidar siempre: el ETag abarata el 304, pero nunca se sirve
            # una carcasa vieja sin preguntar (el SW y ensureFreshShell ayudan).
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            if compressible:
                self.send_header("Vary", "Accept-Encoding")
            if is_html:
                self.send_header("Content-Security-Policy",
                                 "default-src 'self'; script-src 'self'; style-src 'self'; "
                                 "img-src 'self' data:; object-src 'none'; "
                                 "base-uri 'self'; form-action 'self'; frame-ancestors 'self'")
                # Otra web que abra la app no conserva una referencia a su ventana (S-60).
                self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            if self.close_connection:
                self.send_header("Connection", "close")

        # Un GET con cuerpo (raro) no debe dejar bytes que se interpreten como
        # la siguiente petición keep-alive.
        self._discard_body()

        not_modified = False
        inm = self.headers.get("If-None-Match")
        if inm:
            not_modified = self._etag_matches(inm, etag)
        else:
            ims = self.headers.get("If-Modified-Since")
            if ims:
                parsed = parsedate_tz(ims)
                if parsed:
                    try:
                        not_modified = entry["mtime"] <= int(mktime_tz(parsed))
                    except (ValueError, OverflowError):
                        not_modified = False
        if not_modified:
            self.send_response(304)
            common_headers()
            self.end_headers()  # 304 no lleva cuerpo ni Content-Length
            return

        body = entry["raw"]
        gzipped = False
        if compressible and len(body) >= GZIP_MIN_BYTES and self._accepts_gzip():
            with _STATIC_CACHE_LOCK:
                if entry["gzip"] is None:
                    entry["gzip"] = gzip.compress(body, 9)
                body = entry["gzip"]
            gzipped = True
        self.send_response(200)
        common_headers()
        if gzipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not getattr(self, "_head", False):
            self.wfile.write(body)
