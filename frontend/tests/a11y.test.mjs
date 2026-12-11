// Regresión de accesibilidad de las pestañas principales (U-01).
// Es una comprobación estática del marcado: la navegación con teclado
// (flechas/Home/End) requiere validación manual en el navegador.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const ROOT = path.join(HERE, '../..');
const HTML = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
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
  assert.match(JS, /\.filter\(m => !m\.hidden\)\.pop\(\)/);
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
