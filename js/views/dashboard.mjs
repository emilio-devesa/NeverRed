/* NeverRed — vista de inicio: saldos, gráfica de flujo y avisos de presupuesto. */
export function createDashboardView(ctx) {
  function setKpi(id, v) {
    const el = document.getElementById(id);
    el.textContent = ctx.fmt(v);
    el.style.color = v < 0 ? 'var(--red)' : (v > 0 && id === 'kpiResult' ? 'var(--green)' : 'var(--text)');
  }

  function last6Months() {
    const out = []; const d = new Date(); d.setDate(1);
    for (let i = 5; i >= 0; i--) {
      const x = new Date(d); x.setMonth(d.getMonth() - i); out.push(x.toISOString().slice(0, 7));
    }
    return out;
  }

  function drawChart() {
    const cv = document.getElementById('chartFlow'); const g = cv.getContext('2d');
    const W = cv.width, H = cv.height; g.clearRect(0, 0, W, H);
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
    const max = Math.max(1, ...data.map(d => Math.max(d.inc, d.exp)));
    const bw = W / (data.length * 3);
    data.forEach((d, i) => {
      const x = i * (W / data.length) + W / data.length / 2;
      const hi = (d.inc / max) * (H - 40), he = (d.exp / max) * (H - 40);
      g.fillStyle = '#22c55e'; g.fillRect(x - bw - 2, H - 20 - hi, bw, hi);
      g.fillStyle = '#ef4444'; g.fillRect(x + 2, H - 20 - he, bw, he);
      g.fillStyle = '#9aa5b4'; g.font = '11px system-ui'; g.textAlign = 'center';
      g.fillText(d.m, x, H - 6);
    });
    g.fillStyle = '#9aa5b4'; g.textAlign = 'left';
    g.fillStyle = '#22c55e'; g.fillRect(8, 8, 10, 10);
    g.fillStyle = '#9aa5b4'; g.fillText('Ingresos', 22, 17);
    g.fillStyle = '#ef4444'; g.fillRect(95, 8, 10, 10);
    g.fillStyle = '#9aa5b4'; g.fillText('Gastos', 109, 17);
    document.getElementById('chartFlowData').innerHTML =
      `<table class="table" aria-label="Ingresos y gastos de los últimos 6 meses"><thead><tr><th scope="col">Mes</th><th scope="col" class="num">Ingresos</th><th scope="col" class="num">Gastos</th></tr></thead><tbody>` +
      data.map(d => `<tr><td>${d.m}</td><td class="num">${ctx.fmt(d.inc)}</td><td class="num">${ctx.fmt(d.exp)}</td></tr>`).join('') +
      `</tbody></table>`;
  }

  function renderBudgetAlerts() {
    const m = ctx.todayISO().slice(0, 7);
    const spent = {};
    for (const e of ctx.state.entries) {
      if (!e.date.startsWith(m)) continue;
      for (const l of e.lines) {
        const a = ctx.accById(l.accountId);
        if (a && a.type === 'Gasto') spent[a.id] = ctx.round2((spent[a.id] || 0) + (Number(l.debit) || 0) - (Number(l.credit) || 0));
      }
    }
    const hits = ctx.state.accounts
      .filter(a => a.type === 'Gasto' && !a.archived && Number(ctx.state.budgets[a.id]) > 0)
      .map(a => ({ a, s: spent[a.id] || 0, b: Number(ctx.state.budgets[a.id]) }))
      .filter(x => x.s / x.b >= 0.8);
    const card = document.getElementById('budgetAlertsCard');
    card.hidden = !hits.length;
    document.getElementById('budgetAlerts').innerHTML = hits.map(x =>
      `<div class="alert-row"><span>${x.s > x.b ? '🔴' : '🟡'}</span>
       <span>${ctx.esc(x.a.name)}: ${ctx.fmt(x.s)} de ${ctx.fmt(x.b)}</span>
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
    const rec = [...ctx.state.entries].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 5);
    document.getElementById('recentList').innerHTML = rec.length ? rec.map(ctx.views.journal.entryCard).join('')
      : '<p class="muted">Aún no hay asientos. Crea el primero con “+ Nuevo asiento”.</p>';
    drawChart();
    renderBudgetAlerts();
  }

  function bind() {
    document.getElementById('budgetAlerts').addEventListener('click', ev => {
      if (ev.target.dataset.goto) ctx.switchTab(ev.target.dataset.goto);
    });
  }

  return { render, bind, drawChart, renderBudgetAlerts, last6Months };
}
