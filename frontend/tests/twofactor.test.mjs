// Verificación en dos pasos en la interfaz (N-10): al entrar, desde «Tu cuenta» y en lo que
// no se puede deshacer. El servidor se prueba en backend/tests/test_twofactor.py.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, submit as send } from './fake-dom.mjs';

const { createAuth } = await import('../../js/auth.mjs');
const { createStore } = await import('../../js/core/store.mjs');
const { createBackup } = await import('../../js/data/backup.mjs');
const { createHistory } = await import('../../js/data/history.mjs');
const { createSettings } = await import('../../js/ui/settings.mjs');
const { otpauthUri } = await import('../../js/ui/twofactor.mjs');

const disk = new Map();
globalThis.localStorage = {
  getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k),
  key: i => [...disk.keys()][i] ?? null, get length() { return disk.size; },
};
globalThis.sessionStorage = globalThis.localStorage;
globalThis.navigator ??= {}; // Node 20 no lo define
globalThis.history = { replaceState() {} };
const settle = () => new Promise(r => setTimeout(r, 10));
const nothing = () => {};

const ANA = { id: 7, name: 'Ana', email: 'ana@t.local' };
const SECRET = 'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP';
const CODES = Array.from({ length: 10 }, (_, i) => `AAAA-BBBB-CCCC-DDD${i}`);
const BOOK = { data: { accounts: [{ id: 'a', code: '570', name: 'Caja', type: 'Activo' }], entries: [], seq: 1 }, etag: '"v1"' };
const WRONG = [403, { error: 'El código no es correcto.', code: 'second_factor' }];
const STEPS = ['factorStatus', 'factorAsk', 'factorScan', 'factorCodes'];

/** La aplicación con lo justo alrededor y un servidor de mentira: `api` da [estado, cuerpo]. */
function setup(api, user = null) {
  disk.clear();
  globalThis.location = { search: '', hash: '', pathname: '/', hostname: 'localhost' };
  const { $ } = installDom();
  for (const id of ['factorModal', 'codeForm', 'promptCodeRow', ...STEPS]) $(id).hidden = true; // como en index.html
  const ctx = makeCtx();
  ctx.store = createStore({ baseAccounts: [], newId: ctx.uid });
  for (const name of ['currentUser', 'state']) {
    Object.defineProperty(ctx, name, { get: () => ctx.store[name], set: v => { ctx.store[name] = v; } });
  }
  const view = new Proxy({}, { get: () => nothing });
  let escape = null;
  Object.assign(ctx, {
    build: 'x', currentUser: user, state: ctx.store.freshState('Ana'), views: new Proxy({}, { get: () => view }),
    history: { reset: nothing }, csv: { reset: nothing }, language: { onEnter: nothing }, backup: { refreshBackupBanner: nothing, copiesKeep: () => '' },
    telemetry: { loadConsent: () => new Promise(nothing), asked: true, reset: nothing },
    sync: { refreshBadge: nothing, hasUnsaved: () => false, reset: nothing, flush: async () => true, setSync: nothing,
      settle: async () => {}, queueSync: nothing, leaveOffline: nothing, markSynced: nothing, etag: '"v1"' },
    dialogs: { registerModal: nothing, openWhenFree: nothing, closeAll: nothing, authOverlay: $('authOverlay'),
      guardModal: (modal, dirty, close) => { if (modal === $('factorModal')) escape = close; } },
  });
  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    const path = String(url), body = opts.body ? JSON.parse(opts.body) : undefined;
    calls.push([path, body]);
    const [status, data] = await (api[path] ? api[path](body) : { '/api/health': [200, {}], '/api/data': [200, BOOK] }[path] || [401, {}]);
    return { ok: status < 400, status, headers: { get: () => null }, json: async () => data };
  };
  ctx.auth = createAuth(ctx);
  ctx.endSession = keep => ctx.auth.endSession(keep);
  ctx.auth.bind();
  ctx.twofactor.bind();
  const focus = [];
  for (const id of ['factorTitle', 'factorPassword', 'factorAskCode', 'factorCode', 'codeInput']) {
    $(id).focus = () => focus.push(id);
    $(id).select = () => focus.push(id + ' entero');
  }
  return { $, ctx, focus, escape: () => escape(), paths: () => calls.map(c => c[0]), to: path => calls.filter(c => c[0] === path).map(c => c[1]),
    step: () => ($('factorModal').hidden ? '' : STEPS.filter(id => !$(id).hidden).join()) };
}
const submit = async ($, form) => { send($, form); await settle(); };
const click = async ($, id) => { $(id).handlers.click({ target: $(id), preventDefault() {}, currentTarget: $(id) }); await settle(); };
const secretsOnPage = $ => ['factorQr', 'factorList'].map(id => $(id).innerHTML).join('')
  + ['factorKey'].map(id => $(id).textContent).join('') + ['factorPassword', 'factorAskCode', 'factorCode'].map(id => $(id).value).join('');

test('la dirección del QR lleva la cuenta y, si NeverRed está en otro equipo, el servidor', () => {
  assert.equal(otpauthUri('ABC', 'ana+casa@t.local', 'localhost'), 'otpauth://totp/NeverRed:ana%2Bcasa%40t.local?secret=ABC&issuer=NeverRed');
  assert.equal(otpauthUri('ABC', 'ana@t.local', '127.0.0.1'), otpauthUri('ABC', 'ana@t.local', '[::1]'));
  const uri = new URL(otpauthUri('ABC', 'ana@t.local', 'cuentas.example.org'));
  assert.equal(uri.searchParams.get('issuer'), 'NeverRed (cuentas.example.org)');
  assert.equal(decodeURIComponent(uri.pathname).replace(/^\/+(totp\/)?/, ''), 'NeverRed (cuentas.example.org):ana@t.local');
});

test('al registrarse sale el QR, y el libro se abre después de guardar los códigos', async () => {
  let good = false;
  const { $, ctx, focus, escape, paths, to, step } = setup({
    '/api/register': () => [201, { user: { ...ANA, second_factor_ask: 'offer' } }],
    '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'permiso' }],
    '/api/second-factor/enable': () => (good ? [200, { user: { ...ANA, second_factor: true }, recovery_codes: CODES }] : WRONG),
  });
  await ctx.auth.boot();
  Object.assign($('regEmail'), { value: 'ana@t.local' });
  $('regPassword').value = 'secreta123';
  await submit($, 'formRegister');
  assert.equal(step(), 'factorScan');
  assert.deepEqual(to('/api/second-factor/setup'), [{ current: 'secreta123' }], 'vuelve a pedir la contraseña');
  assert.match($('factorQr').innerHTML, /^<svg role="img" aria-label="[^"]+"/);
  assert.equal($('factorKey').textContent, 'JBSW Y3DP EHPK 3PXP JBSW Y3DP EHPK 3PXP');
  assert.equal($('factorLink').attributes.href, otpauthUri(SECRET, 'ana@t.local', 'localhost'));
  assert.deepEqual([$('btnFactorStop').textContent, $('authForms').hidden, focus.at(-1)], ['Ahora no', true, 'factorCode']);

  $('factorCode').value = '000000';
  await submit($, 'factorScan');
  assert.deepEqual([step(), $('factorError').textContent, focus.at(-1)], ['factorScan', 'El código no es correcto.', 'factorCode entero']);
  good = true;
  $('factorCode').value = '123456';
  await submit($, 'factorScan');
  assert.deepEqual(to('/api/second-factor/enable').at(-1), { ticket: 'permiso', code: '123456' });
  assert.equal(step(), 'factorCodes');
  assert.deepEqual([...$('factorList').innerHTML.matchAll(/<li>([^<]+)<\/li>/g)].map(m => m[1]), CODES);
  assert.equal($('factorQr').innerHTML + $('factorKey').textContent, '', 'el QR ya no hace falta');
  escape();
  assert.equal(step(), 'factorCodes', 'Escape cierra unos códigos que no se vuelven a ver');
  assert.ok(!paths().includes('/api/data'), 'ha entrado antes de guardar los códigos');
  await click($, 'btnFactorDone');
  assert.deepEqual([step(), secretsOnPage($)], ['', '']);
  assert.deepEqual([paths().at(-1), $('authOverlay').hidden], ['/api/data', true]);
  assert.deepEqual([ctx.currentUser.second_factor, ctx.currentUser.second_factor_ask], [true, undefined]);
});

test('«Ahora no» entra y lo apunta; con la sesión abierta pide antes la contraseña', async () => {
  const { $, ctx, focus, escape, paths, to, step } = setup({
    '/api/me': () => [200, { user: { ...ANA, second_factor_ask: 'offer' }, last_export: 5 }],
    '/api/second-factor/setup': body => (body.current === 'buena' ? [200, { secret: SECRET, ticket: 'p' }] : [403, { error: 'La contraseña no es correcta.' }]),
    '/api/second-factor/later': () => [200, { ok: true }],
  });
  ctx.auth.boot();
  await settle();
  assert.deepEqual([step(), $('factorAskCodeRow').hidden, focus.at(-1)], ['factorAsk', true, 'factorTitle'], 'nadie la ha pedido: el foco no va a un campo');
  assert.equal($('btnFactorBack').textContent, 'Ahora no');
  $('factorPassword').value = 'mala';
  await submit($, 'factorAsk');
  assert.deepEqual([step(), $('factorAskError').textContent, focus.at(-1)], ['factorAsk', 'La contraseña no es correcta.', 'factorPassword entero']);
  $('factorPassword').value = 'buena';
  await submit($, 'factorAsk');
  assert.equal(step(), 'factorScan');
  assert.deepEqual(to('/api/second-factor/setup').at(-1), { current: 'buena' });
  escape(); // Escape es «Ahora no»
  await settle();
  assert.deepEqual(paths().slice(-2), ['/api/second-factor/later', '/api/data']);
  assert.deepEqual([step(), secretsOnPage($), $('authOverlay').hidden, ctx.currentUser.second_factor_ask], ['', '', true, undefined]);
});

test('en un servidor que la exige solo se puede activar o salir, y salir no pierde lo pendiente', async () => {
  const { $, ctx, escape, paths, step } = setup({
    '/api/me': () => [200, { user: { ...ANA, second_factor_ask: 'required' } }],
    '/api/logout': () => [200, { ok: true }],
  });
  disk.set('neverred_v1:7', JSON.stringify(BOOK.data));
  disk.set('neverred_v1:offline:7', '1');
  ctx.auth.boot();
  await settle();
  assert.deepEqual([step(), $('btnFactorBack').textContent], ['factorAsk', 'Salir']);
  assert.match($('factorHelp').textContent, /Este servidor la exige/);
  escape();
  assert.equal(step(), 'factorAsk', 'Escape saca de la cuenta');
  await click($, 'btnFactorBack');
  assert.deepEqual([step(), ctx.currentUser, $('authForms').hidden], ['', null, false]);
  assert.ok(paths().includes('/api/logout') && !paths().includes('/api/data'));
  assert.ok(disk.has('neverred_v1:7') && disk.has('neverred_v1:offline:7'), 'se han borrado cambios sin subir');
  assert.match($('authBackendNote').textContent, /^Inicia sesión/, 'dice que la sesión ha caducado');
});

test('si la sesión termina en mitad del trámite, no queda nada a la vista ni se abre el libro', async () => {
  const { $, ctx, paths, step } = setup({
    '/api/me': () => [200, { user: { ...ANA, second_factor_ask: 'offer' } }],
    '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'p' }],
    '/api/second-factor/enable': () => [401, { error: 'Sesión no válida.' }],
  });
  ctx.auth.boot();
  await settle();
  $('factorPassword').value = 'buena';
  await submit($, 'factorAsk');
  assert.equal(step(), 'factorScan');
  $('factorCode').value = '123456';
  await submit($, 'factorScan');
  assert.deepEqual([step(), secretsOnPage($), ctx.currentUser], ['', '', null]);
  assert.ok(!paths().includes('/api/data'));
});

test('dos Intro seguidos la activan una sola vez, y entretanto no se puede cancelar', async () => {
  let answer;
  const { $, ctx, escape, to, step } = setup({
    '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'p' }],
    '/api/second-factor/enable': () => new Promise(r => { answer = r; }),
  }, { ...ANA });
  await click($, 'btnFactor');
  await submit($, 'factorAsk');
  await submit($, 'factorScan');
  await submit($, 'factorScan');
  escape();
  assert.equal(step(), 'factorScan', 'quedaría activada sin haber visto los códigos');
  answer([200, { recovery_codes: CODES }]);
  await settle();
  assert.deepEqual([to('/api/second-factor/enable').length, step(), ctx.currentUser.second_factor], [1, 'factorCodes', true]);
});

test('en un móvil se enseña la clave, y el foco no abre el teclado encima', async () => {
  const setups = { '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'p' }] };
  for (const touch of [true, false]) {
    const { $, focus, step } = setup(setups, { ...ANA });
    const before = globalThis.window;
    globalThis.window = { ...before, matchMedia: query => ({ matches: touch && query === '(pointer: coarse)' }) };
    try {
      await click($, 'btnFactor');
      await submit($, 'factorAsk');
      assert.deepEqual([step(), $('factorNoScan').open, focus.at(-1)], ['factorScan', touch, touch ? 'factorTitle' : 'factorCode']);
    } finally { globalThis.window = before; }
  }
});

test('si se tarda demasiado en activarla, se empieza otra vez', async () => {
  const { $, step } = setup({
    '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'p' }],
    '/api/second-factor/enable': () => [403, { error: 'Ha pasado demasiado tiempo. Empieza otra vez.', code: 'ticket' }],
  }, { ...ANA });
  await click($, 'btnFactor');
  await submit($, 'factorAsk');
  await submit($, 'factorScan');
  assert.deepEqual([step(), $('factorAskError').textContent], ['factorAsk', 'Ha pasado demasiado tiempo. Empieza otra vez.']);
});

test('desde «Tu cuenta» se ve cuántos códigos quedan, y cada acción pide contraseña y código', async () => {
  let state = { on: true, required: false, recovery_left: 1 };
  const { $, ctx, focus, to, step } = setup({
    '/api/second-factor': () => [200, state],
    '/api/second-factor/setup': () => [200, { secret: SECRET, ticket: 'p' }],
    '/api/second-factor/recovery': body => (body.code === 'bueno' ? [200, { recovery_codes: CODES }] : WRONG),
    '/api/second-factor/disable': () => [200, { ok: true }],
  }, { ...ANA, second_factor: true });
  await click($, 'btnFactor');
  assert.deepEqual([step(), $('factorLeft').textContent, $('btnFactorOff').hidden], ['factorStatus', 'Te queda 1 código de recuperación.', false]);
  await click($, 'btnFactorCodes');
  assert.deepEqual([step(), $('factorAskCodeRow').hidden, $('btnFactorBack').textContent, focus.at(-1)], ['factorAsk', false, 'Cancelar', 'factorPassword']);
  Object.assign($('factorPassword'), { value: 'buena' });
  $('factorAskCode').value = 'malo';
  const marked = [];
  document.querySelectorAll = sel => (sel.includes('"factorAskError"') ? [$('factorPassword'), $('factorAskCode')] : []);
  for (const id of ['factorPassword', 'factorAskCode']) $(id).setAttribute = name => marked.push(id + ' ' + name);
  await submit($, 'factorAsk');
  assert.deepEqual([focus.at(-1), marked], ['factorAskCode entero', ['factorAskCode aria-invalid']], 'la contraseña estaba bien');
  $('factorAskCode').value = 'bueno';
  await submit($, 'factorAsk');
  assert.deepEqual(to('/api/second-factor/recovery').at(-1), { current: 'buena', code: 'bueno' });
  assert.equal(step(), 'factorCodes');
  await click($, 'btnFactorDone');

  await click($, 'btnFactor');
  await click($, 'btnFactorPhone');
  $('factorPassword').value = 'buena';
  $('factorAskCode').value = '123456';
  await submit($, 'factorAsk');
  assert.deepEqual([to('/api/second-factor/setup'), step()], [[{ current: 'buena', code: '123456' }], 'factorScan']);
  await click($, 'btnFactorStop');

  await click($, 'btnFactor');
  await click($, 'btnFactorOff');
  assert.equal($('btnFactorAsk').className, 'btn danger');
  await submit($, 'factorAsk');
  assert.deepEqual([step(), ctx.currentUser.second_factor, ctx.alerts.length], ['', undefined, 1]);

  // Un servidor que la exige no deja quitarla; y si la quitó quien lo administra, se ofrece.
  ctx.currentUser.second_factor = true;
  state = { on: true, required: true, recovery_left: 8 };
  await click($, 'btnFactor');
  assert.deepEqual([$('factorLeft').textContent, $('btnFactorOff').hidden], ['Te quedan 8 códigos de recuperación.', true]);
  state = { on: false, required: false, recovery_left: 0 };
  await click($, 'btnFactor');
  assert.deepEqual([step(), $('factorAskCodeRow').hidden, ctx.currentUser.second_factor], ['factorAsk', true, undefined]);
});

test('al entrar, la contraseña y después el código', async () => {
  let reply = WRONG;
  const { $, ctx, focus, paths, to } = setup({
    '/api/login': () => [401, { error: 'Falta el código de la verificación en dos pasos.', code: 'second_factor', ticket: 't1' }],
    '/api/login/code': () => reply,
  });
  await ctx.auth.boot();
  const fields = ['loginPassword'].map($);
  document.querySelectorAll = sel => (sel === 'input[type="password"]' ? fields : []);
  const login = async () => {
    $('loginEmail').value = 'ana@t.local';
    Object.assign($('loginPassword'), { value: 'secreta123' });
    $('loginRemember').checked = false;
    await submit($, 'formLogin');
  };
  await login();
  assert.deepEqual([$('codeForm').hidden, $('authForms').hidden, focus.at(-1)], [false, true, 'codeInput']);
  assert.deepEqual([$('loginError').textContent, $('loginPassword').value], ['', ''], 'no es un error, y la contraseña no se queda escrita');
  assert.deepEqual([$('codeInput').inputMode, $('codeLabel').textContent], ['numeric', 'Código de 6 cifras']);
  $('codeInput').value = '123 456';
  await submit($, 'codeForm');
  assert.deepEqual(to('/api/login/code'), [{ ticket: 't1', code: '123 456', remember: false }]);
  assert.deepEqual([$('codeError').textContent, focus.at(-1), $('codeForm').hidden], ['El código no es correcto.', 'codeInput entero', false]);

  // Con las letras de un código de recuperación, el teclado del móvil no puede ser el numérico.
  await click($, 'btnCodeKind');
  assert.deepEqual([$('codeInput').inputMode, $('codeLabel').textContent, $('codeInput').value, $('codeError').textContent], ['text', 'Código de recuperación', '', '']);
  await click($, 'btnCodeKind');
  assert.equal($('codeInput').inputMode, 'numeric');

  // Más de cinco minutos: otra vez desde la contraseña, y en su formulario.
  reply = [403, { error: 'Ha pasado demasiado tiempo. Empieza otra vez.', code: 'ticket' }];
  await submit($, 'codeForm');
  assert.deepEqual([$('codeForm').hidden, $('authForms').hidden, $('loginError').textContent], [true, false, 'Ha pasado demasiado tiempo. Empieza otra vez.']);
  await login();
  await click($, 'btnCodeBack');
  assert.deepEqual([$('codeForm').hidden, $('authForms').hidden], [true, false]);

  await login();
  reply = [200, { user: { ...ANA, second_factor: true, remember: false }, recovery_left: 3 }];
  assert.ok(!paths().includes('/api/data'));
  await submit($, 'codeForm');
  assert.deepEqual([paths().at(-1), $('authOverlay').hidden, ctx.alerts.length], ['/api/data', true, 1]);
  assert.match(ctx.alerts[0].message, /código de recuperación, que ya no vale\. Te quedan 3 códigos/);
  // Al salir se vuelve a pedir todo desde el principio.
  ctx.auth.endSession();
  assert.deepEqual([$('codeForm').hidden, $('authForms').hidden], [true, false]);
});

test('volver mientras se comprueba el código deja el acceso como estaba', async () => {
  let answer;
  const { $, ctx } = setup({
    '/api/login': () => [401, { error: 'x', code: 'second_factor', ticket: 't1' }],
    '/api/login/code': () => new Promise(resolve => { answer = resolve; }),
  });
  await ctx.auth.boot();
  for (const reply of [WRONG, [403, { error: 'Ha pasado demasiado tiempo. Empieza otra vez.', code: 'ticket' }]]) {
    await submit($, 'formLogin');
    assert.deepEqual([$('codeForm').hidden, $('codeError').textContent], [false, '']);
    await submit($, 'codeForm');
    await click($, 'btnCodeBack');
    answer(reply);
    await settle();
    assert.deepEqual([$('codeForm').hidden, $('authForms').hidden, $('loginError').textContent], [true, false, '']);
  }
});

test('con el código de la aplicación no se avisa de nada', async () => {
  const { $, ctx } = setup({
    '/api/login': () => [401, { error: 'x', code: 'second_factor', ticket: 't1' }],
    '/api/login/code': () => [200, { user: { ...ANA, second_factor: true } }],
  });
  await ctx.auth.boot();
  await submit($, 'formLogin');
  await submit($, 'codeForm');
  assert.deepEqual([$('authOverlay').hidden, ctx.alerts], [true, []]);
});

/** Contesta a los diálogos con lo que diga `answers`, en orden, y apunta lo que se pregunta. */
function prompts(ctx, ...answers) {
  const asked = [];
  ctx.showPrompt = async (message, opts) => { asked.push(opts); return answers.shift() ?? null; };
  return asked;
}

test('«Borrar todo» pide el código; si no vale, lo dice y vuelve a preguntar', async () => {
  const replies = [WRONG, [200, { etag: '"v2"' }]];
  const { $, ctx, to } = setup({ '/api/data': () => replies.shift() }, { ...ANA, second_factor: true });
  createBackup(ctx).bind();
  let asked = prompts(ctx, { value: 'clave', code: '000000' }, { value: 'clave', code: '123456' });
  await click($, 'btnWipe');
  assert.deepEqual(to('/api/data'), [{ current: 'clave', code: '000000' }, { current: 'clave', code: '123456' }]);
  assert.deepEqual(asked.map(o => [o.code, o.value, o.error]), [[true, '', ''], [true, 'clave', 'El código no es correcto.']], 'hay que escribir otra vez la contraseña');
  assert.match(ctx.alerts.at(-1).message, /^Datos borrados/);
  // Cancelar en el segundo intento no borra nada y reanuda el guardado que se paró.
  let resumed = 0;
  Object.assign(ctx.sync, { hasUnsaved: () => true, queueSync: () => { resumed++; } });
  replies.push(WRONG);
  asked = prompts(ctx, { value: 'clave', code: '000000' });
  await click($, 'btnWipe');
  assert.deepEqual([asked.length, to('/api/data').length, resumed, ctx.alerts.length], [2, 3, 1, 1]);
});

test('restaurar una versión pide solo el código, y nada a quien no usa la verificación', async () => {
  for (const [user, answers, sent] of [[{ ...ANA, second_factor: true }, ['123456'], { code: '123456' }], [{ ...ANA }, [], {}]]) {
    const { $, ctx, to } = setup({
      '/api/data/snapshots': () => [200, { snapshots: [{ id: 5, created_at: 1, reason: 'auto', size: 10 }] }],
      '/api/data/snapshots/5/restore': () => [200, { etag: '"v2"' }],
    }, user);
    createHistory(ctx).bind();
    const asked = prompts(ctx, ...answers);
    await click($, 'btnHistory');
    $('historyList').handlers.click({ target: { closest: () => ({ dataset: { restore: '5' } }) } });
    await settle();
    assert.deepEqual(to('/api/data/snapshots/5/restore'), [sent]);
    assert.deepEqual(asked.map(o => [o.type, o.autocomplete]), answers.map(() => ['text', 'one-time-code']));
    assert.match(ctx.alerts.at(-1).message, /^Versión restaurada/);
  }
});

test('eliminar la cuenta pide el código aunque la página no supiera que se había activado', async () => {
  const replies = [[403, { error: 'Escribe el código de la verificación en dos pasos.', code: 'second_factor' }], [200, { ok: true }]];
  const { $, ctx, to } = setup({ '/api/account': () => replies.shift() }, { ...ANA });
  const asked = prompts(ctx, 'clave', { value: 'clave', code: '123456' });
  await click($, 'btnDeleteAccount');
  assert.deepEqual(asked.map(o => o.code), [false, true]);
  assert.deepEqual(to('/api/account'), [{ current: 'clave' }, { current: 'clave', code: '123456' }]);
  assert.match(ctx.alerts.at(-1).message, /ha sido eliminada/);
});

test('cambiar la contraseña manda el código y señala el campo que falla', async () => {
  const replies = [WRONG, [200, { ok: true }]];
  const { $, ctx, to } = setup({ '/api/password': () => replies.shift() }, { ...ANA, second_factor: true });
  createSettings(ctx).bind();
  await click($, 'btnPassword');
  assert.equal($('pwCodeRow').hidden, false);
  for (const [id, value] of [['pwCurrent', 'vieja'], ['pwNew', 'nueva-larga'], ['pwCode', '000000']]) $(id).value = value;
  let selected = 0;
  $('pwCode').select = () => { selected++; };
  await submit($, 'passwordForm');
  assert.deepEqual([to('/api/password'), selected], [[{ current: 'vieja', new: 'nueva-larga', code: '000000' }], 1]);
  await submit($, 'passwordForm');
  assert.match(ctx.alerts.at(-1).message, /^Contraseña cambiada/);
  // Sin la verificación, ni campo ni código.
  delete ctx.currentUser.second_factor;
  await click($, 'btnPassword');
  replies.push([200, { ok: true }]);
  await submit($, 'passwordForm');
  assert.deepEqual([$('pwCodeRow').hidden, Object.keys(to('/api/password').at(-1))], [true, ['current', 'new']]);
});

test('a la demo no se le ofrece: no tiene contraseña', () => {
  const { $, ctx } = setup({});
  ctx.auth.paintAccount({ id: 9, name: 'Demo', email: 'demo-ab12@demo.neverred.invalid', demo: true });
  assert.equal($('btnFactor').hidden, true);
  ctx.auth.paintAccount(ANA);
  assert.equal($('btnFactor').hidden, false);
});
