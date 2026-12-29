/* NeverRed — PWA: actualizaciones del service worker sin perder trabajo
 * (D-92) y almacenamiento persistente cuando la app está instalada (D-93). */
import { publishHeight } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

/** ¿Recargar ahora perdería algo? Un diálogo abierto (un asiento a medio
 *  escribir) o cambios sin confirmar por el servidor. */
export function isQuiet(hasUnsaved) {
  if (hasUnsaved()) return false;
  return !document.querySelector('.modal-backdrop:not([hidden])');
}

/** Cuando una versión nueva toma el control, recarga solo si no se pierde
 *  nada; si no, avisa y deja que la persona elija el momento. */
export function createUpdateNotice({ hasUnsaved, reload = () => location.reload() }) {
  let done = false;
  const notice = document.getElementById('updateNotice');
  function apply() {
    if (done) return;
    done = true;
    reload();
  }
  document.getElementById('btnUpdateReload').addEventListener('click', apply);
  publishHeight(notice, '--notice-height'); // va por encima de todo: la página y los diálogos le hacen sitio
  return {
    onControllerChange() {
      if (done) return;
      if (isQuiet(hasUnsaved)) apply();
      else notice.hidden = false;
    },
  };
}

/** Instalada, pide al navegador que no borre la copia local (Safari la
 *  desaloja tras días sin uso). En una pestaña normal no se pide: los
 *  navegadores lo deniegan o lo preguntan sin contexto. */
export async function requestPersistence(nav = navigator, win = window) {
  const standalone = nav.standalone === true ||
    (typeof win.matchMedia === 'function' && win.matchMedia('(display-mode: standalone)').matches);
  if (!standalone || !nav.storage || typeof nav.storage.persist !== 'function') return false;
  try {
    if (await nav.storage.persisted()) return true;
    return await nav.storage.persist();
  } catch {
    return false;
  }
}
