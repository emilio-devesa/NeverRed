// Diálogos simultáneos, Escape y acciones que fallan (D-69, D-70 y U-12).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { installDom, makeCtx, account, line, submit } from './fake-dom.mjs';

const { createDialogs } = await import('../../js/ui/dialogs.mjs');
const { createSettings } = await import('../../js/ui/settings.mjs');
const { createToolsView } = await import('../../js/views/tools.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAuth } = await import('../../js/auth.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');

function open() {
  const { $ } = installDom();
  const keys = [];
  document.addEventListener = (type, fn) => { if (type === 'keydown') keys.push(fn); };
  document.activeElement = document.body = { isConnected: false };
  const all = ['entryModal', 'csvModal', 'msgModal', 'confirmModal', 'promptModal'].map(id => {
    const el = $(id); el.hidden = true; el.contains = () => false; return el;
  });
  document.querySelectorAll = sel => (sel.startsWith('.modal-backdrop') ? all : []);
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

test('U-40: lo que puede esperar no se abre encima de otro diálogo', async () => {
  const { $, dialogs } = open();
  const tick = () => new Promise(r => setTimeout(r, 1));
  const consent = $('csvModal'); // cualquiera de la lista sirve
  let focused = 0;
  $('consentTitle').focus = () => { focused++; };
  dialogs.openModal($('entryModal'));
  dialogs.openWhenFree(consent, 'consentTitle');
  await tick();
  assert.equal(consent.hidden, true, 'tapa lo que se está escribiendo');
  dialogs.closeModal($('entryModal'));
  const notice = dialogs.showAlert('Guardado'); // quien cierra abre otro: va antes
  await tick();
  assert.equal(consent.hidden, true);
  $('msgOk').click();
  await notice;
  await tick();
  assert.deepEqual([consent.hidden, focused], [false, 1]);
  dialogs.closeModal(consent);
  await tick();
  assert.equal(consent.hidden, true, 'se abre una sola vez');
  // Al cerrar la sesión se olvida: no puede salir sobre el acceso.
  dialogs.openModal($('entryModal'));
  dialogs.openWhenFree(consent, 'consentTitle');
  dialogs.closeAll();
  await tick();
  assert.deepEqual([consent.hidden, focused], [true, 1]);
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
    await submit($, 'resetStepEmail');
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

test('U-32: al caducar la sesión, Mercado no añade un error propio en ningún idioma', async () => {
  for (const [lang, table] of [['es', null], ['en', { 'sesión': 'session' }]]) {
    const { $ } = installDom();
    document.querySelector = () => $('tab');
    useTable(lang, table);
    const ctx = makeCtx();
    createToolsView(ctx).bind();
    globalThis.fetch = async () => ({ ok: false, status: 401, json: async () => ({}) });
    $('marketKeyInput').value = 'CLAVE';
    $('marketSymbol').value = 'AAA';
    for (const id of ['btnMarketKeyDel', 'btnMarketKeySave', 'btnMarketAdd']) await $(id).handlers.click();
    await $('marketList').handlers.click({ target: { dataset: { del: 'AAA' } } });
    useTable('es', null);
    assert.deepEqual([ctx.alerts, $('marketKeyError').textContent, $('marketError').textContent], [[], '', ''], lang);
  }
});

test('N-10: la pregunta puede pedir además un código, y señala cuál de los dos falla', async () => {
  const { $, dialogs } = open();
  const marked = [];
  for (const id of ['promptInput', 'promptCode']) $(id).setAttribute = () => marked.push(id);
  const all = document.querySelectorAll;
  document.querySelectorAll = sel => (sel.includes('"promptError"') ? [$('promptInput'), $('promptCode')] : all(sel));
  const enter = id => $(id).handlers.keydown({ key: 'Enter', target: $(id), preventDefault() {} });
  let focused = '';
  for (const id of ['promptInput', 'promptCode']) $(id).focus = () => { focused = id; };
  let answer = dialogs.showPrompt('¿Borrar?', { code: true });
  assert.deepEqual([$('promptCodeRow').hidden, focused], [false, 'promptInput']);
  $('promptInput').value = 'clave';
  enter('promptInput'); // falta el código: Intro va a su campo en vez de enviar
  assert.deepEqual([focused, $('promptModal').hidden], ['promptCode', false]);
  $('promptCode').value = '123456';
  enter('promptCode');
  assert.deepEqual(await answer, { value: 'clave', code: '123456' });
  answer = dialogs.showPrompt('¿Borrar?', { code: true, value: 'clave', error: 'El código no es correcto.' });
  assert.deepEqual([$('promptError').textContent, focused, $('promptCode').value, marked], ['El código no es correcto.', 'promptCode', '', ['promptCode']]);
  $('promptCancel').click();
  assert.equal(await answer, null);
  // Las demás preguntas siguen dando el texto.
  answer = dialogs.showPrompt('¿Nombre?', { type: 'text' });
  assert.equal($('promptCodeRow').hidden, true);
  $('promptInput').value = 'Ana';
  enter('promptInput');
  assert.equal(await answer, 'Ana');
});

test('U-29: al terminar la sesión no queda nada abierto y lo que no se contestó es un «no»', async () => {
  const { $, dialogs } = open();
  dialogs.openModal($('entryModal'));
  const answers = [dialogs.showConfirm('¿Eliminar?'), dialogs.showPrompt('Contraseña'), dialogs.showAlert('Aviso')];
  dialogs.closeAll();
  assert.deepEqual(await Promise.all(answers), [false, null, undefined]);
  for (const id of ['entryModal', 'msgModal', 'confirmModal', 'promptModal']) assert.equal($(id).hidden, true, id);
  dialogs.showAlert('Tu sesión ha caducado');
  assert.equal($('msgModal').hidden, false, 'el aviso siguiente se queda esperando');
});

test('U-29: sobre el acceso se ven sus diálogos y no los que enseñan datos', () => {
  const css = readFileSync(new URL('../../styles.css', import.meta.url), 'utf8');
  const layer = sel => Number(new RegExp(`(?:^|[,}\\s])${sel}(?:\\s*,[^{}]*)?\\s*\\{[^}]*z-index:\\s*(\\d+)`, 'm').exec(css)[1]);
  const access = layer('\\.auth-overlay');
  for (const id of ['factorModal', 'resetModal', 'msgModal', 'confirmModal', 'promptModal']) assert.ok(layer('#' + id) > access, id);
  assert.ok(layer('\\.modal-backdrop') < access);
  assert.ok(layer('\\.update-notice') > layer('#msgModal'), 'el aviso de versión queda tapado');
});

// U-27: Safari salta botones con Tab, así que la trampa de foco no puede
// esperar a que el foco llegue al último. Se mueve a mano y el fondo es inerte.
function trapDom() {
  const { $ } = installDom();
  const keys = [];
  document.addEventListener = (type, fn) => { if (type === 'keydown') keys.push(fn); };
  const control = (id, extra = {}) => Object.assign($(id), {
    tabIndex: 0, offsetParent: {}, focus() { document.activeElement = this; }, ...extra,
  });
  const inside = [control('entryDesc'), control('oculto', { offsetParent: null }),
    control('roving', { tabIndex: -1 }), control('btnSaveEntry')];
  const entry = $('entryModal'); entry.hidden = true;
  entry.querySelectorAll = () => inside;
  const notice = $('updateNotice'); notice.hidden = true;
  notice.querySelectorAll = () => [control('btnUpdateReload')];
  const background = [$('topbar'), $('main')];
  document.querySelectorAll = sel => (sel.startsWith('body >') ? background
    : sel.includes('.modal-backdrop') ? [entry] : []);
  document.activeElement = document.body = { isConnected: false };
  const dialogs = createDialogs();
  const tab = (shiftKey = false) => {
    let prevented = false;
    keys.forEach(fn => fn({ key: 'Tab', shiftKey, preventDefault() { prevented = true; } }));
    return prevented;
  };
  return { $, dialogs, tab, entry, notice, background };
}

test('U-27: con un diálogo abierto el fondo es inerte y vuelve al cerrarlo', () => {
  const { dialogs, entry, background } = trapDom();
  dialogs.openModal(entry);
  assert.ok(background.every(el => 'inert' in el.attributes));
  dialogs.closeModal(entry);
  assert.ok(background.every(el => !('inert' in el.attributes)));
});

test('U-56: al cerrar un diálogo que se abrió solo, el foco va a la página sin moverla', () => {
  const { $, dialogs } = open();
  const calls = [];
  const watch = id => Object.assign($(id), { isConnected: true, offsetParent: {}, focus: o => calls.push([id, !!(o && o.preventScroll)]) });
  const main = watch('main');
  // Recién creada la cuenta no hay nada enfocado; con la sesión ya iniciada, el foco está en la página.
  // Si lo abre un botón, vuelve a él, y ahí sí se lleva a la vista.
  for (const from of [document.body, main, watch('btnCsv')]) {
    document.activeElement = from;
    dialogs.openModal($('csvModal'));
    document.activeElement = document.body;
    dialogs.closeModal($('csvModal'));
  }
  assert.deepEqual(calls, [['main', true], ['main', true], ['btnCsv', false]]);
});

test('U-27: Tab da la vuelta dentro del diálogo aunque el navegador salte botones', () => {
  const { $, dialogs, tab, entry } = trapDom();
  assert.equal(tab(), false, 'sin diálogo, el Tab es del navegador');
  dialogs.openModal(entry);
  $('entryDesc').focus();
  assert.ok(tab());
  assert.equal(document.activeElement.id, 'btnSaveEntry', 'no salta ocultos ni tabindex=-1');
  tab();
  assert.equal(document.activeElement.id, 'entryDesc', 'no da la vuelta');
  tab(true);
  assert.equal(document.activeElement.id, 'btnSaveEntry', 'Mayúsculas+Tab no da la vuelta');
  document.activeElement = $('fuera');
  tab();
  assert.equal(document.activeElement.id, 'entryDesc', 'el foco perdido no vuelve al diálogo');
});

/** Página en árbol para el recorrido: `[id, …hijos]`. */
function pageDom(tree) {
  const page = trapDom();
  const { $ } = page;
  const build = ([id, ...kids]) => {
    const el = Object.assign($(id), { children: kids.map(build), tabIndex: 0, offsetParent: {}, focus() { document.activeElement = this; } });
    el.contains = other => el === other || el.children.some(k => k.contains(other));
    const all = () => el.children.flatMap(k => [k, ...k.querySelectorAll()]);
    el.querySelectorAll = () => all().filter(k => /^(btn|inp)/.test(k.id));
    el.matches = sel => (id.startsWith('btn') && sel.includes('button')) || (id.startsWith('inp') && sel.includes('input'));
    el.scrollIntoView = () => { el.seen = true; };
    return el;
  };
  document.body = Object.assign(build(tree), { isConnected: false });
  document.activeElement = document.body;
  const inert = () => Object.keys(Object.fromEntries(['topbar', 'btnTab', 'btnOther', 'main', 'viewA', 'btnA', 'btnB', 'list', 'footer', 'entryModal', 'tourCard', 'updateNotice']
    .filter(id => 'inert' in $(id).attributes).map(id => [id, 1])));
  return { ...page, inert };
}
const PAGE = ['body', ['topbar', ['btnTab'], ['btnOther']], ['main', ['viewA', ['btnA'], ['btnB'], ['list', ['inpLimit']]]], ['updateNotice'], ['footer'], ['entryModal'], ['tourCard', ['btnBack'], ['btnNext']]];

test('N-19: el recorrido deja usable solo lo señalado, y un diálogo lo aparta y lo devuelve', () => {
  const { $, dialogs, inert } = pageDom(PAGE);
  dialogs.setSpotlight([$('btnA'), $('tourCard')]);
  assert.deepEqual(inert(), ['topbar', 'btnB', 'list', 'footer', 'entryModal'], 'ni el aviso de versión ni sus antecesores');
  dialogs.openModal($('entryModal'));
  assert.deepEqual(inert(), ['topbar', 'main'], 'el diálogo que se abre no puede estar apagado');
  dialogs.closeModal($('entryModal'));
  assert.deepEqual(inert(), ['topbar', 'btnB', 'list', 'footer', 'entryModal']);
  dialogs.setSpotlight([$('btnTab'), $('tourCard')]); // ahora, algo de la cabecera
  assert.deepEqual(inert(), ['btnOther', 'main', 'footer', 'entryModal']);
  dialogs.setSpotlight(null);
  assert.deepEqual(inert(), [], 'la página se queda bloqueada');
});

test('N-19: Tab va de lo señalado a la ficha y vuelve, aunque sea una pestaña sin elegir', () => {
  const { $, dialogs, tab } = pageDom(PAGE);
  $('btnTab').tabIndex = -1; // las pestañas sin elegir solo se alcanzan con las flechas
  dialogs.setSpotlight([$('btnTab'), $('tourCard')]);
  const order = [];
  for (let i = 0; i < 4; i++) { assert.ok(tab()); order.push(document.activeElement.id); }
  assert.deepEqual(order, ['btnTab', 'btnBack', 'btnNext', 'btnTab']);
  tab(true);
  assert.equal(document.activeElement.id, 'btnNext');
  dialogs.setSpotlight([$('list'), $('tourCard')]);
  tab();
  assert.deepEqual([document.activeElement.id, $('inpLimit').seen, $('btnNext').seen], ['inpLimit', true, undefined], 'en el iPhone, la casilla queda bajo la ficha');
  dialogs.setSpotlight(null);
  assert.equal(tab(), false, 'sin recorrido, el Tab es del navegador');
});

test('U-54: en el iPhone, un diálogo o la ficha del recorrido miden lo que se ve de la ventana', () => {
  const css = readFileSync(new URL('../../styles.css', import.meta.url), 'utf8');
  for (const [name, share] of [['modal', 90], ['tour-card', 60]]) {
    const [, rule] = css.match(new RegExp(`\\n\\.${name} \\{([^}]*)\\}`));
    // Con `vh` cuenta lo que tapa la barra de Safari. Se queda delante, para navegadores sin `dvh`.
    assert.deepEqual(rule.match(/max-height: [^;]+/g), [`max-height: ${share}vh`, `max-height: ${share}dvh`], name);
  }
});

test('U-27: el aviso de actualización entra en el recorrido mientras se ve', () => {
  const { $, dialogs, tab, entry, notice } = trapDom();
  dialogs.openModal(entry);
  notice.hidden = false;
  $('btnSaveEntry').focus();
  tab();
  assert.equal(document.activeElement.id, 'btnUpdateReload');
  tab();
  assert.equal(document.activeElement.id, 'entryDesc');
});
