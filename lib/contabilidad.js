/* NeverRed — lógica contable pura (sin DOM).
 * Se comparte entre el navegador (window.NR) y los tests de node (module.exports).
 * Todas las funciones son puras: reciben cuentas y asientos explícitos.
 */
(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) module.exports = factory();
  else root.NR = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const TYPES = ['Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto'];
  // Naturaleza deudora: suben por el Debe. El resto es acreedora (sube por el Haber).
  const DEBIT_NATURE = new Set(['Activo', 'Gasto']);

  /** Convierte un importe decimal a céntimos enteros sin coma flotante.
   * Acepta números y cadenas; redondea medio hacia arriba (lejos de cero)
   * solo en el tercer decimal. Los cálculos contables suman céntimos. */
  function toCents(n) {
    if (n === null || n === undefined || n === '') return 0;
    if (typeof n === 'number') {
      // Lo habitual: dos decimales como mucho. Si al volver sale el mismo número,
      // su texto es ese (hasta 15 cifras) y no hace falta leerlo (D-116).
      const c = Math.round(n * 100);
      if (c / 100 === n && Math.abs(c) <= 999999999999999) return c || 0;
    }
    const text = typeof n === 'string' ? n.trim() : String(n);
    if (!text) return 0;
    if (/[eE]/.test(text)) {
      const value = Number(text);
      if (!Number.isFinite(value)) return 0;
      return Math.sign(value) * Math.round(Math.abs(value) * 100);
    }
    const match = /^([+-]?)(\d*)(?:\.(\d*))?$/.exec(text);
    if (!match) {
      const value = Number(text);
      return Number.isFinite(value)
        ? Math.sign(value) * Math.round(Math.abs(value) * 100) : 0;
    }
    const sign = match[1] === '-' ? -1 : 1;
    const whole = match[2] || '0';
    const frac = match[3] || '';
    const padded = (frac + '00').slice(0, 3);
    let cents = Number(whole) * 100 + Number(padded.slice(0, 2));
    if (padded.charAt(2) >= '5') cents += 1;
    return sign * cents;
  }

  function fromCents(cents) { return (Number(cents) || 0) / 100; }

  function round2(n) { return fromCents(toCents(n)); }

  function entryTotal(e) {
    let d = 0, h = 0;
    for (const l of e.lines) {
      d += toCents(l.debit);
      h += toCents(l.credit);
    }
    return { d: fromCents(d), h: fromCents(h), balanced: d === h && d > 0 };
  }

  /** Totales por cuenta: {id: {debit, credit}} (suma interna en céntimos). */
  function totalsByAccount(accounts, entries) {
    const acc = {};
    for (const a of accounts) acc[a.id] = { debit: 0, credit: 0 };
    for (const e of entries) for (const l of e.lines) {
      if (!acc[l.accountId]) acc[l.accountId] = { debit: 0, credit: 0 };
      acc[l.accountId].debit += toCents(l.debit);
      acc[l.accountId].credit += toCents(l.credit);
    }
    const t = {};
    for (const id of Object.keys(acc)) {
      t[id] = { debit: fromCents(acc[id].debit), credit: fromCents(acc[id].credit) };
    }
    return t;
  }

  /** Saldo con signo según naturaleza (+ = saldo normal). */
  function balanceOf(acc, t) {
    const d = t[acc.id] ? toCents(t[acc.id].debit) : 0;
    const h = t[acc.id] ? toCents(t[acc.id].credit) : 0;
    return fromCents(DEBIT_NATURE.has(acc.type) ? d - h : h - d);
  }

  function typeTotals(accounts, entries) {
    const t = totalsByAccount(accounts, entries);
    const out = { Activo: 0, Pasivo: 0, Patrimonio: 0, Ingreso: 0, Gasto: 0 };
    const cents = { Activo: 0, Pasivo: 0, Patrimonio: 0, Ingreso: 0, Gasto: 0 };
    for (const a of accounts) cents[a.type] = (cents[a.type] || 0) + toCents(balanceOf(a, t));
    for (const type of Object.keys(cents)) out[type] = fromCents(cents[type]);
    return out;
  }

  /** Activo = Pasivo + Patrimonio + (Ingreso - Gasto) */
  function isBooksBalanced(accounts, entries) {
    const tt = typeTotals(accounts, entries);
    return toCents(tt.Activo) - toCents(tt.Pasivo) - toCents(tt.Patrimonio)
      - toCents(tt.Ingreso) + toCents(tt.Gasto) === 0;
  }

  /* Navegación por meses (Diario, PyG mensual). Todo puro y determinista:
   * el mes es 'YYYY-MM' y las fechas de asiento 'YYYY-MM-DD'. Sin Intl
   * para no depender del ICU del entorno. */
  const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];

  /* Idioma de las etiquetas (2.15.0). Por defecto, el español de siempre; el
   * frontal instala los nombres de otro idioma con `setLocaleText`, calculados
   * con Intl en el navegador. La lógica contable no cambia con el idioma. */
  const LOC = { short: null, label: null, date: null, from: 'Desde {d}', to: 'Hasta {d}' };

  /** Cambia los textos de fechas y meses. Sin argumentos, vuelve al español. */
  function setLocaleText(o) {
    const MESES_ES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
      'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
    o = o || {};
    MESES.splice(0, 12, ...(Array.isArray(o.months) && o.months.length === 12 ? o.months : MESES_ES));
    LOC.short = Array.isArray(o.short) && o.short.length === 12 ? o.short.slice() : null;
    LOC.label = typeof o.monthLabel === 'function' ? o.monthLabel : null;
    LOC.date = typeof o.date === 'function' ? o.date : null;
    LOC.from = typeof o.from === 'string' ? o.from : 'Desde {d}';
    LOC.to = typeof o.to === 'string' ? o.to : 'Hasta {d}';
  }

  /** Mes abreviado en minúsculas ('2026-12' -> 'dic') para los ejes. */
  function monthShort(ym) {
    const i = Number(String(ym).slice(5, 7)) - 1;
    if (LOC.short && LOC.short[i]) return LOC.short[i];
    const m = MESES[i];
    return m ? m.slice(0, 3) : String(ym);
  }

  /** 'YYYY-MM-DD' (o 'YYYY-MM') -> 'YYYY-MM'. */
  function monthKey(dateStr) { return String(dateStr || '').slice(0, 7); }

  /** Desplaza un mes N posiciones (negativo = atrás). Fuera de los años 1 a 9999
   *  no hay mes que valga: se queda donde está (D-100). */
  function addMonths(ym, n) {
    const y = Number(String(ym).slice(0, 4));
    const m = Number(String(ym).slice(5, 7));
    if (!y || !m || m < 1 || m > 12) return ym;
    const total = (y * 12 + (m - 1)) + n;
    const ry = Math.floor(total / 12);
    if (ry < 1 || ry > 9999) return ym;
    const rm = (total % 12) + 1;
    return String(ry).padStart(4, '0') + '-' + String(rm).padStart(2, '0');
  }

  function monthStart(ym) { return ym + '-01'; }

  function monthEnd(ym) {
    const y = Number(String(ym).slice(0, 4));
    const m = Number(String(ym).slice(5, 7));
    if (!y || !m || m < 1 || m > 12) return ym + '-01';
    return ym + '-' + String(new Date(y, m, 0).getDate()).padStart(2, '0');
  }

  /** Hoy en la zona horaria del dispositivo. `toISOString()` daría el día de
   *  UTC, que cerca de medianoche es otro (D-42). */
  function today() {
    const n = new Date();
    return n.getFullYear() + '-' + String(n.getMonth() + 1).padStart(2, '0')
      + '-' + String(n.getDate()).padStart(2, '0');
  }

  function currentMonth() { return today().slice(0, 7); }

  /** Orden de dos fechas ISO: comparar el texto basta y cuesta la mitad que
   *  `localeCompare` (D-116). */
  function compareDates(a, b) {
    const x = String(a), y = String(b);
    return x < y ? -1 : (x > y ? 1 : 0);
  }

  /** Orden cronológico: fecha, número de asiento y, si no lo hay,
   *  identificador, que es aleatorio y solo da un orden estable (D-43). */
  function compareEntries(a, b) {
    return compareDates(a.date, b.date) ||
      (Number(a.n) || 0) - (Number(b.n) || 0) ||
      String(a.id).localeCompare(String(b.id));
  }

  /** '2026-10' -> 'Octubre de 2026'. */
  function monthLabel(ym) {
    const y = String(ym).slice(0, 4);
    const m = Number(String(ym).slice(5, 7));
    if (!MESES[m - 1]) return String(ym);
    if (LOC.label) return LOC.label(Number(y), m);
    return MESES[m - 1].charAt(0).toUpperCase() + MESES[m - 1].slice(1) + ' de ' + y;
  }

  /** Mes más antiguo con asientos, o null si no hay. */
  function minMonth(entries) {
    let min = null;
    for (const e of entries || []) {
      const k = monthKey(e.date);
      if (/^\d{4}-\d{2}$/.test(k) && (min === null || k < min)) min = k;
    }
    return min;
  }

  /** 'YYYY-MM-DD' -> 'DD/MM/YYYY'. */
  function fmtDateES(iso) {
    const s = String(iso || '');
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (m && LOC.date) return LOC.date(Number(m[1]), Number(m[2]), Number(m[3]));
    return m ? `${m[3]}/${m[2]}/${m[1]}` : s;
  }

  /** Etiqueta del modo rango: ambos, solo desde o solo hasta. */
  function rangeLabel(from, to) {
    if (from && to) return `${fmtDateES(from)} - ${fmtDateES(to)}`;
    if (from) return LOC.from.replace('{d}', fmtDateES(from));
    if (to) return LOC.to.replace('{d}', fmtDateES(to));
    return '';
  }

  /** Asientos del mes 'YYYY-MM'. */
  function entriesOfMonth(entries, ym) {
    return (entries || []).filter(e => monthKey(e.date) === ym);
  }

  /** Asientos del mes hasta el día `day` incluido (sin él, el mes entero).
   *  Un día que el mes no tiene cuenta como su último día: el 31 de
   *  diciembre se compara con el 30 de noviembre. */
  function entriesOfMonthUpTo(entries, ym, day) {
    const list = entriesOfMonth(entries, ym);
    if (!day) return list;
    const last = monthEnd(ym);
    const limit = ym + '-' + String(Math.min(Number(day), Number(last.slice(8, 10)))).padStart(2, '0');
    return list.filter(e => e.date <= limit);
  }

  /** Gasto neto del mes por cuenta de gasto: {id: importe}. Con `day`,
   *  solo hasta ese día del mes (para comparar meses a la misma altura). */
  function monthlySpend(accounts, entries, ym, day) {
    const cents = {};
    for (const a of accounts) if (a.type === 'Gasto') cents[a.id] = 0;
    for (const e of entriesOfMonthUpTo(entries, ym, day)) for (const l of e.lines) {
      if (l.accountId in cents) cents[l.accountId] += toCents(l.debit) - toCents(l.credit);
    }
    const out = {};
    for (const id of Object.keys(cents)) out[id] = fromCents(cents[id]);
    return out;
  }

  /** Ingresos y gastos netos del mes 'YYYY-MM', exactos en céntimos:
   *  {income, expense, result}. Con `day`, solo hasta ese día del mes. Puro. */
  function monthFlow(accounts, entries, ym, day) {
    const type = {};
    for (const a of accounts || []) type[a.id] = a.type;
    let inc = 0, exp = 0;
    for (const e of entriesOfMonthUpTo(entries, ym, day)) for (const l of e.lines || []) {
      if (type[l.accountId] === 'Ingreso') inc += toCents(l.credit) - toCents(l.debit);
      if (type[l.accountId] === 'Gasto') exp += toCents(l.debit) - toCents(l.credit);
    }
    return { income: fromCents(inc), expense: fromCents(exp), result: fromCents(inc - exp) };
  }

  /** Parte de los ingresos que no se gasta, en % con un decimal. Sin
   *  ingresos no hay tasa (null): un % sobre cero no significa nada. */
  function savingsRate(income, expense) {
    const i = toCents(income), x = toCents(expense);
    if (i <= 0) return null;
    return Math.round(((i - x) * 1000) / i) / 10;
  }

  /** Gasto neto de cada día entre dos fechas incluidas: {'YYYY-MM-DD': importe},
   *  solo los días con gasto distinto de cero. Puro. */
  function dailySpend(accounts, entries, from, to) {
    const gasto = new Set((accounts || []).filter(a => a.type === 'Gasto').map(a => a.id));
    const cents = {};
    for (const e of entries || []) {
      const d = String(e.date || '');
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d) || d < from || d > to) continue;
      for (const l of e.lines || []) {
        if (gasto.has(l.accountId)) cents[d] = (cents[d] || 0) + toCents(l.debit) - toCents(l.credit);
      }
    }
    const out = {};
    for (const d of Object.keys(cents)) if (cents[d]) out[d] = fromCents(cents[d]);
    return out;
  }

  /** Parte transcurrida del mes 'YYYY-MM' a fecha `day` (0..1): el día de hoy
   *  cuenta entero. Un mes pasado vale 1 y uno futuro 0. */
  function monthPace(ym, day) {
    const d = String(day || today());
    if (monthKey(d) > ym) return 1;
    if (monthKey(d) < ym) return 0;
    const last = Number(monthEnd(ym).slice(8, 10));
    return Number(d.slice(8, 10)) / last;
  }

  /** Estado de un presupuesto, con un solo criterio para todas las pantallas
   *  (D-44). El porcentaje se trunca: el 79,5 % todavía no es el 80 %.
   *  Devuelve {pct, level}: 'none' (sin límite), 'ok', 'warn' u 'over'. */
  function budgetStatus(spent, limit) {
    const s = toCents(spent), b = toCents(limit);
    if (b <= 0) return { pct: 0, level: 'none' };
    const pct = Math.max(0, Number(BigInt(s) * 100n / BigInt(b)));
    return { pct, level: s > b ? 'over' : (pct >= 80 ? 'warn' : 'ok') };
  }

  /** Mayor de una cuenta con saldo corrido. ym=null → histórico completo.
   *  En modo mensual, lo anterior al mes suma al saldo inicial (arrastre)
   *  y lo posterior no cuenta (el final es el saldo a fin de mes).
   *  Devuelve {inicial, movs: [{date, desc, d, h, run}], final}. Puro. */
  function mayorMovements(entries, accountId, type, ym) {
    const start = ym ? monthStart(ym) : null;
    const end = ym ? monthEnd(ym) : null;
    const list = (entries || []).filter(e => (e.lines || []).some(l => l.accountId === accountId))
      .sort(compareEntries);
    const sign = DEBIT_NATURE.has(type) ? 1 : -1;
    let run = 0, inicial = 0, started = false; // en céntimos
    const movs = [];
    for (const e of list) {
      for (const l of e.lines) {
        if (l.accountId !== accountId) continue;
        const d = Number(l.debit) || 0, h = Number(l.credit) || 0;
        const delta = sign * (toCents(d) - toCents(h));
        if (start && e.date < start) { run += delta; continue; }
        if (end && e.date > end) continue;
        if (!started) { inicial = run; started = true; }
        run += delta;
        movs.push({ date: e.date, desc: e.desc, d, h, run: fromCents(run), entry: e });
      }
    }
    if (!started) inicial = run; // mes sin movimientos: el inicial es todo el arrastre
    return { inicial: fromCents(inicial), movs, final: fromCents(run) };
  }

  /** Serie diaria de saldos para los gráficos de evolución (ventana de días
   *  hasta hoy, con arrastre previo y relleno). Devuelve
   *  {dates: [iso], series: [{accountId, name, points: [n]}], total: [n]},
   *  donde series cubre las cuentas del grupo ('Activo' por defecto, o
   *  'Pasivo') y total = activos − pasivos (patrimonio) para activos o la
   *  suma de pasivos para pasivos. Puro. */
  function balanceSeries(accounts, entries, days, todayStr, group) {
    days = days || 180;
    group = group === 'Pasivo' ? 'Pasivo' : 'Activo';
    const lastDay = /^\d{4}-\d{2}-\d{2}$/.test(todayStr || '') ? todayStr : today();
    const [ty, tm, td] = lastDay.split('-').map(Number);
    const base = Date.UTC(ty, tm - 1, td);
    const dates = [];
    for (let i = days - 1; i >= 0; i--) {
      dates.push(new Date(base - i * 86400000).toISOString().slice(0, 10));
    }
    // Las archivadas siguen contando (el dinero no desaparece al archivar):
    // archivar solo las oculta de los selectores, no de los totales.
    const accs = (accounts || []).filter(a => a.type === 'Activo' || a.type === 'Pasivo');
    const series = accs.filter(a => a.type === group)
      .map(a => ({ accountId: a.id, name: a.name, points: [] }));
    // Movimientos en céntimos por cuenta y día; lo anterior cuenta desde el primero.
    const day = new Map(dates.map((d, i) => [d, i]));
    const moves = new Map(accs.map(a => [a.id, new Array(days).fill(0)]));
    for (const e of entries || []) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(e.date || '') || e.date > lastDay) continue;
      const i = e.date <= dates[0] ? 0 : (day.get(e.date) ?? dates.findIndex(d => d >= e.date));
      for (const l of e.lines || []) {
        const m = moves.get(l.accountId);
        if (m) m[i] += toCents(l.debit) - toCents(l.credit);
      }
    }
    // Patrimonio: lo que hay en el debe de activos y pasivos; un pasivo resta solo.
    const sum = accs.filter(a => group === 'Activo' || a.type === 'Pasivo').map(a => moves.get(a.id));
    const running = (rows, sign) => {
      let run = 0;
      return dates.map((_, i) => { for (const m of rows) run += m[i]; return fromCents(sign * run); });
    };
    const sign = group === 'Pasivo' ? -1 : 1;
    for (const s of series) s.points = running([moves.get(s.accountId)], sign);
    return { dates, series, total: running(sum, sign) };
  }

  /** Saldo de cada cuenta de activo y de pasivo al cierre de varios meses (del
   *  más antiguo al más reciente), en una sola pasada (D-115). Por cada mes,
   *  {per: {id: saldo}, assets, liabilities}. Puro. */
  function monthEndBalances(accounts, entries, months) {
    const accs = (accounts || []).filter(a => a.type === 'Activo' || a.type === 'Pasivo');
    const ends = months.map(monthEnd);
    const moves = new Map(accs.map(a => [a.id, new Array(ends.length).fill(0)]));
    for (const e of entries || []) {
      const i = ends.findIndex(end => (e.date || '') <= end);
      if (i < 0) continue;
      for (const l of e.lines || []) {
        const m = moves.get(l.accountId);
        if (m) m[i] += toCents(l.debit) - toCents(l.credit);
      }
    }
    const run = new Map(accs.map(a => [a.id, 0]));
    return ends.map((_, i) => {
      const per = {}, total = { Activo: 0, Pasivo: 0 };
      for (const a of accs) {
        run.set(a.id, run.get(a.id) + moves.get(a.id)[i]);
        const cents = DEBIT_NATURE.has(a.type) ? run.get(a.id) : -run.get(a.id);
        per[a.id] = fromCents(cents);
        total[a.type] += cents;
      }
      return { per, assets: fromCents(total.Activo), liabilities: fromCents(total.Pasivo) };
    });
  }

  /** Saldo diario de una cuenta en los últimos `days` días hasta `todayStr`
   *  (incluido), con lo anterior como arrastre. Mismo signo que el mayor
   *  (+ = saldo normal de su naturaleza). Devuelve {dates, points}. Puro. */
  function accountSeries(entries, accountId, type, days, todayStr) {
    days = days || 180;
    const lastDay = /^\d{4}-\d{2}-\d{2}$/.test(todayStr || '') ? todayStr : today();
    const [ty, tm, td] = lastDay.split('-').map(Number);
    const base = Date.UTC(ty, tm - 1, td);
    const dates = [];
    for (let i = days - 1; i >= 0; i--) dates.push(new Date(base - i * 86400000).toISOString().slice(0, 10));
    const sign = DEBIT_NATURE.has(type) ? 1 : -1;
    const delta = [];
    for (const e of entries || []) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(e.date || '')) continue;
      let c = 0;
      for (const l of e.lines || []) if (l.accountId === accountId) c += toCents(l.debit) - toCents(l.credit);
      if (c) delta.push([e.date, c * sign]);
    }
    delta.sort((a, b) => compareDates(a[0], b[0]));
    let p = 0, run = 0;
    const points = dates.map(d => {
      while (p < delta.length && delta[p][0] <= d) run += delta[p++][1];
      return fromCents(run);
    });
    return { dates, points };
  }

  // Paginación del Diario: primeros `shown` + cuántos faltan.
  /** Meses que le faltan a una plantilla recurrente, del más antiguo al
   *  actual. Sin `lastRun` no se sabe desde cuándo: solo el actual. Con el reloj
   *  atrasado puede ser posterior y no falta ninguno (D-40, D-73). Más de 50 años
   *  atrás no es una plantilla olvidada, sino una fecha imposible (D-100). */
  function pendingMonths(lastRun, month) {
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(lastRun || '')) return [month];
    const index = ym => Number(ym.slice(0, 4)) * 12 + Number(ym.slice(5, 7));
    const missing = Math.max(0, index(month) - index(lastRun));
    if (missing > 600) return [month];
    return Array.from({ length: missing }, (_, i) => addMonths(month, i + 1 - missing));
  }
  function paginate(list, shown) {
    shown = Math.max(0, Number(shown) || 0);
    return { page: list.slice(0, shown), rest: Math.max(0, list.length - shown) };
  }

  // --- Simuladores (Herramientas): cálculo puro, sin persistencia ---
  // Son estimaciones en coma flotante: sus resultados nunca llegan al libro.
  const SIM_MAX = 9999999999999.99; // el mismo tope que un importe del libro
  /** Veces por año: capitalización (también diaria) y cuotas o aportaciones. */
  const COMP_FREQS = [365, 12, 4, 2, 1];
  const PAY_FREQS = [12, 4, 2, 1];
  const MAX_SIM_ROWS = 20;
  /** Un campo vacío no es un 0 %: hay que escribirlo (D-64). */
  function rateOf(v) { return String(v ?? '').trim() === '' ? NaN : Number(v); }
  /** Campo opcional: vacío vale `empty`. */
  function optOf(v, empty = 0) { return String(v ?? '').trim() === '' ? empty : Number(v); }
  const isBlank = v => String(v ?? '').trim() === '';
  /** Tipo de cada periodo de pago con un nominal anual capitalizado `comp`
   *  veces al año. Si coinciden, es el nominal dividido sin más. */
  function periodRate(annualPct, comp, per) {
    const r = annualPct / 100;
    return comp === per ? r / per : Math.pow(1 + r / comp, comp / per) - 1;
  }
  /** Tipo por periodo que iguala lo recibido con los pagos (TIR, bisección). */
  function irr(received, flows) {
    const npv = j => {
      let v = received, d = 1;
      for (const f of flows) { d *= 1 + j; v -= f / d; }
      return v;
    };
    let lo = -0.99, hi = 1;
    while (npv(hi) < 0 && hi < 1e6) hi *= 2;
    for (let k = 0; k < 200; k++) {
      const mid = (lo + hi) / 2;
      if (npv(mid) < 0) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }
  /** Error con su texto en español y, para traducirlo, la plantilla y sus
   *  valores (2.15.0): `{ error, key, params }`. */
  function simError(key, params) {
    return { error: key.replace(/\{(\w+)\}/g, (m, k) => String(params[k])), key, params };
  }
  /** Filas opcionales (amortizaciones, retiradas): las vacías no cuentan. */
  function simRows(rows, months, what) {
    const out = [];
    for (const [idx, x] of (Array.isArray(rows) ? rows : []).entries()) {
      if (isBlank(x && x.month) && isBlank(x && x.amount)) continue;
      const month = Number(x.month), amount = round2(isBlank(x.amount) ? NaN : x.amount);
      const n = idx + 1;
      if (!Number.isInteger(month) || month < 1 || month > months) return simError(what + ' {n}: el mes va de 1 a {max}.', { n, max: months });
      if (!(amount > 0) || amount > 1e9) return simError(what + ' {n}: el importe debe ser mayor que 0.', { n });
      out.push({ n, month, amount, mode: x.mode === 'plazo' ? 'plazo' : 'cuota' });
    }
    if (out.length > MAX_SIM_ROWS) return simError('Como máximo {max} filas de «' + what.toLowerCase() + '».', { max: MAX_SIM_ROWS });
    return { rows: out };
  }

  // Préstamo francés. Entre dos sucesos (fin de la carencia, amortización)
  // el saldo sale de la fórmula cerrada, no de restar cuota a cuota: así no
  // se pierde precisión con tipos altos y plazos largos. Solo se redondean los
  // acumulados de cada año: capital + intereses = pagado, también fila a fila.
  // Las amortizaciones y la cancelación se aplican al pagar la cuota del
  // periodo que contiene su mes.
  function runLoan(P, i, N, per, G, extras, cancelPeriod, fee) {
    const annuity = (B, n) => (i === 0 ? B / n : B * i / (1 - Math.pow(1 + i, -n)));
    // Pagado en `t` cuotas iguales; por años enteros, igual que la 2.9.1.
    const times = (A, t) => (t % per === 0 ? A * (t / per) * per : A * t);
    let B = P, seg = null, paidBase = 0, fees = 0, last = 0, firstA = null, graceA = null;
    let prevCap = 0, prevInt = 0, prevFee = 0, cancel = null;
    const flows = [], schedule = [], ignored = [];
    const paidNow = () => paidBase + (seg ? times(seg.A, seg.full) + seg.partial : 0);
    // Tramo nuevo desde el periodo k0 con el saldo actual. Sin cuota dada, la
    // que lo amortiza justo en el plazo que queda (fórmula estable).
    const startSeg = (k0, A = null) => {
      paidBase = paidNow();
      const n0 = N - k0;
      seg = { B0: B, k0, n0, A: A === null ? annuity(B, n0) : A, exact: A === null, full: 0, partial: 0 };
    };
    const balanceAt = t => {
      const { B0, n0, A, exact } = seg;
      if (exact) return i === 0 ? B0 * (1 - t / n0) : B0 * (1 - Math.pow(1 + i, t - n0)) / (1 - Math.pow(1 + i, -n0));
      const g = Math.pow(1 + i, t);
      return i === 0 ? B0 - A * t : B0 * g - A * (g - 1) / i;
    };
    for (const x of extras) x.period = Math.ceil(x.month * per / 12);
    for (let k = 1; k <= N && B > 0; k++) {
      let pay;
      if (k <= G) {
        pay = B * i; paidBase += pay;
        if (graceA === null) graceA = pay;
      } else {
        if (!seg) startSeg(k - 1);
        if (firstA === null) firstA = seg.A;
        const t = k - seg.k0;
        const next = seg.exact && t === seg.n0 ? 0 : balanceAt(t);
        if (next > 1e-7 || (seg.exact && t === seg.n0)) { pay = seg.A; seg.full++; B = Math.max(0, next); }
        else { pay = B * (1 + i); seg.partial += pay; B = 0; } // última cuota, menor
      }
      let extra = 0, extraFee = 0;
      for (const x of extras) {
        if (x.period !== k) continue;
        if (B <= 0) { ignored.push(x.n); continue; }
        const amt = Math.min(x.amount, B);
        B -= amt; extra += amt; extraFee += amt * fee;
        if (B < 1e-7) B = 0;
        paidBase += amt;
        if (seg && B > 0 && k < N) startSeg(k, x.mode === 'cuota' ? null : seg.A);
      }
      if (k === cancelPeriod && B > 0) {
        cancel = { balance: round2(B), fee: round2(B * fee), amount: round2(B + B * fee) };
        extra += B; extraFee += B * fee; paidBase += B; B = 0;
      }
      fees += extraFee; last = k;
      flows.push(pay + extra + extraFee);
      if (k % per === 0 || B === 0 || k === N) {
        const cap = toCents(P) - toCents(B);
        const int = Math.max(prevInt, toCents(paidNow() - (P - B)));
        const fc = toCents(fees);
        schedule.push({ year: Math.ceil(k / per), capital: fromCents(cap - prevCap),
          interest: fromCents(int - prevInt), fees: fromCents(fc - prevFee), balance: fromCents(toCents(B)) });
        prevCap = cap; prevInt = int; prevFee = fc;
      }
    }
    // Lo que llega con el préstamo ya pagado no se aplica.
    for (const x of extras) if (x.period > last && !ignored.includes(x.n)) ignored.push(x.n);
    return { payment: round2(firstA), lastPayment: round2(seg ? seg.A : firstA), gracePayment: graceA === null ? null : round2(graceA),
      capitalC: prevCap, interestC: prevInt, prepayFeesC: prevFee, periods: last, flows, schedule,
      cancel, ignored: ignored.sort((a, b) => a - b) };
  }

  /** Simulador de préstamos. Devuelve {error} con el motivo si algún dato no vale.
   *  o: principal, rate (TIN %), years, comp y pay (veces por año), graceMonths,
   *  openFeePct, prepayFeePct, cancelMonth y extras [{month, amount, mode}]. */
  function loanPlan(o = {}) {
    const P = isBlank(o.principal) ? NaN : round2(o.principal);
    const rate = rateOf(o.rate), years = Number(o.years);
    const comp = Number(o.comp ?? 12), per = Number(o.pay ?? 12);
    if (!(P > 0) || P > 1e9) return { error: 'El importe debe ser mayor que 0 y como máximo 1.000.000.000.' };
    if (!(rate >= 0) || rate > 100) return { error: 'Escribe el TIN entre 0 y 100 % (0 si no hay intereses).' };
    if (!(years >= 1) || years > 50 || !Number.isInteger(years)) return { error: 'El plazo es un número entero de años, de 1 a 50.' };
    if (!COMP_FREQS.includes(comp)) return { error: 'Elige la capitalización.' };
    if (!PAY_FREQS.includes(per)) return { error: 'Elige la periodicidad de la cuota.' };
    const step = 12 / per, months = years * 12;
    const grace = optOf(o.graceMonths);
    if (!Number.isInteger(grace) || grace < 0 || grace >= months) return { error: 'La carencia es un número entero de meses, menor que el plazo.' };
    if (grace % step) return simError('La carencia debe ser múltiplo de {n} meses, lo que dura cada cuota.', { n: step });
    const openPct = optOf(o.openFeePct), feePct = optOf(o.prepayFeePct);
    if (!(openPct >= 0 && openPct < 100)) return { error: 'La comisión de apertura va de 0 a menos de 100 %.' };
    if (!(feePct >= 0 && feePct <= 100)) return { error: 'La comisión por amortización anticipada va de 0 a 100 %.' };
    const cancelMonth = optOf(o.cancelMonth, null);
    if (cancelMonth !== null && (!Number.isInteger(cancelMonth) || cancelMonth < 1 || cancelMonth > months)) {
      return simError('El mes de cancelación va de 1 a {max}.', { max: months });
    }
    const ex = simRows(o.extras, months, 'Amortización');
    if (ex.error) return ex;
    const i = periodRate(rate, comp, per), N = years * per, G = grace / step;
    const cancelPeriod = cancelMonth === null ? null : Math.ceil(cancelMonth / step);
    const run = runLoan(P, i, N, per, G, ex.rows, cancelPeriod, feePct / 100);
    const openFee = round2(P * openPct / 100);
    const openC = toCents(openFee);
    const result = {
      periodsPerYear: per, payment: run.payment, lastPayment: run.lastPayment, gracePayment: run.gracePayment,
      total: fromCents(run.capitalC + run.interestC + run.prepayFeesC + openC),
      interest: fromCents(run.interestC), openFee, prepayFees: fromCents(run.prepayFeesC),
      fees: fromCents(run.prepayFeesC + openC),
      tae: round2((Math.pow(1 + irr(P - openFee, run.flows), per) - 1) * 100),
      months: run.periods * step, plannedMonths: months, schedule: run.schedule,
      cancel: run.cancel && { month: cancelMonth, ...run.cancel }, ignored: run.ignored, savings: null,
    };
    if (ex.rows.length || cancelPeriod !== null) {
      const base = runLoan(P, i, N, per, G, [], null, 0);
      result.savings = { interest: fromCents(base.interestC - run.interestC), months: (base.periods - run.periods) * step };
    }
    return result;
  }
  /** La versión de siempre: cuota mensual, capitalización mensual y nada más.
   *  null si algún dato no vale. */
  function loanQuote(principal, annualRatePct, years) {
    const q = loanPlan({ principal, rate: annualRatePct, years });
    if (q.error) return null;
    return { monthly: q.payment, total: q.total, interest: q.interest,
      schedule: q.schedule.map(s => ({ year: s.year, capital: s.capital, interest: s.interest })) };
  }

  /** Simulador de rendimientos, mes a mes. Con capitalización diaria o mensual
   *  el interés se suma cada mes; con una más larga se acumula sin capitalizar
   *  hasta el final de su periodo. La comisión de gestión se cobra cada mes
   *  sobre el valor y el impuesto, una sola vez al final sobre toda la
   *  ganancia. Devuelve {error}, {tooBig: true} si no cabe en un importe, o el
   *  resultado. o: initial, contribution, freq, timing ('inicio' | 'fin'), rate,
   *  comp, years, growthPct, feePct, taxPct, inflationPct y withdrawals
   *  [{month, amount}]. */
  function yieldPlan(o = {}) {
    const initial = optOf(o.initial), c = optOf(o.contribution);
    const rate = rateOf(o.rate), years = Number(o.years);
    const comp = Number(o.comp ?? 12), freq = Number(o.freq ?? 12), atStart = o.timing === 'inicio';
    if (!(initial >= 0) || initial > 1e9) return { error: 'El capital inicial va de 0 a 1.000.000.000.' };
    if (!(c >= 0) || c > 1e7) return { error: 'La aportación va de 0 a 10.000.000.' };
    if (!(rate >= 0) || rate > 100) return { error: 'Escribe la rentabilidad entre 0 y 100 % (0 si no hay).' };
    if (!(years >= 1) || years > 50 || !Number.isInteger(years)) return { error: 'El plazo es un número entero de años, de 1 a 50.' };
    if (!COMP_FREQS.includes(comp)) return { error: 'Elige la capitalización.' };
    if (!PAY_FREQS.includes(freq)) return { error: 'Elige la frecuencia de las aportaciones.' };
    const growth = optOf(o.growthPct), fee = optOf(o.feePct), tax = optOf(o.taxPct), infl = optOf(o.inflationPct);
    for (const [v, name] of [[growth, 'La subida anual de la aportación'], [fee, 'La comisión de gestión'],
      [tax, 'El impuesto'], [infl, 'La inflación']]) {
      if (!(v >= 0 && v <= 100)) return { error: `${name} va de 0 a 100 %.` };
    }
    const months = years * 12;
    const wd = simRows(o.withdrawals, months, 'Retirada');
    if (wd.error) return wd;
    const r = rate / 100, step = 12 / freq;
    const fm = comp >= 12 ? (comp === 12 ? 1 + r / 12 : Math.pow(1 + r / comp, comp / 12)) : null;
    const capEvery = comp >= 12 ? 1 : 12 / comp;
    let B = initial, invested = initial, withdrawn = 0, interest = 0, fees = 0, accrued = 0;
    const yearly = [], capped = [];
    for (let m = 0; m < months; m++) {
      const cy = c * Math.pow(1 + growth / 100, Math.floor(m / 12));
      if (atStart && m % step === 0) { B += cy; invested += cy; }
      if (fm !== null) { const before = B; B *= fm; interest += B - before; }
      else {
        accrued += B * r / 12;
        if ((m + 1) % capEvery === 0) { B += accrued; interest += accrued; accrued = 0; }
      }
      if (fee) { const f = B * fee / 100 / 12; B -= f; fees += f; }
      if (!atStart && (m + 1) % step === 0) { B += cy; invested += cy; }
      for (const w of wd.rows) {
        if (w.month !== m + 1) continue;
        const amt = Math.min(w.amount, B);
        if (amt < w.amount) capped.push(w.n);
        B -= amt; withdrawn += amt;
      }
      if ((m + 1) % 12 === 0) {
        B = round2(B);
        if (B > SIM_MAX) return { tooBig: true };
        yearly.push({ year: (m + 1) / 12, invested: round2(invested), withdrawn: round2(withdrawn), value: B });
      }
    }
    const gain = round2(B + withdrawn - invested);
    const taxAmount = Math.min(B, round2(Math.max(0, gain) * tax / 100));
    const net = round2(B - taxAmount);
    return { invested: round2(invested), withdrawn: round2(withdrawn), final: B, gain,
      interest: round2(interest), fees: round2(fees), tax: taxAmount, net,
      real: round2(net / Math.pow(1 + infl / 100, years)),
      tae: round2((Math.pow(1 + r / comp, comp) - 1) * 100), yearly, capped };
  }
  /** La versión de siempre: aportación mensual a final de mes, capitalización
   *  mensual. null si algún dato no vale; {tooBig: true} si no cabe. */
  function yieldGrowth(initial, monthly, annualRatePct, years) {
    const g = yieldPlan({ initial, contribution: monthly, rate: annualRatePct, years });
    if (g.error) return null;
    if (g.tooBig) return g;
    return { invested: g.invested, final: g.final, gain: g.gain,
      yearly: g.yearly.map(y => ({ year: y.year, invested: y.invested, value: y.value })) };
  }

  return { TYPES, DEBIT_NATURE, MESES, setLocaleText, monthShort, round2, toCents, fromCents, entryTotal, totalsByAccount, balanceOf, typeTotals, isBooksBalanced,
    monthKey, addMonths, monthStart, monthEnd, currentMonth, compareEntries, monthLabel, minMonth, fmtDateES, rangeLabel, entriesOfMonth, monthlySpend, monthFlow, savingsRate, dailySpend, monthPace, budgetStatus,
    mayorMovements, balanceSeries, monthEndBalances, accountSeries, loanQuote, yieldGrowth, loanPlan, yieldPlan, paginate, pendingMonths };
});
