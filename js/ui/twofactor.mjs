/* NeverRed — verificación en dos pasos (N-10): activarla al entrar o desde el menú de la cuenta,
 * cambiar de móvil, renovar los códigos de recuperación y quitarla. También pide el código
 * en lo que no se puede deshacer. El del acceso está en auth.mjs.
 *
 * El QR se dibuja aquí (qr.mjs): la clave solo la ven el servidor y esta página. */
import { qrSvg } from './qr.mjs';
import { setFieldError } from '../core/util.mjs';
import { t, tn } from '../i18n/i18n.mjs';

/** Dirección que entienden las aplicaciones de códigos. Si NeverRed no está en este equipo,
 *  el nombre lleva el servidor, para distinguir dos cuentas con el mismo correo. */
export function otpauthUri(secret, email, host) {
  const issuer = 'NeverRed' + (/^(localhost|127\.|\[)/.test(host) ? '' : ` (${host})`);
  return `otpauth://totp/${encodeURIComponent(issuer)}:${encodeURIComponent(email)}`
    + `?secret=${secret}&issuer=${encodeURIComponent(issuer)}`;
}

export function createTwoFactor(ctx) {
  const el = id => document.getElementById(id);
  const modal = el('factorModal');
  let action = '';     // on (activarla), phone (cambiar de móvil), codes (renovarlos) u off
  let ticket = '';     // permiso para activar la clave del QR
  let codes = [];      // códigos de recuperación a la vista
  let enrolling = null; // { kind, resolve } si es un paso para entrar, no una visita desde el menú
  let busy = false;

  /** Al entrar, si se puede dejar para luego. */
  const choice = () => enrolling && (enrolling.kind === 'required' ? t('Este servidor la exige en todas las cuentas.')
    : t('Si prefieres dejarlo, podrás activarla cuando quieras en el menú de tu cuenta.'));
  const intro = () => t('Así nadie puede entrar solo con tu contraseña: también se te pedirá un código que sale en tu móvil y cambia cada 30 segundos.');
  const ACTIONS = {
    on: { title: () => t('Verificación en dos pasos'), ok: () => t('Continuar'),
      help: () => [intro(), t('Escribe tu contraseña para empezar.')] },
    phone: { title: () => t('Cambiar de móvil'), ok: () => t('Continuar'),
      help: () => [t('Escribe tu contraseña y un código: el de la aplicación o, si ya no tienes el móvil, uno de recuperación. Después escanearás un código QR con el móvil nuevo; el anterior dejará de valer.')] },
    codes: { title: () => t('Códigos de recuperación nuevos'), ok: () => t('Crear códigos nuevos'),
      help: () => [t('Se crean diez códigos nuevos y los que tengas dejan de valer.')] },
    off: { title: () => t('Quitar la verificación'), ok: () => t('Quitar la verificación'),
      help: () => [t('Para entrar bastará otra vez con la contraseña, y los códigos de recuperación dejarán de valer.')] },
  };

  /** Petición al servidor. Devuelve null si la sesión ha terminado y, si algo falla, `error`. */
  async function call(path, body) {
    let res, data;
    try {
      res = await fetch(ctx.api('/api/second-factor' + path), body
        ? { method: 'POST', headers: ctx.authHeaders(), body: JSON.stringify(body) }
        : { headers: ctx.authHeaders() });
      data = await res.json();
    } catch { return { error: t('Sin conexión con el servidor. Inténtalo de nuevo.') }; }
    if (res.status === 401) { ctx.endSession(true); return null; }
    return res.ok ? data : { ...data, error: t(data.error) || t('Error inesperado.') };
  }

  function show(step, title, help, focus = 'factorTitle') {
    for (const id of ['factorStatus', 'factorAsk', 'factorScan', 'factorCodes']) el(id).hidden = id !== step;
    el('factorTitle').textContent = title;
    el('factorHelp').textContent = help.filter(Boolean).join('\n\n');
    ctx.openModal(modal);
    el(focus).focus();
  }

  /** Nada de lo escrito o enseñado se queda en la página. */
  function clear() {
    for (const id of ['factorPassword', 'factorAskCode', 'factorCode']) el(id).value = '';
    for (const id of ['factorQr', 'factorList']) el(id).innerHTML = '';
    for (const id of ['factorKey', 'factorLeft', 'factorKeyNote', 'factorCodesNote']) el(id).textContent = '';
    el('factorLink').removeAttribute('href');
    ticket = '';
    codes = [];
  }

  function finish(answer) {
    const { resolve } = enrolling || {};
    enrolling = null;
    clear();
    ctx.closeModal(modal);
    if (resolve) resolve(answer);
  }

  /* ---------------- Pasos ---------------- */
  function showStatus() {
    show('factorStatus', t('Verificación en dos pasos'),
      [t('Está activada: se te pide un código al entrar y antes de borrar los datos, restaurar una versión, cambiar la contraseña o eliminar la cuenta.')]);
    el('btnFactorOff').hidden = true;
    el('factorLeft').textContent = t('Cargando…');
    call('').then(state => {
      if (!state || modal.hidden) return;
      if (state.on === false) { // se ha quitado en el servidor (NEVERRED_2FA_OFF)
        delete ctx.currentUser.second_factor;
        ask('on');
        return;
      }
      el('factorLeft').textContent = state.error
        || tn(state.recovery_left, 'Te queda {n} código de recuperación.', 'Te quedan {n} códigos de recuperación.');
      el('btnFactorOff').hidden = state.required !== false; // un servidor público la exige
    });
  }

  function ask(which, error = '') {
    action = which;
    const { title, help, ok } = ACTIONS[which];
    el('factorUser').value = ctx.currentUser.email;
    el('factorPassword').value = el('factorAskCode').value = '';
    el('factorAskCodeRow').hidden = which === 'on';
    const button = el('btnFactorAsk');
    button.textContent = ok();
    button.className = which === 'off' ? 'btn danger' : 'btn primary';
    setFieldError(el('factorAskError'), error);
    // Ofrecida sin pedirla, el foco no va a un campo: se leería sin saber para qué es.
    show('factorAsk', title(), [...help(), choice()], enrolling && !error ? 'factorTitle' : 'factorPassword');
  }

  /** Lo escrito en `ask`, o la contraseña con la que se acaba de entrar. */
  async function start(proof) {
    const data = await call({ codes: '/recovery', off: '/disable' }[action] || '/setup', proof);
    if (!data) return;
    if (data.error) {
      if (el('factorAsk').hidden || modal.hidden) ask(action, data.error);
      else {
        const wrong = el(data.code === 'second_factor' ? 'factorAskCode' : 'factorPassword');
        setFieldError(el('factorAskError'), data.error, wrong);
        wrong.select();
      }
    } else if (action === 'codes') showCodes(data.recovery_codes);
    else if (action === 'off') {
      delete ctx.currentUser.second_factor;
      finish();
      await ctx.showAlert(t('Verificación en dos pasos quitada: para entrar basta con la contraseña.'), t('Verificación en dos pasos'));
    } else scan(data);
  }

  function scan(data) {
    const first = modal.hidden; // se viene de escribir la contraseña en el acceso
    ticket = data.ticket;
    const uri = otpauthUri(data.secret, ctx.currentUser.email, location.hostname);
    el('factorQr').innerHTML = qrSvg(uri, t('Código QR con la clave de tu cuenta'));
    el('factorLink').setAttribute('href', uri);
    el('factorKey').textContent = data.secret.match(/.{1,4}/g).join(' ');
    // Un móvil no puede escanear su propia pantalla: se enseña la otra forma, y el foco no va
    // al campo, porque el teclado la taparía.
    const touch = !!window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
    el('factorNoScan').open = touch;
    el('factorCode').value = '';
    setFieldError(el('factorError'), '');
    show('factorScan', t('Escanea este código con el móvil'),
      [first && intro(), t('Abre en el móvil una aplicación de códigos (Google Authenticator, Microsoft Authenticator, Aegis…), escanea el código QR y escribe las 6 cifras que te dé.'),
        first && choice()], touch ? 'factorTitle' : 'factorCode');
  }

  async function enable() {
    const data = await call('/enable', { ticket, code: el('factorCode').value });
    if (!data) return;
    if (data.code === 'ticket') { ask(action, data.error); return; }
    if (data.error) {
      setFieldError(el('factorError'), data.error);
      el('factorCode').select();
      return;
    }
    ctx.currentUser.second_factor = true;
    delete ctx.currentUser.second_factor_ask;
    showCodes(data.recovery_codes);
  }

  function showCodes(list) {
    clear();
    codes = list;
    el('factorList').innerHTML = codes.map(code => `<li>${ctx.esc(code)}</li>`).join('');
    show('factorCodes', t('Guarda tus códigos de recuperación'),
      [action !== 'codes' && t('La verificación en dos pasos está activada y las demás sesiones se han cerrado.'),
        t('Si pierdes el móvil, entra con uno de estos códigos en lugar del de la aplicación. Cada uno vale una sola vez. Guárdalos fuera del móvil: no se volverán a mostrar.')]);
  }

  /** «Cancelar», «Ahora no» o «Salir», según de dónde se venga. */
  function cancel() {
    if (busy) return; // si se está activando, hay que ver los códigos
    if (!enrolling) { finish(); return; }
    if (enrolling.kind === 'required') { finish(false); return; }
    call('/later', {}); // si falla, se vuelve a ofrecer la próxima vez
    delete ctx.currentUser.second_factor_ask;
    finish(true);
  }

  /** Mientras se espera respuesta, otro Intro no repite el envío: la segunda activación
   *  fallaría y taparía los códigos de la primera. */
  async function once(ev, work) {
    ev.preventDefault();
    if (busy) return;
    busy = true;
    ev.target.setAttribute('aria-busy', 'true');
    try { await work(); } finally {
      busy = false;
      ev.target.removeAttribute('aria-busy');
    }
  }

  async function copy(text, note) {
    try {
      await navigator.clipboard.writeText(text);
      el(note).textContent = t('Copiado.');
    } catch { el(note).textContent = t('No se ha podido copiar: selecciona el texto y cópialo a mano.'); }
  }

  function download() {
    const text = ['NeverRed · ' + ctx.currentUser.email + ' · ' + ctx.todayISO(),
      t('Códigos de recuperación de la verificación en dos pasos. Cada uno vale una sola vez.'), '', ...codes, ''];
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text.join('\r\n')], { type: 'text/plain;charset=utf-8' }));
    a.download = `neverred-2fa-${ctx.todayISO()}.txt`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  /* ---------------- Para los demás módulos ---------------- */
  /** Antes de abrir el libro, si el servidor la exige o hay que ofrecerla. Con la contraseña
   *  recién escrita se va directo al QR. Resuelve si se puede entrar, o null si la sesión ha
   *  terminado mientras tanto. */
  function enroll(password) {
    return new Promise(resolve => {
      enrolling = { kind: ctx.currentUser.second_factor_ask, resolve };
      action = 'on';
      const no = enrolling.kind === 'required' ? t('Salir') : t('Ahora no');
      for (const id of ['btnFactorBack', 'btnFactorStop']) el(id).textContent = no;
      if (password) start({ current: password }); else ask('on');
    });
  }

  function open() {
    for (const id of ['btnFactorBack', 'btnFactorStop']) el(id).textContent = t('Cancelar');
    if (ctx.currentUser.second_factor) showStatus(); else ask('on');
  }

  /** Hace `send(cuerpo)` con la contraseña y, si la cuenta usa la verificación, un código. Con
   *  `opts.password: false` solo pide el código. Si no vale, dice por qué y pregunta otra vez.
   *  Devuelve { res, data }, o null si se cancela. */
  async function prove(message, { password = true, ...opts }, send) {
    for (let value = '', error = ''; ;) {
      const code = !!ctx.currentUser.second_factor;
      let proof = {};
      if (password || code) {
        const answer = await ctx.showPrompt(message, password ? { ...opts, value, error, code }
          : { ...opts, error, label: t('Código de la aplicación o de recuperación'), type: 'text', autocomplete: 'one-time-code' });
        if (answer === null) return null;
        if (!password) proof = { code: answer };
        else proof = code ? { current: answer.value, code: answer.code } : { current: answer };
      }
      const res = await send(proof);
      const data = await res.json().catch(() => ({}));
      if (data.code !== 'second_factor' || !ctx.currentUser) return { res, data };
      ctx.currentUser.second_factor = true; // sin conexión no se sabía
      value = proof.current || '';
      error = t(data.error);
    }
  }

  /** Fin de la sesión: se quita lo que hubiera a la vista. */
  function reset() {
    clear();
    modal.hidden = true;
    const { resolve } = enrolling || {};
    enrolling = null;
    if (resolve) resolve(null);
  }

  function bind() {
    el('btnFactor').addEventListener('click', open);
    el('btnCloseFactor').addEventListener('click', cancel);
    for (const [id, which] of [['btnFactorPhone', 'phone'], ['btnFactorCodes', 'codes'], ['btnFactorOff', 'off']]) {
      el(id).addEventListener('click', () => ask(which));
    }
    document.getElementById('factorAsk').addEventListener('submit', ev => once(ev, () => start({
      current: el('factorPassword').value, ...(action !== 'on' && { code: el('factorAskCode').value }),
    })));
    document.getElementById('factorScan').addEventListener('submit', ev => once(ev, enable));
    for (const id of ['btnFactorBack', 'btnFactorStop']) el(id).addEventListener('click', cancel);
    for (const id of ['btnCopyKey', 'btnCopyCodes']) el(id).hidden = !navigator.clipboard; // solo con HTTPS o en este equipo
    el('btnCopyKey').addEventListener('click', () => copy(el('factorKey').textContent.replaceAll(' ', ''), 'factorKeyNote'));
    el('btnCopyCodes').addEventListener('click', () => copy(codes.join('\n'), 'factorCodesNote'));
    el('btnSaveCodes').addEventListener('click', download);
    el('btnFactorDone').addEventListener('click', () => finish(true));
    // Escape cancela, pero no cierra los códigos (no se vuelven a ver) ni saca de la cuenta.
    ctx.dialogs.guardModal(modal, undefined, () => {
      if (el('factorCodes').hidden && !(enrolling && enrolling.kind === 'required')) cancel();
    });
  }

  return { bind, open, enroll, prove, copy, reset };
}
