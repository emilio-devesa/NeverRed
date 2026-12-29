// Contenido que no cabe o queda tapado (U-58 a U-65 y U-67 a U-70): textos sin espacios, nombres junto a su
// saldo, importes grandes, tablas anchas, gráficos, lo que agranda el iPhone y lo que flota. El DOM de pruebas no mide:
// aquí se fija la causa de cada fallo, y que todo cabe de verdad lo mide el
// recorrido en el navegador («contenido largo», en e2e/e2e.mjs).
import { test, mock, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { installDom, makeCtx, line, account, submit } from './fake-dom.mjs';

const { createAccountsView } = await import('../../js/views/accounts.mjs');
const { createDashboardView } = await import('../../js/views/dashboard.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createLedgerView } = await import('../../js/views/ledger.mjs');
const { createReportsView } = await import('../../js/views/reports.mjs');
const { createToolsView } = await import('../../js/views/tools.mjs');
const { columnsSVG } = await import('../../js/ui/charts.mjs');
const { axisWidth } = await import('../../js/core/format.mjs');

const CSS = fs.readFileSync(new URL('../../styles.css', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const HTML = fs.readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
/** Contenido de `@media (max-width: …)`. */
function phone(width) {
  const at = CSS.indexOf(`@media (max-width: ${width}px) {`);
  assert.ok(at >= 0, `falta el bloque de ${width} px`);
  let depth = 0;
  for (let i = CSS.indexOf('{', at); ; i++) {
    if (CSS[i] === '{') depth++;
    else if (CSS[i] === '}' && --depth === 0) return CSS.slice(at, i);
  }
}

mock.timers.enable({ apis: ['Date'], now: new Date('2026-12-16T12:00:00') });
afterEach(() => { mock.timers.reset(); mock.timers.enable({ apis: ['Date'], now: new Date('2026-12-16T12:00:00') }); });

const LONG = 'TransferenciaES7621000418450200051332REF0000000000123456789';
const book = (amount = 700) => ({
  accounts: [account('banco', 'Activo', { code: '5720000001', name: LONG }), account('casa', 'Gasto'), account('sueldo', 'Ingreso'),
    account('vieja', 'Activo', { archived: true, name: LONG })],
  entries: [
    { id: 'e1', n: 1, date: '2026-12-02', desc: LONG, lines: [line('banco', amount * 2, 0), line('sueldo', 0, amount * 2)] },
    { id: 'e2', n: 2, date: '2026-12-03', desc: LONG, lines: [line('casa', amount, 0), line('banco', 0, amount)] },
  ],
  recurring: [{ id: 'r1', desc: LONG, day: 2, active: true, lines: [line('casa', amount, 0), line('banco', 0, amount)] }],
});

test('U-58: un texto sin espacios se parte antes que ensanchar la página', () => {
  assert.match(CSS, /\nbody \{[^}]*overflow-wrap: break-word;/);
  // `1fr` a secas crece con su contenido. Toda rejilla que lo use está aquí con su
  // motivo; una nueva, o lleva `minmax(0, 1fr)` o se mide y se añade.
  const reviewed = {
    '.grid-2': 'son tarjetas, que se deslizan solas', '.kpis': 'cada indicador mide lo que su cifra (`--em`)',
    '.hbar-row': 'el nombre se corta con puntos suspensivos', '.month-nav': 'botones fijos', '.mayor-head': 'solo sus dos cifras',
    '.sim-row': 'campos con `min-width: 0`', '.sim-row.sim-row-3': 'campos con `min-width: 0`', '.tour-card': 'textos fijos', '.entry-lines tr': 'importes, que no se parten',
    '.table.lines tr': 'casillas del ancho de su columna; los totales van aparte',
  };
  const bare = [...CSS.matchAll(/([^{};]+)\{[^{}]*grid-template-columns:\s*([^;}]+)/g)]
    .filter(m => /(^|[ (,])\d*fr/.test(m[2].replace(/minmax\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)/g, ''))).map(m => m[1].trim());
  assert.ok(bare.length > 5, 'no encuentra las rejillas');
  assert.deepEqual([...new Set(bare)].filter(s => !reviewed[s]), []);
  // El nombre de una barra se corta y se lee con el puntero (U-49); en el móvil, que no lo tiene, pasa de línea.
  assert.match(phone(560), /\.hbar-name \{ white-space: normal; \}/);
  // En una fila flexible, lo que escribe el usuario puede encoger.
  for (const rule of [/\.alert-row span \{ min-width: 0; \}/, /\.quick-user > div \{ min-width: 0; \}/, /\.entry-head strong \{[^}]*min-width: 0;/,
    /\.toolbar-row select \{ max-width: 100%; \}/, /\.legend-chip \{[^}]*min-width: 0;/]) assert.match(CSS, rule);
});

test('U-58: en las tablas, la columna que escribe el usuario es la que se parte', () => {
  const { $ } = installDom();
  const ctx = makeCtx(book());
  ctx.views.accounts = { renderBudgets() {} };
  $('mayorAccount').value = 'banco';
  $('mayorAccount').options = [{ value: 'banco' }];
  createLedgerView(ctx).render();
  createReportsView(ctx).render();
  createDashboardView(ctx).render();
  assert.equal($('mayorTable').querySelector('tbody').innerHTML.split(`<td class="txt">${LONG}<br`).length - 1, 2);
  assert.ok($('trialTable').querySelector('tbody').innerHTML.includes(`<td class="txt">5720000001 · ${LONG}</td>`));
  assert.match($('waterfallBox').innerHTML, /<td class="txt">casa<\/td>/);
  assert.match($('spendBox').innerHTML, /<td class="txt">casa<\/td>/);
  // Con sitio para una palabra corriente, sea cual sea la letra: con menos se partía «Supermercado».
  assert.match(CSS, /\.table \.txt \{ overflow-wrap: anywhere; min-width: 14ch; \}/);
  assert.match(phone(720), /\.table \.txt \{ min-width: 13ch; \}/);
});

test('U-59: en una fila, el nombre y su código van juntos; el saldo y los botones bajan juntos si no caben', () => {
  const { $ } = installDom();
  const ctx = makeCtx(book());
  createAccountsView(ctx).render();
  createJournalView(ctx).render();
  const rows = ($('accountsList').innerHTML + $('recurringList').innerHTML).split('<div class="acc-row"').slice(1);
  assert.equal(rows.length, 5, 'tres cuentas, una archivada y una plantilla');
  for (const row of rows) {
    const [main, end] = row.split('<span class="acc-end">');
    assert.match(main, /<span class="acc-main">[\s\S]*<span class="name">[\s\S]+<\/span>\s*<\/span>\s*$/);
    assert.ok(end && end.includes('<span class="bal">') && end.includes('<button'), row);
    assert.doesNotMatch(end, /class="(name|code)"/);
  }
  assert.match(CSS, /\.acc-main \{[^}]*flex-basis: min-content; min-width: 9em; \}/);
  assert.match(CSS, /#accountsList \.acc-row, #recurringList \.acc-row, #historyList \.acc-row \{ flex-wrap: wrap; \}/);
  // La fecha de un movimiento del CSV no encoge debajo del concepto, y «↻ día 5» cuenta entero en el mínimo de su fila.
  assert.match(CSS, /\.acc-row \.code \{ flex: none;/);
  assert.match(CSS, /\.acc-main > :first-child \{ white-space: nowrap; \}/);
  // La fecha del Mayor se partía por el guion, también en el escritorio.
  assert.match(CSS, /#mayorTable td:first-child:not\(\[colspan\]\) \{ white-space: nowrap; \}/);
  // En chino y japonés cada letra es un punto de corte: un botón encogía hasta dejar una por línea.
  assert.match(CSS, /\.btn, \.menu-lang, th, \.cards td:not\(\.txt\), details\.small td \{ word-break: keep-all; \}/);
});

test('U-60: los indicadores de Inicio saben cuánto mide el más ancho, con la letra del sistema', () => {
  for (const [amount, widest] of [[700, '700,00 €'], [1234567890.12, '1.234.567.890,12 €']]) {
    const { $ } = installDom();
    createDashboardView(makeCtx(book(amount))).render();
    assert.ok(['kpiNet', 'kpiAssets', 'kpiLiab', 'kpiResult'].some(id => $(id).textContent === widest));
    // En el DOM de pruebas cada letra mide 0,6 em; con un 2 % de holgura.
    assert.equal($('view-inicio').style['--em'], (widest.length * 0.6 * 1.02).toFixed(2));
  }
  assert.match(CSS, /@supports \(width: 1cqi\) \{ \.kpi strong \{ font-size: min\(var\(--top\), 100cqi \/ var\(--em, 6\)\); \} \}/);
});

test('U-60: los rótulos de un eje caben a la izquierda del gráfico', () => {
  assert.equal(axisWidth({ ticks: [0, 5000, 10000], decimals: 0 }, 10), 56, 'lo corriente no cambia');
  assert.ok(axisWidth({ ticks: [0, 60000000], decimals: 0 }, 9) >= 60);
  assert.ok(axisWidth({ ticks: [0, 1e13], decimals: 0 }, 11) > axisWidth({ ticks: [0, 1e13], decimals: 0 }, 9));
  assert.ok(axisWidth({ ticks: [1234567], decimals: 0 }, 10, ' %') > axisWidth({ ticks: [1234567], decimals: 0 }, 10));
  // Los gráficos en SVG: cada rótulo empieza dentro del dibujo.
  const inside = (svg, what) => {
    const labels = [...svg.matchAll(/<text x="([\d.]+)" [^>]*text-anchor="end" font-size="(\d+)"[^>]*>([^<]+)</g)];
    assert.ok(labels.length > 1, what);
    for (const [, x, size, text] of labels) assert.ok(x - text.length * size * 0.55 >= 0, `${what}: «${text}» empieza fuera`);
  };
  for (const top of [900, 45e6, 9e12]) {
    inside(columnsSVG([{ label: 'a', value: 0 }, { label: 'b', value: top }], { width: 300, color: '#000', esc: x => x, fmt: String, label: 'x' }), 'columnas ' + top);
    const { $ } = installDom();
    const ctx = makeCtx(book(top));
    ctx.views.accounts = { renderBudgets() {} };
    createReportsView(ctx).render();
    inside($('assetsBox').innerHTML, 'activos ' + top);
    // El de Inicio es un lienzo: se anota dónde escribe.
    const written = [];
    $('chartFlow').getContext = () => new Proxy({}, { get: (o, k) => (k === 'fillText' ? (text, x) => written.push([text, x, o.textAlign]) : () => {}), set: (o, k, v) => { o[k] = v; return true; } });
    createDashboardView(ctx).render();
    const ticks = written.filter(w => w[2] === 'right');
    assert.ok(ticks.length > 1, 'Inicio');
    for (const [text, x] of ticks) assert.ok(x - text.length * 11 * 0.55 >= 0, `Inicio: «${text}» empieza fuera`);
  }
});

test('U-60: los totales del asiento pasan enteros a otra línea, cada uno bajo su columna si caben', () => {
  const m = phone(520);
  assert.match(m, /\.table\.lines tr \{ display: grid; grid-template-columns: 1fr 1fr 2\.75rem;/);
  assert.match(m, /\.table\.lines tfoot tr \{ display: flex; flex-wrap: wrap; padding-right: 2\.75rem; \}/);
  assert.match(m, /\.table\.lines tfoot tr > \* \{ flex: 1 0 0%; \}/);
});

test('U-61: una tabla de datos se desliza sola, sin arrastrar su tarjeta', () => {
  assert.match(CSS, /\ndetails\.small \{ overflow-x: auto; \}/);
  // Con el teclado se desliza desde su título, que no se va con ella.
  assert.match(CSS, /\ndetails\.small > summary \{ position: sticky; left: 0; \}/);
  assert.match(CSS, /\ndetails\.small > summary:focus-visible \{ outline-offset: -2px; \}/);
  const { $ } = installDom();
  const ctx = makeCtx(book());
  ctx.views.accounts = { renderBudgets() {} };
  createReportsView(ctx).render();
  for (const id of ['assetsBox', 'waterfallBox', 'savingsBox', 'heatBox']) {
    const html = $(id).innerHTML;
    assert.equal((html.match(/<table/g) || []).length, (html.match(/<details class="small muted"><summary>[^<]+<\/summary>\s*<table/g) || []).length, id);
  }
});

test('U-62: en el móvil, el mes y los botones de cada fila tienen su sitio', () => {
  // De 421 a 480 px, los tres en una fila se partían en dos y tres líneas.
  assert.match(phone(480), /\.month-nav \{ grid-template-columns: 1fr 1fr; \}\s*\.month-mid \{ grid-column: 1 \/ -1; grid-row: 1; \}/);
  // La cuenta recordada, en la misma fila que su ✕: con `width: 100%` bajaba.
  assert.match(CSS, /\.known-row \{[^}]*flex: 1; min-width: 0;/);
});

test('U-64: al girar el iPhone, el texto no cambia de tamaño si no lo pide la persona', () => {
  // Con «none» tampoco se podría agrandar.
  assert.match(CSS, /html \{ -webkit-text-size-adjust: 100%; text-size-adjust: 100%; \}/);
  assert.doesNotMatch(CSS, /text-size-adjust: none/);
});

test('U-65: el iPhone no amplía la página al escribir en una casilla', () => {
  // Lo hace con menos de 16 px. El texto de ayuda no cuenta y sigue como estaba, para que quepa.
  const at = CSS.indexOf('@media (pointer: coarse) { input { font-size: 16px; } input::placeholder { font-size: 14px; } }');
  assert.ok(at > CSS.indexOf('input, select {'), 'después de la regla de todas las casillas');
  const others = [...CSS.matchAll(/([^{}]*)\{([^{}]*)\}/g)].filter(([, selector, body]) => /\binput\b(?![^,{]*::placeholder)/.test(selector) && /font(-size)?:/.test(body)).map(([, selector]) => selector.trim());
  assert.deepEqual(others, ['input, select', 'input'], 'ninguna otra regla cambia la letra de una casilla');
});

test('U-67: el aviso de versión nueva no tapa el pie ni los botones de un diálogo', () => {
  assert.match(CSS, /\.update-notice \{[^}]*max-height: calc\(50vh - 26px\); overflow-y: auto;/);
  assert.match(CSS, /\.update-notice > \* \{ margin-block: auto; \}/);
  assert.match(CSS, /\.update-notice:not\(\[hidden\]\) ~ \* \{ --room: calc\(var\(--notice-height, 134px\) \+ 26px\); \}/);
  assert.match(CSS, /\.update-notice:not\(\[hidden\]\) \+ \.footer \{ margin-bottom: var\(--room\); \}/);
  // Sale con un diálogo abierto o con algo sin guardar (pwa.mjs): tapaba «Guardar asiento».
  assert.match(CSS, /\.update-notice:not\(\[hidden\]\) ~ \.modal-backdrop \{ padding-bottom: var\(--room\); \}/);
  assert.match(CSS, /\.update-notice:not\(\[hidden\]\) ~ \.modal-backdrop \.modal \{ max-height: calc\(100vh - 16px - var\(--room\)\); max-height: calc\(100dvh - 16px - var\(--room\)\); \}/);
  const at = HTML.indexOf('id="updateNotice"');
  assert.ok([...HTML.matchAll(/class="modal-backdrop/g)].every(m => m.index > at), 'todos los diálogos van detrás del aviso');
  assert.match(HTML, /<div id="updateNotice"[^>]*>(?:(?!<\/div>)[^])*<\/div>\s*<footer class="footer">/, 'el pie va justo detrás del aviso');
});

test('U-68: el foco del teclado no se queda debajo de la cabecera fija ni del aviso', () => {
  assert.match(CSS, /html \{ scroll-padding: calc\(var\(--header-height, 71px\) \+ 8px\) 0 calc\(var\(--notice-height, 0px\) \+ 26px\); \}/);
  // En el móvil la cabecera no es fija: no hay nada de lo que apartarse.
  assert.match(CSS, /@media \(max-width: 720px\) \{(?:[^{}]*\{[^{}]*\})*?\s*\.topbar \{ position: static;[^}]*\}\s*html \{ scroll-padding-top: 0; \}/);
});

test('U-69: los resultados de los simuladores siguen a la vista al bajar por el formulario', () => {
  const rule = CSS.match(/\.sim-out \{ position: sticky; top: calc\(var\(--header-height, 71px\) \+ 9px\); max-height: calc\(100vh - var\(--header-height, 71px\) - (\d+)px\); overflow-y: auto; \}/);
  assert.ok(rule);
  // Al llegar con Tab caben, con su recuadro, en lo que dejan libre la cabecera y el margen de abajo (U-68).
  const [, over, under] = CSS.match(/html \{ scroll-padding: calc\([^+]*\+ (\d+)px\) 0 calc\([^+]*\+ (\d+)px\);/).map(Number);
  assert.ok(Number(rule[1]) >= over + under, `${rule[1]} < ${over} + ${under}`);
  // Una tarjeta que se desliza por su cuenta anula ese «sticky»; en estrecho, sin él, sí puede.
  assert.match(CSS, /@media \(min-width: 1001px\) \{ \.card:has\(> \.sim-layout\) \{ overflow: visible; \} \}/);
  assert.match(CSS, /@media \(max-width: 1000px\) \{(?:[^{}]*\{[^{}]*\})*?\s*\.sim-out \{ position: static;/);
  assert.equal(HTML.match(/<div class="card">(?:(?!<div class="card">)[^])*?<div class="sim-layout">/g).length, 2);
});

test('U-70: la fila de pestañas, que se desliza en estrecho, no recorta el anillo del foco', () => {
  assert.match(CSS, /\.tabs \{ order: 3; flex-wrap: nowrap; overflow-x: auto;[^}]*\}\s*(?:\/\*[^*]*\*\/\s*)?\.tabs \.tab:focus-visible \{ outline-width: 3px; outline-offset: -3px; \}/);
});

test('las medidas que da publishHeight() no pisan ningún color ni medida del tema', () => {
  const read = file => fs.readFileSync(new URL('../../' + file, import.meta.url), 'utf8');
  const names = ['js/ui/nav.mjs', 'js/ui/pwa.mjs'].flatMap(file => [...read(file).matchAll(/publishHeight\(.*, '(--[\w-]+)'\);/g)].map(m => m[1]));
  assert.deepEqual(names, ['--header-height', '--notice-height']);
  // La primera vez se llamó como el fondo de la cabecera, que se quedó transparente.
  for (const name of names) {
    assert.doesNotMatch(CSS, new RegExp(`[{;\\s]${name}:`), `${name} ya existe`);
    assert.match(CSS, new RegExp(`var\\(${name}, \\d+px\\)`), `${name} no se usa`);
  }
});

test('U-63: un gráfico oculto espera a verse: sin ancho salía con la letra a la mitad', async () => {
  const { $ } = installDom();
  document.querySelector = sel => $(sel);
  const ctx = makeCtx();
  ctx.format = { fmtDateTime: String };
  ctx.trackOnce = () => {};
  const widths = [];
  for (const id of ['loanChart', 'yieldChart']) {
    $(id).parentElement = { clientWidth: 320 };
    $(id).getContext = () => new Proxy({}, { get: (_, k) => (k === 'measureText' ? () => ({ width: 40 }) : k === 'clearRect' ? (x, y, w) => widths.push(w) : () => {}), set: () => true });
  }
  const view = createToolsView(ctx);
  view.bind();
  view.resetSimulators();
  submit($, 'loanForm');
  assert.deepEqual(widths, [320]);
  $('loanChart').parentElement.clientWidth = 0; // en otra vista: cambiar de tema o girar el móvil no lo toca
  view.render();
  assert.deepEqual(widths, [320]);
  $('loanChart').parentElement.clientWidth = 600; // al volver, con el ancho de ahora
  view.render();
  assert.deepEqual(widths, [320, 600]);
});
