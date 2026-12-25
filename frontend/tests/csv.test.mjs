// Extractos del banco: importes exactos, formatos, filas omitidas y posibles
// duplicados (D-47 a D-49). Regla común: nunca se importa otra cifra.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, line, account } from './fake-dom.mjs';

const { parseCsv, decodeCsv, planImport, createCsvImport } = await import('../../js/data/csv.mjs');
const { MAX_AMOUNT } = await import('../../js/core/document.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');

const amounts = (text, currency) => parseCsv(text, currency).rows.map(r => r.amount);
const reasons = text => parseCsv(text).skipped.map(s => s.reason);

test('D-47: los tres ejemplos del informe se leen bien o se rechazan', () => {
  // «1.234» solo: puede ser mil doscientos o uno con tres decimales.
  assert.deepEqual(amounts('01/02/2026;Compra;1.234'), []);
  assert.match(reasons('01/02/2026;Compra;1.234')[0], /ambiguo/);
  // Con otro importe que aclara el formato, se lee entero.
  assert.deepEqual(amounts('01/02/2026;A;1.234\n02/02/2026;B;-12,50'), [1234, -12.5]);
  assert.deepEqual(amounts('01/02/2026;A;1,234.56'), [1234.56]);
  assert.deepEqual(amounts('01/02/2026,A,"1,234.56"'), [1234.56]);
  assert.deepEqual(amounts('01/02/2026,Compra,"-12,50"'), [-12.5]);
});

test('D-47: formatos de importe', () => {
  for (const [text, expected] of [
    ['1.234,56', 1234.56], ['1.234.567,8', 1234567.8], ['1.234.567', 1234567], ['1,234,567.89', 1234567.89], ["1'234.50", 1234.5],
    ['1 234,50', 1234.5], ['1 234,50 €', 1234.5], ['€ 12,50', 12.5], ['12,50 EUR', 12.5], ['-12,50€', -12.5],
    ['−12,50', -12.5], ['12,50-', -12.5], ['(12,50)', -12.5], ['+12,50', 12.5], ['12', 12], ['1234', 1234], ['12.5', 12.5],
    ['9.999.999.999.999,99', MAX_AMOUNT],
  ]) assert.deepEqual(amounts(`01/02/2026;X;${text}`, 'EUR'), [expected], text);
  for (const [text, reason] of [
    ['12,345', /ambiguo/], ['1234,567', /decimales/], ['0.505', /decimales/], ['1.23.456,00', /no se entiende/], ['12 50', /no se entiende/],
    ['1.234,56.78', /no se entiende/], ['--5', /no se entiende/], ['(-5,00)', /no se entiende/], ['1e3', /no se entiende/], ['', /sin importe/], ['abc', /no se entiende/],
    ['0,00', /cero/], ['10.000.000.000.000,00', /máximo/], ['9'.repeat(400), /máximo/], ['12,50 USD', /divisa/], ['$12.50', /divisa/],
  ]) {
    const r = parseCsv(`01/02/2026;X;${text}`, 'EUR');
    assert.deepEqual(r.rows, [], text);
    assert.match(r.skipped[0].reason, reason, text);
  }
  assert.deepEqual(amounts('01/02/2026;X;$12.50', 'USD'), [12.5]);
});

test('D-47: si el archivo mezcla formatos, solo se leen los importes inequívocos', () => {
  const r = parseCsv('01/02/2026;A;12,50\n01/02/2026;B;12.50\n01/02/2026;C;1.234');
  assert.deepEqual(r.rows.map(x => x.amount), [12.5, 12.5]);
  assert.match(r.skipped[0].reason, /ambiguo/);
});

test('D-47: una coma decimal sin comillas no parte el importe', () => {
  for (const text of ['01/02/2026,Café 3,50,-2.24', '01/02/2026,Compra,-12,50', '01/02/2026,Compra,1,234.56', 'Fecha,Concepto,Importe\n01/02/2026,Compra,-12,5']) {
    const r = parseCsv(text);
    assert.deepEqual(r.rows, [], text);
    assert.equal(r.skipped.length, 1, text);
  }
  // Con la cabecera de acuerdo, no hay duda: la última columna es el saldo.
  assert.deepEqual(amounts('Fecha,Concepto,Importe,Saldo\n01/02/2026,Compra,-12,50'), [-12]);
  // Un separador suelto en la descripción desplaza las columnas.
  const shifted = parseCsv('01/02/2026,A,-5.00\n02/02/2026,Menú, 50,-7.00\n03/02/2026,C,-9.00');
  assert.deepEqual(shifted.rows.map(x => x.amount), [-5, -9]);
  assert.match(shifted.skipped[0].reason, /columnas/);
});

test('D-130: recortar una descripción larga no deja medio emoji', () => {
  const [row] = parseCsv(`01/02/2026;${'x'.repeat(119)}🍕 cena;12,50`).rows;
  assert.equal(row.desc, 'x'.repeat(119));
  assert.equal(parseCsv(`01/02/2026;${'x'.repeat(118)}🍕 cena;12,50`).rows[0].desc, 'x'.repeat(118) + '🍕');
});

test('D-48: 600 filas son 600 movimientos', () => {
  const text = Array.from({ length: 600 }, (_, i) => `01/02/2026;Fila ${i};-${i + 1},10`).join('\n');
  const r = parseCsv(text);
  assert.equal(r.rows.length, 600);
  assert.deepEqual(r.skipped, []);
});

test('D-48: fecha valor, tabuladores, días de una cifra y separador entre comillas', () => {
  assert.deepEqual(parseCsv('1/2/2026;3/2/2026;Compra;-5,00;100,00').rows, [{ line: 1, date: '2026-02-01', desc: 'Compra', amount: -5 }]);
  assert.deepEqual(parseCsv('2026-02-01\tCompra, con coma\t-5,00').rows[0].desc, 'Compra, con coma');
  assert.deepEqual(parseCsv('01-02-2026;"Bar; ""El Punto"""\t;-5,00').rows[0].desc, 'Bar; "El Punto"');
  assert.deepEqual(parseCsv('01.02.2026;"Dos\nlíneas";-5,00\n02.02.2026;B;-6,00').rows.map(r => [r.desc, r.line]), [['Dos líneas', 1], ['B', 3]]);
});

test('D-48: la cabecera dice qué columna es cada una y el resto se explica', () => {
  const r = parseCsv([
    'Cuenta;ES00', '', 'F. Operación;Fecha valor;Saldo;Concepto;Importe (€)',
    '01/02/2026;02/02/2026;1.000,00;Nómina;1.500,00', '02/02/2026;02/02/2026;995,00;Café;-5,00',
    '31/02/2026;02/02/2026;1,00;Imposible;-5,00', '03/02/2026;02/02/2026;1,00;;-5,00', 'Total;;;;1.495,00',
  ].join('\r\n'));
  assert.deepEqual(r.rows.map(x => [x.date, x.desc, x.amount]), [['2026-02-01', 'Nómina', 1500], ['2026-02-02', 'Café', -5]]);
  assert.equal(r.headers, 2);
  assert.deepEqual(r.skipped.map(s => s.line), [6, 7, 8]);
  assert.match(r.skipped[0].reason, /fecha/);
  assert.match(r.skipped[1].reason, /descripción/);
  assert.match(r.skipped[2].reason, /fecha/);
});

test('D-48: lo que no se puede interpretar con seguridad detiene el archivo', () => {
  for (const [text, reason] of [
    ['', /vacío/], ['hola', /ningún movimiento/],
    ['Fecha;Concepto;Cargo;Abono\n01/02/2026;Compra;5,00;\n02/02/2026;Nómina;;9,00', /cargos y abonos/],
    ['01/02/2026;Compra;5,00;\n02/02/2026;Nómina;;9,00', /cargos y abonos/],
    ['01/02/2026;A;-5,00\n12/31/2026;B;-5,00', /mes\/día\/año/],
    ['01/02/2026;"A;-5,00\n02/02/2026;B;-6,00', /comillas/],
    ['Fecha;Concepto;Saldo\n01/02/2026;A;5,00', /importe/],
  ]) {
    const r = parseCsv(text);
    assert.match(r.error, reason, text);
    assert.deepEqual(r.rows, []);
  }
  // Un día imposible suelto no cambia el formato de un archivo español.
  const r = parseCsv('25/02/2026;A;-5,00\n12/31/2026;B;-5,00');
  assert.equal(r.rows.length, 1);
  assert.match(r.skipped[0].reason, /fecha/);
});

test('D-48: se detecta Windows-1252 además de UTF-8 y UTF-16', () => {
  const bytes = (...b) => new Uint8Array(b).buffer;
  assert.equal(decodeCsv(bytes(0x4e, 0xf3, 0x6d, 0x69, 0x6e, 0x61, 0x20, 0x80)), 'Nómina €');
  assert.equal(decodeCsv(new TextEncoder().encode('Nómina').buffer), 'Nómina');
  assert.equal(decodeCsv(bytes(0xef, 0xbb, 0xbf, 0x41)), 'A');
  assert.equal(decodeCsv(bytes(0xff, 0xfe, 0x41, 0x00, 0xf3, 0x00)), 'Aó');
});

// ---- U-46: extractos de otros países ----
const NOW = new Date(2026, 11, 25);
const read = (text, currency) => {
  const r = parseCsv(text, currency, NOW);
  return r.error || r.rows.map(x => [x.date, x.desc, x.amount]);
};

test('U-46: cabeceras de bancos en los diez idiomas de la app', () => {
  for (const [name, currency, text, expected] of [
    ['gl', 'EUR', 'Data;Concepto;Importe;Saldo\n23/12/2026;Aluguer;-800,00;1,00', ['2026-12-23', 'Aluguer', -800]],
    ['en', 'GBP', 'Date,Transaction Description,Amount (GBP),Balance\n23/12/2026,Rent,-800.00,1.00', ['2026-12-23', 'Rent', -800]],
    ['pt', 'EUR', 'Data mov.;Data valor;Descrição;Montante;Saldo\n23-12-2026;24-12-2026;Renda;-800,00;10,00', ['2026-12-23', 'Renda', -800]],
    ['pt, «Valor»', 'BRL', 'Data;Descrição;Valor\n23/12/2026;Renda;-800,00', ['2026-12-23', 'Renda', -800]],
    ['de, Sparkasse', 'EUR', '"Auftragskonto";"Buchungstag";"Valutadatum";"Buchungstext";"Verwendungszweck";"Beguenstigter/Zahlungspflichtiger";"Betrag";"Waehrung"\n'
      + '"DE1";"23.12.26";"24.12.26";"KARTENZAHLUNG";"Miete";"Haus";"-850,00";"EUR"', ['2026-12-23', 'Miete', -850]],
    ['de, ING', 'EUR', 'Buchung;Wertstellungsdatum;Auftraggeber/Empfänger;Buchungstext;Verwendungszweck;Betrag;Währung\n'
      + '23.12.2026;24.12.2026;Rewe;Lastschrift;Einkauf;-12,30;EUR', ['2026-12-23', 'Einkauf', -12.3]],
    ['fr', 'EUR', 'Date;Date de valeur;Libellé;Montant;Solde\n23/12/2026;24/12/2026;Courses;-12,30;100,00', ['2026-12-23', 'Courses', -12.3]],
    ['it', 'EUR', 'Data valuta;Data contabile;Descrizione;Importo\n24/12/2026;23/12/2026;Affitto;-800,00', ['2026-12-23', 'Affitto', -800]],
    ['it, «Valuta» es la divisa', 'EUR', 'Data;Operazione;Dettagli;Contabilizzazione;Valuta;Importo\n23/12/2026;Spesa;Esselunga;SI;EUR;-12,30', ['2026-12-23', 'Esselunga', -12.3]],
    ['ja', 'JPY', '取引日,内容,入出金(円),取引後残高(円)\n2026年12月5日,家賃,"-80,000円","1,000円"', ['2026-12-05', '家賃', -80000]],
    ['zh', 'CNY', '交易日期,交易说明,金额,余额\n2026-12-05,房租,-3000.00,100.00', ['2026-12-05', '房租', -3000]],
    ['ru', 'RUB', 'Дата;Описание;Сумма;Остаток\n05.12.2026;Аренда;-30000,00;100,00', ['2026-12-05', 'Аренда', -30000]],
  ]) assert.deepEqual(read(text, currency), [expected], name);
});

test('U-46: cargos y abonos en dos columnas, o dos importes, siguen sin adivinarse', () => {
  for (const text of ['Date;Libellé;Débit;Crédit\n23/12/2026;Courses;12,30;', 'Date,Description,Paid in,Paid out\n23/12/2026,Rent,,800.00',
    '日付,摘要,支払い金額,預かり金額,差引残高\n2026/12/5,家賃,80000,,1000', '交易日期,收入,支出,余额\n2026-12-05,,3000.00,100.00']) {
    assert.match(read(text), /separa cargos y abonos/, text);
  }
  assert.match(read('Дата операции;Сумма операции;Сумма платежа;Описание\n05.12.2026;-30000,00;-30000,00;Аренда'), /varias columnas de importe/);
});

test('U-46: el año puede ir delante o con dos cifras, si no hay duda de cuál es', () => {
  const dates = (...list) => { const r = read(list.map((d, i) => `${d};M${i};-1,20`).join('\n')); return typeof r === 'string' ? r : r.map(x => x[0]).join(' '); };
  assert.equal(dates('2026/12/05', '2026.1.3', '2026-02-01'), '2026-12-05 2026-01-03 2026-02-01');
  assert.equal(dates('05/12/26', '30/12/26'), '2026-12-05 2026-12-30');
  assert.equal(dates('01/12/26', '15/12/26'), '2026-12-01 2026-12-15', 'del 2001 al 2015 no es un extracto');
  assert.equal(dates('26/12/05', '26/12/30'), '2026-12-05 2026-12-30');
  assert.equal(dates('24.12.26', '25.12.26'), '2026-12-24 2026-12-25', 'con puntos, el año va detrás');
  assert.equal(dates('05/12/2026', '30/12/26'), '2026-12-05 2026-12-30');
  // «24/12/26» puede ser de 2024 o de 2026; de 1999 no hay extractos con dos cifras.
  for (const list of [['24/12/26', '25/12/26'], ['05/12/99', '30/12/99']]) assert.match(dates(...list), /dos cifras y no se sabe/, list[0]);
  for (const list of [['12/24/26', '12/25/26'], ['12/01/26', '12/25/26']]) assert.match(dates(...list), /mes\/día\/año/, list[0]);
  const r = parseCsv('2026/02/30;Pan;-1,20\n2026/2/3;Agua;-2,20', 'EUR', NOW);
  assert.deepEqual([r.rows.length, r.skipped.map(s => s.line)], [1, [1]], 'el 30 de febrero no existe');
});

test('U-46: en una divisa sin decimales, «80,000» son ochenta mil', () => {
  assert.deepEqual(amounts('2026/12/05;A;80,000\n2026/12/06;B;-1.500', 'JPY'), [80000, -1500]);
  assert.deepEqual(amounts('2026/12/05;A;80,000', 'EUR'), [], 'en euros sigue siendo ambiguo');
  assert.deepEqual(amounts('2026/12/05;A;-80,000円\n2026/12/05;B;¥500', 'JPY'), [-80000, 500]);
});

test('U-46: la codificación antigua de cada idioma no deja descripciones ilegibles', () => {
  const bytes = hex => Uint8Array.from(hex.match(/../g), x => parseInt(x, 16));
  const spanish = bytes('436166e920636f6e206c65f16120' + '80'); // «Café con leña €» en Windows-1252
  try {
    for (const [lang, hex, text] of [['ru', 'c4e0f2e03bd1f3ecece0', 'Дата;Сумма'], ['ja', '93fa95742c8be08a7a', '日付,金額'], ['zh', 'c8d5c6da2cbdf0b6ee', '日期,金额']]) {
      useTable(lang, {});
      assert.equal(decodeCsv(bytes(hex)), text);
      assert.equal(decodeCsv(spanish), 'Café con leña €', `un extracto español con la app en ${lang}`);
    }
  } finally { useTable('es', null); }
});

const CSV = '01/02/2026;Tienda;-20,00\n01/02/2026;Tienda;20,00\n01/02/2026;Café;-2,00\n01/02/2026;Café;-2,00';
const targets = { bank: 'banco', income: 'otros', expense: 'comida' };
const toEntry = (x, i) => ({
  id: 'e' + i, n: i, date: x.date, desc: x.desc,
  lines: x.amount > 0
    ? [line('banco', x.amount, 0), line('otros', 0, x.amount)]
    : [line('comida', -x.amount, 0), line('banco', 0, -x.amount)],
});

test('D-49: cargo y devolución entran, y las repeticiones se cuentan', () => {
  const { rows } = parseCsv(CSV);
  assert.deepEqual(planImport(rows, [], targets).map(p => p.status), ['new', 'new', 'new', 'new']);
  // Con el cargo y un solo café ya apuntados, faltan la devolución y el otro café.
  const some = [toEntry(rows[0], 1), toEntry(rows[2], 2)];
  assert.deepEqual(planImport(rows, some, targets).map(p => p.status), ['duplicate', 'new', 'duplicate', 'new']);
  // Reimportar no añade nada; en otra cuenta del banco son otros movimientos.
  const all = rows.map(toEntry);
  assert.ok(planImport(rows, all, targets).every(p => p.status === 'duplicate'));
  assert.ok(planImport(rows, all, { ...targets, bank: 'ahorro' }).every(p => p.status === 'new'));
  assert.deepEqual(planImport(rows, [], { ...targets, expense: '' }).map(p => p.status), ['orphan', 'new', 'orphan', 'orphan']);
});

// ---- Formulario ----
const accounts = [account('banco', 'Activo'), account('otros', 'Ingreso'), account('comida', 'Gasto')];
let ui;
beforeEach(() => {
  globalThis.FileReader = class {
    readAsArrayBuffer(f) { this.result = f; this.onload(); }
  };
  const dom = installDom();
  const ctx = makeCtx({ accounts });
  ctx.sync = { offline: false, conflict: null, flush: async () => true };
  ctx.backup = { takeSnapshot: async () => { ctx.snapshots = (ctx.snapshots || 0) + 1; return ctx.failure ?? null; } };
  ctx.views.journal = { clearFilters() {}, jumpToMonth() {} };
  const csv = createCsvImport(ctx);
  csv.bind();
  ui = {
    ...dom, ctx,
    load(text) {
      dom.$('btnCsv').click();
      dom.$('csvBank').value = 'banco'; dom.$('csvIncome').value = 'otros'; dom.$('csvExpense').value = 'comida';
      dom.$('csvFileInput').handlers.change({ target: { files: [new TextEncoder().encode(text).buffer], value: 'x' } });
    },
    tick: (index, checked) => dom.$('csvPreview').handlers.change({ target: { dataset: { csvDup: String(index) }, checked } }),
    save: () => dom.$('btnSaveCsv').click(),
    preview: () => dom.$('csvPreview').innerHTML,
  };
});

test('la vista previa enseña totales, filas omitidas y motivos antes de importar', async () => {
  ui.load('Fecha;Concepto;Importe\n01/02/2026;Nómina;1.500,00\n02/02/2026;Café;-2,50\n30/02/2026;X;-5,00');
  assert.match(ui.preview(), /3 filas leídas/);
  assert.match(ui.preview(), /1\.?500,00 €/);
  assert.match(ui.preview(), /2,50 €/);
  assert.match(ui.preview(), /1 omitida[\s\S]*fecha[\s\S]*línea 4/);
  assert.equal(ui.$('btnSaveCsv').disabled, false);
  await ui.save();
  assert.equal(ui.ctx.snapshots, 1);
  assert.deepEqual(ui.ctx.state.entries.map(e => [e.date, e.desc, e.lines[0].accountId, e.lines[0].debit]),
    [['2026-02-01', 'Nómina', 'banco', 1500], ['2026-02-02', 'Café', 'comida', 2.5]]);
  assert.match(ui.ctx.alerts[0].message, /2 movimientos[\s\S]*1 fila/);
});

test('D-108: un extracto enorme se rechaza sin leerlo', () => {
  ui.load(CSV);
  assert.equal(ui.$('btnSaveCsv').disabled, false);
  globalThis.FileReader = class { readAsArrayBuffer() { assert.fail('se ha leído'); } };
  ui.$('csvFileInput').handlers.change({ target: { files: [{ size: 50 * 1024 * 1024 + 1 }], value: 'x' } });
  assert.match(ui.$('csvError').textContent, /como máximo, 50 MB/);
  assert.equal(ui.$('btnSaveCsv').disabled, true, 'sigue ofreciendo el extracto anterior');
});

test('los posibles duplicados salen desmarcados y se pueden elegir', async () => {
  ui.load(CSV);
  await ui.save();
  assert.equal(ui.ctx.state.entries.length, 4);
  ui.load(CSV);
  assert.match(ui.preview(), /4 posibles duplicados/);
  assert.equal((ui.preview().match(/type="checkbox"/g) || []).length, 4);
  assert.doesNotMatch(ui.preview(), /checkbox"[^>]* checked/);
  assert.equal(ui.$('btnSaveCsv').disabled, true, 'reimportar no añade nada');
  ui.tick(1, true);
  assert.equal(ui.$('btnSaveCsv').disabled, false);
  await ui.save();
  assert.equal(ui.ctx.state.entries.length, 5);
});

test('sin cuenta de destino no se importa y se cuenta', async () => {
  ui.load(CSV);
  ui.$('csvExpense').value = '';
  ui.$('csvExpense').handlers.change();
  assert.match(ui.preview(), /3 pagos sin cuenta de destino/);
  await ui.save();
  assert.equal(ui.ctx.state.entries.length, 1);
});

test('si no se puede hacer la copia previa, se pregunta y cancelar no cambia nada', async () => {
  for (const failure of ['offline', 500]) {
    ui.ctx.failure = failure;
    ui.ctx.answers.confirm = false;
    ui.load(CSV);
    await ui.save();
    assert.equal(ui.ctx.state.entries.length, 0);
  }
  assert.equal(ui.ctx.confirms.length, 2);
  ui.ctx.answers.confirm = true;
  await ui.save();
  assert.equal(ui.ctx.state.entries.length, 4);
});

test('un extracto que empieza por lo más reciente se numera en orden cronológico', async () => {
  ui.load('02/02/2026;Último;-3,00\n01/02/2026;Segundo;-2,00\n01/02/2026;Primero;-1,00');
  await ui.save();
  const sorted = [...ui.ctx.state.entries].sort(globalThis.NR.compareEntries);
  assert.deepEqual(sorted.map(e => e.desc), ['Primero', 'Segundo', 'Último']);
});
