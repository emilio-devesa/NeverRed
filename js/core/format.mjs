/* NeverRed — formateadores de importes y fechas (A-04.1).
 * `fmt()` depende de la divisa del usuario, así que se construye con un lector
 * explícito de la divisa en lugar de leer el estado global. */
import { CURRENCIES } from './constants.mjs';
import { NR } from './nr.mjs';
import { esc } from './util.mjs';

export { esc };

export function round2(n) { return NR.round2(n); }

import { GL, currentLang, currentLocale, t } from '../i18n/i18n.mjs';

/* Los formateadores siguen el idioma elegido (2.15.0). Se crean al primer uso
 * de cada idioma y se guardan: crear un Intl.NumberFormat en cada importe de
 * una tabla larga se nota. */
const cache = new Map();
function cached(kind, make) {
  const key = kind + '|' + currentLocale();
  if (!cache.has(key)) cache.set(key, make(currentLocale()));
  return cache.get(key);
}

/* `useGrouping: 'always'`: en español Intl no separa los miles de los
 * números de cuatro cifras («1016,54» junto a «11.317,47»), y en una misma
 * tabla parecía un error. Un navegador sin ese valor lo trata como `true` y
 * vuelve a la regla anterior: nada se rompe. */
export function fmtNum(n) {
  return cached('num', l => new Intl.NumberFormat(l, {
    minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: 'always',
  })).format(n || 0);
}

/** Etiqueta de un eje: con los decimales justos del paso de la escala. */
export function fmtTick(n, decimals = 0) {
  return cached('tick' + decimals, l => new Intl.NumberFormat(l, {
    minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: 'always',
  })).format(n || 0);
}

/** Margen izquierdo de un gráfico: 56 px, o los que pida la cifra más larga de su
 *  escala (`niceTicks`), que se cortaba desde el millón (U-60). `size`: cuerpo de letra. */
export function axisWidth({ ticks, decimals }, size, unit = '') {
  const longest = Math.max(...ticks.map(v => (fmtTick(v, decimals) + unit).length));
  return Math.max(56, Math.ceil(longest * size * 0.58) + 7);
}

/** Porcentaje con un decimal como mucho: «41,5 %» (en inglés, «41.5%»), sin separar la cifra del signo. */
export function fmtPct(n) {
  if (currentLocale() === 'es-ES') {
    return cached('pct-es', l => new Intl.NumberFormat(l, { maximumFractionDigits: 1, useGrouping: 'always' })).format(n || 0) + '\u00a0%';
  }
  return cached('pct', l => new Intl.NumberFormat(l, { style: 'percent', maximumFractionDigits: 1, useGrouping: 'always' }))
    .format((n || 0) / 100);
}

const fmtDate = ts => cached('date', l => new Intl.DateTimeFormat(l)).format(ts);
const fmtDateTime = ts => cached('datetime', l => new Intl.DateTimeFormat(l, {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
})).format(ts);

/** Nombre de la persona. «contable» es el valor que se guarda cuando no ha dado
 *  ninguno: se enseña en el idioma de la interfaz (U-33). */
export const personName = name => (!name || name === 'contable' ? t('contable') : name);

/** «MXN · peso mexicano», en el idioma de la interfaz (U-42). */
function currencyLabel(code) {
  try {
    const name = cached('currency', l => new Intl.DisplayNames(l, { type: 'currency' })).of(code);
    return name && name !== code ? `${code} · ${name}` : code;
  } catch { return code; }
}

/** Opciones de un selector de divisa. La del libro está siempre, aunque no sea de
 *  la lista: sin ella, el selector elegiría la primera. */
export function currencyOptions(selected) {
  return [...new Set([...CURRENCIES, selected])].sort().map(code =>
    `<option value="${esc(code)}"${code === selected ? ' selected' : ''}>${esc(currencyLabel(code))}</option>`).join('');
}

/** Inicial de un día de la semana, contando desde el lunes (0). */
export function dayInitial(i) {
  if (currentLang() === 'gl') return GL.days[i];
  return cached('weekday', l => new Intl.DateTimeFormat(l, { weekday: 'narrow', timeZone: 'UTC' }))
    .format(new Date(Date.UTC(2024, 0, 1 + i)));
}

/** «diciembre de 2026», para el medio de una frase: `NR.monthLabel` lo da con mayúscula. */
export function monthText(ym) {
  const label = NR.monthLabel(ym), name = NR.MESES[Number(String(ym).slice(5, 7)) - 1] || '';
  // Donde el mes no va primero (japonés, chino) o siempre lleva mayúscula (inglés, alemán), se queda igual.
  return label.charAt(0).toLowerCase() === name.charAt(0) ? name.charAt(0) + label.slice(1) : label;
}

/** Un mes, con año o sin él, como lo pide cada frase (D-143): `monthOf`, detrás de «de», y `monthIn`,
 *  detrás de «en». El ruso lo declina, el francés apostrofa («d’octobre») y el italiano dice «ad agosto». */
export function monthForms(month) {
  const lang = currentLang();
  if (lang === 'ru') {
    const [name, ...rest] = month.split(' '), stem = name.replace(/[ьй]$/, '');
    const say = end => [stem + end, ...rest].join(' ');
    return { month, monthOf: say(stem === name ? 'а' : 'я'), monthIn: say('е') };
  }
  if (lang === 'fr') return { month, monthOf: (/^[ao]/.test(month) ? 'd’' : 'de ') + month, monthIn: month };
  if (lang === 'it') return { month, monthOf: month, monthIn: (/^a/.test(month) ? 'ad ' : 'a ') + month };
  return { month, monthOf: month, monthIn: month };
}

/** Nombres de los meses y fechas de un idioma, para `NR.setLocaleText`. */
export function localeText(locale, from, to) {
  const mk = o => new Intl.DateTimeFormat(locale, Object.assign({ timeZone: 'UTC' }, o));
  const long = mk({ month: 'long' }), short = mk({ month: 'short' });
  const label = mk({ month: 'long', year: 'numeric' }), day = mk({ day: '2-digit', month: '2-digit', year: 'numeric' });
  const at = (y, m, d) => new Date(Date.UTC(y, m - 1, d || 1, 12));
  const cap = s => s.charAt(0).toLocaleUpperCase(locale) + s.slice(1);
  const months = Array.from({ length: 12 }, (_, i) => long.format(at(2000, i + 1)));
  const date = (y, m, d) => day.format(at(y, m, d));
  if (currentLang() === 'gl') return { ...GL, monthLabel: (y, m) => `${cap(GL.months[m - 1])} de ${y}`, date, from, to };
  return {
    months,
    short: Array.from({ length: 12 }, (_, i) => short.format(at(2000, i + 1)).replace(/\.$/, '').toLocaleLowerCase(locale)),
    monthLabel: (y, m) => cap(label.format(at(y, m))),
    date, from, to,
  };
}

/** Crea los formateadores de la sesión. `getCurrency` se evalúa en cada
 *  llamada para que un cambio de divisa no deje el formateador cacheado. */
export function createFormat(getCurrency) {
  let currency = null;
  let code = '';
  return {
    fmt(n) {
      const wanted = (getCurrency() || 'EUR') + '|' + currentLocale();
      if (wanted !== code) {
        const make = more => new Intl.NumberFormat(currentLocale(),
          { style: 'currency', currency: wanted.split('|')[0], useGrouping: 'always', ...more });
        try {
          currency = make();
          // El libro guarda dos decimales. Una divisa que no los usa (el yen) se
          // redondearía, y se vería un importe distinto del apuntado (U-42).
          if (currency.resolvedOptions().maximumFractionDigits < 2) {
            currency = make({ minimumFractionDigits: 2, maximumFractionDigits: 2, trailingZeroDisplay: 'stripIfInteger' });
          }
        } catch { currency = null; }
        code = wanted;
      }
      return currency ? currency.format(n || 0) : (n || 0).toFixed(2);
    },
    fmtNum,
    fmtDate,
    fmtDateTime,
  };
}
