/* Punto de entrada ESM de NeverRed (A-04.0).
 *
 * De momento solo carga el monolito app.js, que se evalúa como módulo. La
 * extracción por módulos (store, api, vistas…) llega en A-04.1; hasta
 * entonces este archivo es el único punto de arranque y app.js conserva todo
 * el estado y los listeners. */
import '../app.js';
