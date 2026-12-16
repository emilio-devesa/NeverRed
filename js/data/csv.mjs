/* NeverRed — importación de extractos CSV del banco. */
import { NR } from '../core/nr.mjs';
import { MAX_AMOUNT } from '../core/document.mjs';
import { isCalendarDate, setFieldError } from '../core/util.mjs';

/** Lee el extracto. Las filas que no se pueden interpretar se cuentan en `bad`. */
export function parseCsv(text) {
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  if (!lines.length) return { rows: [], bad: 0 };
  const delim = (lines[0].split(';').length >= lines[0].split(',').length) ? ';' : ',';
  const rows = [];
  let bad = 0;
  for (const ln of lines.slice(0, 500)) {
    const cols = ln.split(delim).map(c => c.trim().replace(/^"|"$/g, ''));
    if (cols.length < 3) { bad++; continue; }
    let iso = null;
    const m = cols[0].match(/^(\d{2})[\/\-.](\d{2})[\/\-.](\d{4})$/);
    if (m) iso = `${m[3]}-${m[2]}-${m[1]}`;
    else if (/^\d{4}-\d{2}-\d{2}$/.test(cols[0])) iso = cols[0];
    let num = cols[2].replace(/\s/g, '');
    if (num.includes(',')) num = num.replace(/\./g, '').replace(',', '.');
    const amount = NR.round2(num);
    if (!isCalendarDate(iso) || !cols[1] || !isFinite(amount) || amount === 0 || Math.abs(amount) > MAX_AMOUNT) { bad++; continue; }
    rows.push({ date: iso, desc: cols[1].slice(0, 120), amount });
  }
  return { rows, bad };
}

export function createCsvImport(ctx) {
  const csvModal = document.getElementById('csvModal');
  let csvRows = [];

  function fillCsvSelects() {
    const opts = type => ctx.state.accounts.filter(a => a.type === type && !a.archived)
      .map(a => `<option value="${a.id}">${ctx.esc(a.code + ' · ' + a.name)}</option>`).join('');
    document.getElementById('csvBank').innerHTML = opts('Activo') || '<option value="">—</option>';
    document.getElementById('csvIncome').innerHTML = opts('Ingreso') || '<option value="">—</option>';
    document.getElementById('csvExpense').innerHTML = opts('Gasto') || '<option value="">—</option>';
  }

  function bind() {
    document.getElementById('btnCsv').addEventListener('click', () => {
      fillCsvSelects();
      setFieldError(document.getElementById('csvError'), '');
      document.getElementById('csvPreview').innerHTML = '';
      document.getElementById('btnSaveCsv').disabled = true;
      csvRows = [];
      ctx.openModal(csvModal);
      document.getElementById('csvBank').focus();
    });
    document.getElementById('btnCancelCsv').addEventListener('click', () => ctx.closeModal(csvModal));
    document.getElementById('csvFileInput').addEventListener('change', ev => {
      const f = ev.target.files[0];
      if (!f) return;
      const r = new FileReader();
      r.onload = () => {
        const { rows, bad } = parseCsv(String(r.result || ''));
        csvRows = rows;
        setFieldError(document.getElementById('csvError'), '');
        if (bad) document.getElementById('csvError').textContent = `${bad} fila(s) descartadas por formato o por una fecha que no existe.`;
        document.getElementById('csvPreview').innerHTML =
          (rows.slice(0, 5).map(x => `<div class="acc-row"><span class="code">${ctx.esc(x.date)}</span><span>${ctx.esc(x.desc)}</span><span class="bal">${ctx.fmtNum(x.amount)}</span></div>`).join('') || '<p class="muted">Sin filas válidas.</p>') +
          (rows.length > 5 ? `<p class="muted small">…y ${rows.length - 5} más (${rows.length} en total).</p>` : '');
        document.getElementById('btnSaveCsv').disabled = !rows.length;
      };
      r.readAsText(f);
      ev.target.value = '';
    });
    document.getElementById('btnSaveCsv').addEventListener('click', () => {
      const bank = document.getElementById('csvBank').value;
      const inc = document.getElementById('csvIncome').value;
      const exp = document.getElementById('csvExpense').value;
      const err = document.getElementById('csvError');
      if (!bank || !csvRows.length) { setFieldError(err, 'Falta la cuenta del banco o no hay filas.'); return; }
      const seen = new Set(ctx.state.entries.map(e => {
        const t = ctx.entryTotal({ lines: e.lines });
        return `${e.date}|${e.desc}|${t.d.toFixed(2)}`;
      }));
      let n = 0, dup = 0, maxM = null;
      for (const x of csvRows) {
        if (seen.has(`${x.date}|${x.desc}|${Math.abs(x.amount).toFixed(2)}`)) { dup++; continue; }
        const a = Math.abs(x.amount);
        const lines = x.amount > 0
          ? (inc ? [{ accountId: bank, debit: a, credit: 0 }, { accountId: inc, debit: 0, credit: a }] : null)
          : (exp ? [{ accountId: exp, debit: a, credit: 0 }, { accountId: bank, debit: 0, credit: a }] : null);
        if (!lines) continue;
        ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: x.date, desc: x.desc, lines });
        const m = NR.monthKey(x.date);
        if (/^\d{4}-\d{2}$/.test(m) && (!maxM || m > maxM)) maxM = m;
        n++;
      }
      ctx.closeModal(csvModal);
      ctx.save();
      ctx.views.journal.clearFilters();
      if (maxM) ctx.views.journal.jumpToMonth(maxM);
      ctx.renderAll();
      ctx.showAlert(`Importados ${n} movimientos como asientos cuadrados${dup ? ` (${dup} ya existían).` : '.'}`, 'Importación CSV');
      ctx.track('csv_importado', { n_filas: n });
    });
    ctx.dialogs.registerModal(csvModal);
  }

  /** Al cerrar sesión no debe quedar ningún movimiento en la página. */
  function reset() {
    csvRows = [];
    document.getElementById('csvPreview').innerHTML = '';
    for (const id of ['csvBank', 'csvIncome', 'csvExpense']) document.getElementById(id).innerHTML = '';
    ctx.closeModal(csvModal);
  }

  return { bind, reset };
}
