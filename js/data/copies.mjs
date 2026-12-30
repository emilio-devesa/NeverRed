/* NeverRed — copias automáticas de la app de escritorio (N-23): cómo están, si se hacen y en qué
 * carpeta. Las hace el servidor (backend/backup.py); el ajuste es solo de quien administra. */
import { fmtWhen } from './history.mjs';
import { createOnce, setFieldError } from '../core/util.mjs';
import { t } from '../i18n/i18n.mjs';

export function createCopies(ctx) {
  const el = id => document.getElementById(id);
  const modal = el('copiesModal');
  const once = createOnce();
  let saved = null; // lo que dice el servidor

  /** Cómo están; null si no se ha podido saber. */
  async function ask() {
    try {
      const res = await fetch(ctx.api('/api/backups'), { headers: ctx.authHeaders() });
      return res.ok ? await res.json() : null;
    } catch { return null; }
  }

  function paint() {
    const { enabled, path, last, problem } = saved;
    el('copiesOn').checked = enabled;
    el('copiesFolder').value = saved.folder;
    el('copiesFolder').disabled = !enabled;
    el('copiesStatus').textContent = [
      problem === 'missing' && t('No se encuentra la carpeta de las copias, así que no se están haciendo. Si está en otro disco, conéctalo; si no, elige otra.'),
      problem === 'failed' && t('La última copia no se ha podido hacer. Comprueba que hay sitio y que se puede escribir en la carpeta.'),
      !enabled && t('Están apagadas.'),
      // Con el disco desconectado o apagadas no se dice que no hay: puede haberlas.
      last ? t('Última copia: {when}, en {path}', { when: fmtWhen(last), path }) : enabled && problem !== 'missing' && t('Aún no hay ninguna copia.'),
    ].filter(Boolean).join(' ');
  }

  async function open() {
    saved = await ask();
    if (!saved) { await ctx.showAlert(t('No se ha podido saber cómo están las copias. Inténtalo de nuevo.'), t('Copias automáticas')); return; }
    setFieldError(el('copiesError'), '');
    paint();
    ctx.openModal(modal);
    el('copiesTitle').focus();
  }

  async function save() {
    const enabled = el('copiesOn').checked, folder = el('copiesFolder').value.trim();
    const title = t('Copias automáticas'), before = saved;
    setFieldError(el('copiesError'), '');
    let answer;
    try {
      answer = await ctx.twofactor.prove(enabled ? t('Se hará una copia ahora mismo para comprobar que todo va bien. Escribe tu contraseña para guardar el ajuste.')
        : t('Dejarán de hacerse copias: si se estropean los datos, solo tendrás lo que hayas exportado tú. Escribe tu contraseña para confirmarlo.'),
      { title, ok: enabled ? t('Guardar') : t('Apagar las copias'), okClass: enabled ? 'btn primary' : 'btn danger' },
      proof => fetch(ctx.api('/api/backups'), {
        method: 'PUT', headers: ctx.authHeaders(), body: JSON.stringify({ ...proof, enabled, folder }),
      }));
    } catch { setFieldError(el('copiesError'), t('Sin conexión con el servidor. Inténtalo de nuevo.')); return; }
    if (!answer) return;
    const { res, data } = answer;
    if (res.status === 401) { ctx.endSession(true); return; }
    if (!res.ok) {
      const wrong = data.code === 'folder' ? el('copiesFolder') : null;
      setFieldError(el('copiesError'), t(data.error) || t('Error inesperado.'), wrong);
      if (wrong) wrong.focus();
      return;
    }
    saved = data;
    paint();
    warn(saved);
    if (before.last && before.path !== saved.path) {
      await ctx.showAlert(t('Las copias que ya había siguen en {path}. Si no las quieres, bórralas tú.', { path: before.path }), title);
    }
  }

  /** En Inicio, si las copias no se están haciendo: nadie abre este diálogo para mirarlo. */
  function warn(status) { el('copiesCard').hidden = !(status && status.problem); }

  /** Al entrar. La copia del día se hace al arrancar: se mira cuando ya ha dado tiempo. */
  function watch() {
    warn(null);
    const user = ctx.currentUser;
    if (!ctx.server.copies || !user || !user.admin) return;
    setTimeout(async () => {
      const status = ctx.currentUser === user ? await ask() : null;
      if (ctx.currentUser === user) warn(status);
    }, 5000);
  }

  function bind() {
    for (const id of ['btnCopies', 'btnCopiesFix']) el(id).addEventListener('click', () => once(el(id), open));
    el('btnCloseCopies').addEventListener('click', () => ctx.closeModal(modal));
    el('copiesOn').addEventListener('change', () => { el('copiesFolder').disabled = !el('copiesOn').checked; });
    el('copiesForm').addEventListener('submit', ev => {
      ev.preventDefault();
      return once(el('btnSaveCopies'), save, ev.target);
    });
    ctx.dialogs.registerModal(modal);
  }

  return {
    bind, watch,
    /** Al salir no queda en la página ni la ruta, que lleva el nombre de la carpeta personal. */
    reset() {
      saved = null;
      el('copiesFolder').value = el('copiesStatus').textContent = '';
      warn(null);
    },
  };
}
