/* NeverRed — estado de la sesión y persistencia local (A-04.1).
 * La fuente de verdad es la base de datos; la copia local solo cubre el
 * trabajo sin conexión. Los módulos reciben este objeto explícitamente. */
import { STORAGE_KEY } from './constants.mjs';

export function createStore({ baseAccounts, newId }) {
  const readLegacy = () => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch { return null; }
  };

  let currentUser = null;
  let state = readLegacy() || {
    user: { name: '', currency: 'EUR' }, accounts: [], entries: [], seq: 1,
  };
  if (!state.accounts.length && !state.entries.length && !localStorage.getItem(STORAGE_KEY)) {
    state.accounts = baseAccounts.map(a => ({ id: newId(), ...a, archived: false }));
  }

  /** Contabilidad vacía con el plan de cuentas base: cada usuario empieza de cero. */
  function freshState(name) {
    return {
      user: { name: name || '', currency: 'EUR' },
      accounts: baseAccounts.map(a => ({ id: newId(), ...a, archived: false })),
      entries: [], seq: 1, budgets: {}, recurring: [],
    };
  }

  /** Clave de caché local por usuario (la fuente de verdad es la BD vía API). */
  const userKey = () => STORAGE_KEY + ':' + (currentUser ? currentUser.id : 'local');
  const offlineKey = () => STORAGE_KEY + ':offline:' + (currentUser ? currentUser.id : 'local');
  // Detalle de lo pendiente: de qué versión del servidor parte la copia local
  // (`base`), qué envíos quedaron sin confirmar (`sent`) y qué pestaña lo anotó.
  const pendingKey = () => STORAGE_KEY + ':pending:' + (currentUser ? currentUser.id : 'local');
  const owner = newId();

  // La 2.9.1 podía dejar una copia sin dueño al caducar la sesión (S-18).
  try {
    for (const key of [':local', ':offline:local']) localStorage.removeItem(STORAGE_KEY + key);
  } catch {}

  function markOfflinePending(detail) {
    if (!currentUser) return;
    try {
      localStorage.setItem(offlineKey(), '1');
      localStorage.setItem(pendingKey(), JSON.stringify({
        owner, base: (detail && detail.base) || null, sent: (detail && detail.sent) || [],
      }));
    } catch {}
  }
  function pendingDetail() {
    try { return JSON.parse(localStorage.getItem(pendingKey()) || 'null'); } catch { return null; }
  }
  function hasOfflinePending() { try { return localStorage.getItem(offlineKey()) === '1'; } catch { return false; } }
  function clearOfflinePending() {
    try { localStorage.removeItem(offlineKey()); localStorage.removeItem(pendingKey()); } catch {}
  }
  /** Quita la marca solo si la puso esta pestaña: la de otra sigue protegida. */
  function clearOwnPending() {
    const detail = pendingDetail();
    if (!detail || detail.owner === owner) clearOfflinePending();
  }
  function cachedState() {
    try { const c = JSON.parse(localStorage.getItem(userKey()) || 'null'); return c || null; }
    catch { return null; }
  }
  /** Guarda la copia local. Sin usuario no escribe nada: no habría de quién. */
  function persist() {
    if (!currentUser) return false;
    try { localStorage.setItem(userKey(), JSON.stringify(state)); return true; }
    catch { return false; }
  }

  return {
    get state() { return state; },
    set state(next) { state = next; },
    get currentUser() { return currentUser; },
    set currentUser(user) { currentUser = user; },
    readLegacy,
    freshState,
    userKey,
    offlineKey,
    markOfflinePending,
    hasOfflinePending,
    clearOfflinePending,
    clearOwnPending,
    pendingDetail,
    cachedState,
    persist,
  };
}
