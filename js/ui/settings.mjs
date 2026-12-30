/* NeverRed — ajustes de la cuenta: sesiones activas, nombre, correo y contraseña. */
import { currencyOptions, personName } from '../core/format.mjs';
import { createOnce, hidePasswords, setFieldError } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

export function createSettings(ctx) {
  const sessionsModal = document.getElementById('sessionsModal');
  const passwordModal = document.getElementById('passwordModal');
  const once = createOnce();
  const onceEmail = createOnce();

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
        // «Firefox · Windows» (U-48). Las sesiones anteriores a la 2.18.0 no lo dicen.
        const device = s.device || t('Dispositivo sin identificar');
        return `<div class="acc-row"><span class="code">…${ctx.esc(s.id.slice(-4))}</span>
          <span>${ctx.esc(device)}<br /><small class="muted">${s.current ? t('Este dispositivo ✓') : ctx.esc(t('Abierta el {date}', { date: ctx.format.fmtDate(new Date(s.created_at * 1000)) }))}</small></span>
          <span class="bal muted small">${ctx.esc(t('hasta {date}', { date: until }))}</span></div>`;
      }).join('') || `<p class="muted">${t('Sin sesiones.')}</p>`;
    } catch {
      box.innerHTML = '';
      err.textContent = t('No se pudieron cargar las sesiones.');
    }
  }

  async function changePassword() {
    const err = document.getElementById('pwError');
    setFieldError(err, '');
    try {
      const res = await fetch(ctx.api('/api/password'), {
        method: 'POST',
        headers: ctx.authHeaders(),
        body: JSON.stringify({
          current: document.getElementById('pwCurrent').value,
          new: document.getElementById('pwNew').value,
          ...(ctx.currentUser.second_factor && { code: document.getElementById('pwCode').value }),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const code = data.code === 'second_factor' ? document.getElementById('pwCode') : null;
        setFieldError(err, t(data.error) || t('No se pudo cambiar la contraseña.'), code);
        if (code) {
          ctx.currentUser.second_factor = true; // sin conexión no se sabía (N-10)
          document.getElementById('pwCodeRow').hidden = false;
          code.select();
        }
        return;
      }
      ctx.closeModal(passwordModal);
      await ctx.showAlert(t('Contraseña cambiada. Las demás sesiones se han cerrado.'), t('Contraseña'));
    } catch { setFieldError(err, t('Sin conexión con el servidor.')); }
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
      hidePasswords();
      document.getElementById('pwUser').value = ctx.currentUser.email;
      document.getElementById('pwCurrent').value = '';
      document.getElementById('pwNew').value = '';
      document.getElementById('pwCode').value = '';
      document.getElementById('pwCodeRow').hidden = !ctx.currentUser.second_factor;
      setFieldError(document.getElementById('pwError'), '');
      ctx.openModal(passwordModal);
      document.getElementById('pwCurrent').focus();
    });
    document.getElementById('btnCancelPw').addEventListener('click', () => ctx.closeModal(passwordModal));
    document.getElementById('passwordForm').addEventListener('submit', ev => {
      ev.preventDefault();
      return once(document.getElementById('btnSavePw'), changePassword, ev.target);
    });

    document.getElementById('btnRename').addEventListener('click', async () => {
      const name = await ctx.showPrompt(t('¿Cómo quieres que te llame NeverRed?'), {
        title: t('Cambiar nombre'), label: t('Tu nombre'), value: personName(ctx.currentUser.name),
        type: 'text', autocomplete: 'name', ok: t('Guardar'),
      });
      if (name === null) return;
      if (await rename(name.trim())) await ctx.showAlert(t('Nombre cambiado.'), t('Tu nombre'));
    });
    document.getElementById('btnEmail').addEventListener('click', () => onceEmail(document.getElementById('btnEmail'), changeEmail));

    // Las opciones se escriben al abrir el menú: son muchas y casi nunca hacen falta.
    const currency = document.getElementById('currencySelect');
    document.getElementById('accountMenu').addEventListener('toggle', paintCurrency);
    currency.addEventListener('change', async () => {
      const code = currency.value;
      const sure = await ctx.showConfirm(t('Los importes se quedan como están: no se convierten. Solo cambia la moneda con la que se muestran, en todos los meses.'),
        { title: t('Cambiar la moneda a {code}', { code }), ok: t('Cambiar moneda'), okClass: 'btn primary' });
      if (sure && ctx.currentUser) {
        ctx.state.user.currency = code;
        ctx.save(); ctx.renderAll();
      }
      paintCurrency();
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

  /** Cambia el correo de la cuenta (N-12). Si el servidor puede enviarlos, no cambia nada
   *  hasta que se escribe el código que llega a la dirección nueva. */
  async function changeEmail() {
    const title = t('Cambiar correo');
    const send = (path, body) => fetch(ctx.api(path), { method: 'POST', headers: ctx.authHeaders(), body: JSON.stringify(body) });
    try {
      for (let email = '', error = ''; ;) {
        const typed = await ctx.showPrompt(t('Es con el que entras y al que te llegan los avisos. Ahora es {email}.', { email: ctx.currentUser.email }),
          { title, label: t('Correo nuevo'), type: 'email', autocomplete: 'email', value: email, error, ok: t('Continuar') });
        if (typed === null) return;
        email = typed.trim();
        error = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) ? '' : t('Correo electrónico no válido.');
        if (error) continue; // antes de pedir la contraseña para nada
        const answer = await ctx.twofactor.prove(t('Escribe tu contraseña para cambiar tu correo a {email}.', { email }),
          { title, ok: t('Cambiar correo') }, proof => send('/api/email', { ...proof, email }));
        if (!answer) return;
        let { res, data } = answer;
        if (res.status === 400 || res.status === 409) { error = t(data.error); continue; }
        for (let wrong = ''; res.status === 202 || data.code === 'mail_code'; wrong = t(data.error)) {
          const code = await ctx.showPrompt(t('Hemos enviado un código a {email}. Escríbelo aquí: caduca en 1 hora. Si no llega, mira en spam y comprueba que la dirección está bien escrita y que no es la de otra cuenta.', { email }),
            { title, label: t('Código de 6 cifras'), type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', error: wrong, ok: t('Confirmar') });
          if (code === null) return;
          res = await send('/api/email/confirm', { ticket: answer.data.ticket, code });
          data = await res.json().catch(() => ({}));
        }
        if (res.status === 401) { ctx.endSession(true); return; }
        if (!data.user) { await ctx.showAlert(t(data.error) || t('Error inesperado.'), title); return; }
        ctx.currentUser.email = data.user.email;
        ctx.auth.rememberKnown(data.user);
        ctx.store.rememberSession();
        ctx.auth.paintAccount(ctx.currentUser);
        await ctx.showAlert(t('Correo cambiado. A partir de ahora, entra con {email}.', { email: data.user.email }), title);
        return;
      }
    } catch { await ctx.showAlert(t('Sin conexión con el servidor. Inténtalo de nuevo.'), title); }
  }

  /** Selector de moneda del menú, con la del libro elegida (U-42). */
  function paintCurrency() {
    document.getElementById('currencySelect').innerHTML = currencyOptions(ctx.state.user.currency || 'EUR');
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
        await ctx.showAlert(t(data.error) || t('No se pudo cambiar el nombre.'), t('Tu nombre'));
        return false;
      }
      ctx.currentUser.name = data.user.name;
      ctx.state.user.name = data.user.name;
      ctx.auth.rememberKnown(data.user);
      ctx.auth.paintAccount(ctx.currentUser);
      ctx.renderAll();
      return true;
    } catch {
      await ctx.showAlert(t('Sin conexión con el servidor: el nombre no ha cambiado.'), t('Tu nombre'));
      return false;
    }
  }

  return { bind, loadSessions, rename };
}
