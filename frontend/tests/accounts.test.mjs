// Plantillas mensuales, presupuestos y cuentas archivadas (D-40, D-44 a D-46).
import { test, mock, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, line, account, NR } from './fake-dom.mjs';

const { createDashboardView } = await import('../../js/views/dashboard.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAccountsView } = await import('../../js/views/accounts.mjs');

const setDay = iso => {
  mock.timers.reset();
  mock.timers.enable({ apis: ['Date'], now: new Date(iso + 'T12:00:00') });
};
beforeEach(() => setDay('2026-12-16'));
afterEach(() => mock.timers.reset());

const accounts = () => [account('banco', 'Activo'), account('casa', 'Gasto'), account('comida', 'Gasto')];
const spend = (id, date, amount) => ({ id, n: 1, date, desc: 'Alquiler', lines: [line('casa', amount, 0), line('banco', 0, amount)] });

function open(state) {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: accounts(), ...state });
  ctx.views.journal = createJournalView(ctx);
  ctx.views.dashboard = createDashboardView(ctx);
  ctx.views.accounts = createAccountsView(ctx);
  ctx.views.journal.bind();
  ctx.views.accounts.bind();
  return { $, ctx };
}
const press = ($, box, dataset) => $(box).handlers.click({ target: { dataset } });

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
  [200, 251.57, false, '79 % usado'], [80, 100, true, '80 % usado'], [79.99, 100, false, '79 % usado'],
  [29, 100, false, '29 % usado'], [100, 100, true, '100 % usado'], [100.01, 100, true, 'superado'],
]) {
  test(`D-44: ${spent} de ${limit} ${warns ? 'avisa' : 'no avisa'} en las dos pantallas`, () => {
    const { $, ctx } = open({ entries: [spend('e1', '2026-12-02', spent)], budgets: { casa: limit } });
    ctx.views.accounts.renderBudgets();
    ctx.views.dashboard.renderBudgetAlerts();
    const box = $('budgetsBox').innerHTML;
    assert.equal(box.includes('⚠️'), warns);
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
  const write = value => $('budgetsBox').handlers.change({ target: { dataset: { budget: 'casa' }, value } });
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

test('D-45: al dejar de ser un gasto, la cuenta pierde su presupuesto', () => {
  const { $, ctx } = open({ budgets: { casa: 50, comida: 20 } });
  const edit = (id, type) => {
    ctx.views.accounts.openAccountModal(id);
    $('accType').value = type;
    $('btnSaveAcc').click();
  };
  edit('comida', 'Gasto');
  assert.deepEqual(ctx.state.budgets, { casa: 50, comida: 20 });
  edit('casa', 'Activo');
  assert.deepEqual(ctx.state.budgets, { comida: 20 });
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
