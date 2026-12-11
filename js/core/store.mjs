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

  function markOfflinePending() { try { localStorage.setItem(offlineKey(), '1'); } catch {} }
  function hasOfflinePending() { try { return localStorage.getItem(offlineKey()) === '1'; } catch { return false; } }
  function clearOfflinePending() { try { localStorage.removeItem(offlineKey()); } catch {} }
  function cachedState() {
    try { const c = JSON.parse(localStorage.getItem(userKey()) || 'null'); return c || null; }
    catch { return null; }
  }
  function persist() {
    try { localStorage.setItem(userKey(), JSON.stringify(state)); } catch {}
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
    cachedState,
    persist,
  };
}
