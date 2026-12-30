// Historial de versiones (P-F2): etiquetas, tamaños y cableado estático.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { installDom, makeCtx } from './fake-dom.mjs';

const { createHistory, reasonLabel, snapshotSize } = await import('../../js/data/history.mjs');

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');

test('los motivos del historial se muestran en castellano', () => {
  assert.equal(reasonLabel('auto'), 'Automática');
  assert.equal(reasonLabel('import'), 'Antes de importar');
  assert.equal(reasonLabel('restore'), 'Antes de restaurar');
  assert.equal(reasonLabel('desconocido'), 'Copia');
});

test('el tamaño de la copia se muestra en unidades legibles', () => {
  assert.equal(snapshotSize(0), '0 B');
  assert.equal(snapshotSize(500), '500 B');
  assert.equal(snapshotSize(2048), '2 KB');
  assert.equal(snapshotSize(1536 * 1024), '1,5 MB');
});

test('U-85: «Descargar» guarda la versión, y un fallo nunca sustituye la aplicación', async t => {
  const realFetch = globalThis.fetch, { createObjectURL, revokeObjectURL } = URL;
  t.after(() => { globalThis.fetch = realFetch; Object.assign(URL, { createObjectURL, revokeObjectURL }); });
  const { $ } = installDom(), ctx = makeCtx(), saved = [], asked = [];
  document.createElement = () => ({ click() { saved.push([this.download, this.href]); } });
  Object.assign(URL, { createObjectURL: b => 'blob:' + b, revokeObjectURL() {} });
  ctx.dialogs = { registerModal() {} };
  ctx.endSession = keep => { ctx.ended = keep; };
  let reply;
  globalThis.fetch = async url => { asked.push(url); return reply(); };
  const answer = (status, body = {}) => () => ({ ok: status < 300, status, json: async () => body, blob: async () => 'libro' });
  const history = createHistory(ctx);
  history.bind();
  reply = answer(200, { snapshots: [{ id: 5, created_at: 1798575511, reason: 'auto', size: 10 }] });
  await history.load();
  history.render();
  const html = $('historyList').innerHTML;
  assert.doesNotMatch(html, /<a /, 'un enlace abre lo que responda la API');
  assert.match(html, /<button [^>]*type="button" data-download="5">Descargar</);
  const button = Object.assign($('descargar'), { dataset: { download: '5' } });
  const click = () => $('historyList').handlers.click({ target: { closest: sel => (sel === '[data-download]' ? button : null) } });
  asked.length = 0;
  reply = answer(200);
  await Promise.all([click(), click()]);
  assert.deepEqual(asked, ['/api/data/snapshots/5/download'], 'dos clics seguidos lo descargan dos veces');
  // El mismo nombre que le daba el servidor: la hora, en UTC.
  assert.deepEqual(saved, [['neverred-version-20261229-201831.json', 'blob:libro']]);
  for (const [failure, expected] of [[answer(404, { error: 'Copia no encontrada.' }), /Copia no encontrada/],
    [answer(500), /No se pudo descargar/], [() => { throw new TypeError('red'); }, /Sin conexión/]]) {
    reply = failure;
    await click();
    assert.match(ctx.alerts.pop()?.message, expected);
  }
  reply = answer(401);
  await click();
  assert.deepEqual([ctx.ended, ctx.alerts, saved.length], [true, [], 1]);
});

test('la carcasa ofrece el panel de historial y lo cablea', () => {
  const HTML = read('index.html');
  assert.match(HTML, /id="btnHistory"/);
  assert.match(HTML, /id="historyModal"/);
  assert.match(HTML, /aria-modal="true" aria-labelledby="historyTitle"/);
  const APP = read('app.js');
  assert.match(APP, /createHistory/);
  assert.match(APP, /ctx\.history\.bind\(\)/);
  assert.match(read('sw.js'), /'js\/data\/history\.mjs'/);
});

test('borrar todo y la importación usan la red de seguridad del servidor', () => {
  const BACKUP = read('js/data/backup.mjs');
  assert.match(BACKUP, /fetch\(ctx\.api\('\/api\/data'\), \{\s*method: 'DELETE'/);
  assert.match(BACKUP, /takeSnapshot\(reason = 'import', data = undefined\)/);
});
