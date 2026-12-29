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
  const start = CSS.indexOf('@media (max-width: 680px) {');
  assert.ok(start >= 0, 'falta el bloque de 680 px');
  let depth = 0;
  for (let i = CSS.indexOf('{', start); i < CSS.length; i++) {
    if (CSS[i] === '{') depth++;
    else if (CSS[i] === '}' && --depth === 0) return CSS.slice(start, i);
  }
  throw new Error('bloque sin cerrar');
}

test('Mayor y balance de comprobación en el móvil: cada fila es una tarjeta, sin desplazar', () => {
  const m = mobileBlock();
  assert.match(m, /\.table\.cards, \.cards thead, \.cards tbody, \.cards tfoot \{ display: block; \}/);
  assert.match(m, /\.cards tr \{ display: flex; flex-wrap: wrap; \}/);
  // Fecha | asiento (o cuenta | tipo); descripción a todo el ancho; debe, haber y saldo, que
  // no se parten: el que no cabe baja de línea (U-60).
  assert.match(m, /\.table\.cards th, \.table\.cards td \{ flex: 1 0 0%; border: 0; \}/);
  assert.match(m, /\.table\.cards tr > :nth-child\(2\):not\(\.num\) \{ flex: 0 1 auto; text-align: right; \}/);
  assert.match(m, /\.table\.cards tr > :nth-child\(3\):not\(\.num\) \{ flex-basis: 100%; min-width: 0; \}/);
  // El debe no sube a la línea del nombre cuando cabe: dejaría de estar bajo su cabecera.
  assert.match(m, /\.cards tr::after \{ content: ''; flex-basis: 100%; order: 1; \}/);
  assert.match(m, /\.table\.cards tr > \.num \{ order: 2; \}/);
  // Una sola línea entre movimientos, no entre las partes de cada uno.
  assert.match(m, /\.cards tbody tr \{ border-bottom: 1px solid var\(--line\);/);
  // La cabecera sigue el mismo orden, así sirve de leyenda de la tarjeta.
  for (const [id, names] of [['mayorTable', ['Fecha', 'Asiento', 'Descripción', 'Debe', 'Haber', 'Saldo']],
    ['trialTable', ['Cuenta', 'Tipo', 'Debe', 'Haber', 'Saldo']]]) {
    const at = HTML.indexOf(`<table class="table cards" id="${id}"`);
    assert.ok(at > 0, id);
    assert.deepEqual([...HTML.slice(at, HTML.indexOf('</thead>', at)).matchAll(/<th scope="col"[^>]*>([^<]+)</g)].map(x => x[1]), names);
  }
});

test('pie en dos filas: aviso con la versión y enlaces legales; sin acciones de la cuenta', () => {
  const footer = HTML.slice(HTML.indexOf('<footer class="footer">'), HTML.indexOf('</footer>'));
  const note = footer.match(/<p class="footer-note">NeverRed <span id="appVersion" title="Versión de la aplicación"><\/span> · tus datos viven en tu servidor;[^<]*Exporta copia de seguridad cuando quieras\.<\/p>/);
  assert.ok(note, 'el aviso empieza por «NeverRed vX.Y.Z»');
  const meta = footer.indexOf('<p class="footer-meta legal-links" hidden>');
  assert.ok(meta > footer.indexOf('class="footer-note"'), 'los enlaces legales van debajo');
  const legal = footer.slice(meta);
  assert.match(legal, /<a href="condiciones\.html" target="_blank" rel="noopener">Condiciones<\/a> · <a href="privacidad\.html" target="_blank" rel="noopener">Privacidad<\/a>/);
  assert.doesNotMatch(footer, /<button/, 'las acciones de la cuenta están en el menú de la cabecera');
  assert.match(CSS, /\.footer \{\n[^}]*display: grid;/);
  assert.match(CSS, /\.legal-links a \{ display: inline-block; padding: 4px 0; \}/);
  // El servicio público los muestra: sigue habiendo un .legal-links que activar.
  assert.match(read('js/auth.mjs'), /for \(const el of document\.querySelectorAll\('\.legal-links'\)\) el\.hidden = !termsVersion;/);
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
