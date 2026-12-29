/* NeverRed — navegación entre vistas y repintado (A-04.1).
 * Solo se repinta la vista visible: las ocultas se actualizan al entrar. */
import { publishHeight } from '../core/util.mjs';

/** Flechas, Inicio y Fin entre pestañas (patrón ARIA). Las ocultas no cuentan. */
export function tabKeys(list, all) {
  list.addEventListener('keydown', ev => {
    const tabs = all.filter(x => !x.hidden);
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    let j = null;
    if (ev.key === 'ArrowRight') j = (i + 1) % tabs.length;
    else if (ev.key === 'ArrowLeft') j = (i - 1 + tabs.length) % tabs.length;
    else if (ev.key === 'Home') j = 0;
    else if (ev.key === 'End') j = tabs.length - 1;
    if (j === null) return;
    ev.preventDefault();
    tabs[j].focus();
    tabs[j].click();
  });
}

/** Deja `on` como única pestaña activa, también para el lector de pantalla. */
export function selectTab(tabs, on) {
  tabs.forEach(x => {
    x.classList.toggle('active', x === on);
    x.setAttribute('aria-selected', x === on ? 'true' : 'false');
    x.tabIndex = x === on ? 0 : -1;
  });
}

/** Vistas con evento `vista_*` en el catálogo de telemetría: Contabilidad
 *  cuenta su subpestaña; `vista_presupuestos` llega desde la 2.14.2. */
const TRACKED_VIEWS = new Set(['inicio', 'diario', 'mayor', 'cuentas', 'informes', 'presupuestos', 'herramientas']);

export function createNav({ track }) {
  let activeView = 'inicio';
  let lastSub = 'diario'; // al volver a Contabilidad se abre la última usada
  const views = new Map();
  const mainTabs = [...document.querySelectorAll('.tabs .tab')];
  const subTabs = [...document.querySelectorAll('#view-contabilidad [role="tab"]')];

  /** `charts`, solo en las vistas con gráficos: los repinta sin rehacer lo demás. */
  function register(name, render, charts) { views.set(name, { render, charts }); }
  function renderView(name) {
    const view = views.get(name);
    if (view) view.render();
  }
  // Repinta solo la vista visible: las ocultas se actualizan al entrar.
  function renderAll() { renderView(activeView); }
  function repaintCharts() { views.get(activeView)?.charts?.(); }
  /** Abre una vista por su nombre; las de Contabilidad, dentro de ella. */
  function switchTab(name) {
    const tab = document.querySelector(`[role="tab"][data-view="${name}"]`);
    if (tab) tab.click();
  }

  /** Muestra la vista `name`: una principal o una subpestaña de Contabilidad. */
  function show(name) {
    const sub = subTabs.find(t => t.dataset.view === name);
    const top = sub ? 'contabilidad' : name;
    selectTab(mainTabs, mainTabs.find(t => t.dataset.view === top));
    document.querySelectorAll('.view:not(.sub)').forEach(v => v.classList.toggle('active', v.id === 'view-' + top));
    let view = top;
    if (top === 'contabilidad') {
      const on = sub || subTabs.find(t => t.dataset.view === lastSub);
      selectTab(subTabs, on);
      document.querySelectorAll('.view.sub').forEach(v => v.classList.toggle('active', v.id === 'view-' + on.dataset.view));
      view = lastSub = on.dataset.view;
    }
    activeView = view;
    renderView(view);
    // En el móvil, la pestaña elegida no se queda cortada en el borde.
    const tab = mainTabs.find(t => t.dataset.view === top);
    if (tab && tab.scrollIntoView && tab.parentElement.scrollWidth > tab.parentElement.clientWidth) {
      tab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
    // Cambiar de pestaña no debe heredar el scroll de la anterior.
    window.scrollTo(0, 0);
    if (TRACKED_VIEWS.has(view)) track('vista_' + view);
  }

  function bind() {
    for (const b of [...mainTabs, ...subTabs]) b.addEventListener('click', () => show(b.dataset.view));
    const bar = document.querySelector('.tabs');
    tabKeys(bar, mainTabs);
    // Marca si quedan pestañas por la izquierda o la derecha (degradado en CSS).
    const edges = () => {
      const max = bar.scrollWidth - bar.clientWidth;
      bar.classList.toggle('more-left', max > 1 && bar.scrollLeft > 1);
      bar.classList.toggle('more-right', max > 1 && bar.scrollLeft < max - 1);
    };
    if (bar.addEventListener && typeof window.addEventListener === 'function') {
      bar.addEventListener('scroll', edges, { passive: true });
      window.addEventListener('resize', edges);
      edges();
    }
    if (subTabs.length) tabKeys(subTabs[0].parentElement, subTabs);
    publishHeight(document.querySelector('.topbar'), '--header-height'); // una fila o dos, según lo que quepa
    bindMenus();
  }

  /** Menús desplegables con <details> (Tu cuenta): se cierran al elegir una
   *  opción, al pulsar fuera o con Escape, y el foco vuelve a su botón. */
  function bindMenus() {
    const menus = [...document.querySelectorAll('details.menu')];
    for (const menu of menus) {
      menu.querySelectorAll('.menu-list button').forEach(b =>
        b.addEventListener('click', () => { menu.open = false; }));
      menu.addEventListener('keydown', ev => {
        if (ev.key !== 'Escape' || !menu.open) return;
        menu.open = false;
        menu.querySelector('summary').focus();
        ev.stopPropagation();
      });
    }
    document.addEventListener('click', ev => {
      for (const menu of menus) if (menu.open && !menu.contains(ev.target)) menu.open = false;
    });
  }

  return {
    register, renderView, renderAll, repaintCharts, switchTab, bind,
    get activeView() { return activeView; },
  };
}
