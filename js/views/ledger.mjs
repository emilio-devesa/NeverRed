/* NeverRed — mayor: movimientos y saldo por cuenta. */
import { NR } from '../core/nr.mjs';
import { byCode, chartWidth, paintList, todayISO } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

// Un libro de años son decenas de miles de filas: se pintan las últimas (D-76).
const PAGE = 200;

export function createLedgerView(ctx) {
  let shown = PAGE;
  let sig = ''; // cuenta, mes y filtro: al cambiar se vuelve a la primera página
  let mayorMonthly = false;
  let mayorMonth = NR.currentMonth();

  function render() {
    const sel = document.getElementById('mayorAccount');
    const prev = sel.value;
    const options = list => [...list].sort(byCode).map(a =>
      `<option value="${ctx.esc(a.id)}">${ctx.esc(a.code + ' · ' + a.name + ' (' + t(a.type) + ')')}</option>`).join('');
    const archived = ctx.state.accounts.filter(a => a.archived);
    // Siguen contando en los informes: su detalle también se puede ver (U-16).
    sel.innerHTML = options(ctx.state.accounts.filter(a => !a.archived)) +
      (archived.length ? `<optgroup label="${t('Archivadas')}">${options(archived)}</optgroup>` : '');
    if (prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;
    else {
      const best = busiest();
      if (best) sel.value = best;
    }
    if (!sel.value && sel.options.length) sel.selectedIndex = 0;
    const acc = ctx.accById(sel.value) || ctx.state.accounts[0];
    if (!acc) { document.getElementById('mayorTable').querySelector('tbody').innerHTML = ''; return; }
    const q = (document.getElementById('mayorSearch').value || '').toLowerCase();
    const r = NR.mayorMovements(ctx.state.entries, acc.id, acc.type, mayorMonthly ? mayorMonth : null);
    let head = '';
    if (mayorMonthly && r.inicial !== 0) {
      head = `<tr><td>—</td><td colspan="2">${t('Saldo inicial')}</td><td class="num"></td><td class="num"></td><td class="num"><strong>${ctx.fmt(r.inicial)}</strong></td></tr>`;
    }
    // La fecha, como se ve o como 2026-12-31; sin cifras, no hace falta ni mirarla (U-79).
    const onDate = /\d/.test(q) ? m => m.date.includes(q) || NR.fmtDateES(m.date).includes(q) : () => false;
    const movs = q ? r.movs.filter(m => String(m.desc ?? '').toLowerCase().includes(q) || onDate(m)) : r.movs;
    const now = [acc.id, mayorMonthly ? mayorMonth : '', q].join('|');
    if (now !== sig) { sig = now; shown = PAGE; }
    const older = Math.max(0, movs.length - shown);
    if (older) {
      head += `<tr><td colspan="6"><button class="btn ghost small" id="btnMayorMore" type="button">${t('Mostrar anteriores ({n} más)', { n: older })}</button></td></tr>`;
    }
    const rows = movs.slice(older).map(m =>
      `<tr><td>${ctx.esc(NR.fmtDateES(m.date))}</td><td>${ctx.esc(m.entry.n ?? '—')}</td><td class="txt">${ctx.esc(m.desc)}<br /><span class="muted small">${ctx.esc(counterpart(m.entry, acc.id))}</span></td>
        <td class="num">${m.d ? ctx.fmtNum(m.d) : ''}</td><td class="num">${m.h ? ctx.fmtNum(m.h) : ''}</td><td class="num"><strong>${ctx.fmt(m.run)}</strong></td></tr>`);
    document.getElementById('mayorName').textContent = `${acc.code} · ${acc.name}`;
    document.getElementById('mayorBalance').textContent = ctx.fmt(r.final);
    document.getElementById('mayorNature').textContent = `${t(acc.type)} · ${NR.DEBIT_NATURE.has(acc.type) ? t('deudora') : t('acreedora')}`;
    paintList(document.getElementById('mayorTable').querySelector('tbody'),
      head + rows.join('') || `<tr><td colspan="6" class="muted">${t('Sin movimientos en esta cuenta.')}</td></tr>`);
    renderChart(acc, r.movs.length || r.inicial);
    document.getElementById('mayorMonthNav').hidden = !mayorMonthly;
    document.getElementById('mayorViewToggle').textContent = mayorMonthly ? t('Vista global') : t('Vista mensual');
    if (mayorMonthly) {
      document.getElementById('mayorMonthLabel').textContent = NR.monthLabel(mayorMonth);
      const minM = NR.minMonth(ctx.state.entries);
      document.getElementById('mayorPrev').disabled = !minM || mayorMonth <= minM;
      document.getElementById('mayorNext').disabled = mayorMonth >= NR.currentMonth();
      document.getElementById('mayorToday').hidden = mayorMonth === NR.currentMonth();
    }
  }

  /** A4: al entrar sin cuenta elegida, la activa con más movimientos (a
   *  igualdad, la de código menor), no la primera del plan. */
  function busiest() {
    const count = {};
    for (const e of ctx.state.entries) for (const id of new Set((e.lines || []).map(l => l.accountId))) count[id] = (count[id] || 0) + 1;
    const best = ctx.state.accounts.filter(a => !a.archived && count[a.id])
      .sort((a, b) => count[b.id] - count[a.id] || byCode(a, b))[0];
    return best ? best.id : '';
  }

  /** B3: saldo diario de la cuenta (180 días, o el mes de la vista mensual).
   *  Solo activos y pasivos: el saldo de un ingreso o un gasto solo crece en
   *  el ejercicio y la línea siempre subiría. La tabla es su alternativa. */
  function renderChart(acc, any) {
    const box = document.getElementById('mayorChart');
    if (!box || !ctx.views || !ctx.views.reports) return;
    if (!any || (acc.type !== 'Activo' && acc.type !== 'Pasivo')) { box.innerHTML = ''; return; }
    const today = todayISO();
    let end = today, days = 180;
    if (mayorMonthly) {
      end = NR.monthEnd(mayorMonth) < today ? NR.monthEnd(mayorMonth) : today;
      days = Math.max(1, Number(end.slice(8, 10)));
    }
    const sr = NR.accountSeries(ctx.state.entries, acc.id, acc.type, days, end);
    const name = t('Saldo de {name}', { name: acc.name });
    const data = { dates: sr.dates, series: [{ name: acc.name, points: sr.points }], total: null };
    box.innerHTML = ctx.views.reports.lineSVG(data, 120, name, chartWidth(box)) +
      '<div class="muted small assets-readout" id="mayorReadout"></div>';
    ctx.views.reports.bindReadout(box, document.getElementById('mayorReadout'), data, t('Saldo'), sr.points[sr.points.length - 1]);
  }

  /** El gráfico que ya se ve, si lo hay, sin rehacer la tabla. */
  function repaintCharts() {
    const acc = ctx.accById(document.getElementById('mayorAccount').value);
    if (acc && document.getElementById('mayorChart').innerHTML) renderChart(acc, true);
  }

  /** Las otras cuentas del asiento: de dónde viene o a dónde va el dinero. */
  function counterpart(entry, accountId) {
    const names = new Set(entry.lines.filter(l => l.accountId !== accountId)
      .map(l => ctx.accById(l.accountId)?.name || t('Cuenta eliminada')));
    return [...names].join(', ');
  }

  function reset() {
    mayorMonthly = false;
    mayorMonth = NR.currentMonth();
  }

  function bind() {
    document.getElementById('mayorViewToggle').addEventListener('click', () => {
      mayorMonthly = !mayorMonthly;
      if (mayorMonthly) mayorMonth = NR.currentMonth();
      render();
    });
    document.getElementById('mayorPrev').addEventListener('click', () => { mayorMonth = NR.addMonths(mayorMonth, -1); render(); });
    document.getElementById('mayorNext').addEventListener('click', () => { mayorMonth = NR.addMonths(mayorMonth, 1); render(); });
    document.getElementById('mayorToday').addEventListener('click', () => { mayorMonth = NR.currentMonth(); render(); });
    document.getElementById('mayorAccount').addEventListener('change', render);
    document.getElementById('mayorSearch').addEventListener('input', () => { ctx.trackOnce('filtro_usado'); render(); });
    document.getElementById('mayorTable').addEventListener('click', ev => {
      if (ev.target.id === 'btnMayorMore') { shown += PAGE; render(); }
    });
  }

  return { render, repaintCharts, reset, bind };
}
