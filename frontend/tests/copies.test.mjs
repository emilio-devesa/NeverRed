// Copias automáticas de la app de escritorio (N-23). Las hace el servidor: se prueban en
// backend/tests/test_backup.py y test_operacion.py.
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, submit } from './fake-dom.mjs';

const { createCopies } = await import('../../js/data/copies.mjs');

globalThis.navigator ??= {}; // Node 20 no lo define
const ANA = { id: 1, name: 'Ana', email: 'ana@t.local', admin: true };
const WHEN = new Date(2026, 11, 30, 10, 15).getTime() / 1000;
const OK = { enabled: true, folder: '', path: '/datos/backups', last: WHEN, problem: '' };
const settle = () => new Promise(r => setImmediate(r));

/** `answer(método, cuerpo)` da [estado, cuerpo], o lanza un error, como si no hubiera red. */
function setup(answer, user = ANA, server = { copies: true }) {
  const { $ } = installDom();
  $('copiesModal').hidden = true;
  const calls = [], prompts = [];
  const ctx = makeCtx({}, {
    currentUser: { ...user }, server, ended: 0, endSession() { ctx.ended++; },
    showPrompt: async (message, opts) => { prompts.push({ message, ...opts }); return ctx.answers.prompt === undefined ? 'clave' : ctx.answers.prompt; },
  });
  globalThis.fetch = async (path, opts = {}) => {
    const body = opts.body && JSON.parse(opts.body);
    calls.push([opts.method || 'GET', path, body]);
    const [status, data] = answer(opts.method || 'GET', body);
    return { ok: status < 400, status, json: async () => data };
  };
  const copies = createCopies(ctx);
  copies.bind();
  return { $, ctx, copies, calls, prompts };
}
const status = $ => $('copiesStatus').textContent;

test('el diálogo dice cómo están, dónde y si algo va mal', async () => {
  let now = OK;
  const { $, calls } = setup(() => [200, now]);
  await $('btnCopies').click();
  assert.deepEqual(calls, [['GET', '/api/backups', undefined]]);
  assert.deepEqual([$('copiesModal').hidden, $('copiesOn').checked, $('copiesFolder').value, $('copiesFolder').disabled], [false, true, '', false]);
  assert.equal(status($), 'Última copia: 30/12/26, 10:15, en /datos/backups');
  for (const [change, text] of [
    [{ last: 0 }, 'Aún no hay ninguna copia.'],
    [{ problem: 'missing', last: 0, folder: '/disco' }, 'No se encuentra la carpeta de las copias, así que no se están haciendo. Si está en otro disco, conéctalo; si no, elige otra.'],
    [{ problem: 'failed' }, 'La última copia no se ha podido hacer. Comprueba que hay sitio y que se puede escribir en la carpeta. Última copia: 30/12/26, 10:15, en /datos/backups'],
    [{ enabled: false, last: 0 }, 'Están apagadas.'],
    [{ enabled: false }, 'Están apagadas. Última copia: 30/12/26, 10:15, en /datos/backups']]) {
    now = { ...OK, ...change };
    await $('btnCopies').click();
    assert.equal(status($), text);
  }
  assert.equal($('copiesFolder').disabled, true, 'apagadas, no hay carpeta que elegir');
  $('copiesOn').checked = true;
  $('copiesOn').handlers.change();
  assert.equal($('copiesFolder').disabled, false);
});

test('elegir otra carpeta pide la contraseña y dice dónde siguen las de antes', async () => {
  const other = { ...OK, folder: '/disco', path: '/disco/NeverRed-equipo-1a2b' };
  const { $, ctx, calls, prompts } = setup(method => [200, method === 'PUT' ? other : OK]);
  await $('btnCopies').click();
  $('copiesFolder').value = ' /disco ';
  await submit($, 'copiesForm');
  assert.deepEqual(calls[1], ['PUT', '/api/backups', { current: 'clave', enabled: true, folder: '/disco' }]);
  assert.match(prompts[0].message, /una copia ahora mismo/);
  assert.match(status($), /en \/disco\/NeverRed-equipo-1a2b$/);
  assert.deepEqual(ctx.alerts.map(a => a.message), ['Las copias que ya había siguen en /datos/backups. Si no las quieres, bórralas tú.']);
  assert.equal($('copiesModal').hidden, false);
  await submit($, 'copiesForm'); // sin cambiar la carpeta no hay nada que contar
  assert.equal(ctx.alerts.length, 1);
  const none = setup(method => [200, method === 'PUT' ? other : { ...OK, last: 0 }]);
  await none.$('btnCopies').click();
  await submit(none.$, 'copiesForm');
  assert.deepEqual(none.ctx.alerts, [], 'antes no había ninguna');
});

test('apagarlas avisa de lo que se pierde', async () => {
  const { $, calls, prompts } = setup((method, body) => [200, { ...OK, enabled: !body || body.enabled }]);
  await $('btnCopies').click();
  $('copiesOn').checked = false;
  await submit($, 'copiesForm');
  assert.match(prompts[0].message, /solo tendrás lo que hayas exportado tú/);
  assert.deepEqual([prompts[0].ok, prompts[0].okClass, calls[1][2].enabled], ['Apagar las copias', 'btn danger', false]);
  assert.match(status($), /^Están apagadas\./);
});

test('si no se puede guardar se dice, y lo escrito sigue ahí', async () => {
  let reply = () => [400, { error: 'No se encuentra esa carpeta. Créala antes y escribe su ruta completa.', code: 'folder' }];
  const { $, ctx, calls } = setup(method => (method === 'PUT' ? reply() : [200, OK]));
  await $('btnCopies').click();
  $('copiesFolder').value = '/no-existe';
  let focused = 0;
  $('copiesFolder').focus = () => { focused++; };
  for (const [answer, said] of [[reply, 'No se encuentra esa carpeta. Créala antes y escribe su ruta completa.'],
    [() => [502, {}], 'Error inesperado.'], [() => { throw new TypeError('red'); }, 'Sin conexión con el servidor. Inténtalo de nuevo.']]) {
    reply = answer;
    await submit($, 'copiesForm');
    assert.deepEqual([$('copiesError').textContent, $('copiesFolder').value], [said, '/no-existe']);
  }
  assert.equal(focused, 1, 'el foco solo va a la carpeta si es lo que hay que corregir');
  const before = calls.length;
  ctx.answers.prompt = null; // se cancela la pregunta
  await submit($, 'copiesForm');
  assert.equal(calls.length, before);
  ctx.answers.prompt = 'clave';
  reply = () => [401, {}];
  await submit($, 'copiesForm');
  assert.equal(ctx.ended, 1);
});

test('si no se sabe cómo están, no se enseña un diálogo que no vale', async () => {
  const { $, ctx } = setup(() => [500, {}]);
  await $('btnCopies').click();
  assert.equal($('copiesModal').hidden, true);
  assert.match(ctx.alerts[0].message, /No se ha podido saber/);
});

test('si las copias fallan se dice en Inicio, solo a quien puede arreglarlo', async t => {
  mock.timers.enable({ apis: ['setTimeout'] });
  t.after(() => mock.timers.reset());
  const enter = async (reply, user, server) => {
    const all = setup(reply, user, server);
    all.copies.watch();
    assert.equal(all.$('copiesCard').hidden, true);
    mock.timers.tick(5000);
    await settle();
    return [!all.$('copiesCard').hidden, all.calls.length, all];
  };
  const failed = () => [200, { ...OK, problem: 'failed' }];
  assert.deepEqual((await enter(failed)).slice(0, 2), [true, 1]);
  assert.deepEqual((await enter(() => [200, OK])).slice(0, 2), [false, 1]);
  assert.deepEqual((await enter(() => { throw new TypeError('red'); })).slice(0, 2), [false, 1]);
  assert.deepEqual((await enter(failed, { ...ANA, admin: undefined })).slice(0, 2), [false, 0]);
  assert.deepEqual((await enter(failed, ANA, { backup: 'failed' })).slice(0, 2), [false, 0], 'en un servidor lo vigila su dueño');
  // Al salir no queda ni el aviso ni la ruta, que lleva el nombre de quien usa el equipo.
  const [, , { $, copies }] = await enter(failed);
  await $('btnCopiesFix').click();
  copies.reset();
  assert.deepEqual([$('copiesCard').hidden, status($), $('copiesFolder').value], [true, '', '']);
  // Quien sale antes de que se mire no deja el aviso puesto para el siguiente.
  const late = setup(failed);
  late.copies.watch();
  late.ctx.currentUser = null;
  mock.timers.tick(5000);
  await settle();
  assert.deepEqual([late.$('copiesCard').hidden, late.calls.length], [true, 0]);
  // Ni quien sale mientras se espera la respuesta.
  const slow = setup(failed);
  slow.copies.watch();
  mock.timers.tick(5000);
  slow.ctx.currentUser = null;
  await settle();
  assert.deepEqual([slow.$('copiesCard').hidden, slow.calls.length], [true, 1]);
});
