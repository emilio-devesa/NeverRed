// Documento contable: las reglas de la interfaz deben coincidir con las del
// servidor. Se ejecuta el validador real de Python sobre los mismos casos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

globalThis.NR = createRequire(import.meta.url)('../../lib/contabilidad.js');
const { validateDocument, repairDocument, fingerprint, compareLedgers } = await import('../../js/core/document.mjs');
const { isCalendarDate } = await import('../../js/core/util.mjs');
const { openingLines } = await import('../../js/data/welcome.mjs');
const { parseCsv } = await import('../../js/data/csv.mjs');

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

const lines = (a = 10, b = a) => [
  { accountId: 'a1', debit: a, credit: 0 }, { accountId: 'a2', debit: 0, credit: b }];
function doc(change = () => {}) {
  const d = {
    accounts: [
      { id: 'a1', code: '570', name: 'Caja', type: 'Activo', archived: false },
      { id: 'a2', code: '100', name: 'Capital', type: 'Patrimonio', archived: false }],
    entries: [{ id: 'e1', n: 1, date: '2026-01-15', desc: 'Compra', lines: lines() }],
    seq: 2, currency: 'EUR', budgets: { a1: 50 },
    recurring: [{ id: 'r1', desc: 'Alquiler', day: 5, lines: lines(), lastRun: '2026-01' }],
  };
  return change(d) ?? d;
}

const CASES = {
  'válido': doc(),
  'vacío': {},
  'no es objeto': [],
  'lastRun null (D-29)': doc(d => { d.recurring[0].lastRun = null; }),
  'sin lastRun': doc(d => { delete d.recurring[0].lastRun; }),
  'plantilla con cuenta borrada (D-31)': doc(d => { d.recurring[0].lines[0].accountId = 'zz'; }),
  'plantilla sin descripción': doc(d => { d.recurring[0].desc = ' '; }),
  'día 29': doc(d => { d.recurring[0].day = 29; }),
  'plantillas repetidas': doc(d => { d.recurring.push({ ...d.recurring[0] }); }),
  'descuadrado (D-30)': doc(d => { d.entries[0].lines = lines(100, 500); }),
  '30 de febrero (D-32)': doc(d => { d.entries[0].date = '2026-02-30'; }),
  '29 de febrero bisiesto': doc(d => { d.entries[0].date = '2028-02-29'; }),
  '29 de febrero de 1900': doc(d => { d.entries[0].date = '1900-02-29'; }),
  'año de cinco cifras': doc(d => { d.entries[0].date = '20266-01-01'; }),
  'sin líneas (D-38)': doc(d => { delete d.entries[0].lines; }),
  'una línea': doc(d => { d.entries[0].lines.pop(); }),
  'línea nula': doc(d => { d.entries[0].lines[0] = null; }),
  'asiento nulo': doc(d => { d.entries[0] = null; }),
  'cuenta desconocida': doc(d => { d.entries[0].lines[0].accountId = 'zz'; }),
  'cuenta en una lista (D-99)': doc(d => { d.entries[0].lines[0].accountId = ['a1']; }),
  'cuenta en un objeto (D-99)': doc(d => { d.recurring[0].lines[0].accountId = {}; }),
  'tres decimales': doc(d => { d.entries[0].lines = lines(1.005); }),
  'dos decimales': doc(d => { d.entries[0].lines = lines(0.29); }),
  'importe de texto': doc(d => { d.entries[0].lines = lines('12.50'); }),
  'texto no numérico': doc(d => { d.entries[0].lines = lines('doce'); }),
  'importe null': doc(d => { d.entries[0].lines[0].credit = null; }),
  'importe booleano': doc(d => { d.entries[0].lines = lines(true); }),
  'importe máximo': doc(d => { d.entries[0].lines = lines(9999999999999.99); }),
  'por encima del máximo': doc(d => { d.entries[0].lines = lines(10000000000000); }),
  'número con exponente': doc(d => { d.entries[0].lines = lines(1e22); }),
  'texto con exponente': doc(d => { d.entries[0].lines = lines('1e3'); }),
  'texto con guion bajo': doc(d => { d.entries[0].lines = lines('1_000'); }),
  'cifras de otro alfabeto': doc(d => { d.entries[0].lines = lines('١٢'); }),
  'texto con ceros de más': doc(d => { d.entries[0].lines = lines('1.230'); }),
  'texto sin parte entera': doc(d => { d.entries[0].lines = lines('.5'); }),
  'texto con signo más': doc(d => { d.entries[0].lines = lines('+5'); }),
  'presupuesto por encima del máximo': doc(d => { d.budgets.a1 = 1e13; }),
  'negativo': doc(d => { d.entries[0].lines = lines(-5); }),
  'cero': doc(d => { d.entries[0].lines = lines(0); }),
  'debe y haber en la misma línea': doc(d => { d.entries[0].lines[0].credit = 10; }),
  'suma exacta 0,1 + 0,2': doc(d => {
    d.entries[0].lines = [{ accountId: 'a1', debit: 0.1 }, { accountId: 'a1', debit: 0.2 },
      { accountId: 'a2', credit: 0.3 }];
  }),
  'asientos repetidos': doc(d => { d.entries.push({ ...d.entries[0] }); }),
  'id con marcado': doc(d => { d.entries[0].id = '"><b>'; }),
  'id con punto y dos puntos': doc(d => { d.entries[0].id = 'a.b:c'; }),
  'cuentas repetidas': doc(d => { d.accounts[1].id = 'a1'; }),
  'tipo desconocido': doc(d => { d.accounts[0].type = 'Otro'; }),
  'cuenta sin nombre': doc(d => { d.accounts[0].name = ''; }),
  'código numérico': doc(d => { d.accounts[0].code = 570; }),
  'cuentas no es lista': doc(d => { d.accounts = {}; }),
  'divisa inválida': doc(d => { d.currency = 'euro'; }),
  'divisa null': doc(d => { d.currency = null; }),
  'seq cero': doc(d => { d.seq = 0; }),
  'seq con exponente (D-99)': doc(d => { d.seq = 1e21; }),
  'presupuesto negativo': doc(d => { d.budgets.a1 = -1; }),
  'presupuesto de texto vacío': doc(d => { d.budgets.a1 = ''; }),
  'presupuestos en lista': doc(d => { d.budgets = []; }),
  'recurrentes null': doc(d => { d.recurring = null; }),
  'asiento sin descripción (D-63)': doc(d => { delete d.entries[0].desc; }),
  'descripción numérica (D-63)': doc(d => { d.entries[0].desc = 5; }),
  'descripción vacía': doc(d => { d.entries[0].desc = ''; }),
  'plantilla sin id (D-63)': doc(d => { delete d.recurring[0].id; }),
  'plantilla con id null (D-63)': doc(d => { d.recurring[0].id = null; }),
  'día booleano (D-63)': doc(d => { d.recurring[0].day = true; }),
  'presupuesto huérfano (D-63)': doc(d => { d.budgets.zz = 5; }),
  'id de cuenta con salto final (D-63)': doc(d => {
    d.accounts[0].id = 'a1\n'; d.entries[0].lines[0].accountId = 'a1\n';
    d.recurring[0].lines = d.entries[0].lines; d.budgets = { 'a1\n': 5 };
  }),
  'id de asiento con salto final (D-63)': doc(d => { d.entries[0].id = 'e1\n'; }),
  'id de plantilla con salto final (D-63)': doc(d => { d.recurring[0].id = 'r1\n'; }),
  'fecha con salto final (D-63)': doc(d => { d.entries[0].date = '2026-01-15\n'; }),
  'fecha con cifras de otro alfabeto (D-63)': doc(d => { d.entries[0].date = '٢٠٢٦-01-15'; }),
  'divisa con salto final (D-63)': doc(d => { d.currency = 'EUR\n'; }),
  'marca con salto final (D-63)': doc(d => { d.recurring[0].lastRun = '2026-01\n'; }),
  'marca con el mes 13 (D-87)': doc(d => { d.recurring[0].lastRun = '2026-13'; }),
  'marca con el mes 00 (D-87)': doc(d => { d.recurring[0].lastRun = '2026-00'; }),
};
// Lo que aceptaba la 2.9.2 y ya no: tiene que repararse al cargar.
const REPAIRABLE = Object.keys(CASES).filter(k => /\(D-63\)|\(D-87\)|D-29/.test(k) && !/alfabeto/.test(k));

/** Los dos validadores, el de aquí y el de Python, coinciden en cada caso. */
function sameVerdict(cases) {
  const out = execFileSync('python3', ['-B', '-c', [
    'import json, sys', 'sys.path.insert(0, "backend")', 'import validation, money',
    'cases = money.parse_json_exact(sys.stdin.read())',
    'print(json.dumps({k: validation.validate_data(v) for k, v in cases.items()}))',
  ].join('\n')], {
    cwd: ROOT, input: JSON.stringify(cases), encoding: 'utf8', maxBuffer: 1 << 24,
    env: { ...process.env, NEVERRED_DB: path.join(os.tmpdir(), 'nr-sin-usar.db'), NEVERRED_FAST_HASH: '1' },
  });
  const server = JSON.parse(out);
  for (const [name, value] of Object.entries(cases)) {
    const mine = validateDocument(value);
    assert.equal(mine === null, server[name] === null,
      `«${name}»: interfaz=${mine} · servidor=${server[name]}`);
  }
}

test('la interfaz acepta y rechaza lo mismo que validate_data()', () => sameVerdict(CASES));

test('D-99: cada campo, con cada valor raro, tiene el mismo veredicto en los dos lados', () => {
  const ODD = [null, true, 0, 1, -1, 28, 29, 0.1, 1.005, 1e13, 1e21, '', ' ', 'a1', 'zz', 'é', 'x'.repeat(65),
    '10', '10.50', ' 10 ', '1e2', '-0', '5.', '2024-02-29', '2026-02-29', '0000-01-01', '2026-01', '2026-13',
    'EUR', 'Activo', [], ['a1'], {}, { a: 1 }];
  const paths = [];
  const walk = (node, at) => Object.keys(node).forEach(k => {
    paths.push([...at, k]);
    if (node[k] && typeof node[k] === 'object') walk(node[k], [...at, k]);
  });
  walk(doc(), []);
  const cases = {};
  for (const at of paths) {
    for (const odd of ODD) {
      const d = doc();
      at.slice(0, -1).reduce((o, k) => o[k], d)[at.at(-1)] = odd;
      cases[`${at.join('.')} = ${JSON.stringify(odd)}`] = d;
    }
  }
  assert.ok(Object.keys(cases).length > 1000);
  sameVerdict(cases);
});

test('D-63: lo guardado por versiones anteriores se repara igual en los dos lados', () => {
  const broken = Object.fromEntries(REPAIRABLE.map(k => [k, structuredClone(CASES[k])]));
  broken['todo a la vez'] = doc(d => {
    delete d.entries[0].desc;
    d.entries.push({ ...d.entries[0], id: 'e2', desc: null });
    d.recurring.push({ ...d.recurring[0], id: 'plantilla-1' }, { ...d.recurring[0], id: undefined, day: true });
    d.recurring[0] = { ...d.recurring[0], id: undefined };
    d.budgets.zz = 5;
  });
  const out = execFileSync('python3', ['-B', '-c', [
    'import json, sys', 'sys.path.insert(0, "backend")', 'import validation',
    'cases = json.loads(sys.stdin.read())',
    'print(json.dumps({k: [validation.repair_data(v), validation.validate_data(v)] for k, v in cases.items()}))',
  ].join('\n')], {
    cwd: ROOT, input: JSON.stringify(broken), encoding: 'utf8',
    env: { ...process.env, NEVERRED_DB: path.join(os.tmpdir(), 'nr-sin-usar.db'), NEVERRED_FAST_HASH: '1' },
  });
  const server = JSON.parse(out);
  for (const [name, value] of Object.entries(broken)) {
    const notes = [];
    const mine = JSON.parse(JSON.stringify(repairDocument(value, notes)));
    assert.equal(validateDocument(mine), null, name);
    assert.deepEqual(mine, server[name][0], name);
    assert.equal(server[name][1], null, name);
    if (!name.includes('D-29')) assert.ok(notes.length > 0, 'sin aviso: ' + name);
  }
  assert.equal(broken['asiento sin descripción (D-63)'].entries[0].desc, 'Sin descripción');
  assert.equal(broken['descripción numérica (D-63)'].entries[0].desc, '5');
  assert.deepEqual(broken['presupuesto huérfano (D-63)'].budgets, { a1: 50 });
  const ids = broken['todo a la vez'].recurring.map(r => r.id);
  assert.equal(new Set(ids).size, 3);
  // Un documento correcto no cambia ni genera avisos.
  const notes = [];
  assert.deepEqual(repairDocument(doc(), notes), doc());
  assert.deepEqual(notes, []);
});

test('D-63: buscar no falla con un asiento sin descripción', async () => {
  const { installDom, makeCtx } = await import('./fake-dom.mjs');
  const { createJournalView } = await import('../../js/views/journal.mjs');
  const { createLedgerView } = await import('../../js/views/ledger.mjs');
  const { $ } = installDom();
  const d = CASES['asiento sin descripción (D-63)'];
  const ctx = makeCtx({ accounts: d.accounts, entries: d.entries });
  $('searchDiario').value = 'caja';
  $('filterFrom').value = '2026-01-01';
  createJournalView(ctx).render();
  assert.match($('diarioList').innerHTML, /<time datetime="2026-01-15">15\/01\/2026<\/time>/);
  $('mayorSearch').value = '2026';
  $('mayorAccount').value = 'a1';
  createLedgerView(ctx).render();
  assert.match($('mayorTable tbody') ? $('mayorTable').querySelector('tbody').innerHTML : '', /<td>15\/01\/2026<\/td>/);
});

test('el motivo nombra el elemento culpable', () => {
  assert.match(validateDocument(CASES['plantilla con cuenta borrada (D-31)']), /plantilla mensual «Alquiler»/);
  assert.match(validateDocument(CASES['30 de febrero (D-32)']), /«Compra» \(2026-02-30\)/);
  assert.match(validateDocument(CASES['tres decimales']), /1\.005/);
  assert.match(validateDocument(CASES['por encima del máximo']), /«Compra».*máximo/);
});

test('un lastRun null de la 2.9.1 se repara solo (D-29)', () => {
  const d = repairDocument(CASES['lastRun null (D-29)']);
  assert.equal(validateDocument(d), null);
  assert.equal(repairDocument(null), null);
});

test('la huella depende del contenido, no del orden de las claves', () => {
  const a = doc();
  const b = JSON.parse(JSON.stringify(a), (k, v) => (v && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.entries(v).reverse()) : v));
  assert.equal(fingerprint(a), fingerprint(b));
  b.entries[0].lines[0].debit = 10.01;
  assert.notEqual(fingerprint(a), fingerprint(b));
});

test('D-103: en qué se diferencian dos copias del libro', () => {
  const none = { here: 0, there: 0, changed: 0, other: false };
  // Los importes son números aquí y pueden llegar como texto; el número de asiento no cuenta.
  const theirs = doc(d => { d.entries[0].n = 7; d.entries[0].lines[0] = { credit: '0', debit: '10.00', accountId: 'a1' }; });
  assert.deepEqual(compareLedgers(doc(), theirs), none);
  assert.deepEqual(compareLedgers({}, {}), none);
  const entry = id => ({ ...doc().entries[0], id });
  const more = (...ids) => doc(d => { d.entries.push(...ids.map(entry)); });
  assert.deepEqual(compareLedgers(more('x', 'y'), more('z')), { ...none, here: 2, there: 1 });
  for (const change of [e => { e.date = '2026-01-16'; }, e => { e.desc = 'Otra'; }, e => { e.lines = lines(10.01); }]) {
    assert.deepEqual(compareLedgers(doc(), doc(d => change(d.entries[0]))), { ...none, changed: 1 });
  }
  for (const change of [d => { d.accounts[0].name = 'Efectivo'; }, d => { d.budgets.a1 = 51; }, d => { d.recurring = []; }, d => { d.currency = 'USD'; }]) {
    assert.deepEqual(compareLedgers(doc(), doc(change)), { ...none, other: true });
  }
});

test('isCalendarDate solo acepta días reales', () => {
  for (const ok of ['2026-01-31', '2028-02-29', '2000-02-29']) assert.ok(isCalendarDate(ok), ok);
  for (const bad of ['2026-02-30', '2026-04-31', '2026-02-29', '2026-13-01', '2026-00-10', '0000-01-01', '', null]) {
    assert.ok(!isCalendarDate(bad), String(bad));
  }
});

test('el asiento de apertura siempre cuadra (D-30)', () => {
  const ids = { cash: 'a1', bank: 'a1', debt: 'a2', capital: 'a2' };
  for (const [cash, debt] of [[100, 500], [0, 500], [500, 500], [500, 100], [0.1, 0.3]]) {
    const value = doc(d => { d.entries[0].lines = openingLines({ cash, bank: 0, debt }, ids); });
    assert.equal(validateDocument(value), null, `${cash}/${debt}`);
  }
  assert.deepEqual(openingLines({ cash: 100, bank: 0, debt: 500 }, ids).at(-1),
    { accountId: 'a2', debit: 400, credit: 0 });
  assert.equal(openingLines({ cash: '', bank: '', debt: '' }, ids).length, 0);
  assert.equal(openingLines({ cash: -50, bank: 100, debt: 0 }, ids).length, 2);
});

test('el CSV del banco descarta y cuenta las fechas imposibles (D-32)', () => {
  const { rows, skipped } = parseCsv([
    '30/02/2026;Mal;-5,00', '31/04/2026;Mal;-5,00', '2026-02-30;Mal;-5,00',
    '15/01/2026;Enorme;99999999999999,00',
    '29/02/2028;Bien;-5,00', '15/01/2026;Nómina;1.500,25'].join('\n'));
  assert.equal(skipped.length, 4);
  assert.deepEqual(rows.map(r => [r.date, r.amount]), [['2028-02-29', -5], ['2026-01-15', 1500.25]]);
});

test('U-18: aceptar la bienvenida sin escribir nada no crea un asiento de apertura', () => {
  const ids = { cash: 'a', bank: 'b', debt: 'd', capital: 'c' };
  assert.deepEqual(openingLines({ cash: '', bank: '', debt: '' }, ids), []);
  const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
  for (const id of ['wCash', 'wBank', 'wDebt']) {
    const input = html.match(new RegExp(`<input[^>]*id="${id}"[^>]*>`))[0];
    assert.doesNotMatch(input, /\svalue=/, `${id} trae un importe inventado`);
  }
});
