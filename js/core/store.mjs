/* NeverRed — estado de la sesión y persistencia local (A-04.1).
 * La fuente de verdad es la base de datos; la copia local solo cubre el
 * trabajo sin conexión. Los módulos reciben este objeto explícitamente. */
import { LAST_KEY, LEAVING_KEY, OFFLINE_DAYS, STORAGE_KEY, isDemoUser } from './constants.mjs';
import { readJson } from './util.mjs';

export function createStore({ baseAccounts, newId }) {
  // Una función da el plan base en el idioma del momento (2.15.0).
  const base = () => (typeof baseAccounts === 'function' ? baseAccounts() : baseAccounts);
  const readLegacy = () => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch { return null; }
  };

  let currentUser = null;
  // Completo también antes de entrar: la vista de debajo se puede repintar (D-134).
  let state = {
    user: { name: '', currency: 'EUR' }, accounts: [], entries: [], seq: 1, budgets: {}, recurring: [], ...readLegacy(),
  };
  if (!state.accounts.length && !state.entries.length && !localStorage.getItem(STORAGE_KEY)) {
    state.accounts = base().map(a => ({ id: newId(), ...a, archived: false }));
  }

  /** Contabilidad vacía con el plan de cuentas base: cada usuario empieza de cero. */
  function freshState(name) {
    return {
      user: { name: name || '', currency: 'EUR' },
      accounts: base().map(a => ({ id: newId(), ...a, archived: false })),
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
  let copySize = 0; // longitud de la última copia que escribió esta pestaña
  // Sin «Recuérdame», la copia solo dura lo que tardan en subirse los cambios (S-61).
  const forgets = () => !!currentUser && currentUser.remember === false;
  function dropCopy() {
    copySize = 0;
    try { localStorage.removeItem(userKey()); } catch {}
  }

  // Las dos cuentas de la última vez en cada acceso rápido (U-77). Solo en este navegador y, sin
  // «Recuérdame» o en la demo, solo mientras la página siga abierta (S-61).
  let quick = null;
  const quickKey = (id = currentUser.id) => STORAGE_KEY + ':quick:' + id;
  const quickStays = () => !forgets() && !isDemoUser(currentUser);
  function quickAccounts(kind) {
    if (!quick) {
      const saved = quickStays() ? readJson(quickKey(), null) : null;
      quick = saved && typeof saved === 'object' ? saved : {};
    }
    return Array.isArray(quick[kind]) ? quick[kind] : [];
  }
  function rememberQuick(kind, ids) {
    quickAccounts(kind);
    quick[kind] = ids;
    if (quickStays()) { try { localStorage.setItem(quickKey(), JSON.stringify(quick)); } catch {} }
  }
  function forgetQuick(id) {
    quick = null;
    try { localStorage.removeItem(quickKey(id)); } catch {}
  }

  // La 2.9.1 podía dejar una copia sin dueño al caducar la sesión (S-18).
  try {
    for (const key of [':local', ':offline:local']) localStorage.removeItem(STORAGE_KEY + key);
  } catch {}

  function markOfflinePending(detail) {
    if (!currentUser) return;
    try {
      localStorage.setItem(offlineKey(), '1');
      localStorage.setItem(pendingKey(), JSON.stringify({
        owner, base: (detail && detail.base) || null, sent: (detail && detail.sent) || [], size: copySize,
      }));
    } catch {}
  }
  function pendingDetail() {
    try { return JSON.parse(localStorage.getItem(pendingKey()) || 'null'); } catch { return null; }
  }
  function hasOfflinePending() { try { return localStorage.getItem(offlineKey()) === '1'; } catch { return false; } }
  function clearOfflinePending() {
    try { localStorage.removeItem(offlineKey()); localStorage.removeItem(pendingKey()); } catch {}
    if (forgets()) dropCopy();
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
  /** Lo anotado como pendiente, si la copia local es la misma que se anotó. Otra
   *  borraría lo que le falte (D-66). */
  function notedCopy() {
    const detail = pendingDetail();
    if (!detail || !detail.size) return null;
    try { return (localStorage.getItem(userKey()) || '').length === detail.size ? detail : null; } catch { return null; }
  }
  /**
   * ¿La copia local pendiente parte de lo que tiene el servidor (`etag`, o un envío
   * de aquí con huella `theirs`)? Solo entonces se puede subir sin preguntar.
   */
  function canResume(etag, theirs) {
    const detail = notedCopy();
    return !!detail && ((!!detail.base && detail.base === etag) || (detail.sent || []).includes(theirs));
  }
  /**
   * Guarda la copia local. Sin usuario no escribe nada: no habría de quién.
   * Si no cabe se elimina la anterior: una copia atrasada sería peor que ninguna,
   * porque al volver a entrar pasaría por la buena (D-66). `synced`: es lo que ya
   * tiene el servidor, así que solo se guarda si se pidió recordar (S-61).
   */
  function persist({ synced = false } = {}) {
    if (!currentUser) return false;
    if (synced && forgets()) { dropCopy(); return true; }
    try {
      const copy = JSON.stringify(state);
      localStorage.setItem(userKey(), copy);
      copySize = copy.length;
      return true;
    } catch {
      dropCopy();
      return false;
    }
  }
  /** El servidor acaba de confirmar esta sesión (U-39). La de quien no pidió que se
   *  le recuerde no se anota y, como la cookie es una sola, borra la de antes. */
  function rememberSession() {
    if (!currentUser) return;
    if (forgets()) { forgetSession(); forgetQuick(); return; }
    const { id, name, email, admin } = currentUser;
    try { localStorage.setItem(LAST_KEY, JSON.stringify({ id, name, email, admin, at: Date.now() })); } catch {}
  }
  function forgetSession() { try { localStorage.removeItem(LAST_KEY); } catch {} }
  /** Quién puede abrir su copia sin servidor (U-39): quien entró aquí con
   *  «Recuérdame», no ha salido ni ha visto caducar su sesión, y tiene copia. */
  function offlineUser() {
    try {
      const last = JSON.parse(localStorage.getItem(LAST_KEY) || 'null');
      if (!last || !(Math.abs(Date.now() - last.at) < OFFLINE_DAYS * 86400000)) return null;
      if (!localStorage.getItem(STORAGE_KEY + ':' + last.id)) return null;
      return { id: last.id, name: last.name, email: last.email, ...(last.admin && { admin: true }), remember: true };
    } catch { return null; }
  }

  /** La sesión ha caducado: fuera las copias que ya están en el servidor (S-61).
   *  Las que tienen cambios sin subir esperan a que su usuario vuelva a entrar. */
  function dropSyncedCopies() {
    forgetSession();
    try {
      const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i));
      for (const key of keys) {
        const id = key.startsWith(STORAGE_KEY + ':') ? key.slice(STORAGE_KEY.length + 1) : '';
        if (/^\d+$/.test(id) && localStorage.getItem(STORAGE_KEY + ':offline:' + id) !== '1') localStorage.removeItem(key);
      }
    } catch {}
  }
  /** true la primera vez que la copia de este usuario no cabe en el navegador. */
  function firstMisfit() {
    const key = STORAGE_KEY + ':nofit:' + (currentUser ? currentUser.id : 'local');
    try {
      if (localStorage.getItem(key)) return false;
      localStorage.setItem(key, '1');
    } catch {}
    return true;
  }

  return {
    get state() { return state; },
    set state(next) { state = next; },
    get currentUser() { return currentUser; },
    set currentUser(user) {
      if (user?.id !== currentUser?.id) quick = null; // lo recordado es de cada usuario
      currentUser = user;
    },
    readLegacy,
    freshState,
    userKey,
    offlineKey,
    markOfflinePending,
    hasOfflinePending,
    clearOfflinePending,
    clearOwnPending,
    pendingDetail,
    notedCopy,
    cachedState,
    canResume,
    firstMisfit,
    persist,
    quickAccounts,
    rememberQuick,
    forgetQuick,
    dropSyncedCopies,
    rememberSession,
    forgetSession,
    offlineUser,
    /** Se salió sin poder avisar al servidor: allí la sesión sigue abierta (D-132). */
    get leaving() { try { return localStorage.getItem(LEAVING_KEY) === '1'; } catch { return false; } },
    set leaving(on) { try { if (on) localStorage.setItem(LEAVING_KEY, '1'); else localStorage.removeItem(LEAVING_KEY); } catch {} },
  };
}
