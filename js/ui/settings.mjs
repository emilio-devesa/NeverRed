/* NeverRed — sesiones activas y cambio de contraseña. */
import { setFieldError } from '../core/util.mjs';

export function createSettings(ctx) {
  const sessionsModal = document.getElementById('sessionsModal');
  const passwordModal = document.getElementById('passwordModal');

  async function loadSessions() {
    const box = document.getElementById('sessionsList');
    const err = document.getElementById('sessionsError');
    err.textContent = '';
    box.innerHTML = '<p class="muted small">Cargando…</p>';
    try {
      const res = await fetch(ctx.api('/api/sessions'), { headers: ctx.authHeaders() });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error();
      box.innerHTML = (data.sessions || []).map(s => {
        const until = ctx.format.fmtDate(new Date(s.expires_at * 1000));
        return `<div class="acc-row"><span class="code">…${ctx.esc(s.id.slice(-4))}</span>
          <span>${s.current ? 'Este dispositivo ✓' : 'Otro dispositivo'}</span>
          <span class="bal muted small">hasta ${until}</span></div>`;
      }).join('') || '<p class="muted">Sin sesiones.</p>';
    } catch {
      box.innerHTML = '';
      err.textContent = 'No se pudieron cargar las sesiones.';
    }
  }

  function bind() {
    document.getElementById('btnSessions').addEventListener('click', () => {
      ctx.openModal(sessionsModal); loadSessions();
      document.getElementById('btnCloseSessions').focus();
    });
    document.getElementById('btnCloseSessions').addEventListener('click', () => ctx.closeModal(sessionsModal));
    document.getElementById('btnRotateSessions').addEventListener('click', async () => {
      const err = document.getElementById('sessionsError');
      err.textContent = '';
      try {
        const res = await fetch(ctx.api('/api/sessions/rotate'), { method: 'POST', headers: ctx.authHeaders() });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          err.textContent = data.error || 'No se pudieron cerrar las demás sesiones: siguen abiertas.';
          return;
        }
        loadSessions();
      } catch { err.textContent = 'Sin conexión con el servidor: las demás sesiones siguen abiertas.'; }
    });

    document.getElementById('btnPassword').addEventListener('click', () => {
      document.getElementById('pwCurrent').value = '';
      document.getElementById('pwNew').value = '';
      setFieldError(document.getElementById('pwError'), '');
      ctx.openModal(passwordModal);
      document.getElementById('pwCurrent').focus();
    });
    document.getElementById('btnCancelPw').addEventListener('click', () => ctx.closeModal(passwordModal));
    document.getElementById('btnSavePw').addEventListener('click', async () => {
      const err = document.getElementById('pwError');
      setFieldError(err, '');
      try {
        const res = await fetch(ctx.api('/api/password'), {
          method: 'POST',
          headers: ctx.authHeaders(),
          body: JSON.stringify({
            current: document.getElementById('pwCurrent').value,
            new: document.getElementById('pwNew').value,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) { setFieldError(err, data.error || 'No se pudo cambiar la contraseña.'); return; }
        ctx.closeModal(passwordModal);
        await ctx.showAlert('Contraseña cambiada. Las demás sesiones se han cerrado.', 'Contraseña');
      } catch { setFieldError(err, 'Sin conexión con el servidor.'); }
    });

    ctx.dialogs.registerModal(sessionsModal, passwordModal);
  }

  return { bind, loadSessions };
}
