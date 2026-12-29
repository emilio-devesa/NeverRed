// Recorrido de primeros pasos (N-19): sus pasos contra la página de verdad, dónde va la ficha y cómo
// avanza, espera, se guarda y se deja. El Tab y lo que queda inerte están en dialogs.test.mjs.
import { describe, it, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { STEPS, nextTab, chooseSide, cardAt, createTour } from '../../js/ui/tour.mjs';
import { LANGS } from '../../js/i18n/i18n.mjs';

const read = p => readFileSync(new URL('../../' + p, import.meta.url), 'utf8');
const KEY = 'neverred_v1:tour:u1';

/* ---------- Página mínima en árbol, con foco, geometría y observador ---------- */
class El {
  constructor(id, { tag = 'div', cls = '', kids = [], ...rest } = {}) {
    Object.assign(this, { id, tag, kids: [], parent: null, hidden: false, open: false, textContent: '', type: '', value: '', dataset: {}, attributes: {}, handlers: {}, box: [100, 200, 300, 240], scrolled: 0, ...rest });
    const style = {}, classes = new Set(cls.split(' '));
    this.style = style;
    this.classList = { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c), toggle: (c, on) => { classes[on ? 'add' : 'delete'](c); } };
    for (const k of kids) { k.parent = this; this.kids.push(k); }
  }
  get all() { return this.kids.flatMap(k => [k, ...k.all]); }
  get offsetWidth() { return this.box[2] - this.box[0]; }
  get offsetHeight() { return this.box[3] - this.box[1]; }
  get clientHeight() { return this.offsetHeight; }
  get scrollHeight() { return this.content || this.offsetHeight; }
  is(sel) { return sel === this.tag || (sel.startsWith('.') && this.classList.contains(sel.slice(1))) || (sel === '[data-edit]' && 'edit' in this.dataset) || (sel === 'details[open]' && this.tag === 'details' && this.open); }
  matches(sel) { return sel.split(', ').some(s => this.is(s)); }
  closest(sel) { return this.matches(sel) ? this : this.parent && this.parent.closest(sel); }
  contains(el) { return el === this || this.all.includes(el); }
  querySelectorAll(sel) { return this.all.filter(k => k.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  getClientRects() { return this.hidden || (this.parent && !this.parent.getClientRects().length) ? [] : [1]; }
  getBoundingClientRect() { const [left, top, right, bottom] = this.box; return { left, top, right, bottom }; }
  scrollIntoView() { this.scrolled++; }
  setAttribute(k, v) { this.attributes[k] = v; }
  addEventListener(type, fn) { this.handlers[type] = fn; }
  cloneNode() { return new El(this.id, { tag: this.tag }); }
  replaceWith(el) { el.parent = this.parent; this.parent.kids.splice(this.parent.kids.indexOf(this), 1, el); }
  focus() { document.activeElement = this; }
  click() { this.handlers.click({ target: this, stopPropagation() {} }); }
}

/** La página en la pestaña Inicio, con el recorrido ya cableado y el usuario dentro. */
function open({ user = {}, state, offline = false, width = 1280 } = {}) {
  const button = (id, textContent = id) => new El(id, { tag: 'button', textContent });
  const view = (id, ...kids) => new El('view-' + id, { hidden: true, kids });
  const list = new El('diarioList');
  const input = new El('limit', { tag: 'input' });
  const menu = new El('accountMenu', { tag: 'details', kids: [new El('summary', { tag: 'summary', textContent: 'Ana' }), new El('list', { cls: 'menu-list', kids: [button('btnTour')] })] });
  const tabs = Object.fromEntries(['inicio', 'contabilidad', 'presupuestos', 'herramientas', 'diario', 'mayor', 'cuentas', 'informes'].map(v => [v, button('tab-' + v, v)]));
  const { inicio, contabilidad, presupuestos, herramientas, ...book } = tabs;
  const bookView = new El('view-contabilidad', { hidden: true, kids: [...Object.values(book), view('diario', button('btnNewEntry2'), list), view('mayor'), view('cuentas', button('btnNewAccount', '+ Nueva cuenta')), view('informes', new El('reportsTop'))] });
  const topbar = new El('topbar', { cls: 'topbar', box: [0, 0, width, 60], kids: [inicio, contabilidad, presupuestos, herramientas, menu] });
  const main = new El('main', { kids: [new El('view-inicio'), bookView, view('presupuestos', new El('budgetsBox', { kids: [input] })), view('herramientas')] });
  const card = new El('tourCard', { box: [0, 0, 380, 200], kids: [...['tourCount', 'tourTitle', 'tourText', 'tourFoot', 'tourAct', 'tourDone'].map(id => new El(id)), button('btnTourBack'), button('btnTourNext'), button('btnTourLeave')] });
  const layer = new El('tour', { hidden: true, box: [0, 0, width, 800], kids: [new El('tourHole'), card] });
  const body = new El('body', { kids: [topbar, new El('conflictBar', { hidden: true }), main, layer, new El('entryTour', { hidden: true }), new El('accountTour', { hidden: true }), new El('updateNotice', { hidden: true, box: [0, 700, 500, 760] })] });
  const $ = id => body.all.find(e => e.id === id);
  const keys = [], sent = [], store = new Map(), observers = new Set(), page = { offline, answer: null };

  Object.assign(globalThis, {
    document: { body, activeElement: body, documentElement: { clientWidth: width, clientHeight: 800, style: {} }, getElementById: $, addEventListener: (type, fn) => keys.push([type, fn]),
      querySelector: sel => (sel === '.topbar' ? topbar : tabs[sel.match(/data-view="(\w+)"/)[1]]) },
    window: { innerHeight: 800, on: {}, addEventListener(type, fn) { this.on[type] = fn; }, scrollTo() {},
      visualViewport: { height: 800, scale: 1, on: {}, addEventListener(type, fn) { this.on[type] = fn; } } },
    getComputedStyle: () => ({ position: 'sticky' }),
    localStorage: { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: k => store.delete(k) },
    MutationObserver: class { constructor(fn) { this.fn = fn; } observe() { observers.add(this.fn); } disconnect() { observers.delete(this.fn); } takeRecords() {} },
    fetch: async (url, { method, body: text }) => {
      sent.push([method, url, JSON.parse(text)]);
      if (page.answer) return page.answer;
      if (page.offline) throw new TypeError('sin red');
      return { status: 200 };
    },
  });
  const modals = [];
  let spotlight = null;
  const ctx = {
    currentUser: { id: 'u1', ...user }, api: p => p, authHeaders: () => ({}), nav: { activeView: 'inicio' },
    state: { accounts: [{ type: 'Activo' }, { type: 'Gasto' }], entries: [], budgets: {}, ...state },
    dialogs: { openDialogs: () => modals, setSpotlight: s => { spotlight = s; } },
  };
  const tour = createTour(ctx);
  tour.bind();
  const mutate = () => [...observers].forEach(fn => fn());
  /** Abre una vista, como al pulsar su pestaña. */
  const go = v => {
    ctx.nav.activeView = v;
    for (const id of ['inicio', 'contabilidad', 'presupuestos', 'herramientas', ...Object.keys(book)]) $('view-' + id).hidden = id !== v && !(id === 'contabilidad' && v in book);
    mutate();
  };
  /** Una tecla sobre `target`: true si el recorrido no la deja pasar. */
  const press = (key, target = document.activeElement, more) => {
    let stopped = false;
    for (const [type, fn] of keys) if (type === 'keydown') fn({ key, target, stopPropagation() { stopped = true; }, ...more });
    return stopped;
  };
  const card$ = id => $(id).textContent;
  return {
    ...page, page, $, ctx, tour, modals, sent, store, mutate, go, press, list, input, menu, tabs, blur: () => { document.activeElement = body; keys.filter(k => k[0] === 'focusout').forEach(k => k[1]()); },
    spot: () => body.all.filter(e => e.classList.contains('tour-target')).map(e => e.id).join(),
    usable: () => spotlight && spotlight.map(e => e.id).join(),
    step: () => (layer.hidden ? 0 : Number(card$('tourCount').match(/\d+/)[0])), act: () => card$('tourAct') || card$('tourDone'), next: () => card$('btnTourNext'),
    saved: () => sent.map(s => s[2].tour),
  };
}
const settle = () => new Promise(setImmediate); // la respuesta del servidor

let mockTick;
beforeEach(t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1e12 });
  mockTick = ms => t.mock.timers.tick(ms);
});
afterEach(() => { for (const k of ['document', 'window', 'getComputedStyle', 'localStorage', 'MutationObserver', 'fetch']) delete globalThis[k]; });

describe('N-19: los pasos', () => {
  const html = read('index.html');
  const modal = id => html.match(new RegExp(`id="${id}"[\\s\\S]*?<form`))[0];

  it('lo que señala cada uno está en su vista, y su explicación describe al diálogo', () => {
    assert.equal(STEPS.length, 9);
    for (const { view, target, note, made } of STEPS) {
      if (view) assert.match(html, new RegExp(`data-view="${view}" [^>]*role="tab"`), view);
      const section = view && html.match(new RegExp(`<section id="view-${view}"[\\s\\S]*?</section>`))[0];
      if (typeof target === 'string') assert.ok(section.includes(`id="${target}"`), `${target} no está en ${view}`);
      if (note) assert.ok(made && modal(note.replace('Tour', 'Modal')).match(new RegExp(`aria-describedby="[^"]*\\b${note}\\b[^]*id="${note}"`)), note);
    }
    assert.match(read('js/views/journal.mjs'), /<article class="entry">[^]*?data-edit="\$\{ctx\.esc\(e\.id\)\}"/, 'el último asiento se busca así');
  });

  it('todo lo que nombran los textos se llama así en la interfaz, en cada idioma', () => {
    const texts = STEPS.flatMap(s => [s.title, s.text, s.demo, s.help, s.act, s.then].filter(Boolean));
    const named = [...new Set(texts.flatMap(x => [...x.matchAll(/«([^»]+)»/g)].map(m => m[1])))].sort();
    assert.deepEqual(named, ['Activo', 'Exportar', 'Gasto', 'Historial', 'Ingreso', 'Mercado', 'Pasivo', 'Primeros pasos']);
    for (const name of named) assert.match(html, new RegExp(`>${name}<`), name);
    for (const lang of Object.keys(LANGS).filter(l => l !== 'es')) {
      const table = JSON.parse(read(`js/i18n/${lang}.json`));
      for (const text of texts) {
        const names = [...text.matchAll(/«([^»]+)»/g)].map(m => table[m[1]]);
        const quoted = [...table[text].matchAll(/[«„“「]\s?([^»“”」]+?)\s?[»“”」]/g)].map(m => m[1]);
        assert.deepEqual(quoted.sort(), names.sort(), `${lang}: ${text}`);
      }
    }
  });
});

describe('N-19: a dónde lleva y dónde va la ficha', () => {
  it('señala la pestaña que falta, primero la de «Contabilidad»', () => {
    for (const [view, active, tab] of [
      ['cuentas', 'inicio', 'contabilidad'], ['cuentas', 'diario', 'cuentas'], ['cuentas', 'cuentas', ''], ['mayor', 'mercado', 'contabilidad'],
      ['presupuestos', 'cuentas', 'presupuestos'], ['presupuestos', 'presupuestos', ''], [undefined, 'inicio', '']]) assert.equal(nextTab(view, active), tab, `${view} desde ${active}`);
  });

  it('no tapa lo señalado mientras haya sitio, y nunca se sale de la ventana', () => {
    const seen = {};
    for (const [width, height] of [[1280, 800], [1024, 600], [721, 500], [720, 900], [375, 667], [320, 568]]) {
      const view = { width, height }, size = { width: Math.min(380, width - 24), height: 220 };
      for (let left = -20; left < width; left += 60) for (let top = -40; top < height; top += 60) for (const [w, h] of [[80, 36], [300, 200], [900, 700]]) {
        const hole = { left, top, right: left + w, bottom: top + h };
        const side = chooseSide(hole, size, view), at = cardAt(side, hole, size, view);
        const x = at.left ?? width - at.right - size.width, y = at.top ?? height - at.bottom - size.height;
        const where = JSON.stringify({ view, hole, side });
        assert.ok(x >= 0 && y >= 0 && x + size.width <= width && y + size.height <= height, 'fuera de la ventana: ' + where);
        const covers = x < hole.right && x + size.width > hole.left && y < hole.bottom && y + size.height > hole.top;
        const fits = height - hole.bottom >= 244 || hole.top >= 244 || (width > 720 && (width - hole.right >= size.width + 24 || hole.left >= size.width + 24));
        if (fits) assert.ok(!covers, 'lo tapa pudiendo no hacerlo: ' + where);
        seen[side] = 1;
      }
    }
    assert.deepEqual(Object.keys(seen).sort(), ['above', 'below', 'bottom', 'corner', 'left', 'right', 'top']);
    assert.equal(chooseSide(null, { width: 351, height: 220 }, { width: 375, height: 667 }), 'bottom');
    assert.equal(chooseSide(null, { width: 380, height: 220 }, { width: 1280, height: 800 }), 'corner');
  });

  it('se queda por encima del aviso de versión nueva', () => {
    const p = open({ width: 375 });
    p.tour.start(1);
    mockTick(80);
    assert.equal(p.$('tourCard').style.bottom, '12px');
    p.$('updateNotice').hidden = false;
    p.mutate();
    assert.equal(p.$('tourCard').style.bottom, '84px');
  });

  it('reserva su sitio: lo que recibe el foco no queda debajo de ella ni de la cabecera', () => {
    const p = open({ width: 375 });
    p.tour.start(1);
    mockTick(80);
    assert.equal(p.tabs.contabilidad.scrolled, 1, 'no lleva a la vista lo señalado');
    assert.deepEqual([document.documentElement.style.scrollPadding, document.body.style.paddingBottom], ['84px 0 236px', '236px']);
    p.tabs.contabilidad.box = [60, 600, 160, 640]; // al girar el móvil, queda abajo: la ficha va arriba
    window.on.resize();
    assert.deepEqual([p.$('tourCard').style.top, document.documentElement.style.scrollPadding], ['12px', '320px 0 12px']);
    p.$('btnTourLeave').click();
    assert.equal(document.documentElement.style.scrollPadding, '');
  });

  it('al girar el móvil vuelve a la vista; con el teclado o la barra del navegador, la página no se mueve', () => {
    const p = open({ user: { tour: 7 }, width: 375 });
    p.tour.enter(false); mockTick(80);
    p.go('presupuestos');
    const seen = [], resize = (width, height) => {
      document.documentElement.clientWidth = width; window.innerHeight = height;
      window.on.resize();
      seen.push(p.$('budgetsBox').scrolled);
    };
    resize(375, 500);
    resize(667, 375);
    p.input.focus();
    resize(375, 667);
    assert.deepEqual(seen, [1, 2, 2], 'solo el alto, girado, y girado mientras se escribe');
  });

  it('U-66: se aparta mientras se escribe con el teclado en pantalla, y vuelve al cerrarlo', () => {
    const p = open({ user: { tour: 7 }, width: 390 }), seen = window.visualViewport;
    p.tour.enter(false); mockTick(80);
    p.go('presupuestos');
    const away = () => p.$('tourCard').style.visibility === 'hidden';
    const see = (height, scale = 1) => { Object.assign(seen, { height, scale }); seen.on.resize(); };
    assert.equal(p.spot(), 'budgetsBox');
    see(400);
    assert.ok(!away(), 'sin escribir en lo señalado, se queda');
    p.input.focus();
    see(800);
    assert.ok(!away(), 'con un teclado de verdad no hace falta');
    see(400, 2);
    assert.ok(!away(), 'ampliar la página con los dedos no es abrir el teclado');
    see(400);
    assert.ok(away(), 'el teclado ocupa media pantalla');
    // El iPhone mueve lo que se ve, con la capa del recorrido, sin deslizar la página.
    p.$('tour').box = [0, -337, 390, 463];
    p.$('budgetsBox').box = [37, -334, 353, 341];
    seen.on.scroll();
    assert.ok(away());
    assert.deepEqual([p.$('tourHole').style.top, p.$('tourHole').style.height], ['397px', '287px'], 'lo señalado sigue iluminado');
    p.$('tour').box = [0, 0, 390, 800];
    p.blur();
    see(800);
    assert.ok(!away(), 'cerrado el teclado');
    p.input.focus();
    see(400);
    assert.ok(away());
    const title = p.$('tourTitle');
    let shown = null; // al cambiar de paso con la ficha apartada, ¿se veía ya cuando ha recibido el foco?
    title.cloneNode = () => Object.assign(new El('tourTitle', { tag: 'h3' }), { focus() { shown = !away(); document.activeElement = this; } });
    p.$('btnTourNext').click();
    assert.equal(shown, true);
    window.visualViewport = undefined;
    p.$('btnTourBack').click();
    p.input.focus();
    window.on.resize();
    assert.ok(!away(), 'un navegador que no lo dice');
  });

  it('si no cabe entera, enseña antes lo que hay que hacer que la explicación', () => {
    const p = open({ width: 375 }), tight = () => p.$('tourCard').classList.contains('tight');
    p.tour.start(1); mockTick(80);
    assert.equal(tight(), false);
    p.$('tourCard').content = 320; // el texto pide más de lo que mide la ficha
    window.on.resize();
    assert.equal(tight(), true);
    const order = sel => Number(read('styles.css').match(new RegExp(`${sel}[^{}]*\\{ order: (\\d)`))[1]);
    assert.deepEqual([order('\\.tight #tourText'), order('\\.tight #tourFoot'), order('\\.tour-card \\.modal-actions')], [1, 1, 2]);
    p.$('tourCard').content = 0;
    window.on.resize();
    assert.equal(tight(), false);
  });
});

describe('N-19: cuándo se abre', () => {
  const shown = (user, isNew) => { const p = open({ user }); p.tour.enter(isNew); mockTick(80); return p.step(); };

  it('solo, en una cuenta recién creada; si se cortó, sigue donde iba, y terminado no vuelve', () => {
    assert.equal(shown({}, true), 1);
    assert.equal(shown({ tour: 0 }, false), 0);
    assert.equal(shown({ tour: 5 }, false), 5);
    assert.equal(shown({ tour: -1 }, false), 0);
    assert.equal(shown({ tour: 40 }, false), 9, 'un paso de una versión futura');
  });

  it('desde el menú, siempre por el principio', () => {
    const p = open({ user: { tour: -1 } });
    p.tour.enter(false);
    p.$('btnTour').click();
    mockTick(80);
    assert.equal(p.step(), 1);
    assert.equal(p.$('btnTourBack').hidden, true);
    assert.match(p.$('tourFoot').textContent, /repetirlo desde el menú de tu cuenta/);
  });

  it('espera a que se cierren los diálogos y a que se resuelva un conflicto', () => {
    const p = open();
    p.modals.push('bienvenida');
    p.tour.enter(true);
    mockTick(1000);
    assert.equal(p.step(), 0);
    p.modals.pop(); p.mutate();
    mockTick(40);
    assert.equal(p.step(), 0, 'asoma entre un diálogo y el siguiente');
    p.modals.push('telemetría'); p.mutate(); // llega justo detrás
    mockTick(1000);
    assert.equal(p.step(), 0);
    p.modals.pop(); p.mutate(); mockTick(80);
    assert.equal(p.step(), 1);
    p.$('conflictBar').hidden = false; p.mutate();
    assert.deepEqual([p.step(), p.usable(), p.spot()], [0, null, ''], 'el conflicto no se puede resolver');
    p.$('conflictBar').hidden = true; p.mutate(); mockTick(80);
    assert.deepEqual([p.step(), p.usable()], [1, 'tab-contabilidad,tourCard']);
  });
});

describe('N-19: cómo avanza', () => {
  it('pestaña, botón, diálogo y, al guardar, el paso siguiente', () => {
    const p = open();
    p.tour.enter(true); mockTick(80);
    assert.deepEqual([p.spot(), p.act(), p.next()], ['tab-contabilidad', 'Pulsa «contabilidad».', 'Saltar paso']);
    assert.equal(document.activeElement.id, 'tourTitle');
    p.go('diario');
    assert.equal(p.spot(), 'tab-cuentas');
    p.go('cuentas');
    assert.deepEqual([p.spot(), p.act()], ['btnNewAccount', 'Pulsa «+ Nueva cuenta».']);
    p.modals.push('cuenta'); p.mutate();
    assert.deepEqual([p.step(), p.usable(), p.spot()], [0, null, '']);
    assert.match(p.$('accountTour').textContent, /«Activo» es lo que tienes/);
    assert.deepEqual([p.$('accountTour').hidden, p.$('entryTour').hidden], [false, true]);
    p.ctx.state.accounts.push({ type: 'Gasto' }); // no es lo que pide este paso
    p.modals.pop(); p.mutate(); mockTick(80);
    assert.deepEqual([p.act(), p.next()], ['Pulsa «+ Nueva cuenta».', 'Saltar paso']);
    p.ctx.state.accounts.push({ type: 'Pasivo' }); p.mutate();
    assert.deepEqual([p.step(), p.act(), p.next()], [1, '✓ Hecho', 'Siguiente']);
    mockTick(1200);
    assert.deepEqual([p.step(), p.act()], [2, 'Pulsa «+ Nueva cuenta».'], 'lo guardado en un paso no vale para el siguiente');
    p.$('btnTourNext').click();
    assert.equal(p.step(), 2, 'un clic que iba para el paso anterior se salta uno');
    mockTick(500);
    p.$('btnTourNext').click();
    assert.deepEqual([p.step(), p.spot()], [3, 'tab-diario']);
    p.$('btnTourBack').click();
    assert.deepEqual([p.step(), p.spot()], [2, 'btnNewAccount']);
  });

  it('señala el asiento recién creado aunque haya otro más arriba', () => {
    const entry = id => new El(id, { cls: 'entry', kids: [new El('', { tag: 'button', dataset: { edit: id } })] });
    const p = open({ user: { tour: 4 } });
    p.go('diario');
    p.tour.enter(false); mockTick(80);
    assert.equal(p.spot(), 'diarioList', 'sin asientos, la lista');
    for (const e of [entry('futuro'), entry('nuevo')]) { e.parent = p.list; p.list.kids.push(e); }
    p.ctx.state.entries.push({ id: 'futuro', n: 1 }, { id: 'nuevo', n: 2 });
    p.mutate();
    assert.equal(p.spot(), 'nuevo');
    p.ctx.state.entries.push({ id: 'de otro mes', n: 3 }); p.mutate();
    assert.equal(p.spot(), 'futuro', 'si no se ve, el primero de la lista');
    assert.equal(p.usable(), 'tourCard,futuro', 'solo es para mirar: con Tab, primero la ficha');
  });

  it('no quita el foco ni pasa de paso mientras se escribe', () => {
    const p = open({ user: { tour: 7 } });
    p.go('presupuestos');
    p.tour.enter(false); mockTick(80);
    assert.deepEqual([p.spot(), p.usable()], ['budgetsBox', 'budgetsBox,tourCard']);
    p.input.focus();
    p.ctx.state.budgets.gasto = 100; p.mutate();
    mockTick(5000);
    assert.deepEqual([p.step(), p.act(), document.activeElement.id], [7, '✓ Hecho', 'limit']);
    p.blur(); mockTick(0);
    p.input.focus(); // ha vuelto a la casilla antes de que pase
    mockTick(1200);
    assert.equal(p.step(), 7);
    p.blur(); mockTick(0); mockTick(1200);
    assert.equal(p.step(), 8);
  });

  it('el último paso pide abrir el menú y dice cómo repetirlo', () => {
    const p = open({ user: { tour: 9 } });
    p.tour.enter(false); mockTick(80);
    assert.deepEqual([p.spot(), p.act(), p.next()], ['summary', 'Abre el menú de tu cuenta.', 'Terminar']);
    p.menu.open = true; p.mutate();
    assert.deepEqual([p.spot(), p.act()], ['list', 'Para repetir este recorrido, elige «Primeros pasos».']);
    let out = false;
    p.$('tourCard').handlers.click({ stopPropagation() { out = true; } });
    assert.ok(out, 'pulsar la ficha cerraría el menú');
    p.$('btnTourNext').click();
    assert.deepEqual([p.step(), p.menu.open, p.usable(), p.spot(), document.activeElement.id], [0, false, null, '', 'summary']);
    assert.equal(p.saved().at(-1), -1);
  });

  it('en la demo no nombra la verificación en dos pasos, que allí no está', () => {
    for (const [isDemo, named] of [[false, true], [true, false]]) {
      const p = open({ user: { tour: 9 } });
      p.ctx.isDemo = isDemo;
      p.tour.enter(false); mockTick(80);
      assert.equal(p.$('tourText').textContent.includes('la verificación en dos pasos'), named);
    }
    assert.match(read('js/auth.mjs'), /getElementById\('btnFactor'\)\.hidden = !!demo;/);
  });
});

describe('N-19: dejarlo', () => {
  it('con su botón o con Escape, y no queda nada en la página', async () => {
    for (const leave of [p => p.$('btnTourLeave').click(), p => p.press('Escape')]) {
      const p = open();
      p.go('cuentas');
      p.tour.enter(true); mockTick(80);
      assert.notEqual(document.body.style.paddingBottom, '');
      leave(p);
      await settle();
      assert.deepEqual([p.step(), p.usable(), p.spot(), p.$('accountTour').hidden, document.body.style.paddingBottom], [0, null, '', true, '']);
      assert.deepEqual([p.saved().at(-1), document.activeElement.id], [-1, 'btnNewAccount']);
      p.mutate(); mockTick(5000);
      assert.equal(p.step(), 0, 'vuelve solo');
    }
  });

  it('Escape cierra antes un menú y vacía antes un buscador, y mantenerlo pulsado no cuenta', () => {
    const p = open({ user: { tour: 9 } });
    p.tour.enter(false); mockTick(80);
    p.menu.open = true; p.mutate();
    p.press('Escape', p.$('btnTour'));
    p.press('Escape', new El('q', { type: 'search', value: 'pan' }));
    p.press('Escape', p.$('tourTitle'), { repeat: true });
    assert.equal(p.step(), 9);
    p.press('Escape', new El('q', { type: 'search' }));
    assert.equal(p.step(), 0);
  });

  it('las flechas no abren otra pestaña que la señalada', () => {
    const p = open();
    p.tour.enter(true); mockTick(80);
    for (const key of ['ArrowLeft', 'ArrowRight', 'Home', 'End']) assert.ok(p.press(key, p.tabs.contabilidad), key);
    assert.ok(!p.press('Enter', p.tabs.contabilidad));
    assert.ok(!p.press('ArrowLeft', p.input), 'en una casilla mueven el cursor');
    p.$('btnTourLeave').click();
    assert.ok(!p.press('ArrowRight', p.tabs.contabilidad));
  });

  it('si no encuentra lo que señala no oscurece nada, y sigue habiendo salida', () => {
    const p = open({ user: { tour: 6 } });
    p.$('reportsTop').hidden = true;
    p.go('informes');
    p.tour.enter(false); mockTick(80);
    assert.deepEqual([p.step(), p.usable(), p.$('tourHole').hidden, p.act()], [6, null, true, STEPS[5].act]);
    p.$('btnTourLeave').click();
    assert.deepEqual([p.step(), document.activeElement.id], [0, 'main']);
  });

  it('un error no deja la página bloqueada', () => {
    const p = open();
    p.tour.enter(true); mockTick(80);
    p.ctx.state.accounts = null;
    assert.throws(p.mutate, TypeError); // y se ve en la consola
    assert.deepEqual([p.step(), p.usable(), p.spot()], [0, null, '']);
    p.mutate(); mockTick(80);
    assert.equal(p.step(), 0);
  });
});

describe('N-19: por qué paso va', () => {
  it('se guarda en la cuenta, y en el navegador solo hasta que el servidor lo confirma', async () => {
    const p = open();
    p.tour.enter(true);
    assert.equal(p.store.get(KEY), '1');
    await settle();
    assert.deepEqual([p.sent, p.store.size], [[['PUT', '/api/me', { tour: 1 }]], 0]);
    p.$('btnTour').click(); // desde el principio otra vez: ya lo sabe
    assert.equal(p.sent.length, 1);
  });

  it('sin conexión se reintenta, y al volver a abrir sigue por ahí', async () => {
    const p = open({ offline: true });
    p.tour.enter(true); mockTick(80);
    p.$('btnTourNext').click();
    await settle();
    assert.equal(p.store.get(KEY), '2');
    p.page.offline = false;
    window.on.online();
    await settle();
    assert.deepEqual([p.saved().at(-1), p.store.size], [2, 0]);

    const again = open({ user: { tour: 1 } });
    again.store.set(KEY, '3'); // lo que quedó sin subir
    again.tour.enter(false); mockTick(80);
    await settle();
    assert.deepEqual([again.step(), again.saved(), again.store.size], [3, [3], 0]);
  });

  it('un fallo del servidor se reintenta; un rechazo, no', async () => {
    for (const [status, times] of [[503, 2], [400, 1]]) {
      const p = open();
      p.page.answer = { status };
      p.tour.enter(true);
      await settle();
      mockTick(30000);
      await settle();
      assert.equal(p.sent.length, times, String(status));
      p.tour.end(false); // sin más reintentos: el siguiente caso usa otra página
    }
  });

  it('si cambia de paso mientras se guarda, se guarda el último', async () => {
    const p = open();
    let answer;
    p.page.answer = new Promise(r => { answer = r; });
    p.tour.enter(true); mockTick(80);
    p.$('btnTourNext').click();
    p.$('btnTourNext').click();
    assert.deepEqual(p.saved(), [1], 'dos a la vez podrían llegar cambiados');
    answer({ status: 200 });
    p.page.answer = null;
    await settle();
    assert.deepEqual([p.saved(), p.store.size], [[1, 3], 0]);
  });

  it('salir lo olvida; con la sesión caducada espera a la próxima', async () => {
    for (const [expired, left] of [[false, undefined], [true, '1']]) {
      const p = open({ offline: true });
      p.tour.enter(true); mockTick(80);
      await settle();
      p.tour.end(expired);
      assert.deepEqual([p.step(), p.usable(), p.store.get(KEY)], [0, null, left]);
      p.ctx.currentUser = { id: 'u2' }; // entra otra persona
      p.tour.enter(false); mockTick(30000);
      await settle();
      assert.deepEqual([p.step(), p.sent.length], [0, 1], 'el paso de una persona acaba en otra');
    }
  });
});
