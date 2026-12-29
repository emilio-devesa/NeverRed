// Colores de los gráficos y avisos (U-09 y U-10).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { installDom, makeCtx, line, account, NR } from './fake-dom.mjs';

const { SERIES_COLORS, INCOME_COLOR, EXPENSE_COLOR } = await import('../../js/core/constants.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAccountsView } = await import('../../js/views/accounts.mjs');
const { createReportsView } = await import('../../js/views/reports.mjs');
const { createAuth } = await import('../../js/auth.mjs');
const CSS = fs.readFileSync(new URL('../../styles.css', import.meta.url), 'utf8');

// Simulación de daltonismo (Machado et al., 2009) y distancia en OKLab.
const SIGHT = {
  normal: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
  protanopia: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deuteranopia: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  tritanopia: [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.3039]],
};
const linear = hex => [1, 3, 5].map(i => {
  const c = parseInt(hex.slice(i, i + 2), 16) / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
});
function oklab(hex, sight) {
  const rgb = linear(hex);
  const [r, g, b] = SIGHT[sight].map(row => Math.min(1, Math.max(0, row.reduce((s, k, i) => s + k * rgb[i], 0))));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}
const distance = (a, b, sight) => 100 * Math.hypot(...oklab(a, sight).map((v, i) => v - oklab(b, sight)[i]));
const light = hex => { const [r, g, b] = linear(hex); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test('U-09: la paleta se distingue con daltonismo en los dos temas', () => {
  // Todos los pares, porque las líneas se cruzan.
  SERIES_COLORS.forEach((a, i) => SERIES_COLORS.slice(i + 1).forEach(b => {
    assert.ok(distance(a, b, 'normal') >= 15, `${a} y ${b}: visión normal`);
    for (const sight of ['protanopia', 'deuteranopia']) assert.ok(distance(a, b, sight) >= 8, `${a} y ${b}: ${sight} ${distance(a, b, sight)}`);
    assert.ok(distance(a, b, 'tritanopia') >= 5, `${a} y ${b}: tritanopia ${distance(a, b, 'tritanopia')}`);
  }));
  // El verde y el rojo de antes no pasarían esta misma prueba.
  assert.ok(distance('#22c55e', '#ef4444', 'deuteranopia') < distance(INCOME_COLOR, EXPENSE_COLOR, 'deuteranopia'));
  const panels = [...CSS.matchAll(/--panel: (#[0-9a-f]+);/g)].map(m => m[1].replace(/^#(.)(.)(.)$/, '#$1$1$2$2$3$3'));
  assert.equal(panels.length, 2);
  for (const color of SERIES_COLORS) for (const panel of panels) assert.ok(contrast(color, panel) >= 3, `${color} sobre ${panel}`);
  assert.deepEqual([INCOME_COLOR, EXPENSE_COLOR], SERIES_COLORS.slice(0, 2));
  SERIES_COLORS.forEach((c, i) => assert.ok(CSS.includes(`.legend-chip i.c${i} { background: ${c}; }`), `leyenda c${i}`));
  // Los gráficos en HTML de la 2.14.3 repiten los colores en CSS: si cambia
  // la paleta, esta prueba obliga a cambiarlos también.
  const rule = sel => (CSS.match(new RegExp(sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' \\{([^}]*)\\}')) || [])[1] || '';
  assert.match(rule('.hbar-fill'), new RegExp(`background: ${EXPENSE_COLOR};`), 'gasto por categoría y cascada');
  assert.match(rule('.waterfall .wf-in .hbar-fill'), new RegExp(`background: ${INCOME_COLOR};`), 'ingresos de la cascada');
  assert.match(rule('.heat-swatch'), new RegExp(`background: ${EXPENSE_COLOR};`), 'leyenda del calendario');
  const hex = [...CSS.matchAll(/#[0-9a-f]{6}\b/gi)].map(m => m[0].toLowerCase());
  for (const c of hex.filter(h => ['#3987e5', '#d95926', '#008877', '#8822ff', '#cc66aa'].includes(h))) {
    assert.ok(SERIES_COLORS.includes(c), c);
  }
});

test('U-09: desde la sexta cuenta se agrupan y ningún color se repite', () => {
  const { $ } = installDom();
  const svg = { addEventListener() {}, setAttribute() {} };
  $('assetsBox').querySelector = () => svg;
  const accounts = [...'abcdefgh'].map(id => account(id, 'Activo'));
  const today = new Date();
  const date = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  const entries = accounts.map((a, i) => ({ id: 'e' + i, n: i, date, desc: 'x', lines: [line(a.id, 10.01, 0), line('cap', 0, 10.01)] }));
  const ctx = makeCtx({ accounts: [...accounts, account('cap', 'Patrimonio')], entries });
  ctx.views.accounts = { renderBudgets() {} };
  createReportsView(ctx).render();
  const html = $('assetsBox').innerHTML;
  const strokes = [...html.matchAll(/<path [^>]*stroke="([^"]+)"/g)].map(m => m[1]);
  assert.equal(strokes.length, 7, 'cinco cuentas, el resto y el total');
  assert.equal(new Set(strokes).size, 7);
  assert.match(html, /Otras cuentas \(3\)[^<]*<strong>30,03/);
  // La tabla sigue teniendo todas las cuentas.
  for (const a of accounts) assert.ok(html.includes(`<th scope="col" class="num">${a.name}</th>`));
  assert.doesNotMatch(html, /#e5e7eb/, 'el total no se ve en el tema claro');
});

test('D-115: un gráfico no tiene un círculo por saldo y la lectura busca el más cercano', () => {
  const { $ } = installDom();
  const now = new Date();
  const day = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - 90 * 86400000).toISOString().slice(0, 10);
  const entries = [{ id: 'e1', n: 1, date: day, desc: 'x', lines: [line('banco', 100, 0), line('cap', 0, 100)] },
    { id: 'e2', n: 2, date: day, desc: 'y', lines: [line('hucha', 900, 0), line('cap', 0, 900)] }];
  const ctx = makeCtx({ accounts: [account('banco', 'Activo'), account('hucha', 'Activo'), account('cap', 'Patrimonio')], entries });
  ctx.views.accounts = { renderBudgets() {} };
  const svg = $('assetsBox').querySelector('svg');
  svg.viewBox = { baseVal: { width: 640, height: 140 } };
  svg.getBoundingClientRect = () => ({ left: 100, top: 50, width: 1280, height: 280 }); // al doble de su tamaño
  createReportsView(ctx).render();
  const html = $('assetsBox').innerHTML;
  assert.equal((html.match(/<circle/g) || []).length, 4, 'el último de cada línea y la marca del puntero');
  const read = () => $('assetsReadout').textContent;
  const at = (x, y) => ({ clientX: 100 + x * 2, clientY: 50 + y * 2 });
  assert.match(read(), /Patrimonio total: 1000,00|Patrimonio total: 1\.000,00/);
  svg.handlers.mousemove(at(628, 105)); // abajo a la derecha: la línea de 100
  assert.match(read(), /banco: 100,00/);
  svg.handlers.mousemove(at(628, 27)); // un poco por debajo de la de 900
  assert.match(read(), /hucha: 900,00/);
  svg.handlers.click(at(57, 0)); // en el móvil se toca; ese día aún no había nada
  assert.match(read(), /: 0,00/);
  assert.equal($('assetsBox').querySelector('[data-mark]').attributes.class, 'pt last');
  svg.handlers.mouseleave();
  assert.match(read(), /Patrimonio total: 1/);
  assert.equal($('assetsBox').querySelector('[data-mark]').attributes.class, 'pt');
});

test('U-10: «↻ Mensual» avisa si la plantilla ya existe', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: [account('a', 'Activo'), account('b', 'Gasto')],
    entries: [{ id: 'e', n: 1, date: '2026-01-01', desc: 'Luz', lines: [line('b', 1, 0), line('a', 0, 1)] }] });
  createJournalView(ctx).bind();
  const press = () => $('diarioList').handlers.click({ target: { dataset: { monthly: 'e' } } });
  press(); press();
  assert.equal(ctx.state.recurring.length, 1);
  assert.match(ctx.alerts.at(-1).message, /Ya existe.*«Luz»/);
});

test('U-10: el límite usa la divisa de la contabilidad', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ user: { name: 'Ana', currency: 'USD' }, accounts: [account('b', 'Gasto')] });
  createAccountsView(ctx).renderBudgets();
  assert.match($('budgetsBox').innerHTML, /Límite \(USD\)/);
  assert.doesNotMatch($('budgetsBox').innerHTML, /€/);
});

test('U-10: eliminar la cuenta solo culpa a la contraseña con un 403', async () => {
  globalThis.location ??= { search: '' };
  // U-82: con otro motivo, el que da el servidor; un fallo suyo no dice si la cuenta sigue ahí.
  for (const [status, expected, error] of [[403, /contraseña no es correcta/], [500, /servidor ha fallado.*500/, 'Error interno.'],
    [429, /^Demasiados intentos/, 'Demasiados intentos. Espera unos minutos.'], [409, /^Tu cuenta es la única administradora/, 'Tu cuenta es la única administradora.'],
    [413, /servidor ha fallado.*413/], [401, /sesión ha caducado/], [0, /Sin conexión/]]) {
    const { $ } = installDom();
    const ctx = makeCtx();
    let ended = 0;
    ctx.dialogs = { registerModal() {}, authOverlay: $('authOverlay') };
    ctx.store = { userKey: () => 'x' };
    globalThis.fetch = async () => { if (!status) throw new TypeError('corte'); return { ok: false, status, json: async () => ({ error }) }; };
    const auth = createAuth(ctx);
    ctx.endSession = () => { ended++; };
    auth.bind();
    await $('btnDeleteAccount').handlers.click();
    assert.equal(ctx.alerts.length, 1, String(status));
    assert.match(ctx.alerts[0].message, expected);
    assert.equal(/contraseña/.test(ctx.alerts[0].message), status === 403);
    assert.equal(ended, status === 401 ? 1 : 0);
  }
});

test('U-76: al repintar un gráfico, su tabla abierta sigue siendo la misma', async () => {
  const { paintBox } = await import('../../js/core/util.mjs');
  // Nodos con lo justo: etiqueta, contenido, hijos y sustitución.
  class Node {
    constructor(tagName, text = '', kids = []) { Object.assign(this, { tagName, text }); this.replaceChildren(...kids); }
    get children() { return this.kids; }
    get childNodes() { return this.kids; }
    get outerHTML() { return `<${this.tagName}>${this.text}${this.kids.map(k => k.outerHTML).join('')}`; }
    replaceChildren(...kids) { this.kids = kids; for (const k of kids) k.parent = this; }
    replaceWith(el) { this.parent.replaceChildren(...this.parent.kids.map(k => (k === this ? el : k))); }
  }
  const box = new Node('DIV', '', [new Node('P', 'Sin datos')]);
  const paint = (...kids) => {
    globalThis.document = { createElement: () => ({ content: new Node('', '', kids) }) };
    paintBox(box, '');
  };
  const chart = (drawing, rows) => [new Node('DIV', drawing), new Node('DETAILS', '', [new Node('SUMMARY', 'Ver datos en tabla'), new Node('TABLE', rows)])];
  paint(...chart('mayo', '1'));
  assert.deepEqual(box.children.map(k => k.tagName), ['DIV', 'DETAILS']);
  const [drawing, details] = box.children, [summary, table] = details.children;
  paint(...chart('mayo, más ancho', '1')); // otro tamaño o tema: los mismos datos
  assert.equal(box.children[0].text, 'mayo, más ancho');
  assert.notEqual(box.children[0], drawing);
  assert.equal(box.children[1], details, 'la tabla se ha rehecho: se cerraría');
  assert.deepEqual(details.children, [summary, table]);
  paint(...chart('junio', '2')); // otro mes: la tabla cambia por dentro
  assert.equal(box.children[1], details);
  assert.equal(details.children[0], summary, 'se perdería un clic a medio dar');
  assert.equal(details.children[1].text, '2');
  paint(new Node('P', 'Sin datos'));
  assert.deepEqual(box.children.map(k => k.text), ['Sin datos']);
});
