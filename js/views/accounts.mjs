/* NeverRed — cuentas, presupuestos y modal de cuenta. */
import { NR } from '../core/nr.mjs';
import { MAX_AMOUNT } from '../core/document.mjs';
import { applyDynamicStyles, setFieldError } from '../core/util.mjs';
import { BASE_ACCOUNTS } from '../core/constants.mjs';

export function createAccountsView(ctx) {
  let editingAccountId = null;
  const accountModal = document.getElementById('accountModal');
  const TYPES = NR.TYPES;

  /** ¿La usa algún asiento o alguna plantilla mensual? Borrarla dejaría una
   *  referencia rota y el servidor rechazaría todos los guardados (D-31). */
  function isUsed(id) {
    return [...ctx.state.entries, ...(ctx.state.recurring || [])]
      .some(x => x.lines.some(l => l.accountId === id));
  }

  function renderAccounts() {
    const t = ctx.totalsByAccount();
    document.getElementById('accountsList').innerHTML = TYPES.map(type => {
      const accs = ctx.state.accounts.filter(a => a.type === type && !a.archived);
      const rows = accs.map(a => {
        const used = isUsed(a.id);
        return `<div class="acc-row"><span class="code">${ctx.esc(a.code)}</span><span>${ctx.esc(a.name)}</span>
          <span class="bal">${ctx.fmt(ctx.balanceOf(a, t))}</span>
          <button data-acc-edit="${ctx.esc(a.id)}" title="Editar">✏️</button>
          <button data-acc-del="${ctx.esc(a.id)}" title="${used ? 'Tiene movimientos o plantillas: se archivará' : 'Eliminar'}">${used ? '📦' : '🗑️'}</button></div>`;
      }).join('') || '<p class="muted small">Sin cuentas.</p>';
      return `<div class="acc-group"><h3>${type}</h3>${rows}</div>`;
    }).join('');
  }

  function renderBudgets() {
    const m = ctx.todayISO().slice(0, 7);
    const spent = {};
    for (const e of ctx.state.entries) {
      if (!e.date.startsWith(m)) continue;
      for (const l of e.lines) {
        const a = ctx.accById(l.accountId);
        if (a && a.type === 'Gasto') spent[a.id] = ctx.round2((spent[a.id] || 0) + (Number(l.debit) || 0) - (Number(l.credit) || 0));
      }
    }
    const gastos = ctx.state.accounts.filter(a => a.type === 'Gasto' && !a.archived);
    document.getElementById('budgetsBox').innerHTML = gastos.length ? gastos.map(a => {
      const s = spent[a.id] || 0;
      const b = Number(ctx.state.budgets[a.id]) || 0;
      const pct = b > 0 ? Math.min(100, Math.round(s / b * 100)) : 0;
      const cls = !b ? '' : (s > b ? 'over' : (pct >= 80 ? 'warn' : 'ok'));
      const msg = !b ? '<span class="muted small">sin límite</span>'
        : (s > b ? `⚠️ superado por ${ctx.fmt(s - b)}` : (pct >= 80 ? `⚠️ ${pct} % usado` : `${pct} % usado`));
      return `<div class="budget-row">
        <span class="budget-name">${ctx.esc(a.name)}<br /><span class="muted small">${ctx.fmt(s)}${b ? ' de ' + ctx.fmt(b) : ''} · ${msg}</span></span>
        <span class="budget-bar"><span class="fill ${cls}" data-w="${pct}"></span></span>
        <input type="number" min="0" step="1" placeholder="Límite €" value="${b || ''}" data-budget="${ctx.esc(a.id)}" title="Límite mensual en €" />
      </div>`;
    }).join('') : '<p class="muted">No hay cuentas de gasto.</p>';
    applyDynamicStyles(document.getElementById('budgetsBox'));
  }

  function openAccountModal(editId) {
    editingAccountId = editId || null;
    const a = editId ? ctx.accById(editId) : null;
    document.getElementById('accountTitle').textContent = a ? 'Editar cuenta' : 'Nueva cuenta';
    document.getElementById('accName').value = a?.name || '';
    document.getElementById('accType').value = a?.type || 'Activo';
    document.getElementById('accCode').value = a?.code || '';
    setFieldError(document.getElementById('accError'), '');
    ctx.openModal(accountModal);
    document.getElementById('accName').focus();
  }

  function bind() {
    document.getElementById('accountsList').addEventListener('click', async ev => {
      const ed = ev.target.dataset.accEdit, del = ev.target.dataset.accDel;
      if (ed) openAccountModal(ed);
      if (del) {
        const name = ctx.accById(del).name;
        if (!isUsed(del) && !await ctx.showConfirm(`¿Eliminar la cuenta «${name}»? No tiene movimientos ni plantillas. También se quitará su presupuesto.`, { title: 'Eliminar cuenta', ok: 'Eliminar' })) return;
        const acc = ctx.accById(del); // el estado pudo cambiar durante la pregunta
        if (!acc) return;
        if (isUsed(del)) acc.archived = true;
        else {
          ctx.state.accounts = ctx.state.accounts.filter(a => a.id !== del);
          if (ctx.state.budgets) delete ctx.state.budgets[del];
        }
        ctx.save(); ctx.renderAll();
      }
    });

    document.getElementById('budgetsBox').addEventListener('change', ev => {
      const id = ev.target.dataset.budget;
      if (!id) return;
      const v = ctx.round2(ev.target.value);
      if (v > MAX_AMOUNT) {
        renderBudgets(); // vuelve al límite anterior
        ctx.showAlert('El límite no puede pasar de 9.999.999.999.999,99.', 'Presupuesto');
        return;
      }
      if (v > 0) ctx.state.budgets[id] = v;
      else delete ctx.state.budgets[id];
      ctx.save(); renderBudgets(); ctx.views.dashboard.render();
    });

    document.getElementById('btnNewAccount').addEventListener('click', () => openAccountModal());
    document.getElementById('btnCancelAcc').addEventListener('click', () => ctx.closeModal(accountModal));
    document.getElementById('btnSaveAcc').addEventListener('click', () => {
      const name = document.getElementById('accName').value.trim();
      const type = document.getElementById('accType').value;
      const code = document.getElementById('accCode').value.trim() || String(600 + ctx.state.accounts.length);
      const err = document.getElementById('accError');
      if (!name) { setFieldError(err, 'La cuenta necesita un nombre.'); return; }
      if (editingAccountId) Object.assign(ctx.accById(editingAccountId), { name, type, code });
      else ctx.state.accounts.push({ id: ctx.uid(), name, type, code, archived: false });
      ctx.save(); ctx.closeModal(accountModal); ctx.renderAll();
    });

    document.getElementById('btnReset').addEventListener('click', async () => {
      if (!await ctx.showConfirm('¿Restablecer el plan de cuentas base? No se borran tus asientos.', { title: 'Restablecer plan', ok: 'Restablecer', okClass: 'btn primary' })) return;
      const existing = new Set(ctx.state.accounts.map(a => a.code + '|' + a.name));
      BASE_ACCOUNTS.forEach(a => {
        if (!existing.has(a.code + '|' + a.name)) ctx.state.accounts.push({ id: ctx.uid(), ...a, archived: false });
      });
      ctx.save(); ctx.renderAll();
    });

    ctx.dialogs.registerModal(accountModal);
  }

  return { render: renderAccounts, renderBudgets, bind, openAccountModal };
}
