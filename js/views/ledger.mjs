/* NeverRed — mayor: movimientos y saldo por cuenta. */
import { NR } from '../core/nr.mjs';
import { byCode } from '../core/util.mjs';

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
      `<option value="${ctx.esc(a.id)}">${ctx.esc(a.code + ' · ' + a.name + ' (' + a.type + ')')}</option>`).join('');
    const archived = ctx.state.accounts.filter(a => a.archived);
    // Siguen contando en los informes: su detalle también se puede ver (U-16).
    sel.innerHTML = options(ctx.state.accounts.filter(a => !a.archived)) +
      (archived.length ? `<optgroup label="Archivadas">${options(archived)}</optgroup>` : '');
    if ([...sel.options].some(o => o.value === prev)) sel.value = prev;
    if (!sel.value && sel.options.length) sel.selectedIndex = 0;
    const acc = ctx.accById(sel.value) || ctx.state.accounts[0];
    if (!acc) { document.getElementById('mayorTable').querySelector('tbody').innerHTML = ''; return; }
    const q = (document.getElementById('mayorSearch').value || '').toLowerCase();
    const r = NR.mayorMovements(ctx.state.entries, acc.id, acc.type, mayorMonthly ? mayorMonth : null);
    let head = '';
    if (mayorMonthly && r.inicial !== 0) {
      head = `<tr><td>—</td><td colspan="2">Saldo inicial</td><td class="num"></td><td class="num"></td><td class="num"><strong>${ctx.fmt(r.inicial)}</strong></td></tr>`;
    }
    const movs = q ? r.movs.filter(m => String(m.desc ?? '').toLowerCase().includes(q) || m.date.includes(q)) : r.movs;
    const now = [acc.id, mayorMonthly ? mayorMonth : '', q].join('|');
    if (now !== sig) { sig = now; shown = PAGE; }
    const older = Math.max(0, movs.length - shown);
    if (older) {
      head += `<tr><td colspan="6"><button class="btn ghost small" id="btnMayorMore" type="button">Mostrar anteriores (${older} más)</button></td></tr>`;
    }
    const rows = movs.slice(older).map(m =>
      `<tr><td>${ctx.esc(m.date)}</td><td>${ctx.esc(m.entry.n ?? '—')}</td><td>${ctx.esc(m.desc)}<br /><span class="muted small">${ctx.esc(counterpart(m.entry, acc.id))}</span></td>
        <td class="num">${m.d ? ctx.fmtNum(m.d) : ''}</td><td class="num">${m.h ? ctx.fmtNum(m.h) : ''}</td><td class="num"><strong>${ctx.fmt(m.run)}</strong></td></tr>`);
    document.getElementById('mayorName').textContent = `${acc.code} · ${acc.name}`;
    document.getElementById('mayorBalance').textContent = ctx.fmt(r.final);
    document.getElementById('mayorNature').textContent = `${acc.type} · ${NR.DEBIT_NATURE.has(acc.type) ? 'deudora' : 'acreedora'}`;
    document.getElementById('mayorTable').querySelector('tbody').innerHTML =
      head + rows.join('') || '<tr><td colspan="6" class="muted">Sin movimientos en esta cuenta.</td></tr>';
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

  /** Las otras cuentas del asiento: de dónde viene o a dónde va el dinero. */
  function counterpart(entry, accountId) {
    const names = new Set(entry.lines.filter(l => l.accountId !== accountId)
      .map(l => ctx.accById(l.accountId)?.name || 'Cuenta eliminada'));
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

  return { render, reset, bind };
}
