/* NeverRed — utilidades sin estado compartidas por los módulos del frontal. */

/** UUID estándar cuando el contexto es seguro (https, localhost); respaldo
 *  con el generador anterior si `crypto.randomUUID` no está disponible. */
export function uid() {
  return (globalThis.crypto && crypto.randomUUID)
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
}

/** Fecha local, no UTC: entre las 00:00 y las 02:00 (España) toISOString()
 *  devolvía el día anterior y podía crear asientos en el mes equivocado. */
export function todayISO() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Escapa texto para insertarlo en HTML generado por plantillas. */
export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/** Muestra u oculta el error de un formulario y sincroniza `aria-invalid` en
 *  los campos que lo describen (`aria-describedby`). Los avisos que no son
 *  errores (p. ej. «correo enviado») deben seguir usando `textContent`. */
export function setFieldError(errEl, message) {
  if (!errEl) return;
  errEl.textContent = message || '';
  if (!errEl.id) return;
  const fields = document.querySelectorAll(`[aria-describedby~="${errEl.id}"]`);
  for (const field of fields) {
    if (message) field.setAttribute('aria-invalid', 'true');
    else field.removeAttribute('aria-invalid');
  }
}

/** Aplica por CSSOM el ancho de las barras dinámicas de presupuesto: la CSP
 *  (style-src 'self') prohíbe los atributos style inline. */
export function applyDynamicStyles(root) {
  if (!root) return;
  root.querySelectorAll('[data-w]').forEach(el => {
    el.style.width = el.dataset.w + '%';
    el.removeAttribute('data-w');
  });
}

/** Lista de usuarios recordados (tolerante a datos corruptos). */
export function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch { return fallback; }
}
