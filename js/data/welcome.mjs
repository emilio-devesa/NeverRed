/* NeverRed — asistente de bienvenida (usuario nuevo sin asientos). */
import { NR } from '../core/nr.mjs';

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
    document.getElementById('btnSkipWelcome').addEventListener('click', () => {
      if (!ctx.state.user.name) ctx.state.user.name = 'contable';
      ctx.save(); ctx.closeModal(welcomeModal); ctx.renderAll();
    });
    document.getElementById('btnStartWelcome').addEventListener('click', () => {
      const { firstOf, findAccByName } = ctx.views.journal;
      ctx.state.user.name = document.getElementById('wName').value.trim() || 'contable';
      ctx.state.user.currency = document.getElementById('wCurrency').value;
      const lines = openingLines({
        cash: document.getElementById('wCash').value,
        bank: document.getElementById('wBank').value,
        debt: document.getElementById('wDebt').value,
      }, {
        cash: findAccByName('efectivo') || firstOf('Activo'),
        bank: findAccByName('principal') || firstOf('Activo'),
        debt: findAccByName('tarjeta') || firstOf('Pasivo'),
        capital: findAccByName('capital') || firstOf('Patrimonio'),
      });
      const missing = lines.some(l => !l.accountId);
      if (lines.length >= 2 && !missing) ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: ctx.todayISO(), desc: 'Asiento de apertura', lines });
      ctx.save(); ctx.closeModal(welcomeModal); ctx.renderAll();
      if (missing) ctx.showAlert('No se ha creado el asiento de apertura: falta una cuenta de activo, pasivo o patrimonio. Créala en Cuentas y añade el asiento a mano.', 'Asiento de apertura');
    });
  }

  return { bind, modal: welcomeModal };
}
