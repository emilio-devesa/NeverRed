#!/usr/bin/env node
// Arnés e2e mínimo de solo desarrollo (AD-21).
//
// Arranca el servidor real con una base de datos temporal y un navegador
// headless por CDP, recorre el acceso, las vistas y los modales, y comprueba
// foco y sincronización. Sin dependencias npm y fuera de CI, Docker,
// empaquetados, service worker y suite por defecto.
//
// Uso: node e2e/e2e.mjs
// Requiere: Python 3, Node >= 22 (WebSocket global) y Chrome/Chromium o la
// shell headless de Playwright. NEVERRED_CHROME permite indicar el binario.

import { spawn } from 'node:child_process';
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
const VIEWS = ['inicio', 'diario', 'mayor', 'cuentas', 'informes', 'herramientas'];

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function assert(ok, message) {
  if (!ok) throw new Error(message);
}

function exists(file) {
  try { return fs.statSync(file).isFile(); } catch { return false; }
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
      if (await this.evaluate(expression)) return;
      await sleep(100);
    }
    throw new Error(`timeout esperando: ${label}`);
  }

  close() {
    try { this.ws?.close(); } catch { /* ya cerrado */ }
  }
}

function startServer(port, dataDir) {
  const env = {
    ...process.env,
    NEVERRED_DB: path.join(dataDir, 'neverred.db'),
    NEVERRED_FAST_HASH: '1',   // solo desarrollo: hash rápido y determinista
    NEVERRED_RATE_MAX: '1000', // el arnés se repite desde la misma IP
  };
  const child = spawn(
    'python3', ['backend/server.py', '--host', '127.0.0.1', '--port', String(port)],
    { cwd: ROOT, env, stdio: ['ignore', 'pipe', 'pipe'] });
  child.logs = [];
  child.stdout.on('data', b => child.logs.push(b.toString()));
  child.stderr.on('data', b => child.logs.push(b.toString()));
  return child;
}

function startBrowser(binary, debugPort, dataDir) {
  const shell = /headless[-_]shell|headless_shell/.test(binary);
  const args = [
    `--remote-debugging-port=${debugPort}`,
    '--remote-debugging-address=127.0.0.1',
    `--user-data-dir=${path.join(dataDir, 'profile')}`,
    '--no-first-run', '--no-default-browser-check', '--disable-gpu',
    '--disable-background-networking', '--disable-extensions',
    '--window-size=1280,900',
  ];
  if (!shell) args.push('--headless=new');
  args.push('about:blank');
  const child = spawn(binary, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  child.logs = [];
  child.stdout.on('data', b => child.logs.push(b.toString()));
  child.stderr.on('data', b => child.logs.push(b.toString()));
  return child;
}

async function stop(child) {
  if (!child || child.exitCode !== null) return;
  child.kill('SIGTERM');
  const end = Date.now() + 5000;
  while (child.exitCode === null && Date.now() < end) await sleep(100);
  if (child.exitCode === null) child.kill('SIGKILL');
}

function consoleErrors(cdp) {
  // El sondeo de sesión del arranque devuelve 401 antes del registro: es
  // esperado. El resto de errores sí cuenta.
  return cdp.errors.filter(text => !/favicon|status of 401/i.test(text));
}

async function run() {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'neverred-e2e-'));
  const browserPath = findBrowser();
  const serverPort = await freePort();
  const debugPort = await freePort();
  let server = null;
  let browser = null;
  let cdp = null;

  try {
    server = startServer(serverPort, dataDir);
    await waitHttp(`http://127.0.0.1:${serverPort}/api/health`);

    browser = startBrowser(browserPath, debugPort, dataDir);
    await waitHttp(`http://127.0.0.1:${debugPort}/json/version`);

    const targets = await (await fetch(
      `http://127.0.0.1:${debugPort}/json/list`)).json();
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

    await cdp.waitFor('document.getElementById("authOverlay").hidden', 'entrada en la app');
    cdp.errors = []; // el 401 del sondeo inicial ya no interesa
    assert(!await cdp.evaluate('document.querySelector("main").hasAttribute("inert")'),
      'main sigue inerte tras entrar');

    // Primer arranque: consentimiento y bienvenida (orden variable).
    if (await cdp.evaluate('!document.getElementById("consentModal").hidden')) {
      await cdp.evaluate('document.getElementById("btnConsentNo").click()');
    }
    if (await cdp.evaluate('!document.getElementById("welcomeModal").hidden')) {
      await cdp.evaluate('document.getElementById("btnSkipWelcome").click()');
    }
    await cdp.waitFor(
      'document.getElementById("consentModal").hidden && document.getElementById("welcomeModal").hidden',
      'modales de primer arranque cerrados');

    await cdp.evaluate(`(() => {
      window.e2eClick = id => {
        const el = document.getElementById(id);
        el.focus();
        el.click();
      };
    })()`);

    // Recorrido de las seis vistas.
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
      'document.querySelector("#historyList a[href*=\'/download\']") !== null'),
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

    // Salida: vuelve el acceso, el fondo queda inerte y el foco entra dentro.
    await cdp.evaluate('e2eClick("btnLogout")');
    await cdp.waitFor('!document.getElementById("authOverlay").hidden', 'acceso tras salir');
    assert(await cdp.evaluate('document.querySelector("main").hasAttribute("inert")'),
      'main no queda inerte tras cerrar sesión');
    await cdp.waitFor(
      'document.activeElement && !!document.activeElement.closest("#authOverlay")',
      'foco dentro del acceso tras salir');

    const errors = consoleErrors(cdp);
    assert(errors.length === 0, `errores de consola:\n${errors.join('\n')}`);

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
