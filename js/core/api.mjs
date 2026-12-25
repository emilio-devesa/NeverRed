/* NeverRed — contrato HTTP con el backend (A-04.1).
 * Same-origin: la API vive en el mismo servidor que sirve la carcasa, así que
 * las rutas no necesitan prefijo. La sesión viaja en una cookie HttpOnly y el
 * JavaScript nunca ve el token. */
export function createApi(getUser = () => null) {
  const api = p => p;
  /** Con la sesión abierta dice de quién es la página. La cookie es una para todas
   *  las pestañas: si en otra se entra con otra cuenta, el servidor rechaza lo que
   *  pida esta en vez de mezclar los dos libros (D-131). */
  function authHeaders(extra) {
    const user = getUser();
    return Object.assign({ 'Content-Type': 'application/json' }, user && { 'X-NeverRed-User': String(user.id) }, extra);
  }
  return { api, authHeaders };
}
