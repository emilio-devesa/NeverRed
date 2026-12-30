// TEMPORAL: recorrido común en Firefox con geckodriver (WebDriver + BiDi), una vez.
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
const entero = f => f && !fs.readdirSync(DL).some(x => x.endsWith('.part')) && fs.statSync(path.join(DL, f)).size > 0;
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
const start = async () => { server = spawn('python3', ['backend/server.py', '--host', '127.0.0.1', '--port', String(PORT)], { cwd: ROOT, stdio: ['ignore', fs.openSync(path.join(TMP, 'log'), 'a'), fs.openSync(path.join(TMP, 'log'), 'a')], env: { ...process.env, NEVERRED_DB: DB, NEVERRED_FAST_HASH: '1', NEVERRED_RATE_MAX: '10000', NEVERRED_SECRET_KEY: 'clave-de-pruebas-de-neverred-0123456789' } }); for (let i = 0; i < 100; i++) { try { if ((await fetch(base + 'api/health')).ok) return; } catch {} await sleep(100); } throw new Error('el servidor no arranca'); };
const stop = () => new Promise(r => { server.once('exit', r); server.kill(); });
let token; const api = async (method, p, body) => { const r = await fetch(base + 'api/' + p, { method, headers: { 'Content-Type': 'application/json', ...(token && { Authorization: 'Bearer ' + token }) }, ...(body && { body: JSON.stringify(body) }) }); return { status: r.status, ...(await r.json().catch(() => ({}))) }; };
const VIEWS = { inicio: ['tab-inicio'], diario: ['tab-contabilidad', 'tab-diario'], mayor: ['tab-contabilidad', 'tab-mayor'], cuentas: ['tab-contabilidad', 'tab-cuentas'], informes: ['tab-contabilidad', 'tab-informes'], presupuestos: ['tab-presupuestos'], herramientas: ['tab-herramientas'] };
const go = async v => { for (const id of VIEWS[v]) await js(`document.getElementById('${id}').click()`); await until(vis('view-' + v), 'vista ' + v); };
/** Los diálogos de una cuenta nueva, en el orden en que salgan. */
const settle = async () => { for (let quiet = 0, i = 0; quiet < 8 && i < 100; i++) { const id = await js(`['btnFactorStop', 'btnConsentNo', 'btnSkipWelcome', 'btnTourLeave', 'msgOk'].find(id => document.getElementById(id).checkVisibility()) ?? ''`); if (id) { await js(`document.getElementById('${id}').click()`); quiet = 0; } else quiet++; await sleep(150); } };

const today = new Date(), iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const accounts = [['570', 'Caja', 'Activo'], ['572', 'Banco de la Cooperativa Agropecuaria de Villanueva y Comarca', 'Activo'], ['520', 'Tarjeta de crédito', 'Pasivo'], ['100', 'Capital inicial', 'Patrimonio'], ['700', 'Sueldo', 'Ingreso'], ['601', 'Alimentación', 'Gasto'], ['602', 'Vivienda y suministros', 'Gasto'], ['603', 'Transporte', 'Gasto']].map(([code, name, kind], i) => ({ id: 'a' + i, code, name, type: kind }));
const entries = Array.from({ length: 160 }, (_, i) => { const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - i * 2), pay = i % 15 === 0, amount = pay ? 2150.75 : 10 + (i * 37 % 90) + .25; return { id: 'e' + i, date: iso(d), desc: pay ? 'Nómina' : ['Supermercado', 'Recibo de la luz', 'Abono mensual de transporte metropolitano e interurbano'][i % 3], lines: [{ accountId: pay ? 'a1' : 'a' + (5 + i % 3), debit: amount, credit: 0 }, { accountId: pay ? 'a4' : 'a1', debit: 0, credit: amount }] }; });
const BOOK = { schema_version: 2, amount_unit: 'decimal', user: { name: 'Ana' }, currency: 'EUR', accounts, entries, seq: 161, budgets: { a5: 300, a6: 250 }, recurring: [] };

const gecko = spawn('geckodriver', ['--port', '4444', '--log', 'error'], { stdio: 'inherit' });
try {
  for (let i = 0; i < 100; i++) { try { await wd('GET', '/status'); break; } catch { await sleep(100); } }
  PORT = await port(); base = `http://127.0.0.1:${PORT}/`; await start();
  const s = await wd('POST', '/session', { capabilities: { alwaysMatch: { browserName: 'firefox', webSocketUrl: true, 'moz:firefoxOptions': { args: ['-headless'], prefs: { 'browser.download.dir': DL, 'browser.download.folderList': 2, 'browser.helperApps.neverAsk.saveToDisk': 'application/json,text/csv,application/octet-stream', 'intl.accept_languages': 'es-ES, es', 'browser.download.alwaysOpenPanel': false } } } } });
  sid = s.sessionId; console.log('==> Firefox', s.capabilities.browserVersion, s.capabilities.platformName);
  ws = new WebSocket(s.capabilities.webSocketUrl); await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id) { const w = waiting.get(m.id); waiting.delete(m.id); m.type === 'error' ? w.no(new Error(m.error + ': ' + m.message)) : w.ok(m.result); } else if (m.method === 'log.entryAdded' && ['error', 'warn'].includes(m.params.level)) consola.push(`${m.params.level}: ${m.params.text}`.slice(0, 300)); };
  await bidi('session.subscribe', { events: ['log.entryAdded'] }); ctx = (await bidi('browsingContext.getTree', {})).contexts[0].context;
  await size(1280);

  console.log('==> Alta y acceso, con el teclado');
  await S('POST', '/url', { url: base }); await until(vis('authForms'), 'acceso'); await click('#tabRegister');
  await type('#regName', 'Ana'); await type('#regEmail', 'ana@t.local'); await type('#regPassword', 'secreta-de-ana'); await key(ENTER);
  await until(vis('factorScan'), 'QR'); check(await js(`document.querySelector('#factorQr svg').getBoundingClientRect().width > 150`), 'el QR se dibuja'); await shot('qr');
  await settle(); check(await js(`document.getElementById('authOverlay').hidden && !document.querySelector('.modal-backdrop:not([hidden])')`), 'dentro, sin diálogos');
  token = (await api('POST', 'login', { email: 'ana@t.local', password: 'secreta-de-ana' })).token; check((await api('PUT', 'data', BOOK)).status === 200, 'libro de prueba guardado');
  await js(`document.getElementById('btnLogout').click()`); await until(vis('authForms'), 'fuera'); await sleep(400);
  if (await js(vis('formQuick'))) { await type('#quickPassword', 'secreta-de-ana'); await js(`document.getElementById('quickRemember').checked || document.getElementById('quickRemember').click()`); }
  else { await js(`document.getElementById('tabLogin').click()`); await type('#loginEmail', 'ana@t.local'); await type('#loginPassword', 'secreta-de-ana'); await js(`document.getElementById('loginRemember').checked || document.getElementById('loginRemember').click()`); }
  await key(ENTER); await until(`document.getElementById('authOverlay').hidden`, 'entrada'); await settle(); await until(`document.getElementById('syncBadge').textContent.includes('sincronizado')`, 'sincronizado');

  console.log('==> Vistas, 320 a 1280 px, claro y oscuro'); let min = 99, textos = 0;
  const theme = () => js(`document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')`); const toggle = `[...document.querySelectorAll('header button')].find(b => /tema/i.test(b.title + b.getAttribute('aria-label')))`;
  for (let k = 0; k < 2; k++) { const now = await theme();
    for (const w of [320, 768, 1280]) { await size(w, w < 500 ? 640 : 800); for (const v of Object.keys(VIEWS)) { await go(v); await sleep(120); const w1 = await js(wide), c1 = await js(cut('#view-' + v)); if (w1 || c1.length) check(false, `${v} ${w} ${now}: ${w1} ${c1}`); const cs = await js(`(${contrast})('#view-${v} :is(p, button, h2, h3, label, td, th, strong, .muted, .badge)')`); min = Math.min(min, ...cs.map(c => c.r)); textos += cs.length; for (const c of cs.filter(c => c.r < 4.5)) check(false, `${v} ${now}: contraste ${c.r} en «${c.t}»`); if ((w === 320 && k === 0 && ['inicio', 'diario', 'mayor'].includes(v)) || (w === 1280 && k === 1 && ['inicio', 'informes'].includes(v))) await shot(`${v}${w}`); } }
    await js(toggle + '.click()'); await sleep(200); check(await theme() !== now, 'el botón de tema cambia de ' + now); }
  console.log('    contraste más bajo', min, 'en', textos, 'textos'); check(textos > 500, 'se han medido los textos');

  console.log('==> Diálogos con el teclado'); await size(1280);
  const openers = [['inicio', 'btnNewEntry', 'entryModal'], ['cuentas', 'btnNewAccount', 'accountModal'], ['diario', 'btnCsv', 'csvModal'], ['inicio', 'btnPassword', 'passwordModal'], ['inicio', 'btnFactor', 'factorModal'], ['inicio', 'btnSessions', 'sessionsModal'], ['inicio', 'btnTelemetry', 'telemetryModal'], ['inicio', 'btnAdmin', 'adminModal'], ['inicio', 'btnHistory', 'historyModal']];
  for (const [v, b, m] of openers) { await go(v); const inMenu = await js(`!!document.getElementById('${b}').closest('#accountMenu')`); if (inMenu) await js(`document.getElementById('accountMenu').open = true`); await js(`document.getElementById('${b}').focus()`); await key(ENTER); await until(vis(m), m); await sleep(250);
    const inside = `document.getElementById('${m}').contains(document.activeElement)`; let ok = await js(inside); for (let i = 0; i < 24 && ok; i++) { await key(TAB, i > 13); ok = await js(inside); } check(ok, `${m}: el foco entra y Tab no sale`);
    for (const w of [320, 1280]) { await size(w, w < 500 ? 640 : 800); await sleep(80); const over = await js(`(() => { const m = document.querySelector('#${m} .modal'); return m.scrollWidth > m.clientWidth + 1 ? m.scrollWidth - m.clientWidth : 0; })()`); if (over) check(false, `${m} se sale ${over} px a ${w}`); }
    await key(ESC); await sleep(200); check(!await js(vis(m)), `${m}: Escape lo cierra`); const back = await js('document.activeElement.id'); check(back === b || (inMenu && ['accountName', ''].includes(back)) || back === 'accountName', `${m}: el foco vuelve (${back || await js('document.activeElement.tagName')})`); }

  try { console.log('==> Un asiento nuevo, con decimales y teclado'); await go('diario'); await js(`document.getElementById('btnNewEntry2').focus()`); await key(ENTER); await until(vis('entryModal'), 'asiento'); await type('#entryDesc', 'Asiento desde Firefox');
  await js(`(() => { const s = document.querySelectorAll('#entryLines select'); s[0].value = 'a5'; s[1].value = 'a1'; for (const x of s) x.dispatchEvent(new Event('change', { bubbles: true })); })()`);
  await js(`document.querySelectorAll('#entryLines input').forEach((e, i) => { e.id = 'imp' + i; })`); console.log('    casillas:', await js(`[...document.querySelectorAll('#entryLines input')].map(e => e.type + '/' + e.inputMode + '/' + (e.getAttribute('aria-label') || ''))`));
  await type('#imp0', '1234,56'); await key(TAB); await type('#imp3', '1.234,56'); await key(TAB); check((await js(`document.getElementById('entryError').textContent`)).startsWith('Escribe los importes sin separar los miles'), 'con el punto de los miles, dice qué corregir'); await type('#imp3', '1234,56'); await key(TAB); console.log('    totales:', await js(`[document.getElementById('totalDebe').textContent, document.getElementById('totalHaber').textContent]`)); await shot('asiento');
  await js(`document.getElementById('btnSaveEntry').focus()`); await key(ENTER); await until(`!(${vis('entryModal')})`, 'guardado'); await until(`document.getElementById('syncBadge').textContent.includes('sincronizado')`, 'sincronizado');
  const saved = (await api('GET', 'data')).data.entries.find(e => e.desc === 'Asiento desde Firefox'); check(saved && saved.lines[0].debit === 1234.56 && saved.lines[1].credit === 1234.56 && saved.date === iso(new Date()), 'el servidor tiene el asiento con 1234.56 y la fecha de hoy');
  check(await js(`document.getElementById('diarioList').textContent.replace(/\\s/g, ' ').includes('1234,56 €') || document.getElementById('diarioList').textContent.includes('1.234,56')`), 'y se ve en el diario');
  await type('#searchDiario', 'Firefox'); await sleep(500); await js(`(() => { const b = [...document.querySelectorAll('#diarioList button')].find(b => /Editar/.test(b.textContent + b.getAttribute('aria-label'))); b.id = 'editar'; b.closest('.entry').id = 'fila'; })()`); await raton('#fila'); await sleep(250); await raton('#editar', true); await sleep(200); check(await js(vis('entryModal')), 'tras escribir en el buscador, el primer clic en «Editar» lo abre'); await key(ESC); await sleep(200); await type('#searchDiario', ' ');

  } catch (e) { await falla(e); }
  try { console.log('==> Diez idiomas, 320 y 1280 px'); let combos = 0;
  for (const l of 'gl en pt de fr it ja zh ru es'.split(' ')) { await js(`(() => { const s = document.getElementById('langSelect'); s.value = '${l}'; s.dispatchEvent(new Event('change', { bubbles: true })); })()`); await until(`document.documentElement.lang.startsWith('${l}')`, 'idioma ' + l); await sleep(200);
    for (const w of [320, 1280]) { await size(w, w < 500 ? 640 : 800); for (const v of Object.keys(VIEWS)) { await go(v); await sleep(40); combos++; const w1 = await js(wide), c1 = await js(cut('#view-' + v)); if (w1 || c1.length) check(false, `${l} ${v} ${w}: ${w1} ${c1}`); } if (w === 320 && ['ja', 'ru'].includes(l)) { await go('inicio'); await shot(l + '320'); } } }
  check(combos === 140, combos + ' combinaciones'); await size(1280);

  } catch (e) { await falla(e); }
  try { console.log('==> Exportar e importar'); await js(`document.getElementById('btnExport').click()`); let file; for (let i = 0; i < 60 && !entero(file = fs.readdirSync(DL).find(f => f.endsWith('.json'))); i++) await sleep(150);
  check(!!file, 'se descarga ' + file); const doc = JSON.parse(fs.readFileSync(path.join(DL, file), 'utf8')); check(doc.schema_version === 2 && doc.amount_unit === 'decimal' && doc.entries.length === 161, 'el archivo está entero'); await settle();
  doc.entries = doc.entries.slice(0, 100); const less = path.join(TMP, 'menos.json'); fs.writeFileSync(less, JSON.stringify(doc)); await js(`document.getElementById('fileImport').removeAttribute('hidden')`); await S('POST', `/element/${await el('#fileImport')}/value`, { text: less });
  await until(vis('confirmModal') + ' || ' + vis('msgModal'), 'pregunta al importar'); console.log('    pregunta:', (await js(`document.getElementById('confirmText').textContent || document.getElementById('msgText').textContent`)).slice(0, 200)); if (await js(vis('confirmModal'))) await click('#confirmOk'); await sleep(1500); await settle();
  check((await api('GET', 'data')).data.entries.length === 100, 'importado: 100 asientos en el servidor');
  await go('informes'); await js(`document.getElementById('btnCsvTrial').click()`); let csv; for (let i = 0; i < 60 && !entero(csv = fs.readdirSync(DL).find(f => f.endsWith('.csv'))); i++) await sleep(150); check(!!csv, 'el balance de sumas se descarga en ' + csv);

  } catch (e) { await falla(e); }
  try { console.log('==> Sin servidor'); await until(`navigator.serviceWorker.controller !== null`, 'service worker'); await stop(); await js(`setTimeout(() => location.reload(), 50)`); await sleep(5000);  // la de WebDriver es forzada y se salta el service worker
  if (await js(vis('btnWorkOffline'))) { await js(`document.getElementById('btnWorkOffline').click()`); } await until(`document.getElementById('authOverlay').hidden`, 'la app abre sin servidor', 20000); check(await js(vis('offlineBar')), 'avisa de que no hay conexión: ' + (await js(`document.getElementById('offlineText').textContent`)).slice(0, 90)); await go('diario'); check(await js(`document.getElementById('diarioList').textContent.length > 200`), 'con los asientos de este navegador'); await shot('sinred');
  await js(`document.getElementById('btnNewEntry2').click()`); await until(vis('entryModal'), 'asiento'); await type('#entryDesc', 'Hecho sin conexión'); await js(`(() => { const s = document.querySelectorAll('#entryLines select'); s[0].value = 'a5'; s[1].value = 'a1'; for (const x of s) x.dispatchEvent(new Event('change', { bubbles: true })); document.querySelectorAll('#entryLines input').forEach((e, i) => { e.id = 'imp' + i; }); })()`); await type('#imp0', '7,5'); await type('#imp3', '7,5'); await key(ENTER); await sleep(500); check(!await js(vis('entryModal')), 'se guarda sin conexión');
  await start(); await js(`document.getElementById('btnOfflineRetry').click()`).catch(() => {}); let up; for (let i = 0; i < 80 && !(up = (await api('GET', 'data')).data?.entries.some(e => e.desc === 'Hecho sin conexión')); i++) await sleep(250); check(up, 'al volver el servidor, sube lo hecho');

  } catch (e) { await falla(e); }
  try { console.log('==> Páginas legales'); for (const p of ['privacidad.html', 'condiciones.html']) { await S('POST', '/url', { url: base + p }); for (const w of [320, 1280]) { await size(w); await sleep(150); const o = await js(wide); check(!o, `${p} a ${w} px ${o}`); } }
  } catch (e) { await falla(e); }
  const raras = consola.filter(t => !/401|NetworkError|Failed to load|fetch|Content-Security-Policy: .*inline.*(?:about|resource)/i.test(t)); check(!raras.length, 'sin errores ni avisos en la consola'); for (const t of [...new Set(consola)].slice(0, 12)) console.log('    consola:', t);
} catch (e) { bad.push(String(e)); console.log('FALLA:', e.stack?.slice(0, 900)); }
finally { try { await S('DELETE', ''); } catch {} gecko.kill(); server?.kill(); const log = fs.readFileSync(path.join(TMP, 'log'), 'utf8'); if (log.includes('Traceback')) console.log(log.slice(-2500)); fs.rmSync(TMP, { recursive: true, force: true }); }
console.log(bad.length ? `==> Firefox: ${bad.length} fallos\n` + bad.join('\n') : '==> Firefox: correcto'); process.exit(bad.length ? 1 : 0);
