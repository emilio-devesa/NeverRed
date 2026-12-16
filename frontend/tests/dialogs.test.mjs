// Diálogos simultáneos, Escape y acciones que fallan (D-69, D-70 y U-12).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, account, line } from './fake-dom.mjs';

const { createDialogs } = await import('../../js/ui/dialogs.mjs');
const { createSettings } = await import('../../js/ui/settings.mjs');
const { createToolsView } = await import('../../js/views/tools.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAuth } = await import('../../js/auth.mjs');

function open() {
  const { $ } = installDom();
  const keys = [];
  document.addEventListener = (type, fn) => { if (type === 'keydown') keys.push(fn); };
  document.activeElement = document.body = { isConnected: false };
  const all = ['entryModal', 'csvModal', 'msgModal', 'confirmModal', 'promptModal'].map(id => {
    const el = $(id); el.hidden = true; el.contains = () => false; return el;
  });
  document.querySelectorAll = sel => (sel === '.modal-backdrop' ? all : []);
  const dialogs = createDialogs();
  return { $, dialogs, escape: () => keys.forEach(fn => fn({ key: 'Escape', preventDefault() {} })) };
}

test('D-69: un aviso con una pregunta abierta espera su turno', async () => {
  const { $, dialogs } = open();
  const question = dialogs.showConfirm('¿Seguro?');
  const notice = dialogs.showAlert('Aviso de sincronización');
  const second = dialogs.showConfirm('Otra');
  assert.equal($('confirmModal').hidden, false);
  assert.equal($('msgModal').hidden, true, 'el aviso tapa la pregunta');
  $('confirmOk').click();
  assert.equal(await question, true);
  assert.equal($('msgModal').hidden, false);
  assert.equal($('msgText').textContent, 'Aviso de sincronización');
  $('msgOk').click();
  await notice;
  assert.equal($('confirmText').textContent, 'Otra');
  $('confirmCancel').click();
  assert.equal(await second, false);
  assert.ok($('confirmModal').hidden && $('msgModal').hidden);
});

test('U-12: Escape pregunta si hay cambios y cierra solo el de encima', async () => {
  const { $, dialogs, escape } = open();
  let dirty = true;
  dialogs.registerModal($('entryModal'));
  dialogs.guardModal($('csvModal'), () => dirty);
  dialogs.openModal($('entryModal'));
  dialogs.openModal($('csvModal'));
  escape();
  assert.equal($('csvModal').hidden, false);
  assert.match($('confirmText').textContent, /sin guardar/);
  escape(); // en la pregunta significa «no»
  await null;
  assert.equal($('csvModal').hidden, false, 'se ha descartado sin confirmar');
  escape();
  $('confirmOk').click();
  await new Promise(setImmediate);
  assert.equal($('csvModal').hidden, true);
  assert.equal($('entryModal').hidden, false, 'ha cerrado también el de debajo');
  dirty = false;
  dialogs.openModal($('csvModal'));
  escape();
  assert.equal($('csvModal').hidden, true);
  assert.equal($('confirmModal').hidden, true, 'ha preguntado sin cambios');
});

test('U-12: el asiento solo cuenta como cambiado si se ha tocado', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: [account('a', 'Activo'), account('b', 'Gasto')] });
  let isDirty;
  ctx.dialogs = { guardModal: (_, fn) => { isDirty = fn; } };
  createJournalView(ctx).bind();
  $('btnNewEntry').click();
  assert.equal(isDirty(), false);
  $('entryDesc').value = 'Compra larga';
  assert.equal(isDirty(), true);
});

const FAILURES = [[429, 'Demasiados intentos.'], [500, 'Error interno.'], [0, null]];
const failing = ([status, error]) => async () => {
  if (!status) throw new TypeError('Failed to fetch');
  return { ok: false, status, json: async () => ({ error }) };
};

test('D-70: cerrar las demás sesiones avisa si no se ha hecho', async () => {
  for (const failure of FAILURES) {
    const { $ } = installDom();
    createSettings(makeCtx()).bind();
    globalThis.fetch = failing(failure);
    await $('btnRotateSessions').handlers.click();
    assert.match($('sessionsError').textContent, failure[1] ? new RegExp(failure[1]) : /siguen abiertas/);
  }
});

test('D-70: pedir el enlace no promete un correo que no llegará', async () => {
  globalThis.location = { search: '', hash: '' };
  for (const failure of FAILURES) {
    const { $ } = installDom();
    const ctx = makeCtx();
    ctx.dialogs = { registerModal() {}, authOverlay: $('authOverlay') };
    createAuth(ctx).bind();
    globalThis.fetch = failing(failure);
    await $('btnSendReset').handlers.click();
    assert.match($('resetError').textContent, failure[1] ? new RegExp(failure[1]) : /Sin conexión/);
    assert.doesNotMatch($('resetError').textContent, /recibirás/);
  }
});

test('D-70: Mercado no da por hecho lo que el servidor rechaza', async () => {
  for (const failure of FAILURES) {
    const { $ } = installDom();
    document.querySelector = () => $('tab');
    const ctx = makeCtx();
    const tools = createToolsView(ctx);
    tools.bind();
    const item = symbol => ({ symbol, last: 1, change_pct: 0, trend: 'flat', cached_at: 1 });
    globalThis.fetch = async url => ({ ok: true, status: 200, json: async () => (
      url.endsWith('/status') ? { configured: true } : { tickers: [item('AAA'), item('BBB')] }) });
    await $('tab').handlers.click();
    await new Promise(setImmediate);
    const order = () => [...$('marketList').innerHTML.matchAll(/data-ticker="(\w+)"/g)].map(m => m[1]).join();
    assert.equal(order(), 'AAA,BBB');
    globalThis.fetch = failing(failure);
    const expected = failure[1] ? new RegExp(failure[1]) : /Sin conexión/;
    await $('marketList').handlers.click({ target: { dataset: { move: 'down', sym: 'AAA' } } });
    await new Promise(setImmediate);
    assert.match($('marketError').textContent, expected);
    assert.equal(order(), 'AAA,BBB', 'se ve un orden que no está guardado');
    await $('marketList').handlers.click({ target: { dataset: { del: 'AAA' } } });
    assert.match($('marketError').textContent, /No se ha quitado AAA/);
    assert.equal(order(), 'AAA,BBB');
    await $('btnMarketKeyDel').handlers.click();
    assert.match(ctx.alerts[0].message, expected);
    assert.equal($('marketKeySet').hidden, false, 'dice que ya no hay clave');
  }
});
