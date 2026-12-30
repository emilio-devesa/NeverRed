/* NeverRed — cuentas, presupuestos y modal de cuenta. */
import { NR } from '../core/nr.mjs';
import { AMOUNT_HELP, isAmountText } from '../core/document.mjs';
import { applyDynamicStyles, paintList, setFieldError } from '../core/util.mjs';
import { BASE_ACCOUNTS, FIRST_CODE, OLD_CAPITAL_NAMES } from '../core/constants.mjs';
import { fmtPct } from '../core/format.mjs';
import { openingLines } from '../data/welcome.mjs';
import { t, tn } from '../i18n/i18n.mjs';

// Iconos de trazo (como el botón de tema): siguen el color del texto y del
// tema, a diferencia de los emojis, y los lectores de pantalla no los leen.
const svg = d => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const ICON = {
  edit: svg('M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4'),
  archive: svg('M3 4h18v4H3zM5 8v12h14V8M10 12h4'),
  trash: svg('M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3'),
};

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

  /** Primer código libre del grupo del tipo, como en el plan base (U-43).
   *  `own`: la cuenta que se edita, cuyo código también vale. */
  function nextCode(type, own) {
    const used = new Set(ctx.state.accounts.filter(a => a !== own).map(a => String(a.code)));
    let code = FIRST_CODE[type];
    while (used.has(String(code))) code++;
    return String(code);
  }

  function renderAccounts() {
    const tot = ctx.totalsByAccount();
    paintList(document.getElementById('accountsList'), TYPES.map(type => {
      const accs = ctx.state.accounts.filter(a => a.type === type && !a.archived);
      const rows = accs.map(a => {
        const used = isUsed(a.id);
        return `<div class="acc-row"><span class="acc-main"><span class="code">${ctx.esc(a.code)}</span><span class="name">${ctx.esc(a.name)}</span></span>
          <span class="acc-end"><span class="bal">${ctx.fmt(ctx.balanceOf(a, tot))}</span>
          <span class="acc-actions"><button class="btn ghost small icon" type="button" data-acc-edit="${ctx.esc(a.id)}" title="${t('Editar')}" aria-label="${ctx.esc(t('Editar {name}', { name: a.name }))}">${ICON.edit}</button>
          <button class="btn ghost small icon" type="button" data-acc-del="${ctx.esc(a.id)}" title="${used ? t('Tiene movimientos o plantillas: se archivará') : t('Eliminar')}" aria-label="${ctx.esc(used ? t('Archivar {name}', { name: a.name }) : t('Eliminar {name}', { name: a.name }))}">${used ? ICON.archive : ICON.trash}</button></span></span></div>`;
      }).join('') || `<p class="muted small">${t('Sin cuentas.')}</p>`;
      return `<div class="acc-group"><h3>${t(type)}</h3>${rows}</div>`;
    }).join('') + archivedGroup(tot));
  }

  /** Archivar solo oculta la cuenta de los selectores: se puede deshacer (D-46). */
  function archivedGroup(tot) {
    const accs = ctx.state.accounts.filter(a => a.archived);
    if (!accs.length) return '';
    return `<div class="acc-group"><h3>${t('Archivadas')}</h3>
      <p class="muted small">${t('No aparecen en los selectores, pero siguen contando en todos los totales.')}</p>${accs.map(a =>
      `<div class="acc-row"><span class="acc-main"><span class="code">${ctx.esc(a.code)}</span><span class="name">${ctx.esc(a.name)} <span class="muted small">(${ctx.esc(t(a.type))})</span></span></span>
          <span class="acc-end"><span class="bal">${ctx.fmt(ctx.balanceOf(a, tot))}</span>
          <button class="btn ghost small" type="button" data-acc-restore="${ctx.esc(a.id)}" title="${t('Volver a mostrarla en los selectores')}">${t('Restaurar')}</button></span></div>`).join('')}</div>`;
  }

  /** `inPlace`, tras cambiar un límite: textos y barras nuevos con las mismas
   *  casillas. El cambio llega cuando Tab ya ha elegido la siguiente; si esta se
   *  recreara, el foco volvería al principio de la página (U-36). */
  function renderBudgets(inPlace) {
    const spent = NR.monthlySpend(ctx.state.accounts, ctx.state.entries, NR.currentMonth());
    const currency = ctx.esc((ctx.state.user && ctx.state.user.currency) || 'EUR');
    const gastos = ctx.state.accounts.filter(a => a.type === 'Gasto' && !a.archived);
    // B2: parte del mes ya pasada, como raya en cada barra (ritmo lineal).
    const pace = Math.round(NR.monthPace(NR.currentMonth(), ctx.todayISO()) * 1000) / 10;
    const anyLimit = gastos.some(a => NR.budgetStatus(spent[a.id], ctx.state.budgets[a.id]).level !== 'none');
    const note = `<p class="muted small budget-note"${anyLimit ? '' : ' hidden'}>${ctx.esc(t('La raya vertical marca la parte del mes que ya ha pasado ({pct}). Supone un gasto repartido por igual: un pago grande a principio de mes, como el alquiler, adelanta la barra sin que vayas mal.', { pct: fmtPct(pace) }))}</p>`;
    const html = gastos.length ? note + gastos.map(a => {
      const s = spent[a.id];
      const b = Number(ctx.state.budgets[a.id]) || 0;
      const { pct, level } = NR.budgetStatus(s, b);
      const cls = level === 'none' ? '' : level;
      const ahead = level === 'ok' && pct > pace ? t(' · por delante del ritmo del mes') : '';
      const used = t('{pct} % usado', { pct }).replace(' %', '\u00a0%'); // la cifra y su signo, juntos
      const msg = {
        none: `<span class="muted small">${t('sin límite')}</span>`,
        ok: used + ahead,
        warn: '⚠︎ ' + used,
        over: '⚠︎ ' + t('superado por {amount}', { amount: ctx.fmt(ctx.round2(s - b)) }),
      }[level];
      // A3: sin límite no hay nada que llenar; la barra vacía parecía un 0 %.
      const bar = level === 'none'
        ? '<span class="budget-bar none" aria-hidden="true"></span>'
        : `<span class="budget-bar" aria-hidden="true"><span class="fill ${cls}" data-w="${Math.min(100, pct)}"></span><span class="budget-pace" data-l="${pace}"></span></span>`;
      return `<div class="budget-row">
        <span class="budget-name">${ctx.esc(a.name)}<br /><span class="muted small">${b ? t('{spent} de {limit}', { spent: ctx.fmt(s), limit: ctx.fmt(b) }) : ctx.fmt(s)} · ${msg}</span></span>
        ${bar}
        <input type="number" min="0" step="0.01" placeholder="${t('Límite ({currency})', { currency })}" value="${b || ''}" data-budget="${ctx.esc(a.id)}" title="${t('Límite mensual en {currency}', { currency })}" aria-label="${ctx.esc(t('Límite mensual de {name} en {currency}', { name: a.name, currency }))}" />
      </div>`;
    }).join('') : `<p class="muted">${t('No hay cuentas de gasto.')}</p>`;
    const box = document.getElementById('budgetsBox');
    const rows = [...box.querySelectorAll('.budget-row')];
    if (inPlace && rows.length && rows.length === gastos.length) {
      const next = document.createElement('div');
      next.innerHTML = html;
      box.querySelector('.budget-note').hidden = !anyLimit;
      next.querySelectorAll('.budget-row').forEach((row, i) => {
        const [name, bar, input] = row.children;
        rows[i].children[0].replaceWith(name);
        rows[i].children[1].replaceWith(bar);
        rows[i].children[2].value = input.value;
      });
    } else box.innerHTML = html;
    applyDynamicStyles(box);
  }

  /** Cambiar el tipo mueve los asientos ya hechos a otra parte del balance y de
   *  los informes, también en los meses anteriores: se avisa antes (D-107). */
  async function confirmType(id, type) {
    const acc = ctx.accById(id);
    const n = acc && acc.type !== type
      ? ctx.state.entries.filter(e => e.lines.some(l => l.accountId === id)).length : 0;
    if (!n) return true;
    const budget = type !== 'Gasto' && ctx.state.budgets && ctx.state.budgets[id]
      ? ' ' + t('También se quitará su presupuesto.') : '';
    return await ctx.showConfirm(tn(n,
      '«{name}» tiene {n} asiento. Si pasa de {from} a {to}, el balance y los informes cambian también en los meses anteriores. El asiento no se modifica.',
      '«{name}» tiene {n} asientos. Si pasa de {from} a {to}, el balance y los informes cambian también en los meses anteriores. Los asientos no se modifican.',
      { name: acc.name, from: t(acc.type), to: t(type) }) + budget,
    { title: t('Cambiar el tipo de la cuenta'), ok: t('Cambiar tipo') }) === true;
  }

  /** Saldo inicial (N-20): contra qué cuenta se apunta y qué se explica. Sin `against` no se
   *  puede poner; a una cuenta con movimientos, otro asiento se le sumaría. */
  function openingFor(type, acc) {
    if (type !== 'Activo' && type !== 'Pasivo') return { help: '' };
    if (acc && ctx.state.entries.some(e => e.lines.some(l => l.accountId === acc.id))) {
      return { help: t('El saldo sale de los asientos de la cuenta. Para corregirlo, cámbialos en el diario.') };
    }
    const against = ctx.accById(ctx.views.journal.accFor('capital', acc && acc.id));
    if (!against) return { help: t('Para poner un saldo inicial hace falta una cuenta de patrimonio, como «Capital inicial». Créala antes.') };
    const account = against.name;
    return { against: against.id, help: type === 'Activo'
      ? t('Cuánto hay hoy en la cuenta o, si es un bien, cuánto vale. Se guarda como un asiento contra «{account}».', { account })
      : t('Cuánto debes hoy. Se guarda como un asiento contra «{account}».', { account }) };
  }

  function paintOpening() {
    const { against, help } = openingFor(document.getElementById('accType').value, editingAccountId && ctx.accById(editingAccountId));
    const note = document.getElementById('accOpeningHelp');
    document.getElementById('accOpeningRow').hidden = !against;
    note.textContent = help;
    note.hidden = !help;
  }

  /** El saldo escrito: vacío si no hay o no se ofrece, null si no se puede guardar tal cual. */
  function openingText() {
    if (document.getElementById('accOpeningRow').hidden) return '';
    const input = document.getElementById('accOpening');
    const raw = String(input.value ?? '').trim();
    return input.validity?.badInput || (raw && !isAmountText(raw)) ? null : raw;
  }

  function openAccountModal(editId) {
    editingAccountId = editId || null;
    const a = editId ? ctx.accById(editId) : null;
    document.getElementById('accountTitle').textContent = a ? t('Editar cuenta') : t('Nueva cuenta');
    document.getElementById('accName').value = a?.name || '';
    document.getElementById('accType').value = a?.type || 'Activo';
    document.getElementById('accCode').value = a?.code || '';
    for (const v of [0, '']) document.getElementById('accOpening').value = v; // antes 0: así se borra también lo ilegible
    paintOpening();
    setFieldError(document.getElementById('accError'), '');
    ctx.openModal(accountModal);
    document.getElementById('accName').focus();
  }

  function bind() {
    document.getElementById('accountsList').addEventListener('click', async ev => {
      // El clic puede caer en el dibujo del icono y no en el botón (U-28).
      const { accEdit: ed, accDel: del, accRestore: back } = (ev.target.closest('button') || ev.target).dataset;
      if (ed) openAccountModal(ed);
      if (back) {
        ctx.accById(back).archived = false;
        ctx.save(); ctx.renderAll();
      }
      if (del) {
        const name = ctx.accById(del).name;
        if (!isUsed(del) && !await ctx.showConfirm(t('¿Eliminar la cuenta «{name}»? No tiene movimientos ni plantillas. También se quitará su presupuesto.', { name }), { title: t('Eliminar cuenta'), ok: t('Eliminar') })) return;
        const acc = ctx.accById(del); // el estado pudo cambiar durante la pregunta
        if (!acc) return;
        if (isUsed(del)) {
          acc.archived = true;
          ctx.track('cuenta_archivada');
        }
        else {
          ctx.state.accounts = ctx.state.accounts.filter(a => a.id !== del);
          if (ctx.state.budgets) delete ctx.state.budgets[del];
        }
        ctx.save(); ctx.renderAll();
      }
    });

    const budgetsBox = document.getElementById('budgetsBox');
    function rejectLimit(input) {
      // Vuelve al límite anterior. Un texto ilegible ya vale '': ponerle '' no lo
      // borraría en todos los navegadores, así que antes pasa por 0.
      input.value = 0;
      renderBudgets(true);
      input.focus(); // al cerrar el aviso se vuelve a esta casilla
      ctx.showAlert(t('Escribe el límite sin separar los miles, como 1234,56. Admite como máximo dos decimales, no puede ser negativo ni pasar de 9.999.999.999.999,99. Se conserva el anterior.'), t('Presupuesto'));
    }
    // Sin límite anterior, escribir algo ilegible no es un «cambio» para el
    // navegador: el valor sigue siendo ''. Se mira al salir de la casilla (D-106).
    budgetsBox.addEventListener('focusout', ev => { if (ev.target.validity?.badInput) rejectLimit(ev.target); });
    budgetsBox.addEventListener('change', ev => {
      const id = ev.target.dataset.budget;
      if (!id) return;
      const raw = String(ev.target.value ?? '').trim();
      // Un texto que no es un número llega vacío: no es lo mismo que borrarlo.
      if (ev.target.validity?.badInput || (raw && !isAmountText(raw))) {
        rejectLimit(ev.target);
        return;
      }
      const v = ctx.round2(raw);
      if (v > 0) ctx.state.budgets[id] = v;
      else delete ctx.state.budgets[id];
      ctx.save(); renderBudgets(true); ctx.views.dashboard.render();
    });

    document.getElementById('btnNewAccount').addEventListener('click', () => openAccountModal());
    document.getElementById('btnCancelAcc').addEventListener('click', () => ctx.closeModal(accountModal));
    document.getElementById('accType').addEventListener('change', paintOpening);
    document.getElementById('accountForm').addEventListener('submit', async ev => {
      ev.preventDefault();
      const name = document.getElementById('accName').value.trim();
      const type = document.getElementById('accType').value;
      const err = document.getElementById('accError');
      if (!name) { setFieldError(err, t('La cuenta necesita un nombre.'), document.getElementById('accName')); return; }
      const opening = openingText();
      if (opening === null) { setFieldError(err, t(AMOUNT_HELP), document.getElementById('accOpening')); return; }
      const id = editingAccountId;
      if (id && !await confirmType(id, type)) return;
      const acc = id && ctx.accById(id);
      if (id && !acc) { setFieldError(err, t('Esta cuenta ya no existe: se ha borrado desde otro dispositivo o pestaña.')); return; }
      const { against, help } = openingFor(type, acc);
      if (NR.toCents(opening) && !against) { // el libro ha cambiado con el diálogo abierto
        paintOpening();
        setFieldError(err, help);
        return;
      }
      const code = document.getElementById('accCode').value.trim() || nextCode(type, acc);
      const saved = acc || { id: ctx.uid(), name, type, code, archived: false };
      if (acc) {
        Object.assign(acc, { name, type, code });
        if (type !== 'Gasto' && ctx.state.budgets) delete ctx.state.budgets[id];
      }
      else {
        ctx.state.accounts.push(saved);
        if (!ctx.isDemo) ctx.track('hito_primera_cuenta');
      }
      // Las mismas líneas que el asiento de apertura de la bienvenida; sin saldo, ninguna.
      const lines = openingLines(type === 'Pasivo' ? { debt: opening } : { cash: opening },
        { cash: saved.id, debt: saved.id, capital: against });
      if (lines.length) {
        ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: ctx.todayISO(), desc: t('Saldo inicial: {name}', { name }), lines });
      }
      ctx.save(); ctx.closeModal(accountModal); ctx.renderAll();
    });

    document.getElementById('btnReset').addEventListener('click', async () => {
      if (!await ctx.showConfirm(t('¿Restablecer el plan de cuentas base? No se borran tus asientos.'), { title: t('Restablecer plan'), ok: t('Restablecer'), okClass: 'btn primary' })) return;
      const existing = new Set(ctx.state.accounts.map(a => a.code + '|' + a.name));
      // Las del plan base, en el idioma actual; una que ya esté con su nombre
      // en español (o en el idioma actual) no se duplica.
      BASE_ACCOUNTS.forEach(a => {
        const names = [a.name, t(a.name), ...(a.code === '101' ? OLD_CAPITAL_NAMES : [])];
        if (names.some(name => existing.has(a.code + '|' + name))) return;
        ctx.state.accounts.push({ id: ctx.uid(), ...a, name: t(a.name), archived: false });
      });
      ctx.save(); ctx.renderAll();
    });

    ctx.dialogs.registerModal(accountModal);
  }

  return { render: renderAccounts, renderBudgets, bind, openAccountModal };
}
