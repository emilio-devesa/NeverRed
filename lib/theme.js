/* Tema claro u oscuro.
 *
 * Por defecto sigue al sistema. Los botones con `data-theme-toggle` cambian al
 * otro tema y lo recuerdan en este navegador; si el elegido coincide con el
 * del sistema, se olvida y se vuelve a seguir al sistema (dos pulsaciones
 * deshacen la elección). Como en el panel de telemetría, el icono es el del
 * tema actual y el nombre accesible dice a cuál se cambia.
 *
 * Es un script clásico en <head>: fija `data-theme` antes del primer pintado,
 * sin parpadeo. Tras cada cambio emite el evento `neverred-theme` en
 * `document` para que los gráficos en lienzo se repinten. */
'use strict';
(function () {
  var KEY = 'neverred_theme';
  var root = document.documentElement;
  var media = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-color-scheme: light)') : null;
  var memo = ''; // por si el almacenamiento no está disponible

  function system() { return media && media.matches ? 'light' : 'dark'; }
  function chosen() {
    try {
      var v = localStorage.getItem(KEY);
      return v === 'light' || v === 'dark' ? v : '';
    } catch (e) { return memo; }
  }
  function current() { return chosen() || system(); }

  function label(theme) {
    var other = theme === 'dark' ? 'claro' : 'oscuro';
    var list = document.querySelectorAll('[data-theme-toggle]');
    for (var i = 0; i < list.length; i++) {
      list[i].setAttribute('aria-label', 'Cambiar a tema ' + other);
      list[i].title = 'Cambiar a tema ' + other;
    }
  }

  function apply() {
    var theme = current();
    root.setAttribute('data-theme', theme);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'light' ? '#ffffff' : '#0e1116');
    label(theme);
    document.dispatchEvent(new CustomEvent('neverred-theme', { detail: theme }));
  }

  function toggle() {
    var next = current() === 'dark' ? 'light' : 'dark';
    memo = next === system() ? '' : next;
    try {
      if (memo) localStorage.setItem(KEY, memo);
      else localStorage.removeItem(KEY);
    } catch (e) { /* queda en memoria */ }
    apply();
  }

  apply();
  if (media && typeof media.addEventListener === 'function') {
    media.addEventListener('change', apply);
    // El contraste alto de Windows cambia los colores de los gráficos, aunque el tema sea el mismo (U-74).
    window.matchMedia('(forced-colors: active)').addEventListener('change', apply);
  }
  // Otra pestaña ha cambiado el tema.
  window.addEventListener('storage', function (e) { if (e.key === KEY) apply(); });
  document.addEventListener('click', function (e) {
    var target = e.target && e.target.closest ? e.target.closest('[data-theme-toggle]') : null;
    if (target) toggle();
  });
  // Los botones aún no existen al ejecutarse en <head>.
  document.addEventListener('DOMContentLoaded', function () { label(current()); });
})();
