// Pantalla de acceso: registro con confirmación del correo (S-44, S-45, S-51), demo
// temporal (S-48) y sesión, también sin conexión (U-39, U-48, D-131 y D-132).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { installDom, makeCtx, submit as send } from './fake-dom.mjs';

const { createAuth } = await import('../../js/auth.mjs');
const { createStore } = await import('../../js/core/store.mjs');
const { createLanguage } = await import('../../js/ui/language.mjs');
const { isDemoUser, KNOWN_KEY, LAST_KEY } = await import('../../js/core/constants.mjs');
const read = name => readFileSync(new URL('../../' + name, import.meta.url), 'utf8');

const disk = new Map();
globalThis.localStorage = {
  getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k),
  key: i => [...disk.keys()][i] ?? null, get length() { return disk.size; },
};
globalThis.sessionStorage = globalThis.localStorage;
globalThis.navigator ??= {}; // Node 20 no lo define
globalThis.history = { replaceState() {} };
// Los manejadores de envío no devuelven su promesa: se espera a que acabe.
const settle = () => new Promise(r => setTimeout(r, 10));

function setup(location = { search: '', hash: '', pathname: '/' }) {
  globalThis.location = location;
  const { $ } = installDom();
  const ctx = makeCtx();
  ctx.dialogs = { registerModal() {}, openWhenFree() {}, authOverlay: $('authOverlay') };
  ctx.language = { onEnter() {} };
  ctx.store = createStore({ baseAccounts: [], newId: ctx.uid });
  const auth = createAuth(ctx);
  return { $, ctx, auth };
}

/** Servidor de mentira: `health` y lo que responda `api` a cada ruta. */
function server(health, api = {}) {
  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    const path = String(url);
    const body = opts.body ? JSON.parse(opts.body) : undefined;
    calls.push([path, body]);
    if (path === '/api/health') return { ok: true, status: 200, json: async () => ({ version: '2.16.0', build: 'x', ...health }) };
    const [status, data] = await (api[path] && api[path](body)) || [401, {}];
    return { ok: status < 400, status, json: async () => data };
  };
  return { calls, to: path => calls.filter(c => c[0] === path).map(c => c[1]) };
}
const PUBLIC = { verify_email: true, terms: 1 };
const submit = async ($, form) => { send($, form); await settle(); };
/** Lo que se puede rellenar: un campo oculto pero obligatorio impediría enviar. */
const asked = $ => ['regName', 'regPassword', 'regTerms'].filter(id => {
  assert.equal($(id).disabled, $(id + 'Row').hidden, `${id}: oculto y activo, o al revés`);
  return !$(id + 'Row').hidden;
});

test('S-44, S-51: el registro con confirmación solo pide el correo y no entra', async () => {
  const { $, ctx, auth } = setup();
  const before = ctx.currentUser;
  auth.bind();
  const net = server(PUBLIC, { '/api/register': () => [202, { pending: true }] });
  await auth.boot();
  assert.deepEqual(asked($), [], 'pide datos que pondría quien no tiene el buzón');
  assert.equal($('btnRegister').textContent, 'Enviar enlace');
  assert.match($('regHint').textContent, /enlace/);
  assert.equal($('regHint').hidden, false);
  $('regEmail').value = ' ana@t.local ';
  $('regPassword').value = 'autorrellenada'; // un gestor de contraseñas puede rellenar lo oculto
  await submit($, 'formRegister');
  assert.deepEqual(net.to('/api/register'), [{ email: 'ana@t.local', lang: 'es' }]);
  assert.match($('authBackendNote').textContent, /Te hemos enviado un correo a ana@t\.local\. .*mira en spam/);
  assert.equal(ctx.currentUser, before, 'abrió sesión sin confirmar');
  assert.equal($('regError').textContent, '');
});

test('S-44: una cuenta sin confirmar ve el motivo al entrar', async () => {
  const { $, auth } = setup();
  auth.bind();
  globalThis.fetch = async () => ({ ok: false, status: 403, json: async () => ({
    error: 'Confirma tu correo para entrar: te hemos enviado el enlace otra vez.', code: 'unverified' }) });
  $('loginEmail').value = 'ana@t.local';
  $('loginPassword').value = 'secreta123';
  await submit($, 'formLogin');
  assert.match($('loginError').textContent, /Confirma tu correo/);
});

/** Abre la app con el enlace del correo. */
async function openLink(api) {
  let cleaned = 0;
  globalThis.history = { replaceState() { cleaned++; } };
  const all = setup({ search: '', hash: '#verify=tok123', pathname: '/' });
  let focused = '';
  for (const id of ['regName', 'regEmail', 'loginEmail']) all.$(id).focus = () => { focused = id; };
  all.auth.bind();
  const net = server(PUBLIC, api);
  await all.auth.boot();
  assert.ok(cleaned >= 1, 'el token se quedó en la URL');
  globalThis.history = { replaceState() {} };
  return { ...all, net, focused: () => focused };
}

test('S-51: el enlace pide nombre, contraseña y condiciones, con el correo fijo', async () => {
  const { $, ctx, net, focused } = await openLink({
    '/api/verify': body => ('password' in body
      ? [200, { token: 'x', user: { id: 9, name: 'Ana', email: 'ana@t.local' } }]
      : [200, { pending: true, email: 'ana@t.local' }]),
    '/api/data': () => new Promise(() => {}), // la carga del libro no se prueba aquí
  });
  assert.deepEqual(net.to('/api/verify'), [{ token: 'tok123' }], 'abrir el enlace no crea nada');
  assert.equal($('panelRegister').hidden, false);
  assert.equal($('knownBox').hidden, true, 'la demo y otras cuentas distraen');
  assert.deepEqual(asked($), ['regName', 'regPassword', 'regTerms']);
  assert.deepEqual([$('regEmail').value, $('regEmail').readOnly], ['ana@t.local', true]);
  assert.equal($('btnRegister').textContent, 'Crear cuenta y entrar');
  assert.equal(focused(), 'regName');

  $('regName').value = 'Ana';
  $('regPassword').value = 'secreta123';
  await submit($, 'formRegister');
  assert.equal(net.to('/api/verify').length, 1, 'se creó sin aceptar las condiciones');
  assert.match($('regError').textContent, /acepta las condiciones/);

  let started = null;
  ctx.views = {
    journal: { clearFilters() { started = ctx.currentUser; }, jumpToMonth() {} },
    reports: { reset() {} }, ledger: { reset() {} },
  };
  $('regTerms').checked = true;
  await submit($, 'formRegister');
  assert.deepEqual(net.to('/api/verify')[1],
    { token: 'tok123', lang: 'es', name: 'Ana', password: 'secreta123', terms: 1 });
  assert.equal(started?.email, 'ana@t.local', 'no entró al terminar');
  // Al salir, en esta misma página, el registro empieza de nuevo y vacío.
  assert.deepEqual(asked($), []);
  assert.deepEqual([$('regEmail').readOnly, $('regPassword').value], [false, '']);
});

test('S-44: un enlace que no vale lo dice y deja pedir otro', async () => {
  const { $, focused } = await openLink({
    '/api/verify': () => [400, { error: 'Enlace inválido o caducado.', code: 'link' }],
  });
  assert.match($('authBackendNote').textContent, /Enlace inválido o caducado/);
  assert.equal($('panelRegister').hidden, false);
  assert.deepEqual(asked($), []);
  assert.equal(focused(), 'regEmail');
});

test('S-51: si el enlace caduca al rellenar los datos, se pide otro para el mismo correo', async () => {
  const { $ } = await openLink({
    '/api/verify': body => ('password' in body
      ? [400, { error: 'Enlace inválido o caducado.', code: 'link' }]
      : [200, { pending: true, email: 'ana@t.local' }]),
  });
  $('regPassword').value = 'secreta123';
  $('regTerms').checked = true;
  await submit($, 'formRegister');
  assert.match($('regError').textContent, /Enlace inválido o caducado/);
  assert.deepEqual(asked($), []);
  assert.deepEqual([$('regEmail').value, $('regEmail').readOnly], ['ana@t.local', false]);
  assert.equal($('btnRegister').textContent, 'Enviar enlace');
});

test('S-51: cambiar de idioma recarga la página sin perder el enlace abierto', async () => {
  const reloadedWith = async (ctx, auth) => {
    let url = '/';
    let seen = null;
    globalThis.history = { replaceState(state, title, to) { url = to; } };
    globalThis.location.reload = () => { seen = url; };
    Object.assign(ctx, { auth, currentUser: null, sync: { hasUnsaved: () => false } });
    await createLanguage(ctx, { applyLanguage() {} }).change('en');
    globalThis.history = { replaceState() {} };
    return seen;
  };
  const open = await openLink({ '/api/verify': () => [200, { pending: true, email: 'ana@t.local' }] });
  assert.equal(await reloadedWith(open.ctx, open.auth), '#verify=tok123');
  const plain = setup();
  assert.equal(await reloadedWith(plain.ctx, plain.auth), '/', 'sin enlace, la URL no se toca');
});

test('S-51: sin confirmación (escritorio y servidores propios) el registro no cambia', async () => {
  const { $, auth } = setup();
  auth.bind();
  const net = server({}, { '/api/register': () => [400, { error: 'La contraseña debe tener entre 8 y 256 caracteres.' }] });
  await auth.boot();
  assert.deepEqual(asked($), ['regName', 'regPassword']);
  assert.deepEqual([$('regHint').hidden, $('regHint').textContent], [true, ''], 'describe el correo aunque no se vea');
  assert.equal($('btnRegister').textContent, 'Crear cuenta y entrar');
  $('regName').value = 'Ana';
  $('regEmail').value = 'ana@t.local';
  $('regPassword').value = 'corta';
  await submit($, 'formRegister');
  assert.deepEqual(net.to('/api/register'), [{ email: 'ana@t.local', name: 'Ana', password: 'corta' }]);
  assert.deepEqual([$('regPassword').value, asked($).length], ['corta', 2], 'un error no borra lo escrito');
});

test('S-48: la demo se reconoce por su marca y no se recuerda en el navegador', () => {
  assert.equal(isDemoUser({ email: 'demo-ab12@demo.neverred.invalid' }), true);
  assert.equal(isDemoUser({ email: 'x@y.es', demo: true }), true);
  assert.equal(isDemoUser({ email: 'demo@neverred.local' }), true, 'la compartida de antes');
  assert.equal(isDemoUser({ email: 'ana@t.local' }), false);
  assert.equal(isDemoUser(null), false);
  disk.clear();
  const { $, auth } = setup();
  auth.rememberKnown({ id: 1, name: 'Demo', email: 'demo-ab12@demo.neverred.invalid', demo: true });
  auth.rememberKnown({ id: 2, name: 'Ana', email: 'ana@t.local' });
  const known = JSON.parse(disk.get(KNOWN_KEY));
  assert.deepEqual(known.map(u => u.email), ['ana@t.local']);
  // Una demo recordada por una versión anterior tampoco aparece.
  disk.set(KNOWN_KEY, JSON.stringify([...known, { id: 3, name: 'Demo', email: 'demo@neverred.local' }]));
  auth.renderKnown();
  assert.doesNotMatch($('knownList').innerHTML, /data-known="demo@neverred\.local"/);
  assert.match($('knownList').innerHTML, /data-demo="1"/);
  assert.match($('knownList').innerHTML, /solo para ti/);
  assert.doesNotMatch($('knownList').innerHTML, /datos públicos/);
});

// Condiciones de uso y privacidad (S-49): solo en el servicio público.
test('S-49: un servidor con condiciones y sin confirmación las pide al registrarse', async () => {
  const { $, auth } = setup();
  auth.bind();
  const net = server({ terms: 1 });
  await auth.boot();
  assert.deepEqual(asked($), ['regName', 'regPassword', 'regTerms']);
  assert.equal($('regTerms').required, true);
  $('regEmail').value = 'ana@t.local';
  $('regPassword').value = 'secreta123';
  $('regTerms').checked = false;
  await submit($, 'formRegister');
  assert.equal(net.to('/api/register').length, 0, 'se registró sin aceptar');
  assert.match($('regError').textContent, /acepta las condiciones/);
  $('regTerms').checked = true;
  await submit($, 'formRegister');
  assert.equal(net.to('/api/register')[0].terms, 1);
});

test('D-111: al abrir con sesión, cada dato se pide una vez y sin hacer cola', async () => {
  const { $, ctx, auth } = setup();
  const seen = [], waiting = [], banner = [];
  Object.assign(ctx, {
    build: 'x', views: { tools: { resetMarket() {}, resetSimulators() {} } },
    backup: { refreshBackupBanner: known => { banner.push(known); } }, language: { onEnter() {} },
    store: { hasOfflinePending: () => false, cachedState: () => null, persist() {}, rememberSession() {} },
    sync: { refreshBadge() {}, hasUnsaved: () => false, pendingConflict: null },
    telemetry: { loadConsent: () => new Promise(() => {}), asked: true },
  });
  const answers = {
    '/api/health': { version: '2.17.0', build: 'x', terms: 0 },
    '/api/me': { user: { id: 7, name: 'Ana', email: 'ana@t.local' }, last_export: 1234 },
    '/api/data': { data: { accounts: [{ id: 'a', code: '570', name: 'Caja', type: 'Activo' }], entries: [], seq: 1 }, etag: '"v1"' },
  };
  globalThis.fetch = url => new Promise(done => {
    seen.push(url);
    waiting.push(() => done({ ok: true, status: 200, headers: { get: () => null }, json: async () => answers[url] }));
  });
  ctx.currentUser = null;
  const booted = auth.boot();
  // Cada viaje: se responde a la vez a todo lo que se ha pedido hasta entonces.
  const trips = [];
  for (let i = 0; i < 6; i++) {
    const batch = waiting.splice(0);
    if (batch.length) trips.push(seen.splice(0));
    batch.forEach(answer => answer());
    await settle();
  }
  await booted;
  assert.deepEqual(trips, [['/api/health', '/api/me'], ['/api/data']]);
  assert.deepEqual(banner, [1234], 'la fecha de la última copia ya se sabe');
  assert.equal(ctx.sync.etag, '"v1"');
  assert.equal($('authOverlay').hidden, true);
});

test('D-111: sin servidor se ofrece reintentar, y un 401 no es estar sin servidor', async () => {
  for (const [me, retry, note] of [[null, true, /Sin conexión con el servidor/], [{ ok: false, status: 401 }, false, /Inicia sesión/]]) {
    const { $, auth } = setup();
    globalThis.fetch = async url => {
      if (me && url === '/api/me') return me;
      throw new Error('sin red'); // con el 401, solo falla /api/health
    };
    await auth.boot();
    assert.equal($('btnRetryBackend').hidden, !retry);
    assert.match($('authBackendNote').textContent, note);
    assert.equal($('authOverlay').hidden, false);
  }
});

test('D-117: con una versión nueva se entra con la copia guardada; sin service worker se recarga, una vez', async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  const wait = ms => new Promise(r => setTimeout(r, ms, 'espera'));
  try {
    for (const controller of [{}, null]) {
      let reloads = 0;
      const { ctx, auth } = setup({ search: '', hash: '', pathname: '/', reload() { reloads++; } });
      ctx.build = 'vieja';
      sessionStorage.removeItem('nr_fresh');
      const done = [];
      const reg = {
        update: async () => { done.push('buscar'); },
        // Con el service worker al mando, el navegador espera a que acabe la instalación.
        unregister: () => { done.push('quitar'); return controller ? new Promise(() => {}) : Promise.resolve(true); },
      };
      Object.defineProperty(globalThis, 'navigator', {
        configurable: true, value: { serviceWorker: { controller, getRegistration: async () => reg, getRegistrations: async () => [reg] } },
      });
      globalThis.window ??= globalThis;
      const first = await Promise.race([auth.ensureFreshShell({ build: 'nueva' }), wait(50)]);
      if (controller) {
        assert.notEqual(first, 'espera', 'no deja entrar hasta que se instala la versión nueva');
        assert.deepEqual([done, reloads], [['buscar'], 0]);
      } else {
        assert.deepEqual([first, done, reloads], ['espera', ['buscar', 'quitar'], 1]);
        assert.notEqual(await Promise.race([auth.ensureFreshShell({ build: 'nueva' }), wait(50)]), 'espera');
        assert.equal(reloads, 1, 'recarga sin fin');
      }
      await auth.ensureFreshShell({ build: 'vieja' });
      assert.equal(sessionStorage.getItem('nr_fresh'), null);
    }
  } finally {
    Object.defineProperty(globalThis, 'navigator', original);
  }
});

test('S-61: sin «Recuérdame» no quedan el nombre ni el correo en el navegador', async () => {
  disk.clear();
  const { ctx, auth } = setup();
  const known = () => JSON.parse(disk.get(KNOWN_KEY) || '[]').map(u => u.email);
  const enter = remember => { ctx.currentUser = { id: 7, name: 'Ana', email: 'ana@t.local', remember }; auth.rememberKnown(ctx.currentUser); };
  enter(false);
  assert.deepEqual(known(), []);
  enter(true);
  assert.deepEqual(known(), ['ana@t.local']);
  enter(undefined); // un servidor anterior a la 2.17 no lo dice
  assert.deepEqual(known(), ['ana@t.local']);
  enter(false); // desmarcarla también olvida lo que ya se recordaba
  assert.deepEqual(known(), []);
});

test('U-80: ni la cuenta eliminada ni la olvidada siguen en la pantalla de acceso', async () => {
  const people = [{ id: 7, name: 'Ana', email: 'ana@t.local' }, { id: 8, name: 'Eva', email: 'eva@t.local' }];
  const quick = JSON.stringify({ expense: ['a', 'b'] });
  const page = () => {
    disk.clear();
    disk.set(KNOWN_KEY, JSON.stringify(people));
    for (const u of people) disk.set('neverred_v1:quick:' + u.id, quick);
    const { $, ctx, auth } = setup();
    const quiet = new Proxy({}, { get: () => () => {} });
    Object.assign(ctx, { dialogs: { ...ctx.dialogs, closeAll() {} }, sync: quiet, telemetry: quiet, history: quiet, csv: quiet,
      views: new Proxy({}, { get: () => quiet }) });
    ctx.store.currentUser = ctx.currentUser = { ...people[0], remember: true };
    auth.bind();
    return { $, ctx, left: () => [JSON.parse(disk.get(KNOWN_KEY)).map(u => u.name).join(), [...disk.keys()].filter(k => k.includes(':quick:')).join()] };
  };
  // Eliminada: no queda ni su nombre ni las cuentas que usaba.
  const gone = page();
  server({}, { '/api/account': () => [200, { ok: true }] });
  await gone.$('btnDeleteAccount').handlers.click();
  assert.match(gone.ctx.alerts.at(-1).message, /ha sido eliminada/);
  assert.deepEqual(gone.left(), ['Eva', 'neverred_v1:quick:8']);
  assert.doesNotMatch(gone.$('knownList').innerHTML, /Ana/);
  // Si el servidor no la elimina, todo sigue igual.
  const kept = page();
  server({}, { '/api/account': () => [403, { error: 'La contraseña no es correcta.' }] });
  await kept.$('btnDeleteAccount').handlers.click();
  assert.deepEqual(kept.left(), ['Ana,Eva', 'neverred_v1:quick:7,neverred_v1:quick:8']);
  // Olvidada con su ✕, sin haber entrado nadie.
  const forgotten = page();
  forgotten.ctx.store.currentUser = null;
  forgotten.$('knownList').handlers.click({ target: { closest: sel => (sel === '[data-forget]' ? { dataset: { forget: 'eva@t.local' } } : null) } });
  assert.deepEqual(forgotten.left(), ['Ana', 'neverred_v1:quick:7']);
  disk.clear();
});

test('S-61: al caducar la sesión se borran las copias ya subidas, y solo esas', async () => {
  const copies = {
    'neverred_v1:7': '{"entries":[1]}', 'neverred_v1:nofit:7': '1',
    'neverred_v1:8': '{"entries":[2]}', 'neverred_v1:offline:8': '1', 'neverred_v1:pending:8': '{}',
    neverred_v1: '{"accounts":[],"entries":[3]}', neverred_lang: 'gl', 'neverred_v1x:9': 'de otra aplicación',
  };
  for (const [status, gone] of [[401, ['neverred_v1:7']], [503, []], [429, []]]) {
    disk.clear();
    for (const [k, v] of Object.entries(copies)) disk.set(k, v);
    const { auth } = setup();
    server({}, { '/api/me': () => [status, {}] });
    await auth.boot();
    assert.deepEqual(Object.keys(copies).filter(k => !disk.has(k)), gone, `estado ${status}`);
  }
  disk.clear();
});

test('S-49: condiciones pendientes se aceptan antes de entrar', async () => {
  const { $, ctx, auth } = setup();
  let entered = 0;
  Object.assign(ctx, {
    views: { tools: { resetMarket() { entered++; }, resetSimulators() {} } },
    backup: { refreshBackupBanner() {} },
    language: { onEnter() {} },
    sync: { refreshBadge() {}, hasUnsaved: () => false, pendingConflict: null },
    telemetry: { loadConsent: () => new Promise(() => {}), asked: true },
  });
  ctx.currentUser = { id: 7, name: 'Ana', email: 'ana@t.local', terms_required: 1 };
  auth.bind();
  $('authOverlay').hidden = true;
  auth.enterApp();
  assert.equal($('termsBox').hidden, false);
  assert.equal($('authOverlay').hidden, false, 'entró sin aceptar');
  assert.equal($('authForms').hidden, true);
  assert.equal(entered, 0);
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([String(url), JSON.parse(opts.body)]);
    return { ok: true, status: 200, json: async () => ({ user: { id: 7 } }) };
  };
  $('btnAcceptTerms').handlers.click();
  await settle();
  assert.deepEqual(calls, [['/api/terms', { version: 1 }]]);
  assert.equal($('termsBox').hidden, true);
  assert.equal(ctx.currentUser.terms_required, undefined);
  assert.equal(entered, 1, 'no entró tras aceptar');
  assert.equal($('authOverlay').hidden, true);
  // Sin conexión no se pueden aceptar: no bloquean el trabajo sin conexión.
  ctx.currentUser.terms_required = 1;
  ctx.sync.offline = true;
  auth.enterApp();
  assert.equal($('termsBox').hidden, true);
  assert.equal(entered, 2);
});

/** Entra con las condiciones pendientes, tras el código de la verificación en dos pasos. */
async function pendingTerms(account = {}) {
  const all = setup();
  const { $, ctx, auth } = all;
  const nothing = () => {};
  const view = new Proxy({}, { get: () => nothing });
  const entries = [{ id: 'e1' }];
  let entered = 0, exported = null, unsaved = false;
  Object.assign(ctx, {
    views: new Proxy({}, { get: () => view }), csv: { reset: nothing }, history: { reset: nothing }, admin: { reset: nothing },
    tour: { end: nothing, enter: nothing }, telemetry: { reset: nothing }, state: {},
    switchTab() { entered++; },
    backup: { exportJson() { exported = ctx.state.entries; }, copiesKeep: () => ' Y las copias.' },
    sync: { reset: nothing, setSync: nothing, flush: async () => !unsaved, syncToServer: async () => true },
  });
  ctx.dialogs.closeAll = nothing;
  ctx.showConfirm = async text => { all.asked = text; return true; };
  ctx.showAlert = async text => { all.said = text; };
  ctx.showPrompt = async (text, { code }) => (code ? { value: 'secreta123', code: '123456' } : 'secreta123');
  auth.bind();
  const net = server(PUBLIC, {
    '/api/login': () => [401, { ticket: 'permiso', code: 'second_factor' }],
    '/api/login/code': () => [200, { user: { id: 7, name: 'Ana', email: 'ana@t.local', second_factor: true, terms_required: 2 } }],
    '/api/data': () => [200, { etag: 'e', data: { accounts: [{ id: 'a' }], entries, seq: 2 } }],
    '/api/logout': () => [200, {}],
    '/api/account': body => account[body.code] || [200, { ok: true }],
  });
  await auth.boot();
  await submit($, 'formLogin');
  assert.equal($('codeForm').hidden, false);
  await submit($, 'codeForm');
  const parts = () => ['authForms', 'codeForm', 'termsBox'].filter(id => !$(id).hidden);
  return Object.assign(all, { net, parts, entries, entered: () => entered, exported: () => exported, leave: on => { unsaved = on; } });
}

test('U-89: tras el código solo se ven las condiciones, sin el formulario que ya no vale', async () => {
  const { parts, entered } = await pendingTerms();
  assert.deepEqual(parts(), ['termsBox']);
  assert.equal(entered(), 0);
});

test('U-84: sin aceptar las condiciones se pueden exportar los datos y eliminar la cuenta', async () => {
  const all = await pendingTerms();
  const { $, ctx, net, parts, entries, entered, exported } = all;
  $('btnTermsExport').handlers.click();
  assert.deepEqual(exported(), entries, 'no exporta el libro');
  assert.deepEqual(parts(), ['termsBox']);
  $('btnTermsDelete').handlers.click();
  await settle();
  assert.deepEqual(net.to('/api/account'), [{ current: 'secreta123', code: '123456' }], 'sin la contraseña y el código');
  assert.match(all.asked, / Y las copias\.$/, 'no dice dónde siguen los datos (N-23)');
  assert.deepEqual(parts(), ['authForms'], 'las condiciones de una cuenta que ya no existe');
  assert.deepEqual([ctx.currentUser, entered()], [null, 0]);
  assert.equal(net.to('/api/terms').length, 0, 'consta que las ha aceptado');
});

test('U-84: si no se elimina o no se sale, las condiciones siguen ahí', async () => {
  const all = await pendingTerms({ 123456: [409, { error: 'Tu cuenta es la única administradora.' }] });
  const { $, ctx, parts, entered } = all;
  $('btnTermsDelete').handlers.click();
  await settle();
  assert.match(all.said, /única administradora/);
  assert.deepEqual([parts(), ctx.currentUser.id], [['termsBox'], 7]);
  // «Salir» con cambios sin guardar pregunta; si se cancela, no puede quedar la tarjeta vacía.
  all.leave(true);
  ctx.showConfirm = async () => false;
  $('btnDeclineTerms').handlers.click();
  await settle();
  assert.deepEqual([parts(), ctx.currentUser.id], [['termsBox'], 7]);
  all.leave(false);
  $('btnDeclineTerms').handlers.click();
  await settle();
  assert.deepEqual([parts(), ctx.currentUser, entered()], [['authForms'], null, 0]);
});

test('S-67: ninguna contraseña se queda escrita al entrar ni al cerrar la sesión', async () => {
  const { $, ctx, auth } = setup();
  const nothing = () => {};
  const view = new Proxy({}, { get: () => nothing });
  Object.assign(ctx, { views: new Proxy({}, { get: () => view }), sync: { reset: nothing }, telemetry: { reset: nothing },
    history: { reset: nothing }, csv: { reset: nothing },
    store: { userKey: () => 'k', hasOfflinePending: () => false, clearOfflinePending: nothing, freshState: () => ({}), forgetSession: nothing } });
  ctx.dialogs.closeAll = nothing;
  server({});
  const fields = ['loginPassword', 'quickPassword', 'regPassword', 'resetNew'].map($);
  document.querySelectorAll = sel => (sel === 'input[type="password"]' ? fields : []);
  const typed = () => fields.map(f => f.value).join('');
  for (const step of [() => auth.startSession({ id: 1, name: 'Ana', email: 'ana@t.local' }), () => auth.endSession()]) {
    for (const f of fields) f.value = 'secreta123';
    step();
    assert.equal(typed(), '');
  }
  await settle();
});

// ---- La sesión: sin conexión, cierre pendiente y dos cuentas en un navegador ----
const ANA = { id: 7, name: 'Ana', email: 'ana@t.local', remember: true };
/** Lo que hace falta alrededor para poder entrar y salir. El usuario y el libro son los
 *  del almacén, como en `app.js`. */
function inside(ctx, extra = {}) {
  const nothing = () => {};
  for (const name of ['currentUser', 'state']) {
    Object.defineProperty(ctx, name, { get: () => ctx.store[name], set: v => { ctx.store[name] = v; } });
  }
  const view = new Proxy({}, { get: () => nothing });
  Object.assign(ctx, {
    build: 'x', currentUser: null, state: ctx.store.freshState('Ana'), views: new Proxy({}, { get: () => view }), history: { reset: nothing }, csv: { reset: nothing },
    backup: { refreshBackupBanner: nothing }, language: { onEnter: nothing },
    telemetry: { loadConsent: () => new Promise(nothing), asked: true, reset: nothing, consentModal: 'consentimiento' },
    sync: { refreshBadge: nothing, hasUnsaved: () => false, reset: nothing, flush: async () => true, setSync: nothing, showOfflineBar: nothing,
      startOffline() { this.offline = true; this.started = ctx.state.accounts.map(a => a.name).join(); } },
  }, extra);
  ctx.dialogs.closeAll = nothing;
  return ctx;
}
const noNetwork = async () => { throw new TypeError('sin red'); };
const BOOK = JSON.stringify({ accounts: [{ id: 'a', name: 'Caja', type: 'Activo', code: '570' }], entries: [], seq: 1, user: { currency: 'USD' } });

test('U-39: sin servidor se puede abrir la copia de quien tenía la sesión, y nada más', async () => {
  const start = async (...marks) => {
    disk.clear();
    for (const [k, v] of marks) disk.set(k, v);
    const all = setup();
    inside(all.ctx);
    globalThis.fetch = noNetwork;
    all.auth.bind();
    await all.auth.boot();
    return all;
  };
  const last = [LAST_KEY, JSON.stringify({ ...ANA, at: Date.now() })];
  const { $, ctx } = await start(last, ['neverred_v1:7', BOOK]);
  assert.deepEqual([$('btnWorkOffline').hidden, $('btnRetryBackend').hidden, $('authForms').hidden], [false, false, true]);
  assert.match($('authBackendNote').textContent, /Puedes trabajar con la copia .*se subirá cuando vuelva la conexión/);
  await $('btnWorkOffline').handlers.click();
  assert.deepEqual([ctx.currentUser.id, ctx.state.user, ctx.sync.started], [7, { name: 'Ana', currency: 'USD' }, 'Caja']);
  assert.deepEqual([ctx.confirms.length, $('authOverlay').hidden], [0, true], 'la pantalla ya lo había explicado');
  // Sin copia, sin sesión recordada o tras salir, solo queda reintentar.
  for (const marks of [[last], [['neverred_v1:7', BOOK]], []]) {
    const other = await start(...marks);
    assert.deepEqual([other.$('btnWorkOffline').hidden, other.$('btnRetryBackend').hidden], [true, false]);
    await other.$('btnWorkOffline').handlers.click();
    assert.equal(other.ctx.currentUser, null);
  }
  disk.clear();
});

test('U-39: la sesión se anota al entrar con el servidor y se olvida al salir', async () => {
  disk.clear();
  const { $, ctx, auth } = setup();
  inside(ctx, { currentUser: { ...ANA } });
  auth.bind();
  auth.enterApp();
  assert.match(disk.get(LAST_KEY), /"email":"ana@t\.local"/);
  disk.delete(LAST_KEY);
  ctx.sync.offline = true; // sin servidor no se ha confirmado nada: no se renueva
  auth.enterApp();
  assert.equal(disk.has(LAST_KEY), false);
  disk.set(LAST_KEY, '{}');
  server({}, { '/api/logout': () => [200, {}] });
  await $('btnLogout').handlers.click({ currentTarget: $('btnLogout') });
  assert.equal(disk.has(LAST_KEY), false);
});

test('U-83: el idioma de la cuenta se carga antes que el libro, y al salir todo sigue en él', async () => {
  disk.clear();
  const { $, ctx, auth } = setup();
  const steps = [];
  inside(ctx, { switchTab() { steps.push('vista'); }, language: { async onEnter(user) {
    steps.push('idioma de ' + user.name);
    await settle();
    steps.push('cargado');
  } } });
  auth.bind();
  server({ build: 'x' }, { '/api/me': () => [200, { user: { ...ANA }, last_export: 1 }],
    '/api/data': () => { steps.push('libro'); return [200, { data: JSON.parse(BOOK), etag: 'v1' }]; } });
  await auth.boot();
  assert.deepEqual(steps, ['idioma de Ana', 'cargado', 'libro', 'vista']);
  const { useTable } = await import('../../js/i18n/i18n.mjs');
  useTable('en', JSON.parse(read('js/i18n/en.json')));
  try {
    auth.endSession();
    assert.equal($('btnRegister').textContent, 'Create account and sign in');
  } finally { useTable('es', null); }
});

test('D-132: al salir sin conexión, la sesión del servidor se cierra en cuanto vuelve', async () => {
  disk.clear();
  const { $, ctx, auth } = setup();
  inside(ctx, { currentUser: { ...ANA } });
  auth.bind();
  globalThis.fetch = noNetwork;
  await $('btnLogout').handlers.click({ currentTarget: $('btnLogout') });
  assert.equal(ctx.currentUser, null);
  assert.equal(ctx.store.leaving, true);
  const paths = net => net.calls.map(c => c[0]).filter(path => path !== '/api/health');
  // Si aún no se puede cerrar, no se pregunta quién es: entraría sin contraseña.
  let net = server({ build: 'x' }, { '/api/logout': () => [503, {}], '/api/me': () => [200, { user: ANA }] });
  await auth.boot();
  assert.deepEqual([paths(net), ctx.currentUser, ctx.store.leaving], [['/api/logout'], null, true]);
  net = server({ build: 'x' }, { '/api/logout': () => [200, {}] });
  await auth.boot();
  assert.deepEqual([paths(net), ctx.store.leaving], [['/api/logout', '/api/me'], false]);
  net = server({ build: 'x' });
  await auth.boot();
  assert.deepEqual(paths(net), ['/api/me'], 'una sola vez');
  // Quien entra de nuevo antes de eso no puede perder su sesión nueva.
  ctx.store.leaving = true;
  auth.startSession({ ...ANA });
  assert.equal(ctx.store.leaving, false);
  await settle();
});

test('D-131: todo lo que se pide con la sesión abierta dice de quién es la página', async () => {
  const { createApi } = await import('../../js/core/api.mjs');
  let user = null;
  const { authHeaders } = createApi(() => user);
  assert.deepEqual(authHeaders(), { 'Content-Type': 'application/json' });
  user = ANA;
  assert.deepEqual(authHeaders({ 'If-Match': 'v1' }), { 'Content-Type': 'application/json', 'X-NeverRed-User': '7', 'If-Match': 'v1' });
  // Una petición nueva sin esa cabecera volvería a mezclar dos cuentas. Quedan fuera
  // las de antes de entrar y el latido, que solo dice que hay una página abierta.
  const before = /^\((?:ctx\.)?api\((?:endpoint|'\/api\/(?:demo|verify|health|reset-request|reset-confirm|ping)')\)/;
  let checked = 0;
  const files = readdirSync(new URL('../../js', import.meta.url), { recursive: true }).filter(f => f.endsWith('.mjs')).map(f => 'js/' + f);
  for (const file of ['app.js', ...files]) {
    const src = read(file);
    for (const { index } of src.matchAll(/\bfetch(?=\((?:ctx\.)?api\()/g)) {
      let end = index + 5, depth = 0;
      do { depth += { '(': 1, ')': -1 }[src[end]] || 0; end++; } while (depth);
      let call = src.slice(index + 5, end);
      if (before.test(call)) continue;
      if (/\bheaders,/.test(call)) call = /const headers = .*/.exec(src.slice(0, index).split('\n').slice(-12).join('\n'))[0];
      assert.match(call, /authHeaders\(/, `${file}: ${call.slice(0, 60)}`);
      checked++;
    }
  }
  assert.ok(checked > 20, `solo ${checked} peticiones: ¿ha cambiado la forma de pedir?`);
});

test('U-48: quien ya tiene la sesión abierta no ve pasar los formularios', async () => {
  assert.match(read('index.html'), /class="auth-overlay booting"[\s\S]*<div id="authForms" hidden>/);
  for (const [status, shown] of [[200, []], [401, [false]]]) {
    disk.clear();
    const { $, ctx, auth } = setup();
    inside(ctx);
    const seen = [];
    let hidden = true;
    Object.defineProperty($('authForms'), 'hidden', { get: () => hidden, set: v => { hidden = v; seen.push(v); } });
    server({ build: 'x' }, { '/api/me': () => [status, { user: ANA }],
      '/api/data': () => [200, { data: JSON.parse(BOOK), etag: '"v1"' }] });
    await auth.boot();
    assert.deepEqual(seen, shown);
    assert.equal(ctx.currentUser?.id, status === 200 ? 7 : undefined);
  }
});

test('U-48: mientras se espera respuesta, otro Intro no repite el envío y el botón lo dice', async () => {
  const { $, auth } = setup();
  auth.bind();
  const answers = [];
  globalThis.fetch = () => new Promise(done => answers.push(done));
  const button = $('formLogin').querySelector('[type="submit"]');
  const state = () => [button.attributes['aria-disabled'], $('formLogin').attributes['aria-busy']];
  submit($, 'formLogin');
  await submit($, 'formLogin');
  assert.equal(answers.length, 1);
  assert.deepEqual(state(), ['true', 'true']);
  assert.equal(button.disabled, false, 'desactivado perdería el foco');
  answers[0]({ ok: false, status: 401, json: async () => ({ error: 'Correo o contraseña incorrectos.' }) });
  await settle();
  assert.deepEqual(state(), [undefined, undefined]);
  await submit($, 'formLogin');
  assert.equal(answers.length, 2);
});

test('U-48: si la sesión caduca se dice por qué se está otra vez en el acceso', () => {
  for (const [expired, text] of [[true, /Tu sesión ha terminado/], [undefined, /^Inicia sesión/]]) {
    const { $, ctx, auth } = setup();
    inside(ctx, { currentUser: { ...ANA } });
    $('authBackendNote').textContent = 'Recuperando tu sesión…';
    auth.endSession(expired);
    assert.match($('authBackendNote').textContent, text);
  }
});

test('U-41: con una red lenta no se vuelve a Inicio ni se cuenta otra vista', async () => {
  for (const [left, asked] of [[false, true], [false, false], [true, false]]) {
    const { ctx, auth } = setup();
    let consent;
    const tabs = [], later = [];
    inside(ctx, { currentUser: { ...ANA }, switchTab(v) { tabs.push(v); ctx.nav.activeView = v; } });
    Object.assign(ctx.telemetry, { asked, loadConsent: () => new Promise(done => { consent = done; }) });
    ctx.dialogs.openWhenFree = (...args) => later.push(args);
    auth.enterApp();
    ctx.nav.activeView = 'mayor'; // la persona ya está en otra parte
    if (left) ctx.currentUser = null; // o ha salido
    consent();
    await settle();
    assert.deepEqual(tabs, ['inicio']);
    assert.deepEqual(ctx.tracked.map(([e]) => e).filter(e => e.startsWith('vista_')), left ? [] : ['vista_mayor']);
    // U-40: la pregunta espera a que no haya nada abierto y el foco va al título.
    assert.deepEqual(later, left || asked ? [] : [['consentimiento', 'consentTitle']]);
  }
});

test('N-19: el recorrido empieza solo en una cuenta sin nada guardado, y salir lo termina', async () => {
  for (const [data, isNew] of [[null, true], [JSON.parse(BOOK), false]]) {
    disk.clear();
    const { ctx, auth } = setup();
    const calls = [];
    inside(ctx, { tour: { enter: n => calls.push(n), end: expired => calls.push(expired) } });
    ctx.sync.syncToServer = async () => true;
    server({}, { '/api/me': () => [200, { user: { ...ANA, tour: 3 } }], '/api/data': () => [200, { data, etag: '"v1"' }] });
    await auth.boot();
    assert.deepEqual([calls, ctx.currentUser.tour], [[isNew], 3]);
    auth.endSession(true); // caducada: el paso sin guardar tiene que esperar a la próxima
    auth.endSession();
    assert.deepEqual(calls, [isNew, true, false]);
  }
});

test('U-38: sin correo configurado no se promete ningún enlace', async () => {
  for (const [health, text] of [[{ mail: true }, /^Te enviaremos un enlace/], [{}, /^Te enviaremos un enlace/],
    [{ mail: false }, /no tiene configurado el envío de correos.*«Recuperar la contraseña sin correo»/]]) {
    const { $, auth } = setup();
    auth.bind();
    server(health);
    await auth.boot();
    $('linkReset').handlers.click({ preventDefault() {} });
    assert.match($('resetHelp').textContent, text);
  }
});

test('U-50: solo la app de escritorio ofrece buscar actualizaciones', async () => {
  for (const [health, shown, on] of [[{}, false, true], [{ updates: true }, true, true], [{ updates: false }, true, false]]) {
    const { $, auth } = setup();
    server(health);
    await auth.boot();
    assert.deepEqual([!$('updatesOption').hidden, $('updatesToggle').checked], [shown, on], JSON.stringify(health));
  }
});

test('S-79: solo lo cambia quien administra; los demás ven cómo está y por qué no pueden', async () => {
  const { $, auth } = setup();
  const state = user => { auth.paintAccount(user); return [$('updatesToggle').disabled, $('updatesWhy').hidden]; };
  assert.deepEqual(state(ANA), [true, true], 'en un servidor no hay nada que explicar');
  server({ updates: true });
  await auth.boot();
  assert.deepEqual([{ ...ANA, admin: true }, ANA, { ...ANA, email: 'demo-1@demo.neverred.local' }].map(state),
    [[false, true], [true, false], [true, false]]);
  assert.match(read('index.html'), /id="updatesToggle" aria-describedby="updatesWhy"/);
});

test('N-12: tras cambiar de correo, el de antes sale de los accesos de este navegador; la demo no tiene correo que cambiar', () => {
  disk.clear();
  const { $, auth } = setup();
  auth.rememberKnown({ id: 2, name: 'Luis', email: 'luis@t.local' });
  auth.rememberKnown(ANA);
  auth.rememberKnown({ ...ANA, email: 'nueva@t.local' });
  assert.deepEqual(JSON.parse(disk.get(KNOWN_KEY)).map(u => u.email), ['nueva@t.local', 'luis@t.local']);
  const hidden = user => { auth.paintAccount(user); return $('btnEmail').hidden; };
  assert.deepEqual([ANA, { ...ANA, demo: true }].map(hidden), [false, true]);
});

test('N-23: las copias automáticas solo salen en la app de escritorio y a quien administra', async () => {
  for (const [health, user, shown] of [[{ copies: true }, { ...ANA, admin: true }, true], [{ copies: true }, ANA, false],
    [{ backup: 'ok' }, { ...ANA, admin: true }, false]]) {
    const { $, auth } = setup();
    server(health);
    await auth.boot();
    auth.paintAccount(user);
    assert.equal(!$('btnCopies').hidden, shown, JSON.stringify(health));
  }
});

test('N-17: «Nuevo asiento» del icono se abre al entrar, una vez y si no hay nada antes', async () => {
  const opened = [], urls = [];
  const enter = ({ hash = '#asiento', dialogs = [], user = {} } = {}) => {
    disk.clear();
    const all = setup({ search: '', hash, pathname: '/' });
    globalThis.history = { replaceState(a, b, url) { urls.push(url); all.auth && (globalThis.location.hash = ''); } };
    const quiet = new Proxy({}, { get: () => () => {} });
    inside(all.ctx, { views: new Proxy({}, { get: (_, name) => (name === 'journal' ? { ...quiet, openQuick: kind => opened.push(kind) } : quiet) }) });
    all.ctx.dialogs.openDialogs = () => dialogs;
    all.ctx.currentUser = { ...ANA, ...user };
    all.auth.enterApp();
    return all;
  };
  enter({ user: { tour: -1 } }); // primeros pasos terminados
  assert.deepEqual([opened.splice(0), urls.splice(0)], [['entry'], ['/']], 'la dirección se queda limpia');
  enter({ user: { tour: 0 } }); // cuentas anteriores a la 2.21.0
  assert.deepEqual(opened.splice(0), ['entry']);
  enter({ hash: '' });
  enter({ dialogs: [{}] }); // la bienvenida, un aviso de los datos…
  enter({ user: { tour: 3 } }); // los primeros pasos a medias
  assert.deepEqual(opened, []);
  // Con condiciones pendientes espera a que se acepten: la dirección no se toca, tampoco
  // si se vuelve a pulsar el acceso mientras tanto.
  const { ctx, auth } = (urls.length = 0, enter({ user: { terms_required: 2 } }));
  const listeners = {};
  globalThis.window.addEventListener = (type, fn) => { listeners[type] = fn; };
  auth.bind();
  listeners.hashchange();
  assert.deepEqual([opened, urls], [[], []]);
  delete ctx.currentUser.terms_required;
  auth.enterApp();
  assert.deepEqual(opened.splice(0), ['entry']);
  // Con la app ya abierta, Android le pasa la dirección sin recargarla.
  globalThis.location.hash = '#asiento';
  listeners.hashchange();
  assert.deepEqual(opened, ['entry']);
  globalThis.history = { replaceState() {} };
});

test('U-48: la demo se pide en el idioma de la interfaz', async () => {
  const { $, auth } = setup();
  auth.bind();
  const net = server({}, { '/api/demo': () => [503, { error: 'La demo está muy solicitada. Prueba de nuevo en un rato.' }] });
  $('knownList').handlers.click({ target: { closest: sel => sel === '[data-demo]' && $('demo') } });
  await settle();
  assert.deepEqual(net.to('/api/demo'), [{ lang: 'es' }]);
  assert.match($('authBackendNote').textContent, /muy solicitada/);
});

test('U-86: con la red lenta, otro clic no pide otra demo ni otro enlace', async () => {
  const { $, ctx, auth } = setup();
  const nothing = () => {};
  ctx.views = new Proxy({}, { get: () => new Proxy({}, { get: () => nothing }) });
  auth.bind();
  const asked = [];
  globalThis.fetch = path => new Promise(done => asked.push([path, (status, data) => { done({ ok: status < 400, status, json: async () => data }); return settle(); }]));
  const sent = path => asked.filter(([p]) => p === path).length;
  const reply = (path, status, data) => asked.findLast(([p]) => p === path)[1](status, data);
  const demo = () => $('knownList').handlers.click({ target: { closest: sel => sel === '[data-demo]' && $('demo') } });
  demo(); demo(); demo();
  assert.deepEqual([sent('/api/demo'), $('demo').attributes['aria-disabled'], $('demo').disabled], [1, 'true', false]);
  await reply('/api/demo', 503, { error: 'La demo está muy solicitada.' });
  assert.equal($('demo').attributes['aria-disabled'], undefined);
  demo();
  assert.equal(sent('/api/demo'), 2, 'tras un fallo se puede repetir');
  await reply('/api/demo', 200, { token: 'x', user: { id: 7, name: 'Demo', email: 'demo-1@demo.neverred.local', demo: true } });
  assert.equal(sent('/api/data'), 1);
  demo(); // la demo ya está hecha y su libro aún no ha llegado
  assert.equal(sent('/api/demo'), 2);
  for (const [form, path] of [['resetStepEmail', '/api/reset-request'], ['resetStepNew', '/api/reset-confirm']]) {
    send($, form); send($, form);
    assert.equal(sent(path), 1, form);
    await reply(path, 400, { error: 'x' });
    send($, form);
    assert.equal(sent(path), 2, form + ' no se puede repetir');
    await reply(path, 200, { ok: true });
  }
});
