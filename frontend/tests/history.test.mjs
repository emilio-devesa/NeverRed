// Historial de versiones (P-F2): etiquetas, tamaños y cableado estático.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { reasonLabel, snapshotSize } from '../../js/data/history.mjs';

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
