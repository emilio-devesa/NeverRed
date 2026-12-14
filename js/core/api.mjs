/* NeverRed — contrato HTTP con el backend (A-04.1).
 * Same-origin: la API vive en el mismo servidor que sirve la carcasa, así que
 * las rutas no necesitan prefijo. La sesión viaja en una cookie HttpOnly y el
 * JavaScript nunca ve el token. */
export function createApi() {
  const api = p => p;
  function authHeaders(extra) {
    return Object.assign({ 'Content-Type': 'application/json' }, extra);
  }
  return { api, authHeaders };
}
