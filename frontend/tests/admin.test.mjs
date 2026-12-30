// Panel «Administrar cuentas» (N-21, N-22). Lo que se permite lo decide el servidor: se prueba en
// backend/tests/test_admin.py.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx } from './fake-dom.mjs';

const { createAdmin } = await import('../../js/ui/admin.mjs');
const { createAuth } = await import('../../js/auth.mjs');
const { createStore } = await import('../../js/core/store.mjs');
const { snapshotSize } = await import('../../js/data/history.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');
const { readFileSync } = await import('node:fs');

globalThis.navigator ??= {}; // Node 20 no lo define
const disk = new Map();
globalThis.localStorage = { getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k) };
const settle = () => new Promise(r => setTimeout(r, 5));
const ANA = { id: 1, name: 'Ana', email: 'ana@t.local', admin: true };
const account = (id, more) => ({ id, name: 'N' + id, email: `n${id}@t.local`, admin: false, first: false,
  second_factor: false, suspended: 0, book_bytes: 2048, history_bytes: 0, ...more });
const FIRST = account(1, { name: 'Ana', email: 'ana@t.local', admin: true, first: true });
const page = (accounts, more) => [200, { accounts, next: null, book_max: 0, ...more }];
const LIST = '/api/admin/accounts';
/** Los nombres van aislados dentro de las frases (S-78). */
const plain = text => text.replace(/[\u2068\u2069]/g, '');

/** El panel abierto con un servidor de mentira: `answer(camino, cuerpo)` da [estado, cuerpo],
 *  o solo el estado si no responde la aplicación, o lanza un error, como si no hubiera red. */
async function setup(answer, user = ANA, server = {}) {
  const { $ } = installDom();
  for (const id of ['adminModal', 'adminLinkModal']) $(id).hidden = true;
  const calls = [], prompts = [], painted = [];
  const escape = new Map();
  const ctx = makeCtx({}, {
    currentUser: { ...user }, ended: [], server,
    endSession: keep => ctx.ended.push(keep),
    auth: { paintAccount: u => painted.push({ ...u }) },
    dialogs: { guardModal: (modal, dirty, close) => escape.set(modal, close), registerModal() {} },
    showPrompt: async (message, opts) => { prompts.push({ message, ...opts }); return opts.code ? { value: 'clave', code: '123456' } : 'clave'; },
  });
  globalThis.fetch = async (path, opts = {}) => {
    const body = opts.body && JSON.parse(opts.body);
    calls.push([opts.method || 'GET', path, body]);
    const [status, data] = await answer(path, body);
    return { ok: status < 400, status, json: async () => { if (!data) throw new SyntaxError('no es JSON'); return data; } };
  };
  const admin = createAdmin(ctx);
  admin.bind();
  $('btnAdmin').click();
  await settle();
  /** Pulsa un botón de la fila de esa cuenta. */
  const press = async (id, what) => {
    const button = { dataset: { admin: what }, closest: sel => (sel === '[data-admin]' ? button : { dataset: { account: String(id) } }) };
    await $('adminList').handlers.click({ target: button });
    await settle();
  };
  const row = id => $('adminList').innerHTML.split('<div class="acc-row"').find(html => html.includes(`data-account="${id}"`));
  return { $, ctx, admin, calls, prompts, painted, press, row, escape };
}

test('la opción solo sale en el menú de quien administra, y se va al salir', () => {
  const { $ } = installDom();
  const auth = createAuth(makeCtx({}, { dialogs: { registerModal() {}, guardModal() {}, authOverlay: $('authOverlay') } }));
  const shown = user => { auth.paintAccount(user); return !$('btnAdmin').hidden; };
  assert.deepEqual([ANA, { ...ANA, admin: undefined }, null].map(shown), [true, false, false]);
  assert.match(readFileSync(new URL('../../index.html', import.meta.url), 'utf8'), /id="btnAdmin" type="button" hidden>/);
});

test('cada fila dice de quién es, qué es y cuánto ocupa, y sus botones', async () => {
  const { $, row, calls } = await setup(() => page([FIRST,
    account(2, { name: '<b>Luis</b>', email: '"l"@t.local', second_factor: true, book_bytes: 1536 * 1024, history_bytes: 700 }),
    account(3, { name: '', admin: true })], { book_max: 5 * 1024 * 1024 }));
  assert.deepEqual(calls, [['POST', LIST, { q: '', after: 0 }]]);
  const buttons = id => [...row(id).matchAll(/data-admin="([^"]+)" aria-describedby="adminWho(\d+)">([^<]+)</g)].map(m => m.slice(1));
  assert.match(row(1), /<strong><bdi>Ana<\/bdi> \(tú\)<\/strong> <span class="badge">Administradora \(primera cuenta\)<\/span>/);
  assert.deepEqual(buttons(1), [['reset', '1', 'Restablecer contraseña']], 'a la primera no se le quita el rol');
  assert.match(row(2), /<bdi>&lt;b&gt;Luis&lt;\/b&gt;<\/bdi><\/strong> <span class="badge">Normal<\/span><br \/><bdi>&quot;l&quot;@t\.local<\/bdi>/);
  assert.match(row(2), /Libro: 1,5 MB de 5,0 MB · Historial: 700 B · Con verificación en dos pasos/);
  assert.deepEqual(buttons(2), [['role', '2', 'Hacer administradora'], ['reset', '2', 'Restablecer contraseña'],
    ['second-factor-off', '2', 'Quitar la verificación'], ['suspend', '2', 'Suspender'], ['delete', '2', 'Eliminar']]);
  // Sin nombre, el correo hace de nombre y sale una vez.
  assert.equal(row(3).split('n3@t.local').length, 2);
  assert.match(row(3), /<span class="badge">Administradora<\/span>/);
  assert.match(row(3), /Sin verificación en dos pasos/);
  assert.deepEqual(buttons(3).map(b => b[2]), ['Hacer normal', 'Restablecer contraseña'], 'a quien administra no se le suspende ni se le elimina');
  assert.equal($('btnAdminMore').hidden, true);
  assert.equal($('adminStatus').textContent, 'Cuentas encontradas: 3', 'ya no dice «Cargando…»');
});

test('sin límite de espacio no se inventa uno', async () => {
  const { row } = await setup(() => page([FIRST]));
  assert.match(row(1), /Libro: 2 KB · Historial: 0 B/);
});

test('«Ver más» añade las siguientes y no repite ninguna', async () => {
  const { $, calls } = await setup((path, body) => (body.after === 20 ? page([account(21)])
    : page(Array.from({ length: 20 }, (_, i) => account(i + 1)), { next: 20 })));
  assert.equal($('btnAdminMore').hidden, false);
  // Dos pulsaciones seguidas son dos peticiones, pero una sola tanda en la lista.
  $('btnAdminMore').click();
  $('btnAdminMore').click();
  await settle();
  assert.deepEqual(calls.map(c => c[2].after), [0, 20, 20]);
  const ids = [...$('adminList').innerHTML.matchAll(/data-account="(\d+)"/g)].map(m => Number(m[1]));
  assert.deepEqual(ids, Array.from({ length: 21 }, (_, i) => i + 1));
  assert.equal($('btnAdminMore').hidden, true);
});

test('al cerrar no queda nada de los demás, ni lo que llegue tarde', async () => {
  let release;
  const { $, escape } = await setup(() => new Promise(r => { release = () => r(page([FIRST])); }));
  assert.equal($('adminStatus').textContent, 'Cargando…');
  escape.get($('adminModal'))();
  release();
  await settle();
  assert.deepEqual([$('adminModal').hidden, $('adminList').innerHTML, $('adminStatus').textContent], [true, '', '']);
});

test('al terminar la sesión tampoco', async () => {
  const { $, ctx, admin } = await setup(() => page([FIRST]));
  assert.notEqual($('adminList').innerHTML, '');
  $('adminLink').value = 'https://libro.example/#reset=abc';
  const quiet = new Proxy({}, { get: () => () => {} });
  createAuth(Object.assign(ctx, { admin, sync: quiet, telemetry: quiet, history: quiet, csv: quiet, views: new Proxy({}, { get: () => quiet }),
    dialogs: { ...ctx.dialogs, closeAll() {}, authOverlay: $('authOverlay') }, store: createStore({ baseAccounts: [], newId: ctx.uid }) })).endSession();
  assert.deepEqual([$('adminList').innerHTML, $('adminLink').value, $('adminModal').hidden], ['', '', true]);
});

test('el rol: explica lo que supone, pide tu contraseña y cambia la fila', async () => {
  const { ctx, calls, prompts, press, row } = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, account(2)]) : [200, { ok: true }]));
  await press(2, 'role');
  assert.match(prompts[0].message, /^\u2068N2\u2069 podrá hacer lo mismo que tú aquí/);
  assert.deepEqual([prompts[0].title, prompts[0].ok, prompts[0].label], ['Hacer administradora', 'Hacer administradora', 'Tu contraseña']);
  assert.deepEqual(calls[1], ['POST', '/api/admin/accounts/2/role', { current: 'clave', admin: true }]);
  assert.match(row(2), /Administradora<\/span>/);
  await press(2, 'role');
  assert.match(plain(prompts[1].message), /^N2 dejará de poder administrar cuentas/);
  assert.deepEqual(calls[2][2], { current: 'clave', admin: false });
  assert.match(row(2), /Normal<\/span>/);
  assert.deepEqual(ctx.alerts.map(a => plain(a.message)), ['N2 ya puede administrar cuentas.', 'N2 ya no puede administrar cuentas.']);
  assert.deepEqual(ctx.tracked, [], 'no envía telemetría');
});

test('quien se quita el rol a sí mismo sale del panel y pierde la opción', async () => {
  const luis = account(2, { name: 'Luis', admin: true });
  const { $, ctx, prompts, painted, press } = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, luis]) : [200, { ok: true }]), { ...ANA, id: 2 });
  await press(2, 'role');
  assert.match(prompts[0].message, /^Dejarás de poder administrar cuentas/);
  assert.equal($('adminModal').hidden, true);
  assert.equal(painted[0].admin, undefined);
  assert.deepEqual(ctx.alerts.map(a => a.message), ['Tu cuenta ya no es administradora.']);
});

test('con la verificación en dos pasos, también el código', async () => {
  const { calls, press } = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, account(2)]) : [200, { ok: true }]), { ...ANA, second_factor: true });
  await press(2, 'role');
  assert.deepEqual(calls[1][2], { current: 'clave', code: '123456', admin: true });
});

test('restablecer: con correo se dice adónde ha ido y sin él se enseña el enlace', async () => {
  const link = 'https://libro.example/#reset=abc';
  let answer = [200, { sent: true }];
  const { $, ctx, press, escape } = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, account(2)]) : answer));
  await press(2, 'reset');
  assert.deepEqual(ctx.alerts.map(a => plain(a.message)), ['Enlace enviado a n2@t.local.']);
  assert.equal($('adminLinkModal').hidden, true);
  answer = [200, { link, expires_at: new Date(2026, 11, 29, 14, 30).getTime() / 1000 }];
  await press(2, 'reset');
  assert.deepEqual([$('adminLinkModal').hidden, $('adminLink').value, ctx.alerts.length], [false, link, 1]);
  assert.match(plain($('adminLinkHelp').textContent), /a N2, y a nadie más.*caduca el 29\/12\/26, 14:30\.$/);
  escape.get($('adminLinkModal'))();
  assert.deepEqual([$('adminLinkModal').hidden, $('adminLink').value, $('adminModal').hidden], [true, '', false]);
});

test('quitar la verificación: a otra persona y a uno mismo', async () => {
  const { ctx, prompts, press, row } = await setup(path => (path === '/api/admin/accounts'
    ? page([{ ...FIRST, second_factor: true }, account(2, { second_factor: true })]) : [200, { ok: true }]), { ...ANA, second_factor: true });
  await press(2, 'second-factor-off');
  assert.deepEqual([prompts[0].title, prompts[0].okClass], ['Quitar la verificación', 'btn danger']);
  assert.doesNotMatch(row(2), /second-factor-off/);
  assert.equal(ctx.currentUser.second_factor, true);
  await press(1, 'second-factor-off');
  assert.equal(ctx.currentUser.second_factor, undefined, 'ya no se le pide el código');
});

test('N-22: suspender y reactivar', async () => {
  const { ctx, calls, prompts, press, row } = await setup(path => (path === LIST ? page([FIRST, account(2, { second_factor: true })]) : [200, { ok: true }]));
  const shown = () => [...row(2).matchAll(/data-admin="([^"]+)"/g)].map(m => m[1]);
  await press(2, 'suspend');
  assert.match(plain(prompts[0].message), /^N2 no podrá entrar y se cerrarán sus sesiones\. Su contabilidad no se toca/);
  assert.deepEqual([prompts[0].title, prompts[0].okClass], ['Suspender', 'btn danger']);
  assert.deepEqual(calls[1], ['POST', LIST + '/2/suspend', { current: 'clave', suspended: true }]);
  assert.match(row(2), /<span class="badge bad">Suspendida<\/span>/);
  assert.deepEqual(shown(), ['suspend', 'delete'], 'lo demás no serviría de nada: no puede entrar');
  await press(2, 'suspend');
  assert.deepEqual([prompts[1].title, prompts[1].okClass, calls[2][2]], ['Reactivar', undefined, { current: 'clave', suspended: false }]);
  assert.match(row(2), /<span class="badge">Normal<\/span>/);
  assert.deepEqual(shown(), ['role', 'reset', 'second-factor-off', 'suspend', 'delete']);
  assert.deepEqual(ctx.alerts.map(a => plain(a.message)), ['N2 ya no puede entrar.', 'N2 ya puede volver a entrar.']);
});

test('N-22: eliminar dice de quién es y que no tiene vuelta atrás, y la cuenta sale de la lista', async () => {
  const { $, ctx, calls, prompts, press, row } = await setup(path => (path === LIST ? page([FIRST, account(2)]) : [200, { ok: true }]));
  ctx.backup.copiesKeep = () => ' Y las copias.';
  let focused = 0;
  $('adminTitle').focus = () => { focused++; };
  await press(2, 'delete');
  assert.match(plain(prompts[0].message), /la cuenta de N2 \(n2@t\.local\) y toda su contabilidad\. No se puede deshacer\..* Y las copias\.$/);
  assert.deepEqual([prompts[0].title, prompts[0].okClass], ['Eliminar cuenta', 'btn danger']);
  assert.deepEqual(calls[1], ['POST', LIST + '/2/delete', { current: 'clave' }]);
  assert.equal(row(2), undefined);
  assert.equal(focused, 1, 'el botón que tenía el foco ya no está');
  assert.deepEqual(ctx.alerts.map(a => plain(a.message)), ['La cuenta de N2 se ha eliminado.']);
});

test('N-22: buscar por nombre o correo', async () => {
  const everyone = Array.from({ length: 20 }, (_, i) => account(i + 1));
  let answer = (path, { q, after }) => (!q ? page(everyone, { next: 20 }) : after ? page([account(40)]) : page([account(30)], { next: 30 }));
  const { $, calls, escape } = await setup((path, body) => answer(path, body));
  const box = $('adminSearch');
  const ids = () => [...$('adminList').innerHTML.matchAll(/data-account="(\d+)"/g)].map(m => Number(m[1]));
  const type = async (text, enter) => {
    box.value = text;
    box.handlers.input();
    if (enter) box.handlers.keydown({ key: 'Enter' });
    await settle();
  };
  // Escribir no pide nada hasta que se para; Intro, al momento. Lo que se busca no va en la dirección.
  await type('m');
  await type(' maría ');
  assert.equal(calls.length, 1);
  await type(' maría ', true);
  assert.deepEqual(calls.slice(1), [['POST', LIST, { q: 'maría', after: 0 }]]);
  assert.deepEqual([ids(), $('adminStatus').textContent, $('btnAdminMore').hidden], [[30], 'Cuentas encontradas: 1+', false]);
  $('btnAdminMore').click();
  await settle();
  assert.deepEqual([calls.at(-1)[2], ids(), $('adminStatus').textContent], [{ q: 'maría', after: 30 }, [30, 40], 'Cuentas encontradas: 2']);
  await new Promise(r => setTimeout(r, 320));
  assert.equal(calls.length, 3, 'Intro ya lo había pedido');
  // Sin red se queda la lista que había; al buscar otra vez no se mezclan.
  answer = () => { throw new Error('sin red'); };
  await type('x', true);
  assert.deepEqual([ids(), $('adminError').textContent], [[30, 40], 'Sin conexión con el servidor. Inténtalo de nuevo.']);
  answer = () => page([]);
  await type('x', true);
  assert.deepEqual([ids(), $('adminStatus').textContent, $('adminError').textContent],
    [[], 'Ninguna cuenta tiene eso en el nombre ni en el correo.', '']);
  answer = () => page([FIRST]);
  await type('', true);
  assert.deepEqual([ids(), $('adminStatus').textContent], [[1], 'Cuentas encontradas: 1']);
  // Al cerrar no queda lo que se buscaba, ni se pide lo que estaba a medio escribir.
  const before = calls.length;
  await type('eva');
  escape.get($('adminModal'))();
  assert.equal(box.value, '');
  await new Promise(r => setTimeout(r, 320));
  assert.equal(calls.length, before);
});

test('U-91: cuántas hay, antes de la lista; los errores, con los botones que no se mueven', async () => {
  const { $ } = await setup(() => page([FIRST, account(2)], { next: 2 }));
  assert.equal($('adminStatus').textContent, 'Cuentas encontradas: 2+');
  const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
  const [status, list, actions, error] = ['id="adminStatus"', 'id="adminList"', 'class="modal-actions"', 'id="adminError"']
    .map(what => html.indexOf(what, html.indexOf('id="adminModal"')));
  assert.ok(status < list && list < actions && actions < error);
});

test('N-11: el panel dice si se avisa por correo a su titular', async () => {
  for (const [server, text] of [[{ mail: true }, /se le avisa por correo/], [{ mail: false }, /no puede enviar correos.*avísala tú/]]) {
    const { $ } = await setup(() => page([FIRST]), ANA, server);
    assert.match($('adminMail').textContent, text);
  }
});

test('si no se puede, se dice por qué y no cambia nada', async () => {
  let answer;
  const { $, ctx, press, row } = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, account(2), account(3)]) : answer()));
  const before = $('adminList').innerHTML;
  for (const [reply, said] of [
    [() => [403, { error: 'La contraseña no es correcta.' }], 'La contraseña no es correcta.'],
    [() => [502], 'Error inesperado.'],
    [() => { throw new Error('sin red'); }, 'Sin conexión con el servidor. Inténtalo de nuevo.']]) {
    answer = reply;
    await press(2, 'role');
    assert.equal(ctx.alerts.at(-1).message, said);
    assert.equal($('adminList').innerHTML, before);
  }
  // Una cuenta que ya no existe sale de la lista.
  answer = () => [404, { error: 'Esa cuenta ya no existe.' }];
  await press(2, 'reset');
  assert.equal(ctx.alerts.at(-1).message, 'Esa cuenta ya no existe.');
  assert.deepEqual([row(2), typeof row(3), $('adminStatus').textContent], [undefined, 'string', 'Cuentas encontradas: 2']);
  // Si le han quitado el rol entretanto, se cierra; si ha terminado la sesión, se sale.
  answer = () => [403, { error: 'Solo para administradores.', code: 'admin' }];
  await press(3, 'role');
  assert.deepEqual([$('adminModal').hidden, ctx.alerts.at(-1).message, ctx.currentUser.admin], [true, 'Tu cuenta ya no es administradora.', undefined]);
  const other = await setup(path => (path === '/api/admin/accounts' ? page([FIRST, account(2)]) : [401, {}]));
  await other.press(2, 'role');
  assert.deepEqual([other.ctx.ended, other.ctx.alerts], [[true], []]);
});

test('si se cancela la pregunta no se envía nada', async () => {
  const { ctx, calls, press } = await setup(() => page([FIRST, account(2)]));
  ctx.showPrompt = async () => null;
  await press(2, 'role');
  assert.equal(calls.length, 1);
  assert.deepEqual(ctx.alerts, []);
});

test('sin lista se dice qué pasa', async () => {
  for (const [answer, said] of [
    [() => { throw new Error('sin red'); }, 'Sin conexión con el servidor. Inténtalo de nuevo.'],
    [() => [500, { error: 'Error interno.' }], 'Error interno.'], [() => [502], 'Error inesperado.']]) {
    const { $ } = await setup(answer);
    assert.deepEqual([$('adminError').textContent, $('adminStatus').textContent, $('adminList').innerHTML], [said, '', '']);
  }
  const { ctx } = await setup(() => [401, {}]);
  assert.deepEqual(ctx.ended, [true]);
});

test('sin conexión, quien administra conserva la opción para cuando vuelva', () => {
  const store = createStore({ baseAccounts: [], newId: () => 'x' });
  for (const [user, admin] of [[ANA, true], [{ id: 2, name: 'Luis', email: 'l@t.local' }, undefined]]) {
    store.currentUser = user;
    store.rememberSession();
    store.persist();
    assert.equal(store.offlineUser().admin, admin);
  }
});

test('U-81: los tamaños, con las unidades de cada idioma', () => {
  const sizes = lang => {
    useTable(lang, lang === 'es' ? {} : JSON.parse(readFileSync(new URL(`../../js/i18n/${lang}.json`, import.meta.url), 'utf8')));
    return [500, 2048, 1536 * 1024].map(snapshotSize);
  };
  assert.deepEqual(sizes('fr'), ['500 o', '2 Ko', '1,5 Mo']);
  assert.deepEqual(sizes('ru'), ['500 Б', '2 КБ', '1,5 МБ']);
  assert.deepEqual(sizes('es'), ['500 B', '2 KB', '1,5 MB']);
});
