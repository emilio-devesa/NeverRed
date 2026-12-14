/* NeverRed — asistente de bienvenida (usuario nuevo sin asientos). */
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
      const cash = ctx.round2(document.getElementById('wCash').value);
      const bank = ctx.round2(document.getElementById('wBank').value);
      const debt = ctx.round2(document.getElementById('wDebt').value);
      const lines = [];
      if (cash > 0) lines.push({ accountId: findAccByName('efectivo') || firstOf('Activo'), debit: cash, credit: 0 });
      if (bank > 0) lines.push({ accountId: findAccByName('principal') || firstOf('Activo'), debit: bank, credit: 0 });
      const capital = ctx.round2(cash + bank - debt);
      if (debt > 0) lines.push({ accountId: findAccByName('tarjeta') || firstOf('Pasivo'), debit: 0, credit: debt });
      if (capital > 0) lines.push({ accountId: findAccByName('capital') || firstOf('Patrimonio'), debit: 0, credit: capital });
      if (lines.length >= 2) ctx.state.entries.push({ id: ctx.uid(), n: ctx.state.seq++, date: ctx.todayISO(), desc: 'Asiento de apertura', lines });
      ctx.save(); ctx.closeModal(welcomeModal); ctx.renderAll();
    });
  }

  return { bind, modal: welcomeModal };
}
