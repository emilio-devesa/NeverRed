/* NeverRed — formateadores de importes y fechas (A-04.1).
 * `fmt()` depende de la divisa del usuario, así que se construye con un lector
 * explícito de la divisa en lugar de leer el estado global. */
import { NR } from './nr.mjs';

export { esc } from './util.mjs';

export function round2(n) { return NR.round2(n); }

export const dateFormat = new Intl.DateTimeFormat('es-ES');
export const dateTimeFormat = new Intl.DateTimeFormat('es-ES', {
  day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
});

const numFormat = new Intl.NumberFormat('es-ES', {
  minimumFractionDigits: 2, maximumFractionDigits: 2,
});
export function fmtNum(n) { return numFormat.format(n || 0); }

/** Crea los formateadores de la sesión. `getCurrency` se evalúa en cada
 *  llamada para que un cambio de divisa no deje el formateador cacheado. */
export function createFormat(getCurrency) {
  let currency = null;
  let code = '';
  return {
    fmt(n) {
      const wanted = getCurrency() || 'EUR';
      if (wanted !== code) {
        try { currency = new Intl.NumberFormat('es-ES', { style: 'currency', currency: wanted }); }
        catch { currency = null; }
        code = wanted;
      }
      return currency ? currency.format(n || 0) : (n || 0).toFixed(2);
    },
    fmtNum,
    fmtDate: ts => dateFormat.format(ts),
    fmtDateTime: ts => dateTimeFormat.format(ts),
  };
}
