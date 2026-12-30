// Plantillas mensuales, presupuestos y cuentas archivadas (D-40, D-44 a D-46).
import { test, mock, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, line, account, NR, submit } from './fake-dom.mjs';

const { createDashboardView } = await import('../../js/views/dashboard.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAccountsView } = await import('../../js/views/accounts.mjs');
const { createWelcome } = await import('../../js/data/welcome.mjs');
const { BASE_ACCOUNTS } = await import('../../js/core/constants.mjs');
const { payloadOf, validateDocument } = await import('../../js/core/document.mjs');
const { createStore } = await import('../../js/core/store.mjs');

const ledger = await import('../../js/views/ledger.mjs');

const setDay = iso => {
  mock.timers.reset();
  mock.timers.enable({ apis: ['Date'], now: new Date(iso + 'T12:00:00') });
};
beforeEach(() => setDay('2026-12-16'));
afterEach(() => mock.timers.reset());

const accounts = () => [account('banco', 'Activo'), account('casa', 'Gasto'), account('comida', 'Gasto')];
const spend = (id, date, amount) => ({ id, n: 1, date, desc: 'Alquiler', lines: [line('casa', amount, 0), line('banco', 0, amount)] });

function open(state) {
  const { $, created } = installDom();
  const ctx = makeCtx({ accounts: accounts(), ...state });
  ctx.views.journal = createJournalView(ctx);
  ctx.views.dashboard = createDashboardView(ctx);
  ctx.views.accounts = createAccountsView(ctx);
  ctx.views.journal.bind();
  ctx.views.accounts.bind();
  return { $, ctx, created };
}
const press = ($, box, dataset) => $(box).handlers.click({ target: { dataset, closest() { return this; } } });

test('D-40: crear la plantilla y generar no duplica el mes de origen', () => {
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)], seq: 2 });
  press($, 'diarioList', { monthly: 'e1' });
  $('btnRunRecurring').click();
  assert.equal(ctx.state.entries.length, 1);
  setDay('2027-01-03');
  $('btnRunRecurring').click();
  $('btnRunRecurring').click();
  assert.deepEqual(ctx.state.entries.map(e => e.date), ['2026-12-02', '2027-01-02']);
});

test('D-40: con el reloj un mes atrás no se repite nada ni se pierde la marca', () => {
  const { $, ctx } = open({
    entries: [spend('e1', '2026-12-02', 700)],
    recurring: [{ id: 'r1', desc: 'Alquiler', day: 2, lastRun: '2026-12', lines: spend('x', '2026-12-02', 700).lines }],
  });
  setDay('2026-11-16');
  $('btnRunRecurring').click();
  assert.equal(ctx.state.entries.length, 1);
  assert.equal(ctx.state.recurring[0].lastRun, '2026-12');
  assert.match(ctx.alerts[0].message, /Nada pendiente/);
});

for (const [spent, limit, warns, text] of [
  [200, 251.57, false, '79\u00a0% usado'], [80, 100, true, '80\u00a0% usado'], [79.99, 100, false, '79\u00a0% usado'],
  [29, 100, false, '29\u00a0% usado'], [100, 100, true, '100\u00a0% usado'], [100.01, 100, true, 'superado'],
]) {
  test(`D-44: ${spent} de ${limit} ${warns ? 'avisa' : 'no avisa'} en las dos pantallas`, () => {
    const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', spent)], budgets: { casa: limit } });
    ctx.views.accounts.renderBudgets();
    ctx.views.dashboard.renderBudgetAlerts();
    const box = $('budgetsBox').innerHTML;
    assert.equal(box.includes('\u26a0\ufe0e'), warns);
    assert.ok(box.includes(text), box);
    assert.equal($('budgetAlertsCard').hidden, !warns);
  });
}

test('D-44: una devolución mayor que el gasto no da un porcentaje negativo', () => {
  assert.deepEqual(NR.budgetStatus(-5, 100), { pct: 0, level: 'ok' });
  assert.deepEqual(NR.budgetStatus(5, 0), { pct: 0, level: 'none' });
  assert.deepEqual(NR.budgetStatus(9999999999999.99, 9999999999999.99), { pct: 100, level: 'warn' });
});

test('D-45: el límite no se redondea: con más de dos decimales se rechaza', () => {
  const { $, ctx } = open({ budgets: { casa: 50 } });
  const write = value => $('budgetsBox').handlers.change({ target: { dataset: { budget: 'casa' }, value, focus() {} } });
  for (const bad of ['12.345', '-3', '1e3', '99999999999999']) {
    write(bad);
    assert.deepEqual(ctx.state.budgets, { casa: 50 }, bad);
  }
  assert.equal(ctx.alerts.length, 4);
  assert.equal(ctx.saves, 0);
  write('12.34');
  assert.deepEqual(ctx.state.budgets, { casa: 12.34 });
  write('');
  assert.deepEqual(ctx.state.budgets, {});
});

test('D-45: al dejar de ser un gasto, la cuenta pierde su presupuesto', async () => {
  const { $, ctx } = open({ budgets: { casa: 50, comida: 20 } });
  const edit = (id, type) => {
    ctx.views.accounts.openAccountModal(id);
    $('accType').value = type;
    return submit($, 'accountForm');
  };
  await edit('comida', 'Gasto');
  assert.deepEqual(ctx.state.budgets, { casa: 50, comida: 20 });
  await edit('casa', 'Activo');
  assert.deepEqual(ctx.state.budgets, { comida: 20 });
});

test('D-107: cambiar el tipo de una cuenta con asientos avisa antes; sin ellos, no', async () => {
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)], budgets: { casa: 50 } });
  const edit = (id, type, name = id) => {
    ctx.views.accounts.openAccountModal(id);
    $('accName').value = name;
    $('accType').value = type;
    return submit($, 'accountForm');
  };
  const before = JSON.stringify(ctx.state);
  ctx.answers.confirm = false;
  await edit('casa', 'Activo');
  assert.equal(JSON.stringify(ctx.state), before, 'cancelar no cambia nada');
  assert.equal($('accountModal').hidden, false, 'se puede corregir lo escrito');
  assert.match(ctx.confirms[0].message, /«casa» tiene 1 asiento\. Si pasa de Gasto a Activo, .*meses anteriores\. El asiento no se modifica\. También se quitará su presupuesto\./);
  ctx.answers.confirm = true;
  await edit('casa', 'Activo');
  assert.deepEqual([ctx.accById('casa').type, ctx.state.budgets, ctx.saves], ['Activo', {}, 1]);
  assert.deepEqual(ctx.state.entries, JSON.parse(before).entries, 'los asientos no se tocan');
  assert.equal(ctx.isBooksBalanced(), true);
  // Ni otro nombre ni una cuenta sin asientos necesitan pregunta.
  await edit('banco', 'Activo', 'Banco nuevo');
  await edit('comida', 'Ingreso');
  assert.deepEqual([ctx.confirms.length, ctx.accById('banco').name, ctx.accById('comida').type], [2, 'Banco nuevo', 'Ingreso']);
  // Con más de uno, en plural; y si no lleva presupuesto, no se menciona.
  ctx.state.entries.push(spend('e2', '2026-12-03', 5));
  await edit('banco', 'Pasivo');
  assert.match(ctx.confirms[2].message, /tiene 2 asientos\..*Los asientos no se modifican\.$/);
});

test('D-107: si la cuenta se borra en otro equipo con la pregunta abierta, se dice', async () => {
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)] });
  ctx.views.accounts.openAccountModal('casa');
  $('accType').value = 'Activo';
  ctx.showConfirm = async () => { ctx.state.accounts = ctx.state.accounts.filter(a => a.id !== 'casa'); return true; };
  await submit($, 'accountForm');
  assert.match($('accError').textContent, /Esta cuenta ya no existe/);
  assert.deepEqual([ctx.saves, ctx.state.accounts.length, $('accountModal').hidden], [0, 2, false]);
});

test('U-43: una cuenta sin código toma el siguiente libre de su tipo', async () => {
  const { $, ctx } = open({ accounts: BASE_ACCOUNTS.map(a => ({ ...a, id: 'c' + a.code, archived: a.code === '604' })) });
  const create = async (type, code = '') => {
    ctx.views.accounts.openAccountModal();
    for (const [id, value] of [['accName', 'Nueva'], ['accType', type], ['accCode', code]]) $(id).value = value;
    await submit($, 'accountForm');
    return ctx.state.accounts.at(-1).code;
  };
  const free = type => { // el primero que no está, contando desde el del plan base
    const used = new Set(ctx.state.accounts.map(a => a.code));
    let n = { Activo: 570, Pasivo: 520, Patrimonio: 101, Ingreso: 700, Gasto: 600 }[type];
    while (used.has(String(n))) n++;
    return String(n);
  };
  for (const type of ['Activo', 'Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto', 'Gasto']) {
    const expected = free(type);
    assert.equal(await create(type), expected, type);
  }
  assert.equal(new Set(ctx.state.accounts.map(a => a.code)).size, ctx.state.accounts.length, 'hay códigos repetidos');
  assert.equal(await create('Gasto', '6290'), '6290', 'el que se escribe manda');
  // Al editar sin tocarlo, la cuenta conserva el suyo; vacío, el primero libre: el suyo.
  ctx.views.accounts.openAccountModal('c600');
  $('accCode').value = '';
  await submit($, 'accountForm');
  assert.equal(ctx.accById('c600').code, '600');
});

test('D-46: archivar y restaurar devuelve la cuenta sin cambiar los totales', async () => {
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)] });
  const totals = JSON.stringify(ctx.typeTotals());
  ctx.views.accounts.render();
  assert.doesNotMatch($('accountsList').innerHTML, /Archivadas/);
  await press($, 'accountsList', { accDel: 'casa' });
  assert.equal(ctx.accById('casa').archived, true);
  ctx.views.accounts.render();
  assert.match($('accountsList').innerHTML, /Archivadas[\s\S]*casa[\s\S]*data-acc-restore="casa"[\s\S]*Restaurar/);
  assert.equal(JSON.stringify(ctx.typeTotals()), totals);
  ctx.views.accounts.renderBudgets();
  assert.doesNotMatch($('budgetsBox').innerHTML, /data-budget="casa"/);

  await press($, 'accountsList', { accRestore: 'casa' });
  assert.equal(ctx.accById('casa').archived, false);
  assert.equal(JSON.stringify(ctx.typeTotals()), totals);
  ctx.views.accounts.renderBudgets();
  assert.match($('budgetsBox').innerHTML, /data-budget="casa"/);
  assert.equal(ctx.saves, 2);
});

test('U-28: el clic sobre el dibujo del icono vale como el del botón', async () => {
  const { $ } = open({});
  $('accountModal').hidden = true;
  const button = { dataset: { accEdit: 'casa' } };
  await $('accountsList').handlers.click({ target: { dataset: {}, closest: sel => (sel === 'button' ? button : null) } });
  assert.equal($('accountModal').hidden, false);
  assert.equal($('accName').value, 'casa');
});

test('D-106: un importe que el navegador no puede leer se señala y no se descarta', () => {
  const { $, ctx } = open({});
  $('btnNewEntry').click();
  const cell = (value, badInput = false) => ({ value, validity: { badInput } });
  const row = (id, debit, credit) => ({ querySelector: () => ({ value: id }), querySelectorAll: () => [debit, credit] });
  // El tercero está mal escrito: el campo llega vacío, con badInput.
  const rows = [row('casa', cell('10'), cell('')), row('banco', cell(''), cell('10')), row('comida', cell('', true), cell(''))];
  $('entryLines').querySelectorAll = sel => (sel === 'tr' ? rows : []);
  $('entryDesc').value = 'Compra';
  submit($, 'entryForm');
  assert.equal(ctx.state.entries.length, 0, 'se ha guardado sin la línea ilegible');
  assert.match($('entryError').textContent, /^Escribe los importes sin separar los miles/);
  rows[2] = row('comida', cell(''), cell('')); // una línea vacía sí se descarta
  submit($, 'entryForm');
  assert.deepEqual(ctx.state.entries[0].lines, [line('casa', 10, 0), line('banco', 0, 10)]);
});

/** Formulario del asiento con las líneas dadas; el fake-dom no interpreta el HTML. */
function fillEntry($, desc, ...lines) {
  const rows = lines.map(([id, debit, credit]) => {
    const select = { value: id, innerHTML: '', setAttribute() {} };
    const cells = [debit, credit].map(value => ({ value: String(value || ''), validity: { badInput: false }, setAttribute() {} }));
    return { select, querySelector: () => select, querySelectorAll: () => cells };
  });
  $('entryLines').querySelectorAll = sel => (sel === 'tr' ? rows : []);
  $('entryDesc').value = desc;
  return rows.map(r => r.select);
}

test('D-125: corregir un asiento no cuenta como crear otro', async () => {
  for (const [isDemo, extra] of [[false, 'hito_primer_asiento'], [true, 'demo_asiento_creado']]) {
    const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)], seq: 2 });
    ctx.isDemo = isDemo;
    await press($, 'diarioList', { edit: 'e1' });
    fillEntry($, 'Alquiler corregido', ['casa', 710, 0], ['banco', 0, 710]);
    submit($, 'entryForm');
    assert.deepEqual([ctx.state.entries.length, ctx.state.entries[0].desc, ctx.saves], [1, 'Alquiler corregido', 1]);
    assert.deepEqual(ctx.tracked, []);
    $('btnNewEntry').click();
    fillEntry($, 'Compra', ['comida', 5, 0], ['banco', 0, 5]);
    submit($, 'entryForm');
    assert.equal(ctx.state.entries.length, 2);
    assert.deepEqual(ctx.tracked.map(([name]) => name), ['asiento_creado', extra]);
  }
});

test('D-105: si el asiento que se edita se ha borrado en otro equipo, se dice y no se pierde', async () => {
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)], seq: 5 });
  await press($, 'diarioList', { edit: 'e1' });
  assert.equal($('entryTitle').textContent, 'Editar asiento');
  $('entryDate').value = '2026-12-02';
  fillEntry($, 'Alquiler', ['casa', 710, 0], ['banco', 0, 710]);
  ctx.state.entries = []; // el libro se ha recargado con el formulario abierto
  submit($, 'entryForm');
  assert.equal(ctx.saves, 0);
  assert.equal($('entryModal').hidden, false, 'se ha cerrado sin guardar');
  assert.match($('entryError').textContent, /ya no existe: se ha borrado desde otro dispositivo/);
  assert.equal($('entryTitle').textContent, 'Nuevo asiento');
  submit($, 'entryForm');
  assert.deepEqual(ctx.state.entries, [{ id: 'nuevo1', n: 5, date: '2026-12-02', desc: 'Alquiler', lines: [line('casa', 710, 0), line('banco', 0, 710)] }]);
});

test('D-105: una cuenta borrada en otro equipo no se cambia por otra ni se descarta su línea', () => {
  const { $, ctx } = open({});
  $('btnNewEntry').click();
  const [first, second] = fillEntry($, 'Compra', ['casa', 10, 0], ['banco', 0, 10]);
  ctx.state.accounts = ctx.state.accounts.filter(a => a.id !== 'casa');
  submit($, 'entryForm');
  assert.match($('entryError').textContent, /Elige una cuenta en cada línea con importe/);
  assert.match(first.innerHTML, /^<option value="">Cuenta eliminada<\/option>/);
  assert.equal(second.innerHTML, '', 'la que sigue existiendo no se toca');
  first.value = ''; // lo que elige el navegador
  submit($, 'entryForm');
  assert.deepEqual([ctx.saves, ctx.state.entries.length], [0, 0]);
  first.value = 'comida';
  submit($, 'entryForm');
  assert.deepEqual(ctx.state.entries[0].lines, [line('comida', 10, 0), line('banco', 0, 10)]);
});

// ---- U-30, U-31 y U-77: las cuentas que se proponen ----
/** Nombres sin nada en común con los españoles, como en japonés. */
const foreign = () => BASE_ACCOUNTS.map(a => ({ ...a, id: 'c' + a.code, name: 'N' + a.code, archived: false }));
const QUICK_IDS = ['btnNewEntry', 'btnQuickIncome', 'btnQuickExpense', 'btnQuickTransfer'];

/** Navegador que conserva `disk` de una visita a otra. `user`: quien ha entrado. */
function visit(disk, state, user = { id: 7, name: 'Ana', email: 'ana@t.local', remember: true }) {
  globalThis.localStorage = {
    getItem: k => disk.get(k) ?? null, setItem: (k, v) => disk.set(k, String(v)), removeItem: k => disk.delete(k),
  };
  const page = open(state);
  page.ctx.store = createStore({ baseAccounts: [], newId: page.ctx.uid });
  page.ctx.store.currentUser = user;
  /** Cuentas que propone un botón: la de la primera línea y la de la segunda. */
  page.proposal = id => { page.$(id).click(); return page.created.slice(-2).map(tr => /value="(\w+)" selected/.exec(tr.innerHTML)?.[1] || ''); };
  /** Lo abre, lo rellena y lo guarda. */
  page.enter = (id, ...lines) => { page.$(id).click(); fillEntry(page.$, 'x', ...lines); submit(page.$, 'entryForm'); };
  return page;
}
afterEach(() => { delete globalThis.localStorage; });

test('U-77: los accesos rápidos proponen las cuentas de número más pequeño, en cualquier idioma', () => {
  const { ctx, proposal } = visit(new Map(), { accounts: foreign().reverse() });
  assert.deepEqual(QUICK_IDS.map(proposal), [['c570', 'c600'], ['c570', 'c700'], ['c600', 'c570'], ['c572', 'c570']]);
  // Una archivada no se propone, y las dos líneas no llevan nunca la misma cuenta.
  ctx.accById('c570').archived = ctx.accById('c600').archived = true;
  assert.deepEqual(QUICK_IDS.map(proposal), [['c572', 'c601'], ['c572', 'c700'], ['c601', 'c572'], ['c573', 'c572']]);
  // Por número y no como texto: 57 va delante de 570, 1000 detrás de 999 y lo que no es un número, al final.
  const own = (...codes) => { ctx.state.accounts = [...codes.map(code => account('a' + code, 'Activo', { code })), account('g', 'Gasto')]; };
  own('caja', '1000', '999', '');
  assert.deepEqual(proposal('btnQuickTransfer'), ['a1000', 'a999']);
  own('570', '57');
  assert.deepEqual(proposal('btnQuickExpense'), ['g', 'a57']);
  own('caja');
  assert.deepEqual(proposal('btnQuickTransfer'), ['acaja', 'acaja'], 'con una sola cuenta no hay otra que proponer');
  own();
  assert.deepEqual(proposal('btnQuickIncome'), ['', '']);
});

test('U-77: sin importes inventados, y el 0,00 de ejemplo solo en el lado de cada cuenta', () => {
  const { $, created, proposal } = visit(new Map(), { accounts: foreign() });
  const hints = id => { proposal(id); return created.slice(-2).map(tr => [...tr.innerHTML.matchAll(/placeholder="([^"]*)" value="([^"]*)"/g)].map(m => m[1] + '|' + m[2])); };
  assert.deepEqual(hints('btnNewEntry'), [['0,00|', '0,00|'], ['0,00|', '0,00|']]);
  assert.equal($('entryDesc').value, '');
  for (const [id, desc] of [['btnQuickIncome', 'Sueldo'], ['btnQuickExpense', 'Gasto'], ['btnQuickTransfer', 'Transferencia']]) {
    assert.deepEqual(hints(id), [['0,00|', '|'], ['|', '0,00|']], id);
    assert.equal($('entryDesc').value, desc);
  }
});

test('U-77: cada acceso recuerda sus cuentas al guardar, también en otra visita', () => {
  const disk = new Map(), first = visit(disk, { accounts: foreign() });
  first.enter('btnQuickExpense', ['c602', 12, 0], ['c573', 0, 12]);
  assert.deepEqual(first.proposal('btnQuickExpense'), ['c602', 'c573']);
  // Los demás no cambian, y cerrar sin guardar no apunta nada.
  assert.deepEqual(QUICK_IDS.map(first.proposal), [['c570', 'c600'], ['c570', 'c700'], ['c602', 'c573'], ['c572', 'c570']]);
  // «+ Nuevo asiento», por posición: quien empieza por el haber lo vuelve a tener así.
  first.enter('btnNewEntry2', ['c573', 0, 30], ['c602', 20, 0], ['c601', 10, 0]);
  // Los otros, por el lado, aunque se hayan escrito al revés.
  first.enter('btnQuickIncome', ['c700', 0, 900], ['c572', 900, 0]);
  const second = visit(disk, { accounts: foreign() });
  assert.deepEqual(QUICK_IDS.map(second.proposal), [['c573', 'c602'], ['c572', 'c700'], ['c602', 'c573'], ['c572', 'c570']]);
  // Una cuenta que ya no está en uso se cambia sola; la otra se conserva.
  second.ctx.accById('c602').archived = true;
  second.ctx.state.accounts = second.ctx.state.accounts.filter(a => a.id !== 'c572');
  assert.deepEqual(QUICK_IDS.map(second.proposal), [['c573', 'c600'], ['c570', 'c700'], ['c600', 'c573'], ['c573', 'c570']]);
  // Cada persona tiene las suyas.
  const other = visit(disk, { accounts: foreign() }, { id: 8, name: 'Eva', email: 'eva@t.local', remember: true });
  assert.deepEqual(other.proposal('btnQuickExpense'), ['c600', 'c570']);
});

test('U-77: duplicar o corregir un asiento no cambia lo que se propone', async () => {
  const disk = new Map(), { $, enter, proposal } = visit(disk, { accounts: foreign(), entries: [{ id: 'e1', n: 1, date: '2026-12-02', desc: 'Luz', lines: [line('c602', 7, 0), line('c573', 0, 7)] }], seq: 2 });
  for (const dataset of [{ edit: 'e1' }, { dupe: 'e1' }]) {
    enter('btnNewEntry', ['c570', 0, 1], ['c600', 1, 0]); // que lo de antes no se quede pegado
    disk.clear();
    await press($, 'diarioList', dataset);
    fillEntry($, 'Luz', ['c602', 8, 0], ['c573', 0, 8]);
    submit($, 'entryForm');
    assert.equal(disk.size, 0, JSON.stringify(dataset));
  }
  assert.deepEqual(proposal('btnNewEntry'), ['c570', 'c600']);
});

test('U-77, S-61: sin «Recuérdame» o en la demo no se escribe nada en el navegador', async () => {
  const { DEMO_EMAIL } = await import('../../js/core/constants.mjs');
  for (const user of [{ id: 7, email: 'ana@t.local', remember: false }, { id: 9, email: DEMO_EMAIL }]) {
    const disk = new Map(), page = visit(disk, { accounts: foreign() }, user);
    page.enter('btnQuickExpense', ['c602', 12, 0], ['c573', 0, 12]);
    assert.deepEqual(page.proposal('btnQuickExpense'), ['c602', 'c573'], 'mientras la página sigue abierta, sí');
    assert.equal(disk.size, 0, user.email);
    page.ctx.store.currentUser = null; // sale
    page.ctx.store.currentUser = user;
    assert.deepEqual(page.proposal('btnQuickExpense'), ['c600', 'c570'], 'y no pasa a la sesión siguiente');
  }
  // Al entrar sin marcarla se borra lo que hubiera de antes.
  const disk = new Map();
  visit(disk, { accounts: foreign() }).enter('btnQuickExpense', ['c602', 12, 0], ['c573', 0, 12]);
  assert.deepEqual([...disk.keys()], ['neverred_v1:quick:7']);
  const later = visit(disk, { accounts: foreign() }, { id: 7, email: 'ana@t.local', remember: false });
  later.ctx.store.rememberSession();
  assert.equal(disk.size, 0);
});

test('U-77: con el navegador lleno, bloqueado o estropeado se proponen las de siempre', () => {
  const disk = new Map();
  for (const broken of ['{', '"x"', '[]', 'null', '{"expense":"c602"}', '{"expense":[{"id":1},null]}']) {
    disk.set('neverred_v1:quick:7', broken);
    assert.deepEqual(visit(disk, { accounts: foreign() }).proposal('btnQuickExpense'), ['c600', 'c570'], broken);
  }
  const page = visit(new Map(), { accounts: foreign() });
  const fail = () => { throw new Error('bloqueado'); };
  Object.assign(globalThis.localStorage, { getItem: fail, setItem: fail, removeItem: fail });
  page.enter('btnQuickExpense', ['c602', 12, 0], ['c573', 0, 12]);
  assert.equal(page.ctx.state.entries.length, 1);
  assert.deepEqual(page.proposal('btnQuickExpense'), ['c602', 'c573']);
});

test('U-30: el asiento de apertura va a sus cuentas en cualquier idioma', () => {
  const { $, ctx } = open({ accounts: foreign() });
  ctx.settings = { rename() {} };
  createWelcome(ctx).bind();
  for (const [id, value] of [['wCash', '100'], ['wBank', '1000'], ['wDebt', '50'], ['wCurrency', 'EUR']]) $(id).value = value;
  $('wBank').validity = { badInput: true };
  submit($, 'welcomeForm');
  assert.equal(ctx.state.entries.length, 0, 'D-106: un importe ilegible no es un cero');
  assert.match(ctx.alerts.pop().message, /^Escribe los importes sin separar los miles/);
  $('wBank').validity = { badInput: false };
  for (const wrong of ['10.999', '-50', '99999999999999']) { // D-109: ni se redondea ni se da por cero
    $('wDebt').value = wrong;
    submit($, 'welcomeForm');
    assert.equal(ctx.state.entries.length + ctx.saves, 0, wrong);
    assert.match(ctx.alerts.pop().message, /no puede ser negativo/);
  }
  $('wDebt').value = '50';
  submit($, 'welcomeForm');
  assert.deepEqual(ctx.state.entries[0].lines,
    [line('c570', 100, 0), line('c572', 1000, 0), line('c520', 0, 50), line('c101', 0, 1050)]);
});

// ---- D-73: meses sin generar ----
const monthly = lastRun => ({ recurring: [
  { id: 'r1', desc: 'Alquiler', day: 28, lastRun, lines: spend('x', '2026-01-01', 700).lines },
  { id: 'r2', desc: 'Luz', day: 3, lastRun: '2026-11', lines: spend('x', '2026-01-01', 40).lines },
], seq: 10 });

test('U-44: quitar una plantilla mensual se confirma y no borra lo que generó', async () => {
  const { $, ctx } = open({ ...monthly('2026-12'), entries: [spend('e1', '2026-12-28', 700)] });
  ctx.answers.confirm = false;
  await press($, 'recurringList', { recDel: 'r1' });
  assert.match(ctx.confirms[0].message, /«Alquiler»\? Los asientos que ya ha generado no se borran/);
  assert.deepEqual([ctx.state.recurring.length, ctx.saves], [2, 0]);
  ctx.answers.confirm = true;
  await press($, 'recurringList', { recDel: 'r1' });
  assert.deepEqual([ctx.state.recurring.map(r => r.id), ctx.state.entries.length, ctx.saves], [['r2'], 1, 1]);
  await press($, 'recurringList', {}); // un clic fuera de los botones
  assert.equal(ctx.confirms.length, 2);
});

for (const [answer, expected] of [
  [true, ['10 2026-10-28', '11 2026-11-28', '12 2026-12-28', '13 2026-12-03']],
  ['alt', ['10 2026-12-28', '11 2026-12-03']],
  [false, []],
]) {
  test(`D-73: los meses que faltan se ofrecen y decide el usuario (${answer})`, async () => {
    const { $, ctx } = open(monthly('2026-09'));
    ctx.answers.confirm = answer;
    await $('btnRunRecurring').click();
    assert.match(ctx.confirms[0].message, /Alquiler: 3 meses/);
    assert.doesNotMatch(ctx.confirms[0].message, /Luz/, 'solo le falta el mes en curso');
    assert.equal(ctx.confirms[0].ok, 'Crear los 4 asientos');
    assert.deepEqual(ctx.state.entries.map(e => `${e.n} ${e.date}`), expected);
    assert.deepEqual(ctx.state.recurring.map(r => r.lastRun), answer ? ['2026-12', '2026-12'] : ['2026-09', '2026-11']);
    if (answer) {
      await $('btnRunRecurring').click();
      assert.equal(ctx.state.entries.length, expected.length, 'se ha duplicado alguno');
    }
  });
}

test('D-73: con el mes anterior ya generado no se pregunta', async () => {
  const { $, ctx } = open(monthly('2026-11'));
  await $('btnRunRecurring').click();
  assert.equal(ctx.confirms.length, 0);
  assert.equal(ctx.state.entries.length, 2);
  assert.deepEqual(NR.pendingMonths(undefined, '2026-12'), ['2026-12']);
  assert.deepEqual(NR.pendingMonths('2026-11', '2027-01'), ['2026-12', '2027-01']);
});

// ---- Mayor: U-15, U-16 y D-76 ----
test('U-15, U-16: número, descripción y contrapartida, también de una archivada', () => {
  const { $ } = installDom();
  const { createLedgerView } = ledger;
  const ctx = makeCtx({
    accounts: [account('banco', 'Activo'), account('vieja', 'Gasto', { archived: true })],
    entries: [{ id: 'e1', n: 7, date: '2026-12-01', desc: 'Cuota', lines: [line('vieja', 5, 0), line('banco', 0, 5)] }],
  });
  $('mayorAccount').value = 'vieja';
  $('mayorAccount').options = [{ value: 'banco' }, { value: 'vieja' }];
  createLedgerView(ctx).render();
  assert.match($('mayorAccount').innerHTML, /<optgroup label="Archivadas"><option value="vieja">/);
  const body = $('mayorTable').querySelector('tbody').innerHTML;
  assert.match(body, /<td>01\/12\/2026<\/td><td>7<\/td><td class="txt">Cuota<br \/><span[^>]*>banco<\/span><\/td>/);
});

test('U-79: el mayor se busca por la fecha como se ve y como se guarda', () => {
  const { $ } = installDom();
  const on = (id, date, desc) => ({ id, n: 1, date, desc, lines: [line('casa', 1, 0), line('banco', 0, 1)] });
  const ctx = makeCtx({ accounts: accounts(), entries: [on('e1', '2026-11-30', 'Luz'), on('e2', '2026-12-05', 'Agua'), on('e3', '2026-12-30', 'Gas 2026')] });
  $('mayorAccount').value = 'banco';
  $('mayorAccount').options = [{ value: 'banco' }];
  const view = ledger.createLedgerView(ctx);
  const found = q => {
    $('mayorSearch').value = q;
    view.render();
    return [...$('mayorTable').querySelector('tbody').innerHTML.matchAll(/class="txt">(\w+)/g)].map(m => m[1]);
  };
  assert.deepEqual(['30/11', '05/12/2026', '2026-12', '30/', 'agua', '/'].map(found), [['Luz'], ['Agua'], ['Agua', 'Gas'], ['Luz', 'Gas'], ['Agua'], []]);
  NR.setLocaleText({ date: (y, m, d) => `${d}.${m}.${y}` });
  assert.deepEqual(['30.12', '2026-12-30'].map(found), [['Gas'], ['Gas']]);
  NR.setLocaleText();
});

test('D-76: el mayor pinta los últimos movimientos y conserva los saldos', () => {
  const { $ } = installDom();
  const entries = Array.from({ length: 1000 }, (_, i) => ({ id: 'e' + i, n: i + 1, date: '2026-12-01', desc: 'm' + i, lines: [line('banco', 1, 0), line('casa', 0, 1)] }));
  const ctx = makeCtx({ accounts: accounts(), entries });
  $('mayorAccount').value = 'banco';
  $('mayorAccount').options = [{ value: 'banco' }];
  const view = ledger.createLedgerView(ctx);
  view.bind(); view.render();
  const rows = () => $('mayorTable').querySelector('tbody').innerHTML.match(/<tr>/g).length;
  const body = () => $('mayorTable').querySelector('tbody').innerHTML;
  assert.equal(rows(), 201);
  assert.match(body(), /Mostrar anteriores \(800 más\)/);
  assert.match(body(), /1\.?000,00 €/);
  assert.match($('mayorBalance').textContent, /1\.?000,00/);
  $('mayorTable').handlers.click({ target: { id: 'btnMayorMore' } });
  assert.equal(rows(), 401);
});

test('D-141: con el tema o el ancho, el mayor repinta el gráfico y no la tabla', () => {
  const { $ } = installDom();
  const entries = [{ id: 'e1', n: 1, date: '2026-12-01', desc: 'm', lines: [line('casa', 5, 0), line('banco', 0, 5)] }];
  const ctx = makeCtx({ accounts: accounts(), entries });
  ctx.views.reports = { lineSVG: (data, height, name, width) => `<svg>${name} a ${width}</svg>`, bindReadout() {} };
  $('mayorAccount').options = [{ value: 'banco' }, { value: 'casa' }];
  const view = ledger.createLedgerView(ctx);
  const chart = $('mayorChart'), body = $('mayorTable').querySelector('tbody');
  for (const [id, seen] of [['banco', /^<svg>Saldo de banco a 320<\/svg>/], ['casa', /^$/]]) {
    $('mayorAccount').value = id;
    chart.clientWidth = 640;
    view.render();
    body.innerHTML = 'la misma tabla';
    chart.clientWidth = 320;
    view.repaintCharts();
    assert.match(chart.innerHTML, seen, id);
    assert.equal(body.innerHTML, 'la misma tabla');
  }
});

test('U-45: la tabla de la gráfica de Inicio dice cada mes con su nombre y su año', () => {
  setDay('2027-02-10');
  const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', 700)] });
  ctx.views.dashboard.render();
  const rows = [...$('chartFlowData').innerHTML.matchAll(/<tr><td>([^<]*)<\/td><td class="num">([^<]*)<\/td><td class="num">([^<]*)<\/td>/g)];
  assert.deepEqual(rows.map(r => r[1]), ['Septiembre de 2026', 'Octubre de 2026', 'Noviembre de 2026', 'Diciembre de 2026', 'Enero de 2027', 'Febrero de 2027']);
  assert.equal(rows[3][3], '700,00 €');
});

test('D-134: Inicio se puede repintar antes de entrar, al cambiar el tema o el tamaño', async () => {
  // Sin nada guardado y con un libro anterior a los usuarios, que no tenía presupuestos.
  for (const saved of [null, JSON.stringify({ user: { currency: 'EUR' }, accounts: accounts(), entries: [spend('e1', '2026-12-02', 700)], seq: 2 })]) {
    globalThis.localStorage = { getItem: k => (k === 'neverred_v1' ? saved : null), removeItem() {} };
    const { $, ctx } = open({});
    ctx.state = createStore({ baseAccounts: BASE_ACCOUNTS, newId: ctx.uid }).state;
    ctx.views.dashboard.render();
    assert.equal($('budgetAlertsCard').hidden, true);
    assert.equal(ctx.state.entries.length, saved ? 1 : 0);
  }
});

test('Inicio: el aviso de presupuesto dice con palabras si está superado o cerca del límite', () => {
  for (const [spent, word] of [[100.01, 'Superado'], [90, 'Cerca del límite']]) {
    const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', spent)], budgets: { casa: 100 } });
    ctx.views.dashboard.renderBudgetAlerts();
    const html = $('budgetAlerts').innerHTML;
    // Visible, no solo para lectores de pantalla: el punto ámbar y el rojo se confunden con daltonismo.
    assert.ok(html.includes(`<strong>${word}</strong> · `), html);
    assert.ok(!html.includes('sr-only'), html);
    assert.match(html, /<span class="dot (bad|warn)" aria-hidden="true"><\/span>/);
  }
});

test('los selectores de cuentas se ordenan por código: asiento, mayor e importación CSV', async () => {
  const { $, created } = installDom();
  const accs = [
    account('sueldo', 'Ingreso', { code: '700', name: 'Sueldo' }),
    account('banco', 'Activo', { code: '572', name: 'Banco' }),
    account('ahorro', 'Activo', { code: '5720', name: 'Ahorro' }),
    account('caja', 'Activo', { code: '570', name: 'Caja' }),
    account('vieja2', 'Gasto', { code: '629', name: 'Vieja B', archived: true }),
    account('vieja1', 'Gasto', { code: '602', name: 'Vieja A', archived: true }),
  ];
  const order = html => [...html.matchAll(/<option value="([^"]+)"/g)].map(m => m[1]);
  const ctx = makeCtx({ accounts: accs });
  const journal = createJournalView(ctx);
  journal.bind();
  $('btnNewEntry').click();
  const select = created.find(el => el.innerHTML.includes('aria-label="Cuenta"'));
  assert.deepEqual(order(select.innerHTML), ['caja', 'banco', 'ahorro', 'sueldo']);
  ledger.createLedgerView(ctx).render();
  assert.deepEqual(order($('mayorAccount').innerHTML), ['caja', 'banco', 'ahorro', 'sueldo', 'vieja1', 'vieja2']);
  assert.deepEqual(ctx.state.accounts.map(a => a.id)[0], 'sueldo', 'el orden guardado no cambia');
  const { createCsvImport } = await import('../../js/data/csv.mjs');
  ctx.views.journal = { clearFilters() {}, jumpToMonth() {} };
  createCsvImport(ctx).bind();
  $('btnCsv').click();
  assert.deepEqual(order($('csvBank').innerHTML), ['caja', 'banco', 'ahorro']);
});

test('U-53: restablecer el plan base no duplica la cuenta de capital con el nombre que tuvo', async ctx => {
  const { readFileSync } = await import('node:fs');
  const { useTable } = await import('../../js/i18n/i18n.mjs');
  ctx.after(() => useTable('es', null));
  for (const [code, old] of [['ja', '初期元本'], ['zh', '初始本金']]) {
    useTable(code, JSON.parse(readFileSync(new URL(`../../js/i18n/${code}.json`, import.meta.url), 'utf8')));
    const { $, ctx } = open({ accounts: [account('c101', 'Patrimonio', { code: '101', name: old })] });
    await $('btnReset').handlers.click();
    assert.equal(ctx.state.accounts.length, BASE_ACCOUNTS.length, code);
    assert.deepEqual(ctx.state.accounts.filter(a => a.code === '101').map(a => a.name), [old], 'el nombre guardado es del usuario');
    // Sin ella, vuelve con el nombre de ahora.
    const other = open({ accounts: [] });
    await other.$('btnReset').handlers.click();
    assert.notEqual(other.ctx.state.accounts.find(a => a.code === '101').name, old);
  }
});

/* ---------- N-20: saldo inicial de una cuenta ---------- */
const basePlan = () => BASE_ACCOUNTS.map(a => ({ ...a, id: 'c' + a.code, archived: false }));
const pickType = ($, type) => { $('accType').value = type; $('accType').handlers.change(); };

/** Rellena el diálogo de cuenta (sin `id`, el de una nueva) y lo guarda. */
async function saveAccount({ $, ctx }, { id, name = 'Coche', type = 'Activo', opening = '', badInput = false }) {
  ctx.views.accounts.openAccountModal(id);
  $('accName').value = name;
  pickType($, type);
  Object.assign($('accOpening'), { value: opening, validity: { badInput } });
  await submit($, 'accountForm');
  return id ? ctx.accById(id) : ctx.state.accounts.at(-1);
}

test('N-20: el saldo inicial se guarda como un asiento cuadrado contra «Capital inicial»', async () => {
  const page = open({ accounts: basePlan(), seq: 7 });
  const { ctx } = page;
  const car = await saveAccount(page, { opening: '8500.10' });
  const loan = await saveAccount(page, { name: 'Hipoteca', type: 'Pasivo', opening: '90000' });
  const entry = (n, desc, lines) => ({ id: ctx.state.entries[n - 7].id, n, date: '2026-12-16', desc, lines });
  assert.deepEqual(ctx.state.entries, [
    entry(7, 'Saldo inicial: Coche', [line(car.id, 8500.1, 0), line('c101', 0, 8500.1)]),
    entry(8, 'Saldo inicial: Hipoteca', [line(loan.id, 0, 90000), line('c101', 90000, 0)]),
  ]);
  const totals = ctx.totalsByAccount();
  assert.deepEqual([car, loan, ctx.accById('c101')].map(a => ctx.balanceOf(a, totals)), [8500.1, 90000, -81499.9]);
  assert.deepEqual([ctx.isBooksBalanced(), ctx.state.seq, ctx.saves], [true, 9, 2]);
  assert.equal(validateDocument(payloadOf(ctx.state)), null, 'el servidor lo rechazaría');
  assert.deepEqual(ctx.tracked, [['hito_primera_cuenta', undefined], ['hito_primera_cuenta', undefined]], 'la telemetría no cambia');
});

test('N-20: vacío o cero no crea ningún asiento', async () => {
  const page = open({ accounts: basePlan() });
  for (const opening of ['', '0', '0.00']) await saveAccount(page, { opening });
  assert.deepEqual([page.ctx.state.accounts.length, page.ctx.state.entries, page.ctx.state.seq], [16, [], 1]);
});

test('N-20: un saldo que no se puede guardar tal cual se señala y no crea nada', async () => {
  const page = open({ accounts: basePlan() });
  const { $, ctx } = page;
  const before = JSON.stringify(ctx.state);
  for (const [opening, badInput] of [['10.999'], ['-5'], ['1e3'], ['10000000000000'], ['', true]]) {
    await saveAccount(page, { opening, badInput });
    assert.equal(JSON.stringify(ctx.state), before, opening || 'ilegible');
    assert.match($('accError').textContent, /sin separar los miles, como 1234,56\. Cada uno admite como máximo dos decimales/);
    assert.deepEqual([ctx.saves, $('accountModal').hidden], [0, false]);
  }
  await saveAccount(page, { opening: '9999999999999.99' }); // el máximo exacto sí cabe
  assert.equal(validateDocument(payloadOf(ctx.state)), null);
  assert.equal(ctx.state.entries[0].lines[0].debit, 9999999999999.99);
});

test('N-20: al editar, solo si la cuenta no tiene movimientos', async () => {
  const page = open({ accounts: basePlan() });
  const { $, ctx } = page;
  ctx.views.accounts.openAccountModal('c573');
  assert.equal($('accOpeningRow').hidden, false);
  assert.match($('accOpeningHelp').textContent, /asiento contra «Capital inicial»/);
  await saveAccount(page, { id: 'c573', name: 'Ahorros', opening: '1200' });
  assert.deepEqual(ctx.state.entries[0].lines, [line('c573', 1200, 0), line('c101', 0, 1200)]);
  assert.equal(ctx.state.accounts.length, 13, 'editar no crea otra cuenta');
  // Ya tiene el suyo: otro lo sumaría encima.
  ctx.views.accounts.openAccountModal('c573');
  assert.equal($('accOpeningRow').hidden, true);
  assert.equal($('accOpening').value, '', 'no queda escrito el de antes');
  assert.match($('accOpeningHelp').textContent, /cámbialos en el diario/);
  await submit($, 'accountForm');
  assert.equal(ctx.state.entries.length, 1);
});

test('N-20: solo en activos y pasivos; en los demás tipos lo escrito no cuenta', async () => {
  const page = open({ accounts: basePlan() });
  const { $, ctx } = page;
  for (const type of ['Patrimonio', 'Ingreso', 'Gasto']) {
    await saveAccount(page, { name: type, type, opening: '50' });
    assert.deepEqual([$('accOpeningRow').hidden, $('accOpeningHelp').textContent], [true, ''], type);
    assert.equal(ctx.state.accounts.at(-1).type, type);
  }
  await saveAccount(page, { name: 'Ilegible', type: 'Gasto', badInput: true });
  assert.deepEqual([ctx.state.entries, ctx.saves], [[], 4]);
  // Cada tipo explica qué se escribe.
  ctx.views.accounts.openAccountModal();
  assert.match($('accOpeningHelp').textContent, /^Cuánto hay hoy en la cuenta/);
  pickType($, 'Pasivo');
  assert.match($('accOpeningHelp').textContent, /^Cuánto debes hoy/);
});

test('N-20: sin otra cuenta de patrimonio no se ofrece, y la cuenta se crea igual', async () => {
  const page = open({ accounts: basePlan().map(a => ({ ...a, archived: a.code === '101' })) });
  const { $, ctx } = page;
  ctx.views.accounts.openAccountModal();
  assert.equal($('accOpeningRow').hidden, true);
  assert.match($('accOpeningHelp').textContent, /hace falta una cuenta de patrimonio/);
  await saveAccount(page, {});
  assert.deepEqual([ctx.state.accounts.length, ctx.state.entries], [14, []]);
  // La que se edita tampoco vale: el asiento iría de una cuenta a ella misma.
  ctx.accById('c101').archived = false;
  ctx.views.accounts.openAccountModal('c101');
  pickType($, 'Activo');
  assert.equal($('accOpeningRow').hidden, true);
});

test('N-20: si el libro cambia en otro equipo con el diálogo abierto, el saldo no se duplica', async () => {
  const page = open({ accounts: basePlan() });
  const { $, ctx } = page;
  ctx.views.accounts.openAccountModal('c573');
  Object.assign($('accOpening'), { value: '1200', validity: {} });
  ctx.state.entries.push({ id: 'e1', n: 1, date: '2026-12-16', desc: 'Saldo inicial: Ahorros', lines: [line('c573', 1200, 0), line('c101', 0, 1200)] });
  await submit($, 'accountForm');
  assert.match($('accError').textContent, /cámbialos en el diario/);
  assert.deepEqual([ctx.state.entries.length, ctx.saves, $('accountModal').hidden, $('accOpeningRow').hidden], [1, 0, false, true]);
  await submit($, 'accountForm'); // el resto se puede guardar
  assert.deepEqual([ctx.state.entries.length, ctx.saves, $('accountModal').hidden], [1, 1, true]);
});
