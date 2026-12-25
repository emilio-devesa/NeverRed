/* NeverRed — importación de extractos CSV del banco.
 *
 * Regla de todo el lector: antes de importar una cifra o una fecha dudosa, la
 * fila se omite y se dice por qué (D-47, D-48). */
import { NR } from '../core/nr.mjs';
import { MAX_FILE_MB } from '../core/constants.mjs';
import { MAX_AMOUNT } from '../core/document.mjs';
import { byCode, clip, isCalendarDate, setFieldError } from '../core/util.mjs';
import { currentLang, currentLocale, N_, t, tn } from '../i18n/i18n.mjs';

const REASONS = {
  columns: N_('número de columnas distinto del resto'),
  date: N_('fecha que no existe o no se entiende'),
  desc: N_('sin descripción'),
  empty: N_('sin importe'),
  zero: N_('importe de cero'),
  ambiguous: N_('importe ambiguo (el separador puede ser de miles o decimal)'),
  decimals: N_('importe con más de dos decimales'),
  unreadable: N_('importe que no se entiende'),
  big: N_('importe por encima del máximo permitido'),
  currency: N_('importe en otra divisa'),
  split: N_('importe partido por una coma sin comillas'),
};

const OLD_ENCODING = { ja: 'shift_jis', zh: 'gb18030', ru: 'windows-1251' };

/** Texto del archivo. Muchos bancos exportan en Windows-1252: si no es UTF-8
 *  válido, se lee así en vez de romper las tildes. Un extracto ruso, chino o japonés
 *  usa otra codificación, y entraría con las descripciones ilegibles (U-46): se
 *  conoce en que casi todos sus bytes altos van seguidos; las tildes van sueltas. */
export function decodeCsv(buffer) {
  const b = new Uint8Array(buffer);
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder('utf-16le').decode(buffer);
  if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder('utf-16be').decode(buffer);
  try { return new TextDecoder('utf-8', { fatal: true }).decode(buffer); } catch {}
  const old = OLD_ENCODING[currentLang()];
  if (old) {
    let high = 0, together = 0;
    for (let i = 0; i < b.length; i++) if (b[i] > 127) { high++; if (b[i + 1] > 127) together++; }
    if (together * 2 >= high) {
      try { return new TextDecoder(old, { fatal: true }).decode(buffer); } catch {}
    }
  }
  // `stream` no cambia nada en una codificación de un byte, pero evita un atajo
  // de Node 20 que la lee como Latin-1 y pierde el «€».
  return new TextDecoder('windows-1252').decode(buffer, { stream: true });
}

/** Separa filas y columnas respetando las comillas. Cada celda recuerda si
 *  iba entre comillas. `null` si unas comillas quedan sin cerrar. */
function splitRows(text, delim) {
  const rows = [];
  let cells = [], cell = '', quoted = false, inside = false, lineNo = 1, start = 1;
  const endCell = () => { cells.push({ text: cell.replace(/\s+/g, ' ').trim(), quoted }); cell = ''; quoted = false; };
  const endRow = () => {
    endCell();
    if (cells.some(c => c.text)) rows.push({ line: start, cells });
    cells = [];
  };
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '\n') lineNo++;
    if (inside) {
      if (ch !== '"') cell += ch;
      else if (text[i + 1] === '"') { cell += '"'; i++; }
      else inside = false;
    } else if (ch === '"' && !quoted && !cell.trim()) { inside = quoted = true; cell = ''; }
    else if (ch === delim) endCell();
    else if (ch === '\n') { endRow(); start = lineNo; }
    else cell += ch;
  }
  if (inside) return null;
  endRow();
  return rows;
}

// Con el año delante (2026-12-25, 2026/12/25, 2026年12月25日) o las tres cifras como
// vengan: 25/12/2026, 25.12.26 o 26/12/25.
const DATE_RE = /^(\d{4})([-/.])(\d{1,2})\2(\d{1,2})$|^(\d{4})年(\d{1,2})月(\d{1,2})日$|^(\d{1,2})([-/.])(\d{1,2})\9(\d{4}|\d{2})$/;

/** Partes de una fecha, aún sin interpretar si el año no va delante; null si no lo es. */
function dateParts(text) {
  const m = DATE_RE.exec(text || '');
  if (!m) return null;
  if (m[8]) return { a: m[8], b: m[10], c: m[11], dots: m[9] === '.', short: m[11].length === 2 };
  return { year: m[1] || m[5], month: m[3] || m[6], day: m[4] || m[7] };
}

/** Dónde va el año en las fechas que lo llevan con dos cifras: delante (`a`) o detrás
 *  (`c`). Vale la lectura en la que todos los años han llegado ya, como mucho el
 *  siguiente, y caben en una década; delante, además, el mes es el segundo número. Si
 *  valen las dos, o ninguna, null: no se sabe. Con puntos va siempre detrás (25.12.26). */
function shortYear(dates, thisYear) {
  if (dates.every(p => p.dots)) return 'c';
  const fits = part => {
    let min = Infinity, max = 0;
    for (const p of dates) {
      if (p[part].length !== 2 || (part === 'a' && Number(p.b) > 12)) return false;
      const year = 2000 + Number(p[part]);
      min = Math.min(min, year); max = Math.max(max, year);
    }
    return max <= thisYear + 1 && max - min < 10;
  };
  const first = fits('a'), last = fits('c');
  return first === last ? null : (first ? 'a' : 'c');
}

function readDate(p, yearAt) {
  if (!p) return null;
  let { year, month, day } = p;
  if (!year) [day, month, year] = p.short && yearAt === 'a' ? [p.c, p.b, p.a] : [p.a, p.b, p.c];
  const iso = `${year.padStart(4, '20')}-${month.padStart(2, '0')}-${day.padStart(2, '0')}`;
  return isCalendarDate(iso) ? iso : null;
}

/** Formas en que se escribe la divisa de la contabilidad: €, EUR, 円… */
function currencyNames(code) {
  const names = new Set([code, ...({ JPY: '円', CNY: '元' }[code] || '')]);
  for (const locale of ['es-ES', currentLocale()]) {
    for (const currencyDisplay of ['symbol', 'narrowSymbol']) {
      try {
        const parts = new Intl.NumberFormat(locale, { style: 'currency', currency: code, currencyDisplay }).formatToParts(0);
        names.add(parts.find(p => p.type === 'currency').value);
      } catch {}
    }
  }
  return names;
}

/** ¿Se usa sin decimales? Entonces «80,000» son ochenta mil, no ochenta. */
function wholeOnly(code) {
  try { return !new Intl.NumberFormat('es-ES', { style: 'currency', currency: code }).resolvedOptions().maximumFractionDigits; } catch { return false; }
}

const CUR = "([^\\d\\s.,'’()+-]{1,4})?";
const AMOUNT_RE = new RegExp(`^([+-]?)\\s*${CUR}\\s*([+-]?)\\s*(\\d(?:[\\d.,'’ ]*\\d)?)\\s*([+-]?)\\s*${CUR}\\s*([+-]?)$`);
// Miles opcionales, siempre con el mismo separador, y decimales.
const NUMBER_RE = {
  ',': /^(\d+|[1-9]\d{0,2}([.'’ ])\d{3}(?:\2\d{3})*)(?:,(\d+))?$/,
  '.': /^(\d+|[1-9]\d{0,2}([,'’ ])\d{3}(?:\2\d{3})*)(?:\.(\d+))?$/,
};

/** Lecturas posibles de un importe: {sign, ',': {whole, frac}, '.': {…}} o
 *  {reason}. Que haya una o dos lo decide después todo el archivo. */
function scanAmount(raw, names) {
  let text = raw.replace(/−/g, '-').trim();
  if (!text) return { reason: REASONS.empty };
  const parens = /^\((.*)\)$/.exec(text);
  if (parens) text = parens[1];
  const m = AMOUNT_RE.exec(text);
  if (!m) return { reason: REASONS.unreadable };
  const signs = [m[1], m[3], m[5], m[7]].filter(Boolean);
  if (parens) signs.push('-');
  if (signs.length > 1) return { reason: REASONS.unreadable };
  for (const cur of [m[2], m[6]]) {
    if (cur && !names.has(cur)) return { reason: /^[A-Z]{3}$|\p{Sc}/u.test(cur) ? REASONS.currency : REASONS.unreadable };
  }
  const out = { negative: signs[0] === '-' };
  for (const dec of [',', '.']) {
    const n = NUMBER_RE[dec].exec(m[4]);
    if (n) out[dec] = { whole: n[1].replace(/\D/g, ''), frac: n[3] || '' };
  }
  return out[','] || out['.'] ? out : { reason: REASONS.unreadable };
}

const sameNumber = (a, b) => a.whole === b.whole && a.frac === b.frac;

/** Separador decimal que este importe demuestra por sí solo, o null. */
function provenDecimal(scan) {
  if (scan.reason || (scan[','] && scan['.'])) return null;
  const dec = scan[','] ? ',' : '.';
  return scan[dec].frac.length <= 2 ? dec : null;
}

/** Importe final o {reason}. `fileDec` es el separador que usa el archivo; `whole`,
 *  si la divisa no tiene decimales. */
function readAmount(scan, fileDec, whole) {
  if (scan.reason) return scan;
  const { ',': comma, '.': dot } = scan;
  let n = comma || dot;
  if (comma && dot && !sameNumber(comma, dot)) {
    n = scan[fileDec] || (whole && [comma, dot].find(x => !x.frac));
    if (!n) return { reason: REASONS.ambiguous };
  }
  if (n.frac.length > 2) return { reason: REASONS.decimals };
  const value = Number(n.whole + '.' + (n.frac || '0'));
  if (n.whole.length > 16 || value > MAX_AMOUNT) return { reason: REASONS.big };
  if (value === 0) return { reason: REASONS.zero };
  return { amount: NR.round2(scan.negative ? -value : value) };
}

const plain = text => text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/\(.*?\)|[€$£]/g, ' ').replace(/\s+/g, ' ').trim();
// Cabeceras que usan los bancos, en los diez idiomas de la app (U-46), tal como las
// deja `plain`: en minúsculas y sin tildes. En ruso eso convierte la «й» en «и».
// `more`: chino y japonés, que no separan las palabras.
const head = (words, more = '(?!)') => new RegExp(`^(?:${words})(?!\\p{L})|${more}`, 'u');
const HEAD = {
  amount: head('importe|importo|importancia|montante?|monto|cantidad|(?:transaction )?amount|valor|betrag|umsatz|сумма', '金額|金额|^入出金$'),
  date: head('f\\.? ?(?:echa\\p{L}*|oper\\p{L}*|valor|contable)|data|date|datum|buchung(?:stag|sdatum)?|valuta(?:datum)?|wertstellung(?:sdatum)?|дата',
    ' (?:fecha|data|date|datum)$|日期|日付|年月日|取引日|记账日'),
  value: /valor|value|valuta|valeur|wertstellung/,
  balance: head('saldo|balance|solde|kontostand|остаток|баланс', '残高|余额'),
  split: head('cargos?|abonos?|aboamentos?|debe|haber|debitos?|creditos?|debits?|credits?|ingresos?|gastos?|pagos?|cobros?|'
    + '(?:paid|money) (?:in|out)|withdrawals?|deposits?|soll|haben|lastschrift|gutschrift|dare|avere|addebit[oi]|accredit[oi]|entrate|uscite|'
    + 'приход|расход|дебет|кредит|поступлен\\p{L}*|списан\\p{L}*', '^お?(?:出金|入金|引出|預入|支払|預か?り)|收入|支出|借方|贷方|貸方'),
  desc: [
    head('concepto|descripcion|descricion|(?:transaction )?description|descricao|descritivo|descrizione|verwendungszweck|beschreibung|libelle|описание|назначение', '摘要|内容|说明|描述'),
    head('detalles?|detalhes?|details?|dettagli|movimi?ento|historico|observaciones|causale|buchungstext|empfanger|comercio|memo|payee|получатель', '备注|備考'),
    head('operacion|operacao|operation|operazione'),
  ],
  exact: /^(?:importe|importo|montante?|amount|betrag|сумма|金額|金额)(?: [a-z]{3})?$/,
};

/** Columnas según la cabecera. null si la fila no es una cabecera. */
function readHeader(cells) {
  if (cells.some(c => DATE_RE.test(c.text))) return null; // ya es un movimiento
  const names = cells.map(c => plain(c.text));
  const find = re => names.flatMap((n, i) => (re.test(n) ? [i] : []));
  const dates = find(HEAD.date);
  const split = find(HEAD.split);
  const amounts = find(HEAD.amount).filter(i => !split.includes(i)); // «支払金額» es un cargo
  const descs = HEAD.desc.map(re => find(re)).find(list => list.length) || [];
  if (!dates.length || !(amounts.length || descs.length || split.length)) return null;
  const exact = amounts.filter(i => HEAD.exact.test(names[i]));
  return {
    date: dates.find(i => !HEAD.value.test(names[i])) ?? dates[0],
    desc: descs[0],
    amount: amounts.length === 1 ? amounts[0] : (exact.length === 1 ? exact[0] : undefined),
    severalAmounts: amounts.length > 1 && exact.length !== 1,
    split: split.length > 0,
    balance: find(HEAD.balance)[0],
    count: cells.length,
  };
}

const SPLIT_HELP = () => t('El extracto separa cargos y abonos en dos columnas. Hace falta una sola columna de importe, con los pagos en negativo.');
const failed = (error, found = 0) => ({ rows: [], skipped: [], headers: 0, error, found });

function interpret(text, delim, { names, whole, thisYear }) {
  const all = splitRows(text, delim);
  if (!all) return failed(t('Hay unas comillas sin cerrar y no se sabe dónde acaba cada movimiento. No se ha leído nada.'), 1);
  const isDate = c => !!c && DATE_RE.test(c.text);
  const headAt = all.findIndex(r => readHeader(r.cells));
  const head = headAt >= 0 ? readHeader(all[headAt].cells) : null;
  const first = head ? headAt + 1 : all.findIndex(r => r.cells.some(isDate));
  const data = first < 0 ? [] : all.slice(first);
  const cols = { ...head };
  if (cols.date === undefined && data.length) cols.date = data[0].cells.findIndex(isDate);
  const found = data.filter(r => isDate(r.cells[cols.date])).length;
  if (!found) return failed(t('No se ha encontrado ningún movimiento: cada fila necesita fecha, descripción e importe.'));
  const stop = message => failed(message, found);

  if (cols.severalAmounts) return stop(t('Hay varias columnas de importe y no se sabe cuál usar. Deja solo una.'));
  if (cols.split && cols.amount === undefined) return stop(SPLIT_HELP());
  // Sin cabecera que lo diga: fecha, fecha valor opcional, descripción e importe.
  if (cols.desc === undefined) cols.desc = isDate(data.find(r => isDate(r.cells[cols.date])).cells[cols.date + 1]) ? cols.date + 2 : cols.date + 1;
  if (cols.amount === undefined) {
    cols.amount = cols.desc + 1;
    if (cols.amount === cols.balance) return stop(t('No se encuentra la columna del importe: la que hay en su lugar es el saldo.'));
    if (data.some(r => isDate(r.cells[cols.date]) && !r.cells[cols.amount]?.text && /^\D?[\d.,]+\D*$/.test(r.cells[cols.amount + 1]?.text || ''))) {
      return stop(SPLIT_HELP());
    }
  }

  const dates = data.map(r => dateParts(r.cells[cols.date]?.text));
  const short = dates.filter(p => p && p.short);
  const yearAt = short.length ? shortYear(short, thisYear) : 'c';
  if (!yearAt) return stop(t('Las fechas llevan el año con dos cifras y no se sabe cuál de las tres es. Escríbelo con cuatro: dd/mm/aaaa.'));
  // Día y mes: si el archivo solo tiene sentido como mes/día/año, las fechas
  // que parecen válidas tampoco lo son.
  const parts = dates.filter(p => p && p.a && !(p.short && yearAt === 'a'));
  if (parts.some(p => Number(p.b) > 12 && Number(p.a) <= 12) && !parts.some(p => Number(p.a) > 12)) {
    return stop(t('Las fechas parecen estar en formato mes/día/año. Cámbialas a día/mes/año o a aaaa-mm-dd.'));
  }

  // Columnas esperadas: las de la cabecera o las más habituales. En un empate,
  // las menos: una fila con columnas de más tiene un separador suelto.
  const tally = new Map();
  for (const r of data) tally.set(r.cells.length, (tally.get(r.cells.length) || 0) + 1);
  const expected = head ? head.count
    : [...tally].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0][0];
  /** Con comas como separador, «-12,50» o «Café 3,50» sin comillas son dos
   *  columnas. Si la cabecera no confirma que detrás va el saldo, un importe
   *  sin decimales seguido de otra cifra no es de fiar. */
  const brokenAmount = cells => {
    const a = cells[cols.amount], next = cells[cols.amount + 1];
    return delim === ',' && !!next && !a.quoted && !next.quoted && !(head && head.balance !== undefined) &&
      !/[.,]\d{1,2}$/.test(a.text) && /\d/.test(next.text);
  };

  const scans = data.map(r => {
    const cell = r.cells[cols.amount];
    if (r.cells.slice(expected).some(c => c.text) || !cell) return { reason: REASONS.columns };
    return brokenAmount(r.cells) ? { reason: REASONS.split } : scanAmount(cell.text, names);
  });
  const proofs = new Set(scans.map(provenDecimal));
  if (cols.balance !== undefined) {
    for (const r of data) proofs.add(provenDecimal(scanAmount(r.cells[cols.balance]?.text || '', names)));
  }
  proofs.delete(null);
  const fileDec = proofs.size === 1 ? [...proofs][0] : null;

  const rows = [], skipped = [];
  data.forEach((r, i) => {
    const date = readDate(dates[i], yearAt);
    const desc = clip(r.cells[cols.desc]?.text || '', 120);
    const { amount, reason } = readAmount(scans[i], fileDec, whole);
    const why = scans[i].reason === REASONS.columns ? (date ? REASONS.columns : REASONS.date)
      : (!date ? REASONS.date : (!desc ? REASONS.desc : reason));
    if (why) skipped.push({ line: r.line, reason: why });
    else rows.push({ line: r.line, date, desc, amount });
  });
  return { rows, skipped, headers: first, error: null, found };
}

/**
 * Lee el extracto. Devuelve `rows` (fecha, descripción, importe y línea),
 * `skipped` (línea y motivo de cada fila omitida), `headers` (filas previas a
 * los datos) y `error` si el archivo entero no se puede leer con seguridad.
 */
export function parseCsv(text, currency = 'EUR', now = new Date()) {
  const clean = String(text).replace(/^﻿/, '').replace(/\r\n?/g, '\n');
  if (!clean.trim()) return failed(t('El archivo está vacío.'));
  const how = { names: currencyNames(currency), whole: wholeOnly(currency), thisYear: now.getFullYear() };
  // El separador es el que deja más filas con una fecha en su sitio.
  return [';', '\t', ','].map(d => interpret(clean, d, how)).reduce((a, b) => (b.found > a.found ? b : a));
}

const keyOf = (date, desc, cents) => [date, desc.replace(/\s+/g, ' ').trim(), cents].join('|');

/**
 * Qué pasaría con cada fila: 'new', 'duplicate' (ya hay un movimiento igual en
 * esa cuenta del banco) u 'orphan' (no hay cuenta de destino). El signo cuenta:
 * un cargo y su devolución son dos movimientos. Las repeticiones también: si
 * hay un café apuntado y el extracto trae dos, uno es nuevo (D-49).
 */
export function planImport(rows, entries, { bank, income, expense }) {
  const known = new Map();
  for (const e of entries) {
    const lines = e.lines.filter(l => l.accountId === bank);
    if (!lines.length) continue;
    const k = keyOf(e.date, String(e.desc ?? ''), lines.reduce((s, l) => s + NR.toCents(l.debit) - NR.toCents(l.credit), 0));
    known.set(k, (known.get(k) || 0) + 1);
  }
  return rows.map(row => {
    const target = row.amount > 0 ? income : expense;
    const k = keyOf(row.date, row.desc, NR.toCents(row.amount));
    const left = known.get(k) || 0;
    if (left) known.set(k, left - 1);
    return { row, target, status: !target ? 'orphan' : (left ? 'duplicate' : 'new') };
  });
}

export function createCsvImport(ctx) {
  const csvModal = document.getElementById('csvModal');
  const el = id => document.getElementById(id);
  let parsed = null;
  let chosen = new Set(); // posibles duplicados que el usuario quiere importar

  function fillCsvSelects() {
    const opts = type => ctx.state.accounts.filter(a => a.type === type && !a.archived).sort(byCode)
      .map(a => `<option value="${a.id}">${ctx.esc(a.code + ' · ' + a.name)}</option>`).join('');
    el('csvBank').innerHTML = opts('Activo') || '<option value="">—</option>';
    el('csvIncome').innerHTML = opts('Ingreso') || '<option value="">—</option>';
    el('csvExpense').innerHTML = opts('Gasto') || '<option value="">—</option>';
  }

  function plan() {
    if (!parsed || !el('csvBank').value) return [];
    return planImport(parsed.rows, ctx.state.entries, {
      bank: el('csvBank').value, income: el('csvIncome').value, expense: el('csvExpense').value,
    });
  }
  const selected = list => list.filter((p, i) => p.status === 'new' || (p.status === 'duplicate' && chosen.has(i)));

  function paintButton(list = plan()) {
    const n = selected(list).length;
    const btn = el('btnSaveCsv');
    btn.disabled = !n;
    btn.textContent = n ? t('Importar {n}', { n }) : t('Importar');
  }

  /** Filas omitidas agrupadas por motivo, con sus líneas en el archivo. */
  function skippedText() {
    const groups = new Map();
    for (const { line, reason } of parsed.skipped) groups.set(reason, [...(groups.get(reason) || []), line]);
    return [...groups].map(([reason, lines]) =>
      tn(lines.length, '{n} omitida: {reason} (línea {lines}).', '{n} omitidas: {reason} (líneas {lines}).',
        { reason: t(reason), lines: lines.slice(0, 10).join(', ') + (lines.length > 10 ? '…' : '') }));
  }

  const rowHtml = x => `<span class="code">${ctx.esc(x.date)}</span><span>${ctx.esc(x.desc)}</span><span class="bal">${ctx.fmtNum(x.amount)}</span>`;

  function render() {
    chosen = new Set();
    const box = el('csvPreview');
    if (!parsed || parsed.error) { box.innerHTML = ''; paintButton([]); return; }
    const list = plan();
    const { rows, skipped, headers } = parsed;
    const sum = sign => {
      const some = rows.filter(r => Math.sign(r.amount) === sign);
      return { n: some.length, total: NR.fromCents(some.reduce((s, r) => s + Math.abs(NR.toCents(r.amount)), 0)) };
    };
    const inn = sum(1), out = sum(-1);
    const orphans = list.filter(p => p.status === 'orphan');
    const orphanIn = orphans.filter(p => p.row.amount > 0).length;
    const notes = [
      ...(headers ? [tn(headers, '{n} fila de cabecera.', '{n} filas de cabecera.')] : []),
      ...skippedText(),
      ...(orphanIn ? [tn(orphanIn, '{n} cobro sin cuenta de destino: no se importará.', '{n} cobros sin cuenta de destino: no se importarán.')] : []),
      ...(orphans.length - orphanIn ? [tn(orphans.length - orphanIn, '{n} pago sin cuenta de destino: no se importará.', '{n} pagos sin cuenta de destino: no se importarán.')] : []),
    ];
    const dups = list.flatMap((p, i) => (p.status === 'duplicate' ? [[p.row, i]] : []));
    box.innerHTML = `<p role="status"><strong>${ctx.esc(tn(rows.length + skipped.length, '{n} fila leída', '{n} filas leídas'))}</strong>:
        ${ctx.esc(t('{a} y {b}.', { a: tn(inn.n, '{n} cobro por {total}', '{n} cobros por {total}', { total: ctx.fmt(inn.total) }), b: tn(out.n, '{n} pago por {total}', '{n} pagos por {total}', { total: ctx.fmt(out.total) }) }))}</p>` +
      (notes.length ? `<ul class="muted small">${notes.map(x => `<li>${ctx.esc(x)}</li>`).join('')}</ul>` : '') +
      (dups.length ? `<details open><summary>${ctx.esc(tn(dups.length, '{n} posible duplicado: marca los que quieras importar', '{n} posibles duplicados: marca los que quieras importar'))}</summary>
        <p class="muted small">${t('Ya hay un movimiento con la misma fecha, descripción e importe en esa cuenta.')}</p>${dups.map(([x, i]) =>
        `<label class="check acc-row"><input type="checkbox" data-csv-dup="${i}" />${rowHtml(x)}</label>`).join('')}</details>` : '') +
      rows.slice(0, 5).map(x => `<div class="acc-row">${rowHtml(x)}</div>`).join('') +
      (rows.length > 5 ? `<p class="muted small">${t('…y {n} más.', { n: rows.length - 5 })}</p>` : '');
    paintButton(list);
  }

  function load(buffer) {
    parsed = parseCsv(decodeCsv(buffer), (ctx.state.user && ctx.state.user.currency) || 'EUR');
    if (parsed.error || !parsed.rows.length) ctx.track('csv_rechazado');
    setFieldError(el('csvError'), parsed.error || (parsed.rows.length ? '' : t('Ninguna fila se puede importar.')));
    render();
  }

  async function save() {
    const bank = el('csvBank').value;
    if (!bank || !selected(plan()).length) {
      setFieldError(el('csvError'), t('Falta la cuenta del banco o no hay filas que importar.'));
      return;
    }
    const user = ctx.currentUser;
    el('btnSaveCsv').disabled = true; // una segunda pulsación importaría dos veces
    // Copia previa (D-49). Importar solo añade asientos, así que sin copia se
    // pregunta en vez de impedirlo: también se puede trabajar sin conexión.
    await ctx.sync.flush();
    const failure = ctx.currentUser === user ? await ctx.backup.takeSnapshot() : 'session';
    if (failure === 'session' || ctx.currentUser !== user) return;
    if (failure && !await ctx.showConfirm(
      t('No se ha podido guardar una copia previa en el historial ({why}). La importación solo añade asientos. ¿Importar igualmente?',
        { why: failure === 'offline' ? t('sin conexión con el servidor') : t('error {code}', { code: failure }) }),
      { title: t('Importación CSV'), ok: t('Importar sin copia'), okClass: 'btn primary' })) { paintButton(); return; }
    if (ctx.currentUser !== user || csvModal.hidden) return;

    const list = plan();
    let picked = selected(list);
    const skippedDups = list.filter((p, i) => p.status === 'duplicate' && !chosen.has(i)).length;
    const lost = parsed.skipped.length + list.filter(p => p.status === 'orphan').length;
    // Muchos bancos ponen primero lo más reciente: se numera en orden (D-43).
    if (picked.length && picked[0].row.date > picked[picked.length - 1].row.date) picked = picked.reverse();
    let maxM = null;
    for (const { row, target } of picked) {
      const a = Math.abs(row.amount);
      const lines = row.amount > 0
        ? [{ accountId: bank, debit: a, credit: 0 }, { accountId: target, debit: 0, credit: a }]
        : [{ accountId: target, debit: a, credit: 0 }, { accountId: bank, debit: 0, credit: a }];
      ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: row.date, desc: row.desc, lines });
      const m = NR.monthKey(row.date);
      if (!maxM || m > maxM) maxM = m;
    }
    ctx.closeModal(csvModal);
    ctx.save();
    ctx.views.journal.clearFilters();
    if (maxM) ctx.views.journal.jumpToMonth(maxM);
    ctx.renderAll();
    ctx.showAlert(tn(picked.length, 'Importado {n} movimiento como asiento cuadrado.', 'Importados {n} movimientos como asientos cuadrados.') +
      (skippedDups ? '\n' + t('No importados por estar ya apuntados: {n}.', { n: skippedDups }) : '') +
      (lost ? '\n' + tn(lost, 'Omitida por los motivos indicados: {n} fila.', 'Omitidas por los motivos indicados: {n} filas.') : ''), t('Importación CSV'));
    ctx.track('csv_importado', { n_filas: picked.length });
  }

  function bind() {
    el('btnCsv').addEventListener('click', () => {
      fillCsvSelects();
      setFieldError(el('csvError'), '');
      parsed = null;
      render();
      ctx.openModal(csvModal);
      el('csvBank').focus();
    });
    el('btnCancelCsv').addEventListener('click', () => ctx.closeModal(csvModal));
    el('csvFileInput').addEventListener('change', ev => {
      const f = ev.target.files[0];
      if (!f) return;
      ev.target.value = '';
      const fail = message => { parsed = null; setFieldError(el('csvError'), message); render(); };
      if (f.size > MAX_FILE_MB * 1024 * 1024) {
        fail(t('El archivo pesa demasiado: como máximo, {n} MB.', { n: MAX_FILE_MB }));
        return;
      }
      const r = new FileReader();
      r.onload = () => load(r.result);
      r.onerror = () => fail(t('No se ha podido leer el archivo.'));
      r.readAsArrayBuffer(f);
    });
    for (const id of ['csvBank', 'csvIncome', 'csvExpense']) el(id).addEventListener('change', render);
    el('csvPreview').addEventListener('change', ev => {
      const i = ev.target.dataset.csvDup;
      if (i === undefined) return;
      if (ev.target.checked) chosen.add(Number(i)); else chosen.delete(Number(i));
      paintButton();
    });
    el('btnSaveCsv').addEventListener('click', save);
    ctx.dialogs.guardModal(csvModal, () => !!parsed);
  }

  /** Al cerrar sesión no debe quedar ningún movimiento en la página. */
  function reset() {
    parsed = null;
    chosen = new Set();
    el('csvPreview').innerHTML = '';
    for (const id of ['csvBank', 'csvIncome', 'csvExpense']) el(id).innerHTML = '';
    ctx.closeModal(csvModal);
  }

  return { bind, reset };
}
