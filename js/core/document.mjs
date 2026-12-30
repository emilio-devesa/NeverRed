/* NeverRed — documento contable que viaja al servidor: forma, validación,
 * reparación y huella. Módulo puro (sin DOM ni red) para probarlo en Node.
 *
 * `validateDocument()` replica `validate_data()` (backend/validation.py): el
 * servidor acepta o rechaza el documento completo, así que un solo elemento
 * inválido bloquea todos los guardados. Aquí se nombra cuál es. Si cambias
 * una regla en un lado, cámbiala en el otro: `document.test.mjs` las compara. */
import { isCalendarDate } from './util.mjs';
import { N_, t, tn } from '../i18n/i18n.mjs';

const TYPES = ['Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto'];
const ID_RE = /^[A-Za-z0-9_.:-]{1,64}$/;
const CURRENCY_RE = /^[A-Z]{3}$/;
const AMOUNT_RE = /^(-?)(\d{1,40})(?:\.(\d{1,40}))?$/;
/** Máximo por importe, igual que el servidor y la app nativa (D-62). */
export const MAX_AMOUNT = 9999999999999.99;
const MAX_CENTS = 999999999999999n;
export const TOO_BIG = N_('un importe por encima del máximo permitido (9.999.999.999.999,99)');
export const AMOUNT_HELP = N_('Escribe los importes sin separar los miles, como 1234,56. Cada uno admite como máximo dos decimales, no puede ser negativo ni pasar de 9.999.999.999.999,99.');

/** ¿Es un importe escrito que se puede guardar tal cual? Dos decimales como
 *  máximo: no se redondea en silencio lo que el usuario escribe. */
export function isAmountText(raw) {
  return /^\d+(?:\.\d{0,2})?$/.test(raw) && Number(raw) <= MAX_AMOUNT;
}

const isObject = v => !!v && typeof v === 'object' && !Array.isArray(v);

/** ¿Hay contabilidad? Una cuenta recién creada, o con todo borrado, no tiene
 *  cuentas ni asientos. */
export const hasLedger = doc => !!doc && !!((doc.accounts || []).length || (doc.entries || []).length);

/** Documento que se envía en el PUT a partir del estado en memoria. */
export function payloadOf(state) {
  return {
    accounts: state.accounts, entries: state.entries, seq: state.seq,
    currency: state.user.currency, budgets: state.budgets || {},
    recurring: state.recurring || [],
  };
}

/** Céntimos exactos (BigInt) o null si no es un importe con dos decimales. */
function exactCents(value) {
  if (typeof value !== 'number' && typeof value !== 'string') return null;
  const m = AMOUNT_RE.exec(String(value).trim());
  if (!m) return null;
  const frac = (m[3] || '').replace(/0+$/, '');
  if (frac.length > 2) return null;
  const cents = BigInt(m[2] + frac.padEnd(2, '0'));
  return m[1] === '-' ? -cents : cents;
}

const badAmount = value => t('importe no válido ({value})', { value: JSON.stringify(value) });

function linesProblem(lines, ids) {
  if (!Array.isArray(lines) || lines.length < 2) return t('necesita al menos 2 líneas');
  let debit = 0n, credit = 0n;
  for (const l of lines) {
    if (!isObject(l)) return t('tiene una línea inválida');
    if (!ids.has(l.accountId)) return t('usa una cuenta que no existe');
    const d = exactCents(l.debit === undefined ? 0 : l.debit);
    const c = exactCents(l.credit === undefined ? 0 : l.credit);
    if (d === null) return t('tiene un {what}', { what: badAmount(l.debit) });
    if (c === null) return t('tiene un {what}', { what: badAmount(l.credit) });
    if (d > MAX_CENTS || c > MAX_CENTS) return t('tiene {what}', { what: t(TOO_BIG) });
    if (d < 0n || c < 0n) return t('tiene un importe negativo');
    if (d > 0n && c > 0n) return t('tiene una línea con debe y haber a la vez');
    if (d === 0n && c === 0n) return t('tiene una línea sin importe');
    debit += d; credit += c;
  }
  return debit === credit ? null : t('está descuadrado: debe ≠ haber');
}

/** null si el servidor aceptaría el documento; si no, texto con el culpable. */
export function validateDocument(doc) {
  if (!isObject(doc)) return t('El contenido no es una contabilidad.');
  const { accounts = [], entries = [], budgets = {}, recurring = [] } = doc;
  if (!Array.isArray(accounts) || !Array.isArray(entries)) return t('Faltan las cuentas o los asientos.');
  // Seguro: 1e21 también es «entero», pero viaja con exponente y allí no vale (D-99).
  if (doc.seq !== undefined && doc.seq !== null && (!Number.isSafeInteger(doc.seq) || doc.seq < 1)) {
    return t('La numeración de los asientos no es válida.');
  }
  if (doc.currency !== undefined && doc.currency !== null &&
      (typeof doc.currency !== 'string' || !CURRENCY_RE.test(doc.currency))) {
    return t('La divisa no es válida.');
  }
  const ids = new Set();
  for (const [i, a] of accounts.entries()) {
    if (!isObject(a)) return t('La cuenta n.º {n} no es válida.', { n: i + 1 });
    const label = typeof a.name === 'string' && a.name.trim() ? t('La cuenta «{name}»', { name: a.name }) : t('La cuenta n.º {n}', { n: i + 1 });
    if (typeof a.id !== 'string' || !ID_RE.test(a.id)) return t('{label} no tiene un identificador válido.', { label });
    if (ids.has(a.id)) return t('{label} repite el identificador de otra cuenta.', { label });
    if (!TYPES.includes(a.type)) return t('{label} tiene un tipo desconocido.', { label });
    if (typeof a.name !== 'string' || !a.name.trim()) return t('{label} no tiene nombre.', { label });
    if ('code' in a && typeof a.code !== 'string') return t('{label} tiene un código no válido.', { label });
    ids.add(a.id);
  }
  const entryIds = new Set();
  for (const [i, e] of entries.entries()) {
    if (!isObject(e)) return t('El asiento n.º {n} no es válido.', { n: i + 1 });
    const label = (e.desc ? t('El asiento «{desc}»', { desc: e.desc }) : t('El asiento n.º {n}', { n: i + 1 })) + (typeof e.date === 'string' ? ` (${e.date})` : '');
    if (typeof e.id !== 'string' || !ID_RE.test(e.id)) return t('{label} no tiene un identificador válido.', { label });
    if (entryIds.has(e.id)) return t('{label} repite el identificador de otro asiento.', { label });
    entryIds.add(e.id);
    if (!isCalendarDate(e.date)) return t('{label} tiene una fecha que no existe.', { label });
    if (typeof e.desc !== 'string') return t('{label} no tiene descripción.', { label });
    const problem = linesProblem(e.lines, ids);
    if (problem) return t('{label} {problem}.', { label, problem });
  }
  if (!isObject(budgets)) return t('Los presupuestos no son válidos.');
  for (const [id, value] of Object.entries(budgets)) {
    const cents = exactCents(value);
    if (cents === null || cents < 0n || cents > MAX_CENTS) {
      const acc = accounts.find(a => a.id === id);
      return t('El presupuesto de «{name}» no es válido.', { name: acc ? acc.name : id });
    }
  }
  if (!Array.isArray(recurring)) return t('Las plantillas mensuales no son válidas.');
  const recIds = new Set();
  for (const [i, r] of recurring.entries()) {
    if (!isObject(r)) return t('La plantilla mensual n.º {n} no es válida.', { n: i + 1 });
    const label = r.desc ? t('La plantilla mensual «{desc}»', { desc: r.desc }) : t('La plantilla mensual n.º {n}', { n: i + 1 });
    if (typeof r.id !== 'string' || !ID_RE.test(r.id)) return t('{label} no tiene un identificador válido.', { label });
    if (recIds.has(r.id)) return t('{label} repite el identificador de otra plantilla.', { label });
    recIds.add(r.id);
    if (typeof r.desc !== 'string' || !r.desc.trim()) return t('{label} no tiene descripción.', { label });
    if (!Number.isInteger(r.day) || r.day < 1 || r.day > 28) return t('{label} tiene un día no válido.', { label });
    if ('lastRun' in r && (typeof r.lastRun !== 'string' || !/^\d{4}-(0[1-9]|1[0-2])$/.test(r.lastRun))) {
      return t('{label} tiene una marca de generación no válida.', { label });
    }
    const problem = linesProblem(r.lines, ids);
    if (problem) return t('{label} {problem}.', { label, problem });
  }
  return null;
}

const noFinalBreak = v => (typeof v === 'string' && v.endsWith('\n') ? v.slice(0, -1) : v);

/**
 * Repara lo que aceptaban versiones anteriores y el servidor ya rechaza (D-29,
 * D-63), con las mismas reglas que `repair_data()` (backend/validation.py). Modifica
 * y devuelve el documento; en `notes` deja un texto por cada cambio que el
 * usuario debe conocer. Nunca toca importes ni cuentas.
 */
export function repairDocument(doc, notes = []) {
  if (!isObject(doc)) return doc;
  const items = field => (Array.isArray(doc[field]) ? doc[field].filter(isObject) : []);
  let breaks = 0, descs = 0, templates = 0, orphans = 0;
  const clean = (item, ...fields) => {
    for (const f of fields) {
      const v = noFinalBreak(item[f]);
      if (v !== item[f]) { item[f] = v; breaks++; }
    }
  };
  clean(doc, 'currency');
  for (const a of items('accounts')) clean(a, 'id');
  for (const x of [...items('entries'), ...items('recurring')]) {
    clean(x, 'id', 'date', 'lastRun');
    for (const l of Array.isArray(x.lines) ? x.lines : []) if (isObject(l)) clean(l, 'accountId');
  }
  for (const e of items('entries')) {
    if (typeof e.desc === 'string') continue;
    e.desc = typeof e.desc === 'number' ? String(e.desc) : t('Sin descripción');
    descs++;
  }
  const recurring = items('recurring');
  const used = new Set(recurring.map(r => r.id));
  recurring.forEach((r, i) => {
    if (r.id === undefined || r.id === null) {
      let n = i + 1;
      while (used.has('plantilla-' + n)) n++;
      r.id = 'plantilla-' + n;
      used.add(r.id);
      templates++;
    }
    if (r.day === true) { r.day = 1; templates++; }
    if (r.lastRun === null) delete r.lastRun;
    // D-87: un mes imposible (2026-13) se aceptaba hasta la 2.11.0.
    if (typeof r.lastRun === 'string' && /^\d{4}-\d{2}$/.test(r.lastRun) && !/^\d{4}-(0[1-9]|1[0-2])$/.test(r.lastRun)) {
      delete r.lastRun;
      templates++;
    }
  });
  if (isObject(doc.budgets)) {
    const known = new Set(items('accounts').map(a => a.id));
    const kept = {};
    for (const [k, v] of Object.entries(doc.budgets)) {
      const id = noFinalBreak(k);
      if (known.has(id)) kept[id] = v; else orphans++;
    }
    doc.budgets = kept;
  }
  const note = (n, one, many) => { if (n) notes.push(tn(n, one, many)); };
  note(descs, N_('1 asiento no tenía descripción.'), N_('{n} asientos no tenían descripción.'));
  note(templates, N_('1 plantilla mensual estaba incompleta.'), N_('{n} plantillas mensuales estaban incompletas.'));
  note(orphans, N_('1 presupuesto era de una cuenta que no existe y se ha quitado.'), N_('{n} presupuestos eran de cuentas que no existen y se han quitado.'));
  note(breaks, N_('1 identificador o fecha tenía un salto de línea sobrante.'), N_('{n} identificadores o fechas tenían un salto de línea sobrante.'));
  return doc;
}

function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(v => canonical(v === undefined ? null : v)).join(',') + ']';
  if (value && typeof value === 'object') {
    return '{' + Object.keys(value).filter(k => value[k] !== undefined).sort()
      .map(k => JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
  }
  return JSON.stringify(value ?? null);
}

/** En qué se diferencian dos copias del libro (D-103): asientos que solo están en
 *  una, los que están en las dos con otro contenido y si cambia algo más. */
export function compareLedgers(mine, theirs) {
  const cents = v => String(exactCents(v ?? 0));
  const content = e => canonical([e.date, e.desc, (e.lines || []).map(l => [l.accountId, cents(l.debit), cents(l.credit)])]);
  const rest = doc => canonical([doc.accounts || [], doc.budgets || {}, doc.recurring || [], doc.currency]);
  const others = new Map((theirs.entries || []).map(e => [e.id, content(e)]));
  let here = 0, changed = 0;
  for (const e of mine.entries || []) {
    if (!others.has(e.id)) here++;
    else if (others.get(e.id) !== content(e)) changed++;
    others.delete(e.id);
  }
  return { here, there: others.size, changed, other: rest(mine) !== rest(theirs) };
}

/** Huella del contenido (cyrb53). Permite reconocer en el servidor una copia
 *  que envió este navegador aunque se perdiera la respuesta. No es criptográfica. */
export function fingerprint(doc) {
  const d = doc || {};
  const text = canonical([d.accounts || [], d.entries || [], d.seq, d.currency, d.budgets || {}, d.recurring || []]);
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const ch = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return text.length.toString(36) + '-' + (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}
