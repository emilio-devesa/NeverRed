// Registro con confirmación del correo (S-44, S-45) y demo temporal por
// visitante (S-48) en la pantalla de acceso.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx } from './fake-dom.mjs';

const { createAuth } = await import('../../js/auth.mjs');
const { isDemoUser, KNOWN_KEY } = await import('../../js/core/constants.mjs');

const disk = new Map();
globalThis.localStorage = {
  getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k),
};
globalThis.sessionStorage = globalThis.localStorage;
globalThis.history = { replaceState() {} };
// Los manejadores de envío no devuelven su promesa: se espera a que acabe.
const settle = () => new Promise(r => setTimeout(r, 10));

function setup(location = { search: '', hash: '', pathname: '/' }) {
  globalThis.location = location;
  const { $ } = installDom();
  const ctx = makeCtx();
  ctx.dialogs = { registerModal() {}, authOverlay: $('authOverlay') };
  const auth = createAuth(ctx);
  return { $, ctx, auth };
}

test('S-44: el registro pendiente pide abrir el correo y no entra', async () => {
  const { $, ctx, auth } = setup();
  const before = ctx.currentUser;
  auth.bind();
  const calls = [];
  globalThis.fetch = async (url, opts) => {
    calls.push([url, JSON.parse(opts.body)]);
    return { ok: true, status: 202, json: async () => ({ pending: true }) };
  };
  $('regEmail').value = 'ana@t.local';
  $('regPassword').value = 'secreta123';
  $('formRegister').handlers.submit({ preventDefault() {} });
  await settle();
  assert.equal(calls.length, 1);
  assert.match(calls[0][0], /\/api\/register$/);
  assert.match($('authBackendNote').textContent, /Te hemos enviado un correo a ana@t\.local/);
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
  $('formLogin').handlers.submit({ preventDefault() {} });
  await settle();
  assert.match($('loginError').textContent, /Confirma tu correo/);
});

test('S-44: el enlace #verify= confirma la cuenta al arrancar y sale de la URL', async () => {
  let cleaned = 0;
  globalThis.history = { replaceState() { cleaned++; } };
  const { $, auth } = setup({ search: '', hash: '#verify=tok123', pathname: '/' });
  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    calls.push([String(url), opts.body]);
    if (/health/.test(url)) return { ok: true, status: 200, json: async () => ({ version: '2.14.0', build: 'x', verify_email: true }) };
    if (/verify/.test(url)) return { ok: false, status: 400, json: async () => ({ error: 'Enlace inválido o caducado.' }) };
    return { ok: false, status: 401, json: async () => ({}) };
  };
  await auth.boot();
  const verify = calls.find(c => /\/api\/verify$/.test(c[0]));
  assert.ok(verify, 'no llamó a /api/verify');
  assert.deepEqual(JSON.parse(verify[1]), { token: 'tok123' });
  assert.ok(cleaned >= 1, 'el token se quedó en la URL');
  assert.match($('authBackendNote').textContent, /Enlace inválido o caducado/);
  assert.equal($('btnRegister').textContent, 'Crear cuenta', 'promete entrar sin confirmar');
  globalThis.history = { replaceState() {} };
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
function healthWith(terms) {
  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    calls.push([String(url), opts.body]);
    if (/health/.test(url)) return { ok: true, status: 200, json: async () => ({ version: '2.14.0', build: 'x', verify_email: !!terms, terms }) };
    if (/register/.test(url)) return { ok: true, status: 202, json: async () => ({ pending: true }) };
    return { ok: false, status: 401, json: async () => ({}) };
  };
  return calls;
}

test('S-49: el registro exige aceptar las condiciones cuando el servidor las pide', async () => {
  const { $, auth } = setup();
  auth.bind();
  const calls = healthWith(1);
  await auth.boot();
  assert.equal($('regTermsRow').hidden, false);
  assert.equal($('regTerms').required, true);
  $('regEmail').value = 'ana@t.local';
  $('regPassword').value = 'secreta123';
  $('regTerms').checked = false;
  $('formRegister').handlers.submit({ preventDefault() {} });
  await settle();
  assert.equal(calls.filter(c => /register/.test(c[0])).length, 0, 'se registró sin aceptar');
  assert.match($('regError').textContent, /acepta las condiciones/);
  $('regTerms').checked = true;
  $('formRegister').handlers.submit({ preventDefault() {} });
  await settle();
  const reg = calls.find(c => /register/.test(c[0]));
  assert.equal(JSON.parse(reg[1]).terms, 1);
});

test('S-49: sin condiciones en el servidor (escritorio) no se piden ni se envían', async () => {
  const { $, auth } = setup();
  auth.bind();
  const calls = healthWith(0);
  await auth.boot();
  assert.equal($('regTermsRow').hidden, true);
  assert.equal($('regTerms').required, false);
  $('regEmail').value = 'ana@t.local';
  $('regPassword').value = 'secreta123';
  $('formRegister').handlers.submit({ preventDefault() {} });
  await settle();
  const reg = calls.find(c => /register/.test(c[0]));
  assert.ok(reg, 'no se registró');
  assert.equal('terms' in JSON.parse(reg[1]), false);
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
  assert.equal($('authTabsWrap').hidden, true);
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
