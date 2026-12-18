// Revisión visual de la 2.13.1 (U-20 a U-24): escalas, miles, Diario,
// Cuentas, cabecera y textos. El DOM de pruebas no interpreta el HTML, así que
// la maquetación se comprueba sobre el marcado y la hoja de estilos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { installDom, makeCtx, account, line } from './fake-dom.mjs';

const { niceTicks, monthStarts } = await import('../../js/core/util.mjs');
const { fmtNum, fmtTick, createFormat } = await import('../../js/core/format.mjs');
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
    assert.match(src, /' last'/, `${name} sin último punto`);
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
  assert.match(CSS, /\.entry-lines \{[^}]*table-layout: fixed;/);
  assert.match(CSS, /\.entry-lines col\.amt \{ width: 9\.5em; \}/);
});

test('U-22: el asiento vacío no se abre con errores; al guardar sí avisa', () => {
  const { $ } = installDom();
  const ctx = makeCtx({ accounts: [account('a', 'Activo'), account('b', 'Gasto')] });
  createJournalView(ctx).bind();
  $('btnNewEntry').click();
  assert.equal($('entryError').textContent, '', 'el formulario recién abierto ya muestra un error');
  $('btnSaveEntry').click();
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

test('U-23: Exportar, Importar e Historial van en el menú Datos', () => {
  const menu = HTML.slice(HTML.indexOf('<details class="menu" id="dataMenu">'), HTML.indexOf('</details>'));
  for (const id of ['btnExport', 'btnImport', 'btnHistory']) assert.match(menu, new RegExp(`id="${id}"`), id);
  assert.match(menu, /<summary class="btn ghost"/);
  assert.match(read('js/ui/nav.mjs'), /function bindMenus\(\)/);
  // Al cerrar un diálogo abierto desde el menú, el foco vuelve a «Datos».
  assert.match(read('js/ui/dialogs.mjs'), /back\.closest\('details'\)/);
  assert.match(CSS, /\.tabs \{ order: 3; flex-wrap: nowrap; overflow-x: auto;/);
});

test('U-23: filtros con etiqueta, pie con las acciones peligrosas aparte y aviso en lista', () => {
  assert.match(HTML, /<label class="inline-field">Desde <input id="filterFrom" type="date" \/><\/label>/);
  assert.match(HTML, /<label class="inline-field">Hasta <input id="filterTo" type="date" \/><\/label>/);
  assert.match(CSS, /\.toolbar-row input\[type="search"\] \{ flex: 1 1 16rem; min-width: 12rem; \}/);
  assert.match(HTML, /<span class="footer-danger" role="group" aria-label="Acciones que borran datos">\s*<button class="btn ghost small risky" id="btnDeleteAccount">/);
  assert.match(CSS, /\.btn\.risky \{ color: var\(--red-text\); \}/);
  const consent = HTML.slice(HTML.indexOf('id="consentHelp"'), HTML.indexOf('id="btnConsentNo"'));
  assert.equal((consent.match(/<li>/g) || []).length, 6);
  for (const text of ['Nunca importes, textos, nombres ni correos.', 'identificador aleatorio y fijo', 'ahora se envían más datos']) {
    assert.ok(consent.includes(text), text);
  }
  assert.match(CSS, /\.month-nav \.btn:disabled \{ color: var\(--muted\); opacity: \.55;/);
});

test('U-23: la pantalla de acceso no pide registrarse en la pestaña de entrar', () => {
  const src = read('js/auth.mjs');
  assert.doesNotMatch(src, /'Regístrate con tu correo y una contraseña para empezar\.'/);
  assert.match(src, /crea una cuenta en «Registrarse»/);
});
