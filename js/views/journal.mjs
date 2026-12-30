/* NeverRed — diario, plantillas recurrentes y modal de asiento. */
import { NR } from '../core/nr.mjs';
import { ACCOUNT_ROLES } from '../core/constants.mjs';
import { AMOUNT_HELP, isAmountText } from '../core/document.mjs';
import { monthForms, monthText } from '../core/format.mjs';
import { byCode, byNumber, isCalendarDate, paintList, setFieldError } from '../core/util.mjs';
import { t, tn, tp } from '../i18n/i18n.mjs';

/** Tipo de la cuenta de cada línea en los accesos rápidos: la primera va al debe y la segunda, al
 *  haber. En «+ Nuevo asiento» (`entry`) lo decide quien lo escribe (U-77). */
const QUICK = {
  entry: ['Activo', 'Gasto'], income: ['Activo', 'Ingreso'], expense: ['Gasto', 'Activo'], transfer: ['Activo', 'Activo'],
};

export function createJournalView(ctx) {
  const DIARIO_PAGE = 50;
  let diarioMonth = NR.currentMonth();
  let diarioShown = DIARIO_PAGE;
  let diarioSig = '';
  let editingEntryId = null;
  let quickKind = ''; // acceso rápido con el que se abrió: al guardar, recuerda sus cuentas
  let openedForm = ''; // el formulario tal como se abrió, para saber si hay cambios
  const entryModal = document.getElementById('entryModal');

  function entryCard(e) {
    const { d } = ctx.entryTotal(e);
    const lines = e.lines.map(l => {
      const a = ctx.accById(l.accountId);
      return `<tr><td>${ctx.esc(a ? `${a.code} · ${a.name}` : t('Cuenta eliminada'))}</td><td class="num">${l.debit ? ctx.fmtNum(l.debit) : ''}</td><td class="num">${l.credit ? ctx.fmtNum(l.credit) : ''}</td></tr>`;
    }).join('');
    return `<article class="entry">
      <div class="entry-head"><time datetime="${ctx.esc(e.date)}">${ctx.esc(NR.fmtDateES(e.date))}</time><strong>${ctx.esc(e.desc)}</strong><span class="amount">${ctx.fmt(d)}</span></div>
      <table class="entry-lines" aria-label="${t('Líneas del asiento')}"><colgroup><col /><col class="amt" /><col class="amt" /></colgroup>
        <thead><tr><th scope="col">${t('Cuenta')}</th><th scope="col" class="num">${t('Debe')}</th><th scope="col" class="num">${t('Haber')}</th></tr></thead>
        <tbody>${lines}</tbody></table>
      <div class="entry-actions">
        <button class="btn ghost small" data-edit="${ctx.esc(e.id)}">${t('Editar')}</button>
        <button class="btn ghost small" data-dupe="${ctx.esc(e.id)}">${t('Duplicar')}</button>
        <button class="btn ghost small" data-monthly="${ctx.esc(e.id)}" title="${t('Crear plantilla mensual')}">${t('↻ Mensual')}</button>
        <button class="btn ghost small" data-del="${ctx.esc(e.id)}">${t('Eliminar')}</button>
      </div></article>`;
  }

  function clearDiarioFilters() {
    document.getElementById('searchDiario').value = '';
    document.getElementById('filterFrom').value = '';
    document.getElementById('filterTo').value = '';
  }

  /** Salta a un mes sin repintar (lo usa quien ya va a llamar a renderAll). */
  function jumpToMonth(ym) {
    diarioMonth = ym;
    clearDiarioFilters();
  }

  function setMonth(ym) {
    jumpToMonth(ym);
    render();
  }

  function renderRecurring() {
    const list = ctx.state.recurring || [];
    paintList(document.getElementById('recurringList'), list.length ? list.map(r => {
      const tot = ctx.entryTotal({ lines: r.lines });
      return `<div class="acc-row"><span class="acc-main"><span>↻ ${ctx.esc(t('día {day}', { day: r.day }))}</span><span class="name">${ctx.esc(r.desc)}</span></span>
        <span class="acc-end"><span class="bal">${ctx.fmt(tot.d)}</span>
        <span class="muted small">${ctx.esc(r.lastRun ? t('generado: {month}', { month: monthText(r.lastRun) }) : t('pendiente'))}</span>
        <button class="btn ghost small" data-rec-del="${ctx.esc(r.id)}">${t('Quitar')}</button></span></div>`;
    }).join('') : `<p class="muted small">${t('Sin plantillas. Usa “↻ Mensual” en cualquier asiento.')}</p>`);
  }

  function makeMonthly(id) {
    const e = ctx.state.entries.find(x => x.id === id);
    if (!e) return;
    if ((ctx.state.recurring || []).some(r => r.desc === e.desc)) {
      ctx.showAlert(t('Ya existe una plantilla mensual «{desc}». Si quieres otra, cambia la descripción del asiento o quita la actual.', { desc: e.desc }), t('Recurrentes'));
      return;
    }
    ctx.state.recurring.push({
      id: ctx.uid(), desc: e.desc,
      day: Math.min(28, parseInt(e.date.slice(8), 10) || 1),
      lines: e.lines.map(l => ({ accountId: l.accountId, debit: l.debit, credit: l.credit })),
      // El asiento de origen ya cubre su mes. El servidor no admite `null` (D-29).
      lastRun: e.date.slice(0, 7),
    });
    ctx.save(); ctx.renderAll();
    ctx.track('recurrente_configurado');
  }

  function render() {
    const q = (document.getElementById('searchDiario').value || '').toLowerCase();
    const fromEl = document.getElementById('filterFrom'), toEl = document.getElementById('filterTo');
    const prevBtn = document.getElementById('diarioPrev'), nextBtn = document.getElementById('diarioNext');
    const labelEl = document.getElementById('diarioMonthLabel'), todayBtn = document.getElementById('diarioToday');
    const from = fromEl.value, to = toEl.value;
    const sig = diarioMonth + '|' + q + '|' + from + '|' + to;
    if (sig !== diarioSig) { diarioSig = sig; diarioShown = DIARIO_PAGE; } // filtro nuevo: desde arriba
    // Con rango de fechas: modo propio sobre todo el histórico (puede cruzar
    // meses); la navegación por mes se oculta y el título muestra el rango.
    const rangeActive = !!(from || to);
    const badMonth = e => !/^\d{4}-\d{2}$/.test(NR.monthKey(e.date)); // sin fecha válida: siempre visible
    const base = rangeActive ? [...ctx.state.entries]
      : [...ctx.state.entries].filter(e => NR.monthKey(e.date) === diarioMonth || badMonth(e));
    let list = base.sort((a, b) => NR.compareEntries(b, a));
    if (from) list = list.filter(e => e.date >= from);
    if (to) list = list.filter(e => e.date <= to);
    if (q) list = list.filter(e => String(e.desc ?? '').toLowerCase().includes(q) ||
      e.lines.some(l => (ctx.accById(l.accountId)?.name || '').toLowerCase().includes(q)));
    const { page, rest } = NR.paginate(list, diarioShown);
    paintList(document.getElementById('diarioList'), list.length ? page.map(entryCard).join('') +
      (rest ? `<button class="btn ghost" id="btnDiarioMore" type="button">${t('Mostrar más ({n} restantes)', { n: rest })}</button>` : '')
      : (base.length
        ? `<p class="muted">${t('Sin resultados. Prueba con otro filtro o crea un asiento nuevo.')}</p>`
        : (rangeActive
          ? `<p class="muted">${t('Sin asientos en este rango.')}</p>`
          : `<p class="muted">${t('Este mes no tiene asientos todavía.')}</p>`)));
    if (rangeActive) {
      labelEl.textContent = NR.rangeLabel(from, to);
      prevBtn.hidden = nextBtn.hidden = true;
      todayBtn.hidden = false;
    } else {
      labelEl.textContent = NR.monthLabel(diarioMonth);
      prevBtn.hidden = nextBtn.hidden = false;
      const minM = NR.minMonth(ctx.state.entries);
      prevBtn.disabled = !minM || diarioMonth <= minM;
      nextBtn.disabled = diarioMonth >= NR.currentMonth();
      todayBtn.hidden = diarioMonth === NR.currentMonth();
    }
    renderRecurring();
  }

  function dupeEntry(id) {
    const e = ctx.state.entries.find(x => x.id === id);
    if (!e) return;
    openEntryModal({
      desc: t('{desc} (copia)', { desc: e.desc }),
      lines: e.lines.map(l => ({ accountId: l.accountId, debit: l.debit, credit: l.credit })),
    });
  }

  /** Las archivadas no se ofrecen, salvo la que ya usa la línea: sin ella, el
   *  selector elegiría la primera y cambiaría la cuenta sin avisar (D-39). */
  function accountOptions(selected) {
    // Borrada en otro equipo (D-105): tampoco se cambia por la primera.
    const gone = selected && !ctx.accById(selected) ? `<option value="">${t('Cuenta eliminada')}</option>` : '';
    return gone + ctx.state.accounts.filter(a => !a.archived || a.id === selected).sort(byCode).map(a =>
      `<option value="${a.id}" ${a.id === selected ? 'selected' : ''}>${ctx.esc(a.code + ' · ' + a.name + ' (' + t(a.type) + (a.archived ? t(', archivada') : '') + ')')}</option>`).join('');
  }

  const usable = (type, except) => ctx.state.accounts.filter(a => a.type === type && !a.archived && a.id !== except);
  /** La cuenta de número más pequeño de un tipo (U-77). */
  const lowest = (type, except) => usable(type, except).sort(byNumber)[0]?.id || '';
  /** Cuenta para un papel (ver ACCOUNT_ROLES) o, si no hay, la primera del tipo. */
  function accFor(role, except) {
    const [code, type, word] = ACCOUNT_ROLES[role];
    const list = usable(type, except);
    return (list.find(a => String(a.code) === code) || list.find(a => a.name.toLowerCase().includes(word)) || list[0])?.id || '';
  }

  /** `side`: a qué lado va el importe, si se sabe. Solo ese lado enseña el 0,00 de ejemplo. */
  function addLine(accountId, debit, credit, side) {
    const hint = own => (!side || side === own ? ctx.fmtNum(0) : '');
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><select aria-label="${t('Cuenta')}" aria-describedby="entryError">${accountOptions(accountId)}</select></td>
      <td><input type="number" min="0" step="0.01" placeholder="${hint('debit')}" value="${debit || ''}" aria-label="${t('Debe')}" aria-describedby="entryError" /></td>
      <td><input type="number" min="0" step="0.01" placeholder="${hint('credit')}" value="${credit || ''}" aria-label="${t('Haber')}" aria-describedby="entryError" /></td>
      <td><button class="btn ghost small" type="button" title="${t('Quitar línea')}">✕</button></td>`;
    tr.querySelector('button').addEventListener('click', () => {
      const next = tr.nextElementSibling || tr.previousElementSibling;
      tr.remove(); nameLines(); updateTotals();
      (next ? next.querySelector('select') : document.getElementById('btnAddLine')).focus(); // U-36
    });
    tr.querySelectorAll('input,select').forEach(el => el.addEventListener('input', updateTotals));
    document.getElementById('entryLines').appendChild(tr);
    nameLines();
    updateTotals();
  }

  /** «Debe, línea 2»: sin el número, un lector de pantalla no las distingue. */
  function nameLines() {
    [...document.getElementById('entryLines').querySelectorAll('tr')].forEach((tr, i) => {
      const [debit, credit] = tr.querySelectorAll('input');
      tr.querySelector('select').setAttribute('aria-label', t('Cuenta, línea {n}', { n: i + 1 }));
      debit.setAttribute('aria-label', t('Debe, línea {n}', { n: i + 1 }));
      credit.setAttribute('aria-label', t('Haber, línea {n}', { n: i + 1 }));
      tr.querySelector('button').setAttribute('aria-label', t('Quitar línea {n}', { n: i + 1 }));
    });
  }

  function formText() {
    const value = el => el.value;
    return JSON.stringify([value(document.getElementById('entryDate')), value(document.getElementById('entryDesc')),
      [...document.getElementById('entryLines').querySelectorAll('select, input')].map(value)]);
  }

  function amountInput(el) {
    // Lo que el navegador no entiende llega vacío: no es una línea sin importe (D-106).
    if (el.validity?.badInput) return { cents: 0, ok: false };
    const raw = String(el.value ?? '').trim();
    if (!raw) return { cents: 0, ok: true };
    if (!isAmountText(raw)) return { cents: 0, ok: false };
    return { cents: NR.toCents(raw), ok: true };
  }

  function readLines() {
    return [...document.getElementById('entryLines').querySelectorAll('tr')].map(tr => {
      const debit = amountInput(tr.querySelectorAll('input')[0]);
      const credit = amountInput(tr.querySelectorAll('input')[1]);
      const select = tr.querySelector('select');
      return {
        select, accountId: select.value,
        debit: NR.fromCents(debit.cents),
        credit: NR.fromCents(credit.cents),
        invalid: !debit.ok || !credit.ok,
      };
    });
  }

  /** Muestra el error del asiento y marca solo los campos a los que se
   *  refiere: un descuadre no es culpa de la fecha ni de la descripción. */
  function entryError(message, fields) {
    const err = document.getElementById('entryError');
    setFieldError(err, message);
    if (!message || !fields) return;
    for (const el of document.querySelectorAll('[aria-describedby~="entryError"]')) {
      if (!fields.includes(el)) el.removeAttribute('aria-invalid');
    }
  }

  function amountFields() {
    return [...document.getElementById('entryLines').querySelectorAll('input')];
  }

  function updateTotals() {
    const lines = readLines();
    const d = NR.fromCents(lines.reduce((s, l) => s + NR.toCents(l.debit), 0));
    const h = NR.fromCents(lines.reduce((s, l) => s + NR.toCents(l.credit), 0));
    document.getElementById('totalDebe').textContent = ctx.fmt(d);
    document.getElementById('totalHaber').textContent = ctx.fmt(h);
    if (lines.some(l => l.invalid)) {
      entryError(t(AMOUNT_HELP), amountFields());
      return;
    }
    // Sin ningún importe todavía no hay nada que corregir: el formulario
    // vacío ya no se abre en rojo (U-22). Al guardar sí se avisa.
    if (d === 0 && h === 0) { entryError(''); return; }
    entryError(d === h ? '' : t('Debe ({debit}) ≠ Haber ({credit}). Ajusta los importes para poder guardar.', { debit: ctx.fmt(d), credit: ctx.fmt(h) }), amountFields());
  }

  /** Abre un asiento nuevo con las cuentas de la última vez o, si no las hay o ya no están en uso,
   *  las de número más pequeño: 570 y 700, 600 y 570… (U-77). */
  function openQuick(kind, desc) {
    const [first, second] = QUICK[kind];
    const [a, b] = ctx.store.quickAccounts(kind).map(id => (ctx.state.accounts.some(x => x.id === id && !x.archived) ? id : ''));
    const credit = b || lowest(second, a), debit = a || lowest(first, credit) || credit;
    const sides = kind === 'entry' ? [] : ['debit', 'credit'];
    openEntryModal({ kind, desc, lines: [debit, credit].map((accountId, i) => ({ accountId, side: sides[i] })) });
  }

  function openEntryModal(preset, editId) {
    editingEntryId = editId || null;
    quickKind = preset?.kind || '';
    document.getElementById('entryTitle').textContent = editId ? t('Editar asiento') : t('Nuevo asiento');
    document.getElementById('entryLines').innerHTML = '';
    setFieldError(document.getElementById('entryError'), '');
    const e = editId ? ctx.state.entries.find(x => x.id === editId) : null;
    document.getElementById('entryDate').value = e?.date || ctx.todayISO();
    document.getElementById('entryDesc').value = e?.desc || preset?.desc || '';
    (e || preset)?.lines.forEach(l => addLine(l.accountId, l.debit, l.credit, l.side));
    openedForm = formText();
    ctx.openModal(entryModal);
    document.getElementById('entryDesc').focus();
  }

  /** Crea los recurrentes que faltan. Si hay meses anteriores sin generar se
   *  enseñan y decide el usuario: antes se perdían sin decir nada (D-73). */
  async function runRecurring() {
    const mk = ctx.todayISO().slice(0, 7);
    const todo = (ctx.state.recurring || [])
      .map(r => ({ r, months: NR.pendingMonths(r.lastRun, mk) })).filter(x => x.months.length);
    if (!todo.length) { ctx.showAlert(t('Nada pendiente: las plantillas de este mes ya están generadas.'), t('Recurrentes')); return; }
    const late = todo.filter(x => x.months.length > 1);
    let all = true;
    if (late.length) {
      const total = todo.reduce((s, x) => s + x.months.length, 0);
      const detail = late.slice(0, 8).map(({ r, months }) =>
        '· ' + tn(months.length, '{desc}: {n} mes, desde {month}', '{desc}: {n} meses, desde {month}', { desc: r.desc, ...monthForms(monthText(months[0])) })).join('\n') +
        (late.length > 8 ? '\n· ' + t('…y {n} plantillas más', { n: late.length - 8 }) : '');
      const answer = await ctx.showConfirm(
        t('Hay meses anteriores sin generar:\n\n{detail}\n\nSi eliges solo el mes en curso, los anteriores no se volverán a ofrecer.', { detail }), {
          title: t('Recurrentes pendientes'), ok: total === 1 ? t('Crear') : t('Crear los {n} asientos', { n: total }),
          okClass: 'btn primary', alt: t('Solo el mes en curso'),
        });
      if (!answer) return;
      all = answer === true;
    }
    let n = 0;
    // Por meses y no por plantillas: los números de asiento siguen las fechas.
    const months = [...new Set(todo.flatMap(x => (all ? x.months : [mk])))].sort();
    for (const month of months) {
      const [year, m] = month.split('-').map(Number);
      const lastDay = new Date(year, m, 0).getDate();
      for (const x of todo) {
        if (!x.months.includes(month)) continue;
        const day = String(Math.min(x.r.day, lastDay)).padStart(2, '0');
        ctx.state.entries.push({
          id: ctx.uid(), n: ctx.state.seq++, date: `${month}-${day}`, desc: x.r.desc,
          lines: x.r.lines.map(l => ({ accountId: l.accountId, debit: l.debit, credit: l.credit })),
        });
        n++;
      }
    }
    for (const x of todo) x.r.lastRun = mk;
    ctx.save();
    jumpToMonth(NR.currentMonth()); ctx.renderAll();
    ctx.showAlert(months.length > 1 ? t('Generados {n} asientos de {m} meses.', { n, m: months.length }) : t('Generados {n} asiento(s) del mes.', { n }), t('Recurrentes'));
    ctx.track('recurrentes_generados', { n });
  }

  function bind() {
    document.getElementById('diarioPrev').addEventListener('click', () => setMonth(NR.addMonths(diarioMonth, -1)));
    document.getElementById('diarioNext').addEventListener('click', () => setMonth(NR.addMonths(diarioMonth, 1)));
    document.getElementById('diarioToday').addEventListener('click', () => setMonth(NR.currentMonth()));

    document.getElementById('diarioList').addEventListener('click', async ev => {
      if (ev.target.id === 'btnDiarioMore') { diarioShown += DIARIO_PAGE; render(); return; }
      const ed = ev.target.dataset.edit, del = ev.target.dataset.del, dupe = ev.target.dataset.dupe, mon = ev.target.dataset.monthly;
      if (ed) openEntryModal(null, ed);
      if (dupe) dupeEntry(dupe);
      if (mon) makeMonthly(mon);
      if (del && await ctx.showConfirm(t('¿Eliminar este asiento?'), { title: t('Eliminar asiento'), ok: t('Eliminar') })) {
        ctx.state.entries = ctx.state.entries.filter(e => e.id !== del); ctx.save(); ctx.renderAll();
        ctx.track('asiento_eliminado');
      }
    });
    // Inicio: cada fila de «Últimos asientos» abre su asiento (A2).
    document.getElementById('recentList').addEventListener('click', ev => {
      const row = ev.target.closest('[data-edit]');
      if (row) { ctx.switchTab('diario'); openEntryModal(null, row.dataset.edit); }
    });
    ['searchDiario', 'filterFrom', 'filterTo'].forEach(id => document.getElementById(id).addEventListener('input', () => {
      ctx.trackOnce('filtro_usado');
      render();
    }));

    document.getElementById('recurringList').addEventListener('click', async ev => {
      const del = ev.target.dataset.recDel;
      const tpl = del && ctx.state.recurring.find(r => r.id === del);
      if (!tpl || !await ctx.showConfirm(t('¿Quitar la plantilla mensual «{desc}»? Los asientos que ya ha generado no se borran.', { desc: tpl.desc }),
        { title: t('Quitar plantilla'), ok: t('Quitar') })) return;
      ctx.state.recurring = ctx.state.recurring.filter(r => r.id !== del);
      ctx.save(); ctx.renderAll();
    });
    document.getElementById('btnRunRecurring').addEventListener('click', runRecurring);

    document.getElementById('btnNewEntry').addEventListener('click', () => openQuick('entry'));
    document.getElementById('btnNewEntry2').addEventListener('click', () => openQuick('entry'));
    document.getElementById('btnCancelEntry').addEventListener('click', () => ctx.closeModal(entryModal));
    document.getElementById('btnAddLine').addEventListener('click', () => addLine(lowest('Activo')));
    document.getElementById('btnQuickIncome').addEventListener('click', () => openQuick('income', t('Sueldo')));
    document.getElementById('btnQuickExpense').addEventListener('click', () => openQuick('expense', tp('Gasto', 'concepto')));
    document.getElementById('btnQuickTransfer').addEventListener('click', () => openQuick('transfer', t('Transferencia')));
    document.getElementById('entryForm').addEventListener('submit', ev => {
      ev.preventDefault();
      const date = document.getElementById('entryDate').value || ctx.todayISO();
      const desc = document.getElementById('entryDesc').value.trim();
      const rawLines = readLines();
      if (rawLines.some(l => l.invalid)) {
        entryError(t(AMOUNT_HELP), amountFields());
        return;
      }
      // El libro se puede recargar con el formulario abierto (D-105): lo escrito
      // sigue aquí y se dice qué ha cambiado.
      const lost = rawLines.filter(l => (l.debit || l.credit) && !ctx.accById(l.accountId)).map(l => l.select);
      if (lost.length) {
        for (const el of lost) if (el.value) el.innerHTML = accountOptions(el.value);
        entryError(t('Elige una cuenta en cada línea con importe: alguna ya no existe en tu libro.'), lost);
        return;
      }
      if (editingEntryId && !ctx.state.entries.some(x => x.id === editingEntryId)) {
        editingEntryId = null;
        openedForm = ''; // cerrar sin guardar lo perdería: se pregunta
        document.getElementById('entryTitle').textContent = t('Nuevo asiento');
        entryError(t('Este asiento ya no existe: se ha borrado desde otro dispositivo o pestaña. Si quieres conservarlo, vuelve a guardar y se creará como nuevo.'), []);
        return;
      }
      const lines = rawLines.filter(l => l.accountId && (l.debit > 0 || l.credit > 0))
        .map(({ accountId, debit, credit }) => ({ accountId, debit, credit })); // el resto es del formulario
      if (!isCalendarDate(date)) { entryError(t('La fecha del asiento no es válida.'), [document.getElementById('entryDate')]); return; }
      if (!desc) { entryError(t('Pon una descripción al asiento.'), [document.getElementById('entryDesc')]); return; }
      if (lines.length < 2) { entryError(t('La partida doble exige al menos 2 líneas con importe.'), amountFields()); return; }
      if (lines.some(l => l.debit > 0 && l.credit > 0)) { entryError(t('Una misma línea no puede tener debe y haber a la vez.'), amountFields()); return; }
      const dCents = lines.reduce((s, l) => s + NR.toCents(l.debit), 0);
      const hCents = lines.reduce((s, l) => s + NR.toCents(l.credit), 0);
      if (dCents !== hCents || dCents <= 0) {
        entryError(t('Asiento descuadrado: debe ({debit}) ≠ haber ({credit}).', { debit: ctx.fmt(NR.fromCents(dCents)), credit: ctx.fmt(NR.fromCents(hCents)) }), amountFields());
        return;
      }
      if (editingEntryId) {
        const e = ctx.state.entries.find(x => x.id === editingEntryId);
        Object.assign(e, { date, desc, lines });
      } else {
        ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date, desc, lines });
      }
      const isNew = !editingEntryId;
      if (quickKind) {
        const picked = quickKind === 'entry' ? lines : [lines.find(l => l.debit > 0), lines.find(l => l.credit > 0)];
        ctx.store.rememberQuick(quickKind, picked.slice(0, 2).map(l => l.accountId));
      }
      ctx.save(); ctx.closeModal(entryModal);
      jumpToMonth(NR.monthKey(date)); ctx.renderAll();
      if (!isNew) return; // corregir un asiento no es crear otro (D-125)
      ctx.track('asiento_creado', { n_lineas: lines.length });
      // La demo sigue contando en asiento_creado (como hasta 2.12.0); esto
      // permite restarla. El servidor guarda solo el primer hito de cada cuenta.
      if (ctx.isDemo) ctx.track('demo_asiento_creado');
      else ctx.track('hito_primer_asiento');
    });

    ctx.dialogs.guardModal(entryModal, () => formText() !== openedForm);
  }

  /** Al cerrar sesión no debe quedar ningún asiento en la página. */
  function reset() {
    editingEntryId = null;
    document.getElementById('entryLines').innerHTML = '';
    document.getElementById('entryDesc').value = '';
    ctx.closeModal(entryModal);
    jumpToMonth(NR.currentMonth());
  }

  return {
    reset,
    render, bind, setMonth, jumpToMonth, clearFilters: clearDiarioFilters,
    accFor, openQuick,
    get month() { return diarioMonth; },
  };
}
