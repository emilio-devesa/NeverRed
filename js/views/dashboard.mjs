/* NeverRed — vista de inicio: saldos, gráfica de flujo y avisos de presupuesto. */
import { NR } from '../core/nr.mjs';
import { EXPENSE_COLOR, INCOME_COLOR } from '../core/constants.mjs';
import { applyDynamicStyles, boldWidth, chartWidth, niceTicks, paintBox, prepareCanvas, themeColor } from '../core/util.mjs';
import { axisWidth, fmtPct, fmtTick, monthForms, personName } from '../core/format.mjs';
import { hbarsHTML, topRows } from '../ui/charts.mjs';
import { t } from '../i18n/i18n.mjs';

const monthName = ym => NR.MESES[Number(ym.slice(5, 7)) - 1];

/** «hasta el día 23», o «entero» si ese día ya cierra el mes comparado. */
function upToText(ym, day) {
  return day >= Number(NR.monthEnd(ym).slice(8, 10)) ? t('entero') : t('hasta el día {day}', { day });
}

export function createDashboardView(ctx) {
  function setKpi(id, v) {
    const el = document.getElementById(id);
    el.textContent = ctx.fmt(v);
    el.style.color = v < 0 ? 'var(--red-text)' : (v > 0 && id === 'kpiResult' ? 'var(--green-text)' : 'var(--text)');
    return el.textContent;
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

  function repaintCharts() {
    // A7: el lienzo mide lo que su hueco, para que la letra no encoja en el móvil.
    const cv = document.getElementById('chartFlow');
    const W = chartWidth(cv.parentElement, 600, 300), H = W < 420 ? 220 : 260;
    const g = prepareCanvas(cv, W, H);
    const ink = themeColor('--muted');
    const months = last6Months();
    // En céntimos exactos, con la misma cuenta que los informes.
    const data = months.map(m => {
      const f = NR.monthFlow(ctx.state.accounts, ctx.state.entries, m);
      return { m: NR.monthLabel(m), inc: f.income, exp: f.expense };
    });
    // Escala con importes redondos: sin ella las barras no decían cuánto (U-21).
    const scale = niceTicks(0, Math.max(1, ...data.map(d => Math.max(d.inc, d.exp))), 4);
    const padL = axisWidth(scale, 11), padR = 8, padT = 28, padB = 22;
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
      g.fillText(NR.monthShort(months[i]).toLowerCase(), x, H - 6);
    });
    g.fillStyle = ink; g.textAlign = 'left';
    g.fillStyle = INCOME_COLOR; g.fillRect(padL, 8, 10, 10);
    g.fillStyle = ink; g.fillText(t('Ingresos'), padL + 14, 17);
    g.fillStyle = EXPENSE_COLOR; g.fillRect(padL + 87, 8, 10, 10);
    g.fillStyle = ink; g.fillText(t('Gastos'), padL + 101, 17);
    document.getElementById('chartFlowData').innerHTML =
      `<table class="table" aria-label="${t('Ingresos y gastos de los últimos 6 meses')}"><thead><tr><th scope="col">${t('Mes')}</th><th scope="col" class="num">${t('Ingresos')}</th><th scope="col" class="num">${t('Gastos')}</th></tr></thead><tbody>` +
      data.map(d => `<tr><td>${ctx.esc(d.m)}</td><td class="num">${ctx.fmt(d.inc)}</td><td class="num">${ctx.fmt(d.exp)}</td></tr>`).join('') +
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
       <span><strong>${x.level === 'over' ? t('Superado') : t('Cerca del límite')}</strong> · ${ctx.esc(x.a.name)}: ${t('{spent} de {limit}', { spent: ctx.fmt(x.s), limit: ctx.fmt(x.b) })}</span>
       <button class="btn ghost small" data-goto="presupuestos">${t('Ver')}</button></div>`).join('');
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
    const avgText = day >= 28 ? t('la media de los tres meses anteriores') : t('la media de los tres meses anteriores hasta el día {day}', { day });
    const rows = ctx.state.accounts.filter(a => a.type === 'Gasto' && (now[a.id] || prev.some(p => p[a.id])))
      .map(a => ({ name: a.name, value: now[a.id] || 0,
        avg: NR.fromCents(Math.round(prev.reduce((s, p) => s + NR.toCents(p[a.id] || 0), 0) / 3)) }))
      .filter(r => r.value > 0)
      .sort((a, b) => b.value - a.value);
    if (!rows.length) { box.innerHTML = `<p class="muted">${t('Aún no hay gastos este mes.')}</p>`; return; }
    const total = NR.fromCents(rows.reduce((s, r) => s + NR.toCents(r.value), 0));
    const shown = topRows(rows, 6, t('Otros'));
    const hasAvg = shown.some(r => r.avg > 0);
    paintBox(box, `<div role="img" aria-label="${ctx.esc(t('Gasto de {month} por categoría: {list}', { ...monthForms(monthName(ym)), list: shown.map(r => `${r.name} ${ctx.fmt(r.value)}`).join(', ') }))}">` +
      hbarsHTML(shown, { esc: ctx.esc, fmt: ctx.fmt, total, avgLabel: avgText.charAt(0).toUpperCase() + avgText.slice(1) }) + '</div>' +
      `<p class="muted small">${ctx.esc(t('Total: {total}.', { total: ctx.fmt(total) }))}${hasAvg ? ' ' + ctx.esc(t('La raya vertical es {what}.', { what: avgText })) : ''}</p>` +
      `<details class="small muted"><summary>${t('Ver datos en tabla')}</summary><table class="table" aria-label="${t('Gasto del mes por categoría')}"><thead><tr><th scope="col">${t('Categoría')}</th><th scope="col" class="num">${t('Este mes')}</th><th scope="col" class="num">${day >= 28 ? t('Media 3 meses') : t('Media 3 meses (hasta el día {day})', { day })}</th></tr></thead><tbody>` +
      rows.map(r => `<tr><td class="txt">${ctx.esc(r.name)}</td><td class="num">${ctx.fmtNum(r.value)}</td><td class="num">${ctx.fmtNum(r.avg)}</td></tr>`).join('') +
      `</tbody></table></details>`);
    applyDynamicStyles(box);
  }

  /** A2: cada asiento con sus líneas de debe y haber, como en el diario, y un
   *  botón «Editar» que lo abre. */
  function recentRow(e) {
    const { d } = ctx.entryTotal(e);
    const date = NR.fmtDateES(e.date);
    const lines = e.lines.map(l => {
      const a = ctx.accById(l.accountId);
      return `<tr><td>${ctx.esc(a ? `${a.code} · ${a.name}` : t('Cuenta eliminada'))}</td><td class="num">${l.debit ? ctx.fmtNum(l.debit) : ''}</td><td class="num">${l.credit ? ctx.fmtNum(l.credit) : ''}</td></tr>`;
    }).join('');
    return `<article class="recent-entry">` +
      `<div class="entry-head"><time datetime="${ctx.esc(e.date)}">${ctx.esc(date)}</time><strong>${ctx.esc(e.desc)}</strong><span class="amount">${ctx.fmt(d)}</span>` +
      `<button class="btn ghost small" type="button" data-edit="${ctx.esc(e.id)}" aria-label="${ctx.esc(t('Editar asiento del {date}: {desc}, {amount}', { date, desc: e.desc, amount: ctx.fmt(d) }))}">${t('Editar')}</button></div>` +
      `<table class="entry-lines" aria-label="${t('Líneas del asiento')}"><colgroup><col /><col class="amt" /><col class="amt" /></colgroup>` +
      `<thead><tr><th scope="col">${t('Cuenta')}</th><th scope="col" class="num">${t('Debe')}</th><th scope="col" class="num">${t('Haber')}</th></tr></thead>` +
      `<tbody>${lines}</tbody></table></article>`;
  }

  function render() {
    document.getElementById('userName').textContent = personName(ctx.state.user.name);
    const tt = ctx.typeTotals();
    const net = ctx.round2(tt.Activo - tt.Pasivo);
    const today = ctx.todayISO();
    const m = today.slice(0, 7), day = Number(today.slice(8, 10));
    const flow = NR.monthFlow(ctx.state.accounts, ctx.state.entries, m);
    const inc = flow.income, exp = flow.expense, res = flow.result;
    // El más ancho decide la letra de los cuatro y si caben de dos en dos (`.kpi`, styles.css).
    const shown = [setKpi('kpiNet', net), setKpi('kpiAssets', tt.Activo), setKpi('kpiLiab', tt.Pasivo), setKpi('kpiResult', res)];
    document.getElementById('view-inicio').style.setProperty('--em', (boldWidth(shown) * 1.02).toFixed(2));
    const pm = NR.addMonths(m, -1), prev = monthForms(monthName(pm)), current = monthForms(monthName(m));
    const pEnd = NR.monthEnd(pm);
    const bt = NR.typeTotals(ctx.state.accounts, ctx.state.entries.filter(e => (e.date || '') <= pEnd));
    const since = [t('más que a fin de {month}', prev), t('menos que a fin de {month}', prev), t('igual que a fin de {month}', prev)];
    setDelta('kpiNetDelta', net, ctx.round2(bt.Activo - bt.Pasivo), since);
    setDelta('kpiAssetsDelta', tt.Activo, bt.Activo, since);
    setDelta('kpiLiabDelta', tt.Pasivo, bt.Pasivo, since);
    // Un mes a medias contra el anterior a la misma altura, no contra entero.
    const upTo = upToText(pm, day);
    setDelta('kpiResultDelta', res, NR.monthFlow(ctx.state.accounts, ctx.state.entries, pm, day).result,
      [t('más que en {month} {upTo}', { ...prev, upTo }), t('menos que en {month} {upTo}', { ...prev, upTo }), t('igual que en {month} {upTo}', { ...prev, upTo })]);
    const rate = NR.savingsRate(inc, exp);
    document.getElementById('savingsRate').textContent = rate === null
      ? t('Tasa de ahorro de {month}: sin ingresos todavía, no se calcula.', current)
      : (rate < 0 ? t('Tasa de ahorro de {month}: {pct} de los ingresos (gastas más de lo que ingresas).', { ...current, pct: fmtPct(rate) })
        : t('Tasa de ahorro de {month}: {pct} de los ingresos.', { ...current, pct: fmtPct(rate) }));
    const ok = ctx.isBooksBalanced();
    const badge = document.getElementById('balanceBadge');
    badge.textContent = ok ? t('✓ Cuadrado') : t('✗ Descuadre');
    badge.className = 'badge ' + (ok ? 'ok' : 'bad');
    document.getElementById('equationStatus').textContent =
      `${ctx.fmt(tt.Activo)} = ${ctx.fmt(tt.Pasivo)} + ${ctx.fmt(tt.Patrimonio)} + (${ctx.fmt(tt.Ingreso)} − ${ctx.fmt(tt.Gasto)})` + (ok ? t('  ✓ todo cuadra') : t('  ✗ revisa tus asientos'));
    const rec = [...ctx.state.entries].sort((a, b) => NR.compareEntries(b, a)).slice(0, 5);
    document.getElementById('recentList').innerHTML = rec.length ? rec.map(recentRow).join('')
      : `<p class="muted">${t('Aún no hay asientos. Crea el primero con “+ Nuevo asiento”.')}</p>`;
    repaintCharts();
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

  return { render, repaintCharts, bind, renderBudgetAlerts, last6Months };
}
