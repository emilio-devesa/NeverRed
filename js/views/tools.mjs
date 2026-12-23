/* NeverRed — herramientas: mercado (Alpha Vantage) y simuladores locales. */
import { NR } from '../core/nr.mjs';
import { chartWidth, monthStarts, niceTicks, prepareCanvas, setFieldError, themeColor } from '../core/util.mjs';
import { fmtTick } from '../core/format.mjs';
import { selectTab, tabKeys } from '../ui/nav.mjs';
import { EXPENSE_COLOR, GAIN_COLOR, INCOME_COLOR, SIM_DEFAULTS } from '../core/constants.mjs';

const TREND_COLOR = { up: 'var(--green-text)', down: 'var(--red-text)', flat: 'var(--muted)' };
const TREND_CLASS = { up: 'trend-up', down: 'trend-down', flat: 'trend-flat' };
const TREND_ARROW = { up: '▲', down: '▼', flat: '●' };
const TREND_WORD = { up: 'al alza', down: 'a la baja', flat: 'plana' };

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

  function marketSVG(dates, closes, color, symbol, W) {
    W = W || 640;
    const H = 140, padL = 56, padR = 10, padT = 8, padB = 20;
    const n = dates.length;
    const scale = niceTicks(Math.min(...closes), Math.max(...closes), 3);
    const { lo, hi } = scale;
    const X = i => n < 2 ? padL : padL + (i * (W - padL - padR)) / (n - 1);
    const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
    const f1 = x => Math.round(x * 10) / 10;
    const label = `Evolución de ${symbol || 'la cotización'}`;
    let s = `<svg class="assets-chart" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${ctx.esc(label)}">`;
    for (const v of scale.ticks) {
      const y = Y(v);
      s += `<line x1="${padL}" y1="${f1(y)}" x2="${W - padR}" y2="${f1(y)}" stroke="var(--line)"/>`;
      s += `<text x="${padL - 6}" y="${f1(y + 3)}" text-anchor="end" font-size="9" fill="var(--muted)">${ctx.esc(fmtTick(v, scale.decimals))}</text>`;
    }
    for (const i of monthStarts(dates)) {
      s += `<text x="${f1(X(i))}" y="${H - 5}" text-anchor="middle" font-size="9" fill="var(--muted)">${NR.monthShort(dates[i])}</text>`;
    }
    const line = closes.map((v, i) => `${i ? 'L' : 'M'}${f1(X(i))},${f1(Y(v))}`).join('');
    // El área bajo la línea, del color de la tendencia, hasta el pie del gráfico.
    s += `<path d="${line}L${f1(X(n - 1))},${H - padB}L${f1(X(0))},${H - padB}Z" fill="${color}" fill-opacity=".18" stroke="none"/>`;
    s += `<path d="${line}" fill="none" stroke="${color}" stroke-width="1.5"/>`;
    closes.forEach((v, i) => {
      s += `<circle class="pt${i === n - 1 ? ' last' : ''}" cx="${f1(X(i))}" cy="${f1(Y(v))}" r="3" fill="${color}" data-i="${i}"><title>${ctx.esc(NR.fmtDateES(dates[i]))} · ${ctx.esc(ctx.fmtNum(v))}</title></circle>`;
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

  /** Un corte de red llega como `TypeError`, con un texto en inglés. */
  const why = e => (e instanceof TypeError ? 'Sin conexión con el servidor.' : e.message);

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
      ctx.track('mercado_consultado');
    } catch (e) {
      if (mine !== marketSession || e.message === 'sesión') return;
      marketTickers = [];
      marketError = why(e);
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
      ? `<p class="muted small ticker-note" role="status">⚠︎ ${ctx.esc(marketNotes[t.symbol])}</p>` : '');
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
            <button class="btn ghost small" data-move="up" data-sym="${ctx.esc(t.symbol)}" type="button" title="Subir" aria-label="Subir ${ctx.esc(t.symbol)}" ${idx <= 0 ? 'disabled' : ''}>↑</button>
            <button class="btn ghost small" data-move="down" data-sym="${ctx.esc(t.symbol)}" type="button" title="Bajar" aria-label="Bajar ${ctx.esc(t.symbol)}" ${idx >= marketTickers.length - 1 ? 'disabled' : ''}>↓</button>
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
    // A7: al ancho del hueco, para que la letra no encoja en el móvil.
    slot.innerHTML = marketSVG(h.dates, h.closes, c, symbol, chartWidth(slot));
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
      if (i >= 0) marketTickers[i] = { ...marketTickers[i], last: h.last, change_pct: h.change_pct, trend: h.trend, min: h.min, max: h.max, points: h.points, cached_at: h.cached_at, stale: h.stale };
      renderMarket();
    } catch (e) {
      if (mine !== marketSession || e.message === 'sesión') return;
      if (e.retryAfter) { queueRenewal(symbol, !!force, e.retryAfter); return; }
      // Si ya había una serie, se conserva y se explica por qué no cambia.
      if (marketSeries[symbol]) marketDrawn[symbol] = true;
      marketNotes[symbol] = why(e);
      renderMarket();
    } finally {
      if (mine === marketSession) marketLoading.delete(symbol);
    }
  }

  async function applyMarketOrder(order) {
    // Reordena en local al instante (las gráficas van con el símbolo, no se repintan)
    // y persiste en el servidor sin gastar cuota.
    const err = document.getElementById('marketError');
    const mine = marketSession;
    const before = marketTickers.map(t => t.symbol);
    const sortBy = list => marketTickers.sort((a, b) => list.indexOf(a.symbol) - list.indexOf(b.symbol));
    setFieldError(err, '');
    sortBy(order);
    renderMarket();
    try {
      await marketFetch('/api/market/order', { method: 'PUT', body: JSON.stringify({ order }) });
    } catch (e) {
      if (mine !== marketSession || e.message === 'sesión') return;
      sortBy(before); // lo que se ve es lo que hay guardado
      renderMarket();
      setFieldError(err, 'No se ha guardado el orden. ' + why(e));
    }
  }

  // --- Simuladores ---
  const SIM_MAX_ROWS = 20;
  const PER_WORD = { 12: 'mensual', 4: 'trimestral', 2: 'semestral', 1: 'anual' };
  /** Filas de amortizaciones y retiradas: viven aquí y nunca se guardan. */
  const simRows = { loanExtras: [], yieldWithdrawals: [] };
  const val = id => document.getElementById(id).value;
  const pct = n => ctx.fmtNum(n) + ' %';
  function monthsText(m) {
    const y = Math.floor(m / 12), r = m % 12;
    const parts = [];
    if (y) parts.push(y === 1 ? '1 año' : `${y} años`);
    if (r) parts.push(r === 1 ? '1 mes' : `${r} meses`);
    return parts.join(' y ') || '0 meses';
  }
  function renderSimRows(listId) {
    const loan = listId === 'loanExtras';
    const what = loan ? 'amortización' : 'retirada';
    document.getElementById(listId).innerHTML = simRows[listId].map((r, i) => `<div class="sim-row${loan ? ' sim-row-3' : ''}">
        <label>Mes<input type="number" min="1" step="1" value="${ctx.esc(r.month)}" data-i="${i}" data-f="month" aria-label="Mes de la ${what} ${i + 1}" /></label>
        <label>Importe<input type="number" min="0.01" step="100" value="${ctx.esc(r.amount)}" data-i="${i}" data-f="amount" aria-label="Importe de la ${what} ${i + 1}" /></label>
        ${loan ? `<label>Reduce<select data-i="${i}" data-f="mode" aria-label="Qué reduce la amortización ${i + 1}">
          <option value="cuota"${r.mode === 'cuota' ? ' selected' : ''}>la cuota</option>
          <option value="plazo"${r.mode === 'plazo' ? ' selected' : ''}>el plazo</option></select></label>` : ''}
        <button class="btn ghost small" type="button" data-remove="${i}" aria-label="Quitar la ${what} ${i + 1}">Quitar</button>
      </div>`).join('');
  }

  /** Una fila a medio rellenar no cuenta (aún se está escribiendo): se pasa
   *  vacía, para que los errores conserven el número de cada fila. */
  function completeRows(rows) {
    const blank = v => String(v ?? '').trim() === '';
    const half = [];
    const list = rows.map((r, i) => {
      if (blank(r.month) === blank(r.amount)) return r;
      half.push(i + 1);
      return { ...r, month: '', amount: '' };
    });
    return { list, half };
  }
  function halfNote(half, what) {
    if (!half.length) return '';
    return half.length === 1
      ? `<p class="muted small">La ${what} ${half[0]} está a medio rellenar y no se tiene en cuenta.</p>`
      : `<p class="muted small">Las ${what}es ${half.join(', ')} están a medio rellenar y no se tienen en cuenta.</p>`;
  }

  function showSim(prefix, ok) {
    document.getElementById(prefix + 'Chart').hidden = !ok;
    document.getElementById(prefix + 'Details').hidden = !ok;
  }
  const row = (label, value, cls = '') => `<tr><td>${label}</td><td class="num${cls ? ' ' + cls : ''}">${value}</td></tr>`;

  function calcLoan(byUser) {
    const err = document.getElementById('loanError');
    setFieldError(err, '');
    const extras = completeRows(simRows.loanExtras);
    const q = NR.loanPlan({
      principal: val('loanAmount'), rate: val('loanRate'), years: val('loanYears'),
      comp: val('loanComp'), pay: val('loanPay'), graceMonths: val('loanGrace'),
      openFeePct: val('loanOpenFee'), prepayFeePct: val('loanPrepayFee'), cancelMonth: val('loanCancel'),
      extras: extras.list,
    });
    const box = document.getElementById('loanResults');
    if (q.error) { setFieldError(err, q.error); box.innerHTML = ''; showSim('loan', false); return; }
    const word = PER_WORD[q.periodsPerYear];
    let rows = row(`Cuota ${word}`, `<strong>${ctx.fmt(q.payment)}</strong>`);
    if (q.gracePayment !== null) rows += row(`Cuota durante la carencia (${monthsText(Number(val('loanGrace')))})`, ctx.fmt(q.gracePayment));
    if (q.lastPayment !== q.payment) rows += row('Cuota tras las amortizaciones', ctx.fmt(q.lastPayment));
    rows += row('Total pagado', ctx.fmt(q.total));
    rows += row('Intereses totales', ctx.fmt(q.interest), 'amount-neg');
    if (q.openFee) rows += row('Comisión de apertura', ctx.fmt(q.openFee));
    if (q.prepayFees) rows += row('Comisiones por amortizar antes', ctx.fmt(q.prepayFees));
    rows += row('TAE (con comisiones)', pct(q.tae));
    if (q.months !== q.plannedMonths) rows += row('Duración real', monthsText(q.months));
    if (q.cancel) rows += row(`Pago para cancelar en el mes ${q.cancel.month}`, `${ctx.fmt(q.cancel.amount)}${q.cancel.fee ? ` <span class="muted small">(comisión incluida: ${ctx.fmt(q.cancel.fee)})</span>` : ''}`);
    if (q.savings) {
      rows += row('Intereses que te ahorras', ctx.fmt(q.savings.interest), 'amount-pos');
      if (q.savings.months) rows += row('Plazo que te ahorras', monthsText(q.savings.months));
    }
    const notes = halfNote(extras.half, 'amortización') + (q.ignored.length
      ? `<p class="muted small">${q.ignored.length === 1 ? 'La amortización' : 'Las amortizaciones'} ${q.ignored.join(', ')} ${q.ignored.length === 1 ? 'llega' : 'llegan'} con el préstamo ya pagado y no se ${q.ignored.length === 1 ? 'aplica' : 'aplican'}.</p>` : '');
    box.innerHTML = `<table class="table" aria-label="Resumen del préstamo"><tbody>${rows}</tbody></table>${notes}`;
    drawStackedBars('loanChart', q.schedule.map(s => ({ year: s.year, a: s.capital, b: s.interest })),
      INCOME_COLOR, EXPENSE_COLOR, 'Capital', 'Intereses');
    const withFees = q.schedule.some(s => s.fees);
    document.getElementById('loanTable').innerHTML = `<table class="table" aria-label="Cuadro de amortización"><thead><tr><th scope="col">Año</th><th scope="col" class="num">Capital</th><th scope="col" class="num">Intereses</th>${withFees ? '<th scope="col" class="num">Comisiones</th>' : ''}<th scope="col" class="num">Pagado</th><th scope="col" class="num">Pendiente</th></tr></thead><tbody>` +
      q.schedule.map(s => `<tr><td>${s.year}</td><td class="num">${ctx.fmtNum(s.capital)}</td><td class="num">${ctx.fmtNum(s.interest)}</td>${withFees ? `<td class="num">${ctx.fmtNum(s.fees)}</td>` : ''}<td class="num">${ctx.fmtNum(ctx.round2(s.capital + s.interest + s.fees))}</td><td class="num">${ctx.fmtNum(s.balance)}</td></tr>`).join('') +
      `</tbody></table>`;
    showSim('loan', true);
    if (byUser) ctx.trackOnce('simulador_prestamo');
  }

  function calcYield(byUser) {
    const err = document.getElementById('yieldError');
    setFieldError(err, '');
    const wd = completeRows(simRows.yieldWithdrawals);
    const g = NR.yieldPlan({
      initial: val('yldInitial'), contribution: val('yldContrib'), freq: val('yldFreq'), timing: val('yldTiming'),
      rate: val('yldRate'), comp: val('yldComp'), years: val('yldYears'), growthPct: val('yldGrowth'),
      feePct: val('yldFee'), taxPct: val('yldTax'), inflationPct: val('yldInflation'),
      withdrawals: wd.list,
    });
    const box = document.getElementById('yieldResults');
    if (g.error || g.tooBig) {
      setFieldError(err, g.tooBig ? 'El resultado es demasiado grande para ser realista: reduce el importe, la rentabilidad o el plazo.' : g.error);
      box.innerHTML = ''; showSim('yield', false); return;
    }
    let rows = row('Total aportado', ctx.fmt(g.invested));
    if (g.withdrawn) rows += row('Total retirado', ctx.fmt(g.withdrawn));
    rows += row('Intereses generados', ctx.fmt(g.interest));
    if (g.fees) rows += row('Comisiones de gestión', ctx.fmt(g.fees), 'amount-neg');
    rows += row('Valor final', `<strong>${ctx.fmt(g.final)}</strong>`);
    rows += row('Ganancia', `<strong>${ctx.fmt(g.gain)}</strong>`, g.gain < 0 ? 'amount-neg' : 'amount-pos');
    if (g.tax) {
      rows += row('Impuesto estimado', ctx.fmt(g.tax), 'amount-neg');
      rows += row('Valor final tras impuestos', `<strong>${ctx.fmt(g.net)}</strong>`);
    }
    if (Number(val('yldInflation'))) rows += row('En euros de hoy (descontada la inflación)', ctx.fmt(g.real));
    rows += row('TAE de la rentabilidad', pct(g.tae));
    const notes = halfNote(wd.half, 'retirada') + (g.capped.length
      ? `<p class="muted small">${g.capped.length === 1 ? 'La retirada' : 'Las retiradas'} ${g.capped.join(', ')} ${g.capped.length === 1 ? 'pide' : 'piden'} más de lo que hay: solo se retira lo disponible.</p>` : '');
    box.innerHTML = `<table class="table" aria-label="Resumen de la inversión"><tbody>${rows}</tbody></table>${notes}`;
    // Aportado neto de retiradas y lo ganado encima; nunca barras negativas.
    const bars = g.yearly.map(y => {
      const a = Math.max(0, Math.min(y.value, ctx.round2(y.invested - y.withdrawn)));
      return { year: y.year, a, b: Math.max(0, ctx.round2(y.value - a)) };
    });
    drawStackedBars('yieldChart', bars, INCOME_COLOR, GAIN_COLOR, 'Aportado', 'Ganancia');
    const withWd = g.withdrawn > 0;
    document.getElementById('yieldTable').innerHTML = `<table class="table" aria-label="Evolución anual de la inversión"><thead><tr><th scope="col">Año</th><th scope="col" class="num">Aportado</th>${withWd ? '<th scope="col" class="num">Retirado</th>' : ''}<th scope="col" class="num">Valor</th><th scope="col" class="num">Ganancia</th></tr></thead><tbody>` +
      g.yearly.map(y => `<tr><td>${y.year}</td><td class="num">${ctx.fmtNum(y.invested)}</td>${withWd ? `<td class="num">${ctx.fmtNum(y.withdrawn)}</td>` : ''}<td class="num">${ctx.fmtNum(y.value)}</td><td class="num">${ctx.fmtNum(ctx.round2(y.value + y.withdrawn - y.invested))}</td></tr>`).join('') +
      `</tbody></table>`;
    showSim('yield', true);
    if (byUser) ctx.trackOnce('simulador_rendimiento');
  }

  function resetSimulators() {
    for (const [id, v] of Object.entries(SIM_DEFAULTS)) {
      const el = document.getElementById(id);
      if (el) el.value = v;
    }
    simRows.loanExtras = [];
    simRows.yieldWithdrawals = [];
    renderSimRows('loanExtras');
    renderSimRows('yieldWithdrawals');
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

  const drawn = {}; // últimos datos de cada lienzo, para repintarlo
  /** Al cambiar de tema, los lienzos no se repintan solos. */
  function repaintCharts() {
    for (const args of Object.values(drawn)) {
      if (!document.getElementById(args[0]).hidden) drawStackedBars(...args);
    }
  }

  function drawStackedBars(canvasId, rows, cA, cB, legendA, legendB) {
    const cv = document.getElementById(canvasId);
    if (!cv) return;
    drawn[canvasId] = [canvasId, rows, cA, cB, legendA, legendB];
    // Responsive: la resolución lógica es el ancho disponible (nunca excede
    // la página) y si los años no caben como barras legibles se agrupan.
    const availW = Math.max(280, Math.round(
      (cv.parentElement && cv.parentElement.clientWidth) || 600));
    const W = availW, H = 160;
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
    const g = prepareCanvas(cv, W, H);
    const ink = themeColor('--muted');
    const max = Math.max(1, ...buckets.map(r => r.a + r.b));
    const n = buckets.length, slot = W / n, bw = Math.min(26, slot * 0.55);
    // A7: un rótulo de año ocupa unos 48 px; en el móvil caben menos.
    const base = H - 20, step = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(W / 48))));
    buckets.forEach((r, i) => {
      const x = i * slot + (slot - bw) / 2;
      const ha = (r.a / max) * (H - 60), hb = (r.b / max) * (H - 60);
      g.fillStyle = cB; g.fillRect(x, base - ha - hb, bw, Math.max(0, hb));
      g.fillStyle = cA; g.fillRect(x, base - ha, bw, Math.max(0, ha));
      if (i % step === 0) {
        g.fillStyle = ink; g.font = '11px system-ui'; g.textAlign = 'center';
        // El primer y el último rótulo no se salen del lienzo (A7).
        const half = g.measureText(r.label).width / 2 + 2;
        g.fillText(r.label, Math.min(W - half, Math.max(half, x + bw / 2)), H - 6);
      }
    });
    g.font = '11px system-ui'; g.textAlign = 'left';
    g.fillStyle = cA; g.fillRect(8, 8, 10, 10);
    g.fillStyle = ink; g.fillText(legendA, 22, 17);
    const off = 30 + g.measureText(legendA).width;
    g.fillStyle = cB; g.fillRect(off, 8, 10, 10);
    g.fillStyle = ink; g.fillText(legendB, off + 14, 17);
  }

  function bind() {
    const subtabs = [...document.querySelectorAll('#view-herramientas .subtab')];
    if (subtabs.length) tabKeys(subtabs[0].parentElement, subtabs);
    subtabs.forEach(b => b.addEventListener('click', () => {
      selectTab(subtabs, b);
      document.getElementById('sub-mercado').hidden = b.dataset.sub !== 'mercado';
      document.getElementById('sub-prestamos').hidden = b.dataset.sub !== 'prestamos';
      document.getElementById('sub-rendimientos').hidden = b.dataset.sub !== 'rendimientos';
      // Al abrir un simulador se ve ya el resultado de sus datos.
      if (b.dataset.sub === 'prestamos' && !document.getElementById('loanResults').innerHTML) calcLoan(false);
      if (b.dataset.sub === 'rendimientos' && !document.getElementById('yieldResults').innerHTML) calcYield(false);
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
      } catch (e) { setFieldError(err, why(e)); }
    });
    document.getElementById('btnMarketKeyDel').addEventListener('click', async () => {
      if (!await ctx.showConfirm('¿Quitar la clave de Alpha Vantage de este servidor? Los tickers se conservan.', { title: 'Clave de Alpha Vantage', ok: 'Quitar clave', okClass: 'btn primary' })) return;
      try {
        await marketFetch('/api/market/key', { method: 'DELETE' });
        marketConfigured = false;
        renderMarket();
      } catch (e) {
        if (e.message !== 'sesión') ctx.showAlert('La clave no se ha quitado. ' + why(e), 'Clave de Alpha Vantage');
      }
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
          marketTickers.push({ symbol: h.symbol, added_at: Date.now() / 1000, last: h.last, change_pct: h.change_pct, trend: h.trend, min: h.min, max: h.max, points: h.points, cached_at: h.cached_at, stale: h.stale });
        }
        updateQuota();
        renderMarket();
      } catch (e) { setFieldError(err, why(e)); }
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
        const err = document.getElementById('marketError');
        setFieldError(err, '');
        try { await marketFetch('/api/market/tickers?symbol=' + encodeURIComponent(del), { method: 'DELETE' }); }
        catch (e) {
          if (e.message !== 'sesión') setFieldError(err, `No se ha quitado ${del}. ` + why(e));
          return;
        }
        marketTickers = marketTickers.filter(t => t.symbol !== del);
        delete marketDrawn[del];
        delete marketSeries[del];
        delete marketNotes[del];
        renewQueue = renewQueue.filter(x => x.symbol !== del);
        renderMarket();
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

    // Simuladores: se recalculan solos al cambiar un dato (con una pausa
    // breve mientras se escribe); Intro y el botón Calcular, al momento.
    function bindSimulator(formId, listId, addId, rows, newRow, calc) {
      const form = document.getElementById(formId);
      let timer = null;
      const now = () => { clearTimeout(timer); calc(true); };
      form.addEventListener('input', ev => {
        const { i, f } = ev.target.dataset || {};
        if (i !== undefined && f && rows()[i]) rows()[i][f] = ev.target.value;
        clearTimeout(timer);
        timer = setTimeout(() => calc(true), 350);
      });
      form.addEventListener('change', ev => {
        const { i, f } = ev.target.dataset || {};
        if (i !== undefined && f && rows()[i]) rows()[i][f] = ev.target.value;
        now();
      });
      form.addEventListener('submit', ev => { ev.preventDefault(); now(); });
      document.getElementById(addId).addEventListener('click', () => {
        if (rows().length >= SIM_MAX_ROWS) return;
        rows().push(newRow());
        renderSimRows(listId);
      });
      document.getElementById(listId).addEventListener('click', ev => {
        const del = ev.target.dataset && ev.target.dataset.remove;
        if (del === undefined) return;
        rows().splice(Number(del), 1);
        renderSimRows(listId);
        now();
      });
    }
    bindSimulator('loanForm', 'loanExtras', 'btnLoanExtra', () => simRows.loanExtras,
      () => ({ month: '', amount: '', mode: 'cuota' }), calcLoan);
    bindSimulator('yieldForm', 'yieldWithdrawals', 'btnYieldWithdrawal', () => simRows.yieldWithdrawals,
      () => ({ month: '', amount: '' }), calcYield);
  }

  return { render: renderMarket, bind, resetMarket, resetSimulators, repaintCharts };
}
