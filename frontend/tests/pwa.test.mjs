// PWA instalable (U-25, U-26), actualizaciones sin perder trabajo (D-92) y
// almacenamiento persistente (D-93).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { installDom } from './fake-dom.mjs';

const { createUpdateNotice, requestPersistence } = await import('../../js/ui/pwa.mjs');
const root = new URL('../../', import.meta.url);
const read = name => fs.readFileSync(new URL(name, root), 'utf8');
const HTML = read('index.html');
const MANIFEST = JSON.parse(read('manifest.webmanifest'));
const SW = read('sw.js');

/** Ancho y alto de un PNG (cabecera IHDR) o de un JPEG (marcador SOFn). */
function imageSize(name) {
  const b = fs.readFileSync(new URL(name, root));
  if (b.readUInt32BE(0) === 0x89504e47) return [b.readUInt32BE(16), b.readUInt32BE(20)];
  for (let i = 2; i < b.length;) {
    const marker = b[i + 1], len = b.readUInt16BE(i + 2);
    if (marker >= 0xc0 && marker <= 0xc3) return [b.readUInt16BE(i + 7), b.readUInt16BE(i + 5)];
    i += 2 + len;
  }
  throw new Error('formato desconocido: ' + name);
}

test('U-25: iOS recibe un icono PNG opaco de 180 px', () => {
  assert.match(HTML, /<link rel="apple-touch-icon" href="assets\/apple-touch-icon\.png" \/>/);
  assert.doesNotMatch(HTML, /apple-touch-icon" href="icon\.svg"/);
  assert.match(HTML, /<meta name="apple-mobile-web-app-title" content="NeverRed" \/>/);
  assert.deepEqual(imageSize('assets/apple-touch-icon.png'), [180, 180]);
});

test('U-26: el manifiesto tiene identidad, iconos PNG, maskable y capturas', () => {
  for (const key of ['id', 'name', 'short_name', 'lang', 'start_url', 'scope', 'display', 'theme_color', 'background_color']) {
    assert.ok(MANIFEST[key], key);
  }
  assert.equal(MANIFEST.lang, 'es');
  const purposes = MANIFEST.icons.map(i => `${i.sizes}:${i.purpose}`);
  for (const want of ['192x192:any', '512x512:any', '512x512:maskable']) assert.ok(purposes.includes(want), want);
  for (const icon of [...MANIFEST.icons, ...MANIFEST.screenshots]) {
    if (icon.sizes === 'any') continue;
    assert.deepEqual(imageSize(icon.src), icon.sizes.split('x').map(Number), icon.src);
  }
  const forms = MANIFEST.screenshots.map(s => s.form_factor);
  assert.ok(forms.includes('wide') && forms.includes('narrow'));
  for (const s of MANIFEST.screenshots) assert.ok(s.label, `${s.src} sin texto alternativo`);
});

test('N-17: el icono de la app instalada lleva a un asiento nuevo', () => {
  assert.deepEqual(MANIFEST.shortcuts.map(s => [s.name, s.url]), [['Nuevo asiento', './#asiento']]);
  for (const icon of MANIFEST.shortcuts[0].icons) assert.deepEqual(imageSize(icon.src), icon.sizes.split('x').map(Number));
  assert.match(read('js/auth.mjs'), /location\.hash !== '#asiento'/);
});

test('U-26: el servidor sirve los ficheros nuevos y el SW precarga el módulo', () => {
  // backend/static.py sirve assets/ completo; pwa.mjs es parte de la carcasa.
  assert.match(SW, /'js\/ui\/pwa\.mjs'/);
  assert.match(SW, /'\/js\/ui\/pwa\.mjs'/);
  assert.match(read('app.js'), /from '\.\/js\/ui\/pwa\.mjs'/);
});

function updateNotice({ unsaved = false, modalOpen = false } = {}) {
  const { $ } = installDom();
  globalThis.document.querySelector = sel => (sel === '.modal-backdrop:not([hidden])' && modalOpen ? $('entryModal') : null);
  $('updateNotice').hidden = true;
  let reloads = 0;
  const notice = createUpdateNotice({ hasUnsaved: () => unsaved, reload: () => { reloads++; } });
  return { $, notice, reloads: () => reloads };
}

test('D-92: en reposo, la versión nueva se aplica sola', () => {
  const t = updateNotice();
  t.notice.onControllerChange();
  assert.equal(t.reloads(), 1);
  assert.equal(t.$('updateNotice').hidden, true);
  t.notice.onControllerChange();
  assert.equal(t.reloads(), 1, 'recarga dos veces');
});

test('D-92: con un diálogo abierto o cambios sin guardar, avisa y no recarga', () => {
  for (const state of [{ modalOpen: true }, { unsaved: true }]) {
    const t = updateNotice(state);
    t.notice.onControllerChange();
    assert.equal(t.reloads(), 0, JSON.stringify(state));
    assert.equal(t.$('updateNotice').hidden, false);
    t.$('btnUpdateReload').click();
    assert.equal(t.reloads(), 1, 'el botón no recarga');
  }
  assert.match(HTML, /<div id="updateNotice" class="update-notice" role="status" hidden>/);
});

test('U-67: la hoja de estilo conoce el alto del aviso, y sigue sus cambios', () => {
  const { $ } = installDom(), root = globalThis.document.documentElement;
  let changed = null;
  globalThis.window.ResizeObserver = class { constructor(fn) { changed = fn; } observe(el) { assert.equal(el, $('updateNotice')); } };
  createUpdateNotice({ hasUnsaved: () => false, reload() {} });
  for (const height of [63, 144]) { // una línea o cinco: lo decide el ancho, el idioma o la letra
    $('updateNotice').offsetHeight = height;
    changed();
    assert.equal(root.style['--notice-height'], `${height}px`);
  }
  // Un navegador sin ResizeObserver avisa igual; styles.css pone entonces un alto fijo.
  installDom();
  createUpdateNotice({ hasUnsaved: () => true, reload() {} }).onControllerChange();
  assert.equal(globalThis.document.getElementById('updateNotice').hidden, false);
});

function fakeNavigator({ standalone = false, persisted = false, grant = true, missing = false } = {}) {
  const calls = [];
  const nav = {
    storage: missing ? undefined : {
      persisted: async () => { calls.push('persisted'); return persisted; },
      persist: async () => { calls.push('persist'); return grant; },
    },
  };
  const win = { matchMedia: q => ({ matches: standalone && q === '(display-mode: standalone)' }) };
  return { nav, win, calls };
}

test('D-112: sin autoapagado no se envía ningún latido después del primero', async () => {
  // El final de app.js, tal cual, con un navegador mínimo.
  const app = read('app.js'), code = app.slice(app.indexOf('let tabId = uid();'));
  for (const [answer, wanted] of [[{ quit_when_idle: false }, 1], [{ quit_when_idle: true }, 4], [{ ok: true }, 4], [null, 4]]) {
    const sent = [], on = {}, listen = { addEventListener: (type, fn) => { on[type] = fn; } };
    let tick = null, n = 0;
    vm.runInNewContext(code, {
      uid: () => 'pestaña' + n++, ctx: { api: p => p }, navigator: {}, window: listen, document: { hidden: false, ...listen },
      setInterval: fn => { tick = fn; return 7; }, clearInterval: id => { assert.equal(id, 7); tick = null; },
      // `null`: un proxy responde con una página de error, no con JSON.
      fetch: async (url, opts) => { sent.push(JSON.parse(opts.body)); return { json: async () => { if (!answer) throw new Error('HTML'); return answer; } }; },
    });
    await new Promise(r => setTimeout(r, 5));
    if (tick) tick();
    on.visibilitychange();
    on.pagehide();
    assert.equal(sent.length, wanted, JSON.stringify(answer));
    if (wanted > 1) assert.deepEqual(sent.map(b => b.closing), [false, false, false, true]);
  }
});

/** El final de app.js en un navegador mínimo, con el servidor que se apaga solo. */
function openPage({ vendor = 'Google Inc.', quits = true, worker = true } = {}) {
  const app = read('app.js'), code = app.slice(app.indexOf('let tabId = uid();'));
  const sent = [], told = [], locks = [], on = {}, timers = new Map(), listen = { addEventListener: (type, fn) => { on[type] = fn; } };
  const document = { hidden: false, ...listen }, controller = { postMessage: m => told.push(m.tab) };
  let n = 0, tick = null;
  const navigator = {
    vendor, serviceWorker: { controller: worker ? controller : null },
    locks: { request: (name, fn) => { locks.push({ name, grant: () => fn({ name }) }); } },
  };
  vm.runInNewContext(code, {
    uid: () => 'carga' + n++, ctx: { api: p => p }, window: listen, document, navigator, setInterval: fn => { tick = fn; return 7; }, clearInterval() {},
    setTimeout: (fn, ms) => { timers.set(++n, { fn, ms }); return n; },
    fetch: async (url, opts) => { sent.push(JSON.parse(opts.body)); return { json: async () => ({ quit_when_idle: quits }) }; },
  });
  const wait = () => { for (const [id, { fn, ms }] of timers) { assert.ok(ms < 20000, 'el servidor se apaga a los 20 s'); timers.delete(id); fn(); } };
  return { sent, told, locks, on, wait, navigator, controller, beat: () => tick(), settle: () => new Promise(r => setTimeout(r, 2)) };
}

test('D-113: al salir de Safari, la página también se despide', async () => {
  // Safari mata la página tras «beforeunload»: no llega a «pagehide».
  let page = openPage();
  page.on.beforeunload({ defaultPrevented: false });
  assert.equal(page.sent.at(-1).closing, true, 'no se despide');
  // Una descarga o un enlace de correo también lo lanzan, y la página sigue: vuelve a contar con otro identificador.
  const gone = page.sent.at(-1).tab;
  page.wait();
  assert.equal(page.sent.at(-1).closing, false);
  assert.notEqual(page.sent.at(-1).tab, gone, 'el servidor no hace caso de quien ya se ha despedido');

  // Si se pregunta antes de cerrar, la página sigue abierta mientras se contesta.
  page = openPage();
  page.on.beforeunload({ defaultPrevented: true });
  assert.ok(page.sent.every(b => !b.closing), 'se despide con la pregunta en pantalla');

  // Los demás navegadores siguen con «pagehide»: al volver con «Atrás» cuenta una sola página.
  page = openPage();
  page.on.beforeunload({ defaultPrevented: false });
  page.on.pagehide();
  page.on.visibilitychange();
  assert.ok(page.sent.slice(1).every(b => b.closing));
  page.on.pageshow({ persisted: true });
  page.wait();
  assert.equal(new Set(page.sent.filter(b => !b.closing).map(b => b.tab)).size, 2, 'la primera carga y la vuelta');
});

test('D-113: en Safari, el service worker sabe de cada página, y solo cuando ella ya tiene su cerrojo', async () => {
  const page = openPage({ vendor: 'Apple Computer, Inc.' });
  await page.settle();
  const [first] = page.locks;
  assert.equal(first.name, page.sent[0].tab);
  // Antes de tenerlo no se dice: lo conseguiría el service worker, y daría por cerrada una página abierta.
  assert.deepEqual(page.told, []);
  assert.equal(await Promise.race([first.grant(), 'lo sigue teniendo']), 'lo sigue teniendo');
  assert.deepEqual(page.told, [first.name]);
  // Safari puede reiniciar el service worker: se le repite en cada latido, sin pedir otro cerrojo.
  page.beat();
  await page.settle();
  assert.deepEqual([page.told, page.locks.length], [[first.name, first.name], 1]);
  // Tras una descarga vuelve a contar con otro identificador, y con otro cerrojo.
  page.on.beforeunload({ defaultPrevented: false });
  await page.settle();
  page.wait();
  await page.settle();
  assert.equal(page.locks.length, 2);
  page.locks[1].grant();
  assert.equal(page.told.at(-1), page.sent.at(-1).tab);
  assert.notEqual(page.told.at(-1), first.name);

  // La primera vez que se abre aún no hay service worker: se le dice en cuanto lo haya.
  const fresh = openPage({ vendor: 'Apple Computer, Inc.', worker: false });
  await fresh.settle();
  fresh.locks[0].grant();
  assert.deepEqual(fresh.told, []);
  fresh.navigator.serviceWorker.controller = fresh.controller;
  fresh.beat();
  await fresh.settle();
  assert.deepEqual(fresh.told, [fresh.sent[0].tab]);

  // Ni en los demás navegadores ni en un servidor que no se apaga solo. Y sin cerrojos, nada falla.
  for (const how of [{}, { vendor: 'Apple Computer, Inc.', quits: false }]) {
    const other = openPage(how);
    await other.settle();
    assert.deepEqual([other.locks, other.told], [[], []], JSON.stringify(how));
  }
  const old = openPage({ vendor: 'Apple Computer, Inc.' });
  delete old.navigator.locks;
  await old.settle();
  old.beat();
  assert.equal(old.sent.length, 2);
});

test('D-93: solo se pide almacenamiento persistente con la app instalada', async () => {
  let f = fakeNavigator();
  assert.equal(await requestPersistence(f.nav, f.win), false);
  assert.deepEqual(f.calls, [], 'en una pestaña normal no se pide');
  f = fakeNavigator({ standalone: true });
  assert.equal(await requestPersistence(f.nav, f.win), true);
  assert.deepEqual(f.calls, ['persisted', 'persist']);
  f = fakeNavigator({ standalone: true, persisted: true });
  assert.equal(await requestPersistence(f.nav, f.win), true);
  assert.deepEqual(f.calls, ['persisted'], 'lo pide otra vez aunque ya lo tenga');
  f = fakeNavigator({ standalone: true, missing: true });
  assert.equal(await requestPersistence(f.nav, f.win), false);
  // Safari en la pantalla de inicio usa navigator.standalone.
  f = fakeNavigator();
  f.nav.standalone = true;
  assert.equal(await requestPersistence(f.nav, f.win), true);
});
