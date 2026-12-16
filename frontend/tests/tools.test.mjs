// Mercado en pantalla: cola de renovación, cabecera y errores con reintento
// (D-60 y D-61).
import { test, mock, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { installDom, makeCtx } from './fake-dom.mjs';

const { createToolsView } = await import('../../js/views/tools.mjs');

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
