/* NeverRed — acceso a la lógica contable pura (lib/contabilidad.js).
 * El archivo clásico define `self.NR`; los módulos lo leen de aquí una sola vez.
 * No se importa `lib/contabilidad.js` como módulo: sigue siendo UMD y se prueba
 * en Node con `require`. */
export const NR = globalThis.NR;
