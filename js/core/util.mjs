/* NeverRed — utilidades sin estado compartidas por los módulos del frontal. */

/** UUID estándar cuando el contexto es seguro (https, localhost); respaldo
 *  con el generador anterior si `crypto.randomUUID` no está disponible. */
export function uid() {
  return (globalThis.crypto && crypto.randomUUID)
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
}

/** Los primeros `n` caracteres, sin dejar medio emoji al final: suelto no es
 *  texto válido y el servidor tendría que cambiarlo por «�» (D-130). */
export const clip = (text, n) => text.slice(0, n).replace(/[\uD800-\uDBFF]$/, '');

/** Orden de los selectores de cuentas: por código como texto, que es el orden
 *  del plan contable (570, 5700, 572, 6…); a igual código, por nombre. */
export function byCode(a, b) {
  const x = String(a.code ?? ''), y = String(b.code ?? '');
  if (x !== y) return x < y ? -1 : 1;
  return String(a.name ?? '').localeCompare(String(b.name ?? ''), 'es');
}

/** Orden por el número del código, de menor a mayor; los que no son un número, detrás (U-77). */
export function byNumber(a, b) {
  const [x, y] = [a, b].map(acc => { const n = parseFloat(acc.code); return Number.isNaN(n) ? Infinity : n; });
  return x === y ? byCode(a, b) : (x < y ? -1 : 1);
}

/** Fecha local, no UTC: entre las 00:00 y las 02:00 (España) toISOString()
 *  devolvía el día anterior y podía crear asientos en el mes equivocado. */
export function todayISO() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** true si el texto es un día real del calendario (`AAAA-MM-DD`). `new Date`
 *  no sirve para comprobarlo: convierte el 30 de febrero en marzo. */
export function isCalendarDate(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof text === 'string' ? text : '');
  if (!m) return false;
  const [year, month, day] = m.slice(1).map(Number);
  const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return year >= 1 && month >= 1 && month <= 12 && day >= 1 && day <= days[month - 1];
}

/** Escala «redonda» para un eje: marcas en 1, 2, 2,5 o 5 × 10ⁿ que cubren
 *  [min, max]. Antes se dividía el rango en tercios exactos y las marcas salían
 *  como 12.750,93 o 4250,31. `decimals` es lo que necesita la etiqueta. */
export function niceTicks(min, max, count = 4) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) { min = 0; max = 1; }
  if (min > max) [min, max] = [max, min];
  if (min === max) {
    const pad = Math.abs(min) / 10 || 1;
    min -= pad; max += pad;
  }
  const raw = (max - min) / Math.max(1, count);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const norm = raw / mag;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
  const fix = v => Number(v.toPrecision(12));
  const lo = fix(Math.floor(min / step) * step);
  const hi = fix(Math.ceil(max / step) * step);
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(fix(v));
  const decimals = Math.min(2, Math.max(0, -Math.floor(Math.log10(step) + 1e-9) + (step / mag === 2.5 ? 1 : 0)));
  return { lo, hi, step, ticks, decimals };
}

/** Índices de `dates` (AAAA-MM-DD) donde empieza un mes, sin etiquetas que se
 *  pisen: si el primer mes apenas asoma, se omite su rótulo. */
export function monthStarts(dates, minGap = 12) {
  const out = [];
  let last = '';
  dates.forEach((d, i) => {
    const m = String(d).slice(0, 7);
    if (m !== last) { last = m; out.push(i); }
  });
  if (out.length > 1 && out[1] - out[0] < minGap) out.shift();
  return out;
}

/** Escapa texto para insertarlo en HTML generado por plantillas. */
export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/** Muestra u oculta el error de un formulario y sincroniza `aria-invalid` en
 *  los campos que lo describen (`aria-describedby`), o solo en `only` si se sabe cuál falla.
 *  Los avisos que no son errores (p. ej. «correo enviado») deben seguir usando `textContent`. */
export function setFieldError(errEl, message, only) {
  if (!errEl) return;
  errEl.textContent = message || '';
  if (!errEl.id) return;
  const fields = document.querySelectorAll(`[aria-describedby~="${errEl.id}"]`);
  for (const field of fields) {
    if (message && (!only || field === only)) field.setAttribute('aria-invalid', 'true');
    else field.removeAttribute('aria-invalid');
  }
}

/** Casillas «Mostrar contraseña» (U-37). Al enviar se vuelve a ocultar: escrita en
 *  un campo de texto, algunos navegadores la recordarían para autocompletar. */
export function bindShowPassword() {
  for (const box of document.querySelectorAll('[data-show-password]')) {
    box.addEventListener('change', () => {
      document.getElementById(box.dataset.showPassword).type = box.checked ? 'text' : 'password';
    });
    if (box.form) box.form.addEventListener('submit', hidePasswords);
  }
}
export function hidePasswords() {
  for (const box of document.querySelectorAll('[data-show-password]')) {
    box.checked = false;
    document.getElementById(box.dataset.showPassword).type = 'password';
  }
}

/** Cerrojo para lo que espera al servidor: hasta que `work` acaba, otro Intro u otro clic no
 *  lo repiten (U-48, U-86). El botón lo dice, y sigue activo para no perder el foco. */
export function createOnce() {
  let busy = false;
  return async (button, work, form = button) => {
    if (busy) return;
    busy = true;
    button.setAttribute('aria-disabled', 'true');
    form.setAttribute('aria-busy', 'true');
    try { await work(); } finally {
      busy = false;
      button.removeAttribute('aria-disabled');
      form.removeAttribute('aria-busy');
    }
  };
}

/** Aplica por CSSOM el ancho (data-w) y la posición (data-l) de las barras
 *  dinámicas, en %, y la opacidad (data-o): la CSP (style-src 'self')
 *  prohíbe los atributos style inline. */
export function applyDynamicStyles(root) {
  if (!root) return;
  root.querySelectorAll('[data-w]').forEach(el => {
    el.style.width = el.dataset.w + '%';
    el.removeAttribute('data-w');
  });
  root.querySelectorAll('[data-l]').forEach(el => {
    el.style.left = el.dataset.l + '%';
    el.removeAttribute('data-l');
  });
  root.querySelectorAll('[data-o]').forEach(el => {
    el.style.opacity = el.dataset.o;
    el.removeAttribute('data-o');
  });
}

const ROWS = '.entry, .acc-row, .ticker-card, .sim-row, :scope > tr';

/** Cambia el contenido de una lista sin que el teclado pierda el sitio (U-36).
 *  El foco vuelve al mismo control (mismo id o mismos `data-*`). Si ya no está,
 *  va a la fila que ocupa su lugar y no a su botón: con Intro mantenido,
 *  «Quitar» borraría una tras otra. `gone`: se ha quitado la fila del control y
 *  las siguientes han heredado su número. */
export function paintList(box, html, gone) {
  const active = document.activeElement;
  if (!active || active === box || !box.contains(active)) { box.innerHTML = html; return; }
  const rows = () => [...box.querySelectorAll(ROWS)];
  const key = el => el.id || JSON.stringify(el.dataset);
  const before = rows(), was = key(active);
  const own = before.findIndex(r => r.contains(active));
  const at = own < 0 ? before.length : own; // fuera de las filas, va detrás: «Mostrar más»
  box.innerHTML = html;
  const now = rows();
  const same = gone || was === '{}' ? null
    : [...box.querySelectorAll('a, button, input, select, summary')].find(el => key(el) === was);
  const to = (own < 0 && now[at]) || same || now[Math.min(at, now.length - 1)] || box;
  if (to !== same) to.tabIndex = -1;
  to.focus();
}

/** Cambia el contenido de una caja con tablas desplegables sin rehacer las que siguen ahí: se quedan
 *  abiertas, con el foco, y un clic a medio dar en ellas no se pierde (U-76). Lo demás es siempre nuevo. */
export function paintBox(box, html) {
  const next = document.createElement('template');
  next.innerHTML = html;
  const tags = el => [...el.children].map(c => c.tagName).join();
  const merge = (old, now, swap) => {
    if (tags(old) !== tags(now)) { old.replaceChildren(...now.childNodes); return; }
    const was = [...old.children];
    [...now.children].forEach((el, i) => swap(was[i], el));
  };
  merge(box, next.content, (was, el) => {
    if (el.tagName !== 'DETAILS') was.replaceWith(el);
    else merge(was, el, (a, b) => { if (a.outerHTML !== b.outerHTML) a.replaceWith(b); });
  });
}

/** Da a la hoja de estilo, en la variable `name`, el alto de algo que flota sobre la página, para que
 *  nada quede debajo (U-67, U-68). Cambia con el idioma, el ancho, la fuente y el tamaño de la letra. */
export function publishHeight(el, name) {
  if (!window.ResizeObserver) return;
  new window.ResizeObserver(() => document.documentElement.style.setProperty(name, `${el.offsetHeight}px`)).observe(el);
}

/** Ancho lógico de un gráfico: el del hueco que lo contiene, entre `min` y
 *  `max`. Así la letra no encoge en el móvil (un gráfico de 640 unidades en
 *  340 px dejaba los rótulos en 5 px). Sin medida (vista oculta), `max`. */
export function chartWidth(el, max = 640, min = 300) {
  const w = Math.round((el && el.clientWidth) || 0);
  return w ? Math.max(min, Math.min(max, w)) : max;
}

/** Valor actual de una variable de color de `styles.css`: un lienzo no
 *  entiende `var()` y un color fijo no se lee en los dos temas (U-17). Con el
 *  contraste alto de Windows, el de las letras de la página (U-74). */
export function themeColor(name) {
  if (globalThis.matchMedia?.('(forced-colors: active)').matches) return getComputedStyle(document.body).color;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/** Prepara un lienzo de W×H unidades, nítido en pantallas de alta densidad. */
export function prepareCanvas(cv, W, H) {
  const scale = Math.max(2, globalThis.devicePixelRatio || 1);
  cv.width = W * scale; cv.height = H * scale;
  const g = cv.getContext('2d');
  g.setTransform(scale, 0, 0, scale, 0, 0);
  g.clearRect(0, 0, W, H);
  return g;
}

/** Lo que mide el más ancho de estos textos en negrita, en «em». Medido en la página, que cuenta
 *  la letra de cada sistema y el tamaño de texto elegido en el navegador, y a 16 px (`.probe`): la
 *  letra de Apple se junta al crecer y a 100 px se quedaba corto. */
export function boldWidth(texts) {
  const probe = document.createElement('strong');
  probe.className = 'probe';
  document.body.append(probe);
  const widths = texts.map(s => { probe.textContent = s; return probe.getBoundingClientRect().width; });
  probe.remove();
  return Math.max(...widths) / 16;
}

/** Lista de usuarios recordados (tolerante a datos corruptos). */
export function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch { return fallback; }
}
