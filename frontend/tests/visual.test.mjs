// Revisión visual de la 2.13.1 (U-20 a U-24): escalas, miles, Diario,
// Cuentas, cabecera y textos. El DOM de pruebas no interpreta el HTML, así que
// la maquetación se comprueba sobre el marcado y la hoja de estilos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { installDom, makeCtx, account, line, submit } from './fake-dom.mjs';

const { niceTicks, monthStarts } = await import('../../js/core/util.mjs');
const { CURRENCIES } = await import('../../js/core/constants.mjs');
const { currencyOptions, fmtNum, fmtTick, createFormat, personName } = await import('../../js/core/format.mjs');
const { createJournalView } = await import('../../js/views/journal.mjs');
const { createAccountsView } = await import('../../js/views/accounts.mjs');
const read = name => fs.readFileSync(new URL('../../' + name, import.meta.url), 'utf8');
const CSS = read('styles.css');
const HTML = read('index.html');

test('U-21: las escalas usan valores redondos que cubren los datos', () => {
  for (const [lo, hi] of [[0, 12750.93], [41.58, 52.47], [105.03, 131.97], [0, 317.63], [-200, 800], [5, 5], [0.12, 0.19]]) {
    const s = niceTicks(lo, hi, 4);
    assert.ok(s.lo <= Math.min(lo, hi) && s.hi >= Math.max(lo, hi), `${lo}..${hi} queda fuera de ${s.lo}..${s.hi}`);
    assert.ok(s.ticks.length >= 2 && s.ticks.length <= 7, `${lo}..${hi}: ${s.ticks.length} marcas`);
    const mantissa = s.step / 10 ** Math.floor(Math.log10(s.step));
    assert.ok([1, 2, 2.5, 5].some(m => Math.abs(m - mantissa) < 1e-9), `paso ${s.step}`);
    for (const v of s.ticks) assert.equal(Number(fmtTick(v, s.decimals).replace(/\./g, '').replace(',', '.')), v);
  }
  assert.deepEqual(niceTicks(0, 12750.93).ticks, [0, 5000, 10000, 15000]);
  assert.equal(fmtTick(10000), '10.000');
  assert.deepEqual(niceTicks(NaN, Infinity).ticks.length > 1, true);
});

test('Presupuesto superado: rayas además del rojo, para no depender del color', () => {
  assert.match(CSS, /\.budget-bar \.fill\.over \{ background: repeating-linear-gradient\(135deg, var\(--red\) [^)]*var\(--red-bg\)[^)]*\); \}/);
  assert.match(CSS, /\.budget-bar \.fill\.warn \{ background: var\(--warn\); \}/);
});

test('U-21: el primer mes no pisa al segundo en el eje', () => {
  const dates = ['2026-06-30', '2026-07-01', '2026-07-02', '2026-08-01'];
  assert.deepEqual(monthStarts(dates), [1, 3]);
  const long = [...Array(20)].map((_, i) => `2026-06-${String(i + 1).padStart(2, '0')}`).concat('2026-07-01');
  assert.deepEqual(monthStarts(long), [0, 20]);
});

test('U-21: los gráficos solo marcan el último punto y el que está bajo el puntero', () => {
  assert.match(CSS, /circle\.pt \{ cursor: pointer; opacity: 0; \}/);
  assert.match(CSS, /circle\.pt\.last, circle\.pt:hover \{ opacity: 1; \}/);
  for (const name of ['js/views/reports.mjs', 'js/views/tools.mjs']) {
    const src = read(name);
    assert.match(src, /niceTicks\(/, `${name} sin escala redonda`);
    assert.match(src, /class="pt last"|' last'/, `${name} sin último punto`);
    assert.doesNotMatch(src, /\(hi - lo\) \* g\) \/ 3/, `${name} sigue dividiendo en tercios`);
  }
  assert.match(read('js/views/dashboard.mjs'), /niceTicks\(0,/, 'el gráfico de inicio no tiene escala');
});

test('U-21: los miles se separan también con cuatro cifras', () => {
  assert.equal(fmtNum(1016.54), '1.016,54');
  assert.equal(fmtNum(9635.1), '9.635,10');
  assert.equal(fmtNum(11317.47), '11.317,47');
  assert.equal(fmtNum(-4300), '-4.300,00');
  assert.equal(fmtNum(999.5), '999,50');
  assert.match(createFormat(() => 'EUR').fmt(4300), /^4\.300,00\s€$/);
});

test('U-42: ninguna divisa esconde céntimos que el libro sí guarda', () => {
  const fmt = code => { const { fmt: f } = createFormat(() => code); return n => f(n).replace(/\s/g, ' '); };
  assert.equal(fmt('JPY')(1234.5), '1.234,50 JPY');
  assert.equal(fmt('JPY')(0.05), '0,05 JPY');
  assert.equal(fmt('JPY')(1000), '1.000 JPY', 'sin céntimos, como se escribe el yen');
  assert.equal(fmt('EUR')(1000), '1.000,00 €');
  for (const code of CURRENCIES) assert.match(fmt(code)(1234.56), /^1\.234,56 /, code);
  assert.equal(fmt('XXXX')(12), '12.00', 'un código imposible no rompe la página');
});

test('U-42: el selector tiene las divisas en uso y siempre la del libro', () => {
  const codes = html => [...html.matchAll(/<option value="([^"]*)"( selected)?>/g)].map(m => m[1] + (m[2] ? '*' : ''));
  const list = codes(currencyOptions('EUR'));
  for (const code of ['EUR*', 'USD', 'GBP', 'MXN', 'JPY', 'CNY', 'RUB', 'BRL', 'CHF', 'ARS']) assert.ok(list.includes(code), code);
  for (const code of ['BHD', 'IQD', 'JOD', 'KWD', 'LYD', 'OMR', 'TND']) assert.ok(!list.includes(code), `${code} usa tres decimales y el libro guarda dos`);
  assert.deepEqual(list, [...list].sort());
  assert.equal(new Set(list).size, list.length);
  assert.match(currencyOptions('MXN'), /<option value="MXN" selected>MXN · peso mexicano<\/option>/);
  assert.ok(codes(currencyOptions('KWD')).includes('KWD*'), 'el selector elegiría otra');
  assert.match(currencyOptions('"><b>'), /value="&quot;&gt;&lt;b&gt;" selected/);
});

test('U-49: las fechas con hora llevan el año', () => {
  assert.match(createFormat(() => 'EUR').fmtDateTime(new Date(2024, 0, 5, 9, 3)), /^05\/01\/2024, 0?9:03$/);
});

test('U-33: «contable» es el nombre de quien no ha dado ninguno', () => {
  assert.deepEqual(['', null, 'contable', 'Ana'].map(personName), ['contable', 'contable', 'contable', 'Ana']);
});

test('U-20: los importes de cada asiento van en columnas fijas con cabecera', () => {
  const { $ } = installDom();
  const ctx = makeCtx({
    accounts: [account('a', 'Activo'), account('g', 'Gasto')],
    entries: [{ id: 'e1', n: 1, date: '2026-12-01', desc: 'Compra', lines: [line('g', 12.5, 0), line('a', 0, 12.5)] }],
  });
  ctx.state.entries[0].date = ctx.todayISO();
  createJournalView(ctx).render();
  const html = $('diarioList').innerHTML;
  assert.match(html, /<colgroup><col \/><col class="amt" \/><col class="amt" \/><\/colgroup>/);
  assert.match(html, /<th scope="col" class="num">Debe<\/th><th scope="col" class="num">Haber<\/th>/);
  // Solo se ensancha la columna de un importe que no cabe (U-60); que en lo corriente
  // quedan alineadas de un asiento a otro lo mide la prueba en el navegador.
  assert.match(CSS, /\.entry-lines col\.amt \{ width: 9\.5em; \}/);
});

test('U-22: el asiento vacío no se abre con errores; al guardar sí avisa', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: [account('a', 'Activo'), account('b', 'Gasto')] });
  createJournalView(ctx).bind();
  $('btnNewEntry').click();
  assert.equal($('entryError').textContent, '', 'el formulario recién abierto ya muestra un error');
  submit($, 'entryForm');
  assert.match($('entryError').textContent, /descripción/);
});

test('U-24: las acciones del asiento flotan con ratón y siguen a la vista en táctil', () => {
  const block = CSS.slice(CSS.indexOf('@media (hover: hover) and (pointer: fine)'));
  assert.match(block, /\.entry \.entry-actions \{\s*position: absolute;/);
  assert.match(block, /\.entry:hover \.entry-actions, \.entry:focus-within \.entry-actions \{ opacity: 1; pointer-events: auto; \}/);
  assert.doesNotMatch(CSS.slice(0, CSS.indexOf('@media (hover: hover)')), /\.entry-actions \{[^}]*opacity: 0/);
});

test('U-24: los botones de las cuentas son botones del tema y no se salen de la fila', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: [account('a', 'Activo', { name: 'Comida y supermercado' })] });
  createAccountsView(ctx).render();
  const html = $('accountsList').innerHTML;
  assert.match(html, /<button class="btn ghost small icon" type="button" data-acc-edit="a" title="Editar" aria-label="Editar Comida y supermercado">/);
  assert.match(html, /<span class="name">Comida y supermercado<\/span>/);
  assert.doesNotMatch(html, /<button data-acc/);
  assert.match(CSS, /\.acc-row \.name \{ flex: 1; min-width: 0;/);
  assert.match(CSS, /\.acc-actions \{ display: inline-flex; gap: 6px; flex-shrink: 0; \}/);
});

const accountMenu = () => HTML.slice(HTML.indexOf('<details class="menu" id="accountMenu">'),
  HTML.indexOf('</details>', HTML.indexOf('id="accountMenu"')));
const menuGroup = (menu, label) => {
  const start = menu.indexOf(`aria-labelledby="${label}"`);
  return menu.slice(start, menu.indexOf('</div>', start));
};

test('U-23: Exportar, Importar e Historial van en el grupo Datos del menú «Tu cuenta»', () => {
  const menu = accountMenu();
  const data = menuGroup(menu, 'menuDataLabel');
  assert.deepEqual([...data.matchAll(/<button id="([^"]+)"/g)].map(m => m[1]), ['btnExport', 'btnImport', 'btnHistory', 'btnCopies']);
  assert.match(data, /<p class="menu-label" id="menuDataLabel">Datos<\/p>/);
  const account = menuGroup(menu, 'menuAccountLabel');
  assert.deepEqual([...account.matchAll(/id="(btn[^"]+)"/g)].map(m => m[1]), ['btnRename', 'btnEmail', 'btnPassword', 'btnFactor', 'btnSessions', 'btnTelemetry', 'btnAdmin']);
  assert.match(menu, /<summary class="btn ghost"/);
  // Se cierra al elegir, al pulsar fuera y con Escape, y el foco vuelve al botón.
  const nav = read('js/ui/nav.mjs');
  assert.match(nav, /function bindMenus\(\)/);
  assert.match(nav, /b\.addEventListener\('click', \(\) => \{ menu\.open = false; \}\)/);
  assert.match(nav, /ev\.key !== 'Escape' \|\| !menu\.open[\s\S]*?menu\.querySelector\('summary'\)\.focus\(\)/);
  assert.match(nav, /if \(menu\.open && !menu\.contains\(ev\.target\)\) menu\.open = false/);
  // Al cerrar un diálogo abierto desde el menú, el foco vuelve a «Tu cuenta».
  assert.match(read('js/ui/dialogs.mjs'), /back\.closest\('details'\)/);
  assert.match(CSS, /\.tabs \{ order: 3; flex-wrap: nowrap; overflow-x: auto;/);
  // En el móvil el menú no se sale de la pantalla.
  assert.match(CSS, /#accountMenu \.menu-list \{ min-width: 230px; max-width: min\(320px, calc\(100vw - 28px\)\); \}/);
  // Con ratón, opciones más bajas: «Salir» se ve sin deslizar el menú en un portátil.
  assert.match(CSS, /@media \(pointer: fine\) \{ \.menu-list \.btn \{ padding-block: 6px; \} \}/);
  // Y en dos columnas: «Cuenta» a un lado, «Datos» y lo que borra al otro (el e2e mira que quepa).
  assert.match(CSS, /@media \(min-width: 1001px\) \{\s*#accountMenu \.menu-list \{ display: grid; grid-template: repeat\(3, auto\) 1fr auto \/ repeat\(2, 250px\);/);
});

test('U-23: filtros con etiqueta, acciones peligrosas aparte y aviso en lista', () => {
  assert.match(HTML, /<label class="inline-field">Desde <input id="filterFrom" type="date" \/><\/label>/);
  assert.match(HTML, /<label class="inline-field">Hasta <input id="filterTo" type="date" \/><\/label>/);
  assert.match(CSS, /\.toolbar-row input\[type="search"\] \{ flex: 1 1 16rem; min-width: 12rem; \}/);
  // Las que borran datos van en su propio grupo, con nombre, en rojo, separadas
  // por una línea y después de todo lo demás: solo les sigue «Salir».
  const menu = accountMenu();
  const danger = menuGroup(menu, 'menuDangerLabel');
  assert.match(menu, /<div class="menu-group menu-danger" role="group" aria-labelledby="menuDangerLabel">\s*<p class="menu-label" id="menuDangerLabel">Acciones que borran datos<\/p>/);
  assert.deepEqual([...danger.matchAll(/<button class="btn ghost risky" id="([^"]+)"/g)].map(m => m[1]), ['btnWipe', 'btnDeleteAccount']);
  const after = menu.slice(menu.indexOf('menuDangerLabel'));
  assert.ok(menu.indexOf('menuDataLabel') < menu.indexOf('menuDangerLabel') && menu.indexOf('menuAccountLabel') < menu.indexOf('menuDataLabel'));
  assert.deepEqual([...after.matchAll(/<button[^>]*id="([^"]+)"/g)].map(m => m[1]), ['btnWipe', 'btnDeleteAccount', 'btnLogout']);
  for (const id of ['btnRename', 'btnPassword', 'btnSessions', 'btnTelemetry', 'btnExport', 'btnImport', 'btnHistory']) {
    assert.ok(!danger.includes(`id="${id}"`), `${id} no es peligrosa`);
  }
  assert.match(CSS, /\.btn\.risky \{ color: var\(--red-text\); \}/);
  assert.match(CSS, /\.menu-group \{[^}]*border-top: 1px solid var\(--line\);/);
  // Ninguna acción queda repetida fuera del menú (p. ej. en el pie).
  for (const id of ['btnWipe', 'btnDeleteAccount', 'btnRename', 'btnExport', 'btnLogout']) {
    assert.equal(HTML.split(`id="${id}"`).length, 2, id);
  }
  const consent = HTML.slice(HTML.indexOf('id="consentHelp"'), HTML.indexOf('id="btnConsentNo"'));
  assert.equal((consent.match(/<li>/g) || []).length, 7);
  for (const text of ['Nunca importes, textos, nombres ni correos.', 'identificador aleatorio y fijo', 'ahora se envían más datos', 'el idioma de la interfaz y el país aproximado']) {
    assert.ok(consent.includes(text), text);
  }
  assert.match(CSS, /\.month-nav \.btn:disabled \{ color: var\(--muted\); opacity: \.55;/);
});

test('U-23: la pantalla de acceso no pide registrarse en la pestaña de entrar', () => {
  const src = read('js/auth.mjs');
  assert.doesNotMatch(src, /'Regístrate con tu correo y una contraseña para empezar\.'/);
  assert.match(src, /crea una cuenta en «Registrarse»/);
});

test('Inicio: avisos de copia y de presupuesto bajo los accesos y la ecuación dentro de la explicación de la doble partida', () => {
  const view = HTML.slice(HTML.indexOf('<section id="view-inicio"'), HTML.indexOf('<!-- CONTABILIDAD'));
  assert.doesNotMatch(view, /Cada euro tiene dos caras/);
  // Debajo del saludo y los accesos: la copia de seguridad y después los presupuestos.
  assert.ok(view.indexOf('<div class="home-alerts">') > view.indexOf('quick-actions'), 'los avisos van después de los accesos');
  const alerts = view.slice(view.indexOf('<div class="home-alerts">'), view.indexOf('<div class="kpis">'));
  assert.match(alerts, /^<div class="home-alerts">\s*<div class="card" id="backupCard" hidden>[\s\S]*Copia de seguridad[\s\S]*id="btnBackupNow"[\s\S]*<\/div>\s*<div class="card" id="budgetAlertsCard" hidden>[\s\S]*Presupuestos al límite[\s\S]*id="budgetAlerts"/);
  assert.equal(HTML.split('id="backupCard"').length, 2, 'la copia de seguridad está una sola vez');
  assert.doesNotMatch(view, /class="equation card"/);
  const explainer = view.slice(view.indexOf('<div class="card explainer">'));
  assert.match(explainer, /<h3>Ecuación fundamental y doble partida<\/h3>\s*<p class="formula">Activo = Pasivo \+ Patrimonio \+ \(Ingresos − Gastos\)<\/p>\s*<p id="equationStatus" class="muted">—<\/p>/);
  assert.match(explainer, /<ol>[\s\S]*Regla de oro/);
  // Sin ningún aviso visible, la fila de avisos no deja un hueco.
  assert.match(CSS, /\.home-alerts:not\(:has\(> \.card:not\(\[hidden\]\)\)\) \{ display: none; \}/);
  assert.equal(HTML.split('id="equationStatus"').length, 2);
});
