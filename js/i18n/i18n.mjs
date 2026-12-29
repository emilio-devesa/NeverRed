/* NeverRed — idiomas de la interfaz (2.15.0).
 *
 * La clave de cada texto es el propio texto en español, como en gettext: el
 * español no necesita tabla, un texto sin traducir se ve en español y los
 * mensajes en español que devuelve el servidor se traducen con la misma tabla,
 * sin cambiar la API.
 *
 * Las tablas son JSON estáticos de este mismo origen (`js/i18n/<idioma>.json`),
 * que el service worker guarda para el modo sin conexión. Una tabla que no
 * carga deja la interfaz en español: nunca la rompe.
 *
 * Marcadores: `{nombre}` se sustituye por el parámetro del mismo nombre.
 * Plurales: la traducción puede ser un objeto con las categorías de
 * `Intl.PluralRules` (`one`, `few`, `many`, `other`…); `tn()` elige la suya.
 */

/** Idiomas disponibles, con su nombre en ese idioma. El orden es el del selector. */
export const LANGS = {
  es: 'Español', gl: 'Galego', en: 'English', pt: 'Português', de: 'Deutsch',
  fr: 'Français', it: 'Italiano', ja: '日本語', zh: '中文（简体）', ru: 'Русский',
};
/** Región de cada idioma para `Intl` (números, fechas y meses). Los navegadores basados en Chrome no
 *  traen el gallego y pondrían su propio idioma: con la lista, el formato es entonces el de España (D-142). */
export const LOCALES = {
  es: 'es-ES', gl: ['gl-ES', 'es-ES'], en: 'en-GB', pt: 'pt-PT', de: 'de-DE',
  fr: 'fr-FR', it: 'it-IT', ja: 'ja-JP', zh: 'zh-CN', ru: 'ru-RU',
};

/** Los meses y las iniciales de los días, de lunes a domingo, en gallego: por lo mismo, no se piden a `Intl`. */
export const GL = {
  months: 'xaneiro febreiro marzo abril maio xuño xullo agosto setembro outubro novembro decembro'.split(' '),
  short: 'xan feb mar abr maio xuño xul ago set out nov dec'.split(' '),
  days: 'LMMXVSD',
};
export const DEFAULT_LANG = 'es';
/** Elección guardada en este navegador (antes de iniciar sesión y sin red). */
export const LANG_KEY = 'neverred_lang';

let lang = DEFAULT_LANG;
let table = null;
let plural = null;

export function isLang(code) { return typeof code === 'string' && Object.hasOwn(LANGS, code); }

/** Idioma del navegador que tenemos, o el español. 'pt-BR' -> 'pt', 'zh-Hans-CN' -> 'zh'. */
export function detectLang(prefs) {
  for (const p of prefs || []) {
    const base = String(p || '').toLowerCase().split(/[-_]/)[0];
    if (isLang(base)) return base;
  }
  return DEFAULT_LANG;
}

export function currentLang() { return lang; }
export function currentLocale() { return LOCALES[lang] || LOCALES.es; }

function fill(text, params) {
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (m, k) => (Object.hasOwn(params, k) ? String(params[k]) : m));
}

/** Traduce un texto español. Sin tabla o sin entrada, devuelve el español. */
export function t(es, params) {
  if (typeof es !== 'string') return es; // p. ej. `t(data.error) || t('…')`
  let out = es;
  if (table && Object.hasOwn(table, es)) {
    const v = table[es];
    out = typeof v === 'string' ? v : (v && typeof v.other === 'string' ? v.other : es);
  }
  return fill(out, params);
}

/** Como `t`, para una palabra que en otro sitio tiene otra traducción (gettext pgettext): su clave en
 *  las tablas es «texto (contexto)». */
export function tp(es, context) {
  const key = `${es} (${context})`, out = t(key);
  return out === key ? es : out;
}

/** Texto que manda el servidor en `data[field]`. Si lleva datos dentro no está en
 *  ninguna tabla: vienen aparte la plantilla y sus valores, en `i18n` (U-33). */
export function serverText(data, field = 'error') {
  const tpl = data.i18n;
  return tpl && tpl.text ? t(tpl.text, tpl.params) : t(data[field]);
}

/** Marca un texto para el catálogo sin traducirlo aún (gettext N_): se
 *  traduce al usarse, con `t(valor)`. Para tablas de módulo que se crean antes
 *  de cargar el idioma. */
export const N_ = s => s;

/** Plural: `one` y `other` son las dos formas en español; `{n}` es el número. */
export function tn(n, one, other, params) {
  const p = Object.assign({ n }, params);
  const v = table && Object.hasOwn(table, other) ? table[other] : null;
  if (v && typeof v === 'object') {
    const cat = plural ? plural.select(n) : 'other';
    return fill(typeof v[cat] === 'string' ? v[cat] : v.other, p);
  }
  if (typeof v === 'string') {
    // Traducción sin categorías: la forma singular, si existe, va aparte.
    if (n === 1 && table && typeof table[one] === 'string') return fill(table[one], p);
    return fill(v, p);
  }
  return fill(n === 1 ? one : other, p);
}

/** Instala una tabla ya cargada (las pruebas la pasan sin red). */
export function useTable(code, data) {
  lang = isLang(code) ? code : DEFAULT_LANG;
  table = lang === DEFAULT_LANG ? null : (data && typeof data === 'object' ? data : null);
  try { plural = new Intl.PluralRules(currentLocale()); } catch { plural = null; }
  return lang;
}

/** Carga la tabla del idioma. Si falla, se queda en español y lo devuelve. */
export async function loadLang(code, fetcher = globalThis.fetch) {
  if (!isLang(code) || code === DEFAULT_LANG) return useTable(DEFAULT_LANG, null);
  try {
    const res = await fetcher(`js/i18n/${code}.json`);
    if (!res.ok) throw new Error(String(res.status));
    return useTable(code, await res.json());
  } catch {
    return useTable(DEFAULT_LANG, null);
  }
}
