/* NeverRed — sesiones activas, cambio de contraseña y de nombre. */
import { setFieldError } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

export function createSettings(ctx) {
  const sessionsModal = document.getElementById('sessionsModal');
  const passwordModal = document.getElementById('passwordModal');

  async function loadSessions() {
    const box = document.getElementById('sessionsList');
    const err = document.getElementById('sessionsError');
    err.textContent = '';
    box.innerHTML = `<p class="muted small">${t('Cargando…')}</p>`;
    try {
      const res = await fetch(ctx.api('/api/sessions'), { headers: ctx.authHeaders() });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error();
      box.innerHTML = (data.sessions || []).map(s => {
        const until = ctx.format.fmtDate(new Date(s.expires_at * 1000));
        return `<div class="acc-row"><span class="code">…${ctx.esc(s.id.slice(-4))}</span>
          <span>${s.current ? t('Este dispositivo ✓') : t('Otro dispositivo')}</span>
          <span class="bal muted small">${ctx.esc(t('hasta {date}', { date: until }))}</span></div>`;
      }).join('') || `<p class="muted">${t('Sin sesiones.')}</p>`;
    } catch {
      box.innerHTML = '';
      err.textContent = t('No se pudieron cargar las sesiones.');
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
          err.textContent = t(data.error) || t('No se pudieron cerrar las demás sesiones: siguen abiertas.');
          return;
        }
        loadSessions();
      } catch { err.textContent = t('Sin conexión con el servidor: las demás sesiones siguen abiertas.'); }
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
        if (!res.ok) { setFieldError(err, t(data.error) || t('No se pudo cambiar la contraseña.')); return; }
        ctx.closeModal(passwordModal);
        await ctx.showAlert(t('Contraseña cambiada. Las demás sesiones se han cerrado.'), t('Contraseña'));
      } catch { setFieldError(err, t('Sin conexión con el servidor.')); }
    });

    document.getElementById('btnRename').addEventListener('click', async () => {
      const name = await ctx.showPrompt(t('¿Cómo quieres que te llame NeverRed?'), {
        title: t('Cambiar nombre'), label: t('Nombre'), value: ctx.currentUser.name,
        type: 'text', autocomplete: 'name', ok: t('Guardar'),
      });
      if (name === null) return;
      if (await rename(name.trim())) await ctx.showAlert(t('Nombre cambiado.'), t('Nombre'));
    });

    document.getElementById('updatesToggle').addEventListener('change', saveUpdates);

    ctx.dialogs.registerModal(sessionsModal, passwordModal);
  }

  /** ¿Pregunta la app de escritorio a GitHub si hay una versión nueva al abrirse? (U-50). */
  async function saveUpdates(ev) {
    const box = ev.target;
    const enabled = box.checked;
    if (!enabled && !await ctx.showConfirm(t('NeverRed dejará de preguntar a GitHub, cada vez que lo abras, si hay una versión nueva. No te avisará de las correcciones de seguridad: tendrás que mirar tú en github.com/emilio-devesa/NeverRed/releases.'),
      { title: t('No buscar actualizaciones'), ok: t('No buscar') })) {
      box.checked = true;
      return;
    }
    try {
      const res = await fetch(ctx.api('/api/updates'), {
        method: 'PUT', headers: ctx.authHeaders(), body: JSON.stringify({ enabled }),
      });
      if (res.status === 401) { ctx.endSession(true); return; }
      if (!res.ok) throw new Error();
    } catch {
      box.checked = !enabled;
      await ctx.showAlert(t('No se ha podido guardar el ajuste.'), t('Actualizaciones'));
    }
  }

  /** Guarda el nombre en la cuenta (N-9). true si el servidor lo confirma. */
  async function rename(name) {
    try {
      const res = await fetch(ctx.api('/api/me'), {
        method: 'PUT', headers: ctx.authHeaders(), body: JSON.stringify({ name }),
      });
      if (res.status === 401) { ctx.endSession(true); return false; }
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.user) {
        await ctx.showAlert(t(data.error) || t('No se pudo cambiar el nombre.'), t('Nombre'));
        return false;
      }
      ctx.currentUser.name = data.user.name;
      ctx.state.user.name = data.user.name;
      ctx.auth.rememberKnown(data.user);
      ctx.auth.paintAccount(ctx.currentUser);
      ctx.renderAll();
      return true;
    } catch {
      await ctx.showAlert(t('Sin conexión con el servidor: el nombre no ha cambiado.'), t('Nombre'));
      return false;
    }
  }

  return { bind, loadSessions, rename };
}
