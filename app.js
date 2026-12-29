/* NeverRed — composición de la aplicación (A-04.1).
 *
 * Este archivo es el único punto que conoce a la vez el estado, la API y las
 * vistas: construye el contexto compartido (`ctx`), cablea los módulos y
 * arranca la aplicación. Las vistas y utilidades no importan `app.js`; reciben
 * el contexto de forma explícita.
 */
import { NR } from './js/core/nr.mjs';
import { BASE_ACCOUNTS, isDemoUser } from './js/core/constants.mjs';
import { uid, todayISO, esc } from './js/core/util.mjs';
import { createFormat, fmtNum, localeText, round2 } from './js/core/format.mjs';
import { currentLang, currentLocale, detectLang, isLang, LANG_KEY, loadLang, t, tn } from './js/i18n/i18n.mjs';
import { createDomTranslator, createThemeLabel } from './js/i18n/dom.mjs';
import { createLanguage } from './js/ui/language.mjs';
import { createDialogs } from './js/ui/dialogs.mjs';
import { createStore } from './js/core/store.mjs';
import { createApi } from './js/core/api.mjs';
import { createTelemetry } from './js/core/telemetry.mjs';
import { createSync } from './js/core/sync.mjs';
import { createNav } from './js/ui/nav.mjs';
import { createUpdateNotice, requestPersistence } from './js/ui/pwa.mjs';
import { createDashboardView } from './js/views/dashboard.mjs';
import { createJournalView } from './js/views/journal.mjs';
import { createLedgerView } from './js/views/ledger.mjs';
import { createAccountsView } from './js/views/accounts.mjs';
import { createReportsView } from './js/views/reports.mjs';
import { createToolsView } from './js/views/tools.mjs';
import { createCsvImport } from './js/data/csv.mjs';
import { createBackup } from './js/data/backup.mjs';
import { createHistory } from './js/data/history.mjs';
import { createWelcome } from './js/data/welcome.mjs';
import { createSettings } from './js/ui/settings.mjs';
import { createTwoFactor } from './js/ui/twofactor.mjs';
import { createTour } from './js/ui/tour.mjs';
import { createAuth } from './js/auth.mjs';

// Identificador de esta carcasa (assets del frontal), independiente de la
// versión de release. Debe coincidir con SHELL (backend/config.py), con
// styles.css?v= (index.html) y con CACHE (sw.js); /api/health lo publica para
// detectar carcasas mezcladas. Súbelo al cambiar cualquier asset de la carcasa.
const NEVERRED_BUILD = '2026-12-26.1';

// Idioma (2.15.0): antes de pintar nada. El HTML estático se traduce una vez
// aquí; las vistas traducen lo suyo con `t()` al pintarse. Primero, lo elegido
// en este navegador; si no, el idioma del navegador. Al entrar manda el de la cuenta.
const domText = createDomTranslator(document, t);
const labelTheme = createThemeLabel(document, t);
function applyLanguage() {
  const lang = currentLang();
  document.documentElement.lang = lang;
  // El nombre y la descripción que enseña el navegador al instalar la aplicación.
  document.querySelector('link[rel="manifest"]').href = 'manifest.webmanifest' + (lang === 'es' ? '' : '?lang=' + lang);
  NR.setLocaleText(lang === 'es' ? null : localeText(currentLocale(), t('Desde {d}'), t('Hasta {d}')));
  domText.apply();
  labelTheme();
}
let startLang = null;
try { startLang = localStorage.getItem(LANG_KEY); } catch { startLang = null; }
if (!isLang(startLang)) startLang = detectLang(navigator.languages || [navigator.language]);
await loadLang(startLang);
applyLanguage();

const store = createStore({ baseAccounts: () => BASE_ACCOUNTS.map(a => ({ ...a, name: t(a.name) })), newId: uid });
const api = createApi(() => store.currentUser);
const format = createFormat(() => (store.state.user && store.state.user.currency) || 'EUR');
const dialogs = createDialogs();

/** Contexto explícito: lo que cada módulo necesita, sin variables globales. */
const ctx = {
  build: NEVERRED_BUILD,
  store,
  api: api.api,
  authHeaders: api.authHeaders,
  format,
  dialogs,
  get state() { return store.state; },
  set state(v) { store.state = v; },
  get currentUser() { return store.currentUser; },
  set currentUser(v) { store.currentUser = v; },
  fmt: n => format.fmt(n),
  t,
  tn,
  get lang() { return currentLang(); },
  fmtNum,
  esc,
  round2,
  todayISO,
  uid,
  accById: id => store.state.accounts.find(a => a.id === id),
  entryTotal: e => NR.entryTotal(e),
  totalsByAccount: () => NR.totalsByAccount(store.state.accounts, store.state.entries),
  balanceOf: (acc, totals) => NR.balanceOf(acc, totals),
  typeTotals: () => NR.typeTotals(store.state.accounts, store.state.entries),
  isBooksBalanced: () => NR.isBooksBalanced(store.state.accounts, store.state.entries),
  openModal: m => dialogs.openModal(m),
  closeModal: m => dialogs.closeModal(m),
  showAlert: (m, title) => dialogs.showAlert(m, title),
  showConfirm: (m, o) => dialogs.showConfirm(m, o),
  showPrompt: (m, o) => dialogs.showPrompt(m, o),
  save: () => sync.save(),
  track: (e, p) => telemetry.track(e, p),
  trackOnce: e => telemetry.trackOnce(e),
  /** La cuenta de demostración: sus hitos no cuentan y sus asientos se marcan. */
  get isDemo() { return isDemoUser(store.currentUser); },
  renderAll: () => nav.renderAll(),
  switchTab: name => nav.switchTab(name),
  endSession: preserve => ctx.auth.endSession(preserve),
};

const nav = createNav({ track: ctx.track });
const telemetry = createTelemetry({
  api: ctx.api,
  authHeaders: ctx.authHeaders,
  getCurrentUser: () => store.currentUser,
  dialogs,
});
const sync = createSync({
  store, api: ctx.api, authHeaders: ctx.authHeaders, dialogs,
  onUnauthorized: preserve => ctx.auth.endSession(preserve),
  renderAll: () => nav.renderAll(),
  snapshot: (reason, data) => ctx.backup.takeSnapshot(reason, data),
  track: ctx.track,
});

ctx.nav = nav;
ctx.sync = sync;
ctx.telemetry = telemetry;

ctx.views = {
  dashboard: createDashboardView(ctx),
  journal: createJournalView(ctx),
  ledger: createLedgerView(ctx),
  accounts: createAccountsView(ctx),
  reports: createReportsView(ctx),
  tools: createToolsView(ctx),
};
ctx.backup = createBackup(ctx);
ctx.csv = createCsvImport(ctx);
ctx.welcome = createWelcome(ctx);
ctx.settings = createSettings(ctx);
ctx.twofactor = createTwoFactor(ctx);
ctx.auth = createAuth(ctx);
ctx.history = createHistory(ctx);
ctx.language = createLanguage(ctx, { applyLanguage });
ctx.tour = createTour(ctx);

// Registro de vistas: el orden no importa; solo se pinta la activa.
nav.register('inicio', () => ctx.views.dashboard.render());
nav.register('diario', () => ctx.views.journal.render());
nav.register('mayor', () => ctx.views.ledger.render());
nav.register('cuentas', () => ctx.views.accounts.render());
nav.register('informes', () => ctx.views.reports.render());
nav.register('presupuestos', () => ctx.views.accounts.renderBudgets());
nav.register('herramientas', () => ctx.views.tools.render());

// Cableado de la interfaz (una sola vez, antes de arrancar).
nav.bind();
telemetry.bind();
sync.bind();
ctx.views.dashboard.bind();
ctx.views.journal.bind();
ctx.views.ledger.bind();
ctx.views.accounts.bind();
ctx.views.reports.bind();
ctx.views.tools.bind();
ctx.settings.bind();
ctx.twofactor.bind();
ctx.csv.bind();
ctx.backup.bind();
ctx.history.bind();
ctx.welcome.bind();
ctx.language.bind();
ctx.tour.bind();
ctx.auth.bind();
ctx.auth.boot();

// Los gráficos en lienzo llevan el color del tema con el que se pintaron (U-17):
// lib/theme.js avisa al cambiar el sistema o al pulsar el botón de tema.
document.addEventListener('neverred-theme', () => {
  nav.renderAll();
  ctx.views.tools.repaintCharts();
});
// Los gráficos se dibujan al ancho de su hueco (A7): al cambiar el de la
// ventana se repintan. Solo el ancho: en el móvil el teclado cambia el alto.
// Con un diálogo abierto o escribiendo en un campo de la vista, repintar
// borraría lo escrito: se aplaza hasta que el foco vuelve a la página.
let lastWidth = window.innerWidth, resizeTimer = null, repaintPending = false;
const busy = () => !!document.querySelector('.modal-backdrop:not([hidden])') ||
  !!(document.activeElement && document.activeElement.matches('main input, main select, main textarea'));
function repaint() {
  if (busy()) { repaintPending = true; return; }
  repaintPending = false;
  nav.renderAll();
  ctx.views.tools.repaintCharts();
}
window.addEventListener('resize', () => {
  if (window.innerWidth === lastWidth) return;
  lastWidth = window.innerWidth;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(repaint, 200);
});
document.addEventListener('focusin', () => { if (repaintPending) setTimeout(repaint, 0); });

// PWA: carcasa offline (la API siempre necesita red)
if ('serviceWorker' in navigator) {
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.register('sw.js').catch(() => {});
  // Si el SW instala una versión nueva habiendo ya una activa, recarga solo
  // cuando no se pierde nada; si no, lo avisa (D-92).
  const update = createUpdateNotice({ hasUnsaved: () => sync.hasUnsaved() });
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (hadController) update.onControllerChange();
  });
}
requestPersistence();

// Latido de pestaña: el servidor apaga todo al cerrar la última (modo .app). En
// los demás modos la primera respuesta lo dice y no se envía ninguno más (D-112).
// Cada carga de la página tiene su identificador. Oculta, el navegador frena los
// latidos: se lo dice al servidor para que espere más, y se despide al cerrarse
// (D-113).
let tabId = uid();
let closing = false;
let beat = setInterval(pingTab, 10000);
function pingTab() {
  if (!beat) return;
  try {
    fetch(ctx.api('/api/ping'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tab: tabId, hidden: document.hidden, closing }),
      keepalive: true,
    }).then(r => r.json()).then(answer => {
      if (answer.quit_when_idle === false) { clearInterval(beat); beat = null; }
    }).catch(() => {});
  } catch {}
}
pingTab();
document.addEventListener('visibilitychange', pingTab);
window.addEventListener('pagehide', () => { closing = true; pingTab(); });
window.addEventListener('pageshow', ev => {
  if (!ev.persisted) return; // vuelta con «Atrás»: el identificador anterior ya se despidió
  tabId = uid();
  closing = false;
  pingTab();
});
