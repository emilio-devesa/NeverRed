// Ejecuta los botones Exportar e Importar de la 2.9.1 (js/data/backup.mjs) en un
// navegador simulado. Uso interno de scripts/generate-fixtures.sh.
//
// Argumentos: backup.mjs, contabilidad.js, archivo exportado por la app nativa.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const [, , backupPath, accountingPath, nativePath] = process.argv;
const { createBackup } = await import(pathToFileURL(backupPath));
const NR = createRequire(import.meta.url)(accountingPath);

const elements = {};
let saved = null;
globalThis.document = {
  getElementById: id => (elements[id] ??= {
    listeners: {},
    addEventListener(name, listener) { this.listeners[name] = listener; },
  }),
  createElement: () => ({ click() {} }),
};
globalThis.Blob = class { constructor(parts) { saved = parts.join(''); } };
globalThis.URL = { createObjectURL: () => '', revokeObjectURL() {} };
globalThis.fetch = async () => ({});
globalThis.FileReader = class { readAsText(file) { this.result = file.text; this.finished = this.onload(); file.reader = this; } };

const line = (accountId, debit, credit) => ({ accountId, debit, credit });
const account = (id, name, type, archived = false) => ({ id, code: id.slice(1), name, type, archived });
const simple = (n, date, debit, credit, amount) => ({
  id: `e${n}`, n, date, desc: `Asiento ${n}`, lines: [line(debit, amount, 0), line(credit, 0, amount)],
});
const salary = [line('a572', 2450.5, 0), line('a700', 0, 2450.5)];

/** Lo que la 2.9.1 tiene en memoria: importes decimales en coma flotante. */
const state = {
  user: { name: 'Ana «Ñ»', currency: 'MXN' },
  accounts: [
    account('a572', 'Banco "principal" \\ 🏦', 'Activo'), account('a573', 'Cuenta vieja', 'Activo', true),
    account('a520', 'Tarjeta', 'Pasivo'), account('a101', 'Capital inicial', 'Patrimonio'),
    account('a700', 'Sueldos', 'Ingreso'), account('a601', 'Comida', 'Gasto'),
    { id: 'a602', name: 'Sin código', type: 'Gasto' },
  ],
  entries: [
    simple(1, '2025-12-31', 'a572', 'a101', 9999999999999.99),
    { ...simple(2, '2026-01-01', 'a572', 'a700', 2450.5), lines: salary },
    simple(3, '2026-01-02', 'a601', 'a520', 0.1), simple(4, '2026-01-02', 'a601', 'a520', 0.2),
    { id: 'e5', n: 5, date: '2026-02-28', desc: 'Reparto', lines: [line('a601', 33.33, 0), line('a602', 33.33, 0), line('a572', 0, 66.66)] },
    simple(6, '2026-03-01', 'a573', 'a572', 19.99), simple(7, '2026-03-31', 'a520', 'a572', 0.3),
  ],
  seq: 9,
  budgets: { a601: 350.25, a572: 10, borrada: 5 },
  recurring: [
    // Así queda una plantilla recién creada, aunque su servidor la rechace.
    { id: 'r1', desc: 'Nómina', day: 1, lines: salary, lastRun: null },
    { id: 'r2', desc: 'Cuota', day: 28, lines: [line('a602', 9.99, 0), line('a572', 0, 9.99)], lastRun: '2026-03' },
  ],
};

const ctx = {
  state, api: path => path, authHeaders: () => ({}), todayISO: () => '2026-12-15',
  track() {}, save() {}, renderAll() {}, showAlert: async text => { ctx.alert = text; },
  sync: { syncToServer: async () => true }, store: { markOfflinePending() {} },
};
createBackup(ctx).bind();

const accountTotals = data => data.accounts.map(a => {
  const sum = side => data.entries.flatMap(e => e.lines).filter(l => l.accountId === a.id)
    .reduce((total, l) => total + NR.toCents(l[side]), 0);
  return { account: a.id, debit: sum('debit'), credit: sum('credit') };
});

elements.btnExport.listeners.click();
const legacyExport = { text: saved, totals: accountTotals(state) };

// Importa el archivo nativo en una contabilidad vacía y prepara lo que la web
// enviaría a su servidor (js/core/sync.mjs), que lo comprueba en exchange.py.
ctx.state = { user: { name: 'Otra', currency: 'EUR' }, accounts: [], entries: [], seq: 1 };
const native = { text: readFileSync(nativePath, 'utf8') };
elements.fileImport.listeners.change({ target: { files: [native] } });
await native.reader.finished;
const { accounts, entries, seq, user, budgets, recurring } = ctx.state;
process.stdout.write(JSON.stringify({
  source: 'v2.9.1 js/data/backup.mjs', legacyExport,
  nativeExport: {
    text: native.text, alert: ctx.alert,
    body: JSON.stringify({ accounts, entries, seq, currency: user.currency, budgets, recurring }),
  },
}));
