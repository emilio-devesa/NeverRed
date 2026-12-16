// Cifras de los informes: balance a fin de mes (D-41), fechas locales (D-42)
// y orden dentro de un mismo día (D-43).
import { test, mock, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, line, account, NR } from './fake-dom.mjs';

const { createReportsView } = await import('../../js/views/reports.mjs');
const { createDashboardView } = await import('../../js/views/dashboard.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');

const ORIGINAL_TZ = process.env.TZ;
afterEach(() => {
  mock.timers.reset();
  if (ORIGINAL_TZ === undefined) delete process.env.TZ; else process.env.TZ = ORIGINAL_TZ;
});
const at = (iso, tz) => {
  if (tz) process.env.TZ = tz;
  mock.timers.enable({ apis: ['Date'], now: new Date(iso) });
};

const accounts = [account('banco', 'Activo'), account('capital', 'Patrimonio'), account('comida', 'Gasto')];
const entries = [
  { id: 'e1', n: 1, date: '2026-11-10', desc: 'Apertura', lines: [line('banco', 5000, 0), line('capital', 0, 5000)] },
  { id: 'e2', n: 2, date: '2026-12-05', desc: 'Compra', lines: [line('comida', 200, 0), line('banco', 0, 200)] },
];

function openReports(list = entries) {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts, entries: list });
  ctx.views.accounts = { renderBudgets() {} };
  const view = createReportsView(ctx);
  view.bind();
  return { $, ctx, view };
}

test('D-41: el balance de diciembre es el saldo a fin de mes, no el movimiento', () => {
  at('2026-12-16T12:00:00Z');
  const { $, view } = openReports();
  view.render();
  const cumulative = $('balanceBox').innerHTML;
  $('pnlViewToggle').click();
  const december = $('balanceBox').innerHTML;
  assert.match(december, /Activo \(tienes\)<\/td><td class="num">4\.?800,00/);
  assert.doesNotMatch(december, /-200,00 €<\/td><\/tr>\s*<tr><td>Pasivo/);
  assert.match(december, /✓ Activo/);
  assert.deepEqual(december.match(/-?[\d.]+,\d\d/g), cumulative.match(/-?[\d.]+,\d\d/g), 'el último mes coincide con la vista acumulada');
  // La cuenta de resultados sigue siendo solo la del mes.
  assert.match($('pnlBox').innerHTML, /Total gastos<\/td><td class="num">200,00/);
  $('pnlPrev').click();
  assert.match($('balanceBox').innerHTML, /Activo \(tienes\)<\/td><td class="num">5\.?000,00/);
  assert.match($('pnlBox').innerHTML, /Total gastos<\/td><td class="num">0,00/);
});

test('D-41: un mes sin movimientos conserva el saldo anterior', () => {
  at('2027-01-10T12:00:00Z');
  const { $ } = openReports();
  $('pnlViewToggle').click();
  assert.match($('pnlBox').innerHTML, /Sin movimientos este mes/);
  assert.match($('balanceBox').innerHTML, /Activo \(tienes\)<\/td><td class="num">4\.?800,00/);
});

// Instantes en los que el día local y el de UTC no coinciden.
const MIDNIGHTS = [
  ['Europe/Madrid', '2026-11-30T23:30:00Z', '2026-12-01'],
  ['Europe/Madrid', '2026-07-31T22:30:00Z', '2026-08-01'],
  ['America/Mexico_City', '2026-12-01T03:00:00Z', '2026-11-30'],
  ['Pacific/Auckland', '2026-11-30T11:30:00Z', '2026-12-01'],
];
for (const [tz, instant, day] of MIDNIGHTS) {
  test(`D-42: ${tz} a las ${instant} es ${day} en los gráficos`, () => {
    at(instant, tz);
    const data = NR.balanceSeries(accounts, entries, 180, undefined, 'Activo');
    assert.equal(data.dates.at(-1), day);
    assert.equal(data.dates.length, 180);
    installDom();
    const months = createDashboardView(makeCtx()).last6Months();
    assert.equal(months.length, 6);
    assert.equal(months.at(-1), day.slice(0, 7));
    assert.equal(months[0], NR.addMonths(day.slice(0, 7), -5));
  });
}

test('D-43: en el mismo día manda el número de asiento, no el identificador', () => {
  const day = [
    { id: 'zzz', n: 1, date: '2026-12-01', desc: 'Ingreso', lines: [line('banco', 1000, 0), line('capital', 0, 1000)] },
    { id: 'aaa', n: 2, date: '2026-12-01', desc: 'Pago', lines: [line('comida', 60, 0), line('banco', 0, 60)] },
  ];
  for (const list of [day, [...day].reverse()]) {
    const { movs } = NR.mayorMovements(list, 'banco', 'Activo', null);
    assert.deepEqual(movs.map(m => m.run), [1000, 940]);
  }
  // Sin número, el identificador da un orden estable.
  const bare = day.map(({ n, ...e }) => e);
  assert.deepEqual([...bare].sort(NR.compareEntries).map(e => e.id), ['aaa', 'zzz']);
  // El Diario muestra primero lo último que se apuntó.
  at('2026-12-16T12:00:00Z');
  const { $ } = installDom();
  createJournalView(makeCtx({ accounts, entries: day })).render();
  const html = $('diarioList').innerHTML;
  assert.ok(html.indexOf('Pago') < html.indexOf('Ingreso'));
});
