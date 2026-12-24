// Telemetría en la interfaz: el consentimiento que se muestra es el que
// confirma el servidor y la cola no se atasca. Sin navegador.
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const elements = new Map();
globalThis.document = {
  addEventListener() {},
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, { checked: false, textContent: '', handlers: {}, focus() {}, addEventListener(t, f) { this.handlers[t] = f; } });
    return elements.get(id);
  },
};
const realInterval = globalThis.setInterval;
globalThis.setInterval = () => 0; // sin temporizador: las pruebas llaman a flush()
const { createTelemetry } = await import('../../js/core/telemetry.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');

let status, body, sent, alerts, t;
beforeEach(() => {
  elements.clear();
  status = 200; body = {}; sent = []; alerts = [];
  globalThis.fetch = async (url, opts = {}) => {
    if (status === 0) throw new TypeError('sin red');
    if (opts.body) sent.push(JSON.parse(opts.body));
    return { ok: status < 300, status, json: async () => body };
  };
  t = createTelemetry({
    api: p => p, authHeaders: () => ({}), getCurrentUser: () => ({ id: 1 }),
    dialogs: { openModal() {}, closeModal() {}, registerModal() {}, showAlert: async m => { alerts.push(m); } },
  });
  t.bind();
});
test.after(() => { globalThis.setInterval = realInterval; });
const el = id => document.getElementById(id);
async function toggle(value) {
  el('telemetryToggle').checked = value;
  await el('telemetryToggle').handlers.change({ target: el('telemetryToggle') });
}

test('W-26: si no se guarda la respuesta, el aviso dice cómo queda, en el idioma elegido', async () => {
  body = { enabled: false, asked: false };
  await t.loadConsent();
  status = 500;
  await el('btnConsentYes').handlers.click();
  assert.match(alerts.pop(), /sigue desactivado\. Puedes cambiarlo en el menú de tu cuenta/);
  useTable('en', JSON.parse(fs.readFileSync(path.join(ROOT, 'js/i18n/en.json'), 'utf8')));
  await el('btnConsentYes').handlers.click();
  useTable('es', null);
  assert.match(alerts.pop(), /usage logging remains off\. You can change it in your account menu/);
});

test('S-16: si falla el cambio, el interruptor vuelve a su valor y se explica', async () => {
  body = { enabled: true, asked: true };
  await t.loadConsent();
  for (const failure of [500, 0, 401]) {
    status = failure;
    await toggle(false);
    assert.equal(t.on, true);
    assert.equal(el('telemetryToggle').checked, true);
    assert.match(el('telemetryState').textContent, /activada\. No se ha podido desactivar/);
  }
  status = 200; body = { ok: true, enabled: false };
  await toggle(false);
  assert.equal(t.on, false);
  assert.equal(el('telemetryState').textContent, 'Estado: desactivada.');
});

test('S-16: la respuesta de la primera pregunta no se da por guardada si falla', async () => {
  body = { enabled: false, asked: false };
  await t.loadConsent();
  status = 500;
  await t.answer(true);
  assert.equal(t.on, false);
  assert.equal(t.asked, false, 'debe volver a preguntar');
  assert.equal(alerts.length, 1);
});

test('si no se puede leer el consentimiento, no se afirma que está desactivado', async () => {
  status = 500;
  await t.loadConsent();
  t.updateState();
  assert.match(el('telemetryState').textContent, /no se ha podido comprobar/);
  assert.equal(t.asked, true, 'un fallo no debe abrir la pregunta');
});

test('D-56: un 400 descarta el lote; un fallo pasajero lo conserva', async () => {
  body = { enabled: true, asked: true };
  await t.loadConsent();
  t.track('malo');
  status = 400; await t.flush();
  t.track('bueno');
  status = 503; await t.flush();
  status = 0; await t.flush();
  status = 200; await t.flush();
  assert.deepEqual(sent.at(-1).events.map(e => e.event), ['bueno']);
  const before = sent.length;
  await t.flush();
  assert.equal(sent.length, before);
});

test('D-56: la interfaz solo registra eventos del catálogo cerrado', () => {
  const catalog = JSON.parse(execFileSync('python3', ['-B', '-c',
    'import json, sys; sys.path.insert(0, "backend"); import telemetry_common as t; print(json.dumps(list(t.TELEMETRY_EVENTS)))',
  ], { cwd: ROOT, encoding: 'utf8' }));
  // Los que solo pone el servidor (modo, sistema, libro, cuentas activas).
  const serverOnly = JSON.parse(execFileSync('python3', ['-B', '-c',
    'import json, sys; sys.path.insert(0, "backend"); import telemetry as t; print(json.dumps(sorted(t.SERVER_EVENTS)))',
  ], { cwd: ROOT, encoding: 'utf8' })); // importarlo no abre ni crea ninguna base
  const files = fs.readdirSync(path.join(ROOT, 'js'), { recursive: true })
    .filter(f => f.endsWith('.mjs')).map(f => path.join('js', f)).concat('app.js');
  const used = files.flatMap(f =>
    [...fs.readFileSync(path.join(ROOT, f), 'utf8').matchAll(/\btrack(?:Once)?\('([^']+)'(\s*\+)?/g)]
      .filter(m => !m[2]).map(m => m[1]));
  assert.ok(used.length > 5);
  for (const name of used) {
    assert.ok(catalog.includes(name), name + ' no está en el catálogo');
    assert.ok(!serverOnly.includes(name), name + ' solo lo puede poner el servidor');
  }
  assert.ok(used.includes('filtro_usado') && used.includes('hito_primer_asiento'));
});

test('2.13.0: tramos de carga y de guardado', async () => {
  const { loadBucket, saveBucket } = await import('../../js/core/telemetry.mjs');
  assert.deepEqual([0, 999, 1000, 3000, 3001].map(loadBucket),
    ['carga_rapida', 'carga_rapida', 'carga_media', 'carga_media', 'carga_lenta']);
  assert.deepEqual([0, 499, 500, 2000, 2001].map(saveBucket),
    ['guardado_rapido', 'guardado_rapido', 'guardado_medio', 'guardado_medio', 'guardado_lento']);
});

test('2.13.0: trackOnce registra una vez por sesión y nada sin consentimiento', async () => {
  t.trackOnce('filtro_usado');
  body = { enabled: true, asked: true };
  await t.loadConsent();
  t.trackOnce('filtro_usado');
  t.trackOnce('filtro_usado');
  status = 200; body = {};
  await t.flush();
  assert.deepEqual(sent.at(-1).events.map(e => e.event), ['filtro_usado']);
  t.reset();
  body = { enabled: true, asked: true };
  await t.loadConsent();
  t.trackOnce('filtro_usado'); // otra sesión: vuelve a contar
  await t.flush();
  assert.deepEqual(sent.at(-1).events.map(e => e.event), ['filtro_usado']);
});
