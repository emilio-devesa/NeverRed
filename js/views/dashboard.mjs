/* NeverRed — vista de inicio: saldos, gráfica de flujo y avisos de presupuesto. */
import { NR } from '../core/nr.mjs';
import { EXPENSE_COLOR, INCOME_COLOR } from '../core/constants.mjs';
import { applyDynamicStyles, chartWidth, niceTicks, prepareCanvas, themeColor } from '../core/util.mjs';
import { fmtPct, fmtTick } from '../core/format.mjs';
import { hbarsHTML, topRows } from '../ui/charts.mjs';

const monthName = ym => NR.MESES[Number(ym.slice(5, 7)) - 1];

/** «hasta el día 23», o «entero» si ese día ya cierra el mes comparado. */
function upToText(ym, day) {
  return day >= Number(NR.monthEnd(ym).slice(8, 10)) ? 'entero' : `hasta el día ${day}`;
}

export function createDashboardView(ctx) {
  function setKpi(id, v) {
    const el = document.getElementById(id);
    el.textContent = ctx.fmt(v);
    el.style.color = v < 0 ? 'var(--red-text)' : (v > 0 && id === 'kpiResult' ? 'var(--green-text)' : 'var(--text)');
  }

  function last6Months() {
    return [5, 4, 3, 2, 1, 0].map(i => NR.addMonths(NR.currentMonth(), -i));
  }

  /** B5: cambio frente al mes anterior, con flecha y palabras: el color no
   *  dice si es bueno (en el pasivo, subir es malo). */
  function setDelta(id, now, before, words) {
    const el = document.getElementById(id);
    const d = ctx.round2(now - before);
    // La flecha es solo visual: un lector de pantalla leería «triángulo negro».
    const arrow = d > 0 ? '▲' : d < 0 ? '▼' : '=';
    const text = d > 0 ? `${ctx.fmt(d)} ${words[0]}` : d < 0 ? `${ctx.fmt(-d)} ${words[1]}` : words[2];
    el.innerHTML = `<span aria-hidden="true">${arrow}</span> ${ctx.esc(text)}`;
  }

  function drawChart() {
    // A7: el lienzo mide lo que su hueco, para que la letra no encoja en el móvil.
    const cv = document.getElementById('chartFlow');
    const W = chartWidth(cv.parentElement, 600, 300), H = W < 420 ? 220 : 260;
    const g = prepareCanvas(cv, W, H);
    const ink = themeColor('--muted');
    const months = last6Months();
    // En céntimos exactos, con la misma cuenta que los informes.
    const data = months.map(m => {
      const f = NR.monthFlow(ctx.state.accounts, ctx.state.entries, m);
      return { m: m.slice(5), inc: f.income, exp: f.expense };
    });
    // Escala con importes redondos: sin ella las barras no decían cuánto (U-21).
    const scale = niceTicks(0, Math.max(1, ...data.map(d => Math.max(d.inc, d.exp))), 4);
    const padL = 56, padR = 8, padT = 28, padB = 22;
    const plotH = H - padT - padB, plotW = W - padL - padR;
    const Y = v => padT + plotH - (v / scale.hi) * plotH;
    g.font = '11px system-ui';
    g.textAlign = 'right'; g.textBaseline = 'middle';
    g.strokeStyle = themeColor('--line'); g.lineWidth = 1;
    for (const v of scale.ticks) {
      const y = Math.round(Y(v)) + 0.5;
      g.beginPath(); g.moveTo(padL, y); g.lineTo(W - padR, y); g.stroke();
      g.fillStyle = ink; g.fillText(fmtTick(v, scale.decimals), padL - 6, y);
    }
    g.textBaseline = 'alphabetic';
    const slot = plotW / data.length;
    const bw = slot / 3;
    data.forEach((d, i) => {
      const x = padL + i * slot + slot / 2;
      const hi = Math.max(0, padT + plotH - Y(d.inc)), he = Math.max(0, padT + plotH - Y(d.exp));
      g.fillStyle = INCOME_COLOR; g.fillRect(x - bw - 2, padT + plotH - hi, bw, hi);
      g.fillStyle = EXPENSE_COLOR; g.fillRect(x + 2, padT + plotH - he, bw, he);
      g.fillStyle = ink; g.textAlign = 'center';
      g.fillText(NR.monthLabel(months[i]).slice(0, 3).toLowerCase(), x, H - 6);
    });
    g.fillStyle = ink; g.textAlign = 'left';
    g.fillStyle = INCOME_COLOR; g.fillRect(padL, 8, 10, 10);
    g.fillStyle = ink; g.fillText('Ingresos', padL + 14, 17);
    g.fillStyle = EXPENSE_COLOR; g.fillRect(padL + 87, 8, 10, 10);
    g.fillStyle = ink; g.fillText('Gastos', padL + 101, 17);
    document.getElementById('chartFlowData').innerHTML =
      `<table class="table" aria-label="Ingresos y gastos de los últimos 6 meses"><thead><tr><th scope="col">Mes</th><th scope="col" class="num">Ingresos</th><th scope="col" class="num">Gastos</th></tr></thead><tbody>` +
      data.map(d => `<tr><td>${d.m}</td><td class="num">${ctx.fmt(d.inc)}</td><td class="num">${ctx.fmt(d.exp)}</td></tr>`).join('') +
      `</tbody></table>`;
  }

  function renderBudgetAlerts() {
    const spent = NR.monthlySpend(ctx.state.accounts, ctx.state.entries, NR.currentMonth());
    const hits = ctx.state.accounts
      .filter(a => a.type === 'Gasto' && !a.archived)
      .map(a => ({ a, s: spent[a.id], b: ctx.state.budgets[a.id], level: NR.budgetStatus(spent[a.id], ctx.state.budgets[a.id]).level }))
      .filter(x => x.level === 'warn' || x.level === 'over');
    const card = document.getElementById('budgetAlertsCard');
    card.hidden = !hits.length;
    document.getElementById('budgetAlerts').innerHTML = hits.map(x =>
      `<div class="alert-row"><span class="dot ${x.level === 'over' ? 'bad' : 'warn'}" aria-hidden="true"></span>
       <span><strong>${x.level === 'over' ? 'Superado' : 'Cerca del límite'}</strong> · ${ctx.esc(x.a.name)}: ${ctx.fmt(x.s)} de ${ctx.fmt(x.b)}</span>
       <button class="btn ghost small" data-goto="presupuestos">Ver</button></div>`).join('');
  }

  /** B1: en qué se va el dinero este mes, de más a menos, con la media de los
   *  tres meses anteriores hasta el mismo día como marca: comparar un mes a
   *  medias con meses enteros diría siempre que se gasta menos. */
  function renderSpend() {
    const ym = NR.currentMonth();
    const day = Number(ctx.todayISO().slice(8, 10));
    document.getElementById('spendMonth').textContent = monthName(ym);
    const box = document.getElementById('spendBox');
    const now = NR.monthlySpend(ctx.state.accounts, ctx.state.entries, ym);
    const prev = [1, 2, 3].map(k => NR.monthlySpend(ctx.state.accounts, ctx.state.entries, NR.addMonths(ym, -k), day));
    const avgText = day >= 28 ? 'la media de los tres meses anteriores' : `la media de los tres meses anteriores hasta el día ${day}`;
    const rows = ctx.state.accounts.filter(a => a.type === 'Gasto' && (now[a.id] || prev.some(p => p[a.id])))
      .map(a => ({ name: a.name, value: now[a.id] || 0,
        avg: NR.fromCents(Math.round(prev.reduce((s, p) => s + NR.toCents(p[a.id] || 0), 0) / 3)) }))
      .filter(r => r.value > 0)
      .sort((a, b) => b.value - a.value);
    if (!rows.length) { box.innerHTML = '<p class="muted">Aún no hay gastos este mes.</p>'; return; }
    const total = NR.fromCents(rows.reduce((s, r) => s + NR.toCents(r.value), 0));
    const shown = topRows(rows, 6, 'Otros');
    const hasAvg = shown.some(r => r.avg > 0);
    box.innerHTML = `<div role="img" aria-label="${ctx.esc(`Gasto de ${monthName(ym)} por categoría: ` + shown.map(r => `${r.name} ${ctx.fmt(r.value)}`).join(', '))}">` +
      hbarsHTML(shown, { esc: ctx.esc, fmt: ctx.fmt, total, avgLabel: avgText.charAt(0).toUpperCase() + avgText.slice(1) }) + '</div>' +
      `<p class="muted small">Total: ${ctx.fmt(total)}.${hasAvg ? ` La raya vertical es ${avgText}.` : ''}</p>` +
      `<details class="small muted"><summary>Ver datos en tabla</summary><table class="table" aria-label="Gasto del mes por categoría"><thead><tr><th scope="col">Categoría</th><th scope="col" class="num">Este mes</th><th scope="col" class="num">${day >= 28 ? 'Media 3 meses' : `Media 3 meses (hasta el día ${day})`}</th></tr></thead><tbody>` +
      rows.map(r => `<tr><td>${ctx.esc(r.name)}</td><td class="num">${ctx.fmtNum(r.value)}</td><td class="num">${ctx.fmtNum(r.avg)}</td></tr>`).join('') +
      `</tbody></table></details>`;
    applyDynamicStyles(box);
  }

  /** A2: una fila por asiento; al pulsarla se abre para editar. */
  function recentRow(e) {
    const { d } = ctx.entryTotal(e);
    return `<button class="recent-row" type="button" data-edit="${ctx.esc(e.id)}" aria-label="${ctx.esc(`Editar asiento del ${NR.fmtDateES(e.date)}: ${e.desc}, ${ctx.fmt(d)}`)}">` +
      `<time>${ctx.esc(NR.fmtDateES(e.date))}</time><span class="recent-desc">${ctx.esc(e.desc)}</span><span class="amount">${ctx.fmt(d)}</span></button>`;
  }

  function render() {
    document.getElementById('userName').textContent = ctx.state.user.name || 'contable';
    const tt = ctx.typeTotals();
    const net = ctx.round2(tt.Activo - tt.Pasivo);
    const today = ctx.todayISO();
    const m = today.slice(0, 7), day = Number(today.slice(8, 10));
    const flow = NR.monthFlow(ctx.state.accounts, ctx.state.entries, m);
    const inc = flow.income, exp = flow.expense, res = flow.result;
    setKpi('kpiNet', net); setKpi('kpiAssets', tt.Activo); setKpi('kpiLiab', tt.Pasivo); setKpi('kpiResult', res);
    const pm = NR.addMonths(m, -1), pmName = monthName(pm);
    const pEnd = NR.monthEnd(pm);
    const bt = NR.typeTotals(ctx.state.accounts, ctx.state.entries.filter(e => (e.date || '') <= pEnd));
    const since = ['más que a fin de ' + pmName, 'menos que a fin de ' + pmName, 'igual que a fin de ' + pmName];
    setDelta('kpiNetDelta', net, ctx.round2(bt.Activo - bt.Pasivo), since);
    setDelta('kpiAssetsDelta', tt.Activo, bt.Activo, since);
    setDelta('kpiLiabDelta', tt.Pasivo, bt.Pasivo, since);
    // Un mes a medias contra el anterior a la misma altura, no contra entero.
    const upTo = upToText(pm, day);
    setDelta('kpiResultDelta', res, NR.monthFlow(ctx.state.accounts, ctx.state.entries, pm, day).result,
      [`más que en ${pmName} ${upTo}`, `menos que en ${pmName} ${upTo}`, `igual que en ${pmName} ${upTo}`]);
    const rate = NR.savingsRate(inc, exp);
    document.getElementById('savingsRate').textContent = rate === null
      ? `Tasa de ahorro de ${monthName(m)}: sin ingresos todavía, no se calcula.`
      : `Tasa de ahorro de ${monthName(m)}: ${fmtPct(rate)} de los ingresos${rate < 0 ? ' (gastas más de lo que ingresas)' : ''}.`;
    const ok = ctx.isBooksBalanced();
    const badge = document.getElementById('balanceBadge');
    badge.textContent = ok ? '✓ Cuadrado' : '✗ Descuadre';
    badge.className = 'badge ' + (ok ? 'ok' : 'bad');
    document.getElementById('equationStatus').textContent =
      `${ctx.fmt(tt.Activo)} = ${ctx.fmt(tt.Pasivo)} + ${ctx.fmt(tt.Patrimonio)} + (${ctx.fmt(tt.Ingreso)} − ${ctx.fmt(tt.Gasto)})` + (ok ? '  ✓ todo cuadra' : '  ✗ revisa tus asientos');
    const rec = [...ctx.state.entries].sort((a, b) => NR.compareEntries(b, a)).slice(0, 5);
    document.getElementById('recentList').innerHTML = rec.length ? rec.map(recentRow).join('')
      : '<p class="muted">Aún no hay asientos. Crea el primero con “+ Nuevo asiento”.</p>';
    drawChart();
    renderSpend();
    renderBudgetAlerts();
    ctx.backup.renderBackupReminder(); // con el primer asiento ya hay algo que copiar
  }

  function bind() {
    document.getElementById('budgetAlerts').addEventListener('click', ev => {
      if (ev.target.dataset.goto) ctx.switchTab(ev.target.dataset.goto);
    });
    document.getElementById('btnRecentDiario').addEventListener('click', () => ctx.switchTab('diario'));
  }

  return { render, bind, renderBudgetAlerts, last6Months };
}
