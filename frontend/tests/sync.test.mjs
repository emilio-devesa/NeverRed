// Motor de guardado con un servidor simulado: respuestas lentas, cortes,
// respuestas perdidas, dos pestañas y sesión caducada. Sin navegador.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';

globalThis.NR = createRequire(import.meta.url)('../../lib/contabilidad.js');
const elements = new Map();
const handlers = {};
globalThis.document = {
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, { hidden: true, textContent: '', handlers: {}, addEventListener(t, f) { this.handlers[t] = f; } });
    return elements.get(id);
  },
  querySelector: () => openDialog, // el diálogo abierto, si lo hay
  addEventListener(t, f) { handlers[t] = f; },
};
let openDialog = null;
globalThis.window = { addEventListener(t, f) { handlers[t] = f; } };
globalThis.navigator ??= {}; // Node 20 no lo define
const disk = new Map();
globalThis.localStorage = {
  getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k),
};

const { createStore } = await import('../../js/core/store.mjs');
const { createSync } = await import('../../js/core/sync.mjs');
const { fingerprint, payloadOf } = await import('../../js/core/document.mjs');

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(fn, label) {
  for (let i = 0; i < 400; i++) { if (fn()) return; await sleep(5); }
  assert.fail('no ocurrió: ' + label);
}

/** Servidor con ETag; `mode` simula red y errores, `delay` la lentitud. */
function makeServer() {
  const s = { data: {}, version: 0, mode: 'ok', delay: 0, puts: [], active: 0, maxActive: 0, etag: 'v0' };
  s.commit = body => { s.data = JSON.parse(JSON.stringify(body)); s.etag = 'v' + ++s.version; };
  s.copies = []; // lo que «Mantener los míos» deja antes en el historial (D-98)
  s.snapshot = async (reason, data = s.data) => { // `data`: lo que «Recargar» va a descartar (D-103)
    if (s.mode !== 'ok') return s.mode === 'down' ? 'offline' : Number(s.mode);
    s.copies.push([reason, names(data)]);
    return null;
  };
  const reply = (status, body) => ({
    ok: status < 300, status, headers: { get: h => (h === 'ETag' ? s.etag : null) }, json: async () => body,
  });
  s.fetch = async (url, opts = {}) => {
    const mode = s.mode;
    if (mode === 'down') throw new TypeError('sin red');
    if (opts.method !== 'PUT') {
      if (s.delay) await sleep(s.delay);
      if (mode === '401') return reply(401, {});
      return opts.headers['If-None-Match'] === s.etag ? reply(304, {}) : reply(200, { data: s.data });
    }
    const body = JSON.parse(opts.body);
    s.puts.push({ body, keepalive: !!opts.keepalive });
    s.maxActive = Math.max(s.maxActive, ++s.active);
    if (s.delay) await sleep(s.delay);
    s.active--;
    if (mode === '401') return reply(401, {});
    if (mode === '400') return reply(400, { error: 'Motivo del servidor.' });
    if (mode === '413') return reply(413, { error: 'Tu libro ocupa 6000 KB y el máximo de este servidor es 5120 KB. No se ha guardado.', code: 'quota' });
    if (mode === '500') return reply(500, {});
    if ((opts.headers['If-Match'] || s.etag) !== s.etag) return reply(409, { server: s.data, etag: s.etag });
    s.commit(body);
    if (mode === 'lost') throw new TypeError('respuesta perdida');
    return reply(200, { etag: s.etag });
  };
  return s;
}

function makeTab(server, { slow, base = [] } = {}) {
  const alerts = [];
  const tracked = [];
  let n = 0;
  const store = createStore({ baseAccounts: base, newId: () => 't' + Math.random() + n++ });
  store.currentUser = { id: 7, name: 'Prueba' };
  store.state = { user: { name: '', currency: 'EUR' }, accounts: [], entries: [], seq: 1, budgets: {}, recurring: [] };
  const sync = createSync({
    store, api: p => p, authHeaders: x => ({ ...x }), snapshot: (reason, data) => server.snapshot(reason, data),
    dialogs: { showAlert: m => alerts.push(m), showConfirm: async m => { tab.asked = m; return tab.answer; } },
    onUnauthorized: () => { tab.loggedOut = true; sync.reset(); store.currentUser = null; },
    renderAll() { tab.paints = (tab.paints || 0) + 1; }, track: e => tracked.push(e), delays: slow || { debounce: 5, retry: 10, retryMax: 40 },
  });
  sync.etag = server.etag;
  sync.bind();
  const tab = {
    store, sync, alerts, tracked,
    edit(text) { store.state.accounts.push({ id: text, name: text, type: 'Activo', code: '1' }); sync.save(); },
  };
  return tab;
}
const names = data => (data.accounts || []).map(a => a.name);
const badge = () => document.getElementById('syncBadge').textContent;
const conflictVisible = () => !document.getElementById('conflictBar').hidden;

let server;
beforeEach(() => {
  elements.clear(); disk.clear();
  openDialog = null;
  server = makeServer();
  globalThis.fetch = (...a) => server.fetch(...a);
});

test('D-34: cada guardado queda marcado hasta que el servidor confirma', async () => {
  const tab = makeTab(server);
  tab.edit('a');
  assert.ok(tab.store.hasOfflinePending(), 'sin marca, una recarga perdería el cambio');
  assert.equal(tab.store.pendingDetail().base, 'v0');
  await until(() => !tab.sync.hasUnsaved(), 'confirmación');
  assert.equal(badge(), '✓ sincronizado');
  assert.ok(!tab.store.hasOfflinePending());
});

test('D-129: un proxy que comprime cambia el ETag y no por eso hay conflicto', async () => {
  // Caddy con `encode` añade «-gzip"» a la cabecera; nginx con `gzip`, si no
  // lleva comillas, la quita. La versión buena es la del cuerpo.
  const direct = server.fetch;
  for (const mangle of [v => `${v}-gzip"`, () => null]) {
    server.fetch = async (url, opts) => {
      const res = await direct(url, opts);
      const body = { etag: server.etag, ...await res.json() };
      return { ...res, headers: { get: h => mangle(res.headers.get(h)) }, json: async () => body };
    };
    const tab = makeTab(server);
    tab.sync.etag = (await tab.sync.fetchServerData()).etag;
    tab.edit('a');
    await until(() => !tab.sync.hasUnsaved(), 'primer guardado');
    tab.edit('b');
    await until(() => !tab.sync.hasUnsaved(), 'segundo guardado');
    assert.ok(!conflictVisible());
  }
});

test('D-36: dos ediciones con respuesta lenta no chocan entre sí', async () => {
  server.delay = 60;
  const tab = makeTab(server);
  tab.edit('a');
  await until(() => server.active === 1, 'primer envío');
  tab.edit('b');
  await sleep(20);
  assert.ok(tab.store.hasOfflinePending());
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  assert.deepEqual(names(server.data), ['a', 'b']);
  assert.equal(server.maxActive, 1, 'hubo dos envíos a la vez');
  assert.ok(!conflictVisible());
});

test('D-35: tras un corte se reintenta solo', async () => {
  const tab = makeTab(server);
  server.mode = 'down';
  tab.edit('a');
  await until(() => /reintentando/.test(badge()), 'estado de reintento');
  server.mode = 'ok';
  await until(() => badge() === '✓ sincronizado', 'reintento');
  assert.deepEqual(names(server.data), ['a']);
});

test('D-35: un 500 se reintenta y el evento online no espera al temporizador', async () => {
  const tab = makeTab(server, { slow: { debounce: 5, retry: 60000 } });
  server.mode = '500';
  tab.edit('a');
  await until(() => /reintentando/.test(badge()), 'estado de reintento');
  server.mode = 'ok';
  handlers.online();
  await until(() => badge() === '✓ sincronizado', 'envío al volver la red');
  tab.sync.reset();
});

test('una respuesta perdida no se toma por un cambio de otro dispositivo', async () => {
  const tab = makeTab(server);
  server.mode = 'lost';
  tab.edit('a');
  await until(() => server.version === 1, 'el servidor guardó');
  server.mode = 'ok';
  tab.edit('b');
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  assert.ok(!conflictVisible());
  assert.deepEqual(names(server.data), ['a', 'b']);
});

test('un conflicto real avisa, no se sobrescribe y «Mantener» respeta un tercer cambio', async () => {
  const tab = makeTab(server);
  server.commit({ accounts: [{ name: 'otra' }] });
  tab.edit('a');
  await until(conflictVisible, 'barra de conflicto');
  assert.deepEqual(names(server.data), ['otra']);
  tab.edit('b');
  await sleep(30);
  assert.deepEqual(names(server.data), ['otra'], 'se envió sin decidir');
  assert.equal(await tab.sync.flush(), false);
  server.commit({ accounts: [{ name: 'tercera' }] });
  await document.getElementById('btnConflictKeep').handlers.click();
  assert.ok(conflictVisible(), 'el tercer cambio se pisó sin preguntar');
  assert.deepEqual(names(server.data), ['tercera']);
  await document.getElementById('btnConflictKeep').handlers.click();
  assert.deepEqual(names(server.data), ['a', 'b']);
  assert.equal(badge(), '✓ sincronizado');
});

test('«Mantener los míos» sin red conserva la marca de pendiente', async () => {
  const tab = makeTab(server);
  server.commit({ accounts: [{ name: 'otra' }] });
  tab.edit('a');
  await until(conflictVisible, 'barra de conflicto');
  server.mode = 'down';
  await document.getElementById('btnConflictKeep').handlers.click();
  assert.ok(tab.store.hasOfflinePending());
  tab.sync.reset();
});

test('D-98: «Mantener los míos» deja antes en el historial lo del servidor; si no puede, no lo pisa', async () => {
  const tab = makeTab(server);
  server.commit({ accounts: [{ name: 'otra' }] });
  tab.edit('a');
  await until(conflictVisible, 'barra de conflicto');
  const keep = document.getElementById('btnConflictKeep').handlers.click;
  for (const mode of ['down', '500']) {
    server.mode = mode;
    await keep();
    assert.ok(conflictVisible(), 'el conflicto se dio por resuelto');
    assert.match(tab.alerts.pop(), /no se ha sobrescrito nada/);
  }
  server.mode = 'ok';
  assert.deepEqual(names(server.data), ['otra']);
  await Promise.all([keep(), keep()]); // un doble clic no deja dos copias
  assert.deepEqual(server.copies, [['conflict', ['otra']]]);
  assert.deepEqual(names(server.data), ['a']);
});

test('D-103: el aviso dice en qué cambian las copias y «Recargar» deja la de aquí en el historial', async () => {
  const tab = makeTab(server);
  const e = id => ({ id, date: '2026-12-01', desc: id, lines: [] });
  server.commit({ accounts: [{ name: 'otra' }], entries: [e('suyo'), { ...e('común'), desc: 'cambiado' }] });
  tab.store.state.entries = [e('mío'), e('también mío'), e('común')];
  tab.edit('a');
  await until(conflictVisible, 'barra de conflicto');
  assert.match(document.getElementById('conflictText').textContent, new RegExp('otro dispositivo o pestaña\\. Solo en este navegador: 2 asientos\\. ' +
    'Solo en el servidor: 1 asiento\\. Distinto en cada copia: 1 asiento\\. Cambian las cuentas.*Historial'));
  const reload = document.getElementById('btnConflictReload').handlers.click;
  // Sin copia en el historial, perder los cambios lo decide el usuario.
  for (const mode of ['down', '413']) {
    server.mode = mode;
    tab.answer = false;
    await reload();
    assert.match(tab.asked, /sus cambios se perderán/);
    assert.ok(conflictVisible());
    assert.deepEqual(names(tab.store.state), ['a'], 'se ha descartado sin permiso');
  }
  server.mode = 'ok';
  tab.asked = null;
  // Lo que se escribe mientras se guarda la copia no está en ella: no se descarta.
  const pending = reload();
  tab.edit('b');
  await pending;
  assert.deepEqual(names(tab.store.state), ['a', 'b']);
  server.copies.length = 0;
  await Promise.all([reload(), reload()]);
  assert.equal(tab.asked, null);
  assert.deepEqual(server.copies, [['conflict', ['a', 'b']]]);
  assert.ok(!conflictVisible());
  assert.deepEqual(names(tab.store.state), ['otra']);
  await until(() => !tab.sync.hasUnsaved(), 'guardado');
});

test('D-97: si se ha borrado todo desde otro equipo, se pregunta antes de volver a subirlo', async () => {
  const tab = makeTab(server, { base: [{ code: '570', name: 'Caja', type: 'Activo' }] });
  tab.edit('a');
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  server.commit({});
  tab.edit('b');
  await until(conflictVisible, 'barra de conflicto');
  assert.match(document.getElementById('conflictText').textContent, /no hay ninguna contabilidad tuya/);
  const reload = document.getElementById('btnConflictReload').handlers.click;
  tab.answer = false;
  await reload();
  assert.ok(conflictVisible(), 'se ha descartado el libro sin confirmarlo');
  assert.deepEqual(names(tab.store.state), ['a', 'b']);
  tab.answer = true;
  await reload();
  await until(() => !tab.sync.hasUnsaved(), 'guardado');
  assert.deepEqual(names(server.data), ['Caja'], 'no empieza con el plan base');
  assert.deepEqual(server.copies, [], 'el historial devolvería lo que se borró a propósito');
});

test('D-97: al volver la conexión, un servidor sin datos no recibe la copia sin preguntar', async () => {
  const tab = makeTab(server);
  tab.sync.offline = true;
  tab.edit('a');
  await until(conflictVisible, 'pregunta al reconectar');
  assert.equal(server.puts.length, 0, 'se ha subido sin preguntar');
  await document.getElementById('btnConflictKeep').handlers.click();
  assert.deepEqual(names(server.data), ['a']);
});

// ---- U-39: abrir la aplicación sin conexión ----
/** Deja en el navegador la copia de una sesión anterior, ya subida o con el último
 *  cambio pendiente, y la abre sin servidor, como «Trabajar sin conexión». */
async function openOffline({ pending = false, slow } = {}) {
  elements.clear(); disk.clear();
  server = makeServer();
  const before = makeTab(server);
  before.edit('a');
  await until(() => !before.sync.hasUnsaved(), 'primer guardado');
  server.mode = 'down';
  if (pending) before.edit('sin subir');
  before.sync.reset();
  return reload(slow);
}
function reload(slow) {
  const tab = makeTab(server, { slow });
  tab.store.state = JSON.parse(disk.get('neverred_v1:7'));
  tab.sync.startOffline();
  server.puts.length = 0;
  return tab;
}
const otherDevice = (...list) => server.commit({ accounts: list.map(name => ({ id: name, name, type: 'Activo', code: '1' })), entries: [], seq: 1 });
const reconnect = async () => { server.mode = 'ok'; handlers.online(); await sleep(40); };

test('U-39: al volver la conexión solo se pregunta si hay algo que elegir', async () => {
  // [qué se hace aquí, qué ha pasado en el servidor, se pregunta, qué queda aquí, qué queda allí]
  for (const [here, there, asks, mine, theirs] of [
    [[], null, false, 'a', 'a'],
    [[], ['a', 'z'], false, 'a,z', 'a,z'],
    [['b'], null, false, 'a,b', 'a,b'],
    [['b'], ['a', 'z'], true, 'a,b', 'a,z'],
    [[], [], true, 'a', ''],
    [['b'], [], true, 'a,b', ''],
  ]) {
    const label = JSON.stringify([here, there]);
    const tab = await openOffline();
    for (const name of here) tab.edit(name);
    await sleep(15);
    assert.equal(server.puts.length, 0, label);
    if (there) otherDevice(...there);
    await reconnect();
    assert.equal(conflictVisible(), asks, label);
    assert.deepEqual([names(tab.store.state).join(), names(server.data).join()], [mine, theirs], label);
    assert.equal(tab.sync.offline, asks, label);
    assert.equal(tab.sync.hasUnsaved(), asks, label);
    tab.sync.reset();
  }
});

test('U-88: si vuelve el servidor y el sistema no avisa, los cambios se suben solos', async () => {
  const fast = { debounce: 5, retry: 10, retryMax: 40, reconnect: 20, again: 20 };
  let asked = 0;
  globalThis.fetch = (url, opts = {}) => { if (opts.method !== 'PUT') asked++; return server.fetch(url, opts); };
  const start = async () => { const tab = await openOffline({ slow: fast }); tab.edit('b'); asked = 0; return tab; };
  const shown = state => { document.visibilityState = state; handlers.visibilitychange?.(); };
  let tab = await start();
  await until(() => asked > 2, 'intentos mientras sigue parado');
  assert.ok(tab.sync.offline);
  server.mode = 'ok';
  await until(() => names(server.data).join() === 'a,b', 'subida sin tocar nada');
  await until(() => badge() === '✓ sincronizado', 'confirmación');
  asked = 0;
  await sleep(60);
  assert.equal(asked, 0, 'sigue preguntando con la conexión recuperada');
  // Con cambios también allí, se pregunta, y mientras no se decide no se vuelve a mirar.
  tab = await start();
  otherDevice('a', 'z');
  server.mode = 'ok';
  await until(conflictVisible, 'la pregunta');
  asked = 0;
  await sleep(60);
  assert.equal(asked, 0, 'se repite la pregunta');
  assert.deepEqual([names(tab.store.state).join(), names(server.data).join()], ['a,b', 'a,z']);
  tab.sync.reset();
  // Ni con la página oculta ni con un diálogo abierto: si la sesión hubiera caducado, lo cerraría.
  tab = await start();
  shown('hidden');
  await sleep(30);
  asked = 0;
  server.mode = 'ok';
  await sleep(60);
  assert.equal(asked, 0, 'con la página oculta');
  openDialog = {};
  shown('visible');
  await sleep(60);
  assert.equal(asked, 0, 'con un diálogo abierto');
  openDialog = null;
  await until(() => badge() === '✓ sincronizado', 'al cerrar el diálogo');
  // Al volver a la pestaña no se espera a que toque.
  tab = await openOffline({ slow: { ...fast, reconnect: 60000 } });
  server.mode = 'ok';
  tab.sync.lastReconnectTry = 0;
  shown('visible');
  await until(() => !tab.sync.offline, 'al volver a la pestaña');
  // Al salir se deja de mirar.
  tab = await start();
  tab.sync.reset();
  asked = 0;
  await sleep(60);
  assert.equal(asked, 0, 'con la sesión cerrada');
  delete document.visibilityState;
});

// ---- N-24: al volver a la pestaña, lo cambiado en otra o en otro dispositivo ----
const back = () => { document.visibilityState = 'visible'; handlers.visibilitychange(); };
async function openAnd(...list) {
  const tab = makeTab(server, { slow: { debounce: 5, retry: 10, retryMax: 40, again: 40 } });
  for (const name of list) tab.edit(name);
  await until(() => !tab.sync.hasUnsaved(), 'primer guardado');
  tab.asks = tab.paints = 0;
  tab.shown = () => names(tab.store.state).join();
  globalThis.fetch = (url, opts = {}) => { if (opts.method !== 'PUT') { tab.asks++; tab.asked = opts.headers; } return server.fetch(url, opts); };
  server.puts.length = 0;
  return tab;
}

test('N-24: al volver a la pestaña se ve lo cambiado en otro dispositivo, y editar no pregunta', async () => {
  const tab = await openAnd('a');
  back();
  await sleep(20);
  assert.deepEqual([tab.asks, tab.shown(), tab.paints], [1, 'a', 0], 'sin cambios, un 304 y nada más');
  assert.equal(tab.asked['If-None-Match'], server.etag, 'dice la versión que tiene: el servidor no manda el libro');
  otherDevice('a', 'z');
  back();
  await until(() => tab.shown() === 'a,z', 'lo del otro dispositivo');
  assert.equal(tab.paints, 1);
  assert.deepEqual([badge(), tab.sync.hasUnsaved(), server.puts.length, conflictVisible()], ['✓ sincronizado', false, 0, false],
    'no se vuelve a subir lo que se acaba de traer');
  assert.equal(names(JSON.parse(disk.get('neverred_v1:7'))).join(), 'a,z', 'la copia para trabajar sin conexión');
  tab.edit('b');
  await until(() => names(server.data).join() === 'a,z,b', 'el cambio de aquí');
  assert.equal(conflictVisible(), false);
  // Un proxy que quite la cabecera recibe el libro entero: si es el mismo, no se repinta.
  await until(() => !tab.sync.hasUnsaved(), 'segundo guardado');
  const { fetch } = globalThis;
  globalThis.fetch = (url, opts) => fetch(url, { ...opts, headers: {} });
  tab.asks = tab.paints = 0;
  back();
  await sleep(20);
  assert.deepEqual([tab.asks, tab.paints], [1, 0]);
  tab.sync.reset();
});

test('N-24: si lo que llega venía mal de una versión anterior, se corrige y se guarda corregido', async () => {
  const tab = await openAnd('a');
  otherDevice('a', 'z');
  server.data.budgets = { 'no existe': 50 };
  back();
  await until(() => server.puts.length === 1, 'la corrección');
  assert.deepEqual([tab.shown(), server.puts[0].body.budgets], ['a,z', {}]);
  await until(() => !tab.sync.hasUnsaved(), 'guardado');
  assert.equal(conflictVisible(), false);
  tab.sync.reset();
});

test('N-24: se mira otra vez poco después, por si no había red u otra pestaña aún guardaba', async () => {
  const tab = await openAnd('a');
  otherDevice('a', 'z');
  server.mode = 'down';
  back();
  await sleep(15);
  server.mode = 'ok';
  assert.equal(tab.shown(), 'a');
  await until(() => tab.shown() === 'a,z', 'al segundo intento');
  // La marca de la otra pestaña está en el navegador, que es el mismo.
  otherDevice('a', 'z', 'y');
  disk.set('neverred_v1:offline:7', '1');
  tab.asks = 0;
  back();
  await sleep(15);
  assert.equal(tab.asks, 0);
  disk.delete('neverred_v1:offline:7');
  await until(() => tab.shown() === 'a,z,y', 'cuando ha terminado');
  tab.sync.reset();
});

test('N-24: con algo a medias aquí no se toca nada', async () => {
  const tab = await openAnd('a');
  const quiet = async (label, asks = 0) => {
    tab.asks = 0;
    back();
    await sleep(70);
    assert.deepEqual([tab.asks, tab.shown()], [asks, 'a'], label);
  };
  otherDevice('a', 'z');
  openDialog = {};
  await quiet('con un diálogo abierto');
  openDialog = null;
  document.activeElement = { dataset: { budget: 'a' } };
  await quiet('escribiendo un límite');
  document.activeElement = undefined;
  document.visibilityState = 'hidden';
  tab.asks = 0;
  handlers.visibilitychange();
  await sleep(70);
  assert.deepEqual([tab.asks, tab.shown()], [0, 'a'], 'al irse');
  // Lo que se abre o se escribe mientras se espera la respuesta también cuenta.
  server.delay = 20;
  back();
  await sleep(5);
  openDialog = {};
  await sleep(70);
  assert.equal(tab.shown(), 'a', 'un diálogo abierto entretanto');
  openDialog = null;
  back();
  await sleep(5);
  tab.edit('b');
  await until(conflictVisible, 'la pregunta de siempre');
  assert.equal(tab.shown(), 'a,b', 'no se pierde lo que se acaba de escribir');
  tab.asks = 0;
  back();
  await sleep(70);
  assert.equal(tab.asks, 0, 'con la pregunta a la vista');
  tab.sync.reset();
});

test('N-24: si se ha borrado todo desde otro equipo se pregunta, y la sesión cerrada se dice', async () => {
  for (const max of [1e9, 60]) { // si el libro no cabe en el navegador, no queda anotado como pendiente
    const restore = limitDisk({ max });
    const tab = await openAnd('a');
    server.commit({});
    back();
    await until(conflictVisible, 'la pregunta');
    assert.deepEqual([tab.shown(), server.puts.length], ['a', 0]);
    assert.match(document.getElementById('conflictText').textContent, /no hay ninguna contabilidad tuya/);
    tab.asks = 0;
    back();
    await sleep(70);
    assert.deepEqual([tab.asks, tab.store.hasOfflinePending()], [0, max > 60], 'no se pregunta dos veces');
    tab.sync.reset();
    document.getElementById('conflictBar').hidden = true;
    restore();
  }
  const other = await openAnd('b');
  server.mode = '401';
  back();
  await until(() => other.loggedOut, 'el cierre');
  delete document.visibilityState;
});

test('U-39: con un diálogo abierto no se cambia el libro por debajo: se pregunta', async () => {
  const tab = await openOffline();
  otherDevice('a', 'z');
  openDialog = {};
  await reconnect();
  assert.deepEqual(names(tab.store.state), ['a']);
  assert.ok(conflictVisible());
  tab.sync.reset();
});

test('U-39: lo que quedó sin subir también vuelve solo si el servidor sigue igual', async () => {
  for (const changed of [false, true]) {
    let tab = await openOffline({ pending: true });
    tab.edit('b');
    tab.sync.reset();
    tab = reload(); // recargar otra vez sin conexión no olvida de qué versión partía
    tab.edit('c');
    if (changed) otherDevice('a', 'z');
    await reconnect();
    assert.equal(conflictVisible(), changed);
    assert.equal(names(tab.store.state).join(), 'a,sin subir,b,c');
    assert.equal(names(server.data).join(), changed ? 'a,z' : 'a,sin subir,b,c');
    tab.sync.reset();
  }
});

test('U-39: quién puede abrir su copia sin servidor', () => {
  const day = 86400000, realNow = Date.now;
  const open = user => { const s = createStore({ baseAccounts: [], newId: () => 'x' }); s.currentUser = user; return s; };
  const ana = { id: 7, name: 'Ana', email: 'ana@t.local', remember: true, token: 'no se guarda' };
  try {
    open(ana).rememberSession();
    assert.equal(open(null).offlineUser(), null, 'sin copia no hay nada que abrir');
    disk.set('neverred_v1:7', '{}');
    assert.deepEqual(open(null).offlineUser(), { id: 7, name: 'Ana', email: 'ana@t.local', remember: true });
    assert.doesNotMatch(disk.get('neverred_v1:last'), /token/);
    for (const [days, ok] of [[29, true], [31, false], [-31, false]]) { // y con el reloj cambiado
      Date.now = () => realNow() + days * day;
      assert.equal(!!open(null).offlineUser(), ok, `${days} días`);
    }
    Date.now = realNow;
    // Quien entra después sin «Recuérdame» no se anota, y la de antes ya no vale:
    // la cookie es una sola.
    open({ id: 8, name: 'Luis', email: 'luis@t.local', remember: false }).rememberSession();
    assert.equal(open(null).offlineUser(), null);
    open(ana).rememberSession();
    open(null).dropSyncedCopies(); // la sesión ha caducado
    assert.equal(open(null).offlineUser(), null);
    for (const broken of ['{', 'null', '5', '{"id":7}']) {
      disk.set('neverred_v1:last', broken);
      assert.equal(open(null).offlineUser(), null, broken);
    }
  } finally { Date.now = realNow; }
});

test('un rechazo nombra al culpable, avisa una vez y no da nada por guardado', async () => {
  const tab = makeTab(server);
  server.mode = '400';
  tab.store.state.recurring = [{ id: 'r', desc: 'Alquiler', day: 1, lines: [] }];
  tab.edit('a');
  await until(() => tab.alerts.length === 1, 'aviso');
  assert.match(tab.alerts[0], /plantilla mensual «Alquiler»/);
  tab.edit('b');
  await sleep(40);
  assert.equal(tab.alerts.length, 1);
  assert.equal(await tab.sync.flush(), false);
  assert.ok(tab.store.hasOfflinePending());
  assert.notEqual(badge(), '✓ sincronizado');
});

test('S-46: superar la cuota lo explica y conserva los cambios en el navegador', async () => {
  const tab = makeTab(server);
  server.mode = '413';
  tab.edit('a');
  await until(() => tab.alerts.length === 1, 'aviso');
  assert.match(tab.alerts[0], /máximo de este servidor es 5120 KB/);
  assert.match(tab.alerts[0], /siguen guardados en este navegador/);
  assert.equal(await tab.sync.flush(), false);
  assert.ok(tab.store.hasOfflinePending());
  assert.notEqual(badge(), '✓ sincronizado');
});

test('D-33: flush() termina de guardar lo recién escrito', async () => {
  const tab = makeTab(server, { slow: { debounce: 60000 } });
  tab.edit('a');
  assert.equal(await tab.sync.flush(), true);
  assert.deepEqual(names(server.data), ['a']);
});

test('D-33: flush() no espera para siempre a un servidor colgado', async () => {
  server.delay = 300;
  const tab = makeTab(server);
  tab.edit('a');
  assert.equal(await tab.sync.flush({ timeout: 20 }), false);
  tab.sync.reset();
});

test('sesión caducada: se conserva la copia y la sesión siguiente no hereda nada', async () => {
  const tab = makeTab(server);
  server.mode = '401';
  tab.edit('a');
  await until(() => tab.loggedOut, 'cierre de sesión');
  assert.equal(disk.get('neverred_v1:offline:7'), '1');
  assert.equal(tab.store.persist(), false);
  assert.ok(![...disk.keys()].some(k => k.endsWith(':local')), 'S-18: copia sin dueño');
});

test('S-61: sin «Recuérdame», la copia dura lo que tardan en subirse los cambios', async () => {
  for (const remember of [false, true]) {
    disk.clear();
    server = makeServer();
    const tab = makeTab(server);
    const { store, sync } = tab;
    store.currentUser = { id: 7, name: 'Prueba', remember };
    const copy = () => names(store.cachedState() || {});
    store.persist({ synced: true }); // lo que acaba de llegar del servidor
    assert.equal(!!store.cachedState(), remember);
    server.mode = 'down';
    tab.edit('a');
    await until(() => /reintentando/.test(badge()), 'corte de red');
    assert.deepEqual(copy(), ['a'], 'lo que no está en el servidor no se puede perder');
    assert.ok(store.canResume('v0', null), 'al recargar se sube solo');
    server.mode = 'ok'; server.delay = 30;
    handlers.online();
    await until(() => server.active === 1, 'envío');
    tab.edit('b'); // con el anterior en camino
    await until(() => server.version === 1, 'primer guardado');
    assert.deepEqual(copy(), ['a', 'b'], 'falta por subir la segunda edición');
    await until(() => !sync.hasUnsaved(), 'todo guardado');
    assert.deepEqual(copy(), remember ? ['a', 'b'] : []);
    assert.ok(!store.hasOfflinePending());
    sync.reset();
  }
});

test('S-18: la copia sin dueño de la 2.9.1 se elimina al arrancar', () => {
  disk.set('neverred_v1:local', '{"entries":[1]}');
  makeTab(server);
  assert.ok(!disk.has('neverred_v1:local'));
});

test('una respuesta de la sesión anterior no toca la actual', async () => {
  server.delay = 40;
  const tab = makeTab(server);
  tab.edit('a');
  await until(() => server.active === 1, 'envío');
  tab.sync.reset();
  tab.store.currentUser = { id: 8, name: 'Otra' };
  tab.store.markOfflinePending();
  await sleep(80);
  assert.equal(disk.get('neverred_v1:offline:8'), '1');
  assert.equal(tab.sync.etag, null);
});

test('una pestaña no borra la marca de pendiente de otra', async () => {
  const a = makeTab(server);
  const b = makeTab(server, { slow: { debounce: 60000 } });
  a.edit('a');
  await until(() => server.puts.length === 1, 'envío de la primera');
  b.edit('b');
  await sleep(40);
  assert.ok(b.store.hasOfflinePending());
  b.sync.reset();
});

test('D-34: al cerrar se envía lo pendiente y queda anotado para reconocerlo', async () => {
  const tab = makeTab(server, { slow: { debounce: 60000 } });
  tab.edit('a');
  handlers.pagehide();
  await sleep(5);
  assert.equal(server.puts.length, 1);
  assert.ok(server.puts[0].keepalive);
  assert.deepEqual(tab.store.pendingDetail().sent, [fingerprint(payloadOf(tab.store.state))]);
  tab.sync.reset();
});

test('D-34: Safari cierra la pestaña sin «pagehide», y lo pendiente sale justo antes', async () => {
  const leave = () => handlers.beforeunload({ preventDefault() { assert.fail('pregunta sin motivo'); } });
  const tab = makeTab(server, { slow: { debounce: 30 } });
  leave();
  assert.equal(server.puts.length, 0, 'no había nada pendiente');
  tab.edit('a');
  leave();
  assert.equal(server.puts.length, 1);
  assert.ok(server.puts[0].keepalive);
  // Era una descarga y la página sigue: al guardar reconoce lo que ya envió.
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  assert.deepEqual(names(server.data), ['a']);
  assert.ok(document.getElementById('conflictBar').hidden, 'conflicto consigo misma');
  // Con otro envío en marcha no se cruza con él.
  server.delay = 40;
  tab.edit('b');
  await until(() => server.active === 1, 'envío');
  const { length } = server.puts;
  tab.edit('c');
  leave();
  assert.equal(server.puts.length, length);
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  assert.deepEqual(names(server.data), names(tab.store.state));
  assert.ok(document.getElementById('conflictBar').hidden, 'conflicto consigo misma');
});

test('D-38: replace() no toca el estado si el servidor rechaza el documento', async () => {
  const tab = makeTab(server);
  tab.edit('a');
  await until(() => !tab.sync.hasUnsaved(), 'sincronización');
  const before = JSON.stringify(tab.store.state);
  server.mode = '400';
  const res = await tab.sync.replace({ accounts: [], entries: [] });
  assert.equal(res.kind, 'rejected');
  assert.equal(JSON.stringify(tab.store.state), before);
  assert.ok(!tab.store.hasOfflinePending());
  assert.deepEqual(names(server.data), ['a']);
});

test('editar mientras se importa pide una decisión en vez de perder la edición', async () => {
  const tab = makeTab(server);
  server.delay = 40;
  const pending = tab.sync.replace({ accounts: [{ name: 'importada' }], entries: [] });
  await until(() => server.active === 1, 'importación en curso');
  tab.edit('a');
  assert.equal((await pending).kind, 'conflict');
  assert.ok(conflictVisible());
  assert.deepEqual(names(tab.store.state), ['a']);
});

test('D-50: recargar tras un conflicto aplica la divisa del servidor', async () => {
  for (const [theirs, expected] of [['USD', 'USD'], [undefined, 'EUR']]) {
    const server = makeServer();
    const tab = makeTab(server);
    tab.sync.etag = server.etag;
    tab.sync.conflict = { server: { accounts: [{ name: 'Caja' }], entries: [], seq: 1, currency: theirs }, etag: server.etag };
    await elements.get('btnConflictReload').handlers.click();
    assert.equal(tab.store.state.user.currency, expected);
  }
});

/** Almacén del navegador que se llena: `limit` es lo máximo por clave. */
function limitDisk(limit) {
  const original = localStorage.setItem;
  localStorage.setItem = (k, v) => {
    if (String(v).length > limit.max) throw Object.assign(new Error('lleno'), { name: 'QuotaExceededError' });
    original(k, v);
  };
  return () => { localStorage.setItem = original; };
}

test('D-66: si el libro deja de caber, no queda una copia atrasada que subir', async () => {
  await sleep(60); disk.clear(); // los envíos de la prueba anterior usan el mismo almacén
  const limit = { max: 1e9 };
  const restore = limitDisk(limit);
  try {
    const tab = makeTab(server);
    tab.edit('a');
    await until(() => !tab.sync.hasUnsaved(), 'sincronización');
    assert.ok(tab.store.cachedState(), 'mientras cabe hay copia');
    // Crece desde otro equipo y esta página lo recarga sin que quepa.
    limit.max = 400;
    tab.store.state.accounts = Array.from({ length: 20 }, (_, i) => ({ id: 'x' + i, name: 'x' + i, type: 'Activo', code: '1' }));
    server.commit(payloadOf(tab.store.state)); tab.sync.etag = server.etag;
    assert.equal(tab.store.persist(), false);
    assert.equal(tab.store.cachedState(), null, 'queda la copia antigua');
    // Edición y recarga antes de que el servidor confirme.
    server.mode = 'down';
    tab.edit('nueva');
    assert.ok(!tab.store.hasOfflinePending(), 'marca sin copia que la respalde');
    assert.ok(tab.sync.hasUnsaved(), 'el cambio sigue pendiente');
    await until(() => /reintentando/.test(badge()), 'reintento');
    assert.match(document.getElementById('syncBadge').title, /no caben en este navegador/);
    tab.edit('otra');
    assert.equal(tab.alerts.filter(a => /no cabe/.test(a)).length, 1, 'se avisa una sola vez');
    let stopped = false;
    handlers.beforeunload({ preventDefault() { stopped = true; } });
    assert.ok(stopped, 'cerrar perdería el cambio y no se pregunta');
    tab.sync.reset();
  } finally { restore(); }
});

test('U-83: al cambiar de idioma con cambios sin guardar, el indicador y los avisos dicen lo mismo en el nuevo', async () => {
  const { createLanguage } = await import('../../js/ui/language.mjs');
  const { useTable } = await import('../../js/i18n/i18n.mjs');
  const en = JSON.parse(readFileSync(new URL('../../js/i18n/en.json', import.meta.url), 'utf8'));
  const tab = makeTab(server);
  globalThis.fetch = async (url, opts) => (String(url).endsWith('/en.json') ? { ok: true, json: async () => en } : server.fetch(url, opts));
  document.querySelectorAll = () => [];
  const painted = [];
  const ctx = {
    currentUser: tab.store.currentUser, api: p => p, authHeaders: () => ({}), sync: tab.sync, auth: { paintAccount: u => painted.push(u.name) },
    nav: { renderView: name => painted.push(name) }, renderAll: () => painted.push('la vista abierta'),
  };
  const said = id => document.getElementById(id).textContent;
  const change = code => createLanguage(ctx, { applyLanguage() {} }).change(code);
  try {
    server.mode = 'down';
    tab.edit('a');
    await until(() => /reintentando/.test(badge()), 'reintento');
    await change('en');
    assert.deepEqual(painted, ['Prueba', 'inicio', 'la vista abierta']);
    assert.equal(badge(), en['⚠︎ sin guardar · reintentando']);
    assert.equal(document.getElementById('syncBadge').title, en['El servidor no responde: los cambios están en este navegador y se reintenta solo']);
    assert.equal(document.getElementById('offlineBar').hidden, true, 'no trabaja sin conexión');
    assert.ok(!conflictVisible());
    // Sin conexión y, al volver, con otra versión en el servidor.
    tab.sync.startOffline(); tab.sync.showOfflineBar(); tab.sync.setSync('offline');
    await change('es');
    assert.match(said('offlineText'), /^⚠︎ Sin conexión con el servidor/);
    await change('en');
    assert.equal(said('offlineText'), en['⚠︎ Sin conexión con el servidor: los cambios se guardan solo en este navegador.']);
    server.mode = 'ok';
    server.commit({ accounts: [{ id: 'b', name: 'b', type: 'Activo', code: '1' }], entries: [], seq: 1 });
    await tab.sync.maybeReconnect();
    assert.ok(conflictVisible());
    await change('es');
    assert.match(said('conflictText'), /^Hay conexión, pero tu copia local se hizo sin conexión\. Elige qué copia conservar\. Cambian las cuentas/);
    assert.equal(badge(), '⚠︎ revisa sincronización');
  } finally { useTable('es', null); tab.sync.reset(); }
});

test('D-66: solo se sube sin preguntar la copia que se anotó', async () => {
  const tab = makeTab(server, { slow: { debounce: 60000 } });
  tab.edit('a');
  assert.ok(tab.store.canResume('v0', 'x'), 'la copia anotada y su versión');
  assert.ok(!tab.store.canResume('v9', 'x'), 'el servidor ha cambiado');
  const key = 'neverred_v1:7';
  disk.set(key, JSON.stringify({ accounts: [], entries: [] }));
  assert.ok(!tab.store.canResume('v0', 'x'), 'otra copia con la misma marca');
  // Marca de la 2.9.2: no dice a qué copia se refiere, así que se pregunta.
  disk.set('neverred_v1:pending:7', JSON.stringify({ owner: 'o', base: 'v0', sent: [] }));
  assert.ok(!tab.store.canResume('v0', 'x'));
  tab.sync.reset();
});

test('D-81: editar con un conflicto a la vista y recargar no pisa lo del servidor', async () => {
  const tab = makeTab(server, { slow: { debounce: 5 } });
  // Como al entrar: se conoce la versión actual, pero la copia local es anterior.
  server.commit({ accounts: [{ id: 'z', name: 'de otro equipo' }] });
  tab.sync.etag = server.etag;
  tab.sync.conflict = { server: server.data, etag: server.etag };
  tab.edit('mío');
  await sleep(30);
  assert.ok(tab.store.hasOfflinePending(), 'la edición queda anotada');
  assert.ok(!tab.store.canResume(server.etag, fingerprint(server.data)), 'al recargar se subiría sin preguntar');
  assert.deepEqual(names(server.data), ['de otro equipo']);
  // Al decidir, vuelve a guardarse con normalidad.
  await document.getElementById('btnConflictKeep').handlers.click();
  await until(() => !tab.sync.hasUnsaved(), 'decisión');
  assert.deepEqual(names(server.data), ['mío']);
  tab.sync.reset();
});

test('2.13.0: cada guardado registra su tramo o la clase de su fallo, nunca el mensaje', async () => {
  const server = makeServer();
  globalThis.fetch = server.fetch;
  const tab = makeTab(server);
  tab.edit('uno');
  await until(() => tab.tracked.includes('guardado_rapido'), 'tramo del guardado');
  for (const [mode, event] of [['500', 'guardado_error_servidor'], ['down', 'guardado_error_red'],
    ['400', 'guardado_rechazado']]) {
    server.mode = mode;
    tab.tracked.length = 0;
    tab.edit(mode);
    await until(() => tab.tracked.includes(event), event);
    assert.ok(tab.tracked.every(e => /^guardado_|^conflicto_409$/.test(e)), tab.tracked.join());
  }
  server.mode = 'ok';
  tab.sync.reset();
});
