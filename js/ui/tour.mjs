/* NeverRed — recorrido de primeros pasos (N-19).
 *
 * Nueve pasos con los datos de verdad del usuario. En cada uno la página queda oscurecida, menos
 * lo que toca usar, y una ficha lo explica. No cambia de vista ni rellena nada: señala y espera.
 * Con un diálogo delante se aparta, y si lo que señala no está a la vista no oscurece nada.
 */
import { STORAGE_KEY } from '../core/constants.mjs';
import { currentLang, N_, t } from '../i18n/i18n.mjs';

const GAP = 12;     // px libres alrededor de la ficha
const NARROW = 720; // hasta este ancho la cabecera no es fija (styles.css) y la ficha va abajo
const BOOK = ['diario', 'mayor', 'cuentas', 'informes']; // las vistas de «Contabilidad»

const accountsOf = (...types) => state => state.accounts.filter(a => types.includes(a.type)).length;

/** El último asiento creado, si se ve; si no, el primero que haya o la lista vacía. */
function lastEntry({ state }) {
  const list = document.getElementById('diarioList');
  const last = state.entries.reduce((a, b) => (a && a.n > b.n ? a : b), null);
  const edit = last && [...list.querySelectorAll('[data-edit]')].find(b => b.dataset.edit === last.id);
  return (edit && edit.closest('.entry')) || list.querySelector('.entry') || list;
}

/** El botón del menú de la cuenta y, una vez abierto, sus opciones. */
function accountMenu() {
  const menu = document.getElementById('accountMenu');
  return menu.querySelector(menu.open ? '.menu-list' : 'summary');
}

/** `target` es lo que se señala en `view`. `made` cambia al guardar lo que pide el paso; sin él,
 *  solo se lee. `help` sale en `note`, dentro del diálogo del paso. Sin `act`, hay que pulsar
 *  lo señalado; `then` es lo que se dice con el menú ya abierto. `demo` es el texto en la demo,
 *  que no tiene la verificación en dos pasos. */
export const STEPS = [
  {
    view: 'cuentas', target: 'btnNewAccount', made: accountsOf('Activo', 'Pasivo'), note: 'accountTour',
    title: N_('Tus cuentas y sus saldos'),
    text: N_('Una cuenta es algo que tienes (el banco, efectivo, una casa) o que debes (una tarjeta, un préstamo). Ya hay varias de partida: añade una tuya, con su saldo de hoy.'),
    help: N_('«Activo» es lo que tienes y «Pasivo», lo que debes. Con el saldo de hoy, tu patrimonio inicial se calcula solo: lo que tienes menos lo que debes.'),
  },
  {
    view: 'cuentas', target: 'btnNewAccount', made: accountsOf('Gasto'), note: 'accountTour',
    title: N_('Tus categorías de gasto'),
    text: N_('Dicen en qué se va el dinero. Cada una es una cuenta de tipo «Gasto». Ya hay algunas de partida: añade una que te falte.'),
    help: N_('Ponle un nombre y elige el tipo «Gasto». Para una categoría de ingreso se hace igual, con el tipo «Ingreso».'),
  },
  {
    view: 'diario', target: 'btnNewEntry2', made: state => state.entries.length, note: 'entryTour',
    title: N_('Apunta un asiento'),
    text: N_('Un asiento dice de dónde sale el dinero y a dónde va, así que toca dos cuentas o más. Prueba con uno de verdad: una compra, tu sueldo o una transferencia.'),
    help: N_('Al debe va la cuenta que recibe el dinero o el gasto; al haber, la cuenta de la que sale. Una compra pagada con el banco: el gasto al debe y el banco al haber, con el mismo importe.'),
  },
  {
    view: 'diario', target: lastEntry,
    title: N_('El libro diario'),
    text: N_('Guarda todos tus asientos, mes a mes, con el último arriba.'),
    act: N_('En cada asiento, el debe y el haber suman lo mismo. Con sus botones puedes corregirlo, duplicarlo o repetirlo cada mes.'),
  },
  {
    view: 'mayor', target: 'view-mayor',
    title: N_('El libro mayor'),
    text: N_('Los mismos movimientos, pero cuenta por cuenta: lo que ha entrado, lo que ha salido y el saldo que queda después de cada uno.'),
    act: N_('Elige otra cuenta en la lista y mira cómo cambia su saldo.'),
  },
  {
    view: 'informes', target: 'reportsTop',
    title: N_('Los informes'),
    text: N_('Resumen tu libro. El balance dice lo que tienes, lo que debes y la diferencia, que es tu patrimonio. La cuenta de resultados, lo que ganas menos lo que gastas.'),
    act: N_('Más abajo tienes en qué se van tus ingresos, tu tasa de ahorro y lo que gastas cada día.'),
  },
  {
    view: 'presupuestos', target: 'budgetsBox', made: state => JSON.stringify(state.budgets),
    title: N_('Tus presupuestos'),
    text: N_('Pon un límite al mes a una categoría de gasto. NeverRed te avisa al llegar al 80 % y también si te pasas.'),
    act: N_('Escribe un límite en la categoría que quieras.'),
  },
  {
    view: 'herramientas', target: 'view-herramientas',
    title: N_('Mercado y simuladores'),
    text: N_('En «Mercado» sigues el precio de tus valores: necesita una clave gratuita, que pides tú. Los simuladores calculan la cuota de un préstamo o lo que puede rendir un ahorro.'),
    act: N_('Prueba lo que quieras: nada de aquí cambia tu libro.'),
  },
  {
    target: accountMenu,
    title: N_('Otras opciones'),
    text: N_('En el menú de tu cuenta están las copias («Exportar»), las versiones guardadas («Historial»), la verificación en dos pasos, el idioma y la moneda.'),
    demo: N_('En el menú de tu cuenta están las copias («Exportar»), las versiones guardadas («Historial»), el idioma y la moneda.'),
    act: N_('Abre el menú de tu cuenta.'),
    then: N_('Para repetir este recorrido, elige «Primeros pasos».'),
  },
];

/** La pestaña que falta por pulsar para llegar a `view`, o '' si ya está abierta. */
export function nextTab(view, active) {
  if (!view || view === active) return '';
  return BOOK.includes(view) && !BOOK.includes(active) ? 'contabilidad' : view;
}

/** Dónde va la ficha sin tapar lo señalado: a su lado y, si no cabe, en una esquina. En pantallas
 *  estrechas, abajo; arriba solo si abajo lo taparía. */
export function chooseSide(hole, card, view) {
  const narrow = view.width <= NARROW;
  if (!hole) return narrow ? 'bottom' : 'corner';
  const tall = card.height + 2 * GAP, wide = card.width + 2 * GAP;
  const below = view.height - hole.bottom >= tall, above = hole.top >= tall;
  if (narrow) return !below && above ? 'top' : 'bottom';
  if (below) return 'below';
  if (view.width - hole.right >= wide) return 'right';
  if (hole.left >= wide) return 'left';
  return above ? 'above' : 'corner';
}

/** Posición de la ficha en ese lado, siempre dentro de la ventana. */
export function cardAt(side, hole, card, view) {
  if (side === 'corner') return { right: 2 * GAP, bottom: 2 * GAP };
  const middle = (view.width - card.width) / 2;
  if (side === 'bottom') return { left: middle, bottom: GAP };
  if (side === 'top') return { left: middle, top: GAP };
  const inside = (at, size, max) => Math.max(GAP, Math.min(at, max - size - GAP));
  const left = { right: hole.right + GAP, left: hole.left - GAP - card.width }[side] ?? hole.left;
  const top = { below: hole.bottom + GAP, above: hole.top - GAP - card.height }[side] ?? hole.top;
  return { left: inside(left, card.width, view.width), top: inside(top, card.height, view.height) };
}

export function createTour(ctx) {
  const layer = document.getElementById('tour');
  const hole = document.getElementById('tourHole');
  const card = document.getElementById('tourCard');
  const nextButton = document.getElementById('btnTourNext');
  const menu = document.getElementById('accountMenu');
  const topbar = document.querySelector('.topbar');

  let step = 0;       // paso en curso, desde el 1; 0 = no hay recorrido
  let before;         // lo que daba `made` al empezar el paso
  let done = false;   // ya se ha guardado lo que pide
  let spot = null;    // el elemento señalado
  let stage = '';     // lo que dice ahora la ficha: solo se reescribe y se enfoca si cambia
  let side = '';      // dónde va la ficha; no cambia al deslizar la página
  let width = document.documentElement.clientWidth; // para saber si se ha girado el móvil
  let movedAt = 0;    // cuándo ha pasado de paso por su cuenta
  let observer = null;
  let comeBack = 0, advance = 0, retry = 0; // temporizadores
  let unsaved = null; // { id, step }: de qué usuario y qué paso le falta por saber al servidor
  let sending = false;

  /* ---------- Por qué paso va ---------- */
  const key = id => STORAGE_KEY + ':tour:' + id;
  function forget(id) { try { localStorage.removeItem(key(id)); } catch {} }

  /** En la cuenta, para seguir en otro equipo; aquí, solo hasta que el servidor lo confirme. */
  function remember(n) {
    const user = ctx.currentUser;
    if (user.tour === n) return;
    user.tour = n;
    unsaved = { id: user.id, step: n };
    try { localStorage.setItem(key(user.id), String(n)); } catch {}
    send();
  }

  async function send() {
    clearTimeout(retry);
    const job = unsaved;
    if (sending || !job || !ctx.currentUser || ctx.currentUser.id !== job.id) return;
    sending = true;
    let status = 0;
    try {
      status = (await fetch(ctx.api('/api/me'), {
        method: 'PUT', headers: ctx.authHeaders(), body: JSON.stringify({ tour: job.step }),
      })).status;
    } catch {}
    sending = false;
    if (unsaved !== job) { send(); return; } // ha cambiado de paso mientras tanto
    if (status === 200) { unsaved = null; forget(job.id); }
    else if (!status || status >= 500) retry = setTimeout(send, 30000);
  }

  /** Al entrar: sigue donde se quedó y, en una cuenta recién creada, empieza. */
  function enter(isNew) {
    const user = ctx.currentUser;
    let left = null;
    try { left = localStorage.getItem(key(user.id)); } catch {}
    if (left !== null) {
      user.tour = parseInt(left, 10) || 0;
      unsaved = { id: user.id, step: user.tour };
      send();
    }
    const n = user.tour || (isNew ? 1 : 0);
    if (n > 0) start(n);
  }

  /** Fin de la sesión. Con `keep` ha caducado: el paso sin confirmar espera a la próxima. */
  function end(keep) {
    stop();
    clearTimeout(retry);
    if (unsaved && !keep) forget(unsaved.id);
    unsaved = null;
  }

  /* ---------- Pasos ---------- */
  function start(n) {
    stop();
    observer = new MutationObserver(refresh);
    observer.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden', 'class', 'open'] });
    go(Math.min(n, STEPS.length));
  }

  function go(n) {
    clearTimeout(advance);
    advance = 0;
    step = n;
    done = false;
    stage = '';
    const { made } = STEPS[n - 1];
    before = made && made(ctx.state);
    remember(n);
    refresh();
  }

  function stop() {
    step = 0;
    if (observer) observer.disconnect();
    observer = null;
    hide();
    explain(null);
  }

  /** Terminado o dejado: no vuelve a abrirse solo. */
  function close() {
    const back = menu.contains(spot) ? menu.querySelector('summary')
      : spot && spot.matches('button') ? spot : document.getElementById('main');
    remember(-1);
    stop();
    menu.open = false;
    back.focus({ preventScroll: true });
  }

  /* ---------- Lo que se ve ---------- */
  /** Pone el recorrido al día con la página: se llama con cada cambio que haya en ella. */
  function refresh() {
    if (!step) return;
    try {
      if (ctx.dialogs.openDialogs().length || !document.getElementById('conflictBar').hidden) hide();
      else if (!layer.hidden) paint();
      // Tras la bienvenida viene la pregunta de la telemetría: sin esta espera asomaría entre las dos.
      else comeBack ||= setTimeout(() => { comeBack = 0; layer.hidden = false; refresh(); }, 80);
    } catch (e) {
      stop(); // antes sin recorrido que con la página bloqueada
      throw e;
    }
    if (observer) observer.takeRecords(); // lo que acaba de cambiar aquí
  }

  function hide() {
    clearTimeout(comeBack);
    clearTimeout(advance);
    comeBack = advance = 0;
    if (layer.hidden) return;
    layer.hidden = true;
    stage = '';
    light(null);
    ctx.dialogs.setSpotlight(null);
    document.body.style.paddingBottom = document.documentElement.style.scrollPadding = '';
  }

  function light(el) {
    if (el === spot) return;
    if (spot) spot.classList.remove('tour-target');
    spot = el;
    if (spot) spot.classList.add('tour-target');
  }

  /** ¿Está escribiendo en lo señalado? Entonces no se le quita el foco ni se pasa de paso. */
  function typing() {
    const el = document.activeElement;
    return !!spot && !!el && spot.contains(el) && el.matches('input, select, textarea');
  }

  function paint() {
    const info = STEPS[step - 1];
    const tab = nextTab(info.view, ctx.nav.activeView);
    const goal = tab ? document.querySelector(`[role="tab"][data-view="${tab}"]`)
      : typeof info.target === 'string' ? document.getElementById(info.target) : info.target(ctx);
    light(goal && goal.getClientRects().length ? goal : null);
    done ||= !!info.made && info.made(ctx.state) !== before;
    // Con Tab, primero lo que hay que hacer: lo señalado o, si solo es para mirar, la ficha.
    const press = !!spot && spot.matches('button, summary');
    ctx.dialogs.setSpotlight(spot && (press || info.made ? [spot, card] : [card, spot]));
    const now = [step, tab, done, menu.open, !!spot, currentLang()].join();
    if (now !== stage) {
      const first = !stage;
      stage = now;
      write(info, tab, first);
      reveal();
    }
    place();
    if (done && !advance) {
      advance = setTimeout(() => {
        advance = 0;
        if (typing()) return; // al salir de la casilla se vuelve a mirar
        movedAt = Date.now();
        go(step + 1);
      }, 1200);
    }
  }

  function write(info, tab, first) {
    const put = (id, text) => {
      const el = document.getElementById(id);
      el.textContent = text; // vacío, y no solo oculto: describe al título
      el.hidden = !text;
    };
    const waiting = !!tab || (!!info.made && !done);
    const act = tab || !info.act ? (spot ? t('Pulsa «{name}».', { name: spot.textContent.trim() }) : '')
      : t(info.then && menu.open ? info.then : info.act);
    put('tourCount', t('Paso {n} de {total}', { n: step, total: STEPS.length }));
    put('tourText', t((ctx.isDemo && info.demo) || info.text));
    put('tourFoot', step === 1 ? t('Lo que crees se guarda en tu libro. Puedes dejar el recorrido y repetirlo desde el menú de tu cuenta, en «Primeros pasos».') : '');
    put('tourAct', done ? '' : act);
    document.getElementById('tourDone').textContent = done ? t('✓ Hecho') : '';
    document.getElementById('btnTourBack').hidden = step === 1;
    nextButton.textContent = step === STEPS.length ? t('Terminar') : waiting ? t('Saltar paso') : t('Siguiente');
    nextButton.className = waiting ? 'btn ghost' : 'btn primary';
    explain(info);
    // Un título nuevo cada vez: el lector de pantalla no repite el que ya tiene el foco.
    const old = document.getElementById('tourTitle');
    const title = old.cloneNode(false);
    title.textContent = t(info.title);
    title.setAttribute('aria-describedby', first ? 'tourCount tourText tourFoot tourAct tourDone' : 'tourAct tourDone');
    old.replaceWith(title);
    if (typing()) return;
    card.style.visibility = ''; // si estaba apartada por el teclado, no recibiría el foco
    title.focus({ preventScroll: true });
  }

  /** La explicación del paso dentro de su diálogo; fuera de él, nada. */
  function explain(info) {
    for (const { note } of STEPS) {
      if (!note) continue;
      const el = document.getElementById(note);
      el.textContent = info && info.note === note ? t(info.help) : '';
      el.hidden = !el.textContent;
    }
  }

  /* ---------- Dónde va ---------- */
  /** Hasta dónde llega la cabecera cuando está fija: lo de debajo no se ve. */
  const underTopbar = () => (getComputedStyle(topbar).position === 'sticky' ? topbar.getBoundingClientRect().bottom : 0);

  /** Lo señalado, con algo de aire. */
  function area() {
    const { left, top, right, bottom } = spot.getBoundingClientRect();
    return { left: left - 6, right: right + 6, bottom: bottom + 6, top: topbar.contains(spot) ? top - 6 : Math.max(top - 6, underTopbar()) };
  }

  /** ¿Está abierto el teclado en pantalla? Encoge y mueve lo que se ve, pero no la ventana. */
  function keyboard() {
    const seen = window.visualViewport;
    return !!seen && seen.height * seen.scale < document.documentElement.clientHeight - 120;
  }

  function place() {
    if (layer.hidden) return;
    // La capa empieza en la esquina de lo que se ve, salvo en el iPhone con el teclado abierto, que la mueve.
    const { left: x0, top: y0 } = layer.getBoundingClientRect();
    const px = (v, from = 0) => (v === undefined ? 'auto' : Math.round(v - from) + 'px');
    // El aviso de versión nueva también va abajo: la ficha se queda por encima.
    const notice = document.getElementById('updateNotice');
    const lift = notice.hidden ? 0 : notice.offsetHeight + GAP;
    const view = { width: document.documentElement.clientWidth, height: window.innerHeight - lift };
    const size = { width: card.offsetWidth, height: card.offsetHeight };
    card.classList.toggle('tight', card.scrollHeight > card.clientHeight);
    const box = spot && area();
    hole.hidden = !box;
    if (box) Object.assign(hole.style, { left: px(box.left, x0), top: px(box.top, y0), width: px(box.right - box.left), height: px(Math.max(0, box.bottom - box.top)) });
    side ||= chooseSide(box, size, view);
    const { left, top, right, bottom } = cardAt(side, box, size, view);
    Object.assign(card.style, { left: px(left, x0), top: px(top, y0), right: px(right), bottom: px(bottom === undefined ? bottom : bottom + lift) });
    // Entre la cabecera y el teclado no caben la casilla y la ficha: se aparta mientras se escribe (U-66).
    card.style.visibility = typing() && keyboard() ? 'hidden' : '';
    // La ficha va encima de la página: sitio para llegar al final deslizando y para que lo que
    // recibe el foco, o se lleva a la vista, no quede debajo de ella ni de la cabecera.
    const room = size.height + 3 * GAP, header = underTopbar() + 2 * GAP;
    document.body.style.paddingBottom = px(room);
    document.documentElement.style.scrollPadding = side === 'top' ? `${px(header + room)} 0 ${px(GAP)}` : `${px(header)} 0 ${px(room + lift)}`;
  }

  /** Lleva lo señalado a la vista, con sitio para la ficha; si no caben los dos, se ve desde arriba. */
  function reveal() {
    side = 'bottom'; // primero se le hace sitio abajo; después se elige el suyo
    place();
    if (topbar.contains(spot)) window.scrollTo({ top: 0, behavior: 'instant' });
    if (spot) spot.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'instant' });
    side = '';
  }

  /** Al girar el móvil o cambiar el ancho, lo señalado puede quedar lejos o debajo de la ficha. Si
   *  solo cambia el alto es el teclado o la barra del navegador, y la página no se mueve. */
  function resized() {
    const turned = width !== document.documentElement.clientWidth;
    width = document.documentElement.clientWidth;
    side = '';
    if (turned && !layer.hidden && !typing()) reveal();
    place();
  }

  /* ---------- Cableado ---------- */
  function onKey(ev) {
    if (layer.hidden) return;
    // Las flechas abrirían otra pestaña, y toca la señalada.
    if (ev.target === spot && /^(Arrow(Left|Right)|Home|End)$/.test(ev.key)) { ev.stopPropagation(); return; }
    if (ev.key !== 'Escape' || ev.repeat) return;
    // Escape cierra antes un menú abierto y vacía antes un buscador.
    if (ev.target.closest('details[open]') || (ev.target.type === 'search' && ev.target.value)) return;
    close();
  }

  function bind() {
    document.getElementById('btnTour').addEventListener('click', () => start(1));
    document.getElementById('btnTourLeave').addEventListener('click', close);
    document.getElementById('btnTourBack').addEventListener('click', () => go(step - 1));
    nextButton.addEventListener('click', () => {
      // Iba para el paso que acaba de pasar solo.
      if (Date.now() - movedAt < 500) return;
      if (step === STEPS.length) close(); else go(step + 1);
    });
    card.addEventListener('click', ev => ev.stopPropagation()); // un clic fuera del menú lo cierra (nav.mjs)
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('focusout', () => { if (done) setTimeout(refresh, 0); });
    window.addEventListener('scroll', place, { passive: true, capture: true });
    window.addEventListener('resize', resized);
    for (const type of ['resize', 'scroll']) window.visualViewport?.addEventListener(type, place);
    window.addEventListener('online', send);
  }

  return { bind, enter, end, start };
}
