// DOM mínimo para probar las vistas en Node, sin navegador ni dependencias.
// Cada identificador es un elemento que recuerda su HTML, su valor y sus
// manejadores. No interpreta el HTML: las pruebas lo comprueban como texto.
import { createRequire } from 'node:module';

const NR = globalThis.NR = createRequire(import.meta.url)('../../lib/contabilidad.js');
const { esc, todayISO } = await import('../../js/core/util.mjs');
const { fmtNum, round2 } = await import('../../js/core/format.mjs');
const { createTwoFactor } = await import('../../js/ui/twofactor.mjs');

function makeElement(id) {
  const children = new Map();
  return {
    id, hidden: false, disabled: false, innerHTML: '', textContent: '', value: '', className: '',
    style: { setProperty(k, v) { this[k] = String(v); } }, dataset: {}, options: [], files: [], handlers: {}, attributes: {},
    classList: { contains: () => false, add() {}, remove() {}, toggle() {} },
    addEventListener(type, fn) { this.handlers[type] = fn; },
    querySelector(sel) {
      if (!children.has(sel)) children.set(sel, makeElement(id + ' ' + sel));
      return children.get(sel);
    },
    querySelectorAll: () => [],
    setAttribute(k, v) { this.attributes[k] = v; },
    removeAttribute(k) { delete this.attributes[k]; },
    getContext: () => new Proxy({}, { get: (_, k) => (k === 'measureText' ? s => ({ width: String(s).length * 9.6 }) : () => {}), set: () => true }),
    getBoundingClientRect() { return { left: 0, top: 0, width: String(this.textContent).length * 9.6 }; },
    focus() {}, select() {}, contains: () => false, click() { return this.handlers.click && this.handlers.click({ target: this }); },
    append() {}, appendChild() {}, remove() {},
    // `paintBox` compara lo que hay con una plantilla: aquí no coinciden nunca y se queda con ella entera.
    children: [], replaceChildren(...nodes) { this.innerHTML = nodes.map(n => n.innerHTML).join(''); },
    get content() { return { children: [{ tagName: 'TODO' }], childNodes: [this] }; },
  };
}

/** Instala un documento nuevo y devuelve el acceso por identificador. */
export function installDom() {
  const elements = new Map();
  const $ = id => {
    if (!elements.has(id)) elements.set(id, makeElement(id));
    return elements.get(id);
  };
  const created = [];
  globalThis.document = {
    getElementById: $, querySelector: () => null, querySelectorAll: () => [],
    addEventListener() {}, createElement: tag => { const el = makeElement(tag); created.push(el); return el; },
  };
  globalThis.window = { addEventListener() {} };
  globalThis.document.documentElement = makeElement('html');
  globalThis.document.body = makeElement('body');
  globalThis.getComputedStyle = () => ({ getPropertyValue: () => '#000' });
  return { $, created };
}

/** Contexto con la misma forma que el de `app.js`. Los diálogos responden con
 *  lo que diga `answers` (por defecto, aceptar) y quedan anotados. */
export function makeCtx(state, extra = {}) {
  let next = 0;
  const ctx = {
    state: { user: { name: 'Ana', currency: 'EUR' }, accounts: [], entries: [], seq: 1, budgets: {}, recurring: [], ...state },
    currentUser: { id: 'u1', email: 'ana@example.com', name: 'Ana' },
    alerts: [], confirms: [], saves: 0, tracked: [], answers: {},
    api: p => p, authHeaders: h => ({ ...h }),
    esc, todayISO, round2, fmtNum,
    fmt: n => fmtNum(n) + ' ' + ({ EUR: '€', USD: 'US$' }[ctx.state.user.currency] || ctx.state.user.currency),
    uid: () => 'nuevo' + ++next,
    accById: id => ctx.state.accounts.find(a => a.id === id),
    entryTotal: e => NR.entryTotal(e),
    totalsByAccount: () => NR.totalsByAccount(ctx.state.accounts, ctx.state.entries),
    balanceOf: (a, t) => NR.balanceOf(a, t),
    typeTotals: () => NR.typeTotals(ctx.state.accounts, ctx.state.entries),
    isBooksBalanced: () => NR.isBooksBalanced(ctx.state.accounts, ctx.state.entries),
    openModal: m => { m.hidden = false; }, closeModal: m => { m.hidden = true; },
    dialogs: { registerModal() {}, guardModal() {}, openWhenFree() {} },
    nav: { activeView: 'inicio' },
    showAlert: async (m, t) => { ctx.alerts.push({ message: m, title: t }); },
    showConfirm: async (m, o) => { ctx.confirms.push({ message: m, ...o }); return ctx.answers.confirm ?? true; },
    showPrompt: async () => ctx.answers.prompt ?? 'clave',
    save: () => { ctx.saves++; }, renderAll() {}, switchTab() {}, endSession() {},
    track: (e, p) => { ctx.tracked.push([e, p]); },
    store: { quickAccounts: () => [], rememberQuick() {}, forgetQuick() {} },
    views: {}, server: {}, backup: { renderBackupReminder() {}, copiesKeep: () => '' }, copies: { watch() {}, reset() {} },
    tour: { enter() {}, end() {} }, admin: { reset() {} },
    get twofactor() { return (this.realTwoFactor ??= createTwoFactor(ctx)); },
    ...extra,
  };
  return ctx;
}

/** Envía un formulario, como hacen su botón y la tecla Intro. */
export const submit = ($, form) => $(form).handlers.submit({ preventDefault() {}, target: $(form) });
export const line = (accountId, debit, credit) => ({ accountId, debit, credit });
export const account = (id, type, more) => ({ id, code: id, name: id, type, archived: false, ...more });
export { NR };
