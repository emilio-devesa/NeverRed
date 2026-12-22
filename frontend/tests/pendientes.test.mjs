// Pendientes menores de la 2.14.1: el Mayor en el móvil, el pie en tres filas
// y sin emojis de color como iconos. El DOM de pruebas no interpreta el CSS,
// así que la maquetación se comprueba sobre el marcado y la hoja de estilos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const root = new URL('../../', import.meta.url);
const read = name => fs.readFileSync(new URL(name, root), 'utf8');
const CSS = read('styles.css');
const HTML = read('index.html');

function mobileBlock() {
  const start = CSS.indexOf('@media (max-width: 520px) {');
  assert.ok(start >= 0, 'falta el bloque de 520 px');
  let depth = 0;
  for (let i = CSS.indexOf('{', start); i < CSS.length; i++) {
    if (CSS[i] === '{') depth++;
    else if (CSS[i] === '}' && --depth === 0) return CSS.slice(start, i);
  }
  throw new Error('bloque sin cerrar');
}

test('Mayor en el móvil: cada movimiento es una tarjeta de tres filas, sin desplazar', () => {
  const m = mobileBlock();
  assert.match(m, /#mayorTable, #mayorTable thead, #mayorTable tbody \{ display: block; \}/);
  assert.match(m, /#mayorTable tr \{ display: grid; grid-template-columns: repeat\(3, minmax\(0, 1fr\)\); \}/);
  // Fecha | asiento; descripción a todo el ancho; debe, haber y saldo.
  assert.match(m, /#mayorTable tr > :nth-child\(2\) \{ grid-column: span 2;/);
  assert.match(m, /#mayorTable tr > :nth-child\(3\):not\(\.num\), #mayorTable td\[colspan="6"\] \{ grid-column: 1 \/ -1; \}/);
  // Una sola línea entre movimientos, no entre las partes de cada uno.
  assert.match(m, /#mayorTable th, #mayorTable td \{ border: 0;/);
  assert.match(m, /#mayorTable tbody tr \{ border-bottom: 1px solid var\(--line\);/);
  // La cabecera sigue el mismo orden, así sirve de leyenda de la tarjeta.
  const head = HTML.slice(HTML.indexOf('id="mayorTable"'), HTML.indexOf('</thead>', HTML.indexOf('id="mayorTable"')));
  assert.deepEqual([...head.matchAll(/<th scope="col"[^>]*>([^<]+)</g)].map(x => x[1]),
    ['Fecha', 'Asiento', 'Descripción', 'Debe', 'Haber', 'Saldo']);
});

test('pie en tres filas: aviso, acciones de la cuenta y versión con enlaces legales', () => {
  const footer = HTML.slice(HTML.indexOf('<footer class="footer">'), HTML.indexOf('</footer>'));
  const note = footer.indexOf('<p class="footer-note">');
  const account = footer.indexOf('<div class="footer-account" role="group" aria-labelledby="footerAccountLabel">');
  const meta = footer.indexOf('<p class="footer-meta">');
  assert.ok(note >= 0 && account > note && meta > account, 'orden de las filas');
  assert.match(footer, /<span class="footer-label" id="footerAccountLabel">Tu cuenta<\/span>/);
  const accountRow = footer.slice(account, meta);
  for (const id of ['btnRename', 'btnPassword', 'btnSessions', 'btnTelemetry', 'btnDeleteAccount', 'btnWipe']) {
    assert.ok(accountRow.includes(`id="${id}"`), id);
  }
  const metaRow = footer.slice(meta);
  assert.ok(metaRow.includes('id="appVersion"') && metaRow.includes('class="legal-links" hidden'));
  assert.match(CSS, /\.footer \{\n[^}]*display: grid;/);
});

test('sin emojis de color como iconos en la interfaz', () => {
  const files = ['index.html', 'privacidad.html', 'condiciones.html', 'app.js', 'lib/theme.js', 'lib/served.js'];
  const walk = dir => fs.readdirSync(new URL(dir, root), { withFileTypes: true }).flatMap(d =>
    d.isDirectory() ? walk(`${dir}${d.name}/`) : d.name.endsWith('.mjs') ? [`${dir}${d.name}`] : []);
  files.push(...walk('js/'));
  const emoji = /\p{Emoji_Presentation}|\uFE0F/u;
  for (const f of files) {
    read(f).split('\n').forEach((text, i) => {
      assert.ok(!emoji.test(text), `${f}:${i + 1} usa un emoji de color: ${text.trim().slice(0, 80)}`);
    });
  }
  // Los símbolos de texto (✓ ✗ ✕ ⚠︎) siguen permitidos: acompañan a una palabra.
  assert.match(CSS, /\.ico \{ width: 1em; height: 1em;[^}]*stroke: currentColor;/);
  assert.match(HTML, /<h3><svg class="ico" viewBox="0 0 24 24" aria-hidden="true">[^]*?<\/svg> Presupuestos al límite<\/h3>/);
});
