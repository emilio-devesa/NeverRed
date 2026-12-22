// Regresión de accesibilidad de las pestañas principales (U-01).
// Es una comprobación estática del marcado: la navegación con teclado
// (flechas/Home/End) requiere validación manual en el navegador.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { setFieldError } from '../../js/core/util.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const ROOT = path.join(HERE, '../..');
const HTML = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const CSS = fs.readFileSync(path.join(ROOT, 'styles.css'), 'utf8');
// A-04.1: la lógica vive repartida en módulos; la comprobación estática se hace
// sobre el conjunto (app.js + js/**/*.mjs) para no depender de un monolito.
const JS = [
  fs.readFileSync(path.join(ROOT, 'app.js'), 'utf8'),
  ...fs.readdirSync(path.join(ROOT, 'js'), { recursive: true })
    .filter(f => f.endsWith('.mjs'))
    .map(f => fs.readFileSync(path.join(ROOT, 'js', f), 'utf8')),
].join('\n');
const VIEWS = ['inicio', 'diario', 'mayor', 'cuentas', 'informes', 'herramientas'];

test('las pestañas principales declaran el patrón ARIA completo', () => {
  const nav = HTML.match(/<nav class="tabs"[\s\S]*?<\/nav>/);
  assert.ok(nav, 'falta el tablist principal');
  const tabs = [...nav[0].matchAll(/<button[^>]*\brole="tab"[^>]*>/g)].map(m => m[0]);
  assert.equal(tabs.length, VIEWS.length);

  let selected = 0;
  let focusable = 0;
  for (const view of VIEWS) {
    const tag = tabs.find(t => t.includes(`data-view="${view}"`));
    assert.ok(tag, `falta la pestaña ${view}`);
    assert.match(tag, new RegExp(`id="tab-${view}"`));
    assert.match(tag, new RegExp(`aria-controls="view-${view}"`));
    if (/aria-selected="true"/.test(tag)) selected += 1;
    if (/tabindex="0"/.test(tag)) focusable += 1;
    assert.ok(HTML.includes(`id="view-${view}"`), `falta el panel ${view}`);
  }
  // Solo una pestaña activa y una sola parada de tabulación.
  assert.equal(selected, 1);
  assert.equal(focusable, 1);

  for (const view of VIEWS) {
    const panel = new RegExp(
      `<section id="view-${view}"[^>]*\\brole="tabpanel"[^>]*\\baria-labelledby="tab-${view}"`);
    assert.match(HTML, panel, `el panel ${view} no referencia su pestaña`);
  }
});

test('el estado de sincronización se anuncia y la app tiene enlace de salto', () => {
  assert.match(HTML, /id="syncBadge"[\s\S]*?role="status"[\s\S]*?aria-live="polite"/);
  assert.match(HTML, /<a class="skip-link" href="#main">Saltar al contenido<\/a>/);
  assert.match(HTML, /<main id="main" tabindex="-1">/);
});

test('todos los diálogos declaran su título y no se usa prompt() nativo', () => {
  const dialogs = [...HTML.matchAll(/<[^>]*\brole="(?:dialog|alertdialog)"[^>]*>/g)]
    .map(m => m[0]);
  assert.ok(dialogs.length >= 10, 'faltan diálogos por revisar');
  for (const tag of dialogs) {
    assert.match(tag, /aria-labelledby="[^"]+"/, `diálogo sin título: ${tag}`);
  }
  assert.match(HTML, /id="promptModal"[\s\S]*?role="dialog"[\s\S]*?aria-labelledby="promptTitle"/);
  assert.match(HTML, /<input type="password" id="promptInput"/);
  assert.ok(!/\bprompt\(/.test(JS), 'app.js sigue usando prompt() nativo');
});

test('la trampa de foco cubre el acceso y los modales restauran el foco (U-07)', () => {
  // El overlay de acceso no usa .modal-backdrop: debe entrar en la trampa.
  assert.match(JS, /querySelectorAll\('\.modal-backdrop, \.auth-overlay'\)/);
  // El modal visible que está encima es el último del DOM.
  assert.match(JS, /\.filter\(m => !m\.hidden\);\n\s*\}/);
  assert.match(JS, /const open = openDialogs\(\)\.pop\(\)/);
  // Abrir/cerrar por los helpers que guardan y devuelven el foco.
  assert.match(JS, /function openModal\(modal\)/);
  assert.match(JS, /function closeModal\(modal\)/);
  assert.match(JS, /const modalReturnFocus = new WeakMap\(\)/);
  assert.match(JS, /modalReturnFocus\.get\(modal\)/);
  assert.match(JS, /back\.isConnected && back\.offsetParent !== null\) \{/);
  assert.ok(!/authOverlay\.hidden\s*=/.test(JS),
    'el acceso debe abrirse y cerrarse con openModal/closeModal');
  // El fondo queda inerte mientras el acceso bloquea la app.
  assert.match(JS, /function setBackgroundInert\(on\)/);
  assert.match(JS, /setAttribute\('inert'/);
  // Al abrir el acceso se enfoca un campo real.
  assert.match(JS, /function focusAuth\(\)/);
  for (const fn of ['showLoadFailure', 'endSession', 'boot', 'endSessionKeepOverlay']) {
    assert.match(JS, new RegExp(`function ${fn}\\(`), `falta ${fn}`);
  }
});

test('los gráficos tienen nombre accesible y los canvas no se anuncian dos veces', () => {
  // RC-34: role="img" exige nombre propio; los <title> de los puntos no valen
  // porque role="img" hace presentacionales sus descendientes.
  const svgs = [...JS.matchAll(/<svg[^>]*\brole="img"[^>]*>/g)].map(m => m[0]);
  assert.equal(svgs.length, 2, 'faltan los dos gráficos SVG');
  for (const tag of svgs) assert.match(tag, /aria-label="[^"]+"/, `SVG sin nombre: ${tag}`);

  // RC-35: el canvas es decorativo; los datos equivalentes están en la tabla
  // o en el resumen textual que lo acompaña.
  const canvases = [...HTML.matchAll(/<canvas[^>]*>/g)].map(m => m[0]);
  assert.equal(canvases.length, 3, 'faltan los tres canvas');
  for (const tag of canvases) assert.match(tag, /aria-hidden="true"/, `canvas sin ocultar: ${tag}`);
});

test('las tablas tienen nombre accesible y cabeceras con scope', () => {
  const labelled = tag => assert.match(tag, /aria-label="[^"]+"/, `tabla sin nombre: ${tag}`);
  const scoped = tag => assert.match(tag, /scope="(?:col|row)"/, `cabecera sin scope: ${tag}`);

  for (const m of HTML.matchAll(/<table[^>]*>/g)) labelled(m[0]);
  for (const m of HTML.matchAll(/<th(?=[\s>])[^>]*>/g)) scoped(m[0]);
  const dynamic = [...JS.matchAll(/<table[^>]*>/g)].map(m => m[0]);
  assert.ok(dynamic.length >= 8, 'faltan tablas generadas por revisar');
  for (const tag of dynamic) labelled(tag);
  for (const m of JS.matchAll(/<th(?=[\s>])[^>]*>/g)) scoped(m[0]);
});

test('los formularios asocian sus errores y no hay tabindex positivo', () => {
  const ERRORS = ['quickError', 'regError', 'loginError', 'entryError', 'accError',
    'pwError', 'resetError', 'resetError2', 'marketError', 'marketKeyError',
    'loanError', 'yieldError', 'csvError', 'promptError'];
  for (const id of ERRORS) {
    assert.match(HTML + JS, new RegExp(`aria-describedby="[^"]*\\b${id}\\b`),
      `ningún campo describe ${id}`);
    assert.match(HTML, new RegExp(`id="${id}"[^>]*role="alert"`),
      `el error ${id} no se anuncia`);
  }
  // Toda referencia aria-describedby debe apuntar a un id existente.
  for (const m of HTML.matchAll(/aria-describedby="([^"]+)"/g)) {
    for (const id of m[1].split(/\s+/)) {
      assert.match(HTML, new RegExp(`id="${id}"`), `falta el destino ${id}`);
    }
  }
  assert.ok(!/tabindex="[1-9]/.test(HTML + JS), 'hay un tabindex positivo');
});

test('los encabezados de cada vista no saltan de nivel', () => {
  for (const view of VIEWS) {
    const section = HTML.match(new RegExp(`<section id="view-${view}"[\\s\\S]*?</section>`));
    assert.ok(section, `falta la vista ${view}`);
    const levels = [...section[0].matchAll(/<h([1-6])\b/g)].map(m => Number(m[1]));
    assert.ok(levels.length, `la vista ${view} no tiene encabezados`);
    assert.equal(levels[0], 2, `la vista ${view} debe empezar en h2`);
    for (let i = 1; i < levels.length; i += 1) {
      assert.ok(levels[i] <= levels[i - 1] + 1,
        `la vista ${view} salta de h${levels[i - 1]} a h${levels[i]}`);
    }
  }
});

test('el movimiento reducido desactiva animaciones (RC-37)', () => {
  assert.match(CSS, /@media\s*\(prefers-reduced-motion:\s*reduce\)/);
  assert.match(CSS, /animation-duration:\s*\.01ms\s*!important/);
  assert.match(CSS, /transition-duration:\s*\.01ms\s*!important/);
});

test('setFieldError sincroniza el texto y aria-invalid', () => {
  const attrs = new Map();
  const fields = [{
    setAttribute(name, value) { attrs.set(name, value); },
    removeAttribute(name) { attrs.delete(name); },
  }];
  const previous = globalThis.document;
  globalThis.document = {
    querySelectorAll(selector) {
      assert.equal(selector, '[aria-describedby~="err"]');
      return fields;
    },
  };
  try {
    const err = { id: 'err', textContent: '' };
    setFieldError(err, 'Fallo');
    assert.equal(err.textContent, 'Fallo');
    assert.equal(attrs.get('aria-invalid'), 'true');
    setFieldError(err, '');
    assert.equal(err.textContent, '');
    assert.ok(!attrs.has('aria-invalid'));
  } finally {
    globalThis.document = previous;
  }
});
