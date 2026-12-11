/* NeverRed — exportación, importación y borrado de datos. */
import { STORAGE_KEY } from '../core/constants.mjs';

export function createBackup(ctx) {
  async function logExport() {
    // Marca la copia para el recordatorio (silencioso: no bloquea la descarga).
    try {
      await fetch(ctx.api('/api/export-log'), { method: 'POST', headers: ctx.authHeaders() });
      const card = document.getElementById('backupCard');
      if (card) card.hidden = true;
    } catch {}
  }

  async function refreshBackupBanner() {
    if (!ctx.currentUser) return;
    try {
      const me = await (await fetch(ctx.api('/api/me'), { headers: ctx.authHeaders() })).json();
      renderBackupReminder(me.last_export);
    } catch {}
  }

  function renderBackupReminder(lastExport) {
    const card = document.getElementById('backupCard');
    if (!card) return;
    const days = lastExport ? Math.floor((Date.now() / 1000 - lastExport) / 86400) : 999;
    if (days < 30) { card.hidden = true; return; }
    document.getElementById('backupText').textContent = lastExport
      ? `Llevas ${days} días sin exportar copia. Tarda 5 segundos.`
      : 'Aún no has exportado ninguna copia. Tarda 5 segundos.';
    card.hidden = false;
  }

  function bind() {
    document.getElementById('btnBackupNow').addEventListener('click', () => {
      document.getElementById('btnExport').click();
    });
    document.getElementById('btnExport').addEventListener('click', () => {
      // El export sigue en decimales para que 2.8.0 pueda importarlo; el blob
      // interno del servidor es el que usa céntimos enteros (schema_version 2).
      const dump = { ...ctx.state, schema_version: 2, amount_unit: 'decimal' };
      const blob = new Blob([JSON.stringify(dump, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = `neverred-${ctx.todayISO()}.json`; a.click();
      URL.revokeObjectURL(a.href);
      ctx.track('export_json');
      logExport();
    });
    document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
    document.getElementById('fileImport').addEventListener('change', ev => {
      const f = ev.target.files[0]; if (!f) return;
      const r = new FileReader();
      r.onload = async () => {
        const backup = JSON.stringify(ctx.state);
        try {
          const data = JSON.parse(r.result);
          if (!Array.isArray(data.accounts) || !Array.isArray(data.entries)) throw new Error('formato inválido');
          const format = data.schema_version;
          if (format !== undefined && (!Number.isInteger(format) || format < 1 || format > 2)) {
            throw new Error('versión de formato no soportada');
          }
          if (data.amount_unit && data.amount_unit !== 'decimal') {
            throw new Error('unidad de importe no soportada');
          }
          ctx.state.accounts = data.accounts;
          ctx.state.entries = data.entries || [];
          ctx.state.seq = data.seq || ctx.state.entries.length + 1;
          ctx.state.budgets = (data.budgets && typeof data.budgets === 'object') ? data.budgets : {};
          ctx.state.recurring = Array.isArray(data.recurring) ? data.recurring : [];
          if (data.currency) ctx.state.user.currency = data.currency;
          ctx.save(); ctx.renderAll();
          const ok = await ctx.sync.syncToServer();
          if (ok === false) {
            ctx.state = JSON.parse(backup); ctx.save(); ctx.renderAll();
            await ctx.showAlert('Archivo no válido: la base de datos lo ha rechazado. Se han restaurado tus datos.', 'Importar');
          } else {
            if (ok === true) {
              await ctx.showAlert('Datos importados correctamente.', 'Importar');
            } else {
              // Sin red o en modo offline: el dato está a salvo en este navegador,
              // pero no se ha subido. No se puede afirmar que ya está sincronizado.
              ctx.store.markOfflinePending();
              await ctx.showAlert('Datos importados y guardados solo en este navegador. Se sincronizarán cuando vuelva la conexión.', 'Importar');
            }
            ctx.track('import_json', { n_asientos: (data.entries || []).length });
          }
        } catch { await ctx.showAlert('Archivo no válido.', 'Importar'); }
      };
      r.readAsText(f); ev.target.value = '';
    });
    document.getElementById('btnCsvTrial').addEventListener('click', () => {
      const t = ctx.totalsByAccount();
      const rows = [['codigo', 'cuenta', 'tipo', 'debe', 'haber', 'saldo']];
      for (const a of ctx.state.accounts) rows.push([a.code, a.name, a.type, t[a.id]?.debit || 0, t[a.id]?.credit || 0, ctx.balanceOf(a, t)]);
      const csv = rows.map(r => r.map(x => `"${String(x).replaceAll('"', '""')}"`).join(';')).join('\n');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
      a.download = `neverred-balance-${ctx.todayISO()}.csv`; a.click();
    });
    document.getElementById('btnWipe').addEventListener('click', async () => {
      if (!await ctx.showConfirm('¿Borrar TODOS los datos de NeverRed? Exporta antes si los quieres conservar.', { title: 'Borrar todo', ok: 'Borrar todo' })) return;
      localStorage.removeItem(STORAGE_KEY);
      ctx.state = ctx.store.freshState('');
      ctx.save(); ctx.renderAll();
    });
  }

  return { bind, refreshBackupBanner, logExport, renderBackupReminder };
}
