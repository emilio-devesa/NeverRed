// Gráficos de la 2.14.3: cálculos puros (céntimos exactos, fechas sin zona
// horaria) y marcado accesible de los gráficos nuevos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
// js/core/nr.mjs lee la lógica de globalThis.NR, como en el navegador.
const NR = globalThis.NR = createRequire(import.meta.url)('../../lib/contabilidad.js');
const { columnsSVG, heatLevels, heatmapSVG, hbarsHTML, topRows, waterfallHTML, weekTotals } = await import('../../js/ui/charts.mjs');
const { chartWidth } = await import('../../js/core/util.mjs');
const { fmtPct } = await import('../../js/core/format.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');

const read = f => fs.readFileSync(new URL('../../' + f, import.meta.url), 'utf8');
const HTML = read('index.html');
const CSS = read('styles.css');

const ACC = [
  { id: 'banco', type: 'Activo' }, { id: 'tarjeta', type: 'Pasivo' },
  { id: 'sueldo', type: 'Ingreso' }, { id: 'comida', type: 'Gasto' }, { id: 'ocio', type: 'Gasto' },
];
const E = [
  { date: '2026-12-01', lines: [{ accountId: 'banco', debit: 1000.1 }, { accountId: 'sueldo', credit: 1000.1 }] },
  { date: '2026-12-03', lines: [{ accountId: 'comida', debit: 0.1 }, { accountId: 'ocio', debit: 0.2 }, { accountId: 'banco', credit: 0.3 }] },
  // Devolución: resta gasto.
  { date: '2026-12-03', lines: [{ accountId: 'banco', debit: 0.05 }, { accountId: 'comida', credit: 0.05 }] },
  { date: '2026-11-30', lines: [{ accountId: 'comida', debit: 5 }, { accountId: 'tarjeta', credit: 5 }] },
];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = n => n.toFixed(2) + ' €';

test('monthFlow: ingresos, gastos y resultado del mes en céntimos exactos', () => {
  assert.deepEqual(NR.monthFlow(ACC, E, '2026-12'), { income: 1000.1, expense: 0.25, result: 999.85 });
  assert.deepEqual(NR.monthFlow(ACC, E, '2026-11'), { income: 0, expense: 5, result: -5 });
  assert.deepEqual(NR.monthFlow(ACC, E, '2026-10'), { income: 0, expense: 0, result: 0 });
});

test('savingsRate: un decimal y sin tasa cuando no hay ingresos', () => {
  assert.equal(NR.savingsRate(1000, 585), 41.5);
  assert.equal(NR.savingsRate(1000, 1500), -50);
  assert.equal(NR.savingsRate(0, 10), null);
  assert.equal(NR.savingsRate(-5, 0), null);
  assert.equal(NR.savingsRate(0.3, 0.1), 66.7);
  assert.equal(fmtPct(41.5), '41,5\u00a0%');
  assert.equal(fmtPct(74.19354), '74,2\u00a0%');
});

test('dailySpend: gasto neto por día, en el rango y sin días a cero', () => {
  assert.deepEqual(NR.dailySpend(ACC, E, '2026-11-01', '2026-12-31'), { '2026-12-03': 0.25, '2026-11-30': 5 });
  assert.deepEqual(NR.dailySpend(ACC, E, '2026-12-01', '2026-12-02'), {});
  const zero = [{ date: '2026-12-05', lines: [{ accountId: 'comida', debit: 3 }, { accountId: 'comida', credit: 3 }] }];
  assert.deepEqual(NR.dailySpend(ACC, zero, '2026-12-01', '2026-12-31'), {});
});

test('monthPace: parte del mes pasada, con bisiestos y meses fuera de rango', () => {
  assert.equal(NR.monthPace('2026-12', '2026-12-31'), 1);
  assert.equal(NR.monthPace('2026-12', '2026-12-01'), 1 / 31);
  assert.equal(NR.monthPace('2024-02', '2024-02-29'), 1);
  assert.equal(NR.monthPace('2026-02', '2026-02-14'), 0.5);
  assert.equal(NR.monthPace('2026-11', '2026-12-01'), 1);
  assert.equal(NR.monthPace('2027-01', '2026-12-31'), 0);
});

test('accountSeries: saldo diario con arrastre previo y signo de su naturaleza', () => {
  const b = NR.accountSeries(E, 'banco', 'Activo', 5, '2026-12-03');
  assert.deepEqual(b.dates, ['2026-11-29', '2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03']);
  assert.deepEqual(b.points, [0, 0, 1000.1, 1000.1, 999.85]);
  // Pasivo: + es lo que se debe.
  assert.deepEqual(NR.accountSeries(E, 'tarjeta', 'Pasivo', 2, '2026-12-01').points, [5, 5]);
  // El 1 de marzo tras un febrero no bisiesto: sin saltos de zona horaria.
  assert.deepEqual(NR.accountSeries([], 'banco', 'Activo', 2, '2026-03-01').dates, ['2026-02-28', '2026-03-01']);
});

test('topRows agrupa lo que sobra en «Otros» sin perder importe', () => {
  const rows = [5, 4, 3, 2, 1].map((v, i) => ({ name: 'c' + i, value: v, avg: null }));
  const t = topRows(rows, 3);
  assert.equal(t.length, 3);
  assert.equal(t[2].name, 'Otros (3)');
  assert.equal(t[2].value, 6);
  assert.ok(t[2].other);
  assert.equal(topRows(rows, 5), rows);
});

test('barras horizontales: nombre e importe en texto, sin estilos inline (CSP)', () => {
  const html = hbarsHTML([{ name: 'Alquiler <casa>', value: 850, avg: 800 }, { name: 'Ocio', value: 150, avg: null }],
    { esc, fmt, total: 1000, avgLabel: 'Media' });
  assert.match(html, /<span class="hbar-name" title="Alquiler &lt;casa&gt;">Alquiler &lt;casa&gt;</, 'U-49: cortado, el nombre se lee entero');
  assert.match(html, /850\.00 € <span class="muted small">85 %<\/span>/);
  assert.match(html, /data-w="100"/);
  assert.match(html, /class="hbar-avg" data-l="94\.1"/);
  assert.doesNotMatch(html, /style=/);
});

test('cascada: cada gasto baja desde lo que quedaba y el total sale de cero', () => {
  const html = waterfallHTML([
    { name: 'Ingresos', from: 0, to: 1000, kind: 'in' },
    { name: 'Alquiler', from: 1000, to: 400, kind: 'out' },
    { name: 'Ahorro', from: 0, to: 400, kind: 'total' },
  ], { esc, fmt });
  assert.match(html, /wf-in[\s\S]*data-l="0" data-w="100"/);
  assert.match(html, /<span class="hbar-name" title="Alquiler">/);
  assert.match(html, /wf-out[\s\S]*data-l="40" data-w="60"[\s\S]*-600\.00 €/);
  assert.match(html, /wf-total[\s\S]*data-l="0" data-w="40"[\s\S]*400\.00 €/);
  // Con déficit, el cero se marca y el total va rayado (no solo por color).
  const neg = waterfallHTML([{ name: 'Ingresos', from: 0, to: 100, kind: 'in' },
    { name: 'Gasto', from: 100, to: -50, kind: 'out' }, { name: 'Déficit', from: 0, to: -50, kind: 'total' }], { esc, fmt });
  assert.match(neg, /wf-zero/);
  assert.match(neg, /wf-total neg/);
  assert.match(CSS, /\.waterfall \.wf-total\.neg \.hbar-fill \{ background: repeating-linear-gradient/);
});

test('calendario: niveles por cuartiles, nombre accesible y cada día con su título', () => {
  const lv = heatLevels([1, 2, 3, 4, 100]);
  assert.equal(lv(0), 0);
  assert.equal(lv(1), 1);
  assert.equal(lv(100), 4);
  assert.equal(heatLevels([])(5), 0);
  const { svg } = heatmapSVG({ '2026-12-23': 12.5 }, { end: '2026-12-23', weeks: 2, width: 300, esc, fmt,
    dateLabel: d => d, color: '#d95926' });
  assert.match(svg, /^<svg class="heatmap"[^>]*role="img"[^>]*aria-label="Gasto de cada día en las últimas 2 semanas"/);
  assert.match(svg, /<title>2026-12-23 · 12\.50 €<\/title>/);
  // 2026-12-23 es miércoles: la última semana se corta en ese día.
  assert.doesNotMatch(svg, /2026-12-24/);
  assert.equal((svg.match(/<rect/g) || []).length, 7 + 3);
  // Lunes, miércoles, viernes y domingo; en gallego, con los suyos (D-142).
  const days = () => [...heatmapSVG({}, { end: '2026-12-23', weeks: 1, width: 300, esc, fmt, dateLabel: d => d, color: '#d95926' })
    .svg.matchAll(/<text x="0"[^>]*>(.)<\/text>/g)].map(m => m[1]).join('');
  assert.equal(days(), 'LXVD');
  useTable('gl', {});
  assert.equal(days(), 'LMVD');
  useTable('es', null);
});

test('columnas: un solo eje, unidad en las marcas y meses sin dato sin barra', () => {
  const svg = columnsSVG([{ label: 'Nov', value: null }, { label: 'Dic', value: 40 }],
    { width: 300, color: '#3987e5', esc, fmt: v => (v === null ? 'sin ingresos' : v + ' %'), label: 'Tasa', unit: ' %' });
  assert.match(svg, /role="img" aria-label="Tasa"/);
  assert.match(svg, /0 %<\/text>/);
  assert.equal((svg.match(/<rect/g) || []).length, 1);
  assert.match(svg, /<title>Dic · 40 %<\/title>/);
});

test('A7: el ancho lógico de un gráfico es el de su hueco, con mínimo y máximo', () => {
  assert.equal(chartWidth({ clientWidth: 340 }), 340);
  assert.equal(chartWidth({ clientWidth: 1200 }), 640);
  assert.equal(chartWidth({ clientWidth: 120 }), 300);
  assert.equal(chartWidth({ clientWidth: 0 }), 640);
  assert.equal(chartWidth(null, 600), 600);
});

test('Inicio: saludo y accesos, avisos debajo, indicadores con su cambio mensual y asientos con debe y haber', () => {
  const view = HTML.slice(HTML.indexOf('<section id="view-inicio"'), HTML.indexOf('<!-- CONTABILIDAD'));
  const hero = view.slice(view.indexOf('<div class="hero">'), view.indexOf('<div class="home-alerts">'));
  assert.match(hero, /<h2>Hola, <span id="userName">/);
  for (const id of ['btnNewEntry', 'btnQuickIncome', 'btnQuickExpense', 'btnQuickTransfer']) assert.match(hero, new RegExp(`id="${id}"`), id);
  // Orden: saludo, avisos (copia y presupuestos), indicadores.
  const order = ['<div class="hero">', '<div class="home-alerts">', 'id="backupCard"', 'id="budgetAlertsCard"', '<div class="kpis">'].map(x => view.indexOf(x));
  assert.ok(order.every((v, i) => v >= 0 && (i === 0 || v > order[i - 1])), String(order));
  for (const id of ['kpiNet', 'kpiAssets', 'kpiLiab', 'kpiResult']) {
    assert.match(view, new RegExp(`id="${id}"[^]*?id="${id}Delta"`), id);
  }
  assert.equal(HTML.split('class="kpis"').length, 2);
  // Los avisos no ocupan todo el ancho: columnas de al menos 320 px.
  assert.match(CSS, /\.home-alerts \{ display: grid; grid-template-columns: repeat\(auto-fill, minmax\(min\(100%, 320px\), 1fr\)\);/);
  assert.match(CSS, /\.home-alerts:not\(:has\(> \.card:not\(\[hidden\]\)\)\) \{ display: none; \}/);
  assert.match(view, /id="spendBox"/);
  assert.match(view, /id="savingsRate"/);
  // Últimos asientos a media anchura, junto a la ecuación.
  assert.match(view, /<div class="grid-2 top">\s*<div class="card">\s*<div class="card-head"><h3>Últimos asientos<\/h3>[^]*?<div id="recentList" class="recent-list"><\/div>\s*<\/div>\s*<div class="card explainer">/);
  const dash = read('js/views/dashboard.mjs');
  assert.match(dash, /<button class="btn ghost small" type="button" data-edit="\$\{ctx\.esc\(e\.id\)\}" aria-label=/);
  assert.match(dash, /<table class="entry-lines"/);
  assert.match(dash, /t\('Debe'\)[^]*t\('Haber'\)/);
  // Las flechas van con palabras: el color no dice si el cambio es bueno.
  assert.match(dash, /`<span aria-hidden="true">\$\{arrow\}<\/span> \$\{ctx\.esc\(text\)\}`/);
  assert.match(dash, /`\$\{ctx\.fmt\(d\)\} \$\{words\[0\]\}`/);
  assert.match(read('js/views/journal.mjs'), /ev\.target\.closest\('\[data-edit\]'\)/);
});

test('Informes, Mayor, Presupuestos y simuladores: los gráficos nuevos y su alternativa en texto', () => {
  for (const id of ['waterfallBox', 'savingsBox', 'heatBox', 'mayorChart']) assert.match(HTML, new RegExp(`id="${id}"`), id);
  const rep = read('js/views/reports.mjs');
  for (const label of ['Del ingreso al ahorro', 'Tasa de ahorro mensual', 'Días de más gasto']) {
    // Desde 2.15.0 el nombre pasa por t(): sigue en el código, en español.
    assert.match(rep, new RegExp(`aria-label="\\$\\{t\\('${label}'\\)\\}"`), label);
  }
  // A8: con un solo pasivo no se dibuja el total encima de la misma línea.
  assert.match(rep, /const single = type === 'Pasivo' && full\.series\.length === 1;/);
  assert.match(rep, /if \(data\.total\) lines\.push\(/);
  const acc = read('js/views/accounts.mjs');
  assert.match(acc, /class="budget-pace" data-l="\$\{pace\}"/);
  assert.match(acc, /level === 'none'\s*\? '<span class="budget-bar none" aria-hidden="true"><\/span>'/);
  assert.match(acc, /Supone un gasto repartido por igual/);
  assert.match(read('js/views/ledger.mjs'), /function busiest\(\)/);
  // A5 y A6: datos y resultados en dos columnas; Calcular deja de ser el botón principal.
  for (const p of ['loan', 'yield']) {
    const sec = HTML.slice(HTML.indexOf(`<form id="${p}Form"`) - 200, HTML.indexOf(`id="${p}Table"`));
    assert.match(sec, /<div class="sim-layout">\s*<div class="sim-form">\s*<form/);
    // 9: los resultados se pueden recorrer con el teclado si desbordan su columna.
    assert.match(sec, /<div class="sim-out" tabindex="0" role="region" aria-label="Resultados del (?:préstamo|rendimiento)">\s*<p class="error" id="\w+Error"/);
  }
  assert.match(HTML, /<button class="btn" id="btnLoanCalc" type="submit">Calcular<\/button>/);
  assert.match(HTML, /<button class="btn" id="btnYieldCalc" type="submit">Calcular<\/button>/);
  assert.match(CSS, /@media \(max-width: 1000px\) \{\s*\.sim-layout \{ grid-template-columns: minmax\(0, 1fr\);/);
  // El módulo nuevo va en la carcasa sin conexión.
  const sw = read('sw.js');
  assert.match(sw, /'js\/ui\/charts\.mjs'/);
  assert.match(sw, /'\/js\/ui\/charts\.mjs'/);
});

test('2: un mes a medias se compara con el anterior hasta el mismo día', () => {
  const acc = [{ id: 'g', type: 'Gasto' }, { id: 'i', type: 'Ingreso' }, { id: 'b', type: 'Activo' }];
  const e = [
    { date: '2026-11-05', lines: [{ accountId: 'g', debit: 10 }, { accountId: 'b', credit: 10 }] },
    { date: '2026-11-25', lines: [{ accountId: 'g', debit: 90 }, { accountId: 'b', credit: 90 }] },
    { date: '2026-11-30', lines: [{ accountId: 'b', debit: 0.1 }, { accountId: 'i', credit: 0.1 }] },
  ];
  assert.equal(NR.monthFlow(acc, e, '2026-11', 23).expense, 10);
  assert.equal(NR.monthFlow(acc, e, '2026-11').expense, 100);
  assert.deepEqual(NR.monthlySpend(acc, e, '2026-11', 5), { g: 10 });
  // El 31 de diciembre cuenta noviembre entero (no tiene 31).
  assert.deepEqual(NR.monthFlow(acc, e, '2026-11', 31), NR.monthFlow(acc, e, '2026-11'));
  const dash = read('js/views/dashboard.mjs');
  assert.match(dash, /NR\.monthFlow\(ctx\.state\.accounts, ctx\.state\.entries, pm, day\)\.result/);
  assert.match(dash, /NR\.monthlySpend\(ctx\.state\.accounts, ctx\.state\.entries, NR\.addMonths\(ym, -k\), day\)/);
  // 3: Inicio ya no suma importes con decimales.
  assert.doesNotMatch(dash, /Number\(l\.(?:credit|debit)\)/);
  assert.equal(NR.monthShort('2026-12'), 'dic');
});

test('5: calendario con lectura al tocar un día y tabla por semanas en céntimos', () => {
  const w = weekTotals({ '2026-12-21': 0.1, '2026-12-23': 0.2, '2026-12-14': 5 }, '2026-12-23', 2);
  assert.deepEqual(w, [{ monday: '2026-12-21', total: 0.3, days: 2 }, { monday: '2026-12-14', total: 5, days: 1 }]);
  const { svg } = heatmapSVG({}, { end: '2026-12-23', weeks: 1, width: 300, esc, fmt, dateLabel: d => d, color: '#d95926' });
  assert.match(svg, /<rect class="day" data-d="2026-12-21"/);
  const rep = read('js/views/reports.mjs');
  assert.match(rep, /id="heatReadout"/);
  assert.match(rep, /aria-label="\$\{t\('Gasto por semanas'\)\}"/);
  assert.match(rep, /box\.querySelector\('svg'\)\.addEventListener\('click', say\)/);
  // El Mayor reutiliza la lectura de Informes.
  assert.match(read('js/views/ledger.mjs'), /ctx\.views\.reports\.bindReadout\(box, document\.getElementById\('mayorReadout'\)/);
});

test('6, 7, 9 y 15: Mayor solo en balance, cascada con su mes y resultados enfocables', () => {
  const led = read('js/views/ledger.mjs');
  assert.match(led, /acc\.type !== 'Activo' && acc\.type !== 'Pasivo'/);
  assert.equal(led.split('busiest()').length, 3, 'busiest() se llama una sola vez (más su definición)');
  for (const id of ['wfPrev', 'wfNext', 'wfToday']) assert.match(HTML, new RegExp(`id="${id}"`));
  const rep = read('js/views/reports.mjs');
  assert.match(rep, /renderWaterfall\(wfMonth\)/);
  assert.doesNotMatch(HTML, /Sigue el mes de la vista mensual/);
  assert.match(CSS, /\.sim-out:focus-visible \{ outline:/);
  // El hueco del gráfico del Mayor no se oculta vacío: se mide para dibujarlo.
  assert.doesNotMatch(CSS, /\.mayor-chart:empty \{ display: none; \}/);
});

test('1, 4, 8, 10, 14 y 17: contraste, móvil, flechas, repintado y pestañas', () => {
  assert.match(CSS, /\.budget-pace \{[^}]*background: #0e1116; box-shadow: 0 0 0 1px #fff;/);
  assert.match(CSS, /\.budget-bar\.none \{ display: none; \}/);
  assert.match(read('js/views/dashboard.mjs'), /<span aria-hidden="true">\$\{arrow\}<\/span>/);
  // 10: al cambiar el tema o el ancho se repintan los gráficos, sin rehacer la vista (D-140 y D-141).
  const app = read('app.js');
  const drawing = fs.readdirSync(new URL('../../js/views/', import.meta.url)).sort().filter(f => /chartWidth\(|themeColor\(/.test(read('js/views/' + f)));
  assert.deepEqual(drawing, ['dashboard.mjs', 'ledger.mjs', 'reports.mjs', 'tools.mjs']);
  for (const view of drawing.map(f => f.replace('.mjs', ''))) {
    assert.ok(app.includes(`() => ctx.views.${view}.render(), () => ctx.views.${view}.repaintCharts());`), view);
  }
  assert.equal(app.split('nav.repaintCharts()').length, 3, 'con el tema y con el ancho');
  assert.match(read('js/core/util.mjs'), /el\.style\.opacity = el\.dataset\.o;/);
  assert.doesNotMatch(read('js/views/reports.mjs'), /\.style\.opacity/);
  assert.match(CSS, /\.tabs\.more-right \{ mask-image:/);
  assert.match(read('js/ui/nav.mjs'), /bar\.classList\.toggle\('more-right'/);
  // 11: sin exportaciones que nadie usa.
  assert.doesNotMatch(read('js/views/journal.mjs'), /render, bind, entryCard/);
  assert.doesNotMatch(read('js/views/dashboard.mjs'), /return \{[^}]*drawChart/);
  // 12: los nombres de los meses salen de un solo sitio.
  for (const f of ['js/views/dashboard.mjs', 'js/views/reports.mjs', 'js/views/tools.mjs', 'js/ui/charts.mjs']) {
    assert.doesNotMatch(read(f), /'ene', 'feb'|'enero', 'febrero'/, f);
  }
});
