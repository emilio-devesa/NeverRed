/* NeverRed — vista de inicio: saldos, gráfica de flujo y avisos de presupuesto. */
import { NR } from '../core/nr.mjs';
import { EXPENSE_COLOR, INCOME_COLOR } from '../core/constants.mjs';
import { niceTicks, prepareCanvas, themeColor } from '../core/util.mjs';
import { fmtTick } from '../core/format.mjs';

export function createDashboardView(ctx) {
  function setKpi(id, v) {
    const el = document.getElementById(id);
    el.textContent = ctx.fmt(v);
    el.style.color = v < 0 ? 'var(--red-text)' : (v > 0 && id === 'kpiResult' ? 'var(--green-text)' : 'var(--text)');
  }

  function last6Months() {
    return [5, 4, 3, 2, 1, 0].map(i => NR.addMonths(NR.currentMonth(), -i));
  }

  function drawChart() {
    const W = 600, H = 260;
    const g = prepareCanvas(document.getElementById('chartFlow'), W, H);
    const ink = themeColor('--muted');
    const months = last6Months();
    const data = months.map(m => {
      let inc = 0, exp = 0;
      for (const e of ctx.state.entries) {
        if (!e.date.startsWith(m)) continue;
        for (const l of e.lines) {
          const a = ctx.accById(l.accountId); if (!a) continue;
          if (a.type === 'Ingreso') inc += (Number(l.credit) || 0) - (Number(l.debit) || 0);
          if (a.type === 'Gasto') exp += (Number(l.debit) || 0) - (Number(l.credit) || 0);
        }
      }
      return { m: m.slice(5), inc: ctx.round2(inc), exp: ctx.round2(exp) };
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
       <span><span class="sr-only">${x.level === 'over' ? 'Superado. ' : 'Cerca del límite. '}</span>${ctx.esc(x.a.name)}: ${ctx.fmt(x.s)} de ${ctx.fmt(x.b)}</span>
       <button class="btn ghost small" data-goto="informes">Ver</button></div>`).join('');
  }

  function render() {
    document.getElementById('userName').textContent = ctx.state.user.name || 'contable';
    const tt = ctx.typeTotals();
    const net = ctx.round2(tt.Activo - tt.Pasivo);
    const m = ctx.todayISO().slice(0, 7);
    let inc = 0, exp = 0;
    for (const e of ctx.state.entries) {
      if (!e.date.startsWith(m)) continue;
      for (const l of e.lines) {
        const a = ctx.accById(l.accountId); if (!a) continue;
        if (a.type === 'Ingreso') inc += (Number(l.credit) || 0) - (Number(l.debit) || 0);
        if (a.type === 'Gasto') exp += (Number(l.debit) || 0) - (Number(l.credit) || 0);
      }
    }
    const res = ctx.round2(inc - exp);
    setKpi('kpiNet', net); setKpi('kpiAssets', tt.Activo); setKpi('kpiLiab', tt.Pasivo); setKpi('kpiResult', res);
    const ok = ctx.isBooksBalanced();
    const badge = document.getElementById('balanceBadge');
    badge.textContent = ok ? '✓ Cuadrado' : '✗ Descuadre';
    badge.className = 'badge ' + (ok ? 'ok' : 'bad');
    document.getElementById('equationStatus').textContent =
      `${ctx.fmt(tt.Activo)} = ${ctx.fmt(tt.Pasivo)} + ${ctx.fmt(tt.Patrimonio)} + (${ctx.fmt(tt.Ingreso)} − ${ctx.fmt(tt.Gasto)})` + (ok ? '  ✓ todo cuadra' : '  ✗ revisa tus asientos');
    const rec = [...ctx.state.entries].sort((a, b) => NR.compareEntries(b, a)).slice(0, 5);
    document.getElementById('recentList').innerHTML = rec.length ? rec.map(ctx.views.journal.entryCard).join('')
      : '<p class="muted">Aún no hay asientos. Crea el primero con “+ Nuevo asiento”.</p>';
    drawChart();
    renderBudgetAlerts();
    ctx.backup.renderBackupReminder(); // con el primer asiento ya hay algo que copiar
  }

  function bind() {
    document.getElementById('budgetAlerts').addEventListener('click', ev => {
      if (ev.target.dataset.goto) ctx.switchTab(ev.target.dataset.goto);
    });
  }

  return { render, bind, drawChart, renderBudgetAlerts, last6Months };
}
