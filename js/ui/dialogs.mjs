/* NeverRed — modales, foco y diálogos propios (A-04.1).
 * Guarda el disparador y lo restaura al cerrar. El overlay de acceso usa la
 * misma trampa de Tab que los modales y se abre/cierra por aquí. */
import { setFieldError } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

/** Lo que cuelga de `root` sin contener nada de `keep`, cuanto más arriba en el árbol mejor. */
function outside(root, keep) {
  return [...root.children].flatMap(el => {
    if (keep.includes(el)) return [];
    return keep.some(k => el.contains(k)) ? outside(el, keep) : [el];
  });
}

export function createDialogs() {
  const authOverlay = document.getElementById('authOverlay');
  const modalReturnFocus = new WeakMap();
  const extraModals = new Map(); // modal → { isDirty, close }: si hay algo sin guardar y cómo se cierra
  let current = null;            // diálogo abierto: {modal, prepare, resolve}
  const waiting = [];            // los que han llegado mientras tanto
  let later = null;              // {modal, focus}: se abre cuando no quede ninguno
  let spotlight = null;          // lo único que se puede usar durante el recorrido (N-19)
  let dimmed = [];               // lo que ha quedado inerte por él

  function openModal(modal) {
    if (!modal) return;
    if (modal.hidden) {
      const active = document.activeElement;
      if (active && active !== document.body) modalReturnFocus.set(modal, active);
      modal.hidden = false;
    }
    syncInert();
  }

  /** Abre un diálogo que puede esperar cuando no haya ningún otro. Encima de lo que
   *  se está escribiendo, un Intro lo contestaría sin haberlo leído (U-40). */
  function openWhenFree(modal, focus) {
    later = { modal, focus };
    openLater();
  }
  function openLater() {
    if (!later || openDialogs().length) return;
    const { modal, focus } = later;
    later = null;
    openModal(modal);
    document.getElementById(focus).focus();
  }

  function closeModal(modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    syncInert();
    // Quien cierra puede abrir otro a continuación (un aviso, p. ej.): ese va antes.
    if (later) setTimeout(openLater, 0);
    let back = modalReturnFocus.get(modal);
    modalReturnFocus.delete(modal);
    // Quien abrió el diálogo puede estar dentro de un menú ya cerrado (Tu cuenta):
    // el foco vuelve al botón del menú.
    const menu = back && back.closest ? back.closest('details') : null;
    if (menu && !menu.open) back = menu.querySelector('summary') || back;
    // No devolver el foco a algo que ya no se ve (p. ej. el propio login): en
    // ese caso se enfoca el contenido principal, sin mover la página hasta él (U-56).
    const main = document.getElementById('main');
    if (back && back.isConnected && back.offsetParent !== null) {
      back.focus({ preventScroll: back === main });
      return;
    }
    const active = document.activeElement;
    if (!active || active === document.body || modal.contains(active)) {
      if (main) main.focus({ preventScroll: true });
    }
  }

  function setBackgroundInert(on) {
    for (const el of document.querySelectorAll('body > header, body > main, body > a.skip-link')) {
      if (on) el.setAttribute('inert', '');
      else el.removeAttribute('inert');
    }
  }

  // Con cualquier diálogo abierto (o el acceso), el fondo queda inerte: ni el
  // Tab ni VoiceOver llegan a lo que hay detrás (U-27, U-13).
  function openDialogs() {
    return [...document.querySelectorAll('.modal-backdrop, .auth-overlay')].filter(m => !m.hidden);
  }
  function syncInert() {
    for (const el of dimmed) el.removeAttribute('inert');
    dimmed = [];
    const open = openDialogs().length > 0;
    setBackgroundInert(open);
    if (open || !spotlight) return;
    dimmed = outside(document.body, [...spotlight, document.getElementById('updateNotice')]);
    for (const el of dimmed) el.setAttribute('inert', '');
  }

  /** Recorrido de primeros pasos (N-19): solo se puede usar lo que hay en `scopes`, en ese
   *  orden con el Tab, y el aviso de versión. Con `null`, todo. Un diálogo abierto manda. */
  function setSpotlight(scopes) {
    spotlight = scopes;
    syncInert();
  }

  /** Registra un modal para que Escape lo cierre (además de los diálogos). */
  function registerModal(...modals) {
    for (const m of modals) if (m && !extraModals.has(m)) guardModal(m);
  }
  /** Con `isDirty()` cierto, Escape pregunta antes de descartar (U-12). `close` es para los
   *  que tienen algo más que hacer al cerrarse. */
  function guardModal(modal, isDirty = () => false, close = closeModal) { extraModals.set(modal, { isDirty, close }); }

  const msgModal = document.getElementById('msgModal');
  const confirmModal = document.getElementById('confirmModal');
  const promptModal = document.getElementById('promptModal');

  // De uno en uno: un aviso de sincronización puede llegar con una pregunta
  // abierta, y quien preguntó tiene que recibir su respuesta (D-69).
  function ask(modal, prepare) {
    return new Promise(resolve => {
      const job = { modal, prepare, resolve };
      if (current) waiting.push(job); else start(job);
    });
  }

  function start(job) {
    current = job;
    const focus = job.prepare();
    openModal(job.modal);
    document.getElementById(focus).focus();
  }

  function closeDialog(modal, value) {
    if (!current || current.modal !== modal) return;
    const { resolve } = current;
    current = null;
    closeModal(modal);
    resolve(value);
    if (waiting.length) start(waiting.shift());
  }

  /** Fin de la sesión: no queda nada abierto detrás ni delante del acceso, y una
   *  pregunta sin contestar cuenta como «no» (U-29). */
  function closeAll() {
    const unanswered = current ? [current, ...waiting.splice(0)] : [];
    current = null;
    later = null;
    for (const m of document.querySelectorAll('.modal-backdrop')) {
      m.hidden = true;
      modalReturnFocus.delete(m);
    }
    syncInert();
    for (const { modal, resolve } of unanswered) resolve(modal === confirmModal ? false : (modal === promptModal ? null : undefined));
  }

  function showAlert(message, title = t('Aviso')) {
    return ask(msgModal, () => {
      document.getElementById('msgTitle').textContent = title;
      document.getElementById('msgText').textContent = message;
      return 'msgOk';
    });
  }

  /** Resuelve true, false o, si se pulsa la opción adicional `opts.alt`, 'alt'. */
  function showConfirm(message, opts = {}) {
    return ask(confirmModal, () => {
      document.getElementById('confirmTitle').textContent = opts.title || t('Confirmar');
      document.getElementById('confirmText').textContent = message;
      const ok = document.getElementById('confirmOk');
      ok.textContent = opts.ok || t('Confirmar');
      ok.className = opts.okClass || 'btn danger';   // rojo por defecto: acciones destructivas
      const alt = document.getElementById('confirmAlt');
      alt.hidden = !opts.alt;
      alt.textContent = opts.alt || '';
      return 'confirmCancel';
    });
  }

  /** Pide un dato y resuelve lo escrito, o null si se cancela. Con `opts.code` pide además un
   *  código de la verificación en dos pasos y resuelve `{ value, code }` (N-10). */
  function showPrompt(message, opts = {}) {
    return ask(promptModal, () => {
      document.getElementById('promptTitle').textContent = opts.title || t('Confirmar');
      document.getElementById('promptText').textContent = message;
      document.getElementById('promptLabel').textContent = opts.label || t('Contraseña actual');
      const input = document.getElementById('promptInput');
      input.value = opts.value || '';
      input.type = opts.type || 'password';
      input.autocomplete = opts.autocomplete || 'current-password';
      input.inputMode = opts.inputmode || '';
      document.getElementById('promptCodeRow').hidden = !opts.code;
      document.getElementById('promptCode').value = '';
      setFieldError(document.getElementById('promptError'), opts.error, document.getElementById(opts.code ? 'promptCode' : 'promptInput'));
      const ok = document.getElementById('promptOk');
      ok.textContent = opts.ok || t('Aceptar');
      ok.className = opts.okClass || 'btn primary';
      return opts.code && opts.value ? 'promptCode' : 'promptInput';
    });
  }

  document.getElementById('msgOk').addEventListener('click', () => closeDialog(msgModal));
  document.getElementById('confirmOk').addEventListener('click', () => closeDialog(confirmModal, true));
  document.getElementById('confirmAlt').addEventListener('click', () => closeDialog(confirmModal, 'alt'));
  document.getElementById('confirmCancel').addEventListener('click', () => closeDialog(confirmModal, false));
  document.getElementById('promptOk').addEventListener('click', () => {
    const value = document.getElementById('promptInput').value;
    closeDialog(promptModal, document.getElementById('promptCodeRow').hidden ? value
      : { value, code: document.getElementById('promptCode').value });
  });
  document.getElementById('promptCancel').addEventListener('click', () => closeDialog(promptModal, null));
  for (const id of ['promptInput', 'promptCode']) {
    document.getElementById(id).addEventListener('keydown', e => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const code = document.getElementById('promptCode');
      if (e.target !== code && !document.getElementById('promptCodeRow').hidden && !code.value) code.focus();
      else document.getElementById('promptOk').click();
    });
  }
  msgModal.addEventListener('click', e => { if (e.target === msgModal) closeDialog(msgModal); });
  confirmModal.addEventListener('click', e => { if (e.target === confirmModal) closeDialog(confirmModal, false); });
  promptModal.addEventListener('click', e => { if (e.target === promptModal) closeDialog(promptModal, null); });

  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    // Los diálogos propios primero: Esc en showConfirm() significa «no».
    if (!msgModal.hidden) { closeDialog(msgModal); return; }
    if (!confirmModal.hidden) { closeDialog(confirmModal, false); return; }
    if (!promptModal.hidden) { closeDialog(promptModal, null); return; }
    // Solo el de encima: el último visible en el DOM.
    const top = [...document.querySelectorAll('.modal-backdrop')]
      .filter(m => !m.hidden && extraModals.has(m)).pop();
    if (!top) return;
    const { isDirty, close } = extraModals.get(top);
    if (!isDirty()) { close(top); return; }
    showConfirm(t('Hay cambios sin guardar. Si cierras ahora, se pierden.'), {
      title: t('Descartar cambios'), ok: t('Descartar'),
    }).then(ok => { if (ok === true) close(top); });
  });

  // Trampa de foco: el Tab recorre solo el diálogo de encima (o lo que señala el
  // recorrido) y, si está a la vista, el aviso de actualización (U-27). Se mueve a mano
  // porque Safari, por defecto, salta botones y enlaces: nunca llegaba al último y el foco se iba.
  const TABBABLE = 'button, input, select, textarea, a[href], summary, [tabindex]';
  document.addEventListener('keydown', e => {
    if (e.key !== 'Tab' || e.ctrlKey || e.metaKey) return;
    // El último visible en el DOM es el que está encima (el acceso va primero).
    const open = openDialogs().pop();
    const own = open ? [open] : spotlight;
    if (!own) return;
    const notice = document.getElementById('updateNotice');
    const scopes = notice && !notice.hidden ? [...own, notice] : own;
    // Lo señalado puede ser el propio botón, y una pestaña sin elegir tiene tabindex=-1.
    const itself = el => !open && el.matches(TABBABLE);
    const f = scopes.flatMap(s => [...(itself(s) ? [s] : []), ...[...s.querySelectorAll(TABBABLE)].filter(el => el.tabIndex >= 0)])
      .filter(el => !el.disabled && el.offsetParent !== null);
    if (!f.length) return;
    e.preventDefault();
    const i = f.indexOf(document.activeElement);
    const step = e.shiftKey ? -1 : 1;
    const to = f[i < 0 ? (e.shiftKey ? f.length - 1 : 0) : (i + step + f.length) % f.length];
    to.focus();
    // El iPhone no desliza la página hasta la casilla enfocada por código: quedaría bajo la ficha.
    if (!open && to.matches('input, select')) to.scrollIntoView({ block: 'nearest', behavior: 'instant' });
  });

  return {
    authOverlay, msgModal, confirmModal, promptModal,
    openModal, openWhenFree, closeModal, closeAll, openDialogs, setBackgroundInert, setSpotlight, registerModal, guardModal,
    showAlert, showConfirm, showPrompt, closeDialog,
  };
}
