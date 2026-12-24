// Web de NeverRed: tema, navegación móvil y botones de copia.
(function () {
  "use strict";

  var root = document.documentElement;
  // Textos en el idioma de la página (atributos data-t-* del <html>).
  function text(key, fallback) {
    return root.getAttribute("data-t-" + key) || fallback;
  }
  var toggle = document.getElementById("theme-toggle");
  var media = window.matchMedia("(prefers-color-scheme: light)");

  function currentTheme() {
    return root.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function applyTheme(theme, persist) {
    root.setAttribute("data-theme", theme);
    if (toggle) {
      var label = theme === "dark" ? text("light", "Cambiar a tema claro")
        : text("dark", "Cambiar a tema oscuro");
      toggle.setAttribute("aria-label", label);
      toggle.setAttribute("title", label);
    }
    // Capturas: el <source> claro sigue al sistema por defecto; aquí se ajusta
    // al tema activo, para que el botón y la preferencia guardada cambien la
    // imagen. Si coinciden con el sistema, no se descarga nada de más.
    var sources = document.querySelectorAll("source[data-theme-source]");
    for (var i = 0; i < sources.length; i++) {
      sources[i].media = sources[i].getAttribute("data-theme-source") === theme ? "all" : "not all";
    }
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", theme === "dark" ? "#0b1020" : "#f6f7fb");
    }
    if (persist) {
      try {
        localStorage.setItem("theme", theme);
      } catch (error) {
        /* El almacenamiento puede no estar disponible en modo privado. */
      }
    }
  }

  applyTheme(currentTheme(), false);

  if (toggle) {
    toggle.addEventListener("click", function () {
      applyTheme(currentTheme() === "dark" ? "light" : "dark", true);
    });
  }

  if (media.addEventListener) {
    media.addEventListener("change", function (event) {
      var stored = null;
      try {
        stored = localStorage.getItem("theme");
      } catch (error) {
        stored = null;
      }
      if (!stored) {
        applyTheme(event.matches ? "light" : "dark", false);
      }
    });
  }

  var navToggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");

  function closeNav() {
    if (!nav || !navToggle) {
      return;
    }
    nav.classList.remove("is-open");
    navToggle.setAttribute("aria-expanded", "false");
  }

  if (nav && navToggle) {
    navToggle.addEventListener("click", function () {
      var open = navToggle.getAttribute("aria-expanded") !== "true";
      nav.classList.toggle("is-open", open);
      navToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });

    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) {
        closeNav();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        closeNav();
      }
    });
  }

  var header = document.querySelector(".site-header");
  function updateHeader() {
    if (header) {
      header.classList.toggle("is-scrolled", window.scrollY > 8);
    }
  }

  updateHeader();
  window.addEventListener("scroll", updateHeader, { passive: true });

  document.querySelectorAll(".copy-button").forEach(function (button) {
    button.addEventListener("click", function () {
      var target = document.getElementById(button.getAttribute("data-copy-target"));
      if (!target) {
        return;
      }

      var write = navigator.clipboard && navigator.clipboard.writeText
        ? navigator.clipboard.writeText(target.innerText)
        : Promise.reject(new Error("Clipboard unavailable"));

      write.then(function () {
        button.textContent = text("copied", "Copiado");
        button.setAttribute("data-copied", "true");
        window.setTimeout(function () {
          button.textContent = text("copy", "Copiar");
          button.removeAttribute("data-copied");
        }, 1800);
      }).catch(function () {
        button.textContent = text("select", "Selecciona el código");
        window.setTimeout(function () {
          button.textContent = text("copy", "Copiar");
        }, 1800);
      });
    });
  });
})();
