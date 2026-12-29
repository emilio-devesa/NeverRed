// Navegación: pestañas principales, subpestañas de Contabilidad, teclado y
// telemetría. DOM mínimo con clases, atributos, foco y eventos de verdad.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const { createNav } = await import('../../js/ui/nav.mjs');

const MAIN = ['inicio', 'contabilidad', 'presupuestos', 'herramientas'];
const SUB = ['diario', 'mayor', 'cuentas', 'informes'];

function el(props = {}) {
  const classes = new Set(props.classes || []);
  const handlers = {};
  const node = {
    ...props, attributes: {}, tabIndex: props.tabIndex ?? -1,
    classList: {
      contains: c => classes.has(c), add: c => classes.add(c), remove: (...c) => c.forEach(x => classes.delete(x)),
      toggle: (c, on) => { if (on ?? !classes.has(c)) classes.add(c); else classes.delete(c); },
    },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] ?? null; },
    addEventListener(type, fn) { (handlers[type] ||= []).push(fn); },
    dispatch(type, ev = {}) { for (const fn of handlers[type] || []) fn({ target: node, preventDefault() {}, ...ev }); },
    click() { node.dispatch('click'); },
    focus() { globalThis.document.activeElement = node; },
  };
  return node;
}

function setup() {
  const tab = (view, cls) => el({ dataset: { view }, classes: [cls] });
  const mainTabs = MAIN.map(v => tab(v, 'tab'));
  const subTabs = SUB.map(v => tab(v, 'subtab'));
  const mainList = el(), subList = el();
  subTabs.forEach(t => { t.parentElement = subList; });
  const views = new Map([
    ...MAIN.map(v => [v, el({ id: 'view-' + v, classes: ['view', ...(v === 'inicio' ? ['active'] : [])] })]),
    ...SUB.map(v => [v, el({ id: 'view-' + v, classes: ['view', 'sub', ...(v === 'diario' ? ['active'] : [])] })]),
  ]);
  const all = [...mainTabs, ...subTabs];
  globalThis.window = { scrollTo() {} };
  globalThis.document = {
    activeElement: null,
    addEventListener() {},
    querySelectorAll(sel) {
      return {
        '.tabs .tab': mainTabs,
        '#view-contabilidad [role="tab"]': subTabs,
        '.view:not(.sub)': MAIN.map(v => views.get(v)),
        '.view.sub': SUB.map(v => views.get(v)),
        'details.menu': [],
      }[sel] ?? [];
    },
    querySelector(sel) {
      if (sel === '.tabs') return mainList;
      const m = /^\[role="tab"\]\[data-view="([^"]+)"\]$/.exec(sel);
      return m ? all.find(t => t.dataset.view === m[1]) || null : null;
    },
  };
  const tracked = [], rendered = [];
  const nav = createNav({ track: e => tracked.push(e) });
  for (const v of [...MAIN, ...SUB]) nav.register(v, () => rendered.push(v));
  nav.bind();
  const tabOf = v => all.find(t => t.dataset.view === v);
  // Lo que se ve: una subvista solo con Contabilidad activa (fuera de ella
  // conserva su clase, que es lo que recuerda la última usada).
  const on = v => views.get(v).classList.contains('active');
  const active = () => [...MAIN.filter(on), ...(on('contabilidad') ? SUB.filter(on) : [])];
  const key = (list, k) => list.dispatch('keydown', { key: k });
  return { nav, tracked, rendered, tabOf, active, key, mainList, subList, mainTabs, subTabs };
}

test('Contabilidad abre el Diario la primera vez y después la última subpestaña usada', () => {
  const { nav, tabOf, active, rendered } = setup();
  tabOf('contabilidad').click();
  assert.deepEqual(active(), ['contabilidad', 'diario']);
  assert.equal(nav.activeView, 'diario');
  tabOf('informes').click();
  assert.deepEqual(active(), ['contabilidad', 'informes']);
  tabOf('inicio').click();
  assert.deepEqual(active(), ['inicio']);
  tabOf('contabilidad').click();
  assert.deepEqual(active(), ['contabilidad', 'informes'], 'recuerda la última');
  assert.deepEqual(rendered, ['diario', 'informes', 'inicio', 'informes']);
  nav.renderAll();
  assert.equal(rendered.at(-1), 'informes', 'renderAll repinta la subvista visible');
});

test('D-141: con el tema o el ancho se repintan los gráficos de la vista visible, y nada más', () => {
  const { nav, tabOf, rendered } = setup();
  const charts = [];
  for (const v of ['inicio', 'mayor']) nav.register(v, () => rendered.push(v), () => charts.push(v));
  tabOf('contabilidad').click();
  assert.equal(nav.activeView, 'diario');
  nav.repaintCharts();
  assert.deepEqual(charts, [], 'el diario no tiene gráficos: no se toca');
  tabOf('mayor').click();
  nav.repaintCharts();
  assert.deepEqual(charts, ['mayor']);
  assert.deepEqual(rendered, ['diario', 'mayor'], 'la vista no se rehace');
});

test('switchTab abre una subvista desde fuera de Contabilidad y Presupuestos va a su panel', () => {
  const { nav, active, tabOf } = setup();
  nav.switchTab('informes');
  assert.deepEqual(active(), ['contabilidad', 'informes']);
  assert.equal(tabOf('contabilidad').getAttribute('aria-selected'), 'true');
  assert.equal(tabOf('informes').getAttribute('aria-selected'), 'true');
  nav.switchTab('presupuestos');
  assert.deepEqual(active(), ['presupuestos']);
  assert.equal(nav.activeView, 'presupuestos');
  assert.equal(tabOf('contabilidad').getAttribute('aria-selected'), 'false');
});

test('una sola pestaña seleccionada y enfocable en cada lista', () => {
  const { tabOf, mainTabs, subTabs } = setup();
  tabOf('mayor').click();
  for (const list of [mainTabs, subTabs]) {
    assert.equal(list.filter(t => t.getAttribute('aria-selected') === 'true').length, 1);
    assert.equal(list.filter(t => t.tabIndex === 0).length, 1);
    assert.ok(list.every(t => (t.tabIndex === 0) === (t.getAttribute('aria-selected') === 'true')));
  }
  assert.equal(tabOf('contabilidad').tabIndex, 0);
  assert.equal(tabOf('mayor').tabIndex, 0);
});

test('teclado: flechas, Inicio y Fin en la barra principal y en las subpestañas', () => {
  const { tabOf, active, key, mainList, subList } = setup();
  tabOf('inicio').focus();
  key(mainList, 'ArrowRight');
  assert.equal(document.activeElement, tabOf('contabilidad'));
  assert.deepEqual(active(), ['contabilidad', 'diario']);
  key(mainList, 'End');
  assert.deepEqual(active(), ['herramientas']);
  key(mainList, 'ArrowRight');
  assert.deepEqual(active(), ['inicio'], 'da la vuelta');
  key(mainList, 'ArrowLeft');
  assert.deepEqual(active(), ['herramientas']);
  tabOf('contabilidad').click();
  tabOf('diario').focus();
  key(subList, 'ArrowRight');
  assert.equal(document.activeElement, tabOf('mayor'));
  assert.deepEqual(active(), ['contabilidad', 'mayor']);
  key(subList, 'End');
  assert.deepEqual(active(), ['contabilidad', 'informes']);
  key(subList, 'Home');
  assert.deepEqual(active(), ['contabilidad', 'diario']);
});

test('U-48: las flechas saltan la pestaña que no se ve (registro cerrado)', async () => {
  const { tabKeys } = await import('../../js/ui/nav.mjs');
  const tabs = [el(), el(), el()], list = el();
  tabKeys(list, tabs);
  globalThis.document = { activeElement: null };
  tabs[1].hidden = true;
  tabs[0].focus();
  list.dispatch('keydown', { key: 'ArrowRight' });
  assert.equal(document.activeElement, tabs[2]);
  list.dispatch('keydown', { key: 'ArrowRight' });
  assert.equal(document.activeElement, tabs[0]);
});

test('U-68: la hoja de estilo conoce el alto de la cabecera, tenga una fila o dos', () => {
  const { nav } = setup(), topbar = el(), style = {}, find = document.querySelector;
  let changed = null;
  document.querySelector = sel => (sel === '.topbar' ? topbar : find(sel));
  document.documentElement = { style: { setProperty(name, value) { style[name] = value; } } };
  window.ResizeObserver = class { constructor(fn) { changed = fn; } observe(node) { assert.equal(node, topbar); } };
  nav.bind();
  for (const height of [71, 124]) {
    topbar.offsetHeight = height;
    changed();
    assert.deepEqual(style, { '--header-height': `${height}px` });
  }
});

test('telemetría: solo eventos del catálogo; Contabilidad cuenta su subpestaña y Presupuestos el suyo', () => {
  const { tabOf, tracked } = setup();
  for (const v of ['inicio', 'contabilidad', 'mayor', 'cuentas', 'informes', 'presupuestos', 'herramientas']) tabOf(v).click();
  assert.deepEqual(tracked, ['vista_inicio', 'vista_diario', 'vista_mayor', 'vista_cuentas', 'vista_informes', 'vista_presupuestos', 'vista_herramientas']);
  const catalog = fs.readFileSync(new URL('../../backend/telemetry_common.py', import.meta.url), 'utf8');
  for (const e of tracked) assert.match(catalog, new RegExp(`"${e}"`), e);
  assert.doesNotMatch(catalog, /"vista_contabilidad"/);
  assert.match(catalog, /TELEMETRY_EVENTS_2_14_2 = \("vista_presupuestos",\)/);
});
