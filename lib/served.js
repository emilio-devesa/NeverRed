/* Marca la carcasa servida por HTTP(S).
 *
 * Los módulos ES no funcionan con file://, así que index.html muestra un aviso
 * salvo que este script confirme que la página viene del servidor. Es un
 * script clásico (no un módulo) para que se ejecute antes del primer pintado y
 * también cuando los módulos fallen al cargar. */
'use strict';
if (location.protocol !== 'file:') {
  document.documentElement.classList.add('served');
}
