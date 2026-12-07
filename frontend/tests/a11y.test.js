// Regresión de accesibilidad de las pestañas principales (U-01).
// Es una comprobación estática del marcado: la navegación con teclado
// (flechas/Home/End) requiere validación manual en el navegador.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const HTML = fs.readFileSync(path.join(__dirname, '../../index.html'), 'utf8');
const JS = fs.readFileSync(path.join(__dirname, '../../app.js'), 'utf8');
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
