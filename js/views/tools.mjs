/* NeverRed — herramientas: mercado (Alpha Vantage) y simuladores locales. */
import { NR } from '../core/nr.mjs';
import { setFieldError } from '../core/util.mjs';
import { EXPENSE_COLOR, GAIN_COLOR, INCOME_COLOR, SIM_DEFAULTS } from '../core/constants.mjs';

const TREND_COLOR = { up: '#22c55e', down: '#ef4444', flat: '#e5e7eb' };
const TREND_CLASS = { up: 'trend-up', down: 'trend-down', flat: 'trend-flat' };
const TREND_ARROW = { up: '▲', down: '▼', flat: '●' };
const TREND_WORD = { up: 'al alza', down: 'a la baja', flat: 'plana' };
const MES_S = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

// Pausa mínima del servidor entre consultas (MARKET_MIN_GAP), con un margen.
const GAP_SECONDS = 12;
const GAP_MARGIN_MS = 500;

export function createToolsView(ctx) {
  let marketTickers = [];
  let marketConfigured = false;
  let marketLoaded = false;
  let marketDrawn = {}; // símbolo → gráfica ya pintada (no repintar en cada render)
  let marketSeries = {}; // símbolo → última serie recibida (repintado sin red)
  let marketNotes = {}; // símbolo → por qué no hay precios nuevos (D-58)
  let marketError = ''; // fallo al cargar la lista (D-61)
  let renewQueue = []; // [{symbol, force}] a la espera de la pausa (D-60)
  let renewTimer = null;
  let marketSession = 0; // invalida las respuestas de una sesión anterior
  let dragSymbol = null;
  const marketLoading = new Set();

  function resetMarket() {
    // Los tickers son por usuario: al cambiar de sesión no puede quedar
    // rastro del anterior (ni lista, ni gráficas, ni flag de cargado).
    marketTickers = [];
    marketConfigured = false;
    marketLoaded = false;
    marketDrawn = {};
    marketSeries = {};
    marketNotes = {};
    marketError = '';
    marketSession++;
    marketLoading.clear();
    renewQueue = [];
    clearTimeout(renewTimer);
    renewTimer = null;
  }

  function marketSVG(dates, closes, color, events, symbol) {
    const W = 640, H = 140, padL = 56, padR = 10, padT = 8, padB = 20;
    const n = dates.length;
    const idx = {};
    dates.forEach((d, i) => { idx[d] = i; });
    let lo = Math.min(...closes), hi = Math.max(...closes);
    if (lo === hi) { lo -= 1; hi += 1; }
    const X = i => n < 2 ? padL : padL + (i * (W - padL - padR)) / (n - 1);
    const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
    const f1 = x => Math.round(x * 10) / 10;
    const label = `Evolución de ${symbol || 'la cotización'}`;
    let s = `<svg class="assets-chart" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${ctx.esc(label)}">`;
    for (let g = 0; g <= 3; g++) {
      const v = lo + ((hi - lo) * g) / 3, y = Y(v);
      s += `<line x1="${padL}" y1="${f1(y)}" x2="${W - padR}" y2="${f1(y)}" stroke="var(--line)"/>`;
      s += `<text x="${padL - 6}" y="${f1(y + 3)}" text-anchor="end" font-size="9" fill="var(--muted)">${ctx.esc(ctx.fmtNum(v))}</text>`;
    }
    let lastM = '';
    dates.forEach((d, i) => {
      const m = d.slice(5, 7);
      if (m !== lastM) {
        lastM = m;
        s += `<text x="${f1(X(i))}" y="${H - 5}" text-anchor="middle" font-size="9" fill="var(--muted)">${MES_S[Number(m) - 1]}</text>`;
      }
    });
    s += `<path d="${closes.map((v, i) => `${i ? 'L' : 'M'}${f1(X(i))},${f1(Y(v))}`).join('')}" fill="none" stroke="${color}" stroke-width="1.5"/>`;
    closes.forEach((v, i) => {
      s += `<circle class="pt" cx="${f1(X(i))}" cy="${f1(Y(v))}" r="2" fill="${color}" data-i="${i}"><title>${ctx.esc(NR.fmtDateES(dates[i]))} · ${ctx.esc(ctx.fmtNum(v))}</title></circle>`;
    });
    // Eventos: dividendo = rombo azul, split = triángulo dorado (con tooltip).
    (events || []).forEach(ev => {
      const i = idx[ev.date];
      if (i == null) return;
      const x = f1(X(i));
      if (ev.type === 'split') {
        s += `<polygon points="${x},${padT} ${x - 5},${padT + 8} ${x + 5},${padT + 8}" fill="#facc15"><title>Split ${ctx.esc(ev.date)} · coeficiente ${ctx.esc(ev.coef)}</title></polygon>`;
      } else {
        const cy = f1(Y(closes[i]));
        s += `<rect x="${x - 3}" y="${cy - 3}" width="6" height="6" transform="rotate(45 ${x} ${cy})" fill="#38bdf8"><title>Dividendo ${ctx.esc(ev.date)} · ${ctx.esc(ctx.fmtNum(ev.amount))}</title></rect>`;
      }
    });
    return s + '</svg>';
  }

  function marketWhen(ts) {
    if (!ts) return 'sin datos';
    try {
      return 'actualizado: ' + ctx.format.fmtDateTime(new Date(ts * 1000));
    } catch { return ''; }
  }

  async function marketFetch(path, opts) {
    const res = await fetch(ctx.api(path), { headers: ctx.authHeaders(), ...(opts || {}) });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) { ctx.endSession(true); throw new Error('sesión'); }
    if (!res.ok) throw Object.assign(new Error(data.error || `Error ${res.status} del servidor.`), { retryAfter: data.retry_after });
    return data;
  }

  async function loadMarket() {
    if (!ctx.currentUser) return;
    const mine = marketSession;
    marketError = '';
    renderMarket();
    try {
      const st = await marketFetch('/api/market/status');
      if (mine !== marketSession) return;
      marketConfigured = !!st.configured;
      paintQuota(st.quota);
      const lt = await marketFetch('/api/market/tickers');
      if (mine !== marketSession) return;
      marketTickers = lt.tickers || [];
      marketLoaded = true;
    } catch (e) {
      if (mine !== marketSession || e.message === 'sesión') return;
      marketTickers = [];
      marketError = e instanceof TypeError ? 'Sin conexión con el servidor.' : e.message;
    }
    renderMarket();
  }

  function paintQuota(quota) {
    const el = document.getElementById('marketQuota');
    if (!el) return;
    if (!quota) { el.textContent = ''; return; }
    const left = Math.max(0, quota.limit - quota.used);
    el.textContent = `Cuota Alpha Vantage: ${left} de ${quota.limit} peticiones disponibles hoy (conteo aproximado de esta instalación; se renueva a diario).`;
  }

  async function updateQuota() {
    try {
      const st = await marketFetch('/api/market/status');
      paintQuota(st.quota);
    } catch { /* sin red: no molestar */ }
  }

  function renderMarket() {
    const setBox = document.getElementById('marketKeySet');
    const formBox = document.getElementById('marketKeyForm');
    if (!setBox) return; // vista aún no montada
    setBox.hidden = !marketConfigured;
    formBox.hidden = marketConfigured;
    const list = document.getElementById('marketList');
    const cards = marketTickers.filter(t => t.last != null);
    const pending = marketTickers.filter(t => t.last == null);
    const note = t => (marketNotes[t.symbol]
      ? `<p class="muted small ticker-note" role="status">⚠️ ${ctx.esc(marketNotes[t.symbol])}</p>` : '');
    list.innerHTML = (marketError
      ? `<p class="error">No se ha podido cargar Mercado. ${ctx.esc(marketError)}</p><button class="btn ghost small" data-market-retry="1" type="button">Reintentar</button>`
      : (!marketLoaded ? '<p class="muted">Cargando…</p>'
        : (!marketTickers.length ? '<p class="muted">Sin valores. Añade tu primer ticker arriba (p. ej. AAPL).</p>' : ''))) +
      pending.map(t => `<div class="card ticker-card"><div class="ticker-head"><strong>${ctx.esc(t.symbol)}</strong>${marketNotes[t.symbol]
        ? `<span class="spacer"></span>
            <button class="btn ghost small" data-refresh="${ctx.esc(t.symbol)}" type="button">Reintentar</button>
            <button class="btn ghost small" data-del="${ctx.esc(t.symbol)}" type="button">Quitar</button>`
        : '<span class="muted small">cargando serie…</span>'}</div>${note(t)}<div class="ticker-chart" data-chart="${ctx.esc(t.symbol)}"></div></div>`).join('') +
      cards.map(t => {
        const tcls = TREND_CLASS[t.trend] || TREND_CLASS.flat;
        const pct = (t.change_pct >= 0 ? '+' : '') + ctx.fmtNum(t.change_pct) + ' %';
        const idx = marketTickers.findIndex(x => x.symbol === t.symbol);
        return `<div class="card ticker-card" draggable="true" data-ticker="${ctx.esc(t.symbol)}">
          <div class="ticker-head"><span class="drag-handle" title="Arrastrar para reordenar">⠿</span><strong><a href="https://es.finance.yahoo.com/quote/${encodeURIComponent(t.symbol)}/" target="_blank" rel="noopener" title="Ver ${ctx.esc(t.symbol)} en Yahoo Finanzas">${ctx.esc(t.symbol)} ↗</a></strong>
            <span class="${tcls}">${TREND_ARROW[t.trend] || ''} ${pct} (${TREND_WORD[t.trend] || ''})</span>
            <span class="muted small">cierre: ${ctx.esc(ctx.fmtNum(t.last))} · ${ctx.esc(marketWhen(t.cached_at))}${t.stale ? (isQueued(t.symbol) ? ' · se renueva en breve' : ' · desactualizado') : ''}</span>
            <span class="spacer"></span>
            <button class="btn ghost small" data-move="up" data-sym="${ctx.esc(t.symbol)}" type="button" title="Subir" ${idx <= 0 ? 'disabled' : ''}>↑</button>
            <button class="btn ghost small" data-move="down" data-sym="${ctx.esc(t.symbol)}" type="button" title="Bajar" ${idx >= marketTickers.length - 1 ? 'disabled' : ''}>↓</button>
            <button class="btn ghost small" data-refresh="${ctx.esc(t.symbol)}" type="button">Actualizar</button>
            <button class="btn ghost small" data-del="${ctx.esc(t.symbol)}" type="button">Quitar</button>
          </div>${note(t)}
          <div class="ticker-chart" data-chart="${ctx.esc(t.symbol)}"></div>
          <div class="muted small ticker-readout" data-readout="${ctx.esc(t.symbol)}"></div>
          <details class="small muted"><summary>Máximos y mínimos del periodo</summary>
            <table class="table" aria-label="Resumen del valor"><tbody>
              <tr><td>Precio máximo</td><td class="num">${ctx.esc(ctx.fmtNum(t.max))}</td></tr>
              <tr><td>Precio mínimo</td><td class="num">${ctx.esc(ctx.fmtNum(t.min))}</td></tr>
              <tr><td>Variación del periodo</td><td class="num ${tcls}"><strong>${pct}</strong></td></tr>
              <tr><td>Puntos de cotización</td><td class="num">${t.points}</td></tr>
            </tbody></table>
            ${(t.events && t.events.length) ? `<table class="table" aria-label="Eventos del valor"><thead><tr><th scope="col">Fecha</th><th scope="col">Evento</th><th scope="col" class="num">Detalle</th></tr></thead><tbody>` +
              t.events.map(ev => `<tr><td>${ctx.esc(NR.fmtDateES(ev.date))}</td><td>${ev.type === 'split' ? '🔀 Split' : '💰 Dividendo'}</td><td class="num">${ev.type === 'split' ? ctx.esc(ev.coef) : ctx.esc(ctx.fmtNum(ev.amount))}</td></tr>`).join('') +
              `</tbody></table>` : ''}
          </details>
        </div>`;
      }).join('');
    // Las series viajan aparte y solo con la vista visible: abrir Herramientas
    // no gasta cuota si todo está en caché, y editar asientos no repinta.
    // Las ya descargadas se repintan desde memoria (sin red).
    const toolsVisible = document.getElementById('view-herramientas').classList.contains('active');
    marketTickers.forEach(t => {
      const h = marketSeries[t.symbol];
      if (h && marketDrawn[t.symbol]) paintTickerChart(t.symbol, h);
      // Lo que ya ha fallado espera a «Reintentar»: cada intento gasta cuota.
      else if (toolsVisible && !marketDrawn[t.symbol] && !marketNotes[t.symbol] && !isQueued(t.symbol)) loadTickerChart(t.symbol);
    });
  }

  const isQueued = symbol => renewQueue.some(x => x.symbol === symbol);

  /** El servidor deja pasar una consulta por pausa: los demás valores
   *  caducados se renuevan después, de uno en uno (D-60). */
  function queueRenewal(symbol, force, seconds) {
    if (!isQueued(symbol)) renewQueue.push({ symbol, force });
    scheduleRenewal(seconds);
  }
  function scheduleRenewal(seconds) {
    if (renewTimer || !renewQueue.length) return;
    renewTimer = setTimeout(async () => {
      renewTimer = null;
      const { symbol, force } = renewQueue.shift();
      if (marketTickers.some(t => t.symbol === symbol)) await loadTickerChart(symbol, force);
      scheduleRenewal(GAP_SECONDS);
    }, seconds * 1000 + GAP_MARGIN_MS);
  }

  function paintTickerChart(symbol, h) {
    const slot = document.querySelector(`[data-chart="${symbol}"]`);
    if (!slot || !h) return;
    const c = TREND_COLOR[h.trend] || TREND_COLOR.flat;
    slot.innerHTML = marketSVG(h.dates, h.closes, c, h.events, symbol);
    const readout = document.querySelector(`[data-readout="${symbol}"]`);
    const last = h.dates.length - 1;
    const showLast = () => { if (readout) readout.textContent = `${NR.fmtDateES(h.dates[last])} · cierre: ${ctx.fmtNum(h.closes[last])}`; };
    showLast();
    slot.querySelectorAll('circle.pt').forEach(pt => {
      const say = () => { if (readout) readout.textContent = `${NR.fmtDateES(h.dates[Number(pt.dataset.i)])} · cierre: ${ctx.fmtNum(h.closes[Number(pt.dataset.i)])}`; };
      pt.addEventListener('mouseenter', say);
      pt.addEventListener('click', say);
    });
    const svg = slot.querySelector('svg');
    if (svg) svg.addEventListener('mouseleave', showLast);
  }

  async function loadTickerChart(symbol, force) {
    const slot = document.querySelector(`[data-chart="${symbol}"]`);
    if (!slot) return;
    // Una sola descarga en vuelo por símbolo: dos renders seguidos (al entrar en
    // Herramientas) ya no duplican peticiones ni gastan cuota.
    if (!force && marketLoading.has(symbol)) return;
    marketLoading.add(symbol);
    const mine = marketSession;
    try {
      const h = await marketFetch(`/api/market/history?symbol=${encodeURIComponent(symbol)}${force ? '&refresh=1' : ''}`);
      if (mine !== marketSession) return;
      marketDrawn[symbol] = true;
      marketSeries[symbol] = h;
      if (h.notice) marketNotes[symbol] = h.notice; else delete marketNotes[symbol];
      if (h.retry_after) queueRenewal(symbol, !!force, h.retry_after);
      // Cabecera y gráfico salen siempre de la misma respuesta.
      const i = marketTickers.findIndex(t => t.symbol === symbol);
      if (i >= 0) marketTickers[i] = { ...marketTickers[i], last: h.last, change_pct: h.change_pct, trend: h.trend, min: h.min, max: h.max, points: h.points, events: h.events || [], cached_at: h.cached_at, stale: h.stale };
      renderMarket();
    } catch (e) {
      if (mine !== marketSession || e.message === 'sesión') return;
      if (e.retryAfter) { queueRenewal(symbol, !!force, e.retryAfter); return; }
      // Si ya había una serie, se conserva y se explica por qué no cambia.
      if (marketSeries[symbol]) marketDrawn[symbol] = true;
      marketNotes[symbol] = e instanceof TypeError ? 'Sin conexión con el servidor.' : e.message;
      renderMarket();
    } finally {
      if (mine === marketSession) marketLoading.delete(symbol);
    }
  }

  async function applyMarketOrder(order) {
    // Reordena en local al instante (las gráficas van con el símbolo, no se repintan)
    // y persiste en el servidor sin gastar cuota.
    marketTickers.sort((a, b) => order.indexOf(a.symbol) - order.indexOf(b.symbol));
    renderMarket();
    try {
      await marketFetch('/api/market/order', { method: 'PUT', body: JSON.stringify({ order }) });
    } catch {}
  }

  function resetSimulators() {
    for (const [id, v] of Object.entries(SIM_DEFAULTS)) {
      const el = document.getElementById(id);
      if (el) el.value = v;
    }
    for (const id of ['loanResults', 'yieldResults']) {
      const el = document.getElementById(id);
      if (el) el.innerHTML = '';
    }
    for (const id of ['loanError', 'yieldError']) {
      setFieldError(document.getElementById(id), '');
    }
    for (const id of ['loanChart', 'yieldChart', 'loanDetails', 'yieldDetails']) {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    }
  }

  function drawStackedBars(canvasId, rows, cA, cB, legendA, legendB) {
    const cv = document.getElementById(canvasId);
    if (!cv) return;
    // Responsive: la resolución lógica es el ancho disponible (nunca excede
    // la página) y si los años no caben como barras legibles se agrupan.
    const availW = Math.max(280, Math.round(
      (cv.parentElement && cv.parentElement.clientWidth) || 600));
    const W = availW, H = 160, SCALE = 2;
    const maxBars = Math.max(6, Math.floor(availW / 18));
    let buckets = rows.map(r => ({ ...r, label: 'año ' + r.year }));
    if (rows.length > maxBars) {
      const size = Math.ceil(rows.length / maxBars);
      buckets = [];
      for (let i = 0; i < rows.length; i += size) {
        const chunk = rows.slice(i, i + size);
        buckets.push({
          year: chunk[0].year,
          a: ctx.round2(chunk.reduce((s, r) => s + r.a, 0)),
          b: ctx.round2(chunk.reduce((s, r) => s + r.b, 0)),
          label: chunk.length > 1 ? chunk[0].year + '–' + chunk[chunk.length - 1].year : 'año ' + chunk[0].year,
        });
      }
    }
    cv.width = W * SCALE; cv.height = H * SCALE;
    const g = cv.getContext('2d');
    g.setTransform(SCALE, 0, 0, SCALE, 0, 0);
    g.clearRect(0, 0, W, H);
    const max = Math.max(1, ...buckets.map(r => r.a + r.b));
    const n = buckets.length, slot = W / n, bw = Math.min(26, slot * 0.55);
    const base = H - 20, step = Math.max(1, Math.ceil(n / 12));
    buckets.forEach((r, i) => {
      const x = i * slot + (slot - bw) / 2;
      const ha = (r.a / max) * (H - 60), hb = (r.b / max) * (H - 60);
      g.fillStyle = cB; g.fillRect(x, base - ha - hb, bw, Math.max(0, hb));
      g.fillStyle = cA; g.fillRect(x, base - ha, bw, Math.max(0, ha));
      if (i % step === 0) {
        g.fillStyle = '#9aa5b4'; g.font = '11px system-ui'; g.textAlign = 'center';
        g.fillText(r.label, x + bw / 2, H - 6);
      }
    });
    g.font = '11px system-ui'; g.textAlign = 'left';
    g.fillStyle = cA; g.fillRect(8, 8, 10, 10);
    g.fillStyle = '#9aa5b4'; g.fillText(legendA, 22, 17);
    const off = 30 + g.measureText(legendA).width;
    g.fillStyle = cB; g.fillRect(off, 8, 10, 10);
    g.fillStyle = '#9aa5b4'; g.fillText(legendB, off + 14, 17);
  }

  function bind() {
    document.querySelectorAll('.subtab').forEach(b => b.addEventListener('click', () => {
      document.querySelectorAll('.subtab').forEach(x => x.classList.remove('active'));
      b.classList.add('active');
      document.getElementById('sub-mercado').hidden = b.dataset.sub !== 'mercado';
      document.getElementById('sub-prestamos').hidden = b.dataset.sub !== 'prestamos';
      document.getElementById('sub-rendimientos').hidden = b.dataset.sub !== 'rendimientos';
    }));
    document.querySelector('.tab[data-view="herramientas"]').addEventListener('click', () => {
      if (!marketLoaded) loadMarket();
    });
    document.getElementById('btnMarketKeySave').addEventListener('click', async () => {
      const err = document.getElementById('marketKeyError');
      setFieldError(err, '');
      const key = document.getElementById('marketKeyInput').value.trim();
      if (!key) { setFieldError(err, 'Pega tu clave primero.'); return; }
      try {
        await marketFetch('/api/market/key', { method: 'POST', body: JSON.stringify({ key }) });
        document.getElementById('marketKeyInput').value = '';
        marketConfigured = true;
        // Lo que falló con la clave anterior se vuelve a pedir.
        for (const symbol of Object.keys(marketNotes)) delete marketDrawn[symbol];
        marketNotes = {};
        renderMarket();
      } catch (e) { setFieldError(err, e.message); }
    });
    document.getElementById('btnMarketKeyDel').addEventListener('click', async () => {
      if (!await ctx.showConfirm('¿Quitar la clave de Alpha Vantage de este servidor? Los tickers se conservan.', { title: 'Clave de Alpha Vantage', ok: 'Quitar clave', okClass: 'btn primary' })) return;
      try {
        await fetch(ctx.api('/api/market/key'), { method: 'DELETE', headers: ctx.authHeaders() });
        marketConfigured = false;
        renderMarket();
      } catch {}
    });
    document.getElementById('btnMarketAdd').addEventListener('click', async () => {
      const err = document.getElementById('marketError');
      setFieldError(err, '');
      const inp = document.getElementById('marketSymbol');
      const symbol = inp.value.trim().toUpperCase();
      if (!symbol) { setFieldError(err, 'Escribe un ticker (p. ej. AAPL).'); return; }
      try {
        const data = await marketFetch('/api/market/tickers', { method: 'POST', body: JSON.stringify({ symbol }) });
        inp.value = '';
        marketLoaded = true;
        const h = data.history;
        if (!marketTickers.some(t => t.symbol === h.symbol)) {
          marketTickers.push({ symbol: h.symbol, added_at: Date.now() / 1000, last: h.last, change_pct: h.change_pct, trend: h.trend, min: h.min, max: h.max, points: h.points, events: h.events || [], cached_at: h.cached_at, stale: h.stale });
        }
        updateQuota();
        renderMarket();
      } catch (e) { setFieldError(err, e.message); }
    });
    document.getElementById('marketList').addEventListener('click', async ev => {
      const mv = ev.target.dataset.move;
      if (mv) {
        const sym = ev.target.dataset.sym;
        const i = marketTickers.findIndex(t => t.symbol === sym);
        const j = mv === 'up' ? i - 1 : i + 1;
        if (i < 0 || j < 0 || j >= marketTickers.length) return;
        const order = marketTickers.map(t => t.symbol);
        [order[i], order[j]] = [order[j], order[i]];
        applyMarketOrder(order);
        return;
      }
      if (ev.target.dataset.marketRetry) { await loadMarket(); return; }
      const del = ev.target.dataset.del;
      const ref = ev.target.dataset.refresh;
      if (del) {
        marketTickers = marketTickers.filter(t => t.symbol !== del);
        delete marketDrawn[del];
        delete marketSeries[del];
        delete marketNotes[del];
        renewQueue = renewQueue.filter(x => x.symbol !== del);
        renderMarket();
        try { await fetch(ctx.api('/api/market/tickers?symbol=' + encodeURIComponent(del)), { method: 'DELETE', headers: ctx.authHeaders() }); }
        catch {}
      } else if (ref) {
        const slot = document.querySelector(`[data-chart="${ref}"]`);
        if (slot) slot.innerHTML = '<p class="muted small">Actualizando…</p>';
        delete marketDrawn[ref];
        await loadTickerChart(ref, true);
        updateQuota();
      }
    });

    const marketListEl = document.getElementById('marketList');
    marketListEl.addEventListener('dragstart', ev => {
      const card = ev.target.closest ? ev.target.closest('[data-ticker]') : null;
      if (!card) return;
      dragSymbol = card.dataset.ticker;
      try { ev.dataTransfer.setData('text/plain', dragSymbol); } catch {}
      ev.dataTransfer.effectAllowed = 'move';
      card.classList.add('dragging');
    });
    marketListEl.addEventListener('dragover', ev => {
      if (!dragSymbol) return;
      ev.preventDefault();
      marketListEl.querySelectorAll('.drop-before,.drop-after')
        .forEach(el => el.classList.remove('drop-before', 'drop-after'));
      const card = ev.target.closest ? ev.target.closest('[data-ticker]') : null;
      if (!card || card.dataset.ticker === dragSymbol) return;
      const r = card.getBoundingClientRect();
      card.classList.add(ev.clientY < r.top + r.height / 2 ? 'drop-before' : 'drop-after');
    });
    marketListEl.addEventListener('drop', ev => {
      if (!dragSymbol) return;
      ev.preventDefault();
      const card = ev.target.closest ? ev.target.closest('[data-ticker]') : null;
      const order = marketTickers.map(t => t.symbol).filter(s => s !== dragSymbol);
      if (card && card.dataset.ticker !== dragSymbol) {
        const r = card.getBoundingClientRect();
        const at = order.indexOf(card.dataset.ticker) + (ev.clientY < r.top + r.height / 2 ? 0 : 1);
        order.splice(at, 0, dragSymbol);
      } else order.push(dragSymbol);
      dragSymbol = null;
      applyMarketOrder(order);
    });
    marketListEl.addEventListener('dragend', () => {
      dragSymbol = null;
      marketListEl.querySelectorAll('.dragging,.drop-before,.drop-after')
        .forEach(el => el.classList.remove('dragging', 'drop-before', 'drop-after'));
    });

    document.getElementById('btnLoanCalc').addEventListener('click', () => {
      const err = document.getElementById('loanError');
      setFieldError(err, '');
      const q = NR.loanQuote(document.getElementById('loanAmount').value,
        document.getElementById('loanRate').value, document.getElementById('loanYears').value);
      const box = document.getElementById('loanResults');
      const show = ok => {
        document.getElementById('loanChart').hidden = !ok;
        document.getElementById('loanDetails').hidden = !ok;
      };
      if (!q) {
        setFieldError(err, 'Revisa los datos: importe > 0, TIN 0–100 % (escribe 0 si no hay intereses), plazo entero 1–50 años.');
        box.innerHTML = ''; show(false); return;
      }
      box.innerHTML = `<table class="table" aria-label="Resumen del préstamo"><tbody>
        <tr><td>Cuota mensual</td><td class="num"><strong>${ctx.fmt(q.monthly)}</strong></td></tr>
        <tr><td>Total pagado</td><td class="num">${ctx.fmt(q.total)}</td></tr>
        <tr><td>Intereses totales</td><td class="num amount-neg">${ctx.fmt(q.interest)}</td></tr>
        </tbody></table>`;
      drawStackedBars('loanChart', q.schedule.map(s => ({ year: s.year, a: s.capital, b: s.interest })),
        INCOME_COLOR, EXPENSE_COLOR, 'Capital', 'Intereses');
      document.getElementById('loanTable').innerHTML = `<table class="table" aria-label="Cuadro de amortización"><thead><tr><th scope="col">Año</th><th scope="col" class="num">Capital</th><th scope="col" class="num">Intereses</th><th scope="col" class="num">Cuota anual</th></tr></thead><tbody>` +
        q.schedule.map(s => `<tr><td>${s.year}</td><td class="num">${ctx.fmtNum(s.capital)}</td><td class="num">${ctx.fmtNum(s.interest)}</td><td class="num">${ctx.fmtNum(ctx.round2(s.capital + s.interest))}</td></tr>`).join('') +
        `</tbody></table>`;
      show(true);
    });
    document.getElementById('btnYieldCalc').addEventListener('click', () => {
      const err = document.getElementById('yieldError');
      setFieldError(err, '');
      const g = NR.yieldGrowth(document.getElementById('yldInitial').value,
        document.getElementById('yldMonthly').value, document.getElementById('yldRate').value,
        document.getElementById('yldYears').value);
      const box = document.getElementById('yieldResults');
      const show = ok => {
        document.getElementById('yieldChart').hidden = !ok;
        document.getElementById('yieldDetails').hidden = !ok;
      };
      if (!g || g.tooBig) {
        setFieldError(err, g ? 'El resultado es demasiado grande para ser realista: reduce el importe, la rentabilidad o el plazo.'
          : 'Revisa los datos: importes ≥ 0, rentabilidad 0–100 % (escribe 0 si no hay), plazo entero 1–50 años.');
        box.innerHTML = ''; show(false); return;
      }
      box.innerHTML = `<table class="table" aria-label="Resumen de la inversión"><tbody>
        <tr><td>Total aportado</td><td class="num">${ctx.fmt(g.invested)}</td></tr>
        <tr><td>Valor final</td><td class="num"><strong>${ctx.fmt(g.final)}</strong></td></tr>
        <tr><td>Ganancia</td><td class="num ${g.gain < 0 ? 'amount-neg' : 'amount-pos'}"><strong>${ctx.fmt(g.gain)}</strong></td></tr>
        </tbody></table>`;
      drawStackedBars('yieldChart', g.yearly.map(y => ({ year: y.year, a: y.invested, b: ctx.round2(y.value - y.invested) })),
        INCOME_COLOR, GAIN_COLOR, 'Aportado', 'Ganancia');
      document.getElementById('yieldTable').innerHTML = `<table class="table" aria-label="Evolución anual de la inversión"><thead><tr><th scope="col">Año</th><th scope="col" class="num">Aportado</th><th scope="col" class="num">Valor</th><th scope="col" class="num">Ganancia</th></tr></thead><tbody>` +
        g.yearly.map(y => `<tr><td>${y.year}</td><td class="num">${ctx.fmtNum(y.invested)}</td><td class="num">${ctx.fmtNum(y.value)}</td><td class="num">${ctx.fmtNum(ctx.round2(y.value - y.invested))}</td></tr>`).join('') +
        `</tbody></table>`;
      show(true);
    });
  }

  return { render: renderMarket, bind, resetMarket, resetSimulators };
}
