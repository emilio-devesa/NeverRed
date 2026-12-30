// TEMPORAL: por qué Firefox no abre la app con el servidor parado.
import { spawn } from 'node:child_process';
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import net from 'node:net';
const ROOT = path.resolve(import.meta.dirname, '..'), TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'ff-')), DL = path.join(TMP, 'dl'); fs.mkdirSync(DL);
const sleep = ms => new Promise(r => setTimeout(r, ms)); const bad = []; let ctx, sid, ws, n = 0; const waiting = new Map(), consola = [];
const check = (ok, what) => { console.log((ok ? '    ok: ' : '    FALLA: ') + what); if (!ok) bad.push(what); return ok; };
const port = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
const wd = async (method, p, body) => { const r = await fetch('http://127.0.0.1:4444' + p, { method, headers: { 'Content-Type': 'application/json' }, ...(method === 'POST' && { body: JSON.stringify(body ?? {}) }) }); const { value } = await r.json(); if (value?.error) throw new Error(`${value.error}: ${value.message}`.slice(0, 400)); return value; };
const S = (method, p, body) => wd(method, `/session/${sid}${p}`, body);
const js = code => S('POST', '/execute/sync', { script: 'return ' + code, args: [] });
const bidi = (method, params) => new Promise((ok, no) => { const id = ++n; waiting.set(id, { ok, no }); ws.send(JSON.stringify({ id, method, params })); });
const el = async css => Object.values(await S('POST', '/element', { using: 'css selector', value: css }))[0];
const click = async css => S('POST', `/element/${await el(css)}/click`);
const type = async (css, text) => { const e = await el(css); await S('POST', `/element/${e}/clear`).catch(() => {}); await S('POST', `/element/${e}/value`, { text }); };
const key = async (k, shift) => S('POST', '/actions', { actions: [{ type: 'key', id: 'k', actions: [...(shift ? [{ type: 'keyDown', value: '\uE008' }] : []), { type: 'keyDown', value: k }, { type: 'keyUp', value: k }, ...(shift ? [{ type: 'keyUp', value: '\uE008' }] : [])] }] });
const raton = async (css, press) => S('POST', '/actions', { actions: [{ type: 'pointer', id: 'm', parameters: { pointerType: 'mouse' }, actions: [{ type: 'pointerMove', duration: 60, origin: { 'element-6066-11e4-a52e-4f735466cecf': await el(css) }, x: 0, y: 0 }, ...(press ? [{ type: 'pointerDown', button: 0 }, { type: 'pointerUp', button: 0 }] : [])] }] });
const falla = async e => { bad.push(String(e)); console.log('FALLA:', e.stack?.slice(0, 900)); for (let i = 0; i < 3; i++) await key(ESC).catch(() => {}); await size(1280).catch(() => {}); };
const TAB = '\uE004', ENTER = '\uE007', ESC = '\uE00C';
const vis = id => `!!document.getElementById('${id}')?.checkVisibility()`;
const until = async (code, what, ms = 15000) => { const end = Date.now() + ms; for (;;) { if (await js(code).catch(() => false)) return true; if (Date.now() > end) { await shot('fallo'); throw new Error('no llega: ' + what); } await sleep(120); } };
const size = (width, height = 800) => bidi('browsingContext.setViewport', { context: ctx, viewport: { width, height } });
let shots = 0; const shot = async name => { if (++shots > 14) return; const b = await S('GET', '/screenshot'); for (let i = 0; i < b.length; i += 2000) console.log(`CAPTURA ff${name} ${b.slice(i, i + 2000)}`); };
const contrast = `(sel) => { const rgb = c => { const m = c.match(/[\\d.]+/g).map(Number); return { c: m.slice(0, 3), a: m[3] ?? 1 }; }; const over = (f, b) => f.c.map((v, i) => v * f.a + b[i] * (1 - f.a)); const lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }; return [...document.querySelectorAll(sel)].filter(e => e.offsetParent && e.textContent.trim()).map(e => { const layers = []; for (let n = e; n; n = n.parentElement) { const b = rgb(getComputedStyle(n).backgroundColor); if (b.a) layers.push(b); if (b.a === 1) break; } let bg = [255, 255, 255]; for (const l of layers.reverse()) bg = over(l, bg); const fg = over(rgb(getComputedStyle(e).color), bg), [x, y] = [lum(fg), lum(bg)].sort((p, q) => q - p); return { t: e.textContent.trim().slice(0, 30), r: +((x + .05) / (y + .05)).toFixed(2) }; }); }`;
const wide = `(() => { const w = document.documentElement.clientWidth; return document.documentElement.scrollWidth > w + 1 ? 'desborda ' + (document.documentElement.scrollWidth - w) + 'px' : ''; })()`;
/** Tarjetas o controles que se salen de la ventana (la página puede no desbordar y estar cortada). */
const cut = root => `[...document.querySelectorAll('${root} :is(.card, button, input, select, h2, h3)')].filter(e => e.checkVisibility() && !e.closest('.table-wrap, table, .menu-list, .tabs, nav')).map(e => ({ e, r: e.getBoundingClientRect() })).filter(x => x.r.width && (x.r.right > innerWidth + 1 || x.r.left < -1)).map(x => (x.e.id || x.e.className || x.e.tagName) + ' ' + Math.round(x.r.left) + '–' + Math.round(x.r.right)).slice(0, 4)`;

let server, base, PORT; const DB = path.join(TMP, 'n.db');
const start = async () => { server = spawn('python3', ['backend/server.py', '--host', '127.0.0.1', '--port', String(PORT)], { cwd: APP, stdio: ['ignore', fs.openSync(path.join(TMP, 'log'), 'a'), fs.openSync(path.join(TMP, 'log'), 'a')], env: { ...process.env, NEVERRED_DB: DB, NEVERRED_FAST_HASH: '1', NEVERRED_RATE_MAX: '10000', NEVERRED_SECRET_KEY: 'clave-de-pruebas-de-neverred-0123456789' } }); for (let i = 0; i < 100; i++) { try { if ((await fetch(base + 'api/health')).ok) return; } catch {} await sleep(100); } throw new Error('el servidor no arranca'); };
const stop = () => new Promise(r => { server.once('exit', r); server.kill(); });
let token; const api = async (method, p, body) => { const r = await fetch(base + 'api/' + p, { method, headers: { 'Content-Type': 'application/json', ...(token && { Authorization: 'Bearer ' + token }) }, ...(body && { body: JSON.stringify(body) }) }); return { status: r.status, ...(await r.json().catch(() => ({}))) }; };
const VIEWS = { inicio: ['tab-inicio'], diario: ['tab-contabilidad', 'tab-diario'], mayor: ['tab-contabilidad', 'tab-mayor'], cuentas: ['tab-contabilidad', 'tab-cuentas'], informes: ['tab-contabilidad', 'tab-informes'], presupuestos: ['tab-presupuestos'], herramientas: ['tab-herramientas'] };
const go = async v => { for (const id of VIEWS[v]) await js(`document.getElementById('${id}').click()`); await until(vis('view-' + v), 'vista ' + v); };
/** Los diálogos de una cuenta nueva, en el orden en que salgan. */
const settle = async () => { for (let quiet = 0, i = 0; quiet < 8 && i < 100; i++) { const id = await js(`['btnFactorStop', 'btnConsentNo', 'btnSkipWelcome', 'btnTourLeave', 'msgOk'].find(id => document.getElementById(id).checkVisibility()) ?? ''`); if (id) { await js(`document.getElementById('${id}').click()`); quiet = 0; } else quiet++; await sleep(150); } };


import { execSync } from 'node:child_process'; import http from 'node:http';
const APP = path.join(TMP, 'app'); fs.mkdirSync(APP); execSync(`git archive HEAD | tar -x -C '${APP}'`, { cwd: ROOT });
// El service worker anota lo que hace en una caché aparte.
{ const p = path.join(APP, 'sw.js'); let s = fs.readFileSync(p, 'utf8'); const put = (a, b) => { if (s.split(a).length !== 2) throw new Error('no encaja: ' + a); s = s.replace(a, () => b); };
  s = `let num = 0; const nota = t => { const n = String(Date.now()) + '-' + (++num); return caches.open('diag').then(c => c.put('/diag/' + n, new Response(t))).catch(() => {}); };\n` + s;
  put("  if (e.request.mode === 'navigate') {\n", "  if (e.request.mode === 'navigate') {\n    e.waitUntil(nota('navegación ' + e.request.url + ' cache=' + e.request.cache + ' redirect=' + e.request.redirect + ' resulting=' + (e.resultingClientId || '—') + ' replaces=' + (e.replacesClientId || '—') + ' reload=' + e.isReload));\n");
  put("    e.respondWith(openPage(e, u));", "    const res = openPage(e, u); e.waitUntil(res.then(r => nota('respuesta ' + (r ? r.status + ' tipo=' + r.type + ' redirigida=' + r.redirected + ' url=' + r.url + ' usada=' + r.bodyUsed : 'NADA')), er => nota('ERROR ' + er))); e.respondWith(res);");
  fs.writeFileSync(p, s); }
const ver = async () => { try { return await js(`document.documentURI.slice(0, 60) + ' | ' + document.title + ' | ' + (document.body?.innerText || '').replace(/\\s+/g, ' ').slice(0, 90)`); } catch (e) { return 'sin página: ' + String(e).slice(0, 120); } };
const aio = code => S('POST', '/execute/async', { script: `const fin = arguments[arguments.length - 1]; (async () => { ${code} })().then(fin, e => fin('ERROR ' + e));`, args: [] });
const notas = async () => { const r = await aio(`const c = await caches.open('diag'), ks = await c.keys(); const out = []; for (const k of ks) out.push(k.url.split('/').pop() + ' ' + await (await c.match(k)).text()); for (const k of ks) await c.delete(k); return out.join('\\n      ');`).catch(e => 'no se pueden leer: ' + e); console.log('    notas del service worker:\n      ' + r); };
const estado = async cuando => console.log('    ' + cuando + ':', await aio(`const r = await navigator.serviceWorker.getRegistration(); const out = ['control=' + (navigator.serviceWorker.controller?.state || 'no'), 'activo=' + r?.active?.state, 'esperando=' + r?.waiting?.state, 'instalando=' + r?.installing?.state, 'ámbito=' + r?.scope]; for (const k of await caches.keys()) { const c = await caches.open(k); out.push(k + '=' + (await c.keys()).length + (await c.match('/') ? ' con /' : ' SIN /')); } return out.join(' · ');`).catch(e => String(e)));
const gecko = spawn('geckodriver', ['--port', '4444', '--log', 'error'], { stdio: 'inherit' });
try {
  for (let i = 0; i < 100; i++) { try { await wd('GET', '/status'); break; } catch { await sleep(100); } }
  PORT = await port(); base = `http://127.0.0.1:${PORT}/`; await start();
  const s = await wd('POST', '/session', { capabilities: { alwaysMatch: { browserName: 'firefox', webSocketUrl: true, 'moz:firefoxOptions': { args: ['-headless'], prefs: { 'browser.download.dir': DL, 'browser.download.folderList': 2, 'browser.helperApps.neverAsk.saveToDisk': 'application/json,text/csv,application/octet-stream', 'intl.accept_languages': 'es-ES, es', 'browser.download.alwaysOpenPanel': false } } } } });
  sid = s.sessionId; console.log('==> Firefox', s.capabilities.browserVersion, s.capabilities.platformName);
  ws = new WebSocket(s.capabilities.webSocketUrl); await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id) { const w = waiting.get(m.id); waiting.delete(m.id); m.type === 'error' ? w.no(new Error(m.error + ': ' + m.message)) : w.ok(m.result); } else if (m.method === 'log.entryAdded' && ['error', 'warn'].includes(m.params.level)) consola.push(`${m.params.level}: ${m.params.text}`.slice(0, 300)); };
  await bidi('session.subscribe', { events: ['log.entryAdded'] }); ctx = (await bidi('browsingContext.getTree', {})).contexts[0].context;

  await size(1280); await S('POST', '/url', { url: base }); await until(`document.readyState === 'complete' && !!document.getElementById('authOverlay')`, 'página');
  await until(`navigator.serviceWorker.controller !== null`, 'service worker'); await estado('recién instalado'); await notas();
  const intentos = { 'reload() de la página': () => js(`setTimeout(() => location.reload(), 50)`), 'refresh de WebDriver': () => S('POST', '/refresh'), 'navegar a la misma dirección': () => S('POST', '/url', { url: base }) };
  const vuelve = async () => { await start(); for (let i = 0; i < 20; i++) { try { await S('POST', '/url', { url: base }); break; } catch { await sleep(300); } } await sleep(1500); };
  for (const [name, how] of Object.entries(intentos)) {
    console.log('==> Con servidor: ' + name); await how().catch(e => console.log('    ' + String(e).slice(0, 160))); await sleep(2000); await estado('después'); await notas();
    console.log('==> Sin servidor: ' + name); await stop();
    console.log('    fetch desde la página:', await aio(`const r = await fetch('/'); return r.status + ' ' + r.type + ' ' + (await r.text()).length;`).catch(e => String(e).slice(0, 160)));
    await how().catch(e => console.log('    ' + String(e).slice(0, 200))); await sleep(5000); console.log('    página:', await ver()); await vuelve(); await notas(); await estado('otra vez con servidor');
  }
  console.log('==> Un service worker mínimo'); const mini = await port(); const web = () => http.createServer((q, r) => { const sw = q.url === '/sw.js'; r.writeHead(200, { 'Content-Type': sw ? 'text/javascript' : 'text/html' }); r.end(sw ? `self.addEventListener('install', () => self.skipWaiting()); self.addEventListener('activate', e => e.waitUntil(self.clients.claim())); self.addEventListener('fetch', e => { if (e.request.mode === 'navigate') e.respondWith(fetch(e.request).catch(() => new Response('<title>mínimo</title>del service worker', { headers: { 'Content-Type': 'text/html' } }))); });` : `<title>red</title>de la red<script>navigator.serviceWorker.register('/sw.js')</script>`); }).listen(mini, '127.0.0.1');
  let w = web(); await S('POST', '/url', { url: `http://127.0.0.1:${mini}/` }); await until(`navigator.serviceWorker.controller !== null`, 'service worker mínimo'); w.closeAllConnections(); await new Promise(r => w.close(r));
  for (const how of ['refresh', 'reload']) { if (how === 'refresh') await S('POST', '/refresh').catch(e => console.log('    ' + String(e).slice(0, 160))); else await js(`setTimeout(() => location.reload(), 50)`).catch(e => console.log('    ' + String(e).slice(0, 160))); await sleep(2500); console.log('    ' + how + ':', await ver()); }
} catch (e) { bad.push(String(e)); console.log('FALLA:', e.stack?.slice(0, 900)); }
finally { try { await S('DELETE', ''); } catch {} gecko.kill(); server?.kill(); fs.rmSync(TMP, { recursive: true, force: true }); }
console.log('==> fin del diagnóstico de Firefox'); process.exit(0);
