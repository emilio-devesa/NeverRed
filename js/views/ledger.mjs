/* NeverRed — mayor: movimientos y saldo por cuenta. */
import { NR } from '../core/nr.mjs';

export function createLedgerView(ctx) {
  let mayorMonthly = false;
  let mayorMonth = NR.currentMonth();

  function render() {
    const sel = document.getElementById('mayorAccount');
    const prev = sel.value;
    sel.innerHTML = ctx.state.accounts.filter(a => !a.archived).map(a =>
      `<option value="${a.id}">${ctx.esc(a.code + ' · ' + a.name + ' (' + a.type + ')')}</option>`).join('');
    if ([...sel.options].some(o => o.value === prev)) sel.value = prev;
    if (!sel.value && sel.options.length) sel.selectedIndex = 0;
    const acc = ctx.accById(sel.value) || ctx.state.accounts[0];
    if (!acc) { document.getElementById('mayorTable').querySelector('tbody').innerHTML = ''; return; }
    const q = (document.getElementById('mayorSearch').value || '').toLowerCase();
    const r = NR.mayorMovements(ctx.state.entries, acc.id, acc.type, mayorMonthly ? mayorMonth : null);
    const rows = [];
    if (mayorMonthly && r.inicial !== 0) {
      rows.push(`<tr><td>—</td><td colspan="2">Saldo inicial</td><td class="num"></td><td class="num"></td><td class="num"><strong>${ctx.fmt(r.inicial)}</strong></td></tr>`);
    }
    for (const m of r.movs) {
      if (q && !String(m.desc ?? '').toLowerCase().includes(q) && !m.date.includes(q)) continue;
      rows.push(`<tr><td>${ctx.esc(m.date)}</td><td>${ctx.esc(m.desc)}</td><td>${ctx.esc(acc.name)}</td>
        <td class="num">${m.d ? ctx.fmtNum(m.d) : ''}</td><td class="num">${m.h ? ctx.fmtNum(m.h) : ''}</td><td class="num"><strong>${ctx.fmt(m.run)}</strong></td></tr>`);
    }
    document.getElementById('mayorName').textContent = `${acc.code} · ${acc.name}`;
    document.getElementById('mayorBalance').textContent = ctx.fmt(r.final);
    document.getElementById('mayorNature').textContent = `${acc.type} · ${NR.DEBIT_NATURE.has(acc.type) ? 'deudora' : 'acreedora'}`;
    document.getElementById('mayorTable').querySelector('tbody').innerHTML =
      rows.join('') || '<tr><td colspan="6" class="muted">Sin movimientos en esta cuenta.</td></tr>';
    document.getElementById('mayorMonthNav').hidden = !mayorMonthly;
    document.getElementById('mayorViewToggle').textContent = mayorMonthly ? 'Vista global' : 'Vista mensual';
    if (mayorMonthly) {
      document.getElementById('mayorMonthLabel').textContent = NR.monthLabel(mayorMonth);
      const minM = NR.minMonth(ctx.state.entries);
      document.getElementById('mayorPrev').disabled = !minM || mayorMonth <= minM;
      document.getElementById('mayorNext').disabled = mayorMonth >= NR.currentMonth();
      document.getElementById('mayorToday').hidden = mayorMonth === NR.currentMonth();
    }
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
    document.getElementById('mayorSearch').addEventListener('input', render);
  }

  return { render, reset, bind };
}
