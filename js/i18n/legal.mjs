/* NeverRed — idioma de las páginas legales (2.15.0): el elegido en la app
 * (o el del navegador). Las traducciones son una ayuda; vale el español. */
import { currentLang, detectLang, isLang, LANG_KEY, loadLang, t } from './i18n.mjs';
import { createDomTranslator, createThemeLabel } from './dom.mjs';

let code = null;
try { code = localStorage.getItem(LANG_KEY); } catch { code = null; }
if (!isLang(code)) code = detectLang(navigator.languages || [navigator.language]);
const dom = createDomTranslator(document, t);
const labelTheme = createThemeLabel(document, t);
const run = async () => {
  await loadLang(code);
  document.documentElement.lang = currentLang();
  dom.apply();
  labelTheme();
};
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run, { once: true });
else run();
