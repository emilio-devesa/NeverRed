/* NeverRed service worker: la carcasa funciona sin conexión; la API siempre va a red.
 * HTML/JS/CSS/JSON en red-primero para recibir actualizaciones; el resto, caché-primero. */
// Lleva el identificador de la carcasa (SHELL en backend/config.py): si no cambiaran
// a la vez, quien tiene mala conexión se quedaría con la versión guardada (D-117).
const CACHE = 'neverred-2026-12-30.1';
// Cabe la carcasa (55 archivos con las tablas de idioma) y algo más.
const MAX_ENTRIES = 64;
const ASSETS = [
  './', 'index.html', 'styles.css', 'app.js', 'js/auth.mjs',
  'js/core/api.mjs', 'js/core/constants.mjs', 'js/core/document.mjs', 'js/core/format.mjs',
  'js/core/nr.mjs', 'js/core/store.mjs', 'js/core/sync.mjs',
  'js/core/telemetry.mjs', 'js/core/util.mjs', 'js/data/backup.mjs', 'js/data/copies.mjs',
  'js/data/csv.mjs', 'js/data/history.mjs', 'js/data/welcome.mjs',
  'js/i18n/dom.mjs', 'js/i18n/i18n.mjs', 'js/i18n/legal.mjs',
  'js/i18n/gl.json', 'js/i18n/en.json', 'js/i18n/pt.json', 'js/i18n/de.json', 'js/i18n/fr.json', 'js/i18n/it.json', 'js/i18n/ja.json', 'js/i18n/zh.json', 'js/i18n/ru.json',
  'js/main.mjs',
  'js/ui/admin.mjs', 'js/ui/charts.mjs', 'js/ui/dialogs.mjs', 'js/ui/language.mjs', 'js/ui/nav.mjs', 'js/ui/pwa.mjs', 'js/ui/qr.mjs', 'js/ui/settings.mjs', 'js/ui/tour.mjs', 'js/ui/twofactor.mjs',
  'js/views/accounts.mjs', 'js/views/dashboard.mjs', 'js/views/journal.mjs',
  'js/views/ledger.mjs', 'js/views/reports.mjs', 'js/views/tools.mjs',
  'lib/contabilidad.js', 'lib/served.js', 'lib/theme.js', 'icon.svg', 'manifest.webmanifest',
  'privacidad.html', 'condiciones.html'];
const SHELL = new Set([
  '/', '/index.html', '/styles.css', '/app.js', '/js/auth.mjs',
  '/js/core/api.mjs', '/js/core/constants.mjs', '/js/core/document.mjs', '/js/core/format.mjs',
  '/js/core/nr.mjs', '/js/core/store.mjs', '/js/core/sync.mjs',
  '/js/core/telemetry.mjs', '/js/core/util.mjs', '/js/data/backup.mjs', '/js/data/copies.mjs',
  '/js/data/csv.mjs', '/js/data/history.mjs', '/js/data/welcome.mjs',
  '/js/i18n/dom.mjs', '/js/i18n/i18n.mjs', '/js/i18n/legal.mjs',
  '/js/i18n/gl.json', '/js/i18n/en.json', '/js/i18n/pt.json', '/js/i18n/de.json', '/js/i18n/fr.json', '/js/i18n/it.json', '/js/i18n/ja.json', '/js/i18n/zh.json', '/js/i18n/ru.json',
  '/js/main.mjs',
  '/js/ui/admin.mjs', '/js/ui/charts.mjs', '/js/ui/dialogs.mjs', '/js/ui/language.mjs', '/js/ui/nav.mjs', '/js/ui/pwa.mjs', '/js/ui/qr.mjs', '/js/ui/settings.mjs', '/js/ui/tour.mjs', '/js/ui/twofactor.mjs',
  '/js/views/accounts.mjs', '/js/views/dashboard.mjs',
  '/js/views/journal.mjs', '/js/views/ledger.mjs', '/js/views/reports.mjs',
  '/js/views/tools.mjs', '/lib/contabilidad.js', '/lib/served.js', '/lib/theme.js',
  '/icon.svg', '/manifest.webmanifest', '/privacidad.html', '/condiciones.html']);
// Las tablas de idioma (.json) también: una traducción corregida llega sin
// esperar a que cambie CACHE.
const NET_FIRST = /(\.html|\.m?js|\.json|\.css|\.webmanifest|\/)$/;

function isShell(key) {
  try { return SHELL.has(new URL(key.url).pathname); } catch { return false; }
}

// Lo que se espera a la red al abrir la aplicación antes de usar lo guardado. Una
// página abierta así lo pide todo a la caché: mezclar archivos de dos versiones
// dejaría la carcasa rota (D-117).
const NET_WAIT = 3000;
const fromCache = new Set();

async function openPage(e, url) {
  const net = fetch(e.request).catch(() => null);
  const late = new Promise(r => setTimeout(r, NET_WAIT, null));
  // Sin saber qué página se abre, no se podría servir el resto igual: se espera.
  const kept = e.resultingClientId && await caches.match(e.request, { ignoreSearch: true });
  const res = await (kept ? Promise.race([net, late]) : net);
  if (res) {
    stash(CACHE, e.request, res);
    return res;
  }
  if (!kept) return offlineFallback(e.request, url);
  fromCache.add(e.resultingClientId);
  return kept;
}

/** Respaldo sin red. Si falta un módulo, CSS o tabla de idioma, nunca devuelve HTML (el
 * navegador fallaría con un error de MIME confuso); el resto cae a
 * index.html para que la carcasa siga funcionando (RC-03). */
function offlineFallback(req, url) {
  return caches.match(req, { ignoreSearch: true }).then(hit => {
    if (hit) return hit;
    if (/\.(?:m?js|css|json)$/.test(url.pathname)) return Response.error();
    return caches.match('index.html');
  });
}

async function trim(cache) {
  const keys = await cache.keys();
  const extra = keys.length - MAX_ENTRIES;
  if (extra <= 0) return;
  // Solo lo prescindible: sin un archivo de la carcasa no se abre sin conexión (S-75).
  const victims = keys.filter(k => !isShell(k)).slice(0, extra);
  await Promise.all(victims.map(k => cache.delete(k)));
}

function stash(cache, req, res) {
  // Jamás cachear errores (404s pegajosos) ni respuestas que piden no-store.
  if (!res || !res.ok || req.method !== 'GET') return;
  if ((res.headers.get('Cache-Control') || '').includes('no-store')) return;
  const copy = res.clone();
  // Sin parámetros: pueden ser el código de un correo, y cada dirección distinta
  // ocupaba un sitio hasta echar los archivos de la carcasa (S-75).
  const { origin, pathname } = new URL(req.url);
  caches.open(cache)
    .then(c => c.put(origin + pathname, copy).then(() => trim(c)))
    .catch(() => {});
}

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.pathname.startsWith('/api/')) return;
  if (e.request.mode === 'navigate') {
    e.respondWith(openPage(e, u));
    return;
  }
  if (fromCache.has(e.clientId)) {
    e.respondWith(caches.match(e.request, { ignoreSearch: true })
      .then(hit => hit || fetch(e.request)).catch(() => offlineFallback(e.request, u)));
    return;
  }
  if (NET_FIRST.test(u.pathname)) {
    e.respondWith(
      fetch(e.request).then(r => {
        stash(CACHE, e.request, r);
        return r;
      }).catch(() => offlineFallback(e.request, u))
    );
    return;
  }
  e.respondWith(
    caches.match(e.request).then(hit => hit || fetch(e.request).then(r => {
      stash(CACHE, e.request, r);
      return r;
    }).catch(() => offlineFallback(e.request, u)))
  );
});

// En Safari, cada página de la app de escritorio tiene un cerrojo mientras existe (app.js). Al
// conseguirlo aquí, ya se ha cerrado: se le dice al servidor, para que pueda apagarse (D-113).
const watched = new Set();
self.addEventListener('message', e => {
  const tab = e.data && e.data.tab;
  if (!tab || watched.has(tab)) return;
  watched.add(tab);
  e.waitUntil(navigator.locks.request(tab, () => fetch('/api/ping', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tab, closing: true }),
  })));
});
