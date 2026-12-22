/* NeverRed — informes: evolución de patrimonio, resultados y balance. */
import { NR } from '../core/nr.mjs';
import { fmtTick } from '../core/format.mjs';
import { monthStarts, niceTicks } from '../core/util.mjs';

import { SERIES_COLORS } from '../core/constants.mjs';

const REST_COLOR = 'var(--muted)'; // «Otras cuentas»
const TOTAL_COLOR = 'var(--text)';
const colorOf = si => SERIES_COLORS[si] || REST_COLOR;
const MES_S = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

export function createReportsView(ctx) {
  let pnlMonthly = false;
  let pnlMonth = NR.currentMonth();

  function assetsSVG(data, H, totalName) {
    const W = 640, padL = 56, padR = 10, padT = 8, padB = 20;
    H = H || 140;
    totalName = totalName || 'Patrimonio total';
    const n = data.dates.length;
    const all = data.total.concat(data.series.flatMap(s => s.points));
    const scale = niceTicks(Math.min(...all), Math.max(...all), 3);
    const { lo, hi } = scale;
    const X = i => n < 2 ? padL : padL + (i * (W - padL - padR)) / (n - 1);
    const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
    const f1 = x => Math.round(x * 10) / 10;
    const label = `${totalName} de los últimos ${n} días`;
    let s = `<svg class="assets-chart" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${ctx.esc(label)}">`;
    for (const v of scale.ticks) {
      const y = Y(v);
      s += `<line x1="${padL}" y1="${f1(y)}" x2="${W - padR}" y2="${f1(y)}" stroke="var(--line)"/>`;
      s += `<text x="${padL - 6}" y="${f1(y + 3)}" text-anchor="end" font-size="9" fill="var(--muted)">${ctx.esc(fmtTick(v, scale.decimals))}</text>`;
    }
    for (const i of monthStarts(data.dates)) {
      s += `<text x="${f1(X(i))}" y="${H - 5}" text-anchor="middle" font-size="9" fill="var(--muted)">${MES_S[Number(data.dates[i].slice(5, 7)) - 1]}</text>`;
    }
    const path = pts => pts.map((v, i) => `${i ? 'L' : 'M'}${f1(X(i))},${f1(Y(v))}`).join('');
    data.series.forEach((se, si) => {
      const c = colorOf(si);
      s += `<path d="${path(se.points)}" fill="none" stroke="${c}" stroke-width="1.5"/>`;
    });
    s += `<path d="${path(data.total)}" fill="none" stroke="${TOTAL_COLOR}" stroke-width="2" stroke-dasharray="6 3"/>`;
    data.series.forEach((se, si) => {
      const c = colorOf(si);
      se.points.forEach((v, i) => {
        s += `<circle class="pt${i === n - 1 ? ' last' : ''}" cx="${f1(X(i))}" cy="${f1(Y(v))}" r="3" fill="${c}" data-s="${si}" data-i="${i}"><title>${ctx.esc(se.name)} · ${ctx.esc(NR.fmtDateES(data.dates[i]))} · ${ctx.esc(ctx.fmt(v))}</title></circle>`;
      });
    });
    data.total.forEach((v, i) => {
      s += `<circle class="pt${i === n - 1 ? ' last' : ''}" cx="${f1(X(i))}" cy="${f1(Y(v))}" r="3" fill="${TOTAL_COLOR}" data-s="-1" data-i="${i}"><title>${ctx.esc(totalName)} · ${ctx.esc(NR.fmtDateES(data.dates[i]))} · ${ctx.esc(ctx.fmt(v))}</title></circle>`;
    });
    return s + '</svg>';
  }

  /** Con más cuentas que colores, las que sobran se suman en una línea: un
   *  color repetido no identifica nada (U-09). La tabla las detalla todas. */
  function groupSeries(series) {
    const rest = series.slice(SERIES_COLORS.length);
    if (!rest.length) return series;
    return [...series.slice(0, SERIES_COLORS.length), {
      name: `Otras cuentas (${rest.length})`,
      points: rest[0].points.map((_, i) => NR.fromCents(rest.reduce((s, x) => s + NR.toCents(x.points[i]), 0))),
    }];
  }

  function monthEndBalance(monthKey, type) {
    type = type === 'Pasivo' ? 'Pasivo' : 'Activo';
    const accs = ctx.state.accounts; // archivadas incluidas: el saldo no desaparece
    const t = NR.totalsByAccount(accs, ctx.state.entries.filter(e => (e.date || '') <= NR.monthEnd(monthKey)));
    let tA = 0, tP = 0;
    for (const a of accs) {
      const b = NR.balanceOf(a, t);
      if (a.type === 'Activo') tA = ctx.round2(tA + b);
      if (a.type === 'Pasivo') tP = ctx.round2(tP + b);
    }
    const per = {};
    for (const a of accs) if (a.type === type) per[a.id] = NR.balanceOf(a, t);
    return { per, total: type === 'Pasivo' ? tP : ctx.round2(tA - tP) };
  }

  function renderEvolution(boxId, readId, type, totalName, emptyMsg, colName) {
    const box = document.getElementById(boxId);
    const accs = ctx.state.accounts.filter(a => a.type === type);
    if (!ctx.state.entries.length || !accs.length) {
      box.innerHTML = `<p class="muted">${emptyMsg}</p>`;
      return;
    }
    const full = NR.balanceSeries(ctx.state.accounts, ctx.state.entries, 180, undefined, type);
    const data = { ...full, series: groupSeries(full.series) };
    const last = data.dates.length - 1;
    const chips = data.series.map((se, si) => {
      const arch = ctx.state.accounts.find(a => a.id === se.accountId)?.archived;
      return `<span class="legend-chip"><i class="${si < SERIES_COLORS.length ? 'c' + si : 'rest'}"></i>${ctx.esc(se.name)}${arch ? ' <span class="muted small">(archivada)</span>' : ''} <strong>${ctx.fmt(se.points[last])}</strong></span>`;
    }).join('') +
      `<span class="legend-chip total"><i></i>${ctx.esc(totalName)} <strong>${ctx.fmt(data.total[last])}</strong></span>`;
    const months = [];
    const now = new Date();
    for (let k = 5; k >= 0; k--) {
      const d = new Date(now.getFullYear(), now.getMonth() - k, 1);
      months.push(d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0'));
    }
    const tabRows = months.map(mk => {
      const b = monthEndBalance(mk, type);
      return `<tr><td>${ctx.esc(NR.monthLabel(mk))}</td>` +
        full.series.map(se => `<td class="num">${ctx.fmtNum(b.per[se.accountId] || 0)}</td>`).join('') +
        `<td class="num"><strong>${ctx.fmtNum(b.total)}</strong></td></tr>`;
    }).join('');
    box.innerHTML = `<div class="legend">${chips}</div>` + assetsSVG(data, 140, totalName) +
      `<div id="${readId}" class="muted small assets-readout"></div>` +
      `<details class="small muted"><summary>Ver saldos a fin de mes</summary>` +
      `<table class="table" aria-label="Saldos a fin de mes"><thead><tr><th scope="col">Mes</th>` +
      full.series.map(se => `<th scope="col" class="num">${ctx.esc(se.name)}</th>`).join('') +
      `<th scope="col" class="num">${ctx.esc(colName)}</th></tr></thead><tbody>${tabRows}</tbody></table></details>`;
    const readout = document.getElementById(readId);
    const showLast = () => {
      readout.textContent = `${NR.fmtDateES(data.dates[last])} · ${totalName}: ${ctx.fmt(data.total[last])}`;
    };
    showLast();
    box.querySelectorAll('circle.pt').forEach(c => {
      const say = () => {
        const i = Number(c.dataset.i), si = Number(c.dataset.s);
        const name = si < 0 ? totalName : data.series[si].name;
        const v = si < 0 ? data.total[i] : data.series[si].points[i];
        readout.textContent = `${NR.fmtDateES(data.dates[i])} · ${name}: ${ctx.fmt(v)}`;
      };
      c.addEventListener('mouseenter', say);
      c.addEventListener('click', say);
    });
    box.querySelector('svg').addEventListener('mouseleave', showLast);
  }

  function renderAssets() {
    renderEvolution('assetsBox', 'assetsReadout', 'Activo', 'Patrimonio total', 'Sin datos de activos todavía.', 'Patrimonio');
  }
  function renderLiab() {
    renderEvolution('liabBox', 'liabReadout', 'Pasivo', 'Pasivos totales', 'Sin datos de pasivos todavía.', 'Total pasivos');
  }

  function pnlHTML(t) {
    const res = ctx.round2(t.Ingreso - t.Gasto);
    return `
      <table class="table" aria-label="Cuenta de resultados"><tbody>
      <tr><td>Total ingresos</td><td class="num">${ctx.fmt(t.Ingreso)}</td></tr>
      <tr><td>Total gastos</td><td class="num">${ctx.fmt(t.Gasto)}</td></tr>
      <tr><td><strong>Resultado</strong></td><td class="num"><strong class="${res < 0 ? 'amount-neg' : 'amount-pos'}">${ctx.fmt(res)}</strong></td></tr>
      </tbody></table>
      <p class="muted small"><span class="dot ${res >= 0 ? 'ok' : 'bad'}" aria-hidden="true"></span> ${res >= 0 ? 'Ganas más de lo que gastas. Sigue así.' : 'Gastas más de lo que ingresas: revisa tus gastos.'}</p>`;
  }

  function setPnlMonth(ym) { pnlMonth = ym; render(); }

  function render() {
    ctx.views.accounts.renderBudgets();
    renderAssets();
    renderLiab();
    const t = ctx.totalsByAccount();
    let td = 0, th = 0;
    document.getElementById('trialTable').querySelector('tbody').innerHTML = ctx.state.accounts
      .filter(a => ((t[a.id]?.debit || 0) || (t[a.id]?.credit || 0)))
      .map(a => {
        const d = t[a.id].debit, h = t[a.id].credit; td = ctx.round2(td + d); th = ctx.round2(th + h);
        return `<tr><td>${ctx.esc(a.code + ' · ' + a.name)}</td><td>${ctx.esc(a.type)}</td><td class="num">${ctx.fmtNum(d)}</td><td class="num">${ctx.fmtNum(h)}</td><td class="num"><strong>${ctx.fmt(ctx.balanceOf(a, t))}</strong></td></tr>`;
      }).join('') || '<tr><td colspan="5" class="muted">Sin movimientos todavía.</td></tr>';
    document.getElementById('trialDebe').textContent = ctx.fmtNum(td);
    document.getElementById('trialHaber').textContent = ctx.fmtNum(th);
    document.getElementById('trialSaldo').textContent = td === th ? '✓ ' + ctx.fmtNum(td) : '✗ descuadre';
    const mEntries = pnlMonthly ? NR.entriesOfMonth(ctx.state.entries, pnlMonth) : null;
    const tt = pnlMonthly ? NR.typeTotals(ctx.state.accounts, mEntries) : ctx.typeTotals();
    document.getElementById('pnlBox').innerHTML = (pnlMonthly && !mEntries.length)
      ? '<p class="muted">Sin movimientos este mes.</p>'
      : pnlHTML(tt);
    document.getElementById('pnlMonthNav').hidden = !pnlMonthly;
    document.getElementById('pnlViewToggle').textContent = pnlMonthly ? 'Volver a la vista acumulada' : 'Vista mensual';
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
      ${pnlMonthly ? `<p class="muted small">Saldos a ${NR.fmtDateES(end)}.</p>` : ''}
      <table class="table" aria-label="Balance general"><tbody>
      <tr><td>Activo (tienes)</td><td class="num">${ctx.fmt(bal.Activo)}</td></tr>
      <tr><td>Pasivo (debes)</td><td class="num">${ctx.fmt(bal.Pasivo)}</td></tr>
      <tr><td>Patrimonio base</td><td class="num">${ctx.fmt(bal.Patrimonio)}</td></tr>
      <tr><td>${pnlMonthly ? 'Resultado acumulado' : 'Resultado del ejercicio'}</td><td class="num">${ctx.fmt(res)}</td></tr>
      <tr><td><strong>Patrimonio neto</strong></td><td class="num"><strong>${ctx.fmt(net)}</strong></td></tr>
      </tbody></table>
      <p class="muted small">${ctx.round2(bal.Patrimonio + res) === net ? '✓ Activo − Pasivo = Patrimonio + Resultado.' : '✗ El balance no cuadra.'}</p>`;
  }

  function reset() {
    pnlMonthly = false;
    pnlMonth = NR.currentMonth();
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
  }

  return { render, reset, bind };
}
