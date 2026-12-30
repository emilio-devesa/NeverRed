// Importar y exportar copias: resumen, copia previa, divisa, unidad y mensajes
// por causa (D-50 a D-53 y S-19).
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx, line, account } from './fake-dom.mjs';

const { createBackup } = await import('../../js/data/backup.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { payloadOf } = await import('../../js/core/document.mjs');

const entry = (id, date, amount = 10) => ({ id, n: 1, date, desc: 'Compra ' + id, lines: [line('comida', amount, 0), line('banco', 0, amount)] });
const accounts = [account('banco', 'Activo'), account('comida', 'Gasto')];
const file = (over = {}) => ({
  schema_version: 2, amount_unit: 'decimal', currency: 'USD', accounts,
  entries: [entry('a', '2025-01-31'), entry('b', '2024-02-29')], seq: 3, budgets: {}, recurring: [], ...over,
});

const realFetch = globalThis.fetch;
let calls;
const answer = (status, body = {}) => ({ ok: status < 300, status, json: async () => body });

function open({ snapshot = () => answer(200, { ok: true }), replace = { kind: 'ok' }, flush = true, offline = false, state } = {}) {
  calls = [];
  const dom = installDom();
  const ctx = makeCtx({ accounts, entries: [entry('viejo', '2026-12-01')], ...state });
  ctx.sync = {
    conflict: null, offline, synced: 0,
    flush: async () => flush,
    replace: async doc => { calls.push('replace'); ctx.sent = doc; return replace; },
    markSynced() { this.synced++; },
  };
  ctx.store = { persist() {} };
  ctx.endSession = () => { ctx.currentUser = null; };
  for (const name of ['dashboard', 'ledger', 'accounts', 'reports']) ctx.views[name] = { render() {} };
  ctx.views.journal = createJournalView(ctx);
  globalThis.fetch = async (url, opts) => { calls.push(opts.method + ' ' + url); return snapshot(); };
  return { ...dom, ctx, backup: createBackup(ctx) };
}
beforeEach(() => { globalThis.fetch = realFetch; });

test('D-51: muestra un resumen, guarda la copia y solo entonces sustituye', async () => {
  const { ctx, backup } = open();
  await backup.importJson(JSON.stringify(file()));
  const [{ message }] = ctx.confirms;
  assert.match(message, /2 cuentas/);
  assert.match(message, /2 asientos, del 29\/02\/2024 al 31\/01\/2025/);
  assert.match(message, /USD/);
  assert.match(message, /Sustituirá.*2 cuentas y 1 asiento/s);
  assert.deepEqual(calls, ['POST /api/data/snapshots', 'replace']);
  assert.equal(ctx.state.entries.length, 2);
  assert.match(ctx.alerts[0].message, /importados correctamente/);
});

test('D-108: un archivo enorme se rechaza sin leerlo', () => {
  const { $, ctx, backup } = open();
  backup.bind();
  const read = [];
  globalThis.FileReader = class { readAsText(f) { read.push(f.size); } };
  const pick = size => { const target = { files: [{ size }], value: 'x' }; $('fileImport').handlers.change({ target }); return target.value; };
  assert.equal(pick(50 * 1024 * 1024 + 1), '', 'el mismo archivo se podrá volver a elegir');
  assert.match(ctx.alerts[0].message, /como máximo, 50 MB\.\n\nTus datos no han cambiado/);
  assert.deepEqual(read, []);
  pick(50 * 1024 * 1024);
  assert.deepEqual(read, [50 * 1024 * 1024]);
});

test('D-51: cancelar no cambia nada ni hace una copia', async () => {
  const { ctx, backup } = open();
  const before = JSON.stringify(ctx.state);
  ctx.answers.confirm = false;
  await backup.importJson(JSON.stringify(file()));
  assert.deepEqual(calls, []);
  assert.equal(JSON.stringify(ctx.state), before);
});

// Sin copia previa no se importa: cada causa tiene su mensaje y nada cambia.
for (const [name, options, expected] of [
  ['500', { snapshot: () => answer(500) }, /servidor ha fallado/],
  ['429', { snapshot: () => answer(429) }, /servidor ha fallado/],
  ['sin red', { snapshot: () => { throw new TypeError('corte'); } }, /Sin conexión/],
  ['401', { snapshot: () => answer(401) }, /sesión ha caducado/],
  ['modo sin conexión', { offline: true }, /Sin conexión/],
]) {
  test(`D-51 y D-53: si la copia previa falla (${name}), no se importa`, async () => {
    const { ctx, backup } = open(options);
    const before = JSON.stringify(ctx.state);
    await backup.importJson(JSON.stringify(file()));
    assert.ok(!calls.includes('replace'));
    assert.equal(JSON.stringify(ctx.state), before);
    assert.equal(ctx.saves, 0);
    assert.equal(ctx.alerts.length, 1);
    assert.match(ctx.alerts[0].message, expected);
    assert.doesNotMatch(ctx.alerts[0].message, /Archivo no válido/);
  });
}

for (const [name, replace, expected, adopted] of [
  ['400', { kind: 'rejected', status: 400, error: 'Motivo del servidor.' }, /Motivo del servidor\./, false],
  ['413', { kind: 'rejected', status: 413, error: 'Demasiado grande.' }, /Demasiado grande\./, false],
  ['409', { kind: 'conflict' }, /dos copias distintas/, false],
  ['500', { kind: 'network', status: 500 }, /servidor ha fallado.*solo en este navegador/s, true],
  ['sin red', { kind: 'network' }, /Sin conexión.*solo en este navegador/s, true],
]) {
  test(`D-53: el guardado responde ${name} y el mensaje dice la causa`, async () => {
    const { ctx, backup } = open({ replace });
    await backup.importJson(JSON.stringify(file()));
    assert.match(ctx.alerts[0].message, expected);
    assert.doesNotMatch(ctx.alerts[0].message, /Archivo no válido/);
    assert.equal(ctx.state.entries.length === 2, adopted);
  });
}

test('D-53: con cambios sin subir, la confirmación avisa de que se pierden', async () => {
  const { ctx, backup } = open({ flush: false });
  ctx.answers.confirm = false;
  await backup.importJson(JSON.stringify(file()));
  assert.equal(ctx.confirms.length, 1);
  assert.match(ctx.confirms[0].message, /no se han guardado en el servidor/);
});

test('D-52: la versión 2 exige la unidad; la versión 1 no', async () => {
  for (const [over, ok] of [
    [{ amount_unit: undefined }, false], [{ amount_unit: null }, false], [{ amount_unit: 'cents' }, false],
    [{ schema_version: 1, amount_unit: undefined }, true], [{ schema_version: undefined, amount_unit: undefined }, true],
  ]) {
    const { ctx, backup } = open();
    await backup.importJson(JSON.stringify(file(over)));
    assert.equal(calls.includes('replace'), ok, JSON.stringify(over));
    if (!ok) assert.match(ctx.alerts[0].message, /Archivo no válido.*Tus datos no han cambiado/s);
  }
});

test('D-149: al importar, ningún asiento comparte número y el siguiente recibe uno libre', async () => {
  const numbered = (...list) => list.map(([id, n, date = '2025-01-31']) => ({ ...entry(id, date), n }));
  const load = async over => {
    const { ctx, backup } = open();
    await backup.importJson(JSON.stringify(file(over)));
    const { entries, seq } = ctx.state;
    assert.equal(new Set(entries.map(e => e.n)).size, entries.length, 'números repetidos');
    assert.ok(entries.every(e => Number.isSafeInteger(e.n) && e.n > 0 && e.n < seq), 'el siguiente ya está usado');
    assert.equal(ctx.sent.seq, seq);
    return [entries.map(e => e.n), seq, /(\d+|1) asientos? tenían? un número/.exec(ctx.confirms[0].message)?.[1]];
  };
  // Un archivo de NeverRed no cambia, ni se dice nada.
  assert.deepEqual(await load({ entries: numbered(['a', 2], ['b', 1]), seq: 3 }), [[2, 1], 3, undefined]);
  assert.deepEqual(await load({ entries: numbered(['a', 2], ['b', 7]), seq: 40 }), [[2, 7], 40, undefined]);
  // Un contador bajo, o sin él, repetiría el número de los siguientes.
  for (const seq of [1, 9, undefined, null, 0, -4, '12', 1e21, Number.MAX_SAFE_INTEGER]) {
    assert.deepEqual(await load({ entries: numbered(['a', 5], ['b', 9]), seq }), [[5, 9], 10, undefined], `contador ${seq}`);
  }
  // Repetidos: se lo queda el primero. Los demás siguen a los que hay, por orden de fecha.
  assert.deepEqual(await load({ entries: numbered(['a', 5], ['b', 5, '2025-03-01'], ['c', 5, '2025-02-01'], ['d', 8]), seq: 6 }), [[5, 10, 9, 8], 11, '2']);
  for (const n of [undefined, null, 0, -3, 1.5, '7', 'x', 1e21, Number.MAX_SAFE_INTEGER, [3], { a: 1 }]) {
    assert.deepEqual(await load({ entries: numbered(['a', n], ['b', 4]), seq: 5 }), [[5, 4], 6, '1'], `número ${JSON.stringify(n)}`);
  }
  assert.deepEqual(await load({ entries: [], seq: 12 }), [[], 12, undefined]);
});

test('D-50: la divisa sobrevive a exportar e importar, también en archivos antiguos', async () => {
  const { created, backup } = open({ state: { user: { name: 'Ana', currency: 'USD' } } });
  const blobs = [];
  URL.createObjectURL = b => { blobs.push(b); return 'blob:x'; };
  URL.revokeObjectURL = () => {};
  backup.exportJson();
  assert.equal(created.length, 1);
  const dump = JSON.parse(await blobs[0].text());
  assert.equal(dump.currency, 'USD');
  assert.equal(dump.user.currency, 'USD');
  const { currency, ...old } = dump; // la 2.9.2 y anteriores solo escribían user.currency
  for (const text of [dump, old]) {
    const { ctx, backup: target } = open();
    await target.importJson(JSON.stringify(text));
    assert.equal(ctx.state.user.currency, 'USD');
    assert.equal(ctx.state.user.name, 'Ana');
    assert.equal(payloadOf(ctx.state).currency, 'USD');
  }
  // Sin divisa en el archivo se conserva la que ya había.
  const { ctx, backup: target } = open({ state: { user: { name: 'Ana', currency: 'GBP' } } });
  await target.importJson(JSON.stringify(file({ currency: undefined })));
  assert.equal(ctx.state.user.currency, 'GBP');
});

test('S-19: una etiqueta en «day» no llega nunca a la página', async () => {
  const { $, ctx, backup } = open();
  const evil = '<img src=x>';
  const writes = [];
  Object.defineProperty($('recurringList'), 'innerHTML', { get: () => '', set: v => writes.push(v) });
  const rec = [{ id: 'r', desc: 'X', day: evil, lines: entry('x', '2026-01-01').lines }];
  await backup.importJson(JSON.stringify(file({ recurring: rec })));
  assert.match(ctx.alerts[0].message, /día no válido/);
  assert.ok(!writes.join().includes('<img'));
  // Aunque llegara por otra vía, se escapa.
  ctx.state.recurring = [{ ...rec[0], lastRun: evil }];
  ctx.views.journal.render();
  assert.ok(writes.length > 0);
  assert.ok(!writes.join().includes('<img'));
});

// ---- Exportar el balance y recordatorio de copia ----
const { trialBalanceCsv } = await import('../../js/data/backup.mjs');

test('S-14 y D-54: fórmulas neutralizadas, coma decimal, BOM y negativos numéricos', () => {
  const names = ['=1+1 Comida', '+x', '-x', '@x', '\tx', '\rx', 'Nómina "A"; B'];
  const { ctx } = open({ state: {
    accounts: [...names.map((name, i) => account('c' + i, 'Gasto', { name, code: i ? String(i) : '=2' })), account('banco', 'Activo')],
    entries: [{ id: 'e', n: 1, date: '2026-01-01', desc: 'x', lines: [line('c6', 1234.5, 0), line('banco', 0, 1234.5)] }],
  } });
  const csv = trialBalanceCsv(ctx.state.accounts, ctx.totalsByAccount());
  assert.equal(csv.charCodeAt(0), 0xfeff);
  const rows = csv.slice(1).split('\r\n');
  assert.equal(rows[0], '"codigo";"cuenta";"tipo";"debe";"haber";"saldo"');
  assert.equal(rows[1], '"\'=2";"\'=1+1 Comida";"Gasto";0,00;0,00;0,00');
  for (const i of [1, 2, 3, 4, 5]) assert.ok(rows[i + 1].includes(`"'${names[i]}"`), names[i]);
  assert.equal(rows[7], '"6";"Nómina ""A""; B";"Gasto";1234,50;0,00;1234,50');
  assert.equal(rows[8], '"banco";"banco";"Activo";0,00;1234,50;-1234,50');
});

test('D-55: el aviso de copia depende de lo que dice el servidor', async () => {
  const { $, ctx, backup } = open({ state: { entries: [] } });
  let me = answer(200, { last_export: 0 });
  let log = answer(500);
  globalThis.fetch = async (url, opts) => (opts.method === 'POST' ? log : me);
  await backup.refreshBackupBanner();
  assert.equal($('backupCard').hidden, true, 'sin asientos no hay nada que copiar');
  ctx.state.entries = [entry('a', '2026-01-01')];
  backup.renderBackupReminder();
  assert.equal($('backupCard').hidden, false);
  assert.match($('backupText').textContent, /Aún no has exportado/);
  await backup.logExport();
  assert.equal($('backupCard').hidden, false, 'un 500 no silencia el aviso');
  log = answer(200, { ok: true });
  await backup.logExport();
  assert.equal($('backupCard').hidden, true);
  // La fecha que ya vino con la sesión no se pide otra vez (D-111).
  me = { get ok() { assert.fail('se ha pedido la sesión otra vez'); } };
  for (const [known, hidden] of [[0, false], [Math.floor(Date.now() / 1000), true]]) {
    await backup.refreshBackupBanner(known);
    assert.equal($('backupCard').hidden, hidden);
  }
  // Si el servidor no responde bien, no se inventa una fecha.
  me = answer(500);
  await backup.refreshBackupBanner();
  assert.equal($('backupCard').hidden, true);
});

test('D-85: «Borrar todo» pide la contraseña y la manda; sin ella no se borra', async () => {
  const { $, ctx, backup } = open();
  Object.assign(ctx.sync, {
    settle: async () => {}, hasUnsaved: () => false, queueSync() {},
    leaveOffline() {}, etag: null,
  });
  ctx.store.freshState = () => ({ accounts: [], entries: [] });
  ctx.save = () => {};
  ctx.renderAll = () => {};
  backup.bind();
  const sent = [];
  globalThis.fetch = async (url, opts) => { sent.push(opts); return answer(403, { error: 'x' }); };
  const prompt = ctx.showPrompt;
  ctx.showPrompt = async () => null;
  await $('btnWipe').click();
  assert.equal(sent.length, 0, 'cancelar la contraseña no borra nada');
  assert.doesNotMatch(ctx.confirms[0].message, /copias de seguridad/);
  ctx.server.backup = 'ok'; // las hace el servidor, y ahí siguen los datos (N-23)
  await $('btnWipe').click();
  assert.match(ctx.confirms.at(-1).message, /\n\nLas copias de seguridad que ya se han hecho conservan estos datos hasta que se borran\.$/);
  ctx.showPrompt = prompt;
  ctx.answers.prompt = 'mi-clave';
  await $('btnWipe').click();
  assert.equal(sent[0].method, 'DELETE');
  assert.deepEqual(JSON.parse(sent[0].body), { current: 'mi-clave' });
  assert.match(ctx.alerts.at(-1).message, /contraseña no es correcta/);
  assert.equal(ctx.state.entries.length, 1, 'con un 403 los datos siguen');
});
