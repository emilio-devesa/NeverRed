#!/usr/bin/env node
// Arnés e2e mínimo de solo desarrollo (AD-21).
//
// Arranca el servidor real con una base de datos temporal y un navegador
// headless por CDP, recorre el acceso, las vistas y los modales, y comprueba
// foco y sincronización. Sin dependencias npm. Lo ejecuta el CI; queda fuera de
// Docker, de los empaquetados, del service worker y de la suite por defecto.
//
// Uso: node e2e/e2e.mjs
// Requiere: Python 3, Node >= 22 (WebSocket global) y Chrome/Chromium o la
// shell headless de Playwright. NEVERRED_CHROME permite indicar el binario.

import { execFileSync, spawn } from 'node:child_process';
import { createHmac } from 'node:crypto';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import process from 'node:process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TIMEOUT = 15000;
const EMAIL = `e2e-${Date.now()}@neverred.test`;
const PASSWORD = 'E2e-Passw0rd-2026';
const VIEWS = ['inicio', 'diario', 'mayor', 'cuentas', 'informes', 'presupuestos', 'herramientas'];

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function assert(ok, message) {
  if (!ok) throw new Error(message);
}

function exists(file) {
  try { return fs.statSync(file).isFile(); } catch { return false; }
}

/** Código de la verificación en dos pasos (RFC 6238), como lo da la aplicación del móvil.
 *  Cada uno vale una vez, así que `shift` (-1, 0 o 1) da tres distintos sin esperar. */
function totp(secret, shift) {
  const bits = [...secret].map(c => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('');
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + shift));
  const mac = createHmac('sha1', Buffer.from(bits.match(/.{8}/g).map(b => parseInt(b, 2)))).update(step).digest();
  return String((mac.readUInt32BE(mac[19] & 15) & 0x7fffffff) % 1e6).padStart(6, '0');
}

/** N-10: al crear una cuenta se ofrece la verificación en dos pasos. Aquí se deja para luego. */
async function skipSecondFactor(cdp) {
  await cdp.waitFor('!!document.querySelector("#factorQr svg") && !document.getElementById("factorScan").hidden', 'QR de la verificación en dos pasos');
  await cdp.evaluate('document.getElementById("btnFactorStop").click()');
}

/** N-19: tras los diálogos de una cuenta nueva empieza el recorrido de primeros pasos. Aquí se deja. */
async function leaveTour(cdp) {
  await cdp.waitFor('!document.getElementById("tour").hidden', 'recorrido de primeros pasos');
  await cdp.evaluate('document.getElementById("btnTourLeave").click()');
  assert(await cdp.evaluate('document.getElementById("tour").hidden && !document.querySelector("[inert]")'),
    'al dejar el recorrido la página sigue bloqueada');
}

/** Binario de navegador: entorno, rutas habituales y caché de Playwright. */
function findBrowser() {
  if (process.env.NEVERRED_CHROME) {
    assert(exists(process.env.NEVERRED_CHROME),
      `NEVERRED_CHROME no existe: ${process.env.NEVERRED_CHROME}`);
    return process.env.NEVERRED_CHROME;
  }
  const candidates = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
  ];
  for (const file of candidates) if (exists(file)) return file;

  const cache = path.join(os.homedir(), 'Library', 'Caches', 'ms-playwright');
  if (fs.existsSync(cache)) {
    for (const dir of fs.readdirSync(cache).sort().reverse()) {
      if (!dir.startsWith('chromium_headless_shell-')) continue;
      const base = path.join(cache, dir);
      for (const sub of fs.readdirSync(base)) {
        for (const name of ['chrome-headless-shell', 'headless_shell']) {
          const file = path.join(base, sub, name);
          if (exists(file)) return file;
        }
      }
    }
  }
  throw new Error(
    'No se encontró Chrome/Chromium. Define NEVERRED_CHROME o instala Chrome.');
}

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

async function waitHttp(url, timeout = TIMEOUT) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try {
      const res = await fetch(url);
      if (res.ok) return await res.json();
    } catch { /* todavía arrancando */ }
    await sleep(150);
  }
  throw new Error(`timeout esperando ${url}`);
}

/** Cliente CDP mínimo: una sesión de página, sin dependencias. */
class Cdp {
  constructor(url) {
    this.url = url;
    this.nextId = 1;
    this.pending = new Map();
    this.errors = [];
  }

  async open() {
    this.ws = new WebSocket(this.url);
    await new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve, { once: true });
      this.ws.addEventListener('error', reject, { once: true });
    });
    this.ws.addEventListener('message', ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
        return;
      }
      if (msg.method === 'Runtime.exceptionThrown') {
        const d = msg.params.exceptionDetails;
        this.errors.push(d.exception?.description || d.text);
      }
      if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
        this.errors.push(msg.params.entry.text);
      }
    });
  }

  send(method, params = {}) {
    const id = this.nextId++;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP timeout en ${method}`));
      }, TIMEOUT);
      this.pending.set(id, {
        resolve: value => { clearTimeout(timer); resolve(value); },
        reject: error => { clearTimeout(timer); reject(error); },
      });
    });
  }

  async evaluate(expression) {
    const res = await this.send('Runtime.evaluate', {
      expression, awaitPromise: true, returnByValue: true,
    });
    if (res.exceptionDetails) {
      const detail = res.exceptionDetails.exception?.description
        || res.exceptionDetails.text;
      throw new Error(`evaluate falló: ${detail}\n${expression}`);
    }
    return res.result?.value;
  }

  async waitFor(expression, label, timeout = TIMEOUT) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      try {
        if (await this.evaluate(expression)) return;
      } catch (error) {
        // Si la página cambia antes de contestar, la pregunta se pierde: se repite en la nueva.
        if (error.message !== 'Inspected target navigated or closed') throw error;
      }
      await sleep(100);
    }
    throw new Error(`timeout esperando: ${label}`);
  }

  close() {
    try { this.ws?.close(); } catch { /* ya cerrado */ }
  }
}

function startServer(port, dataDir, extra = {}) {
  const env = {
    ...process.env,
    NEVERRED_DB: path.join(dataDir, 'neverred.db'),
    NEVERRED_FAST_HASH: '1',   // solo desarrollo: hash rápido y determinista
    NEVERRED_RATE_MAX: '1000', // el arnés se repite desde la misma IP
    ...extra,
  };
  const child = spawn(
    'python3', ['backend/server.py', '--host', '127.0.0.1', '--port', String(port)],
    { cwd: ROOT, env, stdio: ['ignore', 'pipe', 'pipe'] });
  child.logs = [];
  child.stdout.on('data', b => child.logs.push(b.toString()));
  child.stderr.on('data', b => child.logs.push(b.toString()));
  return child;
}

function startBrowser(binary, debugPort, profile) {
  const shell = /headless[-_]shell|headless_shell/.test(binary);
  const args = [
    `--remote-debugging-port=${debugPort}`,
    '--remote-debugging-address=127.0.0.1',
    `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-gpu',
    '--disable-background-networking', '--disable-extensions',
    '--window-size=1280,900',
    // Desde la 2.15.0 la app sigue el idioma del navegador; el recorrido
    // comprueba textos en español, así que se fija aunque el sistema sea otro.
    '--lang=es-ES', '--accept-lang=es-ES',
    // Con ratón, como en un ordenador. Las máquinas del CI no tienen, y de él
    // dependen el alto del menú de la cuenta y los botones de cada asiento.
    '--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4',
  ];
  if (!shell) args.push('--headless=new');
  args.push('about:blank');
  const child = spawn(binary, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  child.logs = [];
  child.stdout.on('data', b => child.logs.push(b.toString()));
  child.stderr.on('data', b => child.logs.push(b.toString()));
  return child;
}

/**
 * Abre el navegador y espera a que responda. En el CI, Chrome a veces se queda
 * colgado al arrancar, antes de cargar la app: se prueba una segunda vez, con un
 * perfil nuevo. Si tampoco, el error lleva lo que haya escrito.
 */
async function openBrowser(binary, dataDir) {
  for (let attempt = 1; ; attempt++) {
    const port = await freePort();
    const browser = startBrowser(binary, port, path.join(dataDir, `profile-${attempt}`));
    try {
      await waitHttp(`http://127.0.0.1:${port}/json/version`, 30000);
      return { browser, port };
    } catch (error) {
      const state = browser.exitCode === null ? 'sigue abierto' : `terminó con ${browser.exitCode}`;
      const detail = `el navegador no responde (intento ${attempt}, ${state}): ${error.message}\n${browser.logs.join('').slice(-2000)}`;
      await stop(browser);
      if (attempt === 2) throw new Error(detail);
      console.error(detail);
    }
  }
}

async function stop(child) {
  if (!child || child.exitCode !== null) return;
  child.kill('SIGTERM');
  const end = Date.now() + 5000;
  while (child.exitCode === null && Date.now() < end) await sleep(100);
  if (child.exitCode === null) child.kill('SIGKILL');
}

/** U-29: ¿está este diálogo por delante de todo lo demás? */
const onTop = (cdp, id) => cdp.evaluate(`(() => {
  const r = document.querySelector('#${id} .modal').getBoundingClientRect();
  return !!document.elementFromPoint(r.x + r.width / 2, r.y + 20)?.closest('#${id}');
})()`);

function consoleErrors(cdp) {
  // El sondeo de sesión del arranque devuelve 401 antes del registro: es
  // esperado. El resto de errores sí cuenta.
  return cdp.errors.filter(text => !/favicon|status of 401/i.test(text));
}

/**
 * Guardado y pérdida de datos (2.9.2, fase 1): provoca en el navegador real
 * los fallos del informe. `window.nrNet` decide qué ocurre con cada PUT.
 */
async function savingScenarios(cdp, app, dataDir) {
  const js = (expr) => cdp.evaluate(expr);
  const visible = id => `!document.getElementById('${id}').hidden`;
  const synced = () => cdp.waitFor(
    'document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  const onServer = () => js('nrFetch("/api/data").then(r => r.json()).then(d => d.data)');
  const diary = () => js('document.getElementById("diarioList").textContent');
  const noConflict = async () => assert(!await js(visible('conflictBar')), 'conflicto falso');
  const hook = () => js(`(() => {
    if (window.nrFetch) return;
    window.nrFetch = window.fetch.bind(window);
    window.nrNet = { mode: 'ok', delay: 0 };
    window.fetch = async (url, opts) => {
      if (opts && opts.method === 'PUT' && url === '/api/data') {
        if (nrNet.mode === 'down') throw new TypeError('corte simulado');
        const res = await nrFetch(url, opts);
        if (nrNet.delay) await new Promise(r => setTimeout(r, nrNet.delay));
        return res;
      }
      return nrFetch(url, opts);
    };
  })()`);
  const reload = async () => {
    await cdp.send('Page.reload');
    await sleep(300);
    await cdp.waitFor('document.readyState === "complete" && document.getElementById("authOverlay")?.hidden === true',
      'entrada tras recargar');
    await js('document.getElementById("tab-diario").click()');
    await hook();
  };
  const addEntry = desc => js(`(() => {
    document.getElementById('tab-diario').click();
    document.getElementById('btnNewEntry').click();
    document.getElementById('entryDesc').value = ${JSON.stringify(desc)};
    const rows = document.querySelectorAll('#entryLines tr');
    rows[0].querySelectorAll('input')[0].value = '25';
    rows[1].querySelectorAll('input')[1].value = '25';
    document.getElementById('btnSaveEntry').click();
  })()`);
  const accept = async text => {
    await cdp.waitFor(visible('confirmModal'), 'confirmación: ' + text);
    assert((await js('document.getElementById("confirmText").textContent')).includes(text), 'falta en la confirmación: ' + text);
    await js('document.getElementById("confirmOk").click()');
  };
  const importFile = text => js(`(() => {
    const dt = new DataTransfer();
    dt.items.add(new File([${JSON.stringify(text)}], 'x.json', { type: 'application/json' }));
    const input = document.getElementById('fileImport');
    input.files = dt.files;
    input.dispatchEvent(new Event('change'));
  })()`);
  const dismiss = async () => {
    await cdp.waitFor(visible('msgModal'), 'aviso');
    const text = await js('document.getElementById("msgText").textContent');
    await js('document.getElementById("msgOk").click()');
    return text;
  };
  const localCopy = () => js(`Object.entries(localStorage)
    .filter(([k]) => /^neverred_v1:\\d+$/.test(k)).map(([, v]) => v).join()`);

  await hook();
  await synced();

  // D-34: recargar a los 150 ms, con red y con el envío cortado.
  for (const mode of ['ok', 'down']) {
    await js(`nrNet.mode = '${mode}'`);
    await addEntry(`Recarga ${mode}`);
    await sleep(150);
    await reload();
    assert((await diary()).includes(`Recarga ${mode}`), `se perdió el asiento al recargar (${mode})`);
    await synced();
    await noConflict();
    assert((await onServer()).entries.some(e => e.desc === `Recarga ${mode}`), 'el asiento no llegó al servidor');
  }

  // D-35: corte de 3 s sin ninguna edición posterior.
  await js('nrNet.mode = "down"');
  await addEntry('Corte');
  await cdp.waitFor('document.getElementById("syncBadge").textContent.includes("reintentando")', 'reintento visible');
  await sleep(3000);
  await js('nrNet.mode = "ok"');
  await synced();
  assert((await onServer()).entries.some(e => e.desc === 'Corte'), 'el cambio no se subió tras el corte');

  // D-36: dos ediciones con el servidor a 2 s.
  await js('nrNet.delay = 2000');
  await addEntry('Lenta 1');
  await sleep(1200);
  await addEntry('Lenta 2');
  await synced();
  await noConflict();
  await js('nrNet.delay = 0');
  assert((await onServer()).entries.filter(e => e.desc.startsWith('Lenta')).length === 2, 'falta una edición');

  // Un conflicto real sigue avisando; se conserva lo propio.
  const elsewhere = desc => js(`nrFetch('/api/data').then(r => r.json()).then(({ data }) => {
    data.entries[0].desc = ${JSON.stringify(desc)};
    return nrFetch('/api/data', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  })`);
  await elsewhere('Desde otro equipo');
  await addEntry('Conflicto');
  await cdp.waitFor(visible('conflictBar'), 'conflicto real');
  // D-81: recargar, seguir editando sin decidir y recargar otra vez no lo olvida.
  for (const round of [1, 2]) {
    await reload();
    await cdp.waitFor(visible('conflictBar'), `conflicto tras la recarga ${round}`);
    assert((await onServer()).entries.some(e => e.desc === 'Desde otro equipo'), 'se ha pisado el cambio del otro equipo');
    if (round === 1) { await addEntry('Sin decidir'); await sleep(1200); }
  }
  assert((await diary()).includes('Sin decidir'), 'se ha perdido la edición propia');
  await js('document.getElementById("btnConflictKeep").click()');
  await synced();
  // D-98: lo del otro equipo queda en el historial, aunque ya haya copia de esta hora.
  const versions = () => js('nrFetch("/api/data/snapshots").then(r => r.json()).then(d => d.snapshots)');
  const [copied] = await versions();
  assert(copied.reason === 'conflict', `no se guardó antes lo del otro equipo: ${copied.reason}`);

  // D-103: el aviso dice qué cambia y «Recargar» deja en el historial lo que descarta.
  await elsewhere('Otra vez desde el otro');
  await addEntry('Descartado');
  await cdp.waitFor(visible('conflictBar'), 'segundo conflicto');
  assert((await js('document.getElementById("conflictText").textContent')).includes('Solo en este navegador: 1 asiento.'), 'no resume las diferencias');
  await js('document.getElementById("btnConflictReload").click()');
  await cdp.waitFor(`!(${visible('conflictBar')})`, 'recargar lo del servidor');
  await synced();
  assert(!(await onServer()).entries.some(e => e.desc === 'Descartado'), 'recargar ha subido lo descartado');
  const [discarded] = await versions();
  assert(discarded.reason === 'conflict' && discarded.id !== copied.id, 'no se guardó antes lo que se descarta');
  assert((await js(`nrFetch('/api/data/snapshots/${discarded.id}/download').then(r => r.text())`)).includes('Descartado'), 'la copia no es la de este navegador');

  // N-24: al volver a la pestaña se ve lo del otro equipo, sin conflicto y sin guardarlo otra vez.
  const etag = () => js('nrFetch("/api/data").then(r => r.headers.get("etag"))');
  await elsewhere('Visto al volver');
  const theirs = await etag();
  await js('document.dispatchEvent(new Event("visibilitychange"))');
  await cdp.waitFor('document.getElementById("diarioList").textContent.includes("Visto al volver")', 'lo cambiado en otro equipo');
  await sleep(1200);
  await noConflict();
  assert(await etag() === theirs, 'lo que solo se ha leído se ha vuelto a guardar');

  // D-97: borrado desde otro equipo; al recargar se pregunta antes de volver a subirlo.
  await js(`nrFetch('/api/data', { method: 'DELETE', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current: ${JSON.stringify(PASSWORD)} }) })`);
  await reload();
  await cdp.waitFor(visible('conflictBar'), 'pregunta con el servidor vacío');
  assert((await js('document.getElementById("conflictText").textContent')).includes('no hay ninguna contabilidad tuya'), 'no explica que el servidor está vacío');
  await sleep(1200);
  assert(!(await onServer()).entries, 'lo borrado ha vuelto al servidor sin preguntar');
  await js('document.getElementById("btnConflictKeep").click()');
  await synced();
  assert((await onServer()).entries.some(e => e.desc === 'Sin decidir'), 'no se ha subido la copia elegida');

  // D-29 y D-31: plantilla mensual nueva y borrado de una cuenta que solo usa ella.
  await js('document.querySelector("#diarioList [data-monthly]").click()');
  await synced();
  const withTemplate = await onServer();
  assert(/^\d{4}-\d{2}$/.test(withTemplate.recurring[0].lastRun), 'la plantilla no guarda su mes');
  const spare = withTemplate.accounts.find(a => a.type === 'Ingreso');
  await importFile(JSON.stringify({ ...withTemplate, entries: [], schema_version: 2, amount_unit: 'decimal',
    budgets: { [spare.id]: 10 }, recurring: [{ ...withTemplate.recurring[0], lastRun: null }] }));
  await accept('0 asientos');
  assert((await dismiss()).includes('importados correctamente'), 'no se importó una copia con lastRun null');
  const used = withTemplate.recurring[0].lines[0].accountId;
  await js(`document.getElementById('tab-cuentas').click(); document.querySelector('[data-acc-del="${used}"]').click()`);
  await js(`document.querySelector('[data-acc-del="${spare.id}"]').click()`);
  await cdp.waitFor(visible('confirmModal'), 'confirmación al eliminar');
  await js('document.getElementById("confirmOk").click()');
  await synced();
  let data = await onServer();
  assert(data.accounts.find(a => a.id === used).archived === true, 'la cuenta de la plantilla no se archivó');
  assert(!data.accounts.some(a => a.id === spare.id) && !(spare.id in data.budgets), 'queda rastro de la cuenta borrada');

  // D-38: archivos inválidos; nada cambia en memoria, local ni servidor.
  await addEntry('Intacto');
  await synced();
  const before = [await localCopy(), JSON.stringify(await onServer()), await diary()];
  assert(before[0].includes('Intacto') && before[2].includes('Intacto'), 'la comparación no ve el asiento');
  const bad = { ...data, entries: [{ id: 'x', date: '2026-01-01', desc: 'Roto' }] };
  for (const text of ['{', 'null', JSON.stringify(bad), JSON.stringify({ ...data, schema_version: 3 })]) {
    await importFile(text);
    assert((await dismiss()).includes('Tus datos no han cambiado'), 'falta el aviso del archivo');
    assert(JSON.stringify([await localCopy(), JSON.stringify(await onServer()), await diary()]) === JSON.stringify(before),
      'un archivo inválido cambió los datos');
  }
  await synced();

  // D-33: salir con cambios que no llegan al servidor.
  await js('nrNet.mode = "down"');
  await addEntry('Sin subir');
  await js('document.getElementById("btnLogout").click()');
  await cdp.waitFor(visible('confirmModal'), 'pregunta al salir');
  await js('document.getElementById("confirmCancel").click()');
  await sleep(100);
  assert(await js('document.getElementById("authOverlay").hidden'), 'cancelar cerró la sesión');
  assert((await diary()).includes('Sin subir'), 'cancelar perdió el asiento');
  await js('nrNet.mode = "ok"');
  await synced();

  // D-37: fila truncada; se explica y se restaura la última versión válida.
  execFileSync('python3', ['-c',
    'import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); c.execute("UPDATE user_data SET data = substr(data, 1, 40)"); c.commit()',
    path.join(dataDir, 'neverred.db')]);
  await cdp.send('Page.reload');
  await sleep(300);
  await cdp.waitFor(`document.getElementById('confirmModal') && ${visible('confirmModal')}`, 'aviso de datos dañados');
  assert((await js('document.getElementById("confirmText").textContent')).includes('dañados'), 'no explica el daño');
  assert(await onTop(cdp, 'confirmModal'), 'la pregunta de los datos dañados queda tapada por el acceso');
  await js('document.getElementById("confirmOk").click()');
  await cdp.waitFor('document.getElementById("authOverlay").hidden', 'entrada tras restaurar');
  assert(!await js(visible('welcomeModal')), 'la bienvenida sale sobre un libro restaurado');
  await hook();
  await synced();
  assert((await onServer()).accounts.length > 0, 'la restauración no recuperó datos');

  // S-18: importar con la sesión caducada no deja datos en la página ni locales.
  await addEntry('Secreto visible');
  await synced();
  await js('document.getElementById("tab-inicio").click()');
  const copy = JSON.stringify(await onServer());
  await js('nrFetch("/api/logout", { method: "POST" })');
  await importFile(copy);
  await accept('Sustituirá');
  await cdp.waitFor(visible('authOverlay'), 'acceso tras caducar');
  await cdp.waitFor(visible('msgModal'), 'aviso de sesión caducada');
  assert(await onTop(cdp, 'msgModal'), 'el aviso de sesión caducada queda tapado por el acceso');
  await dismiss();
  assert(!await js('document.body.textContent.includes("Secreto visible")'), 'quedan asientos en la página');
  assert(await js('localStorage.getItem("neverred_v1:local") === null'), 'queda una copia sin dueño');

  // D-30: usuario nuevo con más deudas que dinero; salir enseguida no pierde nada.
  const email = `deuda-${Date.now()}@neverred.test`;
  await js(`(() => {
    document.getElementById('tabRegister').click();
    document.getElementById('regName').value = 'Deuda';
    document.getElementById('regEmail').value = '${email}';
    document.getElementById('regPassword').value = ${JSON.stringify(PASSWORD)};
    document.getElementById('formRegister').requestSubmit();
  })()`);
  await skipSecondFactor(cdp);
  await cdp.waitFor(`document.getElementById("authOverlay").hidden && ${visible('welcomeModal')}`, 'bienvenida');
  // U-40: el consentimiento espera su turno; nunca dos diálogos uno sobre otro.
  await cdp.waitFor('nrFetch("/api/telemetry-consent").then(() => true)', 'respuesta del consentimiento');
  await sleep(300);
  assert(!await js(visible('consentModal')), 'el consentimiento sale encima de la bienvenida');
  await js(`(() => {
    document.getElementById('wCash').value = '100';
    document.getElementById('wBank').value = '';
    document.getElementById('wDebt').value = '500';
    document.getElementById('btnStartWelcome').click();
  })()`);
  await cdp.waitFor(visible('consentModal'), 'consentimiento');
  assert(await js('document.activeElement.id') === 'consentTitle', 'el foco propone una respuesta al consentimiento');
  await js('document.getElementById("btnConsentNo").click()');
  await leaveTour(cdp);
  await synced();
  data = await onServer();
  assert(data.entries.length === 1 && data.entries[0].lines.length === 3, 'falta el asiento de apertura');
  await addEntry('Justo antes de salir');
  const signInAgain = async remember => {
    await js('document.getElementById("btnLogout").click()');
    await cdp.waitFor(visible('authOverlay'), 'salida');
    await js(`(() => {
      document.getElementById('loginEmail').value = '${email}';
      document.getElementById('loginPassword').value = ${JSON.stringify(PASSWORD)};
      document.getElementById('loginRemember').checked = ${remember};
      document.getElementById('formLogin').requestSubmit();
    })()`);
    await cdp.waitFor('document.getElementById("authOverlay").hidden', 'nueva entrada');
    await js('document.getElementById("tab-diario").click()');
  };
  await signInAgain(false);
  assert((await diary()).includes('Justo antes de salir'), 'salir perdió el último asiento');

  // S-61: sin «Recuérdame», el navegador solo guarda lo que aún no se ha subido.
  const { id } = await js('nrFetch("/api/me").then(r => r.json()).then(d => d.user)');
  const traces = () => js(`[!!localStorage.getItem('neverred_v1:${id}'), (localStorage.getItem('neverred_known_users') || '').includes('${email}')].join()`);
  await synced();
  assert(await traces() === 'false,false', `sin recordar queda (libro, correo): ${await traces()}`);
  await js('nrNet.mode = "down"');
  await addEntry('Sin recordar');
  assert(await traces() === 'true,false', `sin red, y sin recordar, queda (libro, correo): ${await traces()}`);
  await js('nrNet.mode = "ok"');
  await synced();
  assert(await traces() === 'false,false', `una vez subido queda (libro, correo): ${await traces()}`);
  await reload();
  assert((await diary()).includes('Sin recordar'), 'sin copia local, recargar ha perdido el asiento');
  await signInAgain(true);
  assert(await traces() === 'true,true', `al recordar queda (libro, correo): ${await traces()}`);
  await js(`window.e2eClick = id => { const el = document.getElementById(id); el.focus(); el.click(); }`);
  // Los 401, 409 y 500 de este recorrido son provocados.
  cdp.errors = cdp.errors.filter(text => !/status of (401|409|500)/.test(text));
}

/** 2.10.0: extracto del banco, cuentas archivadas y balance mensual. */
async function importScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const visible = id => `document.getElementById('${id}').hidden === false`;
  const synced = () => cdp.waitFor(
    'document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  const onServer = () => js('fetch("/api/data").then(r => r.json()).then(d => d.data)');
  const preview = () => js('document.getElementById("csvPreview").textContent');
  const dismiss = async () => {
    await cdp.waitFor(visible('msgModal'), 'aviso');
    const text = await js('document.getElementById("msgText").textContent');
    await js('document.getElementById("msgOk").click()');
    return text;
  };
  // Bytes de Windows-1252, como los exportan muchos bancos.
  const csv = 'Fecha;Concepto;Importe\r\n01/02/2026;Nómina febrero;1.500,00\r\n02/02/2026;"Café; bar";-2,50\r\n30/02/2026;Imposible;-5,00';
  const pick = async (text = csv) => {
    await js('document.getElementById("tab-diario").click(); document.getElementById("btnCsv").click()');
    await js(`(() => {
      const dt = new DataTransfer();
      dt.items.add(new File([new Uint8Array(${JSON.stringify([...text].map(c => c.charCodeAt(0)))})], 'banco.csv', { type: 'text/csv' }));
      const input = document.getElementById('csvFileInput');
      input.files = dt.files;
      input.dispatchEvent(new Event('change'));
    })()`);
    await cdp.waitFor('document.getElementById("csvPreview").textContent.includes("leídas")', 'vista previa del CSV');
  };

  const before = (await onServer()).entries.length;
  const copies = () => js('fetch("/api/data/snapshots").then(r => r.json()).then(d => d.snapshots.filter(s => s.reason === "import").length)');
  const copiesBefore = await copies();

  // U-57: ni un concepto sin espacios, como los de muchas transferencias, ni un nombre de cuenta largo ensanchan el
  // diálogo; y la fecha no encoge debajo del concepto.
  const long = 'TRANSFERENCIA/ES7621000418450200051332REF0000000000123456789CONCEPTO';
  await pick(`03/02/2026;${long};-1,00\r\n04/02/2026;${long};-2,00`);
  const fits = async what => {
    const bad = await js(`(${misfits})(document.getElementById('csvModal'))`);
    assert(!bad.length, `con un ${what} largo, algo no cabe en el diálogo del CSV: ${bad.join('; ')}`);
  };
  await fits('concepto');
  await js(`document.getElementById('csvBank').options[0].textContent = '${long}'`);
  await fits('nombre de cuenta');
  await js('document.getElementById("btnCancelCsv").click()');

  await pick();
  const text = await preview();
  assert(text.includes('3 filas leídas') && text.includes('Nómina febrero') && text.includes('línea 4'), 'vista previa incompleta: ' + text);
  await js('document.getElementById("btnSaveCsv").click()');
  assert((await dismiss()).includes('2 movimientos'), 'no se importaron 2 movimientos');
  await synced();
  const { entries } = await onServer();
  assert(entries.length === before + 2 && entries.some(e => e.desc === 'Café; bar' && e.lines[0].debit === 2.5), 'el CSV no llegó bien al servidor');
  assert(await copies() > copiesBefore, 'el CSV se importó sin copia previa');

  // Reimportar no añade nada salvo que se marque.
  await pick();
  assert((await preview()).includes('2 posibles duplicados'), 'no se detectan los duplicados');
  assert(await js('document.getElementById("btnSaveCsv").disabled'), 'se pueden reimportar duplicados sin elegirlos');
  await js('document.querySelector("[data-csv-dup]").click()');
  assert(!await js('document.getElementById("btnSaveCsv").disabled'), 'marcar un duplicado no permite importarlo');
  await js('document.getElementById("btnCancelCsv").click()');

  // D-46: la cuenta archivada en el paso anterior se puede restaurar.
  const { id } = (await onServer()).accounts.find(a => a.archived);
  await js(`document.getElementById('tab-cuentas').click(); document.querySelector('[data-acc-restore="${id}"]').click()`);
  await synced();
  assert(!(await onServer()).accounts.find(a => a.id === id).archived, 'la cuenta no se restauró');

  // D-41: el balance del mes en curso es el acumulado.
  await js('document.getElementById("tab-informes").click()');
  const figures = () => js(`[...document.querySelectorAll('#balanceBox td.num')].map(td => td.textContent).join('|')`);
  const total = await figures();
  await js('document.getElementById("pnlViewToggle").click()');
  assert(await figures() === total, 'el balance mensual no coincide con el acumulado');
}

/** Auditoría de 2.10.0: móvil, Escape, nombres accesibles y salir sin red. */
async function interfaceScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const hidden = id => js(`document.getElementById('${id}').hidden`);
  const key = async name => {
    for (const type of ['keyDown', 'keyUp']) await cdp.send('Input.dispatchKeyEvent', { type, key: name, code: name });
  };
  const views = ['inicio', 'diario', 'mayor', 'cuentas', 'informes', 'presupuestos', 'herramientas'];

  // U-13: ningún control se queda sin nombre, tampoco en el asiento.
  const unnamed = async place => {
    const { nodes } = await cdp.send('Accessibility.getFullAXTree');
    const bad = nodes.filter(n => !n.ignored && /^(button|textbox|searchbox|combobox|spinbutton|checkbox|Date|tab|link)$/.test(n.role?.value || '')
      && !String(n.name?.value || '').trim());
    assert(!bad.length, `controles sin nombre en ${place}: ${bad.map(n => n.role.value).join()}`);
    return nodes.map(n => n.name?.value);
  };
  for (const view of views) {
    await js(`document.getElementById('tab-${view}').click()`);
    await unnamed(view);
  }
  await js('document.getElementById("tab-diario").click(); document.getElementById("btnNewEntry2").click()');
  const names = await unnamed('el asiento');
  for (const name of ['Cuenta, línea 1', 'Debe, línea 2', 'Haber, línea 2', 'Quitar línea 1']) assert(names.includes(name), `falta «${name}»`);

  // U-12: Escape cierra sin cambios y pregunta si los hay.
  await key('Escape');
  assert(await hidden('entryModal'), 'Escape no cierra un asiento sin tocar');
  await js('document.getElementById("btnNewEntry2").click(); document.getElementById("entryDesc").value = "A medias"');
  await key('Escape');
  assert(!await hidden('entryModal') && !await hidden('confirmModal'), 'Escape descarta el asiento sin preguntar');
  await js('document.getElementById("confirmOk").click()');
  await cdp.waitFor('document.getElementById("entryModal").hidden', 'asiento descartado');

  // U-14: subpestañas con teclado.
  await js('document.getElementById("tab-herramientas").click(); document.getElementById("subtab-mercado").focus()');
  await key('ArrowRight');
  assert(await js('document.getElementById("subtab-prestamos").getAttribute("aria-selected")') === 'true'
    && !await hidden('sub-prestamos'), 'las flechas no cambian de subpestaña');
  await key('Home');

  // Barra principal y subpestañas de Contabilidad con el teclado de verdad.
  const selected = id => js(`document.getElementById('${id}').getAttribute('aria-selected') === 'true'`);
  const shown = id => js(`(() => { const el = document.getElementById('${id}'); return !!el && el.offsetParent !== null; })()`);
  await js('document.getElementById("tab-inicio").click(); document.getElementById("tab-inicio").focus()');
  await key('ArrowRight');
  assert(await selected('tab-contabilidad') && await shown('view-diario'), 'la flecha no abre Contabilidad con el Diario');
  assert(await js('document.activeElement.id') === 'tab-contabilidad', 'el foco no sigue a la pestaña');
  await key('End');
  assert(await selected('tab-herramientas') && await shown('view-herramientas'), 'Fin no va a la última pestaña');
  await js('document.getElementById("tab-contabilidad").click(); document.getElementById("tab-diario").focus()');
  await key('ArrowRight');
  assert(await selected('tab-mayor') && await shown('view-mayor') && !await shown('view-diario'), 'las flechas no cambian de subpestaña en Contabilidad');
  await key('End');
  assert(await selected('tab-informes') && await shown('view-informes'), 'Fin no va a Informes');
  await js('document.getElementById("tab-presupuestos").click()');
  assert(await shown('budgetsBox') && !await shown('view-informes'), 'Presupuestos no se ve en su pestaña');
  await js('document.getElementById("tab-contabilidad").click()');
  assert(await selected('tab-informes') && await shown('view-informes'), 'Contabilidad no recuerda la última subpestaña');
  await key('Home');

  // Menú «Tu cuenta»: se abre con Intro, Escape lo cierra y devuelve el foco;
  // las píldoras de estado se ven siempre, con el menú abierto o cerrado.
  await js('document.querySelector("#accountMenu summary").focus()');
  for (const type of ['keyDown', 'keyUp']) await cdp.send('Input.dispatchKeyEvent', { type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, ...(type === 'keyDown' ? { text: '\r' } : {}) });
  assert(await js('document.getElementById("accountMenu").open'), 'Intro no abre el menú de la cuenta');
  assert(await shown('btnWipe') && await shown('btnLogout') && await shown('syncBadge') && await shown('balanceBadge'), 'menú abierto: faltan opciones o se ocultan las píldoras');
  assert(await js('document.getElementById("accountName").textContent.trim() !== ""'), 'el botón de la cuenta no dice de quién es');
  await key('Escape');
  assert(!await js('document.getElementById("accountMenu").open'), 'Escape no cierra el menú');
  assert(await js('document.activeElement === document.querySelector("#accountMenu summary")'), 'el foco no vuelve al botón del menú');
  assert(await shown('syncBadge') && await shown('balanceBadge'), 'las píldoras de estado no se ven con el menú cerrado');

  // U-11: ninguna vista se sale de la pantalla en un móvil.
  for (const width of [320, 375]) {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width, height: 700, deviceScaleFactor: 2, mobile: false });
    for (const view of views) {
      await js(`document.getElementById('tab-${view}').click()`);
      if (view === 'diario') { // con un asiento a la vista: su fila de botones es lo más ancho
        for (let i = 0; i < 24 && !await js('!!document.querySelector("#diarioList .entry")'); i++) {
          await js('document.getElementById("diarioPrev").click()');
        }
        assert(await js('!!document.querySelector("#diarioList .entry")'), 'no hay ningún asiento que medir');
      }
      const real = await js('document.documentElement.scrollWidth');
      const wide = await js(`[...document.querySelectorAll('header *, main .view.active *, footer *')].filter(el => el.getBoundingClientRect().right > ${width} && !el.closest('.card')).map(el => el.id || el.className || el.tagName).slice(0, 5).join()`);
      // La barra de desplazamiento también quita sitio.
      assert(real <= await js('document.documentElement.clientWidth'), `${view} mide ${real} px en una pantalla de ${width}: ${wide}`);
    }
    // El menú de la cuenta, abierto, cabe en la pantalla.
    await js('document.getElementById("accountMenu").open = true');
    const box = await js('JSON.stringify(document.querySelector("#accountMenu .menu-list").getBoundingClientRect())');
    const r = JSON.parse(box);
    assert(r.left >= 0 && r.right <= width, `el menú de la cuenta se sale en ${width} px: ${box}`);
    await js('document.getElementById("accountMenu").open = false');
    // Y ningún diálogo obliga a deslizar de lado (U-57). Se destapan uno a uno, sin abrirlos.
    const dialogs = await js(`(() => {
      const wide = [];
      for (const backdrop of document.querySelectorAll('.modal-backdrop[hidden]')) {
        const modal = backdrop.querySelector('.modal');
        backdrop.hidden = false;
        if (modal.scrollWidth > modal.clientWidth) wide.push(backdrop.id + ' ' + (modal.scrollWidth - modal.clientWidth) + ' px');
        backdrop.hidden = true;
      }
      return wide.join(', ');
    })()`);
    assert(!dialogs, `en ${width} px hay que deslizar de lado: ${dialogs}`);
  }
  // En un portátil se ve entero, sin deslizarlo; en una ventana baja, con la cabecera fija, se llega a su última opción (U-50).
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 740, deviceScaleFactor: 1, mobile: false });
  await sleep(100); // abierto en el mismo fotograma, Chromium no le pone su alto máximo
  await js('document.getElementById("accountMenu").open = true');
  await cdp.waitFor('(() => { const list = document.querySelector("#accountMenu .menu-list"); return list.scrollHeight <= list.clientHeight; })()',
    'el menú de la cuenta, entero en una ventana de 740 px de alto');
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 600, deviceScaleFactor: 1, mobile: false });
  // El alto máximo del menú llega un poco después que el de la ventana (W-27).
  await cdp.waitFor('(() => { const el = document.getElementById("btnLogout"); el.scrollIntoView({ block: "nearest" }); return el.getBoundingClientRect().bottom <= 600; })()',
    '«Salir» a la vista en una ventana de 600 px de alto');
  await js('document.getElementById("accountMenu").open = false');
  await cdp.send('Emulation.clearDeviceMetricsOverride');
  await js('document.getElementById("tab-inicio").click()');
}

/** Se ejecuta en la página: lo que en los controles de `root` no llega a 3:1 con lo que tiene detrás
 *  (WCAG 1.4.11). El recuadro del foco, que además mide 2 px o más (U-71); y el borde de las casillas y
 *  de las pestañas elegidas y el color de las casillas marcadas (U-72). Los enlaces los pinta el navegador.
 *  Y, a 4,5:1, el texto de ejemplo (U-73). Con el contraste alto de Windows, también lo que dibujan los
 *  gráficos en HTML y SVG, y sus letras a 4,5:1 (U-74). */
function faintMarks(root) {
  const rgba = text => { const [r, g, b, a = 1] = text.match(/[\d.]+/g).map(Number); return [r, g, b, a]; };
  const light = color => color.slice(0, 3).map(v => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0.05);
  // Lo translúcido se ve sobre la primera capa opaca.
  const behind = el => {
    const layers = [];
    for (let p = el; p && layers.at(-1)?.[3] !== 1; p = p.parentElement) layers.push(rgba(getComputedStyle(p).backgroundColor));
    return layers.reduceRight((under, [r, g, b, a]) => [r, g, b].map((v, i) => v * a + under[i] * (1 - a)));
  };
  const ratio = (color, under) => { const [a, b] = [rgba(color), under].map(light).sort((x, y) => y - x); return a / b; };
  const found = new Set(), forced = matchMedia('(forced-colors: active)').matches;
  let seen = 0;
  for (const el of root.querySelectorAll('button, input, select, summary, [tabindex="0"]')) {
    if (el.disabled || !el.getClientRects().length) continue;
    el.focus({ preventScroll: true });
    if (document.activeElement !== el) continue;
    seen += 1;
    const name = el.id || el.className || el.tagName, style = getComputedStyle(el), inside = parseFloat(style.outlineOffset) < 0;
    const ring = ratio(style.outlineColor, behind(inside ? el : el.parentElement));
    // Por dentro, lo que tapa el borde del propio control apenas cambia: no cuenta.
    const thick = parseFloat(style.outlineWidth) - (inside ? parseFloat(style.borderTopWidth) : 0);
    if (style.outlineStyle !== 'solid' || thick < 2 || ring < 3) found.add(`el foco de ${name} (${ring.toFixed(2)}:1, ${thick} px)`);
    if (el.placeholder) {
      const { color, opacity } = getComputedStyle(el, '::placeholder'), text = ratio(color, behind(el));
      if (text < 4.5 || opacity !== '1') found.add(`el texto de ejemplo de ${name} (${text.toFixed(2)}:1)`);
    }
    const check = el.type === 'checkbox';
    if (check && forced) continue; // la pinta el navegador
    if (!check && !el.matches('input, select, [role="tab"][aria-selected="true"]')) continue;
    const edge = Math.min(...(check ? [el.parentElement] : [el, el.parentElement]).map(x => ratio(check ? style.accentColor : style.borderTopColor, behind(x))));
    if (!check && style.borderTopStyle !== 'solid' || edge < 3) found.add(`${check ? 'la marca' : 'el borde'} de ${name} (${edge.toFixed(2)}:1)`);
  }
  if (!seen) found.add('ningún control que mirar');
  if (forced) for (const el of root.querySelectorAll('.hbar-track > *, .legend-chip i, .heat-swatch, .budget-bar > *, .dot, .assets-chart :is(text, line, path, rect), .heatmap :is(text, rect)')) {
    if (!el.getClientRects().length) continue;
    // Basta con que se vea el relleno, el borde o la sombra. Un área translúcida la delimita su línea.
    const style = getComputedStyle(el), svg = el.closest('svg');
    if (svg && style.stroke === 'none' && style.fillOpacity !== '1') continue;
    const drawn = svg ? [style.fill, style.stroke] : [style.backgroundColor, style.backgroundImage, style.boxShadow, parseFloat(style.borderTopWidth) ? style.borderTopColor : ''];
    const best = Math.max(0, ...drawn.flatMap(x => x.match(/rgba?\([^)]+\)/) ?? []).filter(color => rgba(color)[3]).map(color => ratio(color, behind((svg || el).parentElement))));
    if (best < (el.tagName === 'text' ? 4.5 : 3)) found.add(`${el.getAttribute('class') || el.tagName} (${best.toFixed(2)}:1)`);
    if (el.matches('.heatmap rect:not([fill-opacity])') && ratio(style.fill, behind(svg.parentElement)) > 1.5) found.add('un día sin gasto parece el de más gasto');
  }
  return [...found];
}

/** U-28 y U-36: con teclado y ratón de verdad, el foco no se pierde al repintar
 *  y el dibujo de un icono también es su botón. */
async function focusScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const press = async (key, code, text, modifiers = 0) => {
    for (const type of ['keyDown', 'keyUp']) {
      await cdp.send('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: code, modifiers, ...(text && type === 'keyDown' ? { text } : {}) });
    }
  };
  const tab = back => press('Tab', 9, undefined, back ? 8 : 0), enter = () => press('Enter', 13, '\r');
  const type = async text => { await js('document.activeElement.select()'); await cdp.send('Input.insertText', { text }); };
  const focused = (sel, i) => js(`document.activeElement === document.querySelectorAll(${JSON.stringify(sel)})[${i}]`);
  const where = () => js('(() => { const el = document.activeElement; return `${el.tagName} ${el.id || el.className} ${JSON.stringify({ ...el.dataset })}`; })()');
  const system = features => cdp.send('Emulation.setEmulatedMedia', { features: Object.entries(features).map(([name, value]) => ({ name, value })) });
  // Dos cambios seguidos pueden caer en el mismo fotograma, y entonces el navegador no avisa de ninguno: se espera a que la app aplique cada tema.
  const theme = async () => {
    for (const scheme of ['dark', 'light']) {
      await system({ 'prefers-color-scheme': scheme });
      await cdp.waitFor(`document.documentElement.dataset.theme === '${scheme}'`, `el tema ${scheme} del sistema`);
    }
  };
  const resize = width => cdp.send('Emulation.setDeviceMetricsOverride', { width, height: 600, deviceScaleFactor: 1, mobile: false });
  // Como una persona: el puntero pasa por el asiento, que entonces enseña sus botones, aprieta y suelta una décima después.
  const click = async sel => {
    const [over, at] = await js(`(() => {
      const el = document.querySelector(${JSON.stringify(sel)});
      el.scrollIntoView({ block: 'center', behavior: 'instant' });
      return [el.closest('.entry') || el, el].map(x => { const r = x.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; });
    })()`);
    const button = { button: 'left', clickCount: 1 };
    for (const [event, point] of [['mouseMoved', over], ['mouseMoved', at], ['mousePressed', { ...at, ...button }], ['mouseReleased', { ...at, ...button }]]) {
      await cdp.send('Input.dispatchMouseEvent', { type: event, ...point });
      await sleep(100);
    }
  };

  // 60 asientos este mes: el diario enseña 50.
  await js(`fetch('/api/data').then(r => r.json()).then(({ data }) => {
    const [bank, food] = ['Activo', 'Gasto'].map(type => data.accounts.find(a => a.type === type && !a.archived).id);
    const now = new Date(), date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(n => String(n).padStart(2, '0')).join('-');
    data.entries = Array.from({ length: 60 }, (_, i) => ({ id: 'foco' + i, n: i + 1, date, desc: 'Foco ' + i,
      lines: [{ accountId: food, debit: 1, credit: 0 }, { accountId: bank, debit: 0, credit: 1 }] }));
    Object.assign(data, { seq: 61, budgets: {}, recurring: [] });
    return fetch('/api/data', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  }).then(r => { if (!r.ok) throw new Error(r.status); })`);
  await cdp.send('Page.reload');
  await sleep(300);
  await cdp.waitFor('document.readyState === "complete" && document.getElementById("authOverlay")?.hidden === true', 'entrada');
  await js('document.getElementById("tab-diario").click(); document.getElementById("btnDiarioMore").focus()');
  await enter();
  assert(await focused('#diarioList .entry', 50), `«Mostrar más» pierde el foco: ${await where()}`);
  await js('document.querySelectorAll("#diarioList [data-del]")[2].focus()');
  const next = await js('document.querySelectorAll("#diarioList .entry")[3].textContent');
  await enter();
  await cdp.waitFor('!document.getElementById("confirmModal").hidden', 'confirmación con el teclado');
  await tab();
  await enter();
  await cdp.waitFor('document.querySelectorAll("#diarioList .entry").length === 59', 'asiento eliminado');
  assert(await focused('#diarioList .entry', 2) && await js('document.activeElement.textContent') === next,
    `eliminar un asiento pierde el foco: ${await where()}`);

  // Presupuestos: Tab lanza el cambio y sigue a la casilla siguiente.
  await js('document.getElementById("tab-presupuestos").click(); document.querySelector("#budgetsBox input").focus()');
  await type('120');
  await tab();
  assert(await focused('#budgetsBox input', 1), `cambiar un límite pierde el foco: ${await where()}`);
  assert(await js('document.querySelector("#budgetsBox .budget-row").textContent.includes("120,00") && !document.querySelector("#budgetsBox .budget-note").hidden'),
    'el límite nuevo no se ve');
  for (const [i, limit] of ['120', ''].entries()) { // con límite anterior y sin él
    await js(`document.querySelectorAll('#budgetsBox input')[${i}].focus()`);
    await type('1e');
    await tab();
    await cdp.waitFor('!document.getElementById("msgModal").hidden', 'aviso del límite ilegible');
    await enter();
    assert(await focused('#budgetsBox input', i) && await js(`document.activeElement.value === '${limit}' && !document.activeElement.validity.badInput`),
      `tras el aviso no se vuelve a la casilla con su límite: ${await where()}`);
  }
  // D-140: si el sistema cambia de tema mientras se escribe un límite, no se pierde lo escrito.
  await js('document.querySelector("#budgetsBox input").focus()');
  await type('125');
  await theme();
  await sleep(100);
  assert(await focused('#budgetsBox input', 0) && await js('document.activeElement.value') === '125', `al cambiar el tema del sistema se pierde el límite a medio escribir: ${await where()}`);
  await system({});
  await tab();
  assert(await focused('#budgetsBox input', 1) && await js('document.querySelector("#budgetsBox .budget-row").textContent.includes("125,00")'), `el límite no se guarda tras cambiar el tema: ${await where()}`);

  // D-141: el tema y el ancho solo repintan los gráficos. Si la lista se rehace a medio pulsar, el navegador no envía el clic.
  await js('document.getElementById("tab-diario").click()');
  for (const [what, change] of [['el tema', theme], ['el ancho', () => resize(1100)]]) {
    await js('document.getElementById("searchDiario").focus()');
    await type('Foco');
    await change();
    await sleep(280); // el ancho se atiende 200 ms después
    await click('#diarioList [data-edit]');
    assert(!await js('document.getElementById("entryModal").hidden'), `si ${what} cambia mientras se busca, el primer clic en «Editar» se pierde`);
    await press('Escape', 27);
  }
  await js('(() => { const box = document.getElementById("searchDiario"); box.value = ""; box.dispatchEvent(new Event("input")); })()');
  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 0, y: 0 }); // fuera de los gráficos, que marcan el punto más cercano
  const charts = view => js(`[...document.querySelectorAll('#view-${view} :is(canvas, svg[role="img"])')].map(el => (el.getContext ? el.toDataURL() : el.outerHTML)).join()`);
  for (const [i, view] of VIEWS.entries()) {
    const open = `document.getElementById('tab-${view}').click()`;
    await js(`${open}; window.e2eControls = [...document.querySelectorAll('main :is(button, input, select, textarea)')]`);
    const before = await charts(view);
    await system({ 'prefers-color-scheme': i % 2 ? 'light' : 'dark' });
    await resize(i % 2 ? 1100 : 500);
    await sleep(280);
    const lost = await js(`e2eControls.filter(el => !el.isConnected).map(el => el.id || JSON.stringify({ ...el.dataset })).join(', ')`);
    assert(!lost, `en ${view}, cambiar el tema y el ancho rehace ${lost}`);
    const after = await charts(view);
    await js(open);
    assert(after === await charts(view), `en ${view}, los gráficos no quedan como al volver a entrar`);
    assert((after !== before) === ['inicio', 'mayor', 'informes'].includes(view), `en ${view}, los gráficos ${after === before ? 'no se repintan' : 'cambian'}`);
  }
  await system({});
  await cdp.send('Emulation.clearDeviceMetricsOverride');

  // Cuentas: el clic cae en el dibujo del lápiz, y archivar no pierde el sitio.
  await js('document.getElementById("tab-cuentas").click()');
  await click('[data-acc-edit] svg');
  assert(!await js('document.getElementById("accountModal").hidden'), 'el dibujo del icono no responde al clic');
  await press('Escape', 27);
  const used = '#accountsList [data-acc-del][aria-label^="Archivar"]';
  const at = await js(`(() => { const b = document.querySelector('${used}'); b.focus(); return [...document.querySelectorAll('#accountsList .acc-row')].indexOf(b.closest('.acc-row')); })()`);
  await enter();
  assert(await focused('#accountsList .acc-row', at), `archivar una cuenta pierde el foco: ${await where()}`);

  // U-68: el foco no se queda debajo de lo que flota: al retroceder con Mayús+Tab, la cabecera fija; al avanzar, el aviso de versión nueva.
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 740, height: 600, deviceScaleFactor: 1, mobile: false });
  await js('document.getElementById("tab-diario").click(); document.getElementById("updateNotice").hidden = false');
  await sleep(100);
  assert(await js('getComputedStyle(document.querySelector(".topbar")).position === "sticky" && !/^rgba|transparent/.test(getComputedStyle(document.querySelector(".topbar")).backgroundColor)'), 'la cabecera fija deja ver lo que pasa por debajo');
  for (const [over, back] of [['.topbar', true], ['.update-notice', false]]) {
    const covered = () => js(`(() => {
      const [at, over] = [document.querySelectorAll('#diarioList button')[31], document.querySelector('${over}')].map(el => el.getBoundingClientRect());
      return at.top < over.bottom && at.bottom > over.top && at.left < over.right && at.right > over.left;
    })()`);
    await js(`(() => {
      const buttons = document.querySelectorAll('#diarioList button'), at = buttons[31].getBoundingClientRect(), over = document.querySelector('${over}').getBoundingClientRect();
      buttons[${back ? 32 : 30}].focus({ preventScroll: true });
      scrollBy({ top: ${back ? 'at.bottom - over.bottom' : 'at.top - over.top'}, behavior: 'instant' });
    })()`);
    assert(await covered(), `el botón de la prueba no empieza debajo de ${over}`);
    await tab(back);
    assert(await focused('#diarioList button', 31), `la tecla lleva a otro sitio: ${await where()}`);
    assert(!await covered(), `el foco se queda debajo de ${over}`);
  }
  await js('document.getElementById("updateNotice").hidden = true');
  // U-70: en estrecho, la fila de pestañas se desliza y no recorta el anillo del foco.
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 320, height: 600, deviceScaleFactor: 1, mobile: false });
  await js('document.getElementById("tab-inicio").focus()');
  await press('ArrowRight', 39);
  assert(await js(`(() => {
    const style = getComputedStyle(document.activeElement), [tab, row] = [document.activeElement, document.querySelector('.tabs')].map(el => el.getBoundingClientRect());
    return document.activeElement.id === 'tab-contabilidad' && style.outlineStyle === 'solid' && tab.top - parseFloat(style.outlineWidth) - parseFloat(style.outlineOffset) >= row.top - .5;
  })()`), 'la fila de pestañas recorta el anillo del foco');
  // U-71 y U-72: en los dos temas, el recuadro del foco, las casillas y lo elegido se distinguen de lo que tienen
  // detrás: vistas, menú, avisos y diálogos. Primero a 320 px, donde las pestañas llevan el recuadro por dentro.
  // U-74: y con el contraste alto de Windows, con la paleta contraria al tema, también las barras y las líneas.
  for (const [width, ...looks] of [[320, ['light'], ['dark']], [1280, ['light'], ['dark'], ['light', 'dark'], ['dark', 'light']]]) {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width, height: 600, deviceScaleFactor: 1, mobile: false });
    for (const [theme, palette] of looks) {
      await system(palette ? { 'forced-colors': 'active', 'prefers-color-scheme': palette } : {});
      const faint = await js(`(() => {
        const faintMarks = ${faintMarks}, page = document.documentElement, was = page.dataset.theme, menu = document.getElementById('accountMenu'), found = [];
        const look = (where, root) => found.push(...faintMarks(root).map(x => where + ': ' + x));
        page.dataset.theme = '${theme}';
        for (const id of ${JSON.stringify([...VIEWS.map(view => 'tab-' + view), 'subtab-prestamos', 'subtab-rendimientos'])}) {
          document.getElementById(id).click();
          look(id, document.getElementById('main'));
        }
        look('cabecera', document.querySelector('.topbar'));
        menu.open = true;
        look('menú', menu);
        menu.open = false;
        document.getElementById('authOverlay').classList.remove('booting'); // si no, tarda medio segundo en verse
        for (const el of document.querySelectorAll('#conflictBar, #offlineBar, #updateNotice, #authOverlay, .modal-backdrop')) {
          const parts = [el, ...el.querySelectorAll('[hidden]')].filter(part => part.hidden); // con cada uno de sus pasos
          for (const part of parts) part.hidden = false;
          look(el.id, el);
          for (const part of parts) part.hidden = true;
        }
        page.dataset.theme = was;
        return found;
      })()`);
      assert(!faint.length, `con el tema ${theme}${palette ? ` y una paleta de contraste ${palette}` : ''}, a ${width} px, no se distingue: ${faint.join(', ')}`);
    }
  }
  const missing = await js(`['.hbar-fill', '.wf-zero', '.legend-chip i', '.heat-swatch', '.budget-bar .fill', '.budget-pace', '.dot', '.assets-chart text', '.heatmap rect'].filter(sel => !document.querySelector('main ' + sel)).join()`);
  assert(!missing, `no se ha mirado ${missing}`);
  // Al activarlo con la app abierta, los lienzos se repintan con las letras de esa paleta, no con las del tema elegido.
  await js(`(() => {
    const { prototype } = CanvasRenderingContext2D, { fillText } = prototype;
    window.e2eInks = new Set();
    prototype.fillText = function (...args) { e2eInks.add(this.fillStyle); return fillText.apply(this, args); };
    window.e2eTheme = localStorage.getItem('neverred_theme');
    localStorage.setItem('neverred_theme', 'light');
    document.getElementById('tab-inicio').click();
  })()`);
  await system({ 'prefers-color-scheme': 'dark' });
  await sleep(100);
  await js('e2eInks.clear()');
  await system({ 'prefers-color-scheme': 'dark', 'forced-colors': 'active' });
  await cdp.waitFor('e2eInks.size > 0', 'los lienzos repintados con el contraste alto');
  const [inks, letters] = await js(`(() => { const g = document.createElement('canvas').getContext('2d'); g.fillStyle = getComputedStyle(document.body).color; return [[...e2eInks].join(), g.fillStyle]; })()`);
  assert(inks === letters, `con el contraste alto, un lienzo escribe con ${inks} en vez de ${letters}`);
  // El error de una casilla y el sitio donde cae un valor de Mercado, que se marcaban con una sombra: se ven y no mueven nada.
  await js(`document.getElementById('tab-herramientas').click(); document.getElementById('subtab-mercado').click(); document.activeElement.blur();
    document.getElementById('marketList').innerHTML = '<div class="card ticker-card">Valor</div>'.repeat(3); document.getElementById('marketSymbol').scrollIntoView({ block: 'center' })`);
  // Solo el elemento: en la cabecera puede cambiar otra cosa, como el aviso de guardado.
  const picture = async (el, change) => {
    await js(change);
    await sleep(100);
    const clip = await js(`(() => { const box = document.querySelector('${el}').getBoundingClientRect(); return { x: box.x + scrollX - 8, y: box.y + scrollY - 8, width: box.width + 16, height: box.height + 16, scale: 1 }; })()`);
    return [(await cdp.send('Page.captureScreenshot', { format: 'png', clip })).data, await js(`[...document.querySelectorAll('#sub-mercado :is(input, button, .card)')].map(el => { const text = document.createRange(); text.selectNodeContents(el); return Math.round(text.getBoundingClientRect().top * 10); }).join()`)];
  };
  for (const [what, el, name, value] of [['el error de una casilla', '#marketSymbol', 'aria-invalid', 'true'],
    ...['before', 'after'].map(side => ['dónde cae un valor de Mercado', '#marketList .card:nth-child(2)', 'class', `card ticker-card drop-${side}`])]) {
    const set = text => `document.querySelector('${el}').setAttribute('${name}', '${text}')`;
    const off = set(name === 'class' ? 'card ticker-card' : 'false');
    const [plain, marked, again] = [await picture(el, off), await picture(el, set(value)), await picture(el, off)];
    assert(plain[0] === again[0] && plain[0] !== marked[0], `con el contraste alto no se ve ${what}`);
    assert(plain[1] === marked[1], `al marcar ${what} se mueve la página`);
  }
  await js(`e2eTheme ? localStorage.setItem('neverred_theme', e2eTheme) : localStorage.removeItem('neverred_theme')`);
  // Y la sección y la subsección elegidas son las únicas con borde.
  const [chosen, framed] = await js(`(() => {
    const color = (el, side) => getComputedStyle(el)[side], bar = document.querySelector('.topbar');
    const tabs = [...document.querySelectorAll('.tabs .tab, #view-herramientas .subtab')];
    return [tab => tab.getAttribute('aria-selected') === 'true', tab => color(tab, 'borderTopColor') !== color(bar, 'backgroundColor')]
      .map(is => tabs.filter(is).map(tab => tab.id).join());
  })()`);
  assert(framed === chosen, `con el contraste alto no se sabe cuál es la sección elegida: ${framed}`);
  await system({});
  // U-69: también se ve entero en los resultados de un simulador, más altos que la ventana con su tabla abierta.
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1024, height: 600, deviceScaleFactor: 1, mobile: false });
  // Con una letra ancha, como la de Linux, la cabecera pasa a dos filas; la app mide su alto en el fotograma siguiente.
  await cdp.waitFor('innerWidth === 1024 && document.documentElement.style.getPropertyValue("--header-height") === document.querySelector(".topbar").offsetHeight + "px"', 'alto de la cabecera', 5000);
  await js('document.getElementById("tab-herramientas").click(); document.getElementById("subtab-prestamos").click(); document.getElementById("loanDetails").open = true; document.getElementById("btnLoanCalc").focus()');
  await tab();
  const cut = await js(`(() => {
    const el = document.activeElement, box = el.getBoundingClientRect(), { outlineWidth, outlineOffset } = getComputedStyle(el);
    if (!el.matches('.sim-out') || el.scrollHeight <= el.clientHeight) return 'el caso no se reproduce';
    return Math.max(document.querySelector('.topbar').getBoundingClientRect().bottom - box.top, box.bottom - innerHeight) + parseFloat(outlineWidth) + parseFloat(outlineOffset);
  })()`);
  assert(cut <= 0, `al recuadro del foco de los resultados del simulador le falta un lado: ${cut}`);
  await cdp.send('Emulation.clearDeviceMetricsOverride');
  await cdp.waitFor('document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  await js('document.getElementById("tab-inicio").click()');
  await js(`window.e2eClick = id => { const el = document.getElementById(id); el.focus(); el.click(); }`); // lo borró la recarga
}

/** Dos cuentas en el mismo navegador (D-131), abrir la app sin servidor (U-39) y salir
 *  sin conexión (D-132). Empieza y acaba en la pantalla de acceso. */
async function offlineScenario(cdp, stopServer, startServerAgain) {
  const js = expr => cdp.evaluate(expr);
  const email = `sinred-${Date.now()}@neverred.test`;
  const other = `otra-${Date.now()}@neverred.test`;
  const inApp = label => cdp.waitFor('document.getElementById("authOverlay").hidden', label);
  const badge = (text, label) => cdp.waitFor(`document.getElementById("syncBadge").textContent.includes(${JSON.stringify(text)})`, label, 20000);
  const entries = () => js('fetch("/api/data").then(r => r.json()).then(d => (d.data.entries || []).map(e => e.desc).join())');
  const submit = (form, values) => js(`(() => {
    for (const [id, value] of Object.entries(${JSON.stringify(values)})) document.getElementById(id).value = value;
    document.getElementById('${form}').requestSubmit();
  })()`);
  const addEntry = desc => js(`(() => {
    document.getElementById('btnNewEntry').click();
    document.getElementById('entryDesc').value = ${JSON.stringify(desc)};
    const rows = document.querySelectorAll('#entryLines tr');
    rows[0].querySelectorAll('input')[0].value = '25';
    rows[1].querySelectorAll('input')[1].value = '25';
    document.getElementById('btnSaveEntry').click();
  })()`);
  const reload = async (ready, label) => {
    await js('window.antes = true');
    await cdp.send('Page.reload');
    await cdp.waitFor(`!window.antes && document.readyState === "complete" && ${ready}`, label);
  };

  await js('document.getElementById("tabRegister").click()');
  await submit('formRegister', { regName: 'Sin red', regEmail: email, regPassword: PASSWORD });
  await skipSecondFactor(cdp);
  await cdp.waitFor('!document.getElementById("welcomeModal").hidden', 'bienvenida de la cuenta nueva');
  await js('document.getElementById("btnSkipWelcome").click()');
  await cdp.waitFor('!document.getElementById("consentModal").hidden', 'consentimiento');
  await js('document.getElementById("btnConsentNo").click()');
  await leaveTour(cdp);
  await addEntry('Con conexión');
  await badge('sincronizado', 'primer guardado');

  // D-131: en otra pestaña se entra con otra cuenta. La cookie es una para las dos.
  await js(`fetch('/api/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: 'Otra', email: '${other}', password: ${JSON.stringify(PASSWORD)} }) }).then(r => r.status)`);
  await addEntry('Escrito en la primera');
  await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'acceso al dejar de ser su sesión');
  assert(await entries() === '', `el libro de una cuenta acabó en la otra: ${await entries()}`);
  assert(await js('document.getElementById("authBackendNote").textContent.includes("Tu sesión ha terminado")'),
    'no se explica por qué se vuelve a pedir la contraseña');
  await submit('formLogin', { loginEmail: email, loginPassword: PASSWORD });
  await inApp('vuelta a la primera cuenta');
  await badge('sincronizado', 'subida de lo que quedó pendiente');
  assert(await entries() === 'Con conexión,Escrito en la primera', `se perdió lo escrito: ${await entries()}`);

  // U-39: sin servidor se abre la copia; al volver, sube sin preguntar nada.
  await stopServer();
  await reload('document.getElementById("btnWorkOffline")?.hidden === false', 'copia ofrecida sin servidor');
  assert(await js('document.getElementById("authForms").hidden && document.activeElement.id === "btnWorkOffline"'),
    'sin servidor se sigue pidiendo la contraseña');
  await js('document.getElementById("btnWorkOffline").click()');
  await inApp('entrada sin conexión');
  await addEntry('Sin conexión');
  await startServerAgain();
  await js('window.dispatchEvent(new Event("online"))');
  await badge('sincronizado', 'subida al volver la conexión');
  assert(await js('document.getElementById("conflictBar").hidden'), 'pregunta sin que haya nada que elegir');
  assert(await entries() === 'Con conexión,Escrito en la primera,Sin conexión', `faltan asientos: ${await entries()}`);

  // D-132: salir sin conexión también cierra la sesión del servidor, al volver.
  await stopServer();
  await js('document.getElementById("btnLogout").click()');
  await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'salida sin conexión');
  await startServerAgain();
  assert(await js('fetch("/api/me").then(r => r.status)') === 200, 'el caso no se reproduce: la sesión ya estaba cerrada');
  await reload('document.getElementById("authForms")?.hidden === false', 'acceso tras salir sin conexión');
  assert(await js('fetch("/api/me").then(r => r.status)') === 401, 'la sesión sigue abierta en el servidor');
}

/** D-75: cerrar la sesión no impide abrir la app sin conexión. */
async function offlineAfterLogout(cdp, stopServer) {
  const js = expr => cdp.evaluate(expr);
  await sleep(300);
  assert(await js('navigator.serviceWorker.getRegistrations().then(r => r.length)') === 1, 'salir elimina el service worker');
  const keys = await js('caches.keys().then(async ks => { const out = []; for (const k of ks) for (const r of await (await caches.open(k)).keys()) out.push(r.url); return out; })');
  assert(keys.length > 10 && !keys.some(u => u.includes('/api/')), 'la caché está vacía o tiene respuestas de la API');
  await stopServer();
  await js('window.antes = true');
  await cdp.send('Page.reload');
  await cdp.waitFor('!window.antes && document.readyState === "complete" && document.getElementById("authOverlay")?.hidden === false',
    'pantalla de acceso sin servidor');
}

/** D-39: editar o duplicar un asiento conserva sus cuentas archivadas. */
async function archivedScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const synced = () => cdp.waitFor(
    'document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  const onServer = () => js('fetch("/api/data").then(r => r.json()).then(d => d.data)');
  const original = (await onServer()).entries.find(e => e.lines.length === 3);
  const [line] = original.lines.filter(l => l.credit > 0);
  await js(`document.getElementById('tab-cuentas').click();
    document.querySelector('[data-acc-del="${line.accountId}"]').click();
    document.getElementById('tab-diario').click()`);
  await synced();
  assert((await onServer()).accounts.find(a => a.id === line.accountId).archived, 'la cuenta no se archivó');

  const amounts = e => JSON.stringify(e.lines.map(l => [l.accountId, l.debit, l.credit]));
  const options = () => js(`[...document.querySelectorAll('#entryLines option[value="${line.accountId}"]')].map(o => o.textContent)`);
  for (const [action, desc] of [['edit', 'Solo cambia el texto'], ['dupe', 'Copia con archivada']]) {
    await js(`document.querySelector('[data-${action}="${original.id}"]').click()`);
    const shown = await options();
    assert(shown.length === 1 && shown[0].includes('archivada'), `la cuenta archivada no se señala al usar ${action}`);
    await js(`document.getElementById('entryDesc').value = '${desc}'; document.getElementById('btnSaveEntry').click()`);
    await synced();
    const saved = (await onServer()).entries.find(e => e.desc === desc);
    assert(saved && amounts(saved) === amounts(original), `${action} cambió cuentas o importes`);
    assert(!saved.lines.some(l => 'invalid' in l), `${action} guardó un campo interno del formulario`);
  }
  await js('document.getElementById("btnNewEntry").click()');
  assert((await options()).length === 0, 'un asiento nuevo ofrece la cuenta archivada');
  await js('document.getElementById("btnCancelEntry").click()');
}

/** N-20: el saldo inicial de una cuenta llega al servidor como un asiento cuadrado. */
async function openingScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  await js(`(() => {
    document.getElementById('tab-cuentas').click();
    document.getElementById('btnNewAccount').click();
    document.getElementById('accName').value = 'Hipoteca E2E';
    const type = document.getElementById('accType');
    type.value = 'Pasivo';
    type.dispatchEvent(new Event('change', { bubbles: true }));
    document.getElementById('accOpening').value = '90000.5';
    document.getElementById('accountForm').requestSubmit();
  })()`);
  await cdp.waitFor('document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  const { accounts, entries } = await js('fetch("/api/data").then(r => r.json()).then(d => d.data)');
  const id = name => accounts.find(a => a.name === name)?.id;
  const entry = entries.find(e => e.desc === 'Saldo inicial: Hipoteca E2E');
  assert(entry && JSON.stringify(entry.lines.map(l => [l.accountId, l.debit, l.credit])) === JSON.stringify([
    [id('Hipoteca E2E'), 0, 90000.5], [id('Capital inicial'), 90000.5, 0]]), `el saldo inicial no se guarda bien: ${JSON.stringify(entry)}`);
  assert((await js('document.getElementById("accountsList").textContent')).includes('90.000,50'), 'la cuenta no enseña su saldo inicial');
}

/** Accesos rápidos (U-77), fechas (U-79), tablas abiertas (U-76) y gallego, que Chromium no trae (D-142). */
async function quickScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const click = id => js(`document.getElementById('${id}').click()`);
  const synced = () => cdp.waitFor('document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'sincronizado', 20000);
  /** Con la cuenta en un idioma y, si se dice, este navegador en otro. */
  const reload = async (lang, browser = lang) => {
    await js(`fetch('/api/me', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: '{"lang":"${lang}"}' }).then(r => r.status)`);
    await js(`localStorage.setItem('neverred_lang', '${browser}'); window.antes = true`);
    await cdp.send('Page.reload');
    await cdp.waitFor(`!window.antes && document.readyState === 'complete' && document.documentElement.lang === '${lang}' && document.getElementById('authOverlay')?.hidden === true`, 'recarga en ' + lang);
  };
  /** Código de la cuenta de cada línea y campos con el 0,00 de ejemplo. */
  const form = async id => {
    await click('tab-inicio');
    await click(id);
    return js(`(() => {
      const rows = [...document.querySelectorAll('#entryLines tr')];
      return { codes: rows.map(tr => tr.querySelector('select').selectedOptions[0]?.textContent.split(' · ')[0]).join(),
        hints: rows.map(tr => [...tr.querySelectorAll('input')].map(el => (el.placeholder ? '0' : '-')).join('')).join(), desc: document.getElementById('entryDesc').value };
    })()`);
  };
  const same = (got, want, what) => assert(JSON.stringify(got) === JSON.stringify(want), `${what}: ${JSON.stringify(got)}`);
  /** Guarda el asiento abierto con estas cuentas e importe. */
  const enter = (amount, ...codes) => js(`(() => {
    const [debit, credit] = document.querySelectorAll('#entryLines tr');
    [debit, credit].forEach((tr, i) => { const select = tr.querySelector('select'); select.value = [...select.options].find(o => o.textContent.startsWith(${JSON.stringify(codes)}[i] + ' · ')).value; });
    debit.querySelectorAll('input')[0].value = credit.querySelectorAll('input')[1].value = '${amount}';
    document.getElementById('entryForm').requestSubmit();
  })()`);
  same(await form('btnQuickIncome'), { codes: '570,700', hints: '0-,-0', desc: 'Sueldo' }, 'cuentas de «Cobrar sueldo»');
  await enter('5000', '570', '700');
  same(await form('btnQuickExpense'), { codes: '600,570', hints: '0-,-0', desc: 'Gasto' }, 'cuentas de «Pagar gasto»');
  assert(await js('document.activeElement.id') === 'entryDesc', 'el foco no empieza en la descripción');
  await enter('2500.5', '601', '572'); // más que las devoluciones de los pasos anteriores
  await synced();
  await click('tab-diario');
  const day = await js(`(() => { const el = [...document.querySelectorAll('#diarioList .entry')].find(x => x.textContent.includes('Gasto')).querySelector('time'); return [el.textContent, el.dateTime].join(' '); })()`);
  assert(day.replace(/^(\d\d)\/(\d\d)\/(\d{4}) \3-\2-\1$/, 'bien') === 'bien', `la fecha del diario sale como «${day}»`);

  // La tabla de un gráfico no se cierra al cambiar el tema, el mes o el ancho, y lo que enseña es lo mismo que recién pintado.
  await click('tab-informes');
  const tables = `['assetsBox', 'savingsBox', 'heatBox', 'waterfallBox'].map(id => document.querySelector('#' + id + ' details'))`;
  same(await js(`window.nrTables = ${tables}, nrTables.map(Boolean)`), [true, true, true, true], 'gráficos con su tabla');
  await js('nrTables.forEach(el => { el.open = true; })');
  const kept = what => cdp.waitFor(`${tables}.every((el, i) => el === nrTables[i] && el.open)`, `las tablas siguen abiertas ${what}`, 3000);
  const theme = () => js('document.documentElement.dataset.theme');
  for (const was of [await theme(), null]) { // de ida y de vuelta
    const before = was ?? await theme();
    await js(`document.querySelector('header [data-theme-toggle]').click()`);
    await cdp.waitFor(`document.documentElement.dataset.theme !== '${before}'`, 'cambio de tema');
    await kept('al cambiar el tema');
  }
  const painted = () => js(`['assetsBox', 'savingsBox', 'heatBox', 'waterfallBox'].map(id => document.getElementById(id).innerHTML.replace(/ open=""/g, '')).join('')`);
  const updated = await painted();

  // En gallego, con un navegador que no lo trae, también al volver a pintarlo todo desde el principio. Aquí
  // se recordaba el español: manda la cuenta, y de lo ya pintado no queda nada en el otro idioma (U-83).
  await reload('gl', 'es');
  same(await js(`[document.querySelector('#view-inicio h2').textContent.split(',')[0], document.getElementById('balanceBadge').textContent,
      document.getElementById('syncBadge').title, document.getElementById('appVersion').title]`),
    ['Ola', '✓ Cadrado', 'Datos sincronizados coa base de datos', 'Versión da aplicación'], 'textos al entrar con la cuenta en otro idioma');
  same(await form('btnQuickExpense'), { codes: '601,572', hints: '0-,-0', desc: 'Gasto' }, 'cuentas recordadas tras recargar');
  await click('btnCancelEntry');
  const months = 'Xaneiro Febreiro Marzo Abril Maio Xuño Xullo Agosto Setembro Outubro Novembro Decembro'.split(' '), now = new Date();
  await click('tab-diario');
  same(await js('document.getElementById("diarioMonthLabel").textContent'), `${months[now.getMonth()]} de ${now.getFullYear()}`, 'mes del diario en gallego');
  await click('tab-informes');
  same(await js('[...document.querySelectorAll("#heatBox svg text[x=\'0\']")].map(el => el.textContent).join("")'), 'LMVD', 'días del calendario en gallego');
  assert(/^[\d.]+,\d\d\u00a0€$/.test(await js('document.getElementById("kpiAssets").textContent')), 'los importes en gallego no tienen el formato de España');
  await reload('es');
  await click('tab-informes');
  assert(await painted() === updated, 'un gráfico repintado sin rehacer su tabla no queda como recién pintado');
  await js(`window.e2eClick = id => { const el = document.getElementById(id); el.focus(); el.click(); }`); // lo borró la recarga
}

/** N-17: «Nuevo asiento» del icono de la app instalada, con ella cerrada y abierta. */
async function shortcutScenario(cdp, app) {
  const js = expr => cdp.evaluate(expr);
  const opened = async what => {
    await cdp.waitFor('document.getElementById("entryModal")?.hidden === false', `asiento nuevo ${what}`);
    assert(await js('document.activeElement.id === "entryDesc" && location.hash === ""'), `foco o dirección inesperados ${what}`);
    await js('document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))');
    assert(await js('document.getElementById("entryModal").hidden'), `no se cierra ${what}`);
  };
  await cdp.send('Page.navigate', { url: 'about:blank' });
  await cdp.send('Page.navigate', { url: `${app}#asiento` });
  await opened('al abrir la app');
  await js('location.hash = "asiento"');
  await opened('con la app abierta');
  await js(`window.e2eClick = id => { const el = document.getElementById(id); el.focus(); el.click(); }`); // lo borró la recarga
}

/** N-12: cambiar el correo de ida y de vuelta. Este servidor no puede enviar el código: basta la contraseña. */
async function emailScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const answer = async (type, text) => {
    await cdp.waitFor(`!document.getElementById("promptModal").hidden && document.getElementById("promptInput").type === "${type}"`, `pregunta (${type})`);
    await cdp.send('Input.insertText', { text });
    await js('document.getElementById("promptOk").click()');
  };
  const mine = () => js('fetch("/api/me").then(r => r.json()).then(d => d.user.email)');
  for (const email of [`nuevo-${EMAIL}`, await mine()]) {
    await js('e2eClick("btnEmail")');
    await answer('email', email);
    await answer('password', PASSWORD);
    await cdp.waitFor('!document.getElementById("msgModal").hidden', 'correo cambiado');
    assert((await js('document.getElementById("msgText").textContent')).includes(email), 'no dice con qué correo se entra ahora');
    await js('document.getElementById("msgOk").click()');
    assert(await mine() === email, 'la cuenta sigue con otro correo');
  }
}

/** Telemetría e importes fuera de límites (2.9.2, fase 2). */
async function privacyScenarios(cdp, dataDir) {
  const js = expr => cdp.evaluate(expr);
  const state = () => js('document.getElementById("telemetryState").textContent');
  // S-16: el servidor no confirma el cambio; el interruptor vuelve a su valor.
  await js(`(() => {
    window.nrTelemetry = 200;
    const real = window.fetch;
    window.fetch = (url, opts) => (url === '/api/telemetry-consent' && opts?.method === 'PUT' && nrTelemetry !== 200
      ? Promise.resolve(new Response('{}', { status: nrTelemetry })) : real(url, opts));
    document.getElementById('btnTelemetry').click();
    document.getElementById('telemetryToggle').click();
  })()`);
  await cdp.waitFor('document.getElementById("telemetryState").textContent === "Estado: activada."', 'activación');
  await js('nrTelemetry = 500; document.getElementById("telemetryToggle").click()');
  await cdp.waitFor('document.getElementById("telemetryState").textContent.includes("No se ha podido")', 'error visible');
  assert(await js('document.getElementById("telemetryToggle").checked'), 'se muestra desactivada sin estarlo');
  await js('nrTelemetry = 200; document.getElementById("telemetryToggle").click()');
  await cdp.waitFor('document.getElementById("telemetryState").textContent === "Estado: desactivada."', 'desactivación');
  assert(!(await state()).includes('No se ha'), 'queda un error antiguo');
  await js('document.getElementById("btnCloseTelemetry").click()');

  // D-63: lo que guardaba la 2.9.2 se corrige al entrar, se avisa y se sube.
  execFileSync('python3', ['-c', `
import json, sqlite3, sys
c = sqlite3.connect(sys.argv[1])
for uid, raw in c.execute("SELECT user_id, data FROM user_data").fetchall():
    data = json.loads(raw)
    del data["entries"][0]["desc"]
    data["recurring"] = [{"desc": "Antigua", "day": 5, "lines": data["entries"][0]["lines"]}]
    data["budgets"] = {"no-existe": 500}
    c.execute("UPDATE user_data SET data = ? WHERE user_id = ?", (json.dumps(data), uid))
c.commit()`, path.join(dataDir, 'neverred.db')]);
  await cdp.send('Page.reload');
  await sleep(300);
  await cdp.waitFor('document.getElementById("msgModal")?.hidden === false', 'aviso de datos corregidos');
  const fixedText = await js('document.getElementById("msgText").textContent');
  assert(['descripción', 'plantilla', 'presupuesto'].every(t => fixedText.includes(t)), `aviso inesperado: ${fixedText}`);
  await js('document.getElementById("msgOk").click()');
  await cdp.waitFor('document.getElementById("syncBadge").textContent === "✓ sincronizado"', 'subida de lo corregido');
  const fixed = await js('fetch("/api/data").then(r => r.json()).then(d => d.data)');
  assert(fixed.entries[0].desc === 'Sin descripción' && fixed.recurring[0].id && !('no-existe' in fixed.budgets),
    'los datos corregidos no llegaron al servidor');

  // D-62: un importe guardado por encima del máximo se señala al entrar.
  execFileSync('python3', ['-c', `
import json, sqlite3, sys
c = sqlite3.connect(sys.argv[1])
for uid, raw in c.execute("SELECT user_id, data FROM user_data").fetchall():
    data = json.loads(raw)
    for e in data["entries"]:
        e["lines"] = [dict(l, debit=l["debit"] and 10**15, credit=l["credit"] and 10**15) for l in e["lines"][:2]]
    c.execute("UPDATE user_data SET data = ? WHERE user_id = ?", (json.dumps(data), uid))
c.commit()`, path.join(dataDir, 'neverred.db')]);
  await cdp.send('Page.reload');
  await sleep(300);
  await cdp.waitFor('document.getElementById("msgModal")?.hidden === false', 'aviso de importe fuera de límites');
  const text = await js('document.getElementById("msgText").textContent');
  assert(/máximo/.test(text) && text.includes('No se ha borrado nada'), `aviso inesperado: ${text}`);
  await js('document.getElementById("msgOk").click()');
  await js('window.e2eClick = id => { const el = document.getElementById(id); el.focus(); el.click(); }');
}

/** N-21 y N-22: la primera cuenta administra las demás: busca, suspende, elimina, da el rol, quita
 *  la verificación en dos pasos y saca un enlace para elegir contraseña. Todo con el teclado. */
async function adminScenario(cdp, app, dataDir) {
  const js = expr => cdp.evaluate(expr);
  const send = async (method, route, body, token) => {
    const headers = { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) };
    const res = await fetch(`${app}api/${route}`, { method, headers, ...(body && { body: JSON.stringify(body) }) });
    return { status: res.status, ...await res.json() };
  };
  const post = (route, body) => send('POST', route, body);
  const press = async (key, code, text) => {
    for (const type of ['keyDown', 'keyUp']) {
      await cdp.send('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: code, ...(text && type === 'keyDown' ? { text } : {}) });
    }
  };
  const email = 'luis@e2e.local';
  const luis = await post('register', { name: 'Luis', email, password: PASSWORD });
  const eva = await post('register', { name: 'Eva', email: 'eva@e2e.local', password: PASSWORD });
  assert(luis.status === 201 && eva.status === 201, 'no se crean otras cuentas');
  assert((await send('POST', 'admin/accounts', {}, luis.token)).status === 403 && !('admin' in luis.user), 'una cuenta normal puede ver las demás');
  execFileSync('python3', ['-c', `
import sqlite3, sys
c = sqlite3.connect(sys.argv[1], timeout=10)
c.execute("UPDATE users SET totp_secret = 'x' WHERE name = 'Luis'")
c.executemany("INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, '', 1)",
              [("Persona %d" % i, "p%d@e2e.local" % i) for i in range(21)])
c.commit()`, path.join(dataDir, 'neverred.db')]);
  const total = await js('fetch("/api/admin/accounts", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then(r => r.json()).then(d => d.accounts.length)');
  assert(total === 20, `la primera página trae ${total} cuentas`);

  await js('document.getElementById("accountMenu").open = true');
  await js('document.getElementById("btnAdmin").focus()');
  await press('Enter', 13, '\r');
  const count = 'document.querySelectorAll("#adminList .acc-row").length';
  await cdp.waitFor(`${count} === 20`, 'las veinte primeras cuentas');
  const first = await js('document.querySelector("#adminList .acc-row").textContent');
  assert(first.includes('(tú)') && first.includes('primera cuenta'), `la primera fila no es la de quien administra: ${first}`);
  await js('document.getElementById("btnAdminMore").focus()');
  await press('Enter', 13, '\r');
  await cdp.waitFor(`${count} > 20 && document.getElementById("btnAdminMore").hidden`, 'las demás cuentas');
  assert(await js('document.activeElement === document.querySelectorAll("#adminList .acc-row")[20]'), 'el foco no va a la primera cuenta nueva');

  let row = `[...document.querySelectorAll('#adminList .acc-row')].find(el => el.textContent.includes('${email}'))`;
  /** Un botón de la fila de esa persona, y la contraseña de quien administra. */
  const act = async (what, result) => {
    await js(`${row}.querySelector('[data-admin="${what}"]').focus()`);
    await press('Enter', 13, '\r');
    await cdp.waitFor('!document.getElementById("promptModal").hidden', `pregunta de «${what}»`);
    assert(await onTop(cdp, 'promptModal'), 'la pregunta queda tapada por el panel');
    await cdp.send('Input.insertText', { text: PASSWORD });
    await press('Enter', 13, '\r');
    await cdp.waitFor(`!document.getElementById('${result}').hidden`, `resultado de «${what}»`);
  };
  const back = what => js(`document.activeElement === (${row}.querySelector('[data-admin="${what}"]') || ${row})`);
  // N-22: se busca a Eva, se suspende, se reactiva y se elimina.
  const luisRow = row;
  row = 'document.querySelector("#adminList .acc-row")';
  const search = async text => {
    await js('document.getElementById("adminSearch").focus(); document.getElementById("adminSearch").select()');
    if (text) await cdp.send('Input.insertText', { text });
    else await press('Delete', 46);
    await press('Enter', 13, '\r');
  };
  await search('EVA@');
  await cdp.waitFor(`${count} === 1 && ${row}.textContent.includes("eva@e2e.local")`, 'búsqueda de una cuenta');
  const login = () => post('login', { email: 'eva@e2e.local', password: PASSWORD });
  const status = [];
  for (const badge of ['Suspendida', 'Normal']) {
    await act('suspend', 'msgModal');
    await press('Enter', 13, '\r');
    assert(await js(`${row}.querySelector('.badge').textContent`) === badge && await back('suspend'), `la fila no dice ${badge}`);
    status.push((await send('GET', 'me', null, eva.token)).status, (await login()).status);
  }
  assert(status.join() === '401,403,401,200', `suspender no cierra la puerta, o reactivar no la abre: ${status}`);
  await act('delete', 'msgModal');
  await press('Enter', 13, '\r');
  assert(await js(`${count} === 0 && document.activeElement.id === 'adminTitle'`), 'la cuenta eliminada sigue en la lista o el foco se pierde');
  assert((await login()).status === 401, 'la cuenta eliminada sigue entrando');
  await search('');
  await cdp.waitFor(`${count} === 20`, 'la lista entera otra vez');
  row = luisRow;

  await act('role', 'msgModal');
  await press('Enter', 13, '\r');
  assert(await js(`${row}.querySelector('.badge').textContent`) === 'Administradora' && await back('role'), 'el rol no cambia en su fila');
  await act('second-factor-off', 'msgModal');
  await press('Enter', 13, '\r');
  assert(await back('second-factor-off'), 'el foco se pierde al desaparecer su botón');
  await act('reset', 'adminLinkModal');
  const link = await js('document.getElementById("adminLink").value');
  assert(link.startsWith(`${app}#reset=`), 'el enlace no lleva a esta dirección');
  await press('Escape', 27);
  assert(await js('document.getElementById("adminLinkModal").hidden && !document.getElementById("adminLink").value') && await back('reset'),
    'el enlace se queda en la página o el foco se pierde');
  const confirm = { token: link.split('#reset=')[1], new: PASSWORD + '-nueva' };
  const used = [(await post('reset-confirm', confirm)).status, (await post('reset-confirm', confirm)).status];
  assert(used.join() === '200,400', `el enlace no vale exactamente una vez: ${used}`);
  const { user, token } = await post('login', { email, password: confirm.new });
  assert(user?.admin === true, 'Luis no entra solo con la contraseña nueva, o no es administradora');
  assert((await send('DELETE', 'account', { current: confirm.new }, token)).status === 200, 'Luis no puede eliminar su cuenta');
  await press('Escape', 27);
  assert(await js('document.getElementById("adminModal").hidden && !document.getElementById("adminList").innerHTML && document.activeElement === document.querySelector("#accountMenu summary")'),
    'el panel no se cierra del todo');
}

/** N-10: el servicio público no deja entrar sin la verificación en dos pasos. Se activa, se
 *  vuelve a entrar con la contraseña y un código, y se borra el libro con otro. */
async function secondFactorScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const shown = id => `document.getElementById("${id}").checkVisibility()`;
  const inApp = 'document.getElementById("authOverlay").hidden';
  /** Escribe como una persona, en el campo que tenga el foco, y pulsa Intro. */
  const type = async (id, text) => {
    assert(await js('document.activeElement.id') === id, `el foco no está en ${id}: ${await js('document.activeElement.id')}`);
    await cdp.send('Input.insertText', { text });
    for (const event of ['keyDown', 'keyUp']) {
      await cdp.send('Input.dispatchKeyEvent', { type: event, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, ...(event === 'keyDown' && { text: '\r' }) });
    }
  };
  while (Date.now() % 30000 > 20000) await sleep(500); // que ningún código caduque a medias
  await cdp.waitFor(shown('factorScan'), 'activación obligatoria');
  assert(await onTop(cdp, 'factorModal'), 'la activación queda tapada por el acceso');
  assert(await js('fetch("/api/data").then(r => r.status)') === 403, 'se puede leer el libro sin activarla');
  assert(await js('document.querySelector("#factorQr svg").getBoundingClientRect().width') > 150, 'el QR no se ve');
  await js('document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))');
  assert(await js(shown('factorScan')), 'Escape se salta la activación');
  const secret = await js('document.getElementById("factorKey").textContent.replaceAll(" ", "")');
  await type('factorCode', totp(secret, -1));
  await cdp.waitFor(shown('factorCodes'), 'códigos de recuperación');
  assert(await js('document.querySelectorAll("#factorList li").length') === 10, 'faltan códigos de recuperación');
  assert(!await js(inApp), 'entró antes de enseñar los códigos');
  await js('document.getElementById("btnFactorDone").click()');
  await cdp.waitFor(inApp, 'entrada con la cuenta nueva');
  assert(await js('document.getElementById("accountName").textContent') === 'E2E', 'no entró con el nombre elegido');

  await cdp.waitFor(shown('btnSkipWelcome'), 'bienvenida');
  await js('document.getElementById("btnSkipWelcome").click()');
  await cdp.waitFor('document.getElementById("syncBadge").classList.contains("ok")', 'primer guardado');
  await js('document.getElementById("btnLogout").click()');
  await cdp.waitFor(shown('authForms'), 'salida');
  await js(`(() => {
    document.getElementById('loginEmail').value = ${JSON.stringify(EMAIL)};
    document.getElementById('loginPassword').value = ${JSON.stringify(PASSWORD)};
    document.getElementById('formLogin').requestSubmit();
  })()`);
  await cdp.waitFor(shown('codeForm'), 'segundo paso del acceso');
  assert(await js('fetch("/api/me").then(r => r.status)') === 401, 'hay sesión antes del código');
  await type('codeInput', totp(secret, 0));
  await cdp.waitFor(inApp, 'entrada con la contraseña y el código');

  await js('document.getElementById("btnWipe").click()');
  await cdp.waitFor(shown('confirmModal'), 'confirmación de borrar todo');
  await js('document.getElementById("confirmOk").click()');
  await cdp.waitFor(shown('promptCode'), 'contraseña y código para borrar');
  await type('promptInput', PASSWORD);
  await type('promptCode', totp(secret, 1));
  await cdp.waitFor(shown('msgModal'), 'libro borrado');
  assert(await js('fetch("/api/data/snapshots").then(r => r.json()).then(d => d.snapshots[0].reason)') === 'wipe', 'no se ha borrado el libro');
  await js('document.getElementById("msgOk").click()');
  // El único 403 es el de pedir aquí el libro sin haberla activado.
  const denied = /status of 403/;
  assert(cdp.errors.filter(text => denied.test(text)).length === 1, 'el servidor ha rechazado algo más');
  cdp.errors = cdp.errors.filter(text => !denied.test(text));
}

/** N-19: el recorrido de primeros pasos entero con el teclado, cortado a medias por una recarga.
 *  Empieza y acaba en la pantalla de acceso. */
async function tourScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const press = async (key, code, text) => {
    for (const type of ['keyDown', 'keyUp']) {
      await cdp.send('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: code, ...(text && type === 'keyDown' ? { text } : {}) });
    }
  };
  const enter = () => press('Enter', 13, '\r');
  const focused = () => js('document.activeElement.id || document.activeElement.tagName');
  /** Va con Tab hasta `id`, como mucho en doce pasos, y lo pulsa. */
  const use = async id => {
    for (let i = 0; i < 12 && await focused() !== id; i++) await press('Tab', 9);
    assert(await focused() === id, `con Tab no se llega a ${id}: ${await focused()}`);
    await enter();
  };
  const at = async (n, target) => {
    await cdp.waitFor(`!document.getElementById("tour").hidden && document.getElementById("tourCount").textContent === "Paso ${n} de 9"
      && document.querySelector(".tour-target")?.matches("${target}")`, `paso ${n} del recorrido, en ${target}`);
    assert(await focused() === 'tourTitle', `el paso ${n} no lleva el foco a su título: ${await focused()}`);
    for (const el of ['document.getElementById("btnTourNext")', ...(/tab-|btn|summary/.test(target) ? ['document.querySelector(".tour-target")'] : [])]) {
      assert(await uncovered(el), `en el paso ${n} no se puede pulsar ${el}`);
    }
  };
  const next = async () => { await sleep(500); await use('btnTourNext'); }; // recién llegado, el botón espera medio segundo
  const uncovered = el => js(`(() => { const el = ${el}, r = el.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return el === top || el.contains(top); })()`);
  const size = (width, height) => cdp.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  const fill = (values, form) => js(`(() => {
    for (const [sel, value] of ${JSON.stringify(values)}) {
      const el = document.querySelector(sel);
      el.value = value;
      el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
    }
    document.getElementById('${form}').requestSubmit();
  })()`);

  await js(`(() => {
    document.getElementById('tabRegister').click();
    for (const [id, value] of Object.entries({ regName: 'Nueva', regEmail: 'nueva-${Date.now()}@neverred.test', regPassword: ${JSON.stringify(PASSWORD)} })) document.getElementById(id).value = value;
    document.getElementById('formRegister').requestSubmit();
  })()`);
  await skipSecondFactor(cdp);
  for (const [modal, button] of [['welcomeModal', 'btnSkipWelcome'], ['consentModal', 'btnConsentNo']]) {
    await cdp.waitFor(`!document.getElementById("${modal}").hidden`, modal);
    await sleep(200);
    assert(await js('document.getElementById("tour").hidden'), `el recorrido no espera a ${modal}`);
    // U-56: al cerrarse, la página sigue donde estaba, al final, que es donde más se movía. Se mira justo
    // entonces: después, el recorrido la lleva arriba.
    const [before, after] = await js(`new Promise(done => {
      const modal = document.getElementById("${modal}");
      scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' });
      const before = scrollY;
      new MutationObserver(() => { if (modal.hidden) done([before, scrollY]); }).observe(modal, { attributes: true });
      document.getElementById("${button}").click();
    })`);
    assert(before > 0 && after === before, `al cerrar ${modal}, la página se mueve sola de ${before} a ${after} px`);
  }

  // Cuentas. Solo responde lo señalado: ni otra pestaña con el ratón, ni nada más con Tab.
  await at(1, '#tab-contabilidad');
  // U-74: el contraste alto de Windows quita las sombras, pero el resto de la página sigue oscurecido.
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'forced-colors', value: 'active' }] });
  assert(await js('getComputedStyle(document.querySelector(".tour-hole")).boxShadow !== "none"'), 'con el contraste alto, el recorrido no oscurece nada');
  await cdp.send('Emulation.setEmulatedMedia', { features: [] });
  const [x, y] = await js('(() => { const r = document.getElementById("tab-presupuestos").getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()');
  for (const type of ['mousePressed', 'mouseReleased']) await cdp.send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  assert(await js('document.getElementById("view-inicio").classList.contains("active")'), 'se puede pulsar lo que está oscurecido');
  const order = [];
  for (let i = 0; i < 4; i++) { await press('Tab', 9); order.push(await focused()); }
  assert(order.join() === 'tab-contabilidad,btnTourNext,btnTourLeave,tab-contabilidad', `con Tab se sale de lo señalado: ${order}`);
  await use('tab-contabilidad');
  await at(1, '#tab-cuentas');
  await use('tab-cuentas');
  await at(1, '#btnNewAccount');
  await use('btnNewAccount');
  assert(await js('document.getElementById("tour").hidden && !document.getElementById("accountTour").hidden && document.activeElement.id === "accName"'),
    'el diálogo de la cuenta no sale explicado');
  await fill([['#accName', 'Coche'], ['#accOpening', '8500']], 'accountForm');
  await cdp.waitFor('document.getElementById("tourDone").textContent === "✓ Hecho"', 'cuenta creada');

  // Categoría de gasto: pasa sola al paso siguiente.
  await at(2, '#btnNewAccount');
  await use('btnNewAccount');
  await fill([['#accType', 'Gasto'], ['#accName', 'Mascota']], 'accountForm');
  await at(3, '#tab-diario');

  // Una recarga a medias: sigue en el mismo paso. Lo que queda, en la ventana de un zoom del 400 %.
  await size(320, 256);
  await js('window.antes = true');
  await cdp.send('Page.reload');
  await cdp.waitFor('!window.antes && document.readyState === "complete" && document.getElementById("authOverlay")?.hidden === true', 'nueva entrada');
  await at(3, '#tab-contabilidad');
  await use('tab-contabilidad');
  await at(3, '#btnNewEntry2');
  await use('btnNewEntry2');
  // U-55: ni en el móvil más estrecho hay que deslizar de lado, con un importe largo y los botones en cualquier idioma.
  const wide = await js(`(async () => {
    const modal = document.querySelector('#entryModal .modal'), bad = [];
    for (const cell of ['tr:nth-child(1) td:nth-child(2)', 'tr:nth-child(2) td:nth-child(3)']) {
      const input = modal.querySelector('#entryLines ' + cell + ' input');
      input.value = '12345678.90';
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
    const [debit, credit] = [...modal.querySelectorAll('tfoot td.num')].map(td => {
      const range = document.createRange();
      range.selectNodeContents(td);
      return range.getBoundingClientRect();
    });
    // Si no caben en la misma línea, el del haber va entero en la siguiente (U-60).
    if (debit.right > credit.left && debit.bottom > credit.top) bad.push('un total pisa al otro');
    const line = [...modal.querySelectorAll('#entryLines tr:nth-child(1) :is(input, button)')].map(el => el.getBoundingClientRect());
    if (line.some((r, i) => i && line[i - 1].right > r.left)) bad.push('una casilla pisa a la de al lado');
    const buttons = [...modal.querySelectorAll('.modal-actions .btn')], texts = buttons.map(b => b.textContent);
    for (const lang of ['es', 'gl', 'en', 'pt', 'de', 'fr', 'it', 'ja', 'zh', 'ru']) {
      const table = lang === 'es' ? {} : await (await fetch('js/i18n/' + lang + '.json')).json();
      buttons.forEach((b, i) => { b.textContent = table[texts[i]] ?? texts[i]; });
      if (modal.scrollWidth > modal.clientWidth) bad.push(lang + ', ' + (modal.scrollWidth - modal.clientWidth) + ' px de lado');
    }
    buttons.forEach((b, i) => { b.textContent = texts[i]; });
    return bad.join(' · ');
  })()`);
  assert(!wide, `a 320 px, el asiento no cabe: ${wide}`);
  await fill([['#entryDesc', 'Veterinario'], ['#entryLines tr:nth-child(1) td:nth-child(2) input', '45.50'], ['#entryLines tr:nth-child(2) td:nth-child(3) input', '45.50']], 'entryForm');

  // Diario, Mayor e Informes: solo se leen.
  await at(4, '.entry');
  assert(await js('document.querySelector(".entry.tour-target").textContent.includes("Veterinario")'), 'no señala el asiento recién creado');
  for (const [n, view, target] of [[5, 'mayor', '#view-mayor'], [6, 'informes', '#reportsTop'], [7, 'presupuestos', '#budgetsBox']]) {
    await next();
    await at(n, `#tab-${view}`);
    if (n === 6) { // al girar el móvil, lo señalado sigue a mano y lo que hay que hacer se lee sin deslizar la ficha
      await size(320, 568);
      await js('window.scrollTo(0, 0)');
      await sleep(200);
      await size(568, 320);
      await sleep(200);
      assert(await uncovered('document.querySelector(".tour-target")'), 'al girar el móvil, la ficha tapa lo señalado');
      assert(await js('document.getElementById("tourAct").getBoundingClientRect().bottom <= document.querySelector(".tour-card .modal-actions").getBoundingClientRect().top + 4'),
        'con la ventana baja no se ve lo que hay que hacer');
      await size(320, 256);
    }
    await use(`tab-${view}`);
    await at(n, target);
  }

  // Presupuestos: mientras se escribe no pasa de paso ni se lleva el foco, y la ficha no tapa ninguna casilla.
  await press('Tab', 9);
  await cdp.send('Input.insertText', { text: '300' });
  await press('Tab', 9);
  await sleep(1500);
  assert(await js('document.getElementById("tourDone").textContent === "✓ Hecho" && document.activeElement === document.querySelectorAll("#budgetsBox input")[1]'),
    `poner un límite pierde el foco: ${await focused()}`);
  // U-66: con el teclado en pantalla (aquí, simulado) no caben la casilla y la ficha: se aparta, y vuelve al cerrarlo.
  const card = seen => js(`(() => {
    Object.defineProperty(visualViewport, 'height', { value: ${seen}, configurable: true });
    visualViewport.dispatchEvent(new Event('resize'));
    delete visualViewport.height;
    return getComputedStyle(document.getElementById('tourCard')).visibility;
  })()`);
  const states = [await card(100), await card(256)].join();
  assert(states === 'hidden,visible', `con el teclado en pantalla, la ficha no se aparta y vuelve: ${states}`);
  while (await js('document.activeElement.matches("#budgetsBox input")')) {
    assert(await uncovered('document.activeElement'), 'la ficha tapa la casilla que tiene el foco');
    await press('Tab', 9);
  }
  await use('btnTourNext');
  await at(8, '#tab-herramientas');
  await use('tab-herramientas');
  await at(8, '#view-herramientas');
  await next();

  // Otras opciones: el menú de la cuenta. Al terminar no queda nada.
  await at(9, 'summary');
  await press('Tab', 9);
  await enter();
  await at(9, '.menu-list');
  await next();
  assert(await js('document.getElementById("tour").hidden && !document.querySelector("[inert], .tour-target") && document.activeElement.matches("#accountMenu summary")'),
    'al terminar el recorrido queda algo en la página');
  await cdp.waitFor('fetch("/api/me").then(r => r.json()).then(d => d.user.tour === -1)', 'recorrido terminado, en la cuenta');
  await cdp.send('Emulation.clearDeviceMetricsOverride');
  await js('document.getElementById("btnLogout").click()');
  await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'salida tras el recorrido');
}

/** Se ejecuta en la página: lo que no cabe dentro de `root`. Las tablas de datos desplegables
 *  (`details.small`) y la fila de pestañas se deslizan solas a propósito; el nombre de la persona en
 *  el menú se corta con puntos suspensivos y, salvo en el móvil, el de una barra. */
function misfits(root) {
  const found = new Set(), page = document.documentElement;
  const name = el => (el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.classList.length ? '.' + el.classList[0] : ''));
  if (page.scrollWidth > page.clientWidth) found.add(`la página se desliza ${page.scrollWidth - page.clientWidth} px`);
  for (const el of root.querySelectorAll('*')) {
    if (el.clientWidth && el.scrollWidth > el.clientWidth + 1 && !el.matches('details.small, .tabs, .heat-wrap') && /auto|scroll/.test(getComputedStyle(el).overflowX)) {
      found.add(`${name(el)} se desliza ${el.scrollWidth - el.clientWidth} px`);
    }
  }
  if (innerWidth <= 560) for (const el of root.querySelectorAll('.hbar-name')) if (el.scrollWidth > el.clientWidth + 1) found.add(`«${el.textContent.slice(0, 20)}» se corta en su barra`);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), range = document.createRange();
  while (walker.nextNode()) {
    const node = walker.currentNode, el = node.parentElement, text = node.data.trim();
    if (!text || el.closest('select, .sr-only, .skip-link, .tabs, .hbar-name, #accountName') || !el.checkVisibility({ visibilityProperty: true })) continue;
    const rects = (from, to) => { range.setStart(node, from); range.setEnd(node, to); return [...range.getClientRects()].filter(r => r.width > 0.5); };
    const lines = (from, to) => new Set(rects(from, to).map(r => Math.round(r.top))).size;
    const box = el.closest('svg, td, th, button, .code, .acc-row, .card, .modal, .auth-card, header, main') || root;
    const edge = box.getBoundingClientRect(), all = rects(0, node.length);
    const out = Math.max(0, ...all.map(r => Math.max(r.right - edge.right, edge.left - r.left)));
    if (out > 1) found.add(`«${text.slice(0, 20)}» se sale ${Math.round(out)} px de ${name(box)}`);
    if (el.closest('svg') || lines(0, node.length) < 2) continue;
    if (el.closest('.num, .bal, .amount, .kpi strong') && /^[-+]?[\d.,\s€%]+$/.test(text)) found.add(`«${text}» se parte en dos líneas`);
    if (!el.closest('.name, .code, .cards td, .txt, th, button, .entry-head strong')) continue;
    // En japonés una frase no lleva espacios: el paréntesis también separa.
    for (const word of node.data.matchAll(/[^\s（]+/g)) {
      if (word[0].length <= 20 && lines(word.index, word.index + word[0].length) > 1) found.add(`«${word[0]}» se parte en ${name(el)}`);
    }
  }
  return [...found];
}

/**
 * Contenido largo (U-58 a U-63, U-67 y U-69). Con un libro de textos sin espacios y códigos de diez cifras, con
 * otro de miles de millones y con uno corriente (el plan base, una vivienda y su hipoteca), ninguna
 * vista ni diálogo obliga a deslizar de lado y nada se sale de su caja ni se parte. El corriente,
 * también en alemán, de palabras largas, y en japonés, que se puede cortar entre dos letras
 * cualesquiera. Usa su propia cuenta; empieza y acaba en el acceso.
 */
async function longContentScenario(cdp) {
  const js = expr => cdp.evaluate(expr);
  const send = (method, url, body) => js(`fetch('${url}', { method: '${method}', headers: { 'Content-Type': 'application/json' }, body: ${JSON.stringify(JSON.stringify(body))} }).then(r => r.status)`);
  const click = (...ids) => js(ids.map(id => `document.getElementById('${id}').click()`).join('; '));
  const bad = [];
  const measure = async (what, root = 'body') => {
    for (const x of await js(`(${misfits})(document.querySelector('${root}'))`)) bad.push(`${what}: ${x}`);
  };
  const resize = async width => {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width, height: 800, deviceScaleFactor: 1, mobile: width < 600 });
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: width < 600 });
    await sleep(280); // los gráficos se repintan 200 ms después
  };
  const LONG = 'TRANSFERENCIA/ES7621000418450200051332REF0000000000123456789CONCEPTO';
  const NAME = 'MariaDelCarmenFernandezDeCordobaYBenavid';
  const MAIL = `maria.del.carmen.fernandez.de.cordoba-${Date.now()}@departamento-de-contabilidad.empresa.neverred.test`;
  const month = back => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - back); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`; };
  const entry = (date, desc, debit, credit, amount) => ({ date, desc, lines: [{ accountId: debit, debit: amount, credit: 0 }, { accountId: credit, debit: 0, credit: amount }] });
  const book = (names, desc, amounts) => {
    const accounts = names.map(([id, type, code, name, archived = false]) => ({ id, type, code, name, archived }));
    const entries = [entry(month(2), desc('Apertura'), 'banco', 'capital', amounts[0]), entry(month(2), desc('Hipoteca'), 'casa', 'hipoteca', amounts[1])];
    for (const back of [2, 1, 0]) entries.push(entry(month(back), desc('Nómina del mes'), 'banco', 'sueldo', amounts[2]), entry(month(back), desc('Compra semanal'), 'super', 'tarjeta', amounts[3]), entry(month(back), desc('Suministros'), 'luz', 'banco', amounts[4]));
    entries.push(entry(month(0), desc('Traspaso'), 'vieja', 'banco', amounts[4]));
    return { accounts, entries: entries.map((e, i) => ({ id: 'e' + i, n: i + 1, ...e })), seq: entries.length + 1, currency: 'EUR', budgets: { super: amounts[3], luz: amounts[4] * 2 },
      recurring: [{ id: 'r1', day: 5, active: true, desc: desc('Transferencia correspondiente al alquiler'), lines: entry('', '', 'super', 'banco', amounts[4]).lines },
        { id: 'r2', day: 28, desc: desc('Seguro'), lastRun: month(0).slice(0, 7), lines: entry('', '', 'luz', 'banco', amounts[4]).lines }] };
  };
  const names = [['banco', 'Activo', '572', 'Banco cuenta principal'], ['casa', 'Activo', '574', 'Vivienda habitual'], ['vieja', 'Activo', '575', 'Cuenta antigua', true], ['tarjeta', 'Pasivo', '520', 'Tarjeta de crédito'],
    ['hipoteca', 'Pasivo', '522', 'Hipoteca de la vivienda habitual y del garaje comunitario'], ['capital', 'Patrimonio', '101', 'Capital inicial'], ['sueldo', 'Ingreso', '700', 'Sueldos y salarios'], ['super', 'Gasto', '601', 'Comida y supermercado'], ['luz', 'Gasto', '605', 'Suministros (luz, agua, internet)']];
  const house = [12500, 231500, 2450.75, 184.25, 97.35], millions = [2469136.25, 45728393.5, 2420544.3, 36395.06, 19229.64];
  const books = [
    ['largo', 'es', [320, 430, 768, 900], book(names.map(([id, type, code, , archived]) => [id, type, code.padEnd(10, '0'), id.toUpperCase() + LONG.slice(0, 50), archived]), d => d.slice(0, 3) + LONG, millions)],
    ['de miles de millones', 'es', [430, 640, 1280], book(names, d => d, millions.map(x => Math.round(x * 100000) / 100))],
    ['corriente en alemán', 'de', [320], book(names, d => d, house)],
    ['corriente en japonés', 'ja', [320, 430, 768], book(names, d => d, house)],
    ['corriente', 'es', [320, 430, 768, 1280], book(names, d => d, house)],
  ];

  assert(await send('POST', '/api/register', { name: NAME, email: MAIL, password: PASSWORD }) < 300, 'no se crea la cuenta del contenido largo');
  await send('POST', '/api/second-factor/later', {});
  await send('PUT', '/api/me', { tour: -1 });
  for (const [kind, lang, widths, data] of books) {
    assert(await send('PUT', '/api/data', data) === 200, `el servidor no admite el libro ${kind}`);
    await send('POST', '/api/data/snapshots', { reason: 'import' });
    await send('PUT', '/api/me', { lang });
    await js(`localStorage.setItem('neverred_lang', '${lang}')`);
    await cdp.send('Page.reload');
    await sleep(200);
    await cdp.waitFor(`document.readyState === 'complete' && document.documentElement.lang === '${lang}' && document.getElementById('authOverlay').hidden && !!document.querySelector('#recentList .recent-entry')`, `libro ${kind} abierto`);
    await sleep(300);
    await js(`(() => { const b = document.getElementById('btnConsentNo'); if (!b.closest('.modal-backdrop').hidden) b.click(); })()`);
    for (const width of widths) {
      await resize(width);
      for (const view of VIEWS.slice(0, -1)) {
        await click('tab-' + view);
        await js(`document.querySelectorAll('.view.active details:not(.menu)').forEach(d => { d.open = true; })`);
        await measure(`${kind}, ${view} a ${width} px`);
      }
      for (const sim of ['prestamos', 'rendimientos']) {
        await click('tab-herramientas', 'subtab-' + sim);
        await js(`document.querySelectorAll('#sub-${sim} details').forEach(d => { d.open = true; })`);
        await measure(`${kind}, ${sim} a ${width} px`);
      }
      if (width <= 430) {
        // U-59: los botones de cada diálogo, dentro de su fila.
        for (const out of await js(`[...document.querySelectorAll('.modal-backdrop')].flatMap(dialog => {
          const { hidden } = dialog;
          dialog.hidden = false;
          const right = el => el.getBoundingClientRect().right;
          const found = [...dialog.querySelectorAll('.modal-actions .btn')].filter(b => b.getClientRects().length && right(b) > right(b.parentElement) + 1).map(b => dialog.id + ' ' + b.id);
          dialog.hidden = hidden;
          return found;
        })`)) bad.push(`${kind}, a ${width} px un botón se sale de su diálogo: ${out}`);
        // U-65: con menos de 16 px, el iPhone amplía la página al escribir en una casilla.
        const small = await js(`[...document.querySelectorAll('input:not([type=checkbox], [type=radio], [type=file])')].filter(el => parseFloat(getComputedStyle(el).fontSize) < 16).map(el => el.id || el.type).join(', ')`);
        if (small) bad.push(`${kind}, a ${width} px hay casillas con la letra a menos de 16 px: ${small}`);
      }
      await click('tab-inicio');
      const letter = await js(`parseFloat(getComputedStyle(document.getElementById('kpiNet')).fontSize)`);
      if (letter < 16) bad.push(`${kind}, a ${width} px los indicadores bajan a una letra de ${letter} px`);
      if (kind === 'corriente' && width === 430) {
        // U-60: también con el texto al 150 %, como lo agranda «aA» en el iPhone. En Arial: al simular un
        // móvil en un Mac, Chromium no amplía en proporción la letra del sistema.
        await js(`document.body.style.fontFamily = 'Arial, sans-serif'; document.body.style.setProperty('-webkit-text-size-adjust', '150%')`);
        await click('tab-mayor', 'tab-inicio');
        await measure(`${kind}, inicio a ${width} px con el texto al 150 %`, '.kpis');
        await js(`document.body.style.fontFamily = ''; document.body.style.removeProperty('-webkit-text-size-adjust')`);
      }
      await click('tab-diario');
      // U-20: los importes de todos los asientos corrientes acaban en la misma vertical.
      const edges = await js(`[2, 3].map(n => new Set([...document.querySelectorAll('#diarioList .entry-lines tbody tr > :nth-child(' + n + ')')].map(td => Math.round(td.getBoundingClientRect().right))).size).join()`);
      if (kind === 'corriente' && edges !== '1,1') bad.push(`a ${width} px los importes de los asientos no están alineados: ${edges}`);
      if (kind === 'corriente' && width > 320) {
        // Y en el Mayor y en el balance de comprobación, cada importe va bajo su cabecera.
        for (const [tab, id] of [['tab-mayor', 'mayorTable'], ['tab-informes', 'trialTable']]) {
          await click(tab);
          const columns = await js(`(() => { const table = document.getElementById('${id}'); if (table.closest('details')) table.closest('details').open = true;
            return new Set([...table.querySelectorAll('tr')].map(tr => [...tr.querySelectorAll('.num')].map(c => Math.round(c.getBoundingClientRect().right))).filter(x => x.length === 3).map(String)).size; })()`);
          if (columns !== 1) bad.push(`a ${width} px los importes de ${id} no van bajo su cabecera`);
        }
        await click('tab-diario');
      }
      if (width > 430 || lang !== 'es') continue;
      // Los diálogos que enseñan lo que ha escrito el usuario; el del asiento, con el de más cifras.
      await js(`[...document.querySelectorAll('#diarioList .entry')].reduce((a, b) => (b.querySelector('.amount').textContent.length > a.querySelector('.amount').textContent.length ? b : a)).querySelector('[data-edit]').id = 'longest'`);
      for (const [open, modal] of [['#longest', 'entryModal'], ['#recurringList [data-rec-del]', 'confirmModal'], ['#accountsList [data-acc-edit]', 'accountModal'], ['#btnHistory', 'historyModal'], ['#btnSessions', 'sessionsModal']]) {
        await js(`document.querySelector('${open}').click()`);
        await cdp.waitFor(`!document.getElementById('${modal}').hidden && !document.getElementById('${modal}').textContent.includes('Cargando')`, modal);
        if (modal === 'historyModal') assert(await js('!!document.querySelector("#historyList .acc-row")'), 'no hay ninguna copia que medir');
        await measure(`${kind}, ${modal} a ${width} px`, '#' + modal);
        for (const type of ['keyDown', 'keyUp']) await cdp.send('Input.dispatchKeyEvent', { type, key: 'Escape', code: 'Escape' });
        await cdp.waitFor(`document.getElementById('${modal}').hidden`, `${modal} cerrado`);
      }
      // U-62: los dos botones del mes, en una línea cada uno.
      const tall = await js(`Math.max(...['diarioPrev', 'diarioNext'].map(id => document.getElementById(id).offsetHeight))`);
      if (width === 430 && tall > 45) bad.push(`a ${width} px los botones del mes miden ${tall} px de alto`);
    }
  }

  // U-59: tampoco a los anchos de en medio se parte una palabra del nombre de una cuenta o una plantilla.
  for (const [width, from, to] of [[768, 340, 700], [420, 256, 354]]) {
    await resize(width);
    bad.push(...await js(`(() => {
      const misfits = ${misfits}, bad = [];
      for (const [tab, id] of [['tab-cuentas', 'accountsList'], ['tab-diario', 'recurringList']]) {
        document.getElementById(tab).click();
        const list = document.getElementById(id);
        for (let w = ${from}; w <= ${to}; w += 3) {
          list.style.width = w + 'px';
          for (const x of misfits(list)) bad.push(id + ' con ' + w + ' px: ' + x);
        }
        list.style.width = '';
      }
      return bad;
    })()`));
  }

  // U-61: una tabla que no cabe se desliza también con el teclado, desde su título, que no se mueve con ella.
  await resize(320);
  await click('tab-informes');
  await js(`(() => { window.nrTable = document.querySelector('#assetsBox details.small'); nrTable.open = true; nrTable.querySelector('summary').focus(); })()`);
  const place = () => js(`(() => { const x = s => nrTable.querySelector(s).getBoundingClientRect().left; return { title: x('summary'), table: x('table') }; })()`);
  const still = await place();
  if (Math.abs(still.title - still.table) > 1) bad.push(`el título de los saldos a fin de mes no está alineado con su tabla: ${still.title} y ${still.table}`);
  for (let i = 0; i < 6; i++) for (const type of ['keyDown', 'keyUp']) await cdp.send('Input.dispatchKeyEvent', { type, key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 });
  await cdp.waitFor('nrTable.scrollLeft > 30', 'saldos a fin de mes, deslizados con el teclado');
  const moved = still.title - (await place()).title;
  if (Math.abs(moved) > 1) bad.push(`al deslizar los saldos a fin de mes, su título se va con ellos ${Math.round(moved)} px`);

  // U-67: el aviso de versión nueva no tapa el final de la página, con los enlaces legales, ni los botones de un
  // diálogo, que es cuando sale: con ninguno abierto, la página se recarga sola. En ruso, el texto más largo;
  // también con la letra casi al doble y en la ventana que deja un zoom del 400 %.
  for (const height of [568, 256]) {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 320, height, deviceScaleFactor: 1, mobile: true });
    const covered = await js(`(async () => {
      const notice = document.getElementById('updateNotice'), links = document.querySelector('.footer .legal-links'), was = links.hidden, found = [];
      const table = await (await fetch('js/i18n/ru.json')).json(), texts = [...notice.children].map(el => [el, el.textContent]);
      for (const [el, text] of texts) el.textContent = table[text];
      notice.hidden = links.hidden = false;
      for (const size of ['', '26px']) {
        for (const [el] of texts) el.style.fontSize = size;
        await new Promise(done => setTimeout(done, 80)); // el alto del aviso se sabe al pintarlo
        const top = notice.getBoundingClientRect().top, look = (el, what) => { if (el.getBoundingClientRect().bottom > top) found.push(what + (size && ', con letra grande')); };
        scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' });
        for (const el of document.querySelectorAll('.footer p, .footer a')) look(el, 'pie «' + el.textContent.trim().slice(0, 20) + '»');
        for (const dialog of document.querySelectorAll('.modal-backdrop')) {
          dialog.hidden = false;
          if (dialog.querySelector('.modal').getBoundingClientRect().top < 0) found.push(dialog.id + ', que se sale por arriba');
          for (const button of dialog.querySelectorAll('.modal-actions .btn')) {
            button.scrollIntoView({ block: 'center', behavior: 'instant' });
            look(button, dialog.id + ' ' + button.id);
          }
          dialog.hidden = true;
        }
        texts[0][0].scrollIntoView({ block: 'start', behavior: 'instant' });
        if (texts[0][0].getBoundingClientRect().top < top) found.push('su propio principio');
      }
      notice.hidden = true;
      links.hidden = was;
      for (const [el, text] of texts) { el.textContent = text; el.style.fontSize = ''; }
      return found.join(', ');
    })()`);
    if (covered) bad.push(`el aviso de versión nueva, en una ventana de 320 × ${height}, tapa: ${covered}`);
  }

  // U-69: al bajar por el formulario de un simulador, sus resultados siguen a la vista, debajo de la cabecera de dos filas.
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1024, height: 600, deviceScaleFactor: 1, mobile: false });
  await click('tab-herramientas', 'subtab-rendimientos');
  const [rows, gap] = await js(`(async () => {
    const wait = () => new Promise(done => setTimeout(done, 80)), box = el => el.getBoundingClientRect();
    const head = document.querySelector('.topbar'), out = document.querySelector('#sub-rendimientos .sim-out'), more = document.querySelector('#sub-rendimientos .sim-more');
    more.open = true;
    await wait();
    scrollTo({ top: scrollY + box(out).top - head.offsetHeight + 120, behavior: 'instant' });
    await wait();
    const gap = Math.round(box(out).top - box(head).bottom);
    more.open = false;
    return [Math.round(head.offsetHeight / 60), gap];
  })()`);
  if (rows !== 2 || gap < 0 || gap > 20) bad.push(`con la cabecera en ${rows} filas, los resultados del simulador quedan a ${gap} px de ella`);

  // U-63: un gráfico que no se veía al cambiar el tema o el ancho se repinta al volver, a su tamaño.
  const chart = id => js(`(() => { const cv = document.getElementById('${id}'); return { size: Math.round(100 * cv.clientWidth * Math.max(2, devicePixelRatio) / cv.width), image: cv.toDataURL() }; })()`);
  const was = {};
  const back = async what => {
    // Primero, el simulador que se dejó abierto, sin tocar su subpestaña.
    for (const [open, id] of [['tab-herramientas', 'yieldChart'], ['subtab-prestamos', 'loanChart']]) {
      await click(open);
      const now = await chart(id);
      if (Math.abs(now.size - 100) > 2) bad.push(`tras cambiar ${what}, la letra de ${id} sale al ${now.size} %`);
      if (now.image === was[id]) bad.push(`tras cambiar ${what}, ${id} sigue como estaba`);
      was[id] = now.image;
    }
    await click('subtab-rendimientos', 'tab-inicio');
  };
  await resize(360);
  await back('de vista');
  await js(`document.querySelector('header [data-theme-toggle]').click()`);
  await back('el tema');
  await resize(768);
  await back('el ancho');

  // Al salir: la cuenta recordada en una sola fila, y el acceso con su nombre y su correo.
  await js(`localStorage.setItem('neverred_known_users', ${JSON.stringify(JSON.stringify([{ name: NAME, email: MAIL }]))})`);
  await click('btnLogout');
  await cdp.waitFor('!document.getElementById("authOverlay").hidden && !!document.querySelector("[data-known]")', 'cuenta recordada en el acceso');
  for (const width of [320, 430, 1280]) {
    await resize(width);
    await measure(`acceso a ${width} px`, '#authOverlay');
    const apart = await js(`(() => { const [who, forget] = [...document.querySelector('[data-known]').closest('.acc-row').children].map(el => el.getBoundingClientRect()); return Math.round(forget.top - who.bottom); })()`);
    if (apart >= 0) bad.push(`a ${width} px la cuenta recordada y su botón de quitarla no van en la misma fila`);
  }
  await js('document.querySelector("[data-known]").click()');
  for (const width of [320, 430, 1280]) {
    await resize(width);
    await measure(`acceso rápido a ${width} px`, '#authOverlay');
  }
  assert(!bad.length, `hay contenido que no cabe (${bad.length}):\n  ${bad.slice(0, 12).join('\n  ')}`);
  await js('localStorage.removeItem("neverred_known_users")');
  await cdp.send('Emulation.clearDeviceMetricsOverride');
  await cdp.send('Page.reload');
  await sleep(200);
  await cdp.waitFor('document.readyState === "complete" && !document.getElementById("authOverlay").hidden', 'acceso tras el contenido largo');
}

/** N-23: la app de escritorio hace la copia del día al abrirse, y se elige otra carpeta para ellas. */
async function copiesScenario(cdp, dataDir) {
  const [data, chosen] = ['escritorio', 'otro disco'].map(name => path.join(dataDir, name));
  [data, chosen].forEach(dir => fs.mkdirSync(dir));
  const port = await freePort(), app = `http://127.0.0.1:${port}/`;
  const server = startServer(port, data, { NEVERRED_DESKTOP_DIR: data });
  const js = expr => cdp.evaluate(expr);
  const shown = id => `document.getElementById("${id}")?.hidden === false`;
  const copies = dir => fs.readdirSync(dir).filter(name => /^neverred-\d{8}-\d{6}\.db$/.test(name)).length;
  try {
    await waitHttp(`${app}api/health`);
    await cdp.send('Page.navigate', { url: app });
    await cdp.waitFor(shown('authOverlay'), 'acceso de la app de escritorio');
    assert(await js(`fetch('/api/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'E2E', email: 'e2e@neverred.test', password: ${JSON.stringify(PASSWORD)} }) }).then(r => r.status)`) === 201, 'no se crea la cuenta');
    await cdp.send('Page.reload');
    await cdp.waitFor(shown('factorModal'), 'verificación en dos pasos ofrecida');
    await js('document.getElementById("btnFactorStop").click()');
    await cdp.waitFor(shown('welcomeModal'), 'bienvenida');
    cdp.errors = [];
    await js('document.getElementById("btnSkipWelcome").click()');
    // Aquí el menú de la cuenta tiene todas sus opciones, y en un portátil también se ve entero (U-50).
    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1024, height: 740, deviceScaleFactor: 1, mobile: false });
    await sleep(100);
    await js('document.getElementById("accountMenu").open = true');
    await cdp.waitFor(`(() => { const list = document.querySelector("#accountMenu .menu-list"), r = list.getBoundingClientRect();
      return ${shown('updatesOption')} && ${shown('btnCopies')} && ${shown('btnAdmin')} && r.left >= 0 && r.right <= innerWidth && list.scrollHeight <= list.clientHeight; })()`,
      'el menú de la cuenta, entero en la app de escritorio');
    await js('document.getElementById("accountMenu").open = false');
    await cdp.send('Emulation.clearDeviceMetricsOverride');
    const before = path.join(data, 'backups');
    assert(copies(before) === 1, 'la app de escritorio no ha hecho su copia al abrirse');
    await js('document.getElementById("btnCopies").click()');
    await cdp.waitFor(shown('copiesModal'), 'copias automáticas');
    await js(`document.getElementById('copiesFolder').value = ${JSON.stringify(chosen)}; document.getElementById('copiesForm').requestSubmit()`);
    await cdp.waitFor(shown('promptModal'), 'contraseña para cambiar las copias');
    await cdp.send('Input.insertText', { text: PASSWORD });
    await js('document.getElementById("promptOk").click()');
    await cdp.waitFor(shown('msgModal'), 'carpeta cambiada');
    assert((await js('document.getElementById("msgText").textContent')).includes(before), 'no dice dónde siguen las copias de antes');
    const [mine] = fs.readdirSync(chosen);
    assert(/^NeverRed-/.test(mine) && copies(path.join(chosen, mine)) === 1, `no hay copia en la carpeta elegida: ${mine}`);
    assert((await waitHttp(`${app}api/health`)).backup === 'ok', 'el servidor no da las copias por buenas');
    const errors = consoleErrors(cdp);
    assert(errors.length === 0, `errores de consola con las copias:\n${errors.join('\n')}`);
  } catch (error) {
    console.error(`--- log de la app de escritorio ---\n${server.logs.join('').slice(-2000)}`);
    throw error;
  } finally {
    await stop(server);
  }
}

/**
 * Registro del servicio público (S-51): primero solo el correo y, al abrir el
 * enlace, el nombre, la contraseña y las condiciones. Usa su propio servidor.
 * No hay servidor de correo: el enlace se pone en la base con un token conocido.
 */
/** Los textos fijos de la aplicación y las páginas legales están en las nueve tablas, y los datos
 *  de quien presta el servicio (W-21) salen en cualquier idioma. */
async function legalScenario(cdp, app) {
  const open = async (page, lang) => {
    await cdp.send('Page.navigate', { url: app + page });
    await cdp.waitFor(`location.pathname === '/${page}' && document.documentElement.lang === '${lang}'
      && document.readyState === 'complete' && !!document.querySelector('main.legal')`, `${page} en ${lang}`);
  };
  await open('privacidad.html', 'es');
  const missing = await cdp.evaluate(`(async () => {
    const { extractKeys } = await import('/js/i18n/dom.mjs'), missing = new Set();
    const tables = await Promise.all(['gl', 'en', 'pt', 'de', 'fr', 'it', 'ja', 'zh', 'ru']
      .map(async lang => (await fetch('/js/i18n/' + lang + '.json')).json()));
    for (const page of ['/', '/condiciones.html', '/privacidad.html']) {
      const doc = new DOMParser().parseFromString(await (await fetch(page)).text(), 'text/html');
      for (const key of extractKeys(doc.documentElement)) if (!tables.every(t => Object.hasOwn(t, key))) missing.add(key);
    }
    return [...missing];
  })()`);
  const texts = missing.filter(key => key !== 'NeverRed' && !/^https?:\S+$/.test(key));
  assert(texts.length === 0, `textos sin traducir: ${texts.join(' | ')}`);
  await cdp.evaluate("localStorage.setItem('neverred_lang', 'ja')");
  for (const [page, parts] of [
    ['privacidad.html', ['Ana & Cía、税番号 B00000000、所在地 Calle Mayor, 1', 'IPアドレスを 30 日間', 'バックアップは 14 日間', 'Proveedor A, Francia']],
    ['condiciones.html', ['Ana & Cía（税番号 B00000000）', 'privacidad@libro.example']],
  ]) {
    await open(page, 'ja');
    const text = await cdp.evaluate("document.querySelector('main').innerText");
    for (const part of parts) assert(text.includes(part), `${page} no dice «${part}»:\n${text}`);
    assert(!/[[\]]/.test(text), `${page} tiene huecos`);
  }
  await cdp.evaluate("localStorage.removeItem('neverred_lang')");
}

async function signupScenario(cdp, dataDir) {
  const port = await freePort();
  const app = `http://127.0.0.1:${port}/`;
  const db = path.join(dataDir, 'publico.db');
  const server = startServer(port, dataDir, {
    NEVERRED_DB: db, NEVERRED_VERIFY_EMAIL: '1', NEVERRED_APP_URL: app,
    NEVERRED_SMTP_HOST: '127.0.0.1', NEVERRED_SMTP_PORT: String(await freePort()),
    NEVERRED_LEGAL_NAME: 'Ana & Cía', NEVERRED_LEGAL_ID: 'B00000000', NEVERRED_LEGAL_ADDRESS: 'Calle Mayor, 1',
    NEVERRED_LEGAL_CONTACT: 'privacidad@libro.example', NEVERRED_LEGAL_HOSTING: 'Proveedor A, Francia',
    NEVERRED_LEGAL_MAIL: 'Proveedor B, España', NEVERRED_LEGAL_IP_DAYS: '30', NEVERRED_LEGAL_BACKUP_DAYS: '14',
  });
  const js = expr => cdp.evaluate(expr);
  const visible = () => js(`['regName', 'regEmail', 'regPassword', 'regTerms']
    .filter(id => document.getElementById(id).offsetParent !== null).join()`);
  // Como al pulsar el botón: un campo oculto y obligatorio impediría enviar.
  const send = values => js(`(() => {
    for (const [id, value] of Object.entries(${JSON.stringify(values)})) document.getElementById(id).value = value;
    document.getElementById('formRegister').requestSubmit();
  })()`);
  try {
    await waitHttp(`${app}api/health`);
    await legalScenario(cdp, app);
    await cdp.send('Page.navigate', { url: app });
    await cdp.waitFor('!!document.getElementById("regHint")?.textContent', 'registro en dos pasos');
    cdp.errors = []; // los de apagar el servidor anterior ya no interesan
    await js('document.getElementById("tabRegister").click()');
    assert(await visible() === 'regEmail', `el primer paso pide de más: ${await visible()}`);
    await send({ regEmail: EMAIL });
    await cdp.waitFor(`document.getElementById("authBackendNote").textContent.includes(${JSON.stringify(EMAIL)})`,
      'aviso de correo enviado');

    execFileSync('python3', ['-c', `
import hashlib, sqlite3, sys, time
c = sqlite3.connect(sys.argv[1], timeout=5)
for _ in range(100):  # la cuenta se prepara en segundo plano
    if c.execute("UPDATE email_verifications SET token_hash = ?",
                 (hashlib.sha256(b"enlace-e2e").hexdigest(),)).rowcount:
        c.commit()
        sys.exit()
    c.rollback()
    time.sleep(0.05)
sys.exit("no se creó el enlace")`, db]);
    await js('location.hash = "verify=enlace-e2e"'); // con la app abierta: recarga sola
    await sleep(300);
    await cdp.waitFor('document.getElementById("regEmail")?.readOnly === true', 'enlace abierto');
    assert(await visible() === 'regName,regEmail,regPassword,regTerms', `al segundo paso le falta algo: ${await visible()}`);
    assert(await js(`document.getElementById("regEmail").value === ${JSON.stringify(EMAIL)} && location.hash === ""
      && document.activeElement.id === "regName"`), 'correo, dirección o foco inesperados al abrir el enlace');
    await js(`(() => { const s = document.getElementById("authLang"); s.value = "en"; s.dispatchEvent(new Event("change")); })()`);
    await cdp.waitFor('document.documentElement?.lang === "en" && document.getElementById("regEmail")?.readOnly',
      'el enlace sigue abierto en otro idioma');
    assert(await js('location.hash') === '', 'el enlace se quedó en la dirección al cambiar de idioma');
    await send({ regName: 'E2E', regPassword: PASSWORD });
    assert(await js('document.getElementById("regTerms").matches(":invalid") && !document.getElementById("authOverlay").hidden'),
      'se pudo crear la cuenta sin aceptar las condiciones');
    await js('document.getElementById("regTerms").click()');
    await send({});
    await secondFactorScenario(cdp);
    const errors = consoleErrors(cdp);
    assert(errors.length === 0, `errores de consola al registrarse:\n${errors.join('\n')}`);
  } catch (error) {
    console.error(`--- log del servidor público ---\n${server.logs.join('').slice(-2000)}`);
    throw error;
  } finally {
    await stop(server);
  }
}

async function run() {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'neverred-e2e-'));
  const browserPath = findBrowser();
  const serverPort = await freePort();
  let server = null;
  let browser = null;
  let cdp = null;

  try {
    server = startServer(serverPort, dataDir);
    await waitHttp(`http://127.0.0.1:${serverPort}/api/health`);

    const opened = await openBrowser(browserPath, dataDir);
    browser = opened.browser;

    const targets = await (await fetch(
      `http://127.0.0.1:${opened.port}/json/list`)).json();
    const page = targets.find(t => t.type === 'page');
    assert(page && page.webSocketDebuggerUrl, 'no hay pestaña CDP disponible');

    cdp = new Cdp(page.webSocketDebuggerUrl);
    await cdp.open();
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Log.enable');

    const app = `http://127.0.0.1:${serverPort}/`;
    await cdp.send('Page.navigate', { url: app });
    await cdp.waitFor('document.readyState === "complete"', 'carga de la app');
    await cdp.waitFor('!!document.getElementById("authOverlay")', 'carcasa');

    // Acceso: visible, fondo inerte y foco dentro del diálogo.
    await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'acceso visible');
    assert(await cdp.evaluate('document.querySelector("main").hasAttribute("inert")'),
      'main no queda inerte con el acceso abierto');
    await cdp.waitFor(
      'document.activeElement && !!document.activeElement.closest("#authOverlay")',
      'foco inicial dentro del acceso');

    // A-04.0: la carcasa llega por HTTP, el aviso de file:// queda oculto y el
    // punto de entrada ESM se sirve como JavaScript.
    assert(await cdp.evaluate(
      'getComputedStyle(document.getElementById("authFileWarn")).display === "none"'),
      'el aviso de file:// sigue visible sirviendo por HTTP');
    assert(await cdp.evaluate(
      'fetch("/js/main.mjs").then(r => r.ok && r.headers.get("content-type").includes("javascript"))'),
      'js/main.mjs no se sirve como JavaScript');

    // Registro por la interfaz.
    await cdp.evaluate('document.getElementById("tabRegister").click()');
    await cdp.waitFor('!document.getElementById("formRegister").hidden', 'formulario de alta');
    await cdp.evaluate(`(() => {
      const set = (id, value) => {
        const el = document.getElementById(id);
        el.value = value;
        el.dispatchEvent(new Event('input', { bubbles: true }));
      };
      set('regName', 'E2E');
      set('regEmail', ${JSON.stringify(EMAIL)});
      set('regPassword', ${JSON.stringify(PASSWORD)});
      document.getElementById('formRegister').requestSubmit();
    })()`);
    await skipSecondFactor(cdp);

    await cdp.waitFor('document.getElementById("authOverlay").hidden', 'entrada en la app');
    cdp.errors = []; // el 401 del sondeo inicial ya no interesa

    // Primer arranque: la bienvenida se abre al entrar y el consentimiento
    // cuando responde /api/telemetry-consent, así que el orden varía. Se
    // cierra el que esté abierto hasta que ninguno lo esté durante 1,5 s.
    const closeFirstRun = `(() => {
      const open = id => !document.getElementById(id).hidden;
      if (open('consentModal')) document.getElementById('btnConsentNo').click();
      else if (open('welcomeModal')) document.getElementById('btnSkipWelcome').click();
      return !open('consentModal') && !open('welcomeModal');
    })()`;
    for (let quiet = 0; quiet < 15;) {
      await cdp.waitFor(closeFirstRun, 'modales de primer arranque cerrados');
      quiet = await cdp.evaluate(closeFirstRun) ? quiet + 1 : 0;
      await sleep(100);
    }
    await leaveTour(cdp);
    // Con un diálogo abierto el fondo es inerte (U-27); cerrados, ya no.
    assert(!await cdp.evaluate('document.querySelector("main").hasAttribute("inert")'),
      'main sigue inerte tras entrar');

    // U-08 y N-19: saltarse la bienvenida es definitivo, aunque no haya asientos. Dejar el recorrido, también.
    await cdp.send('Page.reload');
    await sleep(300);
    await cdp.waitFor('document.readyState === "complete" && document.getElementById("authOverlay")?.hidden === true',
      'nueva entrada sin asientos');
    await sleep(300);
    assert(await cdp.evaluate('document.getElementById("welcomeModal").hidden'), 'la bienvenida reaparece');
    assert(await cdp.evaluate('document.getElementById("tour").hidden'), 'el recorrido reaparece');

    await cdp.evaluate(`(() => {
      window.e2eClick = id => {
        const el = document.getElementById(id);
        el.focus();
        el.click();
      };
    })()`);

    // Recorrido de las siete vistas (cuatro dentro de Contabilidad).
    for (const view of VIEWS) {
      await cdp.evaluate(`e2eClick('tab-${view}')`);
      await cdp.waitFor(
        `document.getElementById('view-${view}').classList.contains('active')`,
        `vista ${view} activa`);
    }

    // Modal de cuenta: foco al abrir, Escape y foco de vuelta al disparador.
    await cdp.evaluate('e2eClick("tab-cuentas")');
    await cdp.evaluate('e2eClick("btnNewAccount")');
    await cdp.waitFor('!document.getElementById("accountModal").hidden', 'modal de cuenta');
    assert(await cdp.evaluate('document.activeElement.id === "accName"'),
      'el modal de cuenta no enfoca su primer campo');
    await cdp.evaluate(
      'document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))');
    await cdp.waitFor('document.getElementById("accountModal").hidden', 'cierre con Escape');
    assert(await cdp.evaluate('document.activeElement.id === "btnNewAccount"'),
      'el foco no vuelve al botón que abrió la cuenta');

    // Sesiones, telemetría y contraseña: abrir, foco y cerrar por su botón.
    for (const [open, modal, close, focus] of [
      ['btnSessions', 'sessionsModal', 'btnCloseSessions', 'btnCloseSessions'],
      ['btnTelemetry', 'telemetryModal', 'btnCloseTelemetry', 'btnCloseTelemetry'],
      ['btnPassword', 'passwordModal', 'btnCancelPw', 'pwCurrent'],
    ]) {
      await cdp.evaluate(`e2eClick('${open}')`);
      await cdp.waitFor(`!document.getElementById('${modal}').hidden`, `modal ${modal}`);
      assert(await cdp.evaluate(`document.activeElement.id === '${focus}'`),
        `el modal ${modal} no enfoca el campo esperado`);
      await cdp.evaluate(`document.getElementById('${close}').click()`);
      await cdp.waitFor(`document.getElementById('${modal}').hidden`, `cierre de ${modal}`);
    }

    // CSV: abrir y cancelar.
    await cdp.evaluate('e2eClick("tab-diario")');
    await cdp.evaluate('e2eClick("btnCsv")');
    await cdp.waitFor('!document.getElementById("csvModal").hidden', 'modal CSV');
    await cdp.evaluate('document.getElementById("btnCancelCsv").click()');
    await cdp.waitFor('document.getElementById("csvModal").hidden', 'cierre CSV');

    // Asiento cuadrado creado por la UI y persistido en el servidor.
    await cdp.evaluate('e2eClick("btnNewEntry")');
    await cdp.waitFor('!document.getElementById("entryModal").hidden', 'modal de asiento');
    await cdp.evaluate(`(() => {
      document.getElementById('entryDesc').value = 'E2E asiento';
      const rows = document.querySelectorAll('#entryLines tr');
      rows[0].querySelectorAll('input')[0].value = '25';
      rows[1].querySelectorAll('input')[1].value = '25';
      document.querySelectorAll('#entryLines input').forEach(
        el => el.dispatchEvent(new Event('input', { bubbles: true })));
      document.getElementById('btnSaveEntry').click();
    })()`);
    await cdp.waitFor('document.getElementById("entryModal").hidden', 'guardado del asiento');
    // app.js ya se evalúa como módulo (A-04.0): el estado no es global; se
    // comprueba lo que ve el usuario en el diario.
    await cdp.waitFor(
      'document.getElementById("diarioList").textContent.includes("E2E asiento")',
      'asiento en el diario');
    await cdp.waitFor(
      'document.getElementById("syncBadge").textContent.includes("sincronizado")',
      'sincronización con el servidor');
    const saved = await cdp.evaluate(
      'fetch("/api/data").then(r => r.json()).then(d => d.data.entries.length)');
    assert(saved === 1, `el servidor no persistió el asiento: ${saved}`);

    // D-11b: la UI no redondea en silencio más de dos decimales.
    await cdp.evaluate('e2eClick("btnNewEntry")');
    await cdp.waitFor('!document.getElementById("entryModal").hidden', 'modal de asiento');
    await cdp.evaluate(`(() => {
      document.getElementById('entryDesc').value = 'E2E subcéntimo';
      const rows = document.querySelectorAll('#entryLines tr');
      rows[0].querySelectorAll('input')[0].value = '1.005';
      rows[1].querySelectorAll('input')[1].value = '1.005';
      document.querySelectorAll('#entryLines input').forEach(
        el => el.dispatchEvent(new Event('input', { bubbles: true })));
      document.getElementById('btnSaveEntry').click();
    })()`);
    assert(!await cdp.evaluate('document.getElementById("entryModal").hidden'),
      'el asiento con tres decimales se guardó');
    assert(await cdp.evaluate(
      'document.getElementById("entryError").textContent.includes("dos decimales")'),
      'la UI no avisa de los decimales de más');
    await cdp.evaluate('document.getElementById("btnCancelEntry").click()');
    await cdp.waitFor('document.getElementById("entryModal").hidden', 'cierre del asiento');

    // U-92: el navegador lee «120.000» como 120, y el simulador calculaba con eso.
    await cdp.evaluate('document.getElementById("tab-herramientas").click(); document.getElementById("subtab-prestamos").click()');
    for (const [text, fee] of [['120.000', false], ['120000', true]]) {
      await cdp.evaluate('(() => { const el = document.getElementById("loanAmount"); el.focus(); el.select(); })()');
      await cdp.send('Input.insertText', { text });
      const said = await cdp.evaluate(`(() => {
        document.getElementById('btnLoanCalc').click();
        return [document.getElementById('loanError').textContent, document.getElementById('loanResults').textContent];
      })()`);
      assert(fee ? !said[0] && said[1].includes('569') : said[0].includes('sin separar los miles') && !said[1],
        `un préstamo de «${text}» da ${JSON.stringify(said)}`);
    }
    await cdp.evaluate('document.getElementById("tab-contabilidad").click()'); // de vuelta al diario

    const diag = await cdp.evaluate(
      'fetch("/api/diagnose").then(r => r.json()).then(d => d.ok)');
    assert(diag === true, `el diagnóstico ve problemas tras guardar: ${diag}`);

    // P-F2: historial de versiones. El guardado del asiento dejó una copia
    // automática del estado anterior; restaurarla debe quitarlo.
    const etagBefore = await cdp.evaluate(
      'fetch("/api/data").then(r => r.headers.get("etag"))');
    await cdp.evaluate('e2eClick("btnHistory")');
    await cdp.waitFor('!document.getElementById("historyModal").hidden', 'modal historial');
    await cdp.waitFor(
      '!!document.querySelector("#historyList [data-restore]")',
      'copia en el historial');
    assert(await cdp.evaluate(
      'document.querySelector("#historyList [data-download]") !== null'),
      'el historial no ofrece descarga');
    await cdp.evaluate('document.querySelector("#historyList [data-restore]").click()');
    await cdp.waitFor('!document.getElementById("confirmModal").hidden', 'confirmación de restaurar');
    await cdp.evaluate('document.getElementById("confirmOk").click()');
    await cdp.waitFor('!document.getElementById("msgModal").hidden', 'aviso de restauración');
    await cdp.evaluate('document.getElementById("msgOk").click()');
    await cdp.waitFor('document.getElementById("historyModal").hidden', 'cierre del historial');
    const restored = await cdp.evaluate(
      'fetch("/api/data").then(r => r.json()).then(d => ({ n: (d.data.entries || []).length }))');
    assert(restored.n === 0, `la restauración no quitó el asiento: ${restored.n}`);
    const etagAfter = await cdp.evaluate(
      'fetch("/api/data").then(r => r.headers.get("etag"))');
    assert(etagAfter && etagAfter !== etagBefore,
      'la restauración no generó un ETag nuevo');
    await cdp.waitFor(
      '!document.getElementById("diarioList").textContent.includes("E2E asiento")',
      'el diario refleja la versión restaurada');

    await adminScenario(cdp, app, dataDir); // dentro está la primera cuenta
    await savingScenarios(cdp, app, dataDir);
    await archivedScenario(cdp);
    await openingScenario(cdp);
    await quickScenario(cdp);
    await shortcutScenario(cdp, app);
    await emailScenario(cdp);
    await importScenario(cdp);
    await interfaceScenario(cdp);
    await focusScenario(cdp);
    await privacyScenarios(cdp, dataDir);

    // Salida: vuelve el acceso, el fondo queda inerte y el foco entra dentro.
    await cdp.evaluate('e2eClick("btnLogout")');
    await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'acceso tras salir');
    assert(await cdp.evaluate('document.querySelector("main").hasAttribute("inert")'),
      'main no queda inerte tras cerrar sesión');
    await cdp.waitFor(
      'document.activeElement && !!document.activeElement.closest("#authOverlay")',
      'foco dentro del acceso tras salir');
    // S-67: las contraseñas escritas antes no sirven para volver a entrar.
    assert(await cdp.evaluate('[...document.querySelectorAll("input[type=password]")].every(el => !el.value)'),
      'queda una contraseña escrita tras cerrar la sesión');
    // U-29: el diálogo de recuperar la contraseña sale por delante del acceso.
    await cdp.evaluate('document.getElementById("linkReset").click()');
    assert(await onTop(cdp, 'resetModal'), 'recuperar la contraseña queda tapado por el acceso');
    await cdp.evaluate('document.getElementById("btnCancelReset").click()');
    await tourScenario(cdp);
    await longContentScenario(cdp);

    const errors = consoleErrors(cdp);
    assert(errors.length === 0, `errores de consola:\n${errors.join('\n')}`);

    const restart = async () => {
      server = startServer(serverPort, dataDir);
      await waitHttp(`${app}api/health`);
    };
    await offlineScenario(cdp, () => stop(server), restart);
    await offlineAfterLogout(cdp, () => stop(server)); // el último: apaga el servidor
    await copiesScenario(cdp, dataDir); // con el suyo, como el siguiente
    await signupScenario(cdp, dataDir);

    console.log('e2e OK: registro, vistas, modales, foco, asiento y cierre de sesión.');
  } catch (error) {
    if (server?.logs?.length) {
      console.error('--- log del servidor ---');
      console.error(server.logs.join('').slice(-2000));
    }
    if (cdp?.errors?.length) {
      console.error('--- errores del navegador ---');
      console.error(cdp.errors.join('\n'));
    }
    throw error;
  } finally {
    cdp?.close();
    await stop(browser);
    await stop(server);
    fs.rmSync(dataDir, { recursive: true, force: true });
  }
}

run().then(() => process.exit(0)).catch(error => {
  console.error(`e2e FALLÓ: ${error.message}`);
  process.exit(1);
});
