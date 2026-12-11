/* NeverRed — navegación entre vistas y repintado (A-04.1).
 * Solo se repinta la vista visible: las ocultas se actualizan al entrar. */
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
      mainTabs.forEach(x => {
        const on = x === b;
        x.classList.toggle('active', on);
        x.setAttribute('aria-selected', on ? 'true' : 'false');
        x.tabIndex = on ? 0 : -1;
      });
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
    // Navegación de pestañas con teclado (patrón ARIA: flechas, Home y End).
    document.querySelector('.tabs').addEventListener('keydown', ev => {
      const i = mainTabs.indexOf(document.activeElement);
      if (i < 0) return;
      let j = null;
      if (ev.key === 'ArrowRight') j = (i + 1) % mainTabs.length;
      else if (ev.key === 'ArrowLeft') j = (i - 1 + mainTabs.length) % mainTabs.length;
      else if (ev.key === 'Home') j = 0;
      else if (ev.key === 'End') j = mainTabs.length - 1;
      if (j === null) return;
      ev.preventDefault();
      mainTabs[j].focus();
      mainTabs[j].click();
    });
  }

  return {
    register, renderView, renderAll, switchTab, bind,
    get activeView() { return activeView; },
  };
}
