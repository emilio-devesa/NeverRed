/* NeverRed — asistente de bienvenida (usuario nuevo sin asientos). */
import { AMOUNT_HELP, isAmountText, MAX_AMOUNT, TOO_BIG } from '../core/document.mjs';
import { NR } from '../core/nr.mjs';
import { clip } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

/** Líneas del asiento de apertura, siempre cuadradas. Si las deudas superan al
 *  dinero, la diferencia va al debe de «Capital inicial» (D-30). */
export function openingLines({ cash, bank, debt }, ids) {
  const [c, b, d] = [cash, bank, debt].map(v => Math.max(0, NR.toCents(v)));
  const line = (accountId, debit, credit) =>
    ({ accountId, debit: NR.fromCents(debit), credit: NR.fromCents(credit) });
  const lines = [];
  if (c) lines.push(line(ids.cash, c, 0));
  if (b) lines.push(line(ids.bank, b, 0));
  if (d) lines.push(line(ids.debt, 0, d));
  const capital = c + b - d;
  if (capital) lines.push(line(ids.capital, Math.max(0, -capital), Math.max(0, capital)));
  return lines;
}

export function createWelcome(ctx) {
  const welcomeModal = document.getElementById('welcomeModal');

  function bind() {
    // Escape equivale a «Empezar vacío» (U-27): cerrar sin más dejaba el nombre en blanco.
    welcomeModal.addEventListener('keydown', e => {
      if (e.key === 'Escape') document.getElementById('btnSkipWelcome').click();
    });
    document.getElementById('btnSkipWelcome').addEventListener('click', () => {
      if (!ctx.state.user.name) ctx.state.user.name = 'contable';
      ctx.state.user.currency = document.getElementById('wCurrency').value; // la que haya elegido (U-42)
      ctx.save(); ctx.closeModal(welcomeModal); ctx.renderAll();
    });
    document.getElementById('welcomeForm').addEventListener('submit', async ev => {
      ev.preventDefault();
      // Lo que no se puede guardar tal cual se corrige: ni se da por cero (D-106)
      // ni se redondea (D-109).
      const wrong = ['wCash', 'wBank', 'wDebt'].map(id => document.getElementById(id))
        .find(el => el.validity?.badInput || (el.value.trim() && !isAmountText(el.value.trim())));
      if (wrong) {
        await ctx.showAlert(t(AMOUNT_HELP), t('Asiento de apertura'));
        wrong.focus();
        return;
      }
      const { accFor } = ctx.views.journal;
      ctx.state.user.name = document.getElementById('wName').value.trim() || 'contable';
      // D-91: el nombre se perdía al volver a entrar; ahora va a la cuenta.
      if (ctx.state.user.name !== ctx.currentUser.name) ctx.settings.rename(clip(ctx.state.user.name, 40));
      ctx.state.user.currency = document.getElementById('wCurrency').value;
      const lines = openingLines({
        cash: document.getElementById('wCash').value,
        bank: document.getElementById('wBank').value,
        debt: document.getElementById('wDebt').value,
      }, { cash: accFor('cash'), bank: accFor('bank'), debt: accFor('card'), capital: accFor('capital') });
      const problem = lines.some(l => !l.accountId)
        ? t('falta una cuenta de activo, pasivo o patrimonio')
        : (lines.some(l => Math.max(l.debit, l.credit) > MAX_AMOUNT) ? t('tiene {what}', { what: t(TOO_BIG) }) : '');
      if (!ctx.isDemo) ctx.track('hito_bienvenida_completada');
      if (lines.length >= 2 && !problem) ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: ctx.todayISO(), desc: t('Asiento de apertura'), lines });
      ctx.save(); ctx.closeModal(welcomeModal); ctx.renderAll();
      if (problem) ctx.showAlert(t('No se ha creado el asiento de apertura: {problem}. Añádelo a mano desde el diario.', { problem: t(problem) }), t('Asiento de apertura'));
    });
  }

  return { bind, modal: welcomeModal };
}
