/* NeverRed — guardado, sincronización y trabajo sin conexión (A-04.1).
 * La copia local nunca se borra si hay cambios pendientes; un 409 obliga a
 * decidir explícitamente qué copia se conserva. */
import { compareLedgers, fingerprint, hasLedger, payloadOf, repairDocument, validateDocument } from './document.mjs';
import { saveBucket } from './telemetry.mjs';
import { serverText, t, tn } from '../i18n/i18n.mjs';

const DEFAULT_DELAYS = { debounce: 800, retry: 2000, retryMax: 60000, request: 60000, reconnect: 20000, again: 3000 };

export function createSync({ store, api, authHeaders, dialogs, onUnauthorized, renderAll, snapshot, track, delays }) {
  const wait = { ...DEFAULT_DELAYS, ...delays };
  let saveTimer = null;
  let retryTimer = null;
  let retries = 0;
  let serverEtag = null;
  let conflictData = null;
  // Trabajo sin conexión: no se sube nada hasta conciliar explícitamente con el
  // servidor (al reconectar se pide confirmación antes de reemplazar sus datos).
  let offlineMode = false;
  let offlineBase = null; // versión del servidor de la que parte la copia local, si se sabe
  let untouched = null;   // huella de esa copia si al empezar no tenía nada sin subir (U-39)
  let pendingConflict = null;
  let lastReconnectTry = 0;
  let reconnectTimer = null;
  let looking = false;    // se está mirando si hay algo nuevo en el servidor (N-24)
  let againTimer = null;
  let lastRejection = ''; // evita repetir el mismo aviso de datos rechazados
  let quiet = 0;          // el llamante ya explica el fallo (salir, importar)
  let persisted = true;   // ¿cupo la última copia en el navegador?

  // Un solo envío en curso (D-36). `revision` cuenta las ediciones locales y
  // `syncedRevision` es la última que el servidor confirmó: solo se da por
  // guardado cuando coinciden (D-34).
  let revision = 0;
  let syncedRevision = 0;
  let inFlight = null;
  let aborter = null;
  let session = 0;        // las respuestas de una sesión anterior se ignoran
  let sent = [];          // huellas de los envíos aún sin confirmar

  const isDirty = () => revision !== syncedRevision;
  const hasUnsaved = () => isDirty() || store.hasOfflinePending();

  let shown = ['ok'];
  function setSync(s, detail) {
    shown = [s, detail];
    const b = document.getElementById('syncBadge');
    if (!b) return;
    b.className = 'badge ' + (s === 'ok' ? 'ok' : 'bad');
    b.textContent = s === 'ok' ? t('✓ sincronizado')
      : (s === 'dirty' ? t('● guardando…')
      : (s === 'retry' ? t('⚠︎ sin guardar · reintentando')
      : (s === 'offline' ? t('⚠︎ sin conexión') : t('⚠︎ revisa sincronización'))));
    b.title = s === 'ok' ? t('Datos sincronizados con la base de datos')
      : (s === 'dirty' ? t('Subiendo cambios…')
      : (!persisted ? t('Tus cambios no caben en este navegador y aún no están en el servidor: no cierres esta página')
      : (s === 'retry' ? t('El servidor no responde: los cambios están en este navegador y se reintenta solo')
      : (s === 'offline' ? t('Sin conexión: los cambios están solo en este navegador')
      : (detail || t('Sin conexión o conflicto: tus cambios están a salvo en este navegador'))))));
  }

  /** Anota lo pendiente junto a la versión del servidor de la que parte. Sin
   *  copia local no hay nada que recuperar después: no se deja marca (D-66). */
  function markPending() {
    if (!persisted) { store.clearOfflinePending(); return; }
    // Con un conflicto sin decidir, `serverEtag` puede ser la versión del otro
    // equipo: anotarla haría que al recargar se pisara sin preguntar (D-81).
    const base = conflictData || pendingConflict ? null : offlineMode ? offlineBase : serverEtag;
    store.markOfflinePending({ base, sent });
  }

  /** Copia en el navegador; si no cabe se dice, una sola vez por usuario. */
  function keepCopy() {
    persisted = store.persist();
    if (persisted || !store.currentUser || !store.firstMisfit()) return;
    dialogs.showAlert(t('Tu contabilidad ya no cabe en el almacenamiento de este navegador (o no permite usarlo).\n\n') +
      t('Se sigue guardando en el servidor, pero aquí no podrás trabajar sin conexión. Antes de cerrar o recargar, ') +
      t('espera a ver «✓ sincronizado» en la cabecera.'), t('Sin copia en este navegador'));
  }

  function save() {
    keepCopy();
    revision++;
    markPending();
    queueSync();
  }

  /** Sube los datos a la base de datos (con anti-rebote para no saturar la API). */
  function queueSync() {
    if (!store.currentUser) return;
    if (conflictData) { setSync('conflict'); return; }
    setSync(offlineMode ? 'offline' : 'dirty');
    clearTimeout(saveTimer);
    // Sin copia local, cada instante de espera es un cambio que se puede perder.
    saveTimer = setTimeout(syncToServer, persisted ? wait.debounce : 0);
  }

  function stopTimers() {
    clearTimeout(saveTimer);
    clearTimeout(retryTimer);
  }

  function scheduleRetry() {
    setSync('retry');
    clearTimeout(retryTimer);
    retryTimer = setTimeout(syncToServer, Math.min(wait.retryMax, wait.retry * 2 ** retries));
    retries++;
  }

  /** Ejecuta `task` como único envío en curso. */
  function exclusive(task) {
    const run = Promise.resolve().then(task).finally(() => { if (inFlight === run) inFlight = null; });
    inFlight = run;
    return run;
  }

  /** Un PUT, con su registro de uso: el tramo de tiempo si se guardó y la
   *  clase de fallo si no (nunca el mensaje). Un 409 ya cuenta aparte. */
  async function put(body) {
    const started = Date.now();
    const res = await putOnce(body);
    if (res.kind === 'ok') track(saveBucket(Date.now() - started));
    else if (res.kind === 'network') track(res.status ? 'guardado_error_servidor' : 'guardado_error_red');
    else if (res.kind === 'rejected') track(res.unreadable ? 'datos_ilegibles' : 'guardado_rechazado');
    return res;
  }

  /** Un PUT. Resultado: ok | conflict | rejected | unauthorized | network | stale. */
  async function putOnce(body) {
    const mySession = session;
    const headers = authHeaders();
    if (serverEtag) headers['If-Match'] = serverEtag;
    aborter = new AbortController();
    const myAborter = aborter;
    const timer = setTimeout(() => myAborter.abort(), wait.request);
    try {
      const res = await fetch(api('/api/data'), {
        method: 'PUT', headers, body, signal: myAborter.signal,
      });
      const data = await res.json().catch(() => ({}));
      if (mySession !== session) return { kind: 'stale' };
      if (res.ok) return { kind: 'ok', etag: data.etag || res.headers.get('ETag') };
      if (res.status === 401) return { kind: 'unauthorized' };
      if (res.status === 409 && data.server) return { kind: 'conflict', data };
      // Un fallo pasajero del servidor se reintenta; un rechazo, no.
      if ((res.status >= 500 && data.code !== 'data_unreadable') || res.status === 429) return { kind: 'network', status: res.status };
      return { kind: 'rejected', status: res.status, error: serverText(data), unreadable: data.code === 'data_unreadable' };
    } catch {
      return { kind: mySession === session ? 'network' : 'stale' };
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Envía el documento. Si el servidor guarda una copia que salió de aquí y
   * cuya respuesta se perdió, no es un conflicto: se adopta su ETag.
   */
  async function send(payload) {
    // Se congela aquí: el estado puede cambiar mientras se espera respuesta.
    const mark = fingerprint(payload);
    const body = JSON.stringify(payload);
    for (let attempt = 0; ; attempt++) {
      const before = sent;
      sent = [...sent.filter(f => f !== mark), mark].slice(-20);
      markPending();
      const res = await put(body);
      if (res.kind === 'conflict') {
        const theirs = fingerprint(res.data.server);
        if (theirs === mark) return { kind: 'ok', etag: res.data.etag };
        if (before.includes(theirs) && attempt < 3) { serverEtag = res.data.etag; continue; }
      }
      // Un envío rechazado no llegó a guardarse: no hay respuesta que reconocer.
      if (res.kind === 'conflict' || res.kind === 'rejected') sent = before;
      return res;
    }
  }

  function confirmed(etag, sentRevision) {
    serverEtag = etag || serverEtag;
    sent = [];
    retries = 0;
    lastRejection = '';
    syncedRevision = sentRevision;
    if (isDirty()) markPending();
    else store.clearOwnPending();
  }

  function enterConflict(data, say = () => t('⚠︎ Tus datos cambiaron en otro dispositivo o pestaña.')) {
    markPending(); // si recarga antes de decidir, no se pisa lo local
    conflictData = data;
    track('conflicto_409');
    showConflict(say);
    setSync('conflict');
  }

  function explainRejection(payload, res) {
    const reason = validateDocument(payload) || res.error || t('formato inválido');
    setSync('conflict', t('Sin guardar en el servidor. ') + reason);
    if (quiet || reason === lastRejection) return reason;
    lastRejection = reason;
    dialogs.showAlert(t('El servidor rechazó los datos: ') + reason +
      t('\n\nMientras no se corrija, no se guardará ningún cambio en el servidor. ') +
      (persisted ? t('Tus cambios siguen guardados en este navegador.')
        : t('Tus cambios solo están en esta página: no la cierres. Puedes exportar una copia.')), t('No se pudo sincronizar'));
    return reason;
  }

  /** Envía hasta que el servidor tenga la última revisión. Devuelve true,
   *  false (conflicto o rechazo) o null (sin red: se reintenta solo). */
  async function drain() {
    for (;;) {
      if (!store.currentUser) return null;
      const sending = revision;
      const payload = payloadOf(store.state);
      const res = await send(payload);
      if (res.kind === 'stale') return null;
      if (res.kind === 'ok') {
        confirmed(res.etag, sending);
        if (isDirty()) continue;
        stopTimers();
        setSync('ok');
        return true;
      }
      markPending();
      if (res.kind === 'unauthorized') {
        // Sesión caducada: la copia local es lo único que conserva los cambios
        // aún no subidos; la marca impide borrarla al cerrar sesión.
        const lost = !persisted;
        onUnauthorized(true);
        if (lost) {
          dialogs.showAlert(t('Tu sesión ha caducado y el último cambio no se pudo guardar, porque tu contabilidad no cabe en este navegador. Vuelve a entrar y repítelo.'), t('Cambio sin guardar'));
        }
        return false;
      }
      if (res.kind === 'network') { scheduleRetry(); return null; }
      retries = 0;
      if (res.kind === 'conflict') { enterConflict(res.data); return false; }
      explainRejection(payload, res);
      return false;
    }
  }

  async function syncToServer() {
    if (!store.currentUser) return null;
    if (offlineMode) {
      // Sin conflicto resuelto no se escribe: podría pisar la copia del servidor.
      setSync('offline');
      maybeReconnect();
      return 'offline';
    }
    if (conflictData) { setSync('conflict'); return false; }
    stopTimers();
    // El envío en curso recoge también las ediciones posteriores.
    return inFlight || exclusive(drain);
  }

  /** Termina de guardar antes de una acción que podría perder cambios.
   *  Devuelve true si no queda nada pendiente. */
  async function flush({ timeout = 10000 } = {}) {
    if (isDirty() && !offlineMode) {
      quiet++;
      let timer;
      try {
        await Promise.race([syncToServer(), new Promise(r => { timer = setTimeout(r, timeout); })]);
      } finally { clearTimeout(timer); quiet--; }
    }
    return !hasUnsaved();
  }

  /** Espera a que no haya ningún envío en marcha ni programado. */
  async function settle() {
    stopTimers();
    while (inFlight) await inFlight;
    stopTimers();
  }

  /**
   * Sustituye la contabilidad completa (importar). El servidor decide antes de
   * tocar el estado local: si rechaza el documento, no ha cambiado nada (D-38).
   * Con `ok`, quien llama adopta el documento y llama a `markSynced()`.
   */
  async function replace(doc) {
    if (offlineMode) return { kind: 'offline' };
    await settle();
    if (!store.currentUser) return { kind: 'stale' };
    if (conflictData) return { kind: 'conflict' };
    const mySession = session;
    return exclusive(async () => {
      const editing = revision;
      const res = await send(doc);
      if (res.kind === 'stale' || mySession !== session) return { kind: 'stale' };
      if (res.kind === 'unauthorized') { onUnauthorized(true); return res; }
      if (res.kind === 'ok' || res.kind === 'network') {
        if (revision !== editing) {
          // Se editó mientras se importaba: ninguna de las dos copias se descarta sola.
          enterConflict({ server: doc, etag: res.etag || serverEtag },
            () => t('Has hecho cambios mientras se importaba el archivo. Elige qué copia conservar.'));
          return { kind: 'conflict' };
        }
        serverEtag = res.etag || serverEtag;
      } else if (res.kind === 'conflict') {
        enterConflict(res.data);
      } else if (res.kind === 'rejected') {
        // `send` anotó el intento; si no había nada pendiente, se retira.
        if (isDirty()) { markPending(); queueSync(); } else store.clearOwnPending();
      }
      return res;
    });
  }

  /** El estado en memoria es exactamente el del servidor. */
  function markSynced() {
    stopTimers();
    sent = [];
    retries = 0;
    lastRejection = '';
    syncedRevision = revision;
    store.clearOfflinePending();
    setSync('ok');
  }

  /** Retoma cambios pendientes de una carga anterior de la página. */
  function resume(detail) {
    sent = (detail && detail.sent) || [];
    revision++;
    persisted = store.persist();
    markPending();
    queueSync();
  }

  /** Último intento al cerrar o recargar: si no llega, la copia local queda
   *  marcada y se sube en la siguiente carga. */
  function sendOnExit() {
    if (!store.currentUser || offlineMode || conflictData || !isDirty() || !serverEtag) return;
    const payload = payloadOf(store.state);
    sent = [...sent, fingerprint(payload)].slice(-20);
    markPending();
    try {
      fetch(api('/api/data'), {
        method: 'PUT', headers: authHeaders({ 'If-Match': serverEtag }),
        body: JSON.stringify(payload), keepalive: true,
      }).catch(() => {}); // el navegador limita el tamaño con keepalive
    } catch {}
  }

  /** En qué cambian las dos copias: sin ello se elegía a ciegas (D-103). */
  function differences(server) {
    const { here, there, changed, other } = compareLedgers(payloadOf(store.state), server);
    const parts = [
      here && tn(here, 'Solo en este navegador: {n} asiento.', 'Solo en este navegador: {n} asientos.'),
      there && tn(there, 'Solo en el servidor: {n} asiento.', 'Solo en el servidor: {n} asientos.'),
      changed && tn(changed, 'Distinto en cada copia: {n} asiento.', 'Distintos en cada copia: {n} asientos.'),
      other && t('Cambian las cuentas, los presupuestos, las plantillas o la divisa.'),
    ].filter(Boolean);
    return [...parts, t('La copia que descartes quedará en «Historial».')].join(' ');
  }

  /** Muestra la barra de conflicto con un texto concreto (409 o copia offline).
   *  Un servidor sin nada tiene el suyo: se pudo borrar todo desde otro equipo. */
  let sayConflict = null; // una función: si cambia el idioma, el texto se vuelve a pedir (U-83)
  function showConflict(say) {
    sayConflict = say;
    const el = document.getElementById('conflictText');
    if (el) {
      const empty = conflictData && !hasLedger(conflictData.server);
      el.textContent = empty
        ? t('⚠︎ En el servidor no hay ninguna contabilidad tuya: puede que la borraras desde otro dispositivo. Elige qué copia conservar.')
        : say() + (conflictData ? ' ' + differences(conflictData.server) : '');
    }
    document.getElementById('conflictBar').hidden = false;
  }

  function showOfflineBar() {
    const bar = document.getElementById('offlineBar');
    const txt = document.getElementById('offlineText');
    if (txt) txt.textContent = t('⚠︎ Sin conexión con el servidor: los cambios se guardan solo en este navegador.');
    if (bar) bar.hidden = false;
  }
  function hideOfflineBar() {
    const bar = document.getElementById('offlineBar');
    if (bar) bar.hidden = true;
  }
  function leaveOffline() {
    // La marca de pendiente se conserva hasta que el servidor confirme.
    offlineMode = false;
    offlineBase = untouched = null;
    clearInterval(reconnectTimer);
    hideOfflineBar();
  }

  /** Empieza a trabajar con la copia de este navegador, ya puesta en el estado. Se
   *  recuerda de qué versión parte: si al volver el servidor sigue en ella, lo que
   *  se haya cambiado aquí se sube sin preguntar (U-39). */
  function startOffline() {
    const detail = store.hasOfflinePending() ? store.notedCopy() || {} : null;
    offlineMode = true;
    serverEtag = null;
    offlineBase = (detail && detail.base) || null;
    untouched = detail ? null : fingerprint(payloadOf(store.state));
    sent = detail ? detail.sent || [] : [untouched];
    clearInterval(reconnectTimer);
    reconnectTimer = setInterval(() => { lastReconnectTry = 0; lookForServer(); }, wait.reconnect);
  }

  /** Mira si ha vuelto el servidor. El sistema solo avisa cuando vuelve la red, y puede
   *  que lo parado fuera el servidor (U-88). Si nadie mira o hay algo a medias, se deja
   *  para después: una sesión caducada cerraría el diálogo con lo que se esté escribiendo. */
  function lookForServer() {
    if (conflictData || document.visibilityState === 'hidden' || dialogOpen()) return;
    maybeReconnect();
  }
  const dialogOpen = () => !!document.querySelector('.modal-backdrop:not([hidden])');

  /** Trae lo que se haya cambiado en otra pestaña o en otro dispositivo (N-24). Hasta ahora
   *  se seguía viendo lo de antes y, al editar, había que elegir entre dos copias. Solo si
   *  aquí no hay nada a medias. Sin cambios, el servidor contesta 304 sin leer el libro. */
  async function lookForChanges() {
    const from = serverEtag, mySession = session;
    // Un límite de presupuesto a medio escribir se perdería al repintar.
    const free = () => store.currentUser && mySession === session && from && serverEtag === from && !offlineMode && !conflictData &&
      !inFlight && !hasUnsaved() && document.visibilityState !== 'hidden' && !dialogOpen() && !document.activeElement?.dataset?.budget;
    if (looking || !free()) return;
    looking = true;
    const info = await fetchServerData(from);
    looking = false;
    if (!info || info.etag === from || !free()) return;
    // Pudo borrarse todo desde otro equipo: vaciar esto sin preguntar asustaría (D-97).
    if (!hasLedger(info.data)) { enterConflict({ server: info.data, etag: info.etag }); return; }
    if (adopt(info.data, info.etag)) save(); // venía de una versión anterior y se ha corregido
    else { persisted = store.persist({ synced: true }); markSynced(); }
    renderAll();
  }

  /** Al volver a la pestaña. Se mira otra vez poco después: la red de un móvil que se acaba de
   *  desbloquear tarda, y otra pestaña puede estar terminando de guardar. */
  function onReturn() {
    lookForServer();
    lookForChanges();
    clearTimeout(againTimer);
    againTimer = setTimeout(lookForChanges, wait.again);
  }

  /** Pone en el estado la contabilidad del servidor en lugar de la de aquí. Devuelve si ha
   *  habido que corregir algo. */
  function adopt(server, etag) {
    const notes = [];
    const s = hasLedger(server) ? repairDocument(server, notes) : store.freshState('');
    const state = store.state;
    state.accounts = s.accounts || [];
    state.entries = s.entries || [];
    state.seq = s.seq || state.entries.length + 1;
    state.budgets = s.budgets || {};
    state.recurring = s.recurring || [];
    if (s.currency) state.user.currency = s.currency; // si no, se guardaría la de aquí (D-50)
    serverEtag = etag || null;
    return notes.length > 0;
  }

  /** Lo mismo cuando se ha elegido, o tras trabajar sin conexión. */
  function takeServer(server, etag) {
    adopt(server, etag);
    conflictData = null;
    document.getElementById('conflictBar').hidden = true;
    leaveOffline();
    save(); renderAll();
  }

  /** Lee la copia del servidor; null si no hay conexión (401 cierra sesión) o si sigue siendo
   *  la versión `known`. */
  async function fetchServerData(known) {
    try {
      const res = await fetch(api('/api/data'), { headers: authHeaders(known ? { 'If-None-Match': known } : {}) });
      if (res.status === 401) { onUnauthorized(true); return null; }
      if (!res.ok) return null;
      const body = await res.json();
      return { data: body.data || {}, etag: body.etag || res.headers.get('ETag') };
    } catch { return null; }
  }

  /** Intento silencioso de volver a conectar mientras se trabaja sin conexión. */
  async function maybeReconnect() {
    if (!offlineMode || navigator.onLine === false) return;
    const now = Date.now();
    if (now - lastReconnectTry < 15000) return;
    lastReconnectTry = now;
    const info = await fetchServerData();
    if (!info || !offlineMode) return; // sigue sin conexión (o ya no hace falta)
    // Solo se pregunta si hay algo que elegir (U-39). Si el servidor no tiene nada,
    // siempre: puede haberse borrado desde otro equipo, y subir esta copia
    // desharía el borrado (D-97).
    if (hasLedger(info.data)) {
      const mine = fingerprint(payloadOf(store.state)), theirs = fingerprint(info.data);
      if (mine === theirs) { serverEtag = info.etag; leaveOffline(); markSynced(); return; }
      if ((offlineBase && offlineBase === info.etag) || (mine !== untouched && sent.includes(theirs))) {
        serverEtag = info.etag;
        leaveOffline();
        resume({ sent });
        return;
      }
      // Aquí no se ha cambiado nada: vale lo del servidor. Con un diálogo abierto
      // no se cambia el libro por debajo.
      if (mine === untouched && !dialogOpen()) {
        takeServer(info.data, info.etag);
        return;
      }
    }
    serverEtag = info.etag;
    markPending();
    conflictData = { server: info.data, etag: info.etag };
    showConflict(() => t('Hay conexión, pero tu copia local se hizo sin conexión. Elige qué copia conservar.'));
    setSync('conflict');
  }

  function bind() {
    let deciding = false; // un doble clic dejaría dos copias en el historial
    document.getElementById('btnConflictReload').addEventListener('click', async () => {
      const chosen = conflictData;
      if (!chosen || deciding) return;
      const empty = !hasLedger(chosen.server);
      if (empty) {
        // Aquí recargar es descartar el libro entero: se confirma (D-97).
        const sure = await dialogs.showConfirm(t('El servidor no tiene ninguna contabilidad: se descartará la copia de este navegador y empezarás con un libro vacío. Si no la borraste tú, cancela y elige «Mantener los míos».'), {
          title: t('Recargar esos datos'), ok: t('Empezar de cero'),
        });
        if (!sure || conflictData !== chosen) return;
      } else {
        // Lo de aquí solo está aquí: pasa antes al historial, como lo del
        // servidor con «Mantener los míos» (D-103).
        const copied = revision;
        deciding = true;
        const failure = await snapshot('conflict', payloadOf(store.state));
        deciding = false;
        // La sesión ha caducado o se ha editado entretanto: no se descarta nada.
        if (conflictData !== chosen || revision !== copied) return;
        if (failure && (!await dialogs.showConfirm(t('No se ha podido guardar en el historial la copia de este navegador. Si sigues, sus cambios se perderán. Si los necesitas, cancela y expórtalos antes.'), {
          title: t('Recargar esos datos'), ok: t('Recargar y perderlos'),
        }) || conflictData !== chosen)) return;
      }
      takeServer(chosen.server, chosen.etag);
    });
    document.getElementById('btnConflictKeep').addEventListener('click', async () => {
      const chosen = conflictData;
      if (!chosen || deciding) return;
      // Lo del servidor pasa antes al historial, aunque ya haya copia de esa
      // hora (D-98). Si no se puede guardar, no se pisa nada.
      deciding = true;
      const failure = await snapshot('conflict');
      deciding = false;
      if (conflictData !== chosen) return; // la sesión ha caducado entretanto
      if (failure) {
        dialogs.showAlert(t('No se ha podido guardar antes una copia de lo que hay en el servidor, así que no se ha sobrescrito nada. Tus cambios siguen en este navegador: inténtalo de nuevo.'), t('Mantener los míos'));
        return;
      }
      // Se sobrescribe exactamente la copia que se ha mostrado: si vuelve a
      // cambiar entretanto, se pregunta otra vez.
      serverEtag = conflictData.etag || null;
      conflictData = null;
      document.getElementById('conflictBar').hidden = true;
      leaveOffline();
      revision++;
      markPending();
      await syncToServer();
      renderAll();
    });
    document.getElementById('btnOfflineRetry').addEventListener('click', async () => {
      lastReconnectTry = 0;
      await maybeReconnect();
      if (offlineMode) {
        const txt = document.getElementById('offlineText');
        if (txt) txt.textContent = t('Sin conexión con el servidor. Los cambios siguen guardándose solo en este navegador.');
      }
    });
    window.addEventListener('online', () => {
      lastReconnectTry = 0;
      maybeReconnect();
      if (isDirty() && !offlineMode) { retries = 0; syncToServer(); }
    });
    document.addEventListener('visibilitychange', onReturn);
    window.addEventListener('pagehide', sendOnExit);
    window.addEventListener('beforeunload', ev => {
      // Solo si la copia local no cupo en el navegador: cerrar perdería datos.
      if (store.currentUser && isDirty() && !persisted) ev.preventDefault();
      // Safari cierra la pestaña sin llegar a «pagehide». Con un envío en marcha, no: si la
      // página sigue abierta, los dos se cruzarían y parecería un conflicto.
      else if (!inFlight) sendOnExit();
    });
  }

  return {
    save, queueSync, syncToServer, showConflict, showOfflineBar, hideOfflineBar,
    startOffline, leaveOffline, fetchServerData, maybeReconnect, setSync, bind,
    flush, settle, replace, markSynced, resume, hasUnsaved,
    /** Pinta el indicador según lo que de verdad está confirmado. */
    refreshBadge() { setSync(offlineMode ? 'offline' : (hasUnsaved() ? 'dirty' : 'ok')); },
    /** Lo que ya decían el indicador y los avisos, en el idioma de ahora. */
    repaint() {
      setSync(...shown);
      if (offlineMode) showOfflineBar();
      if (conflictData) showConflict(sayConflict);
    },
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
      session++;
      stopTimers();
      clearTimeout(againTimer);
      clearInterval(reconnectTimer);
      if (aborter) aborter.abort();
      inFlight = null;
      sent = [];
      retries = 0;
      revision = syncedRevision = 0;
      persisted = true;
      serverEtag = null;
      conflictData = null;
      offlineMode = false;
      offlineBase = untouched = null;
      pendingConflict = null;
      lastReconnectTry = 0;
      lastRejection = '';
      hideOfflineBar();
    },
  };
}
