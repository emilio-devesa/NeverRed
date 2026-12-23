/* NeverRed — formateadores de importes y fechas (A-04.1).
 * `fmt()` depende de la divisa del usuario, así que se construye con un lector
 * explícito de la divisa en lugar de leer el estado global. */
import { NR } from './nr.mjs';

export { esc } from './util.mjs';

export function round2(n) { return NR.round2(n); }

import { currentLocale } from '../i18n/i18n.mjs';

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

/** Porcentaje con un decimal como mucho: «41,5 %» (en inglés, «41.5%»). */
export function fmtPct(n) {
  if (currentLocale() === 'es-ES') {
    return cached('pct-es', l => new Intl.NumberFormat(l, { maximumFractionDigits: 1, useGrouping: 'always' })).format(n || 0) + ' %';
  }
  return cached('pct', l => new Intl.NumberFormat(l, { style: 'percent', maximumFractionDigits: 1, useGrouping: 'always' }))
    .format((n || 0) / 100);
}

const fmtDate = ts => cached('date', l => new Intl.DateTimeFormat(l)).format(ts);
const fmtDateTime = ts => cached('datetime', l => new Intl.DateTimeFormat(l, {
  day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
})).format(ts);

/** Nombres de los meses y fechas de un idioma, para `NR.setLocaleText`. */
export function localeText(locale, from, to) {
  const mk = o => new Intl.DateTimeFormat(locale, Object.assign({ timeZone: 'UTC' }, o));
  const long = mk({ month: 'long' }), short = mk({ month: 'short' });
  const label = mk({ month: 'long', year: 'numeric' }), day = mk({ day: '2-digit', month: '2-digit', year: 'numeric' });
  const at = (y, m, d) => new Date(Date.UTC(y, m - 1, d || 1, 12));
  const cap = s => s.charAt(0).toLocaleUpperCase(locale) + s.slice(1);
  const months = Array.from({ length: 12 }, (_, i) => long.format(at(2000, i + 1)));
  return {
    months,
    short: Array.from({ length: 12 }, (_, i) => short.format(at(2000, i + 1)).replace(/\.$/, '').toLocaleLowerCase(locale)),
    monthLabel: (y, m) => cap(label.format(at(y, m))),
    date: (y, m, d) => day.format(at(y, m, d)),
    from, to,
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
        try { currency = new Intl.NumberFormat(currentLocale(), { style: 'currency', currency: wanted.split('|')[0], useGrouping: 'always' }); }
        catch { currency = null; }
        code = wanted;
      }
      return currency ? currency.format(n || 0) : (n || 0).toFixed(2);
    },
    fmtNum,
    fmtDate,
    fmtDateTime,
  };
}
