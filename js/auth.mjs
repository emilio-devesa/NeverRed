/* NeverRed — autenticación, usuarios conocidos y ciclo de sesión (A-04.1).
 * La cookie HttpOnly manda: el JavaScript nunca guarda ni envía el token. */
import { NR } from './core/nr.mjs';
import { KNOWN_KEY, STORAGE_KEY, isDemoUser } from './core/constants.mjs';
import { fingerprint, hasLedger, payloadOf, repairDocument, validateDocument } from './core/document.mjs';
import { currencyOptions, personName } from './core/format.mjs';
import { bindShowPassword, createOnce, esc, hidePasswords, readJson, setFieldError } from './core/util.mjs';
import { loadBucket } from './core/telemetry.mjs';
import { currentLang, t, tn } from './i18n/i18n.mjs';
import { selectTab, tabKeys } from './ui/nav.mjs';

export function createAuth(ctx) {
  const authOverlay = ctx.dialogs.authOverlay;
  const authNote = document.getElementById('authBackendNote');
  const authForms = document.getElementById('authForms');
  const authTabs = [document.getElementById('tabLogin'), document.getElementById('tabRegister')];
  const codeForm = document.getElementById('codeForm');
  const codeInput = document.getElementById('codeInput');
  const termsBox = document.getElementById('termsBox');
  const resetModal = document.getElementById('resetModal');
  const welcomeModal = document.getElementById('welcomeModal');

  const once = createOnce(); // uno para todas las formas de entrar
  const onceReset = createOnce();
  let quickUser = null;
  let second = null; // { ticket, remember, errEl, recovery }: falta el código para entrar (N-10)
  let firstEntry = false; // usuario sin nada guardado: solo entonces hay bienvenida (U-08)
  let repaired = []; // correcciones hechas al cargar, para avisar (D-63)
  let damaged = null; // detalle del 500 `data_unreadable` (D-37)
  let loadStarted = 0; // inicio de la carga del libro, para su tramo de tiempo
  let resetToken = null;
  let verifyToken = null; // enlace para confirmar el correo (S-44)
  let emailFirst = false; // el servidor confirma el correo antes de crear la cuenta
  let signup = null; // { token, email } del enlace ya abierto (S-51)
  // Tras `#` el token no llega al servidor (S-26). `?reset=` es la forma de los
  // correos enviados por la 2.9.2; se acepta mientras puedan seguir vigentes.
  try {
    resetToken = new URLSearchParams(location.hash.slice(1)).get('reset')
      || new URLSearchParams(location.search).get('reset');
  } catch { resetToken = null; }
  try { verifyToken = new URLSearchParams(location.hash.slice(1)).get('verify'); } catch { verifyToken = null; }
  let demoAllowed = true;
  let termsVersion = 0; // condiciones que exige este servidor (S-49); 0 = ninguna

  function setAuthTab(which) {
    const reg = which === 'register';
    selectTab(authTabs, authTabs[reg ? 1 : 0]);
    document.getElementById('panelRegister').hidden = !reg;
    document.getElementById('panelLogin').hidden = reg;
  }

  /** Lo que se ve en la tarjeta de acceso: una sola de sus partes. Las condiciones salían
   *  debajo del formulario del código, que ya no servía (U-89). */
  function showPart(part) {
    for (const el of [authForms, codeForm, termsBox]) el.hidden = el !== part;
  }

  /** Acceso con sus formularios. Al abrir la página no se enseñan hasta saber si ya
   *  hay sesión: a quien la tiene le parpadeaban en cada visita (U-48). */
  function showForms() {
    ctx.openModal(authOverlay);
    authOverlay.classList.remove('booting');
    second = null;
    showPart(authForms);
    focusAuth();
  }

  /** Qué se puede hacer en la pantalla de acceso. */
  function invite() {
    authNote.textContent = document.getElementById('tabRegister').hidden
      ? t('Inicia sesión con tu correo y tu contraseña.')
      : t('Inicia sesión o, si es tu primera vez, crea una cuenta en «Registrarse».');
  }

  /** Campos del registro. Si el servidor confirma el correo hay dos pasos
   *  (S-51): primero solo el correo y, con el enlace abierto, todo lo demás. Así
   *  la contraseña y las condiciones las pone quien tiene el buzón. */
  function paintSignup() {
    const asking = emailFirst && !signup;
    const shown = { regName: !asking, regPassword: !asking, regTerms: !asking && termsVersion > 0 };
    for (const [id, on] of Object.entries(shown)) {
      document.getElementById(id + 'Row').hidden = !on;
      document.getElementById(id).disabled = !on; // oculto y obligatorio, impediría enviar
    }
    const email = document.getElementById('regEmail');
    email.readOnly = !!signup;
    if (signup) email.value = signup.email;
    const hint = document.getElementById('regHint');
    hint.hidden = !emailFirst;
    hint.textContent = asking ? t('Te enviaremos un enlace para elegir tu contraseña y crear la cuenta.')
      : signup ? t('Elige tu nombre y tu contraseña para terminar de crear la cuenta.') : '';
    document.getElementById('btnRegister').textContent = asking ? t('Enviar enlace') : t('Crear cuenta y entrar');
  }

  /** Primer campo útil del acceso (rápido si hay usuario recordado). */
  function focusAuth() {
    const quick = document.getElementById('quickLogin');
    const target = quick && !quick.hidden
      ? document.getElementById('quickPassword')
      : document.getElementById('loginEmail');
    if (target) target.focus();
  }

  function knownUsers() { return readJson(KNOWN_KEY, []); }
  /** Botón «Tu cuenta» de la cabecera: el nombre (o el correo si no hay) y,
   *  dentro del menú, el correo. La demo tiene un correo interno aleatorio
   *  que no dice nada al visitante. */
  function paintAccount(user) {
    const demo = user && isDemoUser(user);
    document.getElementById('accountName').textContent = !user ? '' : demo ? t('Demo temporal') : (user.name ? personName(user.name) : user.email);
    document.getElementById('userEmail').textContent = !user ? '' : demo ? t('Cuenta temporal de demostración') : user.email;
    document.getElementById('btnFactor').hidden = !!demo; // sin contraseña no hay nada que proteger
    document.getElementById('btnEmail').hidden = !!demo;
    const admin = !!(user && user.admin);
    document.getElementById('btnAdmin').hidden = !admin;
    // Vale para todo el equipo: los demás ven cómo está y por qué no pueden cambiarlo (S-79).
    document.getElementById('updatesToggle').disabled = !admin;
    document.getElementById('updatesWhy').hidden = admin || typeof ctx.server.updates !== 'boolean';
    document.getElementById('btnCopies').hidden = !(admin && ctx.server.copies);
  }

  function rememberKnown(user) {
    if (isDemoUser(user)) return; // la demo es temporal: no se recuerda
    try {
      // Por el correo y por la cuenta: puede haber cambiado de correo (N-12).
      const list = knownUsers().filter(u => u.email !== user.email && u.id !== user.id);
      // Sin «Recuérdame» no se guarda, y si ya estaba se quita (S-61).
      if (ctx.currentUser.remember !== false) list.unshift({ id: user.id, name: user.name, email: user.email });
      localStorage.setItem(KNOWN_KEY, JSON.stringify(list.slice(0, 8)));
    } catch {}
  }
  /** Olvida a alguien en este navegador: su acceso rápido y las cuentas que usó la última vez. */
  function forgetUser({ id, email }) {
    ctx.store.forgetQuick(id);
    try { localStorage.setItem(KNOWN_KEY, JSON.stringify(knownUsers().filter(u => u.email !== email))); } catch {}
  }
  function avatarSrc(name) {
    const ch = String(name || '?').trim().toLowerCase().normalize('NFC')[0] || '?';
    const file = /[a-zñ]/.test(ch) ? encodeURIComponent(ch) : 'default';
    return `assets/avatars/${file}.svg`;
  }
  function maskEmail(email) {
    const parts = String(email).split('@');
    if (parts.length !== 2) return email;
    return parts[0].slice(0, 3) + '***@' + parts[1];
  }
  function demoRow() {
    return `
      <div class="acc-row">
        <img class="avatar" src="${avatarSrc('Demo')}" alt="${t('Avatar demo')}" />
        <button class="btn ghost known-row" data-demo="1" type="button">
          <span class="who">${t('Probar la demo')}<small>${t('datos de prueba solo para ti · se borran en unas horas')}</small></span>
        </button>
      </div>`;
  }
  function renderKnown() {
    const list = knownUsers().filter(u => !isDemoUser(u)).map(u => ({ ...u, name: personName(u.name) }));
    const rows = list.map(u => `
      <div class="acc-row">
        <img class="avatar" src="${avatarSrc(u.name)}" alt="${esc(t('Avatar de {name}', { name: u.name }))}" />
        <button class="btn ghost known-row" data-known="${esc(u.email)}" type="button">
          <span class="who">${esc(u.name)}<small>${esc(maskEmail(u.email))}</small></span>
        </button>
        <button class="btn ghost small known-forget" data-forget="${esc(u.email)}" type="button" title="${t('Olvidar en este navegador')}" aria-label="${esc(t('Olvidar a {name} en este navegador', { name: u.name }))}">✕</button>
      </div>`).join('');
    document.getElementById('knownBox').hidden = !!(quickUser || signup);
    document.getElementById('knownList').innerHTML = rows + (demoAllowed ? demoRow() : ''); // Demo siempre el último
  }

  async function enterDemo() {
    authNote.textContent = t('Preparando datos de prueba…');
    try {
      const res = await fetch(ctx.api('/api/demo'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lang: currentLang() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.token) {
        authNote.textContent = t(data.error) || t('No se pudo preparar la demo.');
        return;
      }
      await startSession(data.user); // hasta que se abre, otro clic pediría otra
    } catch {
      authNote.textContent =
        t('Sin conexión con el servidor. Si usas la app de escritorio, vuelve a abrir NeverRed; si la arrancas a mano: python3 backend/server.py');
    }
  }

  function openQuick(u) {
    quickUser = u;
    const name = personName(u.name);
    document.getElementById('knownBox').hidden = true;
    document.getElementById('authTabsWrap').hidden = true;
    document.getElementById('quickLogin').hidden = false;
    document.getElementById('quickAvatar').src = avatarSrc(name);
    document.getElementById('quickAvatar').alt = t('Avatar de {name}', { name });
    document.getElementById('quickName').textContent = name;
    document.getElementById('quickEmail').textContent = maskEmail(u.email);
    document.getElementById('quickPassword').value = '';
    setFieldError(document.getElementById('quickError'), '');
    document.getElementById('quickPassword').focus();
  }
  function closeQuick() {
    quickUser = null;
    document.getElementById('quickLogin').hidden = true;
    document.getElementById('authTabsWrap').hidden = false;
    renderKnown();
  }

  /** Envía un formulario de acceso. */
  function sendForm(form, endpoint, payload, errEl) {
    once(form.querySelector('[type="submit"]'), () => handleAuth(endpoint, payload, errEl), form);
  }

  async function handleAuth(endpoint, payload, errEl) {
    setFieldError(errEl, '');
    let res;
    try {
      res = await fetch(ctx.api(endpoint), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
    } catch {
      setFieldError(errEl,
        t('Sin conexión con el servidor. Si usas la app de escritorio, vuelve a abrir NeverRed; si la arrancas a mano: python3 backend/server.py'));
      return;
    }
    let data = {};
    try { data = await res.json(); } catch {}
    if (!res.ok) {
      if (data.ticket) { askCode({ ticket: data.ticket, remember: payload.remember, errEl }); return; }
      // El enlace ha caducado mientras tanto: se pide otro para el mismo correo.
      if (data.code === 'link') endSignup();
      // Se ha tardado demasiado en escribir el código: otra vez desde la contraseña.
      if (data.code === 'ticket' && second) { ({ errEl } = second); showForms(); }
      setFieldError(errEl, t(data.error) || t('Error inesperado.'));
      if (second) codeInput.select();
      return;
    }
    if (res.status === 202 && data.pending) {
      // Registro con confirmación (S-44): la misma respuesta exista o no la
      // cuenta (S-45). Sin sesión hasta abrir el enlace.
      authNote.textContent = t('Te hemos enviado un correo a {email}. Abre el enlace para crear tu cuenta (caduca en 48 horas). Si no llega, mira en spam.',
        { email: payload.email });
      return;
    }
    if (signup) endSignup();
    startSession(data.user, { password: payload.password, recoveryLeft: data.recovery_left });
  }

  /** La contraseña está bien y la cuenta usa la verificación en dos pasos (N-10). */
  function askCode(step) {
    second = step;
    forgetPasswords();
    authNote.textContent = '';
    showPart(codeForm);
    askRecovery(false);
  }

  /** Qué código se pide: el de la aplicación o uno de recuperación. */
  function askRecovery(on) {
    second.recovery = on;
    document.getElementById('codeHelp').textContent = on
      ? t('Escribe uno de los códigos de recuperación que guardaste al activar la verificación. Si no te queda ninguno y NeverRed está en tu equipo, la guía explica cómo quitarla («Entrar sin el móvil ni los códigos»); si no, pídeselo a quien administra el servidor.')
      : t('Escribe el código de 6 cifras que muestra ahora tu aplicación de códigos.');
    document.getElementById('codeLabel').textContent = on ? t('Código de recuperación') : t('Código de 6 cifras');
    document.getElementById('btnCodeKind').textContent = on ? t('Usar la aplicación de códigos') : t('Usar un código de recuperación');
    codeInput.inputMode = on ? 'text' : 'numeric';
    codeInput.value = '';
    setFieldError(document.getElementById('codeError'), '');
    codeInput.focus();
  }

  /** Vuelve al primer paso del registro, sin la contraseña escrita. */
  function endSignup() {
    signup = null;
    document.getElementById('regPassword').value = '';
    paintSignup();
    renderKnown();
  }

  /** El enlace abierto solo está en memoria: para recargar la página sin
   *  perderlo vuelve a la dirección, de donde `boot` lo quita otra vez. */
  function keepSignupLink() {
    if (signup) history.replaceState(null, '', '#verify=' + signup.token);
  }

  /** Enlace del correo (S-51): dice de quién es y pide los datos que faltan. */
  async function openSignupLink(token) {
    authNote.textContent = t('Confirmando tu correo…');
    try {
      const res = await fetch(ctx.api('/api/verify'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.email) signup = { token, email: data.email };
      authNote.textContent = signup ? '' : t(data.error) || t('No se pudo confirmar el correo.');
    } catch {
      authNote.textContent = t('Sin conexión con el servidor. Vuelve a abrir el enlace del correo.');
    }
    paintSignup();
    renderKnown();
    setAuthTab('register');
    document.getElementById(signup ? 'regName' : 'regEmail').focus();
  }

  /** Ninguna contraseña se queda escrita en la página: tras cerrar la sesión, un
   *  clic en «Entrar» volvía a abrir la cuenta (S-67). */
  function forgetPasswords() {
    hidePasswords();
    for (const el of document.querySelectorAll('input[type="password"]')) el.value = '';
  }

  function startSession(user, extra) {
    // La cookie HttpOnly manda; el token nunca se guarda en JS. Se limpia el
    // resto de `neverred_session` que pudieran dejar versiones anteriores.
    ctx.currentUser = user;
    ctx.store.leaving = false; // la sesión que quedaba por cerrar ya no es la de aquí
    forgetPasswords();
    rememberKnown(user);
    try { localStorage.removeItem('neverred_session'); } catch {}
    ctx.views.journal.clearFilters();
    ctx.views.journal.jumpToMonth(NR.currentMonth());
    ctx.views.reports.reset();
    ctx.views.ledger.reset();
    return openLedger(extra);
  }

  /** Con la sesión abierta: la verificación en dos pasos, si hay que activarla u ofrecerla
   *  (N-10), y después el libro. `password` es la que se acaba de escribir, si la hay. */
  async function openLedger({ password, recoveryLeft, lastExport } = {}) {
    await ctx.language.onEnter(ctx.currentUser); // después, lo ya pintado se quedaría en el otro idioma (U-83)
    if (!ctx.currentUser) return;
    if (ctx.currentUser.second_factor_ask) {
      authForms.hidden = true;
      authNote.textContent = '';
      const go = await ctx.twofactor.enroll(password);
      if (go === false) await closeSession(true);
      if (!go) return;
      authNote.textContent = t('Cargando…');
    }
    if (!await loadWithRetry()) return;
    enterApp(lastExport);
    if (recoveryLeft === undefined) return;
    ctx.showAlert(t('Has entrado con un código de recuperación, que ya no vale.') + ' ' +
      tn(recoveryLeft, 'Te queda {n} código de recuperación.', 'Te quedan {n} códigos de recuperación.') + '\n\n' +
      t('Si has perdido el móvil, elige «Cambiar de móvil» en el menú de tu cuenta → Verificación en dos pasos.'), t('Verificación en dos pasos'));
  }

  /** Tres intentos de carga antes de rendirse (cortes breves de red). */
  async function loadWithRetry() {
    loadStarted = Date.now();
    for (let i = 0; i < 3; i++) {
      const st = await loadUserData();
      if (st === 'ok') return true;
      if (st === 'unauthorized') return false;
      if (st === 'damaged') {
        // Solo la clase del problema, y solo con consentimiento.
        ctx.telemetry.loadConsent().then(() => { ctx.track('datos_ilegibles'); ctx.telemetry.flush(); });
        return recoverDamaged();
      }
      if (i < 2) await new Promise(r => setTimeout(r, 700 * (i + 1)));
    }
    showLoadFailure();
    return false;
  }

  /** La sesión es válida pero no se pudo leer la contabilidad: se pide reintentar. */
  function showLoadFailure(text) {
    showForms();
    authNote.textContent = text ||
      t('No se pudo cargar tu contabilidad del servidor. Comprueba la conexión y pulsa Reintentar.');
    document.getElementById('btnRetryBackend').hidden = false;
    document.getElementById('btnWorkOffline').hidden = false;
  }

  /** Los datos del servidor existen pero no se pueden leer: nunca se muestran
   *  como una contabilidad vacía. Se ofrece la última versión válida (D-37). */
  async function recoverDamaged() {
    const { snapshot, etag } = damaged;
    const intro = t('Los datos guardados en el servidor están dañados y no se pueden leer. No se ha borrado ni sobrescrito nada.');
    if (!snapshot) {
      showLoadFailure(intro + t(' No hay ninguna versión anterior válida en el historial. Recupera una copia de seguridad de la base de datos o, si este navegador conserva una copia, trabaja sin conexión y expórtala.'));
      return false;
    }
    ctx.openModal(authOverlay);
    const when = ctx.format.fmtDateTime(new Date(snapshot.created_at * 1000));
    if (!await ctx.showConfirm(intro + '\n\n' + t('La última versión válida del historial es del {when}. Si la restauras, los cambios posteriores a esa fecha no estarán, y los datos dañados se conservarán en el historial.', { when }), {
      title: t('Datos dañados'), ok: t('Restaurar esa versión'), okClass: 'btn primary',
    })) {
      showLoadFailure(intro + t(' Pulsa Reintentar para volver a ver la opción de restaurar.'));
      return false;
    }
    try {
      const answer = await ctx.twofactor.prove(t('Escribe un código para restaurar la versión:'),
        { password: false, title: t('Datos dañados'), ok: t('Restaurar esa versión') },
        proof => fetch(ctx.api('/api/data/snapshots/' + snapshot.id + '/restore'), {
          method: 'POST', headers: ctx.authHeaders({ 'If-Match': etag }), body: JSON.stringify(proof),
        }));
      if (answer && answer.res.status === 401) { endSession(true); return false; }
      if (answer && answer.res.ok && await loadUserData() === 'ok') return true;
    } catch {}
    showLoadFailure(t('No se pudo restaurar la versión. No se ha sobrescrito nada: pulsa Reintentar.'));
    return false;
  }

  async function workOffline() {
    // Sin servidor no se sabe de quién es la sesión: vale la última que confirmó,
    // si aquí queda su copia (U-39). La pantalla ya ha explicado lo que supone.
    const known = !ctx.currentUser && ctx.store.offlineUser();
    if (known) ctx.currentUser = known;
    if (!ctx.currentUser) {
      authNote.textContent = t('Vuelve a iniciar sesión para continuar.');
      return;
    }
    const cached = ctx.store.cachedState();
    if (!known && !await ctx.showConfirm(t('Vas a trabajar sin conexión.\n\n') +
      (cached ? '' : t('En este navegador no hay ninguna copia de tu contabilidad: verás un libro vacío, no tus datos. ')) +
      t('Lo que cambies se guardará solo en este navegador y se subirá cuando vuelva la conexión. Si entretanto cambia algo en el servidor, se te preguntará qué copia conservar.\n\n¿Continuar?'), {
      title: t('Trabajar sin conexión'), ok: t('Continuar'), okClass: 'btn primary',
    })) return;
    ctx.state = repairDocument(cached) || ctx.store.freshState(ctx.currentUser.name);
    if (!ctx.state.budgets || typeof ctx.state.budgets !== 'object') ctx.state.budgets = {};
    if (!Array.isArray(ctx.state.recurring)) ctx.state.recurring = [];
    ctx.state.user = { name: ctx.currentUser.name, currency: (ctx.state.user && ctx.state.user.currency) || 'EUR' };
    ctx.sync.startOffline();
    document.getElementById('btnWorkOffline').hidden = true;
    enterApp();
    ctx.sync.showOfflineBar();
    ctx.sync.setSync('offline');
  }

  function endSession(preserveLocal) {
    ctx.dialogs.closeAll();
    ctx.twofactor.reset();
    forgetPasswords();
    // En un cierre explícito no queda rastro local. Ante una sesión caducada
    // (401) con cambios sin sincronizar se conserva la copia para recuperarla
    // tras volver a entrar; solo se descarta si no hay nada pendiente.
    const keepLocal = preserveLocal === true && ctx.store.hasOfflinePending();
    if (ctx.currentUser && !keepLocal) { try { localStorage.removeItem(ctx.store.userKey()); } catch {} }
    if (!keepLocal) ctx.store.clearOfflinePending();
    ctx.sync.reset();
    ctx.tour.end(preserveLocal === true);
    ctx.telemetry.reset(); // los eventos sin enviar de esta sesión se descartan
    ctx.history.reset(); // metadatos de versiones del usuario anterior
    ctx.admin.reset(); // ni las cuentas de los demás
    ctx.copies.reset();
    ctx.store.forgetSession();
    ctx.currentUser = null;
    ctx.state = ctx.store.freshState(''); // que el siguiente usuario no vea ni herede nada
    clearViews();
    ctx.views.tools.resetMarket(); // tampoco tickers ni gráficas de Mercado del anterior
    ctx.views.tools.resetSimulators(); // ni resultados de simuladores (solo viven en el DOM)
    try { localStorage.removeItem('neverred_session'); } catch {}
    quickUser = null;
    document.getElementById('quickLogin').hidden = true;
    document.getElementById('authTabsWrap').hidden = false;
    setAuthTab('login');
    renderKnown();
    paintSignup(); // el idioma puede no ser ya el de cuando se pintó (U-83)
    showForms();
    // Quien no lo ha pedido tiene que saber por qué está otra vez aquí. Antes se
    // quedaba el último texto de la carga: «Recuperando tu sesión…».
    if (preserveLocal === true) authNote.textContent = t('Tu sesión ha terminado: ha caducado o se ha cerrado desde otro sitio. Vuelve a entrar para continuar.');
    else invite();
  }

  /** Vacía la página: detrás del acceso no pueden quedar cuentas ni importes. */
  function clearViews() {
    ctx.views.journal.reset();
    ctx.csv.reset();
    for (const name of ['dashboard', 'journal', 'ledger', 'accounts', 'reports']) ctx.views[name].render();
    ctx.views.accounts.renderBudgets();
    paintAccount(null);
    document.getElementById('conflictBar').hidden = true;
  }

  /** Cierre pedido por el usuario: primero se termina de guardar y, si no se
   *  puede, nada se borra sin una confirmación expresa (D-33). */
  async function logout() {
    const user = ctx.currentUser;
    let note = '';
    while (!await ctx.sync.flush()) {
      if (ctx.currentUser !== user) return; // la sesión ya había caducado
      const choice = await ctx.showConfirm(note +
        t('Hay cambios que no se han podido guardar en el servidor. Si sales ahora, se borrarán de este navegador y se perderán.\n\nPuedes exportar antes una copia o cancelar y volver a intentarlo.'), {
        title: t('Cambios sin guardar'), ok: t('Salir y perder los cambios'), alt: t('Exportar copia'),
      });
      if (choice === true) break;
      if (choice !== 'alt') return;
      ctx.backup.exportJson();
      note = t('Se ha descargado una copia. Comprueba que tienes el archivo antes de salir.\n\n');
    }
    if (ctx.currentUser === user) await closeSession(false);
  }

  /** Cierra la sesión en el servidor y aquí. Con `keep`, los cambios sin subir se quedan en
   *  este navegador: aún no se ha abierto el libro y no se ha podido preguntar por ellos. */
  async function closeSession(keep) {
    const user = ctx.currentUser;
    let closed = false;
    try {
      closed = (await fetch(ctx.api('/api/logout'), { method: 'POST', headers: ctx.authHeaders() })).ok;
    } catch {}
    if (ctx.currentUser !== user) return;
    endSession(keep);
    invite();
    if (!closed) ctx.store.leaving = true; // se cierra al volver la conexión (D-132)
  }

  /** Se salió sin conexión y en el servidor la sesión sigue abierta: se cierra antes
   *  de preguntar quién es, o se volvería a entrar sin contraseña (D-132). */
  async function whoAmI() {
    if (ctx.store.leaving) {
      if (!(await fetch(ctx.api('/api/logout'), { method: 'POST', headers: ctx.authHeaders() })).ok) return null;
      ctx.store.leaving = false;
    }
    return fetch(ctx.api('/api/me'), { headers: ctx.authHeaders() });
  }

  /**
   * Descarga los datos del usuario desde la BD (o migra la copia local antigua).
   * Devuelve 'ok' | 'unauthorized' | 'damaged' | 'failed'. En 'failed' NO se toca el estado:
   * caer a la caché local aquí sobrescribiría el servidor en el siguiente PUT.
   */
  async function loadUserData() {
    let server = null;
    firstEntry = false;
    try {
      const res = await fetch(ctx.api('/api/data'), { headers: ctx.authHeaders() });
      if (res.status === 401) { endSession(true); return 'unauthorized'; }
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        if (body.code !== 'data_unreadable') return 'failed';
        damaged = { snapshot: body.snapshot, etag: body.etag || res.headers.get('ETag') };
        return 'damaged';
      }
      // La versión, del cuerpo: un proxy que comprime cambia la cabecera (D-129).
      const body = await res.json();
      ctx.sync.etag = body.etag || res.headers.get('ETag');
      server = body.data || {};
    } catch { return 'failed'; }
    // Aquí hay contabilidad y en el servidor no: pudo borrarse desde otro equipo.
    // Subirla sola desharía el borrado, así que también se decide (D-97).
    if (!ctx.store.hasOfflinePending() && !hasLedger(server) && hasLedger(ctx.store.cachedState())) {
      ctx.store.markOfflinePending();
    }
    // Cambios sin confirmar: la copia local manda. Si el servidor sigue en la
    // versión de la que parte (o tiene un envío de aquí cuya respuesta se
    // perdió), se sube sola; si no, se pide una decisión explícita.
    if (ctx.store.hasOfflinePending()) {
      const cached = repairDocument(ctx.store.cachedState());
      const theirs = fingerprint(server);
      if (cached && theirs === fingerprint(payloadOf({ user: {}, ...cached }))) {
        ctx.store.clearOfflinePending(); // ya estaba guardado
      } else if (cached && ctx.store.canResume(ctx.sync.etag, theirs)) {
        ctx.state = cached;
        ctx.state.user = { name: ctx.currentUser.name, currency: (ctx.state.user && ctx.state.user.currency) || 'EUR' };
        ctx.sync.resume(ctx.store.pendingDetail());
        return 'ok';
      } else if (cached) {
        ctx.state = cached;
        ctx.state.user = { name: ctx.currentUser.name, currency: (ctx.state.user && ctx.state.user.currency) || 'EUR' };
        ctx.sync.pendingConflict = { server, etag: ctx.sync.etag };
        return 'ok';
      } else {
        ctx.store.clearOfflinePending(); // marca huérfana: no hay copia local que proteger
      }
    }
    if (hasLedger(server)) {
      const notes = [];
      repairDocument(server, notes);
      ctx.state.accounts = server.accounts || [];
      ctx.state.entries = server.entries || [];
      ctx.state.seq = server.seq || ctx.state.entries.length + 1;
      ctx.state.budgets = (server.budgets && typeof server.budgets === 'object') ? server.budgets : {};
      ctx.state.recurring = Array.isArray(server.recurring) ? server.recurring : [];
      ctx.state.user = { name: ctx.currentUser.name, currency: server.currency || 'EUR' };
      if (notes.length) { repaired = notes; ctx.save(); }
    } else {
      // Usuario sin datos en la BD: NUNCA hereda la contabilidad de otro usuario.
      // 1) migración única del formato anterior a usuarios (solo el primer usuario la reclama),
      // 2) o plan base vacío: el usuario empieza su propia contabilidad de cero.
      const legacy = ctx.store.readLegacy();
      if (hasLedger(legacy)) {
        ctx.state = repairDocument(legacy);
        try { localStorage.removeItem(STORAGE_KEY); } catch {}
      } else {
        ctx.state = ctx.store.freshState(ctx.currentUser.name);
        firstEntry = true;
      }
      ctx.state.user = { name: ctx.currentUser.name, currency: (ctx.state.user && ctx.state.user.currency) || 'EUR' };
      if (!ctx.state.budgets || typeof ctx.state.budgets !== 'object') ctx.state.budgets = {};
      if (!Array.isArray(ctx.state.recurring)) ctx.state.recurring = [];
      ctx.save();
      await ctx.sync.syncToServer();
      if (!ctx.currentUser) return 'unauthorized';
    }
    ctx.store.persist({ synced: !ctx.store.hasOfflinePending() });
    return 'ok';
  }

  /** Condiciones nuevas o nunca aceptadas (S-49): se piden en la pantalla de
   * acceso antes de entrar. El libro ya está cargado; solo falta mostrarlo. Quien no
   * las acepta puede exportarlo y eliminar la cuenta desde ahí (U-84). */
  function askTerms() {
    authNote.textContent = '';
    setFieldError(document.getElementById('termsError'), '');
    showPart(termsBox);
    ctx.openModal(authOverlay);
    authOverlay.classList.remove('booting');
    document.getElementById('btnAcceptTerms').focus();
  }

  async function acceptTerms() {
    const err = document.getElementById('termsError');
    setFieldError(err, '');
    try {
      const res = await fetch(ctx.api('/api/terms'), {
        method: 'POST', headers: ctx.authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ version: ctx.currentUser.terms_required }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) { setFieldError(err, t(data.error) || t('No se pudo guardar la aceptación.')); return; }
    } catch { setFieldError(err, t('Sin conexión con el servidor. Inténtalo de nuevo.')); return; }
    delete ctx.currentUser.terms_required;
    termsBox.hidden = true;
    enterApp();
  }

  function enterApp(lastExport) {
    if (!ctx.currentUser) return;
    // Sin conexión no se pueden aceptar: se piden al volver a entrar con servidor.
    if (ctx.currentUser.terms_required && !ctx.sync.offline) { askTerms(); return; }
    if (!ctx.sync.offline) ctx.store.rememberSession();
    ctx.views.tools.resetMarket(); // la pestaña recargará los tickers de ESTE usuario al abrirse
    ctx.views.tools.resetSimulators(); // los simuladores no persisten: empiezan limpios
    ctx.backup.refreshBackupBanner(lastExport); // aviso de copia según tu última exportación
    ctx.copies.watch();
    ctx.closeModal(authOverlay);
    paintAccount(ctx.currentUser);
    ctx.state.user.name = ctx.currentUser.name;
    document.getElementById('conflictBar').hidden = true;
    ctx.sync.conflict = null;
    ctx.sync.refreshBadge();
    let loadMs = null; // desde que empezó la carga hasta el primer pintado
    const user = ctx.currentUser;
    ctx.telemetry.loadConsent().then(() => {
      if (ctx.currentUser !== user) return; // ya se ha salido: nada se abre sobre el acceso
      ctx.track('app_opened');
      // Idioma de la interfaz (2.15.0): el servidor guarda uno al día por cuenta.
      ctx.track('idioma_' + currentLang());
      if (ctx.isDemo) ctx.track('demo_entrada');
      if (loadMs !== null) ctx.track(loadBucket(loadMs));
      // Aplicación web instalada (el servidor la ignora en el modo escritorio).
      if (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) ctx.track('pwa_instalada');
      // Primer arranque: una sola pregunta, sin bloquear (Esc = decidir luego). El
      // foco va al título y no a una respuesta (U-40).
      if (!ctx.telemetry.asked) ctx.dialogs.openWhenFree(ctx.telemetry.consentModal, 'consentTitle');
      // La vista que hay ahora: con una red lenta, quizá ya no es Inicio (U-41).
      ctx.track('vista_' + ctx.nav.activeView);
    });
    ctx.switchTab('inicio'); // al entrar siempre se muestra la vista general
    if (loadStarted) loadMs = Date.now() - loadStarted;
    loadStarted = 0;
    const welcome = firstEntry;
    firstEntry = false;
    if (welcome) {
      document.getElementById('wName').value = ctx.currentUser.name === 'contable' ? '' : ctx.currentUser.name;
      document.getElementById('wCurrency').innerHTML = currencyOptions(ctx.state.user.currency);
      ctx.openModal(welcomeModal);
      document.getElementById('wName').focus();
    }
    // Datos antiguos que las reglas actuales no admiten: se señalan al entrar,
    // antes de que un guardado los rechace, y siguen siendo visibles y editables.
    const problem = validateDocument(payloadOf(ctx.state));
    const fixed = repaired.length
      ? t('Tus datos venían de una versión anterior y se han corregido:\n• ') + repaired.join('\n• ') + t('\n\nNo ha cambiado ningún importe.') : '';
    if (fixed && !problem) ctx.showAlert(fixed, t('Datos corregidos'));
    if (problem && (fixed || !ctx.sync.hasUnsaved())) {
      ctx.showAlert((fixed ? fixed + '\n\n' : '') + t('Tus datos contienen un elemento que hay que corregir: ') + problem +
        t('\n\nHasta que lo corrijas, el servidor no aceptará cambios nuevos. No se ha borrado nada.'), t('Revisa tus datos'));
    }
    repaired = [];
    // Copia local hecha sin conexión esperando decisión: se pregunta al entrar.
    if (ctx.sync.pendingConflict) {
      ctx.sync.conflict = ctx.sync.pendingConflict;
      ctx.sync.pendingConflict = null;
      ctx.sync.showConflict(() => t('Tienes cambios guardados sin conexión. Elige qué copia conservar.'));
      ctx.sync.setSync('conflict');
    }
    ctx.tour.enter(welcome); // detrás de todo lo anterior: espera a que se cierre
    openShortcut();
  }

  /** «Nuevo asiento» en el icono de la app instalada (N-17): se abre al entrar, salvo que haya
   *  algo que atender antes. La dirección se queda limpia, o se abriría otra vez al recargar. */
  function openShortcut() {
    if (location.hash !== '#asiento' || !authOverlay.hidden) return; // aún sin entrar: se hará al entrar
    try { history.replaceState(null, '', location.pathname); } catch {}
    if (!ctx.dialogs.openDialogs().length && !(ctx.currentUser.tour > 0)) ctx.views.journal.openQuick('entry');
  }

  async function deleteAccount() {
    if (!await ctx.showConfirm(t('¿Eliminar tu cuenta y TODA tu contabilidad? Esta acción no se puede deshacer.'), { title: t('Eliminar cuenta'), ok: t('Eliminar') })) return;
    if (!await ctx.showConfirm(t('Última confirmación: se borrarán tu usuario y todos tus datos del servidor.') + ctx.backup.copiesKeep(), { title: t('Última confirmación'), ok: t('Eliminar definitivamente') })) return;
    try {
      const answer = await ctx.twofactor.prove(t('Escribe tu contraseña actual para confirmar el borrado:'),
        { title: t('Eliminar cuenta'), ok: t('Eliminar'), okClass: 'btn danger' },
        proof => fetch(ctx.api('/api/account'), { method: 'DELETE', headers: ctx.authHeaders(), body: JSON.stringify(proof) }));
      if (!answer) return;
      const { res, data } = answer;
      if (res.status === 401) {
        ctx.endSession(true);
        await ctx.showAlert(t('Tu sesión ha caducado y no se ha eliminado nada. Vuelve a entrar e inténtalo de nuevo.'), t('Eliminar cuenta'));
        return;
      }
      if (!res.ok) {
        await ctx.showAlert(res.status === 403 ? t('No se pudo eliminar: la contraseña no es correcta.')
          : (res.status < 500 && t(data.error))
          || t('El servidor ha fallado (error {code}) y no consta que la cuenta se haya eliminado. Inténtalo de nuevo.', { code: res.status }), t('Eliminar cuenta'));
        return;
      }
    } catch {
      await ctx.showAlert(t('Sin conexión con el servidor: no consta que la cuenta se haya eliminado. Inténtalo de nuevo cuando vuelva la conexión.'), t('Eliminar cuenta'));
      return;
    }
    try { localStorage.removeItem(ctx.store.userKey()); } catch {}
    forgetUser(ctx.currentUser); // ni su nombre en la pantalla de acceso (U-80)
    endSession();
    await ctx.showAlert(t('Tu cuenta ha sido eliminada.'), t('Eliminar cuenta'));
  }

  function openReset(stepNew) {
    document.getElementById('resetHelp').textContent = ctx.server.mail !== false ? t('Te enviaremos un enlace válido durante 1 hora.')
      : t('Este NeverRed no tiene configurado el envío de correos, así que el enlace no te llegará. Si está en tu equipo, la guía explica cómo obtenerlo («Recuperar la contraseña sin correo»); si no, pídeselo a quien administra el servidor.');
    document.getElementById('resetStepEmail').hidden = !!stepNew;
    document.getElementById('resetStepNew').hidden = !stepNew;
    const resetErr = document.getElementById('resetError');
    setFieldError(resetErr, '');
    resetErr.style.color = '';
    setFieldError(document.getElementById('resetError2'), '');
    ctx.openModal(resetModal);
    (document.getElementById(stepNew ? 'resetNew' : 'resetEmail') || {}).focus?.();
  }

  /** Pide el enlace para cambiar la contraseña olvidada. */
  async function askReset() {
    const err = document.getElementById('resetError');
    setFieldError(err, '');
    err.style.color = '';
    try {
      const res = await fetch(ctx.api('/api/reset-request'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: document.getElementById('resetEmail').value.trim() }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setFieldError(err, t(data.error) || t('No se pudo pedir el enlace. Inténtalo más tarde.'));
        return;
      }
      err.style.color = 'var(--green-text)';
      err.textContent = t('Si el correo está registrado, recibirás el enlace en unos minutos.');
    } catch { setFieldError(err, t('Sin conexión con el servidor.')); }
  }

  /** Pone la contraseña nueva, con el enlace abierto. */
  async function confirmReset() {
    const err = document.getElementById('resetError2');
    setFieldError(err, '');
    try {
      const res = await fetch(ctx.api('/api/reset-confirm'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: resetToken, new: document.getElementById('resetNew').value }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) { setFieldError(err, t(data.error) || t('No se pudo completar.')); return; }
      ctx.closeModal(resetModal);
      forgetPasswords();
      resetToken = null;
      try { history.replaceState(null, '', location.pathname); } catch {}
      setAuthTab('login');
      authNote.textContent = t('Contraseña actualizada. Inicia sesión con la nueva.');
    } catch { setFieldError(err, t('Sin conexión con el servidor.')); }
  }

  // Guardián anti-carcasa-obsoleta: si el frontal cargado no coincide con el
  // servidor (p. ej. SW atascado o paquete a medias), limpia SW+cachés y recarga.
  async function ensureFreshShell(h) {
    try {
      const sw = navigator.serviceWorker;
      const reg = sw && await sw.getRegistration();
      if (reg) reg.update().catch(() => {}); // sin red o al salir de la página, falla
      // `build` es el identificador de carcasa; `version` cubre servidores 2.8.0
      // que aún no lo publican.
      const serverBuild = h.build || h.version;
      if (!serverBuild) return;
      if (serverBuild === ctx.build) {
        try { sessionStorage.removeItem('nr_fresh'); } catch {}
        return;
      }
      // Una carcasa vieja con el service worker al mando es la que guardó entera, y
      // ha salido porque la red tarda. Se entra con ella: la nueva ya se instala y,
      // al acabar, la página se recarga o avisa. Quitarlo ahora esperaría a esa
      // instalación, y con mala conexión no se podía entrar (D-117).
      if (reg && sw.controller) return;
      let tried = false;
      try { tried = sessionStorage.getItem('nr_fresh') === '1'; } catch {}
      if (!tried) {
        try { sessionStorage.setItem('nr_fresh', '1'); } catch {}
        if (sw) {
          const regs = await sw.getRegistrations();
          await Promise.all(regs.map(r => r.unregister()));
        }
        if ('caches' in window) {
          const keys = await caches.keys();
          await Promise.all(keys.map(k => caches.delete(k)));
        }
        location.reload();
        await new Promise(() => {}); // no seguir con la carcasa vieja
      }
    } catch {}
  }

  /** El servidor no responde. Si aquí queda la copia de quien tenía la sesión abierta,
   *  se puede seguir con ella (U-39); si no, solo queda reintentar. */
  function noServer() {
    const known = ctx.store.offlineUser();
    showForms();
    authNote.textContent = known
      ? t('Sin conexión con el servidor. Puedes trabajar con la copia de tu contabilidad que hay en este navegador: lo que cambies se subirá cuando vuelva la conexión.')
      : t('Sin conexión con el servidor. Comprueba tu conexión y pulsa «Reintentar conexión». Si usas la app de escritorio, vuelve a abrir NeverRed; si el servidor es tuyo, comprueba que está en marcha.');
    document.getElementById('btnRetryBackend').hidden = false;
    document.getElementById('btnWorkOffline').hidden = !known;
    if (!known) return;
    authForms.hidden = true; // sin servidor no se puede entrar
    document.getElementById('btnWorkOffline').focus();
  }

  async function boot() {
    ctx.openModal(authOverlay);
    setAuthTab('login');
    renderKnown();
    document.getElementById('btnRetryBackend').hidden = true;
    document.getElementById('btnWorkOffline').hidden = true;
    authNote.textContent = t('Conectando con la base de datos…');
    // A la vez y una sola vez cada una: eran cuatro en fila, y otra más al
    // entrar, y con una conexión lenta cada viaje se nota (D-111).
    const [h, me] = await Promise.all([
      fetch(ctx.api('/api/health')).then(r => r.json().catch(() => ({}))).catch(() => null),
      whoAmI().catch(() => null),
    ]);
    if (h) {
      ctx.server = h;
      if (h.version) document.getElementById('appVersion').textContent = 'v' + h.version;
      demoAllowed = h.demo !== false;
      document.getElementById('tabRegister').hidden = h.registration === false;
      emailFirst = !!h.verify_email;
      // Solo lo dice la app de escritorio: en un servidor no hay nada que buscar (U-50).
      document.getElementById('updatesOption').hidden = typeof h.updates !== 'boolean';
      document.getElementById('updatesToggle').checked = h.updates !== false;
      // Servicio público: enlaces a los textos legales y aceptación al registrarse.
      termsVersion = Number.isInteger(h.terms) ? h.terms : 0;
      document.getElementById('regTerms').required = !!termsVersion;
      paintSignup();
      for (const el of document.querySelectorAll('.legal-links')) el.hidden = !termsVersion;
      renderKnown();
    }
    // Un 401 es que el servidor está vivo; un 5xx puede ser del proxy que hay delante.
    if (!me || me.status >= 500) { noServer(); return; }
    if (me.status === 401) ctx.store.dropSyncedCopies();
    await ensureFreshShell(h || {});
    if (resetToken) {
      // El token ya está en memoria: sácalo de la URL para que no quede en el
      // historial del navegador.
      try { history.replaceState(null, '', location.pathname); } catch {}
      showForms();
      openReset(true); return; // viene del enlace del correo
    }
    if (verifyToken) {
      const token = verifyToken;
      verifyToken = null;
      try { history.replaceState(null, '', location.pathname); } catch {}
      showForms();
      await openSignupLink(token);
      return;
    }
    // La sesión vive en la cookie HttpOnly: se intenta recuperar antes de
    // rendirse al login (p. ej. tras F5). Nunca hay token en JS.
    authNote.textContent = t('Recuperando tu sesión…');
    try {
      if (!me.ok) throw new Error(t('sin sesión'));
      const { user, last_export: lastExport } = await me.json();
      ctx.currentUser = user;
      await openLedger({ lastExport });
    } catch {
      try { localStorage.removeItem('neverred_session'); } catch {}
      showForms();
      invite();
    }
  }

  function bind() {
    document.getElementById('tabRegister').addEventListener('click', () => setAuthTab('register'));
    document.getElementById('tabLogin').addEventListener('click', () => setAuthTab('login'));
    tabKeys(document.getElementById('authTabs'), authTabs);
    bindShowPassword();
    document.getElementById('knownList').addEventListener('click', ev => {
      const f = ev.target.closest('[data-forget]');
      if (f) {
        const u = knownUsers().find(x => x.email === f.dataset.forget);
        if (u) forgetUser(u);
        renderKnown();
        return;
      }
      const demo = ev.target.closest('[data-demo]');
      if (demo) { once(demo, enterDemo); return; }
      const k = ev.target.closest('[data-known]');
      if (k) {
        const u = knownUsers().find(x => x.email === k.dataset.known);
        if (u) openQuick(u);
      }
    });
    document.getElementById('codeForm').addEventListener('submit', ev => {
      ev.preventDefault();
      if (!second) return;
      sendForm(ev.target, '/api/login/code', { ticket: second.ticket, code: codeInput.value, remember: second.remember },
        document.getElementById('codeError'));
    });
    document.getElementById('btnCodeKind').addEventListener('click', () => askRecovery(!second.recovery));
    document.getElementById('btnCodeBack').addEventListener('click', () => { showForms(); invite(); });
    document.getElementById('linkOther').addEventListener('click', ev => { ev.preventDefault(); closeQuick(); });
    document.getElementById('formQuick').addEventListener('submit', ev => {
      ev.preventDefault();
      if (!quickUser) return;
      sendForm(ev.target, '/api/login', {
        email: quickUser.email,
        password: document.getElementById('quickPassword').value,
        remember: document.getElementById('quickRemember').checked,
      }, document.getElementById('quickError'));
    });
    document.getElementById('formRegister').addEventListener('submit', ev => {
      ev.preventDefault();
      const email = document.getElementById('regEmail').value.trim();
      if (emailFirst && !signup) {
        sendForm(ev.target, '/api/register', { email, lang: currentLang() }, document.getElementById('regError'));
        return;
      }
      const accepted = document.getElementById('regTerms').checked;
      if (termsVersion && !accepted) {
        setFieldError(document.getElementById('regError'),
          t('Para crear la cuenta, acepta las condiciones de uso y la política de privacidad.'));
        return;
      }
      sendForm(ev.target, signup ? '/api/verify' : '/api/register', {
        ...(signup ? { token: signup.token, lang: currentLang() } : { email }),
        name: document.getElementById('regName').value.trim(),
        password: document.getElementById('regPassword').value,
        ...(termsVersion && accepted ? { terms: termsVersion } : {}),
      }, document.getElementById('regError'));
    });
    document.getElementById('btnAcceptTerms').addEventListener('click', acceptTerms);
    document.getElementById('btnDeclineTerms').addEventListener('click', logout);
    document.getElementById('btnTermsExport').addEventListener('click', () => ctx.backup.exportJson());
    document.getElementById('btnTermsDelete').addEventListener('click', deleteAccount);
    document.getElementById('formLogin').addEventListener('submit', ev => {
      ev.preventDefault();
      sendForm(ev.target, '/api/login', {
        email: document.getElementById('loginEmail').value.trim(),
        password: document.getElementById('loginPassword').value,
        remember: document.getElementById('loginRemember').checked,
      }, document.getElementById('loginError'));
    });
    document.getElementById('btnLogout').addEventListener('click', async ev => {
      ev.currentTarget.disabled = true; // un segundo clic abriría otra pregunta
      try { await logout(); } finally { document.getElementById('btnLogout').disabled = false; }
    });
    document.getElementById('btnWorkOffline').addEventListener('click', workOffline);
    document.getElementById('btnDeleteAccount').addEventListener('click', deleteAccount);

    document.getElementById('linkReset').addEventListener('click', ev => { ev.preventDefault(); openReset(false); });
    document.getElementById('btnCancelReset').addEventListener('click', () => ctx.closeModal(resetModal));
    document.getElementById('resetStepEmail').addEventListener('submit', ev => {
      ev.preventDefault();
      return onceReset(document.getElementById('btnSendReset'), askReset, ev.target);
    });
    document.getElementById('resetStepNew').addEventListener('submit', ev => {
      ev.preventDefault();
      return onceReset(document.getElementById('btnConfirmReset'), confirmReset, ev.target);
    });

    // Abrir el enlace en la pestaña que ya está en la app no recarga la página.
    window.addEventListener('hashchange', () => {
      if (/^#(reset|verify)=./.test(location.hash)) location.reload();
      openShortcut();
    });
    document.getElementById('btnRetryBackend').addEventListener('click', boot);
    ctx.dialogs.registerModal(resetModal);
  }

  return {
    bind, boot, startSession, endSession, focusAuth,
    renderKnown, setAuthTab, ensureFreshShell, loadUserData, enterApp, rememberKnown, paintAccount,
    keepSignupLink,
  };
}
