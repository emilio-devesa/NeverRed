/* NeverRed — historial de versiones del servidor (P-F2).
 * Lista, descarga y restaura los snapshots que crea el backend; restaurar
 * exige confirmación y guarda antes una copia del estado actual. */
import { createOnce } from '../core/util.mjs';
import { currentLocale, t } from '../i18n/i18n.mjs';
export function reasonLabel(reason) {
  const labels = {
    auto: t('Automática'),
    import: t('Antes de importar'),
    conflict: t('Antes de resolver un conflicto'),
    restore: t('Antes de restaurar'),
    damaged: t('Datos dañados'),
    wipe: t('Antes de borrar todo'),
  };
  return labels[reason] || t('Copia');
}

export function snapshotSize(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1024) return t('{n} B', { n });
  if (n < 1024 * 1024) return t('{n} KB', { n: Math.round(n / 1024) });
  const mb = new Intl.NumberFormat(currentLocale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return t('{n} MB', { n: mb.format(n / (1024 * 1024)) });
}

/** Día y hora de un instante del servidor, en segundos. */
export function fmtWhen(ts) {
  return new Date(ts * 1000).toLocaleString(currentLocale(),
    { dateStyle: 'short', timeStyle: 'short' });
}

export function createHistory(ctx) {
  let snapshots = [];
  const modal = document.getElementById('historyModal');
  const once = createOnce();

  async function load() {
    const res = await fetch(ctx.api('/api/data/snapshots'), { headers: ctx.authHeaders() });
    if (res.status === 401) { ctx.endSession(true); return false; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(t(data.error) || t('No se pudo leer el historial.'));
    snapshots = data.snapshots || [];
    return true;
  }

  function render() {
    const box = document.getElementById('historyList');
    if (!box) return;
    if (!snapshots.length) {
      box.innerHTML = `<p class="muted small">${t('Aún no hay versiones guardadas. Se crean al guardar (una por hora como máximo), al importar y antes de restaurar.')}</p>`;
      return;
    }
    box.innerHTML = snapshots.map(s => `<div class="acc-row">
      <span class="bal muted small">${ctx.esc(fmtWhen(s.created_at))}</span>
      <span>${ctx.esc(reasonLabel(s.reason))}</span>
      <span class="bal muted small">${ctx.esc(snapshotSize(s.size))}</span>
      <span class="spacer"></span>
      <button class="btn ghost small" type="button" data-restore="${s.id}">${t('Restaurar')}</button>
      <button class="btn ghost small" type="button" data-download="${s.id}">${t('Descargar')}</button>
    </div>`).join('');
  }

  async function open() {
    const err = document.getElementById('historyError');
    err.textContent = '';
    document.getElementById('historyList').innerHTML = `<p class="muted small">${t('Cargando…')}</p>`;
    ctx.openModal(modal);
    document.getElementById('btnCloseHistory').focus();
    try {
      if (await load()) render();
    } catch (e) {
      document.getElementById('historyList').innerHTML = '';
      err.textContent = e.message || t('No se pudo leer el historial.');
    }
  }

  /** Guarda una versión en un archivo. Con un enlace, si la sesión había terminado, el
   *  mensaje de la API sustituía a la aplicación (U-85). */
  async function download(id) {
    const { created_at: when } = snapshots.find(s => String(s.id) === String(id));
    const tell = text => ctx.showAlert(text, t('Historial de versiones'));
    try {
      const res = await fetch(ctx.api('/api/data/snapshots/' + id + '/download'), { headers: ctx.authHeaders() });
      if (res.status === 401) { ctx.endSession(true); return; }
      if (!res.ok) {
        const { error } = await res.json().catch(() => ({}));
        await tell(t(error) || t('No se pudo descargar la versión.'));
        return;
      }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(await res.blob());
      a.download = `neverred-version-${new Date(when * 1000).toISOString().slice(0, 19).replace(/[-:]/g, '').replace('T', '-')}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch { await tell(t('Sin conexión con el servidor. Inténtalo de nuevo.')); }
  }

  async function restore(id) {
    const snap = snapshots.find(s => String(s.id) === String(id));
    if (!snap) return;
    if (ctx.sync.offline) {
      await ctx.showAlert(t('Sin conexión: no se puede restaurar una versión. Lo local sigue intacto.'), t('Restaurar versión'));
      return;
    }
    if (!await ctx.sync.flush()) {
      if (!ctx.currentUser) return; // sesión caducada
      await ctx.showAlert(t('Tienes cambios sin sincronizar. Vuelve a conectarte y espera a que se guarden antes de restaurar una versión, o perderías esos cambios.'), t('Restaurar versión'));
      return;
    }
    if (!ctx.sync.etag) {
      await ctx.showAlert(t('Recarga la página antes de restaurar: falta la versión actual de los datos.'), t('Restaurar versión'));
      return;
    }
    const ok = await ctx.showConfirm(
      t('¿Restaurar la versión del {when}? El estado actual se guardará antes en el historial.', { when: fmtWhen(snap.created_at) }),
      { title: t('Restaurar versión'), ok: t('Restaurar') });
    if (!ok) return;
    try {
      const answer = await ctx.twofactor.prove(t('Escribe un código para restaurar la versión:'),
        { password: false, title: t('Restaurar versión'), ok: t('Restaurar') },
        proof => fetch(ctx.api('/api/data/snapshots/' + snap.id + '/restore'), {
          method: 'POST',
          headers: ctx.authHeaders({ 'If-Match': ctx.sync.etag }),
          body: JSON.stringify(proof),
        }));
      if (!answer) return;
      const { res, data: body } = answer;
      if (res.status === 401) { ctx.endSession(true); return; }
      if (res.status === 409) {
        await ctx.showAlert(t('Los datos cambiaron desde que abriste el historial. Recarga la página e inténtalo de nuevo.'), t('Restaurar versión'));
        return;
      }
      if (!res.ok) {
        await ctx.showAlert(t(body.error) || t('No se pudo restaurar la versión.'), t('Restaurar versión'));
        return;
      }
      // La restauración manda: se descarta cualquier copia local pendiente y
      // se recarga el estado del servidor con su ETag nuevo.
      ctx.sync.etag = body.etag || null;
      ctx.sync.leaveOffline();
      ctx.sync.conflict = null;
      ctx.sync.markSynced();
      const loaded = await ctx.auth.loadUserData();
      if (loaded !== 'ok') {
        await ctx.showAlert(t('La versión se restauró, pero no se pudo recargar. Vuelve a cargar la página.'), t('Restaurar versión'));
        return;
      }
      ctx.renderAll();
      ctx.sync.setSync('ok');
      ctx.closeModal(modal);
      await ctx.showAlert(t('Versión restaurada. El estado anterior quedó guardado en el historial.'), t('Restaurar versión'));
    } catch {
      await ctx.showAlert(t('Sin conexión con el servidor: no se ha restaurado nada.'), t('Restaurar versión'));
    }
  }

  function bind() {
    document.getElementById('btnHistory').addEventListener('click', open);
    document.getElementById('btnCloseHistory').addEventListener('click', () => ctx.closeModal(modal));
    document.getElementById('historyList').addEventListener('click', ev => {
      const btn = ev.target.closest('[data-restore]');
      if (btn) return restore(btn.dataset.restore);
      const file = ev.target.closest('[data-download]');
      if (file) return once(file, () => download(file.dataset.download));
    });
    ctx.dialogs.registerModal(modal);
  }

  return {
    bind, open, load, render,
    reset() {
      snapshots = [];
      const box = document.getElementById('historyList');
      if (box) box.innerHTML = '';
      const err = document.getElementById('historyError');
      if (err) err.textContent = '';
      if (modal && !modal.hidden) ctx.closeModal(modal);
    },
  };
}
