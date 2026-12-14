/* NeverRed — guardado, sincronización y trabajo sin conexión (A-04.1).
 * La copia local nunca se borra si hay cambios pendientes; un 409 obliga a
 * decidir explícitamente qué copia se conserva. */
export function createSync({ store, api, authHeaders, dialogs, onUnauthorized, renderAll, track }) {
  let saveTimer = null;
  let serverEtag = null;
  let conflictData = null;
  // Trabajo sin conexión: no se sube nada hasta conciliar explícitamente con el
  // servidor (al reconectar se pide confirmación antes de reemplazar sus datos).
  let offlineMode = false;
  let pendingConflict = null;
  let lastReconnectTry = 0;
  let warnedRejected = false; // evita repetir el aviso de datos rechazados

  function setSync(s) {
    const b = document.getElementById('syncBadge');
    if (!b) return;
    b.className = 'badge ' + (s === 'ok' ? 'ok' : 'bad');
    b.textContent = s === 'ok' ? '✓ sincronizado'
      : (s === 'dirty' ? '● guardando…'
      : (s === 'offline' ? '⚠ sin conexión' : '⚠ revisa sincronización'));
    b.title = s === 'ok' ? 'Datos sincronizados con la base de datos'
      : (s === 'dirty' ? 'Subiendo cambios…'
      : (s === 'offline' ? 'Sin conexión: los cambios están solo en este navegador'
      : 'Sin conexión o conflicto: tus cambios están a salvo en este navegador'));
  }

  function save() {
    store.persist();
    if (offlineMode) store.markOfflinePending();
    queueSync();
  }

  /** Sube los datos a la base de datos (con anti-rebote para no saturar la API). */
  function queueSync() {
    if (!store.currentUser) return;
    setSync(offlineMode ? 'offline' : 'dirty');
    clearTimeout(saveTimer);
    saveTimer = setTimeout(syncToServer, 800);
  }

  async function syncToServer(force) {
    if (!store.currentUser) return null;
    if (offlineMode && !force) {
      // Sin conflicto resuelto no se escribe: podría pisar la copia del servidor.
      setSync('offline');
      maybeReconnect();
      return 'offline';
    }
    try {
      const headers = authHeaders();
      if (serverEtag && !force) headers['If-Match'] = serverEtag;
      const state = store.state;
      const res = await fetch(api('/api/data'), {
        method: 'PUT', headers,
        body: JSON.stringify({
          accounts: state.accounts, entries: state.entries, seq: state.seq,
          currency: state.user.currency, budgets: state.budgets || {},
          recurring: state.recurring || [],
        }),
      });
      if (res.status === 401) {
        // Sesión caducada: la copia local es lo único que conserva los cambios
        // aún no subidos. Se marca pendiente para no borrarla al cerrar sesión.
        store.markOfflinePending();
        onUnauthorized(true);
        return false;
      }
      const data = await res.json().catch(() => ({}));
      if (res.status === 409 && data.server) {
        store.markOfflinePending(); // si recarga antes de decidir, no se pisa lo local
        conflictData = data;
        track('conflicto_409');
        showConflict('⚠️ Tus datos cambiaron en otro dispositivo o pestaña.');
        setSync('conflict');
        return false;
      }
      if (res.ok) {
        store.clearOfflinePending(); // ya no hay nada sin sincronizar
        serverEtag = res.headers.get('ETag') || data.etag || serverEtag;
        warnedRejected = false;
        setSync('ok');
        return true;
      }
      if (res.status === 400) {
        // El servidor valida IDs y forma: si rechaza, hay que decirlo (el dato
        // sigue a salvo en este navegador, pero no se está sincronizando).
        store.markOfflinePending();
        if (!warnedRejected) {
          warnedRejected = true;
          dialogs.showAlert('El servidor rechazó los datos: ' + (data.error || 'formato inválido') +
            '\n\nTus cambios siguen guardados en este navegador.', 'No se pudo sincronizar');
        }
        setSync('conflict');
        return false;
      }
      store.markOfflinePending();
      setSync('conflict');
      return false;
    } catch {
      // Fallo de red: la copia local queda protegida y se reintenta luego.
      store.markOfflinePending();
      return null;
    }
  }

  /** Muestra la barra de conflicto con un texto concreto (409 o copia offline). */
  function showConflict(text) {
    const t = document.getElementById('conflictText');
    if (t) t.textContent = text;
    document.getElementById('conflictBar').hidden = false;
  }

  function showOfflineBar() {
    const bar = document.getElementById('offlineBar');
    const txt = document.getElementById('offlineText');
    if (txt) txt.textContent = '⚠️ Sin conexión con el servidor: los cambios se guardan solo en este navegador.';
    if (bar) bar.hidden = false;
  }
  function hideOfflineBar() {
    const bar = document.getElementById('offlineBar');
    if (bar) bar.hidden = true;
  }
  function leaveOffline() {
    offlineMode = false;
    store.clearOfflinePending();
    hideOfflineBar();
  }

  /** Lee la copia del servidor; null si no hay conexión (401 cierra sesión). */
  async function fetchServerData() {
    try {
      const res = await fetch(api('/api/data'), { headers: authHeaders() });
      if (res.status === 401) { onUnauthorized(true); return null; }
      if (!res.ok) return null;
      const data = (await res.json()).data || {};
      return {
        data,
        etag: res.headers.get('ETag'),
        hasData: !!((data.accounts || []).length || (data.entries || []).length),
      };
    } catch { return null; }
  }

  /** Intento silencioso de volver a conectar mientras se trabaja sin conexión. */
  async function maybeReconnect() {
    if (!offlineMode || navigator.onLine === false) return;
    const now = Date.now();
    if (now - lastReconnectTry < 15000) return;
    lastReconnectTry = now;
    const info = await fetchServerData();
    if (!info) return; // sigue sin conexión
    serverEtag = info.etag;
    if (!info.hasData) {
      // Servidor sin datos: no hay nada que pisar, se sube sin preguntar.
      leaveOffline();
      await syncToServer(true);
      renderAll();
      return;
    }
    conflictData = { server: info.data, etag: info.etag };
    showConflict('Hay conexión, pero tu copia local se hizo sin conexión. Elige qué copia conservar.');
    setSync('conflict');
  }

  function bind() {
    document.getElementById('btnConflictReload').addEventListener('click', () => {
      if (!conflictData) return;
      const s = conflictData.server;
      const state = store.state;
      state.accounts = s.accounts || [];
      state.entries = s.entries || [];
      state.seq = s.seq || state.entries.length + 1;
      state.budgets = s.budgets || {};
      state.recurring = s.recurring || [];
      serverEtag = conflictData.etag || null;
      conflictData = null;
      document.getElementById('conflictBar').hidden = true;
      leaveOffline();
      save(); renderAll();
    });
    document.getElementById('btnConflictKeep').addEventListener('click', async () => {
      conflictData = null;
      document.getElementById('conflictBar').hidden = true;
      leaveOffline();
      await syncToServer(true); // sobrescribe con lo mío
      renderAll();
    });
    document.getElementById('btnOfflineRetry').addEventListener('click', async () => {
      lastReconnectTry = 0;
      await maybeReconnect();
      if (offlineMode) {
        const txt = document.getElementById('offlineText');
        if (txt) txt.textContent = 'Sin conexión con el servidor. Los cambios siguen guardándose solo en este navegador.';
      }
    });
    window.addEventListener('online', () => { lastReconnectTry = 0; maybeReconnect(); });
  }

  return {
    save, queueSync, syncToServer, showConflict, showOfflineBar, hideOfflineBar,
    leaveOffline, fetchServerData, maybeReconnect, setSync, bind,
    get etag() { return serverEtag; },
    set etag(v) { serverEtag = v; },
    get conflict() { return conflictData; },
    set conflict(v) { conflictData = v; },
    get offline() { return offlineMode; },
    set offline(v) { offlineMode = v; },
    get pendingConflict() { return pendingConflict; },
    set pendingConflict(v) { pendingConflict = v; },
    get lastReconnectTry() { return lastReconnectTry; },
    set lastReconnectTry(v) { lastReconnectTry = v; },
    reset() {
      clearTimeout(saveTimer);
      serverEtag = null;
      conflictData = null;
      offlineMode = false;
      pendingConflict = null;
      lastReconnectTry = 0;
      warnedRejected = false;
      hideOfflineBar();
    },
  };
}
