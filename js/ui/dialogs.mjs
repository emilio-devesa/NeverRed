/* NeverRed — modales, foco y diálogos propios (A-04.1).
 * Guarda el disparador y lo restaura al cerrar. El overlay de acceso usa la
 * misma trampa de Tab que los modales y se abre/cierra por aquí. */
import { setFieldError } from '../core/util.mjs';

export function createDialogs() {
  const authOverlay = document.getElementById('authOverlay');
  const modalReturnFocus = new WeakMap();
  const extraModals = new Set();
  let dialogResolve = null;

  function openModal(modal) {
    if (!modal) return;
    if (modal.hidden) {
      const active = document.activeElement;
      if (active && active !== document.body) modalReturnFocus.set(modal, active);
      modal.hidden = false;
    }
    if (modal === authOverlay) setBackgroundInert(true);
  }

  function closeModal(modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    if (modal === authOverlay) setBackgroundInert(false);
    const back = modalReturnFocus.get(modal);
    modalReturnFocus.delete(modal);
    // No devolver el foco a algo que ya no se ve (p. ej. el propio login): en
    // ese caso se enfoca el contenido principal.
    if (back && back.isConnected && back.offsetParent !== null) {
      back.focus();
      return;
    }
    const active = document.activeElement;
    if (!active || active === document.body || modal.contains(active)) {
      const main = document.getElementById('main');
      if (main) main.focus();
    }
  }

  function setBackgroundInert(on) {
    for (const el of document.querySelectorAll('body > header, body > main, body > a.skip-link')) {
      if (on) el.setAttribute('inert', '');
      else el.removeAttribute('inert');
    }
  }

  /** Registra un modal para que Escape lo cierre (además de los diálogos). */
  function registerModal(...modals) {
    for (const m of modals) if (m) extraModals.add(m);
  }

  const msgModal = document.getElementById('msgModal');
  const confirmModal = document.getElementById('confirmModal');
  const promptModal = document.getElementById('promptModal');

  function closeDialog(modal, value) {
    if (modal.hidden) return;
    closeModal(modal);
    if (dialogResolve) { const r = dialogResolve; dialogResolve = null; r(value); }
  }

  function showAlert(message, title = 'Aviso') {
    return new Promise(resolve => {
      document.getElementById('msgTitle').textContent = title;
      document.getElementById('msgText').textContent = message;
      dialogResolve = resolve;
      openModal(msgModal);
      document.getElementById('msgOk').focus();
    });
  }

  /** Resuelve true, false o, si se pulsa la opción adicional `opts.alt`, 'alt'. */
  function showConfirm(message, opts = {}) {
    return new Promise(resolve => {
      document.getElementById('confirmTitle').textContent = opts.title || 'Confirmar';
      document.getElementById('confirmText').textContent = message;
      const ok = document.getElementById('confirmOk');
      ok.textContent = opts.ok || 'Confirmar';
      ok.className = opts.okClass || 'btn danger';   // rojo por defecto: acciones destructivas
      const alt = document.getElementById('confirmAlt');
      alt.hidden = !opts.alt;
      alt.textContent = opts.alt || '';
      dialogResolve = resolve;
      openModal(confirmModal);
      document.getElementById('confirmCancel').focus();
    });
  }

  function showPrompt(message, opts = {}) {
    return new Promise(resolve => {
      document.getElementById('promptTitle').textContent = opts.title || 'Confirmar';
      document.getElementById('promptText').textContent = message;
      const input = document.getElementById('promptInput');
      input.value = '';
      input.type = opts.type || 'password';
      input.autocomplete = opts.autocomplete || 'current-password';
      setFieldError(document.getElementById('promptError'), '');
      const ok = document.getElementById('promptOk');
      ok.textContent = opts.ok || 'Aceptar';
      ok.className = opts.okClass || 'btn primary';
      dialogResolve = resolve;
      openModal(promptModal);
      input.focus();
    });
  }

  document.getElementById('msgOk').addEventListener('click', () => closeDialog(msgModal));
  document.getElementById('confirmOk').addEventListener('click', () => closeDialog(confirmModal, true));
  document.getElementById('confirmAlt').addEventListener('click', () => closeDialog(confirmModal, 'alt'));
  document.getElementById('confirmCancel').addEventListener('click', () => closeDialog(confirmModal, false));
  document.getElementById('promptOk').addEventListener('click', () => {
    closeDialog(promptModal, document.getElementById('promptInput').value);
  });
  document.getElementById('promptCancel').addEventListener('click', () => closeDialog(promptModal, null));
  document.getElementById('promptInput').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); document.getElementById('promptOk').click(); }
  });
  msgModal.addEventListener('click', e => { if (e.target === msgModal) closeDialog(msgModal); });
  confirmModal.addEventListener('click', e => { if (e.target === confirmModal) closeDialog(confirmModal, false); });
  promptModal.addEventListener('click', e => { if (e.target === promptModal) closeDialog(promptModal, null); });

  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    // Los diálogos propios primero: Esc en showConfirm() significa «no».
    if (!msgModal.hidden) { closeDialog(msgModal); return; }
    if (!confirmModal.hidden) { closeDialog(confirmModal, false); return; }
    if (!promptModal.hidden) { closeDialog(promptModal, null); return; }
    for (const m of extraModals) closeModal(m);
  });

  // Trampa de foco: el Tab no sale del modal abierto (accesibilidad)
  document.addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    // El último visible en el DOM es el que está encima (el acceso va primero).
    const open = [...document.querySelectorAll('.modal-backdrop, .auth-overlay')]
      .filter(m => !m.hidden).pop();
    if (!open) return;
    const f = [...open.querySelectorAll('button, input, select, a[href]')]
      .filter(el => !el.disabled && el.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
    else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
  });

  return {
    authOverlay, msgModal, confirmModal, promptModal,
    openModal, closeModal, setBackgroundInert, registerModal,
    showAlert, showConfirm, showPrompt, closeDialog,
  };
}
