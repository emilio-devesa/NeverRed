/* NeverRed — informes: evolución de patrimonio, resultados y balance. */
import { NR } from '../core/nr.mjs';
import { axisWidth, fmtPct, fmtTick } from '../core/format.mjs';
import { applyDynamicStyles, chartWidth, monthStarts, niceTicks, paintBox, todayISO } from '../core/util.mjs';
import { EXPENSE_COLOR, INCOME_COLOR, SERIES_COLORS } from '../core/constants.mjs';
import { columnsSVG, heatmapSVG, topRows, waterfallHTML, weekTotals } from '../ui/charts.mjs';
import { t, tn } from '../i18n/i18n.mjs';

const REST_COLOR = 'var(--muted)'; // «Otras cuentas»
const TOTAL_COLOR = 'var(--text)';
const colorOf = si => SERIES_COLORS[si] || REST_COLOR;
const PAD = { right: 10, top: 8, bottom: 20 }; // márgenes de los gráficos de líneas; el izquierdo, según la escala

export function createReportsView(ctx) {
  let pnlMonthly = false;
  let pnlMonth = NR.currentMonth();
  let wfMonth = NR.currentMonth(); // la cascada tiene su propio mes

  /** Dónde cae cada día y cada saldo dentro del gráfico, y el día de una `x`. */
  function geometry(data, W, H) {
    const last = data.dates.length - 1;
    const all = (data.total || []).concat(data.series.flatMap(s => s.points));
    const scale = niceTicks(Math.min(...all), Math.max(...all), 3);
    const { lo, hi } = scale, left = axisWidth(scale, 9);
    const width = W - left - PAD.right, height = H - PAD.top - PAD.bottom;
    const f1 = x => Math.round(x * 10) / 10;
    return {
      scale, left, width,
      X: i => f1(last < 1 ? left : left + (i * width) / last),
      Y: v => f1(PAD.top + (1 - (v - lo) / (hi - lo)) * height),
      dayAt: x => Math.min(last, Math.max(0, Math.round((x - left) * last / width))),
    };
  }

  /** Líneas de saldo diario. `W` es el ancho del hueco (A7: la letra no
   *  encoge en el móvil); sin `data.total`, no hay línea de total (A8). Solo se
   *  marca el último día: el resto lo señala `bindReadout` (D-115). */
  function assetsSVG(data, H, totalName, W) {
    W = W || 640;
    H = H || 140;
    totalName = totalName || t('Patrimonio total');
    const n = data.dates.length;
    const { scale, left, width, X, Y } = geometry(data, W, H);
    const label = t('{what} de los últimos {n} días', { what: totalName, n });
    let s = `<svg class="assets-chart" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${ctx.esc(label)}">`;
    for (const v of scale.ticks) {
      const y = Y(v);
      s += `<line x1="${left}" y1="${y}" x2="${W - PAD.right}" y2="${y}" stroke="var(--line)"/>`;
      s += `<text x="${left - 6}" y="${y + 3}" text-anchor="end" font-size="9" fill="var(--muted)">${ctx.esc(fmtTick(v, scale.decimals))}</text>`;
    }
    // Un rótulo de mes ocupa unos 28 px: más estrecho, menos rótulos.
    const gap = Math.max(12, Math.ceil(28 / (width / Math.max(1, n - 1))));
    for (const i of monthStarts(data.dates, gap)) {
      s += `<text x="${X(i)}" y="${H - 5}" text-anchor="middle" font-size="9" fill="var(--muted)">${NR.monthShort(data.dates[i])}</text>`;
    }
    const lines = linesOf(data, totalName);
    for (const { points, color, total } of lines) {
      s += `<path d="${points.map((v, i) => `${i ? 'L' : 'M'}${X(i)},${Y(v)}`).join('')}" fill="none" stroke="${color}" ${total ? 'stroke-width="2" stroke-dasharray="6 3"' : 'stroke-width="1.5"'}/>`;
    }
    for (const { name, points, color } of lines) {
      s += `<circle class="pt last" cx="${X(n - 1)}" cy="${Y(points[n - 1])}" r="3" fill="${color}"><title>${ctx.esc(name)} · ${ctx.esc(NR.fmtDateES(data.dates[n - 1]))} · ${ctx.esc(ctx.fmt(points[n - 1]))}</title></circle>`;
    }
    return s + '<circle class="pt" data-mark r="3"/></svg>';
  }

  /** Las líneas de un gráfico, con el total al final. */
  function linesOf(data, totalName) {
    const lines = data.series.map((se, si) => ({ name: se.name, points: se.points, color: colorOf(si) }));
    if (data.total) lines.push({ name: totalName, points: data.total, color: TOTAL_COLOR, total: true });
    return lines;
  }

  /** Con más cuentas que colores, las que sobran se suman en una línea: un
   *  color repetido no identifica nada (U-09). La tabla las detalla todas. */
  function groupSeries(series) {
    const rest = series.slice(SERIES_COLORS.length);
    if (!rest.length) return series;
    return [...series.slice(0, SERIES_COLORS.length), {
      name: t('Otras cuentas ({n})', { n: rest.length }),
      points: rest[0].points.map((_, i) => NR.fromCents(rest.reduce((s, x) => s + NR.toCents(x.points[i]), 0))),
    }];
  }

  function renderEvolution(boxId, readId, type, totalName, emptyMsg, colName) {
    const box = document.getElementById(boxId);
    const accs = ctx.state.accounts.filter(a => a.type === type);
    if (!ctx.state.entries.length || !accs.length) {
      box.innerHTML = `<p class="muted">${emptyMsg}</p>`;
      return;
    }
    const full = NR.balanceSeries(ctx.state.accounts, ctx.state.entries, 180, undefined, type);
    // Con una sola cuenta de pasivos, el total es la misma línea: sobra (A8).
    // En los activos el total es el patrimonio (resta pasivos): se queda.
    const single = type === 'Pasivo' && full.series.length === 1;
    const data = { ...full, series: groupSeries(full.series), total: single ? null : full.total };
    const last = data.dates.length - 1;
    const chips = data.series.map((se, si) => {
      const arch = ctx.state.accounts.find(a => a.id === se.accountId)?.archived;
      return `<span class="legend-chip"><i class="${si < SERIES_COLORS.length ? 'c' + si : 'rest'}"></i>${ctx.esc(se.name)}${arch ? ` <span class="muted small">${t('(archivada)')}</span>` : ''} <strong>${ctx.fmt(se.points[last])}</strong></span>`;
    }).join('') + (data.total
      ? `<span class="legend-chip total"><i></i>${ctx.esc(totalName)} <strong>${ctx.fmt(data.total[last])}</strong></span>` : '');
    const months = [];
    const now = new Date();
    for (let k = 5; k >= 0; k--) {
      const d = new Date(now.getFullYear(), now.getMonth() - k, 1);
      months.push(d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0'));
    }
    // Archivadas incluidas: el saldo no desaparece.
    const tabRows = NR.monthEndBalances(ctx.state.accounts, ctx.state.entries, months).map((b, i) =>
      `<tr><td>${ctx.esc(NR.monthLabel(months[i]))}</td>` +
        full.series.map(se => `<td class="num">${ctx.fmtNum(b.per[se.accountId] || 0)}</td>`).join('') +
        `<td class="num"><strong>${ctx.fmtNum(type === 'Pasivo' ? b.liabilities : ctx.round2(b.assets - b.liabilities))}</strong></td></tr>`
    ).join('');
    paintBox(box, `<div class="legend">${chips}</div>` + assetsSVG(data, 140, totalName, chartWidth(box)) +
      `<div id="${readId}" class="muted small assets-readout"></div>` +
      `<details class="small muted"><summary>${t('Ver saldos a fin de mes')}</summary>` +
      `<table class="table" aria-label="${t('Saldos a fin de mes')}"><thead><tr><th scope="col">${t('Mes')}</th>` +
      full.series.map(se => `<th scope="col" class="num">${ctx.esc(se.name)}</th>`).join('') +
      `<th scope="col" class="num">${ctx.esc(colName)}</th></tr></thead><tbody>${tabRows}</tbody></table></details>`);
    bindReadout(box, document.getElementById(readId), data, totalName, full.total[last]);
  }

  /** Línea de lectura bajo un gráfico de líneas: el saldo más cercano al puntero
   *  o al toque, y al salir, el último valor. Antes cada saldo era un círculo de
   *  3 px con dos oyentes: más de mil por gráfico, y había que acertar (D-115). */
  function bindReadout(box, readout, data, totalName, lastValue) {
    const svg = box.querySelector('svg'), mark = box.querySelector('[data-mark]');
    const lines = linesOf(data, totalName);
    const say = (i, name, value) => { readout.textContent = `${NR.fmtDateES(data.dates[i])} · ${name}: ${ctx.fmt(value)}`; };
    const showLast = () => {
      mark.setAttribute('class', 'pt');
      say(data.dates.length - 1, totalName, lastValue);
    };
    const point = ev => {
      const { width, height } = svg.viewBox.baseVal, seen = svg.getBoundingClientRect();
      const { X, Y, dayAt } = geometry(data, width, height);
      const i = dayAt((ev.clientX - seen.left) * width / seen.width);
      const y = (ev.clientY - seen.top) * height / seen.height;
      const far = line => Math.abs(Y(line.points[i]) - y);
      const { name, points, color } = lines.reduce((a, b) => (far(b) < far(a) ? b : a));
      for (const [k, v] of Object.entries({ class: 'pt last', cx: X(i), cy: Y(points[i]), fill: color })) mark.setAttribute(k, v);
      say(i, name, points[i]);
    };
    showLast();
    svg.addEventListener('mousemove', point);
    svg.addEventListener('click', point);
    svg.addEventListener('mouseleave', showLast);
  }

  function renderAssets() {
    renderEvolution('assetsBox', 'assetsReadout', 'Activo', t('Patrimonio total'), t('Sin datos de activos todavía.'), t('Patrimonio'));
  }
  function renderLiab() {
    renderEvolution('liabBox', 'liabReadout', 'Pasivo', t('Pasivos totales'), t('Sin datos de pasivos todavía.'), t('Total pasivos'));
  }

  function pnlHTML(tot) {
    const res = ctx.round2(tot.Ingreso - tot.Gasto);
    return `
      <table class="table" aria-label="${t('Cuenta de resultados')}"><tbody>
      <tr><td>${t('Total ingresos')}</td><td class="num">${ctx.fmt(tot.Ingreso)}</td></tr>
      <tr><td>${t('Total gastos')}</td><td class="num">${ctx.fmt(tot.Gasto)}</td></tr>
      <tr><td><strong>${t('Resultado')}</strong></td><td class="num"><strong class="${res < 0 ? 'amount-neg' : 'amount-pos'}">${ctx.fmt(res)}</strong></td></tr>
      </tbody></table>
      <p class="muted small"><span class="dot ${res >= 0 ? 'ok' : 'bad'}" aria-hidden="true"></span> ${res >= 0 ? t('Ganas más de lo que gastas. Sigue así.') : t('Gastas más de lo que ingresas: revisa tus gastos.')}</p>`;
  }

  function setPnlMonth(ym) { pnlMonth = ym; render(); }

  /** B7: cascada del mes, de los ingresos al ahorro, en céntimos exactos. */
  function renderWaterfall(ym) {
    document.getElementById('waterfallMonth').textContent = NR.monthLabel(ym);
    const minM = NR.minMonth(ctx.state.entries);
    document.getElementById('wfPrev').disabled = !minM || ym <= minM;
    document.getElementById('wfNext').disabled = ym >= NR.currentMonth();
    document.getElementById('wfToday').hidden = ym === NR.currentMonth();
    const box = document.getElementById('waterfallBox');
    const flow = NR.monthFlow(ctx.state.accounts, ctx.state.entries, ym);
    const spent = NR.monthlySpend(ctx.state.accounts, ctx.state.entries, ym);
    const gastos = ctx.state.accounts.filter(a => a.type === 'Gasto' && spent[a.id])
      .map(a => ({ name: a.name, value: spent[a.id] }))
      .sort((a, b) => b.value - a.value);
    if (!flow.income && !gastos.length) { box.innerHTML = `<p class="muted">${t('Sin ingresos ni gastos este mes.')}</p>`; return; }
    let cur = NR.toCents(flow.income);
    const steps = [{ name: t('Ingresos'), from: 0, to: flow.income, kind: 'in' }];
    for (const g of topRows(gastos, 7, t('Otros gastos'))) {
      const next = cur - NR.toCents(g.value);
      steps.push({ name: g.name, from: NR.fromCents(cur), to: NR.fromCents(next), kind: 'out' });
      cur = next;
    }
    steps.push({ name: flow.result < 0 ? t('Déficit') : t('Ahorro'), from: 0, to: flow.result, kind: 'total' });
    const rate = NR.savingsRate(flow.income, flow.expense);
    const sentence = flow.result < 0
      ? t('Este mes gastas {amount} más de lo que ingresas.', { amount: ctx.fmt(-flow.result) })
      : (rate === null ? t('Te quedan {amount}.', { amount: ctx.fmt(flow.result) })
        : t('Te quedan {amount} ({pct} de los ingresos).', { amount: ctx.fmt(flow.result), pct: fmtPct(rate) }));
    paintBox(box, `<div role="img" aria-label="${ctx.esc(t('Cascada del mes. ') + sentence)}">${waterfallHTML(steps, { esc: ctx.esc, fmt: ctx.fmt })}</div>` +
      `<p class="small">${ctx.esc(sentence)}</p>` +
      `<details class="small muted"><summary>${t('Ver datos en tabla')}</summary><table class="table" aria-label="${t('Del ingreso al ahorro')}"><thead><tr><th scope="col">${t('Concepto')}</th><th scope="col" class="num">${t('Importe')}</th><th scope="col" class="num">${t('Queda')}</th></tr></thead><tbody>` +
      steps.map(st => `<tr><td class="txt">${ctx.esc(st.name)}</td><td class="num">${ctx.fmtNum(st.kind === 'out' ? -ctx.round2(st.from - st.to) : st.to)}</td><td class="num">${ctx.fmtNum(st.to)}</td></tr>`).join('') +
      `</tbody></table></details>`);
    applyDynamicStyles(box);
  }

  /** B4: tasa de ahorro de los últimos 12 meses, una sola serie y un eje. */
  function renderSavings() {
    const box = document.getElementById('savingsBox');
    const now = NR.currentMonth();
    const rows = [];
    for (let k = 11; k >= 0; k--) {
      const ym = NR.addMonths(now, -k);
      const f = NR.monthFlow(ctx.state.accounts, ctx.state.entries, ym);
      rows.push({ ym, ...f, value: NR.savingsRate(f.income, f.expense),
        label: NR.monthLabel(ym), short: NR.monthShort(ym) });
    }
    if (rows.every(r => r.value === null)) { box.innerHTML = `<p class="muted">${t('Sin ingresos en los últimos 12 meses.')}</p>`; return; }
    const pctFmt = v => (v === null ? t('sin ingresos') : fmtPct(v));
    paintBox(box, columnsSVG(rows, { width: chartWidth(box), color: INCOME_COLOR, esc: ctx.esc, fmt: pctFmt,
      label: t('Tasa de ahorro de los últimos 12 meses'), unit: ' %' }) +
      `<details class="small muted"><summary>${t('Ver datos en tabla')}</summary><table class="table" aria-label="${t('Tasa de ahorro mensual')}"><thead><tr><th scope="col">${t('Mes')}</th><th scope="col" class="num">${t('Ingresos')}</th><th scope="col" class="num">${t('Gastos')}</th><th scope="col" class="num">${t('Tasa')}</th></tr></thead><tbody>` +
      rows.map(r => `<tr><td>${ctx.esc(r.label)}</td><td class="num">${ctx.fmtNum(r.income)}</td><td class="num">${ctx.fmtNum(r.expense)}</td><td class="num">${r.value === null ? '—' : fmtPct(r.value)}</td></tr>`).join('') +
      `</tbody></table></details>`);
  }

  /** B6: calendario del gasto diario (un solo tono, de claro a intenso). */
  function renderHeat() {
    const box = document.getElementById('heatBox');
    const end = todayISO();
    const [y, m, d] = end.split('-').map(Number);
    const from = new Date(Date.UTC(y, m - 1, d) - 26 * 7 * 86400000).toISOString().slice(0, 10);
    const spend = NR.dailySpend(ctx.state.accounts, ctx.state.entries, from, end);
    const days = Object.keys(spend).filter(k => spend[k] > 0);
    if (!days.length) { box.innerHTML = `<p class="muted">${t('Sin gastos en las últimas 26 semanas.')}</p>`; return; }
    const { svg, opacity } = heatmapSVG(spend, { end, weeks: 26, width: chartWidth(box, 520, 260), esc: ctx.esc,
      fmt: ctx.fmt, dateLabel: NR.fmtDateES, color: EXPENSE_COLOR });
    const totalC = days.reduce((s, k) => s + NR.toCents(spend[k]), 0);
    const top = days.sort((a, b) => spend[b] - spend[a] || a.localeCompare(b)).slice(0, 10);
    const scale = opacity.slice(1).map(o => `<i class="heat-swatch" data-o="${o}"></i>`).join('');
    const weeks = weekTotals(spend, end, 26).filter(w => w.days);
    const dayText = iso => `${NR.fmtDateES(iso)} · ${spend[iso] ? ctx.fmt(spend[iso]) : t('sin gasto')}`;
    paintBox(box, `<div class="heat-wrap">${svg}</div>` +
      `<div class="legend small muted" aria-hidden="true"><span>${t('Menos')}</span><span class="heat-scale"><i class="heat-swatch empty"></i>${scale}</span><span>${t('Más')}</span></div>` +
      `<p class="muted small assets-readout" id="heatReadout">${t('Toca o señala un día para ver su gasto.')}</p>` +
      `<p class="small">${ctx.esc(tn(days.length, '{n} día con gasto; {avg} de media en cada uno.', '{n} días con gasto; {avg} de media en cada uno.', { avg: ctx.fmt(NR.fromCents(Math.round(totalC / days.length))) }))}</p>` +
      `<details class="small muted"><summary>${t('Ver los días de más gasto')}</summary><table class="table" aria-label="${t('Días de más gasto')}"><thead><tr><th scope="col">${t('Día')}</th><th scope="col" class="num">${t('Gasto')}</th></tr></thead><tbody>` +
      top.map(k => `<tr><td>${ctx.esc(NR.fmtDateES(k))}</td><td class="num">${ctx.fmtNum(spend[k])}</td></tr>`).join('') +
      `</tbody></table></details>` +
      `<details class="small muted"><summary>${t('Ver el gasto por semanas')}</summary><table class="table" aria-label="${t('Gasto por semanas')}"><thead><tr><th scope="col">${t('Semana del')}</th><th scope="col" class="num">${t('Días con gasto')}</th><th scope="col" class="num">${t('Gasto')}</th></tr></thead><tbody>` +
      weeks.map(w => `<tr><td>${ctx.esc(NR.fmtDateES(w.monday))}</td><td class="num">${w.days}</td><td class="num">${ctx.fmtNum(w.total)}</td></tr>`).join('') +
      `</tbody></table></details>`);
    applyDynamicStyles(box);
    const readout = document.getElementById('heatReadout');
    const say = ev => { if (ev.target.matches('rect.day')) readout.textContent = dayText(ev.target.dataset.d); };
    box.querySelector('svg').addEventListener('mouseover', say);
    box.querySelector('svg').addEventListener('click', say);
  }

  /** Los que se dibujan al ancho de su hueco. */
  function repaintCharts() {
    renderAssets();
    renderLiab();
    renderSavings();
    renderHeat();
  }

  function render() {
    repaintCharts();
    renderWaterfall(wfMonth);
    const tot = ctx.totalsByAccount();
    let td = 0, th = 0;
    document.getElementById('trialTable').querySelector('tbody').innerHTML = ctx.state.accounts
      .filter(a => ((tot[a.id]?.debit || 0) || (tot[a.id]?.credit || 0)))
      .map(a => {
        const d = tot[a.id].debit, h = tot[a.id].credit; td = ctx.round2(td + d); th = ctx.round2(th + h);
        return `<tr><td class="txt">${ctx.esc(a.code + ' · ' + a.name)}</td><td>${ctx.esc(t(a.type))}</td><td class="num">${ctx.fmtNum(d)}</td><td class="num">${ctx.fmtNum(h)}</td><td class="num"><strong>${ctx.fmt(ctx.balanceOf(a, tot))}</strong></td></tr>`;
      }).join('') || `<tr><td colspan="5" class="muted">${t('Sin movimientos todavía.')}</td></tr>`;
    document.getElementById('trialDebe').textContent = ctx.fmtNum(td);
    document.getElementById('trialHaber').textContent = ctx.fmtNum(th);
    document.getElementById('trialSaldo').textContent = td === th ? '✓ ' + ctx.fmtNum(td) : t('✗ descuadre');
    const mEntries = pnlMonthly ? NR.entriesOfMonth(ctx.state.entries, pnlMonth) : null;
    const tt = pnlMonthly ? NR.typeTotals(ctx.state.accounts, mEntries) : ctx.typeTotals();
    document.getElementById('pnlBox').innerHTML = (pnlMonthly && !mEntries.length)
      ? `<p class="muted">${t('Sin movimientos este mes.')}</p>`
      : pnlHTML(tt);
    document.getElementById('pnlMonthNav').hidden = !pnlMonthly;
    document.getElementById('pnlViewToggle').textContent = pnlMonthly ? t('Volver a la vista acumulada') : t('Vista mensual');
    if (pnlMonthly) {
      document.getElementById('pnlMonthLabel').textContent = NR.monthLabel(pnlMonth);
      const minM = NR.minMonth(ctx.state.entries);
      document.getElementById('pnlPrev').disabled = !minM || pnlMonth <= minM;
      document.getElementById('pnlNext').disabled = pnlMonth >= NR.currentMonth();
      document.getElementById('pnlToday').hidden = pnlMonth === NR.currentMonth();
    }
    // Un balance es un saldo a una fecha: en la vista mensual cuenta todo lo
    // anterior al cierre del mes, no solo lo movido en él (D-41).
    const end = NR.monthEnd(pnlMonth);
    const bal = pnlMonthly
      ? NR.typeTotals(ctx.state.accounts, ctx.state.entries.filter(e => (e.date || '') <= end)) : tt;
    const res = ctx.round2(bal.Ingreso - bal.Gasto);
    const net = ctx.round2(bal.Activo - bal.Pasivo);
    document.getElementById('balanceBox').innerHTML = `
      ${pnlMonthly ? `<p class="muted small">${t('Saldos a {date}.', { date: NR.fmtDateES(end) })}</p>` : ''}
      <table class="table" aria-label="${t('Balance general')}"><tbody>
      <tr><td>${t('Activo (tienes)')}</td><td class="num">${ctx.fmt(bal.Activo)}</td></tr>
      <tr><td>${t('Pasivo (debes)')}</td><td class="num">${ctx.fmt(bal.Pasivo)}</td></tr>
      <tr><td>${t('Patrimonio base')}</td><td class="num">${ctx.fmt(bal.Patrimonio)}</td></tr>
      <tr><td>${pnlMonthly ? t('Resultado acumulado') : t('Resultado del ejercicio')}</td><td class="num">${ctx.fmt(res)}</td></tr>
      <tr><td><strong>${t('Patrimonio neto')}</strong></td><td class="num"><strong>${ctx.fmt(net)}</strong></td></tr>
      </tbody></table>
      <p class="muted small">${ctx.round2(bal.Patrimonio + res) === net ? t('✓ Activo − Pasivo = Patrimonio + Resultado.') : t('✗ El balance no cuadra.')}</p>`;
  }

  function reset() {
    pnlMonthly = false;
    pnlMonth = NR.currentMonth();
    wfMonth = NR.currentMonth();
  }

  function bind() {
    document.getElementById('pnlViewToggle').addEventListener('click', () => {
      pnlMonthly = !pnlMonthly;
      if (pnlMonthly) pnlMonth = NR.currentMonth();
      render();
    });
    document.getElementById('pnlPrev').addEventListener('click', () => setPnlMonth(NR.addMonths(pnlMonth, -1)));
    document.getElementById('pnlNext').addEventListener('click', () => setPnlMonth(NR.addMonths(pnlMonth, 1)));
    document.getElementById('pnlToday').addEventListener('click', () => setPnlMonth(NR.currentMonth()));
    const setWf = ym => { wfMonth = ym; renderWaterfall(wfMonth); };
    document.getElementById('wfPrev').addEventListener('click', () => setWf(NR.addMonths(wfMonth, -1)));
    document.getElementById('wfNext').addEventListener('click', () => setWf(NR.addMonths(wfMonth, 1)));
    document.getElementById('wfToday').addEventListener('click', () => setWf(NR.currentMonth()));
  }

  return { render, repaintCharts, reset, bind, lineSVG: assetsSVG, bindReadout };
}
