// Casos de referencia de la lógica contable de la 2.9.1 (lib/contabilidad.js).
// Uso interno de scripts/generate-fixtures.sh. Los importes salen en céntimos.
import { createRequire } from 'node:module';

const NR = createRequire(import.meta.url)(process.argv[2]);
const cents = NR.toCents;

/** Generador pseudoaleatorio con semilla (mulberry32): mismos casos siempre. */
function random(seed) {
  let a = seed;
  const next = () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return { below: n => Math.floor(next() * n) };
}

const account = (id, type, archived = false) => ({ id, code: id, name: `Cuenta ${id}`, type, archived });
// Dos cuentas por tipo, con una archivada en cada grupo que más importa.
const ACCOUNTS = [
  account('banco', 'Activo'), account('caja', 'Activo'), account('vieja', 'Activo', true),
  account('tarjeta', 'Pasivo'), account('prestamo', 'Pasivo', true),
  account('capital', 'Patrimonio'),
  account('sueldo', 'Ingreso'), account('extra', 'Ingreso'),
  account('comida', 'Gasto'), account('ocio', 'Gasto', true),
  account('vacia', 'Activo'),
];

const line = (accountId, debit, credit) => ({ accountId, debit, credit });
/** Los id crecen con el número: así el orden de la 2.9.1 (por id) coincide con
 *  el de la app nativa (por número). La diferencia se prueba aparte. */
const entry = (n, date, lines) => ({ id: `e${String(n).padStart(5, '0')}`, n, date, desc: `Asiento ${n}`, lines });
const simple = (n, date, debit, credit, amount) =>
  entry(n, date, [line(debit, amount, 0), line(credit, 0, amount)]);

function edgeEntries() {
  return [
    simple(1, '2023-12-31', 'banco', 'capital', 100),
    simple(2, '2024-01-01', 'caja', 'banco', 0.1),
    simple(3, '2024-01-01', 'caja', 'banco', 0.2),
    simple(4, '2024-01-31', 'comida', 'tarjeta', 19.99),
    simple(5, '2024-02-01', 'vieja', 'banco', 10),
    simple(6, '2024-02-29', 'ocio', 'vieja', 4.35),
    simple(7, '2024-03-01', 'banco', 'sueldo', 1234.56),
    entry(8, '2024-03-15', [line('comida', 33.33, 0), line('ocio', 33.33, 0), line('banco', 0, 66.66)]),
    simple(9, '2024-03-31', 'tarjeta', 'banco', 19.99),
    // Devolución: el gasto baja y el saldo de la cuenta puede ser negativo.
    simple(10, '2024-04-30', 'banco', 'comida', 60.01),
    // La misma cuenta aparece dos veces en un asiento.
    entry(11, '2024-04-30', [line('banco', 5, 0), line('banco', 0, 2), line('extra', 0, 3)]),
  ];
}

function randomEntries(seed, count, maxCents) {
  const r = random(seed);
  const start = Date.UTC(2023, 10, 1);
  const out = [];
  for (let n = 1; n <= count; n++) {
    const date = new Date(start + r.below(200) * 86400000).toISOString().slice(0, 10);
    const pick = () => ACCOUNTS[r.below(ACCOUNTS.length - 1)].id; // «vacia» nunca se usa
    const debits = Array.from({ length: 1 + r.below(3) }, () => [pick(), 1 + r.below(maxCents)]);
    const total = debits.reduce((s, [, c]) => s + c, 0);
    const first = debits.length > 1 ? 1 + r.below(total - 1) : total;
    const credits = first < total ? [[pick(), first], [pick(), total - first]] : [[pick(), total]];
    out.push(entry(n, date, [
      ...debits.map(([id, c]) => line(id, c / 100, 0)),
      ...credits.map(([id, c]) => line(id, 0, c / 100)),
    ]));
  }
  return out;
}

const centsOf = totals => Object.fromEntries(Object.entries(totals).map(([k, v]) => [k, cents(v)]));

function ledgerCase(name, entries, { today, days, months }) {
  const totals = NR.totalsByAccount(ACCOUNTS, entries);
  const ledger = (a, ym) => {
    const r = NR.mayorMovements(entries, a.id, a.type, ym);
    return {
      account: a.id, month: ym, opening: cents(r.inicial), closing: cents(r.final),
      movements: r.movs.map(m => [m.date, cents(m.d), cents(m.h), cents(m.run)]),
    };
  };
  const series = group => {
    const s = NR.balanceSeries(ACCOUNTS, entries, days, today, group);
    return {
      type: group, today, days, first: s.dates[0], last: s.dates.at(-1),
      accounts: s.series.map(x => ({ account: x.accountId, points: x.points.map(cents) })),
      total: s.total.map(cents),
    };
  };
  return {
    name,
    accounts: ACCOUNTS,
    entries: entries.map(e => ({
      ...e, lines: e.lines.map(l => ({ account: l.accountId, debit: cents(l.debit), credit: cents(l.credit) })),
    })),
    balanced: NR.isBooksBalanced(ACCOUNTS, entries),
    firstMonth: NR.minMonth(entries),
    accountTotals: ACCOUNTS.map(a => ({
      account: a.id, debit: cents(totals[a.id].debit), credit: cents(totals[a.id].credit),
      balance: cents(NR.balanceOf(a, totals)),
    })),
    typeTotals: centsOf(NR.typeTotals(ACCOUNTS, entries)),
    monthly: months.map(ym => ({
      month: ym,
      entryCount: NR.entriesOfMonth(entries, ym).length,
      // Movimientos del mes: base de la cuenta de resultados.
      flow: centsOf(NR.typeTotals(ACCOUNTS, NR.entriesOfMonth(entries, ym))),
      // Saldos acumulados a fin de mes: base del balance general.
      throughEnd: centsOf(NR.typeTotals(ACCOUNTS, entries.filter(e => e.date <= NR.monthEnd(ym)))),
    })),
    ledgers: ACCOUNTS.flatMap(a => [null, ...months].map(ym => ledger(a, ym))),
    series: ['Activo', 'Pasivo'].map(series),
  };
}

const euros = c => c / 100;

/** Cada simulación con sus datos. `result` es null si la 2.9.1 los rechaza. */
function loanCase(amount, rate, years) {
  const q = NR.loanQuote(euros(amount), rate, years);
  return {
    amount, rate, years,
    result: q && {
      monthly: cents(q.monthly), total: cents(q.total), interest: cents(q.interest),
      years: q.schedule.map(y => [y.year, cents(y.capital), cents(y.interest)]),
    },
  };
}
function savingsCase(initial, monthly, rate, years) {
  const g = NR.yieldGrowth(euros(initial), euros(monthly), rate, years);
  return {
    initial, monthly, rate, years,
    result: g && {
      contributed: cents(g.invested), value: cents(g.final), gain: cents(g.gain),
      years: g.yearly.map(y => [y.year, cents(y.invested), cents(y.value)]),
    },
  };
}

function simulationCases() {
  const r = random(457);
  const loans = [
    [12000000, 3, 25], [1200000, 0, 1], [20000000, 2.35, 30], [10000, 7.3, 50], [1, 5, 1],
    [100000000000, 100, 50], [100000000000, 0, 50], [33333, 0.01, 7], [1999999, 100, 1],
    [0, 3, 25], [-500, 3, 25], [100000000001, 3, 25],
    [100000, -0.01, 5], [100000, 100.01, 5], [100000, 3, 0], [100000, 3, 51],
  ];
  const savings = [
    [1000000, 20000, 5, 10], [500000, 10000, 0, 3], [0, 0, 5, 1], [0, 5000, 7.25, 40],
    [100000000000, 1000000000, 10, 20], [1, 1, 0.01, 50],
    [-1, 10000, 5, 10], [100000000001, 0, 5, 10], [100000, -1, 5, 10], [0, 1000000001, 5, 10],
    [100000, 10000, -0.01, 10], [100000, 10000, 100.01, 10], [100000, 10000, 5, 0], [100000, 10000, 5, 51],
  ];
  for (let i = 0; i < 60; i++) {
    const rate = () => r.below(1500) / 100;
    loans.push([1 + r.below(50000000), rate(), 1 + r.below(50)]);
    savings.push([r.below(10000000), r.below(200000), rate(), 1 + r.below(50)]);
  }
  return { loans: loans.map(c => loanCase(...c)), savings: savings.map(c => savingsCase(...c)) };
}

const months = ['2023-01', '2023-12', '2024-01', '2024-02', '2024-03', '2024-12', '1999-12', '2100-02'];
process.stdout.write(JSON.stringify({
  source: 'v2.9.1 lib/contabilidad.js',
  amounts: ['0', '5', '12.5', '12.50', '0.01', '0.1', '1234.56', '007.50', '9999999999999.99', '5.']
    .map(text => ({ text, cents: cents(text) })),
  months: months.flatMap(ym => [-13, -12, -1, 0, 1, 12, 25]
    .map(n => ({ month: ym, offset: n, result: NR.addMonths(ym, n) }))),
  simulations: simulationCases(),
  monthEnds: months.map(ym => ({ month: ym, end: NR.monthEnd(ym) })),
  ledgers: [
    ledgerCase('bordes', edgeEntries(), {
      today: '2024-04-30', days: 130, months: ['2023-11', '2023-12', '2024-01', '2024-02', '2024-03', '2024-04', '2024-05'],
    }),
    ledgerCase('aleatorio', randomEntries(291, 150, 200000), {
      today: '2024-03-10', days: 60, months: ['2023-11', '2024-02', '2024-05'],
    }),
    ledgerCase('importes grandes', randomEntries(1453, 40, 900000000000), {
      today: '2024-05-31', days: 30, months: ['2024-01'],
    }),
    ledgerCase('vacío', [], { today: '2024-02-29', days: 3, months: ['2024-02'] }),
  ],
}) + '\n');
