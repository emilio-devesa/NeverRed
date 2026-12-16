/* NeverRed — exportación, importación y borrado de datos. */
import { STORAGE_KEY } from '../core/constants.mjs';
import { payloadOf, repairDocument, validateDocument } from '../core/document.mjs';

const CONFLICT_HELP = 'Hay dos copias distintas de tus datos. Elige cuál conservar en el aviso de la parte superior y repite la importación si hace falta.';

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

  function exportJson() {
    // El export sigue en decimales para que 2.8.0 pueda importarlo; el blob
    // interno del servidor es el que usa céntimos enteros (schema_version 2).
    const dump = { ...ctx.state, schema_version: 2, amount_unit: 'decimal' };
    const blob = new Blob([JSON.stringify(dump, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = `neverred-${ctx.todayISO()}.json`; a.click();
    URL.revokeObjectURL(a.href);
    ctx.track('export_json');
    logExport();
  }

  /** Lee el archivo sobre una copia. Lanza un Error con el motivo si no vale. */
  function readImport(text) {
    let data;
    try { data = JSON.parse(text); } catch { throw new Error('No es un archivo JSON.'); }
    if (!data || !Array.isArray(data.accounts) || !Array.isArray(data.entries)) {
      throw new Error('Faltan las cuentas o los asientos.');
    }
    const format = data.schema_version;
    if (format !== undefined && (!Number.isInteger(format) || format < 1 || format > 2)) {
      throw new Error('Versión de formato no soportada.');
    }
    if (data.amount_unit && data.amount_unit !== 'decimal') throw new Error('Unidad de importe no soportada.');
    const next = repairDocument({
      user: { ...ctx.state.user },
      accounts: data.accounts,
      entries: data.entries,
      seq: data.seq || data.entries.length + 1,
      budgets: (data.budgets && typeof data.budgets === 'object') ? data.budgets : {},
      recurring: Array.isArray(data.recurring) ? data.recurring : [],
    });
    if (data.currency) next.user.currency = data.currency;
    const problem = validateDocument(payloadOf(next));
    if (problem) throw new Error(problem);
    if (!canRender(next)) throw new Error('Contiene datos que la aplicación no puede mostrar.');
    return next;
  }

  /** Prueba a pintar el documento y deja la pantalla como estaba. Es síncrono:
   *  no hay momento en que se pueda editar la copia de prueba. */
  function canRender(next) {
    const current = ctx.state;
    try {
      ctx.state = next;
      for (const name of ['dashboard', 'journal', 'ledger', 'accounts', 'reports']) ctx.views[name].render();
      return true;
    } catch { return false; }
    finally { ctx.state = current; ctx.renderAll(); }
  }

  /** Importa sin tocar los datos actuales hasta saber que el archivo vale y que
   *  el servidor lo acepta (D-38). */
  async function importJson(text) {
    let next;
    try { next = readImport(text); }
    catch (e) {
      await ctx.showAlert('Archivo no válido. ' + e.message + '\n\nTus datos no han cambiado.', 'Importar');
      return;
    }
    const user = ctx.currentUser;
    if (ctx.sync.conflict) {
      await ctx.showAlert(CONFLICT_HELP, 'Importar');
      return;
    }
    if (!await ctx.sync.flush()) {
      // Una sesión caducada ya ha cerrado la contabilidad: no hay nada que tocar.
      if (!user || ctx.currentUser !== user) return;
      if (!await ctx.showConfirm('Tienes cambios que no se han guardado en el servidor. Si importas el archivo, se sustituirán y se perderán.', { title: 'Importar', ok: 'Importar y perderlos' })) return;
    }
    if (!user || ctx.currentUser !== user) return;
    // Red de seguridad (RC-19): copia del estado del servidor antes de
    // pisarlo. Sin red no se puede crear; la importación queda pendiente.
    try {
      await fetch(ctx.api('/api/data/snapshots'), {
        method: 'POST', headers: ctx.authHeaders(),
        body: JSON.stringify({ reason: 'import' }),
      });
    } catch {}
    if (ctx.currentUser !== user) return;
    const res = await ctx.sync.replace(payloadOf(next));
    // Tras un 401 no hay usuario: no se repone ni se pinta nada (S-18).
    if (ctx.currentUser !== user) {
      await ctx.showAlert('Tu sesión ha caducado y el archivo no se ha importado. Vuelve a entrar e inténtalo de nuevo.', 'Importar');
      return;
    }
    if (res.kind === 'rejected') {
      await ctx.showAlert('El servidor ha rechazado el archivo: ' + (res.error || 'formato inválido') + '\n\nTus datos no han cambiado.', 'Importar');
      return;
    }
    if (res.kind === 'conflict') {
      await ctx.showAlert(CONFLICT_HELP, 'Importar');
      return;
    }
    ctx.state = next;
    if (res.kind === 'ok') {
      ctx.store.persist();
      ctx.sync.markSynced();
      ctx.renderAll();
      await ctx.showAlert('Datos importados correctamente.', 'Importar');
    } else {
      // Sin red o en modo offline: el dato está a salvo en este navegador,
      // pero no se ha subido. No se puede afirmar que ya está sincronizado.
      ctx.save(); ctx.renderAll();
      await ctx.showAlert('Datos importados y guardados solo en este navegador. Se sincronizarán cuando vuelva la conexión.', 'Importar');
    }
    ctx.track('import_json', { n_asientos: next.entries.length });
  }

  function bind() {
    document.getElementById('btnBackupNow').addEventListener('click', () => {
      document.getElementById('btnExport').click();
    });
    document.getElementById('btnExport').addEventListener('click', exportJson);
    document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
    document.getElementById('fileImport').addEventListener('change', ev => {
      const f = ev.target.files[0]; if (!f) return;
      const r = new FileReader();
      r.onload = () => importJson(r.result);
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
      if (!await ctx.showConfirm('¿Borrar TODOS los datos de NeverRed? También se vaciará el historial de versiones. Exporta antes si los quieres conservar.', { title: 'Borrar todo', ok: 'Borrar todo' })) return;
      // RC-18: datos y snapshots se borran juntos en el servidor; sin
      // conexión no se borra nada (no queda una purga pendiente ni copias
      // del estado supuestamente eliminado).
      const resumeSaving = () => { if (ctx.sync.hasUnsaved()) ctx.sync.queueSync(); };
      try {
        // Un guardado en curso volvería a crear los datos después de borrarlos.
        await ctx.sync.settle();
        const res = await fetch(ctx.api('/api/data'), { method: 'DELETE', headers: ctx.authHeaders() });
        if (res.status === 401) { ctx.endSession(true); return; }
        const body = await res.json().catch(() => ({}));
        if (!res.ok) {
          resumeSaving();
          await ctx.showAlert(body.error || 'No se pudo borrar: inténtalo de nuevo.', 'Borrar todo');
          return;
        }
        ctx.sync.etag = body.etag || null;
        ctx.sync.leaveOffline();
        ctx.sync.conflict = null;
        ctx.sync.markSynced();
        try { localStorage.removeItem(STORAGE_KEY); } catch {}
        ctx.state = ctx.store.freshState('');
        ctx.save(); ctx.renderAll();
        ctx.track('wipe');
        await ctx.showAlert('Datos borrados. Se empieza de cero con el plan de cuentas base.', 'Borrar todo');
      } catch {
        resumeSaving();
        await ctx.showAlert('Sin conexión con el servidor: no se ha borrado nada. Inténtalo de nuevo cuando vuelva la conexión.', 'Borrar todo');
      }
    });
  }

  return { bind, exportJson, refreshBackupBanner, logExport, renderBackupReminder };
}
