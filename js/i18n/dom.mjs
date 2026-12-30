/* NeverRed — traducción del HTML estático (2.15.0).
 *
 * index.html sigue escrito en español y sin marcas: al arrancar se recorre una
 * vez y se recuerda el texto original de cada nodo. Lo que pintan las vistas
 * se traduce al pintarse, con `t()`; este recorrido no toca nada creado
 * después, así que nunca traduce datos del usuario (una cuenta «Salud» sigue
 * llamándose así).
 *
 * Un párrafo con enlaces o negritas se traduce entero, para que cada idioma
 * pueda ordenar la frase: sus hijos se escriben como `<0>texto</0>`, y los que
 * tienen identificador, hijos propios o `translate="no"` como `<0/>`, que se
 * conservan tal cual (con sus atributos y sus manejadores). `extractKeys()` usa
 * las mismas reglas para generar el catálogo.
 *
 * Una palabra con dos sentidos lleva `data-i18n-key` con una clave propia: el
 * grupo «Cuenta» del menú es la cuenta de usuario, no una cuenta contable. Sin
 * traducción (en español) se deja el texto original.
 */

const SKIP = new Set(['SCRIPT', 'STYLE', 'SVG', 'svg', 'CODE', 'KBD', 'TEMPLATE', 'NOSCRIPT']);
const INLINE = new Set(['A', 'STRONG', 'EM', 'B', 'I', 'SPAN', 'SMALL', 'ABBR', 'BR', 'CODE', 'KBD', 'MARK', 'U', 'S', 'SUB', 'SUP']);
const OPAQUE = new Set(['BR', 'CODE', 'KBD']);
export const ATTRS = ['placeholder', 'aria-label', 'title', 'alt', 'aria-roledescription', 'data-label'];

export const norm = s => String(s).replace(/\s+/g, ' ').trim();
const hasWords = s => /\p{L}/u.test(s);

function skipped(el) {
  return SKIP.has(el.nodeName) || el.getAttribute('translate') === 'no' || el.hasAttribute('data-i18n-skip');
}

function isOpaque(child) {
  return OPAQUE.has(child.nodeName) || child.id || child.children.length > 0 || child.getAttribute('translate') === 'no';
}

/** Un elemento se traduce entero si mezcla texto con hijos en línea. */
function isUnit(el) {
  let text = false, elems = false;
  for (const n of el.childNodes) {
    if (n.nodeType === 3) { if (hasWords(n.data)) text = true; }
    else if (n.nodeType === 1) {
      if (!INLINE.has(n.nodeName)) return false;
      elems = true;
    }
  }
  return text && elems;
}

/** Clave de un elemento unidad: `Lee las <0>condiciones</0>.` */
export function unitKey(el) {
  let i = 0, out = '';
  for (const n of el.childNodes) {
    if (n.nodeType === 3) out += n.data;
    else if (n.nodeType === 1) {
      out += isOpaque(n) ? `<${i}/>` : `<${i}>${norm(n.textContent)}</${i}>`;
      i++;
    }
  }
  return norm(out);
}

/** Recorre el árbol y llama a `visit(kind, node, key, extra)` para cada texto. */
function walk(root, visit) {
  const stack = [root];
  const attributes = el => {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (v && hasWords(v)) visit('attr', el, norm(v), a);
    }
  };
  while (stack.length) {
    const el = stack.pop();
    if (el.nodeType !== 1 || skipped(el)) continue;
    attributes(el);
    if (el.nodeName === 'META' && el.getAttribute('name') === 'description') visit('attr', el, norm(el.getAttribute('content')), 'content');
    if (isUnit(el)) {
      visit('unit', el, unitKey(el));
      // De sus hijos faltan los atributos y, en los opacos, el texto que tengan dentro de otros.
      for (const c of el.children) {
        if (isOpaque(c) && c.children.length) stack.push(c);
        else if (!skipped(c)) attributes(c);
      }
      continue;
    }
    const own = el.getAttribute('data-i18n-key');
    for (const n of el.childNodes) {
      if (n.nodeType === 3) { if (hasWords(n.data)) visit('text', n, own || norm(n.data), own ? norm(n.data) : null); }
      else if (n.nodeType === 1) stack.push(n);
    }
  }
}

/** Nombre del botón del tema, que dice a cuál se cambia. `lib/theme.js` lo escribe en
 *  español al cargar la página y en cada cambio: aquí se traduce justo después (U-33).
 *  Devuelve la función que lo repite al cambiar de idioma. */
export function createThemeLabel(doc, t) {
  const label = () => {
    const dark = doc.documentElement.getAttribute('data-theme') === 'dark';
    const text = dark ? t('Cambiar a tema claro') : t('Cambiar a tema oscuro');
    for (const el of doc.querySelectorAll('[data-theme-toggle]')) {
      el.setAttribute('aria-label', text);
      el.title = text;
    }
  };
  for (const type of ['DOMContentLoaded', 'neverred-theme']) doc.addEventListener(type, label);
  return label;
}

/** Todas las claves del árbol, para el catálogo y las pruebas. */
export function extractKeys(root) {
  const keys = new Set();
  walk(root, (kind, node, key) => { if (key) keys.add(key); });
  return [...keys];
}

/** Reparte una traducción `a <0>b</0> c <1/>` entre los hijos originales. */
export function rebuildUnit(el, kids, translated, doc) {
  const re = /<(\d+)>([\s\S]*?)<\/\1>|<(\d+)\/>/g;
  const nodes = [];
  let last = 0, m;
  while ((m = re.exec(translated))) {
    if (m.index > last) nodes.push(doc.createTextNode(translated.slice(last, m.index)));
    const idx = Number(m[1] !== undefined ? m[1] : m[3]);
    const kid = kids[idx];
    if (kid) {
      if (m[1] !== undefined && !isOpaque(kid)) kid.textContent = m[2];
      nodes.push(kid);
    }
    last = re.lastIndex;
  }
  if (last < translated.length) nodes.push(doc.createTextNode(translated.slice(last)));
  // Un hijo que la traducción olvidó se conserva al final: nunca se pierde un control.
  for (const kid of kids) if (!nodes.includes(kid)) nodes.push(kid);
  while (el.firstChild) el.removeChild(el.firstChild);
  for (const n of nodes) el.appendChild(n);
}

/** Crea el traductor del documento. La primera llamada a `apply` memoriza los originales. */
export function createDomTranslator(doc, t) {
  let memo = null;

  function scan() {
    memo = [];
    walk(doc.documentElement, (kind, node, key, attr) => {
      if (kind === 'text') {
        const m = /^(\s*)[\s\S]*?(\s*)$/.exec(node.data);
        memo.push({ kind, node, key, orig: attr, pre: m[1], post: m[2], last: node.data });
      } else if (kind === 'attr') {
        memo.push({ kind, node, key, attr, last: node.getAttribute(attr) });
      } else {
        memo.push({ kind, node, key, kids: [...node.children], last: key });
      }
    });
  }

  function apply() {
    if (!memo) scan();
    for (const it of memo) {
      if (it.kind === 'text') {
        // Si una vista cambió este texto, ya no es el original: no se pisa.
        if (it.node.data !== it.last) continue;
        const v = t(it.key);
        it.node.data = it.pre + (it.orig && v === it.key ? it.orig : v) + it.post;
        it.last = it.node.data;
      } else if (it.kind === 'attr') {
        if (it.node.getAttribute(it.attr) !== it.last) continue;
        it.node.setAttribute(it.attr, t(it.key));
        it.last = it.node.getAttribute(it.attr);
      } else {
        // El dato que una vista pone en un hijo opaco (el nombre en «Hola, <0/>») no cambia la frase (U-83).
        if (unitKey(it.node) !== it.last) continue;
        rebuildUnit(it.node, it.kids, t(it.key), doc);
        it.last = unitKey(it.node);
      }
    }
  }

  return { apply };
}
