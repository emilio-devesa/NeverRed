// Ajustes de la cuenta: nombre (N-9, D-91), correo (N-12), moneda (U-42), sesiones (U-48),
// contraseña (U-37) y búsqueda de actualizaciones (U-50).
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, submit } from './fake-dom.mjs';

const { createSettings } = await import('../../js/ui/settings.mjs');

const realFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = realFetch; });
const answer = (status, body = {}) => ({ ok: status < 300, status, json: async () => body });

function open(reply) {
  const dom = installDom();
  const ctx = makeCtx({});
  ctx.currentUser = { id: 1, name: 'contable', email: 'a@t.local' };
  const remembered = [];
  const painted = [];
  ctx.auth = { rememberKnown: u => remembered.push(u), paintAccount: u => painted.push(u && u.name) };
  const sent = [];
  globalThis.fetch = async (url, opts) => { sent.push({ url, ...opts }); return reply(); };
  return { ...dom, ctx, sent, remembered, painted, settings: createSettings(ctx) };
}

test('N-9: el nombre se guarda en la cuenta y se ve en toda la app', async () => {
  const { ctx, sent, remembered, painted, settings } = open(() => answer(200, { user: { id: 1, name: 'Ana', email: 'a@t.local' } }));
  assert.equal(await settings.rename('Ana'), true);
  assert.equal(sent[0].url, '/api/me');
  assert.equal(sent[0].method, 'PUT');
  assert.deepEqual(JSON.parse(sent[0].body), { name: 'Ana' });
  assert.equal(ctx.currentUser.name, 'Ana');
  assert.equal(ctx.state.user.name, 'Ana');
  assert.equal(remembered[0].name, 'Ana');
  assert.deepEqual(painted, ['Ana'], 'el botón «Tu cuenta» muestra el nombre nuevo');
});

test('N-9: si el servidor lo rechaza, no cambia nada y se dice', async () => {
  const { ctx, settings } = open(() => answer(400, { error: 'El nombre debe tener entre 1 y 40 caracteres.' }));
  assert.equal(await settings.rename(''), false);
  assert.equal(ctx.currentUser.name, 'contable');
  assert.match(ctx.alerts.at(-1).message, /entre 1 y 40/);
});

test('N-9: sin conexión no cambia nada y se dice', async () => {
  const { ctx, settings } = open(() => { throw new TypeError('red'); });
  assert.equal(await settings.rename('Ana'), false);
  assert.equal(ctx.currentUser.name, 'contable');
  assert.match(ctx.alerts.at(-1).message, /Sin conexión/);
});

test('N-9: el botón pregunta con el nombre actual y lo guarda', async () => {
  const { $, ctx, sent, settings } = open(() => answer(200, { user: { id: 1, name: 'Ana', email: 'a@t.local' } }));
  let asked;
  ctx.showPrompt = async (m, o) => { asked = o; return '  Ana  '; };
  settings.bind();
  await $('btnRename').click();
  assert.equal(asked.value, 'contable');
  assert.equal(asked.type, 'text');
  assert.equal(asked.label, 'Tu nombre'); // «Nombre» es el de una cuenta contable (U-52)
  assert.deepEqual(JSON.parse(sent[0].body), { name: 'Ana' });
});

test('D-91: el nombre de la bienvenida se guarda en la cuenta', async () => {
  const { createWelcome } = await import('../../js/data/welcome.mjs');
  const { createJournalView } = await import('../../js/views/journal.mjs');
  const { $, ctx } = open(() => answer(200, {}));
  ctx.views.journal = createJournalView(ctx);
  const names = [];
  ctx.settings = { rename: async n => { names.push(n); return true; } };
  createWelcome(ctx).bind();
  $('wName').value = '  Ana  ';
  $('wCurrency').value = 'EUR';
  await submit($, 'welcomeForm');
  assert.deepEqual(names, ['Ana']);
  // Si no cambia, no se llama al servidor.
  ctx.currentUser.name = 'Ana';
  await submit($, 'welcomeForm');
  assert.deepEqual(names, ['Ana']);
});

test('U-42: cambiar de moneda no toca ningún importe y se confirma', async () => {
  const { $, ctx, settings } = open(() => answer(200, {}));
  settings.bind();
  const select = $('currencySelect');
  const shown = () => /value="(\w+)" selected/.exec(select.innerHTML)[1];
  $('accountMenu').handlers.toggle();
  assert.equal(shown(), 'EUR');
  const before = JSON.stringify({ ...ctx.state, user: null });
  ctx.answers.confirm = false;
  select.value = 'JPY';
  await select.handlers.change();
  assert.deepEqual([ctx.state.user.currency, shown(), ctx.saves], ['EUR', 'EUR', 0], 'cancelar no cambia nada');
  assert.match(ctx.confirms[0].message, /no se convierten/);
  ctx.answers.confirm = true;
  select.value = 'JPY';
  await select.handlers.change();
  assert.deepEqual([ctx.state.user.currency, shown(), ctx.saves], ['JPY', 'JPY', 1]);
  assert.equal(JSON.stringify({ ...ctx.state, user: null }), before);
  // La sesión puede caducar con la pregunta abierta: ya no hay libro que cambiar.
  ctx.showConfirm = async () => { ctx.currentUser = null; return true; };
  select.value = 'GBP';
  await select.handlers.change();
  assert.deepEqual([ctx.state.user.currency, ctx.saves], ['JPY', 1]);
});

test('U-42: «Empezar vacío» respeta la moneda elegida', async () => {
  const { createWelcome } = await import('../../js/data/welcome.mjs');
  const { $, ctx } = open(() => answer(200, {}));
  createWelcome(ctx).bind();
  $('wCurrency').value = 'GBP';
  $('btnSkipWelcome').click();
  assert.deepEqual([ctx.state.user.currency, ctx.saves], ['GBP', 1]);
});

test('U-48: cada sesión dice desde qué navegador y sistema se abrió', async () => {
  const sessions = [
    { id: 'aaaa1111', current: true, device: 'Firefox · Windows', created_at: 1766620800, expires_at: 1769212800 },
    { id: 'bbbb2222', current: false, device: '<b>Safari</b> · iPhone', created_at: 1766620800, expires_at: 1769212800 },
    { id: 'cccc3333', current: false, device: '', created_at: 1766620800, expires_at: 1769212800 }, // de antes de la 2.18.0
  ];
  const { $, ctx, settings } = open(() => answer(200, { sessions }));
  ctx.format = { fmtDate: d => d.toISOString().slice(0, 10) };
  settings.bind();
  await $('btnSessions').click();
  await new Promise(setImmediate);
  const rows = $('sessionsList').innerHTML.split('<div class="acc-row">').slice(1);
  assert.match(rows[0], /Firefox · Windows[\s\S]*Este dispositivo ✓/);
  assert.match(rows[1], /&lt;b&gt;Safari&lt;\/b&gt; · iPhone[\s\S]*Abierta el 2025-12-25/);
  assert.match(rows[2], /Dispositivo sin identificar[\s\S]*Abierta el/);
});

test('U-37: la contraseña se puede ver, y al enviar se vuelve a ocultar', async () => {
  const { $, settings, sent } = open(() => answer(200, {}));
  const { bindShowPassword } = await import('../../js/core/util.mjs');
  const box = Object.assign($('pwNewShow'), { dataset: { showPassword: 'pwNew' }, form: { addEventListener(type, fn) { this[type] = fn; } } });
  document.querySelectorAll = sel => (sel === '[data-show-password]' ? [box] : []);
  settings.bind();
  bindShowPassword();
  $('btnPassword').click();
  assert.equal($('pwUser').value, 'a@t.local', 'el gestor no sabe de quién es la contraseña');
  assert.equal($('pwNew').type, 'password');
  box.checked = true;
  box.handlers.change();
  assert.equal($('pwNew').type, 'text');
  box.form.submit();
  assert.deepEqual([$('pwNew').type, box.checked], ['password', false]);
  $('pwCurrent').value = 'secreta123';
  $('pwNew').value = 'nueva4567';
  await submit($, 'passwordForm');
  assert.deepEqual([sent.at(-1).url, JSON.parse(sent.at(-1).body)], ['/api/password', { current: 'secreta123', new: 'nueva4567' }]);
});

test('U-86: con la red lenta, otro Intro no envía dos veces la contraseña', async () => {
  const waiting = [];
  const { $, ctx, sent, settings } = open(() => new Promise(done => waiting.push(done)));
  settings.bind();
  const first = submit($, 'passwordForm');
  submit($, 'passwordForm');
  assert.equal(sent.length, 1);
  assert.equal($('passwordForm').attributes['aria-busy'], 'true');
  waiting[0](answer(403, { error: 'La contraseña actual no es correcta.' }));
  await first;
  assert.match($('pwError').textContent, /no es correcta/);
  assert.equal($('passwordForm').attributes['aria-busy'], undefined);
  const second = submit($, 'passwordForm');
  waiting[1](answer(200, { ok: true }));
  await second;
  assert.deepEqual([sent.length, ctx.alerts.length], [2, 1]);
});

/** «Cambiar correo» con lo que se va contestando a cada pregunta y lo que responde el servidor. */
async function changeEmail(answers, replies, user = {}) {
  const all = open(() => { const [status, body] = replies.shift(); return answer(status, body); });
  const { $, ctx, settings } = all;
  const asked = [];
  Object.assign(ctx.currentUser, user);
  ctx.store.rememberSession = () => { ctx.stored = ctx.currentUser.email; };
  ctx.endSession = () => { ctx.ended = (ctx.ended || 0) + 1; };
  ctx.showPrompt = async (message, opts) => { asked.push({ message, ...opts }); return answers.shift(); };
  settings.bind();
  await $('btnEmail').click();
  assert.deepEqual([answers, replies], [[], []], 'queda algo por preguntar o por enviar');
  return { ...all, asked, bodies: all.sent.map(s => [s.url, JSON.parse(s.body)]) };
}
const NEW = { id: 1, name: 'contable', email: 'nueva@t.local' };

test('N-12: con correo, el código que llega a la dirección nueva', async () => {
  const { ctx, asked, bodies, remembered, painted } = await changeEmail(
    [' Nueva@t.local ', { value: 'clave', code: '123456' }, '000000', '654321'],
    [[202, { ticket: 'permiso' }], [403, { error: 'Ese no es el código que te hemos enviado.', code: 'mail_code' }], [200, { user: NEW }]],
    { second_factor: true });
  assert.deepEqual(bodies, [
    ['/api/email', { current: 'clave', code: '123456', email: 'Nueva@t.local' }],
    ['/api/email/confirm', { ticket: 'permiso', code: '000000' }],
    ['/api/email/confirm', { ticket: 'permiso', code: '654321' }]]);
  assert.match(asked[0].message, /Ahora es a@t\.local/);
  assert.deepEqual([asked[0].type, asked[0].autocomplete, asked[1].code], ['email', 'email', true]);
  assert.match(asked[2].message, /un código a Nueva@t\.local.*caduca en 1 hora/);
  assert.deepEqual([asked[2].inputmode, asked[2].autocomplete, asked[2].error, asked[3].error],
    ['numeric', 'one-time-code', '', 'Ese no es el código que te hemos enviado.']);
  // La cabecera, los accesos de la pantalla de entrar y la copia sin conexión.
  assert.deepEqual([ctx.currentUser.email, remembered, ctx.stored, painted], ['nueva@t.local', [NEW], 'nueva@t.local', ['contable']]);
  assert.match(ctx.alerts.at(-1).message, /entra con nueva@t\.local/);
});

test('N-12: una errata se corrige sin volver a empezar, y sin pedir la contraseña para nada', async () => {
  const { ctx, asked } = await changeEmail(['sin-arroba', 'otra@t.local', 'clave', 'nueva@t.local', 'clave'],
    [[409, { error: 'Ese correo ya es de otra cuenta de este servidor.' }], [200, { user: NEW }]]);
  assert.deepEqual(asked.map(a => a.error), ['', 'Correo electrónico no válido.', '', 'Ese correo ya es de otra cuenta de este servidor.', '']);
  assert.deepEqual([asked[1].value, asked[3].value], ['sin-arroba', 'otra@t.local'], 'lo escrito sigue ahí');
  assert.equal(ctx.currentUser.email, 'nueva@t.local', 'sin correo en el servidor cambia ya');
});

test('N-12: al cancelar, o si no se puede, no cambia nada', async () => {
  for (const [answers, replies, said] of [
    [[null], [], undefined],
    [['nueva@t.local', null], [], undefined],
    [['nueva@t.local', 'mala'], [[403, { error: 'La contraseña no es correcta.' }]], 'La contraseña no es correcta.'],
    [['nueva@t.local', 'clave', null], [[202, { ticket: 'permiso' }]], undefined],
    [['nueva@t.local', 'clave', '1'], [[202, { ticket: 'permiso' }], [429, { error: 'Demasiados intentos. Espera unos minutos.' }]], 'Demasiados intentos. Espera unos minutos.'],
    [['nueva@t.local', 'clave', '1'], [[202, { ticket: 'permiso' }], [502, {}]], 'Error inesperado.']]) {
    const { ctx, remembered } = await changeEmail(answers, replies);
    assert.deepEqual([ctx.currentUser.email, remembered, ctx.alerts.at(-1)?.message], ['a@t.local', [], said]);
  }
  // Si la sesión caduca entre las dos preguntas, se sale sin más avisos.
  const { ctx: expired } = await changeEmail(['nueva@t.local', 'clave', '123456'], [[202, { ticket: 'permiso' }], [401, {}]]);
  assert.deepEqual([expired.ended, expired.alerts], [1, []]);
  const { $, ctx, settings } = open(() => { throw new TypeError('red'); });
  ctx.answers.prompt = 'nueva@t.local';
  settings.bind();
  await $('btnEmail').click();
  assert.match(ctx.alerts.at(-1).message, /^Sin conexión con el servidor/);
});

test('U-50: apagar la búsqueda de actualizaciones se explica; si no se guarda, la casilla no miente', async () => {
  let reply = () => answer(200, {});
  const { $, ctx, sent, settings } = open(() => reply());
  settings.bind();
  const box = $('updatesToggle');
  const change = checked => { box.checked = checked; return box.handlers.change({ target: box }); };
  ctx.answers.confirm = false;
  await change(false);
  assert.deepEqual([box.checked, sent.length], [true, 0]);
  assert.match(ctx.confirms[0].message, /correcciones de seguridad/);
  ctx.answers.confirm = true;
  await change(false);
  assert.deepEqual([box.checked, sent[0].url, sent[0].method, sent[0].body], [false, '/api/updates', 'PUT', '{"enabled":false}']);
  await change(true); // volver a encenderla no necesita explicación
  assert.deepEqual([box.checked, sent[1].body, ctx.confirms.length], [true, '{"enabled":true}', 2]);
  for (const failure of [() => answer(500, {}), () => { throw new TypeError('red'); }]) {
    reply = failure;
    await change(false);
    assert.equal(box.checked, true);
    assert.match(ctx.alerts.pop().message, /No se ha podido guardar el ajuste/);
  }
  let ended = 0;
  ctx.endSession = () => { ended++; };
  reply = () => answer(401, {});
  await change(false);
  assert.deepEqual([ended, ctx.alerts.length], [1, 0]);
});

test('U-27: Escape en la bienvenida equivale a «Empezar vacío»', async () => {
  const { createWelcome } = await import('../../js/data/welcome.mjs');
  const { $, ctx } = open(() => answer(200, {}));
  ctx.state.user.name = '';
  let closed = 0;
  ctx.closeModal = () => { closed++; };
  createWelcome(ctx).bind();
  $('welcomeModal').handlers.keydown({ key: 'Enter' });
  assert.equal(closed, 0);
  $('welcomeModal').handlers.keydown({ key: 'Escape' });
  assert.equal(closed, 1);
  assert.equal(ctx.state.user.name, 'contable');
});
