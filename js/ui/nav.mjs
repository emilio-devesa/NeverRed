/* NeverRed — navegación entre vistas y repintado (A-04.1).
 * Solo se repinta la vista visible: las ocultas se actualizan al entrar. */

/** Flechas, Inicio y Fin entre pestañas (patrón ARIA). */
export function tabKeys(list, tabs) {
  list.addEventListener('keydown', ev => {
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

export function createNav({ track }) {
  let activeView = 'inicio';
  const views = new Map();
  const mainTabs = [...document.querySelectorAll('.tabs .tab')];

  function register(name, render) { views.set(name, render); }
  function renderView(name) {
    const fn = views.get(name);
    if (fn) fn();
  }
  // Repinta solo la vista visible: las ocultas se actualizan al entrar.
  function renderAll() { renderView(activeView); }
  function switchTab(name) {
    const tab = document.querySelector(`.tab[data-view="${name}"]`);
    if (tab) tab.click();
  }

  function bind() {
    mainTabs.forEach(b => b.addEventListener('click', () => {
      selectTab(mainTabs, b);
      document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
      document.getElementById('view-' + b.dataset.view).classList.add('active');
      if (b.dataset.view) {
        activeView = b.dataset.view;
        renderView(activeView);
        // Cambiar de pestaña no debe heredar el scroll de la anterior.
        window.scrollTo(0, 0);
        track('vista_' + b.dataset.view);
      }
    }));
    tabKeys(document.querySelector('.tabs'), mainTabs);
    bindMenus();
  }

  /** Menús desplegables con <details> (Datos): se cierran al elegir una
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
    register, renderView, renderAll, switchTab, bind,
    get activeView() { return activeView; },
  };
}
