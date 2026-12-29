/* NeverRed — selector de idioma (2.15.0).
 *
 * El idioma se guarda en este navegador (para la pantalla de acceso) y en la
 * cuenta (para los demás dispositivos y para los correos). Al cambiarlo se
 * recarga la página, que es la forma segura de que ningún texto ya pintado se
 * quede en el idioma anterior; si hay cambios sin guardar no se recarga: se
 * traduce lo que se pueda en el sitio y nada se pierde.
 */
import { currentLang, isLang, LANG_KEY, LANGS, loadLang } from '../i18n/i18n.mjs';

export function createLanguage(ctx, { applyLanguage }) {
  const selects = () => [...document.querySelectorAll('[data-lang-select]')];

  function paint() {
    for (const sel of selects()) sel.value = currentLang();
  }

  function remember(code) {
    try { localStorage.setItem(LANG_KEY, code); } catch {}
  }

  /** Guarda el idioma en la cuenta. Un fallo no impide usarlo aquí. */
  async function saveToAccount(code) {
    if (!ctx.currentUser) return false;
    try {
      const res = await fetch(ctx.api('/api/me'), {
        method: 'PUT', headers: ctx.authHeaders(), body: JSON.stringify({ lang: code }),
      });
      if (!res.ok) return false;
      ctx.currentUser.lang = code;
      return true;
    } catch { return false; }
  }

  async function useLive(code) {
    await loadLang(code);
    applyLanguage();
    paint();
  }

  async function change(code) {
    if (!isLang(code) || code === currentLang()) return;
    remember(code);
    await saveToAccount(code);
    if (!ctx.sync.hasUnsaved()) {
      ctx.auth.keepSignupLink();
      location.reload();
      return;
    }
    await useLive(code);
    if (!ctx.currentUser) return;
    ctx.auth.paintAccount(ctx.currentUser);
    ctx.sync.repaint();
    ctx.nav.renderView('inicio'); // también pinta el cuadre de la barra, que se ve desde cualquier vista
    ctx.renderAll();
  }

  /** Al entrar, antes de pintar nada: manda el idioma de la cuenta; una cuenta sin idioma recibe el actual. */
  async function onEnter(user) {
    if (!user || ctx.sync.offline) return; // sin servidor no se sabe el de la cuenta (U-39)
    if (isLang(user.lang) && user.lang !== currentLang()) {
      remember(user.lang);
      await useLive(user.lang);
    } else if (!isLang(user.lang) && !ctx.isDemo) {
      saveToAccount(currentLang());
    }
  }

  function bind() {
    for (const sel of selects()) {
      for (const [code, name] of Object.entries(LANGS)) {
        const opt = document.createElement('option');
        opt.value = code;
        opt.lang = code;
        opt.textContent = name;
        sel.appendChild(opt);
      }
      sel.addEventListener('change', () => change(sel.value));
    }
    paint();
  }

  return { bind, change, onEnter, paint };
}
