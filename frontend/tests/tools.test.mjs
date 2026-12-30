// Mercado en pantalla: cola de renovación, cabecera y errores con reintento
// (D-60 y D-61).
import { describe, test, mock, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx } from './fake-dom.mjs';

const { createToolsView } = await import('../../js/views/tools.mjs');
const { useTable } = await import('../../js/i18n/i18n.mjs');

const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
let $, ctx, view, calls, api, tickers;

function history(symbol, price, over = {}) {
  return { symbol, first: 100, last: price, min: 100, max: price, change_pct: price - 100, trend: 'up', points: 2,
    dates: ['2026-12-15', '2026-12-16'], closes: [100, price], events: [], cached_at: 2000, stale: false, ...over };
}
const ticker = symbol => ({ symbol, last: 100, change_pct: 0, trend: 'flat', min: 100, max: 100, points: 2, cached_at: 1000, stale: true });

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
  ({ $ } = installDom());
  document.querySelector = sel => $(sel);
  $('view-herramientas').classList.contains = () => true;
  ctx = makeCtx();
  ctx.format = { fmtDateTime: d => 'T' + d.getTime() / 1000 };
  calls = [];
  tickers = [];
  api = {
    '/api/market/status': () => [200, { configured: true, quota: null }],
    '/api/market/tickers': () => [200, { tickers }],
  };
  globalThis.fetch = async (url, opts = {}) => {
    const { pathname, searchParams } = new URL(url, 'http://x');
    const symbol = searchParams.get('symbol');
    if (symbol) calls.push(symbol + (searchParams.get('refresh') ? '!' : ''));
    const [status, body] = api[pathname](symbol, opts);
    return { ok: status < 300, status, json: async () => body };
  };
  view = createToolsView(ctx);
  view.bind();
});
afterEach(() => mock.timers.reset());

const list = () => $('marketList').innerHTML;
const click = dataset => $('marketList').handlers.click({ target: { dataset } });
async function enter() { $('.tab[data-view="herramientas"]').click(); await flush(); }

test('D-60: con tres valores caducados se renuevan los tres, respetando la pausa', async () => {
  tickers = ['A', 'B', 'C'].map(ticker);
  let free = true; // el servidor deja pasar una llamada por pausa
  const renewed = new Set();
  api['/api/market/history'] = symbol => {
    if (renewed.has(symbol) || free) { if (!renewed.has(symbol)) free = false; renewed.add(symbol); return [200, history(symbol, 120)]; }
    return [200, history(symbol, 100, { stale: true, cached_at: 1000, retry_after: 12 })];
  };
  await enter();
  assert.deepEqual([...renewed], ['A']);
  for (let i = 0; i < 2; i++) {
    const before = calls.length;
    mock.timers.tick(11000); await flush();
    assert.equal(calls.length, before, 'no se adelanta a la pausa');
    free = true;
    mock.timers.tick(2000); await flush();
    assert.equal(calls.length, before + 1, 'de uno en uno');
  }
  assert.deepEqual([...renewed], ['A', 'B', 'C']);
  // Cabecera y gráfico enseñan el mismo precio, sin restos del anterior.
  assert.equal((list().match(/cierre: 120,00/g) || []).length, 3);
  assert.doesNotMatch(list(), /desactualizado/);
  for (const s of ['A', 'B', 'C']) assert.match($(`[data-readout="${s}"]`).textContent, /120,00/);
  const total = calls.length;
  mock.timers.tick(600000); await flush();
  assert.equal(calls.length, total, 'la cola termina');
});

test('D-60: cerrar la sesión vacía la cola', async () => {
  tickers = ['A', 'B'].map(ticker);
  api['/api/market/history'] = symbol => [200, history(symbol, 100, { stale: true, retry_after: 12 })];
  await enter();
  const total = calls.length;
  view.resetMarket();
  mock.timers.tick(60000); await flush();
  assert.equal(calls.length, total);
});

test('D-60: actualizar a mano en mitad de la pausa queda en cola y se hace', async () => {
  tickers = [{ ...ticker('A'), stale: false }];
  let wait = 0;
  api['/api/market/history'] = () => [200, wait ? history('A', 100, { stale: true, retry_after: wait }) : history('A', 130)];
  await enter();
  wait = 5;
  await click({ refresh: 'A' }); await flush();
  wait = 0;
  mock.timers.tick(6000); await flush();
  assert.deepEqual(calls, ['A', 'A!', 'A!']);
  assert.match(list(), /cierre: 130,00/);
});

test('D-58: si se sirven precios guardados, se dice por qué', async () => {
  tickers = [ticker('A')];
  api['/api/market/history'] = () => [200, history('A', 100, { stale: true, cached_at: 1000, notice: 'Alpha Vantage ha rechazado tu clave.' })];
  await enter();
  assert.match(list(), /rechazado tu clave/);
  const total = calls.length;
  mock.timers.tick(60000); await flush();
  assert.equal(calls.length, total, 'sin pausa pendiente no se insiste');
});

test('U-33: los avisos de Mercado con datos dentro también se traducen', async () => {
  const limit = 'Has llegado al máximo de {max} valores: quita alguno para añadir otro.';
  const none = 'Alpha Vantage no tiene precios válidos de {symbol}.';
  useTable('en', { [limit]: 'At most {max} securities.', [none]: 'No valid prices for {symbol}.' });
  try {
    tickers = [ticker('A')];
    api['/api/market/history'] = () => [200, history('A', 100, { stale: true, cached_at: 1000,
      notice: none.replace('{symbol}', 'A'), i18n: { text: none, params: { symbol: 'A' } } })];
    await enter();
    assert.match(list(), /No valid prices for A\./);
    api['/api/market/tickers'] = () => [409, { error: limit.replace('{max}', 20), i18n: { text: limit, params: { max: 20 } } }];
    $('marketSymbol').value = 'B';
    await $('btnMarketAdd').click(); await flush();
    assert.equal($('marketError').textContent, 'At most 20 securities.');
  } finally { useTable('es', null); }
});

test('U-49: el enlace a Yahoo lleva a la edición del idioma', async () => {
  tickers = [ticker('BRK.B')];
  api['/api/market/history'] = () => [200, history('BRK.B', 100)];
  try {
    for (const [lang, host] of [['es', 'es.finance'], ['gl', 'es.finance'], ['de', 'de.finance'], ['fr', 'fr.finance'], ['it', 'it.finance'], ['en', 'finance'], ['ja', 'finance']]) {
      useTable(lang, {});
      await enter();
      view.render();
      assert.ok(list().includes(`href="https://${host}.yahoo.com/quote/BRK.B/"`), lang);
    }
  } finally { useTable('es', null); }
});

test('D-61: con el servidor caído aparece el error y se puede reintentar', async () => {
  const ok = api['/api/market/status'];
  api['/api/market/status'] = () => [500, {}];
  await enter();
  assert.doesNotMatch(list(), /Cargando/);
  assert.match(list(), /No se ha podido cargar[\s\S]*data-market-retry[\s\S]*Reintentar/);
  api['/api/market/status'] = ok;
  await click({ marketRetry: '1' }); await flush();
  assert.match(list(), /Sin valores/);
});

test('D-61: una serie que falla no se pide en bucle y se puede reintentar o quitar', async () => {
  tickers = [{ symbol: 'ROTO', last: null }, ticker('A')];
  api['/api/market/history'] = symbol => (symbol === 'A' ? [200, history('A', 120)] : [404, { error: 'No se encontró ROTO.' }]);
  await enter();
  view.render(); await flush();
  view.render(); await flush();
  assert.equal(calls.filter(c => c === 'ROTO').length, 1);
  assert.match(list(), /data-refresh="ROTO"[\s\S]*data-del="ROTO"[\s\S]*No se encontró ROTO\./);
});

test('D-58: al guardar una clave nueva se vuelve a intentar lo que falló', async () => {
  tickers = [ticker('A')];
  api['/api/market/history'] = () => [200, history('A', 100, { stale: true, notice: 'Alpha Vantage ha rechazado tu clave.' })];
  api['/api/market/key'] = () => [200, { ok: true }];
  await enter();
  api['/api/market/history'] = () => [200, history('A', 120)];
  $('marketKeyInput').value = 'CLAVENUEVA123';
  await $('btnMarketKeySave').click(); await flush();
  assert.doesNotMatch(list(), /rechazado/);
  assert.match(list(), /cierre: 120,00/);
});

test('U-36: las flechas de los extremos no se desactivan, porque perderían el foco', async () => {
  tickers = ['A', 'B'].map(ticker);
  api['/api/market/history'] = symbol => [200, history(symbol, 120)];
  api['/api/market/order'] = () => [200, { ok: true }];
  await enter();
  const arrows = () => [...list().matchAll(/data-move="(\w+)" data-sym="(\w+)"[^>]*aria-disabled="(\w+)"/g)].map(m => m.slice(1).join(' '));
  assert.deepEqual(arrows(), ['up A true', 'down A false', 'up B false', 'down B true']);
  assert.doesNotMatch(list(), /\sdisabled/);
  await click({ move: 'up', sym: 'A' }); // ya es el primero: no hace nada
  assert.deepEqual(arrows(), ['up A true', 'down A false', 'up B false', 'down B true']);
  await click({ move: 'down', sym: 'A' });
  assert.deepEqual(arrows(), ['up B true', 'down B false', 'up A false', 'down A true']);
});

test('D-141: con el tema o el ancho se repinta la gráfica de cada valor, no la lista ni sus botones', async () => {
  tickers = ['A', 'B'].map(ticker);
  api['/api/market/history'] = symbol => (symbol === 'A' ? [200, history('A', 120)] : [502, { error: 'sin serie' }]);
  await enter();
  const asked = calls.length;
  $('marketList').innerHTML = 'la misma lista';
  $('[data-chart="A"]').clientWidth = 320;
  view.repaintCharts(); await flush();
  assert.match($('[data-chart="A"]').innerHTML, /viewBox="0 0 320 /);
  assert.equal($('[data-chart="B"]').innerHTML, '', 'sin serie no hay nada que dibujar');
  assert.equal(list(), 'la misma lista');
  assert.equal(calls.length, asked, 'sin pedir nada al servidor');
});

test('El área bajo la línea lleva el color de la tendencia de cada valor', async () => {
  tickers = [ticker('A'), ticker('B')];
  api['/api/market/history'] = symbol => [200, symbol === 'A' ? history('A', 120) : history('B', 80, { trend: 'down', change_pct: -20 })];
  await enter();
  for (const [symbol, color] of [['A', 'var(--green-text)'], ['B', 'var(--red-text)']]) {
    const svg = $(`[data-chart="${symbol}"]`).innerHTML;
    const area = svg.match(/<path d="M[^"]*Z" fill="([^"]+)" fill-opacity="\.18" stroke="none"\/>/);
    assert.ok(area, svg);
    assert.equal(area[1], color);
    assert.ok(svg.indexOf(area[0]) < svg.indexOf(`fill="none" stroke="${color}"`), 'el área queda debajo de la línea');
  }
});

describe('Simuladores en pantalla', () => {
  const canvas = () => new Proxy({}, { get: (_, k) => (k === 'measureText' ? () => ({ width: 40 }) : () => {}), set: () => true });
  const open = () => {
    ctx.trackOnce = e => { if (!ctx.tracked.some(t => t[0] === e)) ctx.tracked.push([e]); }; // como el real
    for (const id of ['loanChart', 'yieldChart']) $(id).getContext = canvas;
    view.resetSimulators();
  };
  const submit = id => $(id).handlers.submit({ preventDefault() {} });
  const loan = () => $('loanResults').innerHTML;
  const yld = () => $('yieldResults').innerHTML;

  test('Intro (enviar el formulario) recalcula con los datos nuevos', () => {
    open();
    submit('loanForm');
    assert.match(loan(), /Cuota mensual[\s\S]*569,05/);
    $('loanAmount').value = '200000';
    submit('loanForm');
    assert.match(loan(), /948,42/);
    $('yldYears').value = '30';
    submit('yieldForm');
    assert.match(yld(), /Total aportado[\s\S]*82\.?000,00/);
  });

  test('cambiar un dato recalcula solo, tras una pausa breve mientras se escribe', () => {
    open();
    submit('loanForm');
    $('loanYears').value = '10';
    $('loanForm').handlers.input({ target: { dataset: {} } });
    assert.match(loan(), /569,05/, 'aún no: se está escribiendo');
    mock.timers.tick(400);
    assert.match(loan(), /1\.?158,73/);
    $('loanPay').value = '4';
    $('loanForm').handlers.change({ target: { dataset: {} } });
    assert.match(loan(), /Cuota trimestral/);
  });

  test('un dato que no vale muestra el motivo y quita los resultados', () => {
    open();
    submit('loanForm');
    $('loanGrace').value = '7'; $('loanPay').value = '4';
    submit('loanForm');
    assert.match($('loanError').textContent, /múltiplo de 3 meses/);
    assert.equal(loan(), '');
    assert.equal($('loanChart').hidden, true);
  });

  test('U-92: «120.000» no es un préstamo de 120', () => {
    open();
    $('btnLoanExtra').click();
    $('btnYieldWithdrawal').click();
    const loanForm = ['loanForm', 'loanError', loan, 'loanChart'], yieldForm = ['yieldForm', 'yieldError', yld, 'yieldChart'];
    for (const [id, right, wrong, [form, error, results, chart]] of [
      ['loanAmount', '120000', ['120.000', '1.200000', '-5'], loanForm], ['yldInitial', '10000', ['10.000'], yieldForm], ['yldContrib', '200', ['1.250'], yieldForm]]) {
      for (const value of [...wrong, null]) { // null: ilegible para el navegador, que lo da vacío
        Object.assign($(id), { value: value ?? '', validity: { badInput: value === null } });
        submit(form);
        assert.match($(error).textContent, /^Escribe los importes sin separar los miles, como 1234,56\./, `${id} ${value}`);
        assert.deepEqual([results(), $(chart).hidden], ['', true]);
      }
      Object.assign($(id), { value: right, validity: { badInput: false } });
      submit(form);
      assert.deepEqual([$(error).textContent, results() !== ''], ['', true]);
    }
    // En las amortizaciones y retiradas, igual.
    for (const [form, error, results] of [loanForm, yieldForm]) {
      const put = (f, value) => $(form).handlers.change({ target: { dataset: { i: '0', f }, value } });
      put('month', '24');
      put('amount', '5.000');
      assert.deepEqual([/sin separar los miles/.test($(error).textContent), results()], [true, '']);
      put('amount', '5000');
      assert.deepEqual([$(error).textContent, results() !== ''], ['', true]);
    }
    assert.match($('loanExtras').innerHTML, /data-f="amount"[^>]*aria-describedby="loanError"/);
    assert.match($('yieldWithdrawals').innerHTML, /data-f="amount"[^>]*aria-describedby="yieldError"/);
  });

  test('amortizaciones: añadir una fila, rellenarla y ver el ahorro; quitarla lo deshace', () => {
    open();
    $('btnLoanExtra').click();
    assert.match($('loanExtras').innerHTML, /data-i="0" data-f="month"[\s\S]*data-f="amount"[\s\S]*data-f="mode"[\s\S]*data-remove="0"/);
    $('loanForm').handlers.input({ target: { dataset: { i: '0', f: 'month' }, value: '24' } });
    mock.timers.tick(400);
    assert.match(loan(), /Cuota mensual/, 'a medio rellenar no borra los resultados');
    assert.match(loan(), /La amortización 1 está a medio rellenar/);
    assert.equal($('loanError').textContent, '');
    $('loanForm').handlers.change({ target: { dataset: { i: '0', f: 'amount' }, value: '20000' } });
    assert.match(loan(), /Intereses que te ahorras/);
    assert.doesNotMatch(loan(), /medio rellenar/);
    assert.match(loan(), /Cuota tras las amortizaciones/);
    $('loanExtras').handlers.click({ target: { dataset: { remove: '0' } } });
    assert.equal($('loanExtras').innerHTML, '');
    assert.doesNotMatch(loan(), /ahorras/);
  });

  test('retiradas y opciones del rendimiento aparecen en el resumen', () => {
    open();
    $('yldTax').value = '19'; $('yldInflation').value = '2'; $('yldFee').value = '0.5';
    $('btnYieldWithdrawal').click();
    $('yieldForm').handlers.change({ target: { dataset: { i: '0', f: 'month' }, value: '60' } });
    $('yieldForm').handlers.change({ target: { dataset: { i: '0', f: 'amount' }, value: '1000' } });
    for (const label of ['Total retirado', 'Comisiones de gestión', 'Impuesto estimado', 'Valor final tras impuestos', 'En dinero de hoy', 'TAE']) {
      assert.match(yld(), new RegExp(label));
    }
    assert.match($('yieldTable').innerHTML, /Retirado/);
  });

  test('la telemetría cuenta un uso por sesión, no cada recálculo', () => {
    open();
    submit('loanForm'); submit('loanForm'); submit('yieldForm');
    assert.deepEqual(ctx.tracked, [['simulador_prestamo'], ['simulador_rendimiento']]);
  });

  test('reiniciar los simuladores vacía las filas y vuelve a los valores de siempre', () => {
    open();
    $('btnLoanExtra').click();
    $('loanAmount').value = '5';
    view.resetSimulators();
    assert.equal($('loanExtras').innerHTML, '');
    assert.equal($('loanAmount').value, '120000');
    assert.equal($('loanComp').value, '12');
    assert.equal($('yldTiming').value, 'fin');
  });
});
