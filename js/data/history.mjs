/* NeverRed — historial de versiones del servidor (P-F2).
 * Lista, descarga y restaura los snapshots que crea el backend; restaurar
 * exige confirmación y guarda antes una copia del estado actual. */
export function reasonLabel(reason) {
  const labels = {
    auto: 'Automática',
    import: 'Antes de importar',
    restore: 'Antes de restaurar',
    damaged: 'Datos dañados',
  };
  return labels[reason] || 'Copia';
}

export function snapshotSize(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return Math.round(n / 1024) + ' KB';
  return (n / (1024 * 1024)).toFixed(1).replace('.', ',') + ' MB';
}

export function createHistory(ctx) {
  let snapshots = [];
  const modal = document.getElementById('historyModal');

  function fmtWhen(ts) {
    return new Date(ts * 1000).toLocaleString('es-ES',
      { dateStyle: 'short', timeStyle: 'short' });
  }

  async function load() {
    const res = await fetch(ctx.api('/api/data/snapshots'), { headers: ctx.authHeaders() });
    if (res.status === 401) { ctx.endSession(true); return false; }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || 'No se pudo leer el historial.');
    snapshots = data.snapshots || [];
    return true;
  }

  function render() {
    const box = document.getElementById('historyList');
    if (!box) return;
    if (!snapshots.length) {
      box.innerHTML = '<p class="muted small">Aún no hay versiones guardadas. Se crean al guardar (una por hora como máximo), al importar y antes de restaurar.</p>';
      return;
    }
    box.innerHTML = snapshots.map(s => `<div class="acc-row">
      <span class="bal muted small">${ctx.esc(fmtWhen(s.created_at))}</span>
      <span>${ctx.esc(reasonLabel(s.reason))}</span>
      <span class="bal muted small">${ctx.esc(snapshotSize(s.size))}</span>
      <span class="spacer"></span>
      <button class="btn ghost small" type="button" data-restore="${s.id}">Restaurar</button>
      <a class="btn ghost small" href="${ctx.esc(ctx.api('/api/data/snapshots/' + s.id + '/download'))}">Descargar</a>
    </div>`).join('');
  }

  async function open() {
    const err = document.getElementById('historyError');
    err.textContent = '';
    document.getElementById('historyList').innerHTML = '<p class="muted small">Cargando…</p>';
    ctx.openModal(modal);
    document.getElementById('btnCloseHistory').focus();
    try {
      if (await load()) render();
    } catch (e) {
      document.getElementById('historyList').innerHTML = '';
      err.textContent = e.message || 'No se pudo leer el historial.';
    }
  }

  async function restore(id) {
    const snap = snapshots.find(s => String(s.id) === String(id));
    if (!snap) return;
    if (ctx.sync.offline) {
      await ctx.showAlert('Sin conexión: no se puede restaurar una versión. Lo local sigue intacto.', 'Restaurar versión');
      return;
    }
    if (!await ctx.sync.flush()) {
      if (!ctx.currentUser) return; // sesión caducada
      await ctx.showAlert('Tienes cambios sin sincronizar. Vuelve a conectarte y espera a que se guarden antes de restaurar una versión, o perderías esos cambios.', 'Restaurar versión');
      return;
    }
    if (!ctx.sync.etag) {
      await ctx.showAlert('Recarga la página antes de restaurar: falta la versión actual de los datos.', 'Restaurar versión');
      return;
    }
    const ok = await ctx.showConfirm(
      `¿Restaurar la versión del ${fmtWhen(snap.created_at)}? El estado actual se guardará antes en el historial.`,
      { title: 'Restaurar versión', ok: 'Restaurar' });
    if (!ok) return;
    try {
      const res = await fetch(ctx.api('/api/data/snapshots/' + snap.id + '/restore'), {
        method: 'POST',
        headers: ctx.authHeaders({ 'If-Match': ctx.sync.etag }),
      });
      if (res.status === 401) { ctx.endSession(true); return; }
      const body = await res.json().catch(() => ({}));
      if (res.status === 409) {
        await ctx.showAlert('Los datos cambiaron desde que abriste el historial. Recarga la página e inténtalo de nuevo.', 'Restaurar versión');
        return;
      }
      if (!res.ok) {
        await ctx.showAlert(body.error || 'No se pudo restaurar la versión.', 'Restaurar versión');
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
        await ctx.showAlert('La versión se restauró, pero no se pudo recargar. Vuelve a cargar la página.', 'Restaurar versión');
        return;
      }
      ctx.renderAll();
      ctx.sync.setSync('ok');
      ctx.closeModal(modal);
      ctx.track('snapshot_restore');
      await ctx.showAlert('Versión restaurada. El estado anterior quedó guardado en el historial.', 'Restaurar versión');
    } catch {
      await ctx.showAlert('Sin conexión con el servidor: no se ha restaurado nada.', 'Restaurar versión');
    }
  }

  function bind() {
    document.getElementById('btnHistory').addEventListener('click', open);
    document.getElementById('btnCloseHistory').addEventListener('click', () => ctx.closeModal(modal));
    document.getElementById('historyList').addEventListener('click', ev => {
      const btn = ev.target.closest ? ev.target.closest('[data-restore]') : null;
      if (btn) restore(btn.dataset.restore);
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
