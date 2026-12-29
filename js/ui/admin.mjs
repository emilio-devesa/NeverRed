/* NeverRed — administrar cuentas (N-21): las de esta instalación y lo que puede hacer con
 * ellas quien administra. El servidor lo comprueba todo en cada petición (routes_admin.py).
 * De la contabilidad de los demás solo llega cuánto ocupa. */
import { fmtWhen, snapshotSize } from '../data/history.mjs';
import { personName } from '../core/format.mjs';
import { t } from '../i18n/i18n.mjs';

export function createAdmin(ctx) {
  const el = id => document.getElementById(id);
  const modal = el('adminModal');
  const linkModal = el('adminLinkModal');
  let accounts = [];
  let next = null;  // desde qué cuenta sigue la lista; null si no hay más
  let bookMax = 0;  // lo que puede ocupar un libro; 0 si no hay límite
  let visit = 0;    // lo que llega tarde, con el panel ya cerrado, no se pinta
  let busy = false;

  const isMe = a => a.id === ctx.currentUser.id;
  const nameOf = a => (a.name ? personName(a.name) : a.email);

  function row(a) {
    const book = { size: snapshotSize(a.book_bytes), max: snapshotSize(bookMax) };
    const facts = [
      bookMax ? t('Libro: {size} de {max}', book) : t('Libro: {size}', book),
      t('Historial: {size}', { size: snapshotSize(a.history_bytes) }),
      a.second_factor ? t('Con verificación en dos pasos') : t('Sin verificación en dos pasos'),
    ];
    const role = a.first ? t('Administradora (primera cuenta)') : a.admin ? t('Administradora') : t('Normal');
    // Los botones se llaman igual en todas las filas: con la descripción se sabe de quién son.
    const button = (what, text) => `<button class="btn ghost small" type="button" data-admin="${what}" aria-describedby="adminWho${a.id}">${text}</button>`;
    return `<div class="acc-row" role="listitem" tabindex="-1" data-account="${a.id}">
      <div id="adminWho${a.id}"><strong>${ctx.esc(isMe(a) ? t('{name} (tú)', { name: nameOf(a) }) : nameOf(a))}</strong> <span class="badge">${role}</span>${a.name ? `<br />${ctx.esc(a.email)}` : ''}</div>
      <div class="muted small">${ctx.esc(facts.join(' · '))}</div>
      <div class="acc-end">
        ${a.first ? '' : button('role', a.admin ? t('Hacer normal') : t('Hacer administradora'))}
        ${button('reset', t('Restablecer contraseña'))}
        ${a.second_factor ? button('second-factor-off', t('Quitar la verificación')) : ''}
      </div>
    </div>`;
  }

  function render() {
    el('adminList').innerHTML = accounts.map(row).join('');
    el('btnAdminMore').hidden = !next;
  }

  /** El foco, al botón de esa cuenta o, si ya no está, a su fila. */
  function focusRow(a, what) {
    const box = el('adminList').querySelector(`[data-account="${a.id}"]`);
    if (box) (box.querySelector(`[data-admin="${what}"]`) || box).focus();
  }

  function say(error, status = '') {
    el('adminError').textContent = error;
    el('adminStatus').textContent = status;
  }

  function open() {
    accounts = [];
    next = null;
    render();
    ctx.openModal(modal);
    el('adminTitle').focus();
    load();
  }

  /** Nada de otras cuentas se queda en la página al cerrar. */
  function close() {
    visit++;
    accounts = [];
    next = null;
    render();
    say('');
    ctx.closeModal(modal);
  }

  /** Trae las 20 siguientes y las añade a la lista. */
  async function load() {
    const mine = ++visit;
    say('', t('Cargando…'));
    let res = null, data = {};
    try {
      res = await fetch(ctx.api('/api/admin/accounts' + (next ? '?after=' + next : '')), { headers: ctx.authHeaders() });
      data = await res.json();
    } catch {}
    if (mine !== visit) return;
    if (res && res.status === 401) { ctx.endSession(true); return; }
    if (data.code === 'admin') { await leave(); return; }
    if (!data.accounts) {
      say(t(data.error) || (res ? t('Error inesperado.') : t('Sin conexión con el servidor. Inténtalo de nuevo.')));
      return;
    }
    say('');
    const seen = accounts.length;
    accounts.push(...data.accounts);
    next = data.next;
    bookMax = data.book_max;
    render();
    if (seen && accounts[seen]) focusRow(accounts[seen]);
  }

  /** Esta cuenta ha dejado de administrar: se lo ha quitado otra persona, o ella misma. */
  async function leave() {
    delete ctx.currentUser.admin;
    ctx.auth.paintAccount(ctx.currentUser); // la opción sale del menú
    close();
    await ctx.showAlert(t('Tu cuenta ya no es administradora.'), t('Administrar cuentas'));
  }

  /** Lo que se explica antes de cada cambio y lo que se envía. */
  function plan(a, what) {
    const name = nameOf(a);
    if (what === 'reset') {
      return { title: t('Restablecer contraseña'), body: {},
        ask: t('Se creará un enlace para que {name} elija otra contraseña. Vale una sola vez, durante 1 hora. Hasta que lo use, sigue valiendo la de ahora.', { name }) };
    }
    if (what === 'second-factor-off') {
      return { title: t('Quitar la verificación'), body: {}, okClass: 'btn danger',
        ask: t('Para entrar en la cuenta de {name} bastará con la contraseña. Hazlo solo si te consta que lo ha pedido esa persona porque no tiene ni el móvil ni los códigos de recuperación.', { name }) };
    }
    if (!a.admin) {
      return { title: t('Hacer administradora'), body: { admin: true },
        ask: t('{name} podrá hacer lo mismo que tú aquí: ver las cuentas, elegir quién administra, restablecer contraseñas y quitar la verificación en dos pasos.', { name }) };
    }
    return { title: t('Hacer normal'), body: { admin: false },
      ask: isMe(a) ? t('Dejarás de poder administrar cuentas. Tu contabilidad no cambia.')
        : t('{name} dejará de poder administrar cuentas. Su contabilidad no cambia.', { name }) };
  }

  /** Pide la contraseña de quien administra y, si lo usa, su código. */
  async function act(a, what) {
    const { title, ask, body, okClass } = plan(a, what);
    let answer;
    try {
      answer = await ctx.twofactor.prove(ask, { title, ok: title, okClass, label: t('Tu contraseña') },
        proof => fetch(ctx.api(`/api/admin/accounts/${a.id}/${what}`), {
          method: 'POST', headers: ctx.authHeaders(), body: JSON.stringify({ ...proof, ...body }),
        }));
    } catch {
      await ctx.showAlert(t('Sin conexión con el servidor. Inténtalo de nuevo.'), title);
      return;
    }
    if (!answer) return;
    const { res, data } = answer;
    if (res.status === 401) { ctx.endSession(true); return; }
    if (data.code === 'admin') { await leave(); return; }
    if (res.status === 404) { // la han eliminado entretanto
      accounts = accounts.filter(b => b !== a);
      render();
      el('adminTitle').focus();
    }
    if (!res.ok) { await ctx.showAlert(t(data.error) || t('Error inesperado.'), title); return; }
    await done(a, what, data, title);
  }

  async function done(a, what, data, title) {
    const name = nameOf(a);
    if (data.link) { showLink(name, data); return; }
    let text = t('Enlace enviado a {email}.', { email: a.email });
    if (what === 'role') {
      a.admin = !a.admin;
      if (!a.admin && isMe(a)) { await leave(); return; }
      text = a.admin ? t('{name} ya puede administrar cuentas.', { name }) : t('{name} ya no puede administrar cuentas.', { name });
    } else if (what === 'second-factor-off') {
      a.second_factor = false;
      if (isMe(a)) delete ctx.currentUser.second_factor;
      text = t('{name} ya puede entrar solo con su contraseña.', { name });
    }
    render();
    focusRow(a, what);
    await ctx.showAlert(text, title);
  }

  /* ---------------- El enlace, si el servidor no envía correos ---------------- */
  function showLink(name, { link, expires_at: until }) {
    el('adminLinkHelp').textContent = t('Este servidor no puede enviar correos: haz llegar tú este enlace a {name}, y a nadie más. Quien lo abra podrá elegir la contraseña. Vale una sola vez y caduca el {when}.', { name, when: fmtWhen(until) });
    el('adminLink').value = link;
    el('adminLinkNote').textContent = '';
    ctx.openModal(linkModal);
    el('adminLink').focus();
    el('adminLink').select();
  }

  function closeLink() {
    el('adminLink').value = '';
    ctx.closeModal(linkModal);
  }

  function bind() {
    el('btnAdmin').addEventListener('click', open);
    el('btnCloseAdmin').addEventListener('click', close);
    el('btnAdminMore').addEventListener('click', load);
    el('adminList').addEventListener('click', async ev => {
      const button = ev.target.closest('[data-admin]');
      if (!button || busy) return;
      const a = accounts.find(b => String(b.id) === button.closest('[data-account]').dataset.account);
      busy = true;
      try { await act(a, button.dataset.admin); } finally { busy = false; }
    });
    el('btnCopyLink').hidden = !navigator.clipboard; // solo con HTTPS o en este equipo
    el('btnCopyLink').addEventListener('click', () => ctx.twofactor.copy(el('adminLink').value, 'adminLinkNote'));
    el('btnCloseLink').addEventListener('click', closeLink);
    ctx.dialogs.guardModal(modal, undefined, close);
    ctx.dialogs.guardModal(linkModal, undefined, closeLink);
  }

  return { bind, open, reset() { closeLink(); close(); } };
}
