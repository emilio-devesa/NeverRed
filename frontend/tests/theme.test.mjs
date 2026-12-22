// Tema claro u oscuro (lib/theme.js): sigue al sistema y el botón lo cambia.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const SRC = fs.readFileSync(new URL('../../lib/theme.js', import.meta.url), 'utf8');

function run({ light = false, stored = null, storageFails = false } = {}) {
  const attrs = {};
  const docHandlers = {};
  const winHandlers = {};
  const events = [];
  const meta = { content: '#0e1116', setAttribute(k, v) { this[k] = v; } };
  const button = { attributes: {}, title: '', setAttribute(k, v) { this.attributes[k] = v; } };
  button.closest = sel => (sel === '[data-theme-toggle]' ? button : null);
  const mediaHandlers = [];
  const media = { matches: light, addEventListener: (t, fn) => mediaHandlers.push(fn) };
  const data = new Map(stored ? [['neverred_theme', stored]] : []);
  const failing = () => { throw new Error('sin almacenamiento'); };
  const localStorage = storageFails
    ? { getItem: failing, setItem: failing, removeItem: failing }
    : { getItem: k => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, v), removeItem: k => data.delete(k) };
  const document = {
    documentElement: { setAttribute: (k, v) => { attrs[k] = v; } },
    querySelector: sel => (sel === 'meta[name="theme-color"]' ? meta : null),
    querySelectorAll: sel => (sel === '[data-theme-toggle]' ? [button] : []),
    addEventListener: (t, fn) => { docHandlers[t] = fn; },
    dispatchEvent: e => events.push(e.detail),
  };
  const window = { matchMedia: () => media, addEventListener: (t, fn) => { winHandlers[t] = fn; } };
  class CustomEvent { constructor(type, init) { this.type = type; this.detail = init.detail; } }
  vm.runInNewContext(SRC, { window, document, localStorage, CustomEvent });
  return {
    attrs, meta, button, events, data,
    click: (target = button) => docHandlers.click({ target }),
    systemChange: value => { media.matches = value; mediaHandlers.forEach(fn => fn()); },
    otherTab: () => winHandlers.storage({ key: 'neverred_theme' }),
  };
}

test('sin elección sigue al sistema', () => {
  assert.equal(run().attrs['data-theme'], 'dark');
  const light = run({ light: true });
  assert.equal(light.attrs['data-theme'], 'light');
  assert.equal(light.meta.content, '#ffffff');
  assert.equal(light.button.attributes['aria-label'], 'Cambiar a tema oscuro');
});

test('el botón cambia al otro tema, lo recuerda y avisa', () => {
  const t = run();
  assert.equal(t.button.attributes['aria-label'], 'Cambiar a tema claro');
  t.click();
  assert.equal(t.attrs['data-theme'], 'light');
  assert.equal(t.data.get('neverred_theme'), 'light');
  assert.equal(t.button.title, 'Cambiar a tema oscuro');
  assert.equal(t.events.at(-1), 'light');
  // Volver al del sistema olvida la elección.
  t.click();
  assert.equal(t.attrs['data-theme'], 'dark');
  assert.equal(t.data.has('neverred_theme'), false);
});

test('los clics fuera del botón no cambian nada', () => {
  const t = run();
  t.click({ closest: () => null });
  t.click({});
  assert.equal(t.attrs['data-theme'], 'dark');
});

test('la elección guardada manda sobre el sistema', () => {
  const t = run({ light: true, stored: 'dark' });
  assert.equal(t.attrs['data-theme'], 'dark');
  t.systemChange(false);
  assert.equal(t.attrs['data-theme'], 'dark');
  const free = run();
  free.systemChange(true);
  assert.equal(free.attrs['data-theme'], 'light');
  assert.equal(free.events.at(-1), 'light', 'los gráficos se repintan');
});

test('un valor guardado desconocido se ignora', () => {
  assert.equal(run({ light: true, stored: 'sepia' }).attrs['data-theme'], 'light');
});

test('otra pestaña cambia el tema', () => {
  const t = run();
  t.data.set('neverred_theme', 'light');
  t.otherTab();
  assert.equal(t.attrs['data-theme'], 'light');
});

test('sin almacenamiento, el cambio dura mientras la página está abierta', () => {
  const t = run({ storageFails: true });
  assert.equal(t.attrs['data-theme'], 'dark');
  t.click();
  assert.equal(t.attrs['data-theme'], 'light');
});
