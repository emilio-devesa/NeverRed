// Regresión de accesibilidad de las pestañas principales (U-01).
// Es una comprobación estática del marcado: la navegación con teclado
// (flechas/Home/End) requiere validación manual en el navegador.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { setFieldError } from '../../js/core/util.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const ROOT = path.join(HERE, '../..');
const HTML = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const CSS = fs.readFileSync(path.join(ROOT, 'styles.css'), 'utf8');
// A-04.1: la lógica vive repartida en módulos; la comprobación estática se hace
// sobre el conjunto (app.js + js/**/*.mjs) para no depender de un monolito.
const JS = [
  fs.readFileSync(path.join(ROOT, 'app.js'), 'utf8'),
  ...fs.readdirSync(path.join(ROOT, 'js'), { recursive: true })
    .filter(f => f.endsWith('.mjs'))
    .map(f => fs.readFileSync(path.join(ROOT, 'js', f), 'utf8')),
].join('\n');
const VIEWS = ['inicio', 'contabilidad', 'presupuestos', 'herramientas'];
const SUBVIEWS = ['diario', 'mayor', 'cuentas', 'informes'];

/** Cada pestaña de una lista: id, panel, una sola seleccionada y una sola
 *  parada de tabulación; cada panel nombra su pestaña. */
function checkTablist(block, names, panelTag) {
  const tabs = [...block.matchAll(/<button[^>]*\brole="tab"[^>]*>/g)].map(m => m[0]);
  assert.equal(tabs.length, names.length);
  let selected = 0;
  let focusable = 0;
  names.forEach((view, i) => {
    const tag = tabs[i];
    assert.ok(tag.includes(`data-view="${view}"`), `la pestaña ${i + 1} debería ser ${view}`);
    assert.match(tag, new RegExp(`id="tab-${view}"`));
    assert.match(tag, new RegExp(`aria-controls="view-${view}"`));
    const on = /aria-selected="true"/.test(tag);
    assert.ok(on || /aria-selected="false"/.test(tag), `${view} sin aria-selected`);
    assert.equal(/tabindex="0"/.test(tag), on, `${view}: solo la seleccionada recibe el foco`);
    if (on) selected += 1;
    if (/tabindex="0"/.test(tag)) focusable += 1;
    assert.match(HTML, new RegExp(`<section id="view-${view}" class="${panelTag}[^"]*"[^>]*\\brole="tabpanel"[^>]*\\baria-labelledby="tab-${view}"`),
      `el panel ${view} no referencia su pestaña`);
  });
  assert.equal(selected, 1);
  assert.equal(focusable, 1);
}

test('las pestañas principales declaran el patrón ARIA completo', () => {
  const nav = HTML.match(/<nav class="tabs" role="tablist" aria-label="Secciones">[\s\S]*?<\/nav>/);
  assert.ok(nav, 'falta el tablist principal');
  checkTablist(nav[0], VIEWS, 'view');
  assert.match(nav[0], /data-view="inicio"[^>]*aria-selected="true"/, 'se entra por Inicio');
  // Los paneles principales están al mismo nivel: ninguno dentro de otro.
  for (const view of VIEWS) assert.doesNotMatch(HTML, new RegExp(`id="view-${view}" class="view sub`));
});

test('Contabilidad: subpestañas Diario, Mayor, Cuentas e Informes con el patrón ARIA y dentro de su panel', () => {
  const start = HTML.indexOf('<section id="view-contabilidad"');
  const end = HTML.indexOf('<!-- PRESUPUESTOS -->');
  assert.ok(start > 0 && end > start);
  const panel = HTML.slice(start, end);
  const list = panel.match(/<div class="toolbar-row subtabs" role="tablist" aria-label="Contabilidad">[\s\S]*?<\/div>/);
  assert.ok(list, 'falta el tablist de Contabilidad');
  checkTablist(list[0], SUBVIEWS, 'view sub');
  for (const view of SUBVIEWS) assert.ok(panel.includes(`<section id="view-${view}" class="view sub`), `${view} fuera de Contabilidad`);
  assert.match(list[0], /data-view="diario"[^>]*aria-selected="true"/, 'la primera vez se abre el Diario');
  assert.match(panel, /<section id="view-diario" class="view sub active"/);
  // Cada subvista conserva su título: el lector de pantalla sabe dónde está.
  for (const h of ['Libro diario', 'Libro mayor', 'Plan de cuentas', 'Informes']) assert.ok(panel.includes(`<h2>${h}</h2>`), h);
  // Presupuestos ya no está en Informes: tiene su panel.
  assert.ok(!panel.includes('id="budgetsBox"'));
  assert.match(HTML, /<section id="view-presupuestos"[\s\S]*?<h2>Presupuestos del mes<\/h2>[\s\S]*?id="budgetsBox"/);
});

test('menú «Tu cuenta»: nombre accesible, grupos con etiqueta y estado siempre visible', () => {
  const menu = HTML.slice(HTML.indexOf('<details class="menu" id="accountMenu">'), HTML.indexOf('</details>', HTML.indexOf('id="accountMenu"')));
  assert.ok(menu.length > 0, 'falta el menú de la cuenta');
  // El botón se nombra aunque aún no haya usuario (antes de entrar).
  assert.match(menu, /<summary class="btn ghost"[^>]*><span class="sr-only">Tu cuenta: <\/span><span id="accountName"><\/span><\/summary>/);
  const groups = [...menu.matchAll(/<div class="menu-group[^"]*" role="group" aria-labelledby="([^"]+)">/g)].map(m => m[1]);
  assert.deepEqual(groups, ['menuAccountLabel', 'menuDataLabel', 'menuDangerLabel']);
  for (const id of groups) assert.match(menu, new RegExp(`<p class="menu-label" id="${id}"[^>]*>[^<]+</p>`), id);
  // Todos los controles del menú son botones de verdad, con texto.
  for (const b of menu.matchAll(/<button\b[^>]*>([^<]*)<\/button>/g)) {
    assert.match(b[0], /type="button"/, b[0]);
    assert.ok(b[1].trim(), `botón sin texto: ${b[0]}`);
  }
  // Las píldoras de sincronización y cuadre quedan fuera del menú, a la vista.
  const top = HTML.slice(HTML.indexOf('<div class="top-actions">'), HTML.indexOf('<details class="menu" id="accountMenu">'));
  assert.match(top, /id="syncBadge"[^>]*role="status"[^>]*aria-live="polite"/);
  assert.match(top, /id="balanceBadge"/);
  assert.ok(!menu.includes('syncBadge') && !menu.includes('balanceBadge'));
  // Salir es lo último del menú.
  assert.match(menu, /<button id="btnLogout"[^>]*>Salir<\/button>\s*<\/div>\s*$/);
});

test('el estado de sincronización se anuncia y la app tiene enlace de salto', () => {
  assert.match(HTML, /id="syncBadge"[\s\S]*?role="status"[\s\S]*?aria-live="polite"/);
  assert.match(HTML, /<a class="skip-link" href="#main">Saltar al contenido<\/a>/);
  assert.match(HTML, /<main id="main" tabindex="-1">/);
});

test('todos los diálogos declaran su título y no se usa prompt() nativo', () => {
  const dialogs = [...HTML.matchAll(/<[^>]*\brole="(?:dialog|alertdialog)"[^>]*>/g)]
    .map(m => m[0]);
  assert.ok(dialogs.length >= 10, 'faltan diálogos por revisar');
  for (const tag of dialogs) {
    assert.match(tag, /aria-labelledby="[^"]+"/, `diálogo sin título: ${tag}`);
  }
  assert.match(HTML, /id="promptModal"[\s\S]*?role="dialog"[\s\S]*?aria-labelledby="promptTitle"/);
  assert.match(HTML, /<input type="password" id="promptInput"/);
  assert.ok(!/\bprompt\(/.test(JS), 'app.js sigue usando prompt() nativo');
});

test('la trampa de foco cubre el acceso y los modales restauran el foco (U-07)', () => {
  // El overlay de acceso no usa .modal-backdrop: debe entrar en la trampa.
  assert.match(JS, /querySelectorAll\('\.modal-backdrop, \.auth-overlay'\)/);
  // El modal visible que está encima es el último del DOM.
  assert.match(JS, /\.filter\(m => !m\.hidden\);\n\s*\}/);
  assert.match(JS, /const open = openDialogs\(\)\.pop\(\)/);
  // Abrir/cerrar por los helpers que guardan y devuelven el foco.
  assert.match(JS, /function openModal\(modal\)/);
  assert.match(JS, /function closeModal\(modal\)/);
  assert.match(JS, /const modalReturnFocus = new WeakMap\(\)/);
  assert.match(JS, /modalReturnFocus\.get\(modal\)/);
  assert.match(JS, /back\.isConnected && back\.offsetParent !== null\) \{/);
  assert.ok(!/authOverlay\.hidden\s*=/.test(JS),
    'el acceso debe abrirse y cerrarse con openModal/closeModal');
  // El fondo queda inerte mientras el acceso bloquea la app.
  assert.match(JS, /function setBackgroundInert\(on\)/);
  assert.match(JS, /setAttribute\('inert'/);
  // Al abrir el acceso se enfoca un campo real.
  assert.match(JS, /function focusAuth\(\)/);
  for (const fn of ['showForms', 'showLoadFailure', 'noServer', 'askTerms', 'endSession', 'boot']) {
    assert.match(JS, new RegExp(`function ${fn}\\(`), `falta ${fn}`);
  }
});

test('U-35: los diálogos con datos son formularios: Intro hace lo mismo que su botón', () => {
  for (const [form, button] of [['entryForm', 'btnSaveEntry'], ['accountForm', 'btnSaveAcc'], ['welcomeForm', 'btnStartWelcome'],
    ['passwordForm', 'btnSavePw'], ['resetStepEmail', 'btnSendReset'], ['resetStepNew', 'btnConfirmReset'],
    ['formRegister', 'btnRegister'], ['formLogin', 'btnLogin'], ['codeForm', 'btnCode'],
    ['factorAsk', 'btnFactorAsk'], ['factorScan', 'btnFactorOn']]) {
    const html = new RegExp(`<form id="${form}"[\\s\\S]*?</form>`).exec(HTML)[0];
    const buttons = html.match(/<button[^>]*>/g);
    assert.deepEqual(buttons.filter(b => b.includes('type="submit"')).map(b => /id="(\w+)"/.exec(b)[1]), [button], form);
    for (const b of buttons) assert.match(b, /type="(submit|button)"/, `sin tipo, también envía: ${b}`);
    assert.match(JS, new RegExp(`getElementById\\('${form}'\\)\\.addEventListener\\('submit'`), form);
  }
  // Los botones que se añaden al asiento van dentro de su formulario.
  assert.match(JS, /<button class="btn ghost small" type="button" title="\$\{t\('Quitar línea'\)\}">/);
});

test('U-37: cada contraseña nueva se puede ver, y el gestor sabe de quién es', () => {
  const fresh = [...HTML.matchAll(/<input type="password" id="(\w+)"[^>]*autocomplete="new-password"/g)].map(m => m[1]);
  assert.deepEqual(fresh.sort(), ['pwNew', 'regPassword', 'resetNew']);
  for (const id of fresh) assert.ok(HTML.includes(`<input type="checkbox" data-show-password="${id}" /> Mostrar contraseña</label>`), id);
  assert.match(HTML, /<form id="passwordForm"[\s\S]{0,200}<input type="email" id="pwUser" autocomplete="username" hidden \/>/);
});

test('U-40: ninguna respuesta sobre la telemetría destaca ni recibe el foco', () => {
  const [no, yes] = ['btnConsentNo', 'btnConsentYes'].map(id => new RegExp(`<button ([^>]*) id="${id}">`).exec(HTML)[1]);
  assert.equal(yes, no);
  assert.match(HTML, /<h3 id="consentTitle" tabindex="-1">/);
  assert.match(JS, /openWhenFree\(ctx\.telemetry\.consentModal, 'consentTitle'\)/);
  assert.doesNotMatch(JS, /btnConsentYes'\)\.focus/);
});

test('U-48: «Iniciar sesión» y «Registrarse» son pestañas, cada una con su panel', () => {
  const list = /<div class="auth-tabs" id="authTabs" role="tablist" aria-label="[^"]+">([\s\S]*?)<\/div>/.exec(HTML)[1];
  const tabs = [...list.matchAll(/<button [^>]*id="(\w+)"[^>]*role="tab" aria-selected="(true|false)" aria-controls="(\w+)" tabindex="(-?\d)"/g)];
  assert.deepEqual(tabs.map(m => m.slice(1)), [['tabLogin', 'true', 'panelLogin', '0'], ['tabRegister', 'false', 'panelRegister', '-1']]);
  for (const [, tab, , panel] of tabs) assert.ok(HTML.includes(`<div id="${panel}" role="tabpanel" aria-labelledby="${tab}"`), panel);
});

test('los gráficos tienen nombre accesible y los canvas no se anuncian dos veces', () => {
  // RC-34: role="img" exige nombre propio; los <title> de los puntos no valen
  // porque role="img" hace presentacionales sus descendientes.
  const svgs = [...JS.matchAll(/<svg[^>]*\brole="img"[^>]*>/g)].map(m => m[0]);
  // Sin contar cuántos hay: cada gráfico nuevo tiene que traer su nombre.
  assert.ok(svgs.length > 0, 'no se encuentran los gráficos SVG');
  assert.ok(JS.includes('<div role="img" aria-label="'), 'faltan los gráficos en HTML');
  assert.doesNotMatch(JS, /<div role="img"(?! aria-label=")/, 'gráfico en HTML sin nombre');
  for (const tag of svgs) assert.match(tag, /aria-label="[^"]+"/, `SVG sin nombre: ${tag}`);

  // RC-35: el canvas es decorativo; los datos equivalentes están en la tabla
  // o en el resumen textual que lo acompaña.
  const canvases = [...HTML.matchAll(/<canvas[^>]*>/g)].map(m => m[0]);
  assert.equal(canvases.length, 3, 'faltan los tres canvas');
  for (const tag of canvases) assert.match(tag, /aria-hidden="true"/, `canvas sin ocultar: ${tag}`);
});

test('las tablas tienen nombre accesible y cabeceras con scope', () => {
  const labelled = tag => assert.match(tag, /aria-label="[^"]+"/, `tabla sin nombre: ${tag}`);
  const scoped = tag => assert.match(tag, /scope="(?:col|row)"/, `cabecera sin scope: ${tag}`);

  for (const m of HTML.matchAll(/<table[^>]*>/g)) labelled(m[0]);
  for (const m of HTML.matchAll(/<th(?=[\s>])[^>]*>/g)) scoped(m[0]);
  const dynamic = [...JS.matchAll(/<table[^>]*>/g)].map(m => m[0]);
  assert.ok(dynamic.length >= 8, 'faltan tablas generadas por revisar');
  for (const tag of dynamic) labelled(tag);
  for (const m of JS.matchAll(/<th(?=[\s>])[^>]*>/g)) scoped(m[0]);
});

test('los formularios asocian sus errores y no hay tabindex positivo', () => {
  const ERRORS = ['quickError', 'regError', 'loginError', 'entryError', 'accError',
    'pwError', 'resetError', 'resetError2', 'marketError', 'marketKeyError',
    'loanError', 'yieldError', 'csvError', 'promptError', 'codeError', 'factorAskError', 'factorError'];
  for (const id of ERRORS) {
    assert.match(HTML + JS, new RegExp(`aria-describedby="[^"]*\\b${id}\\b`),
      `ningún campo describe ${id}`);
    assert.match(HTML, new RegExp(`id="${id}"[^>]*role="alert"`),
      `el error ${id} no se anuncia`);
  }
  // Toda referencia aria-describedby debe apuntar a un id existente.
  for (const m of HTML.matchAll(/aria-describedby="([^"]+)"/g)) {
    for (const id of m[1].split(/\s+/)) {
      assert.match(HTML, new RegExp(`id="${id}"`), `falta el destino ${id}`);
    }
  }
  assert.ok(!/tabindex="[1-9]/.test(HTML + JS), 'hay un tabindex positivo');
});

test('los encabezados de cada vista no saltan de nivel', () => {
  for (const view of VIEWS) {
    const section = HTML.match(new RegExp(`<section id="view-${view}"[\\s\\S]*?</section>`));
    assert.ok(section, `falta la vista ${view}`);
    const levels = [...section[0].matchAll(/<h([1-6])\b/g)].map(m => Number(m[1]));
    assert.ok(levels.length, `la vista ${view} no tiene encabezados`);
    assert.equal(levels[0], 2, `la vista ${view} debe empezar en h2`);
    for (let i = 1; i < levels.length; i += 1) {
      assert.ok(levels[i] <= levels[i - 1] + 1,
        `la vista ${view} salta de h${levels[i - 1]} a h${levels[i]}`);
    }
  }
});

test('el movimiento reducido desactiva animaciones (RC-37)', () => {
  assert.match(CSS, /@media\s*\(prefers-reduced-motion:\s*reduce\)/);
  assert.match(CSS, /animation-duration:\s*\.01ms\s*!important/);
  assert.match(CSS, /transition-duration:\s*\.01ms\s*!important/);
});

test('setFieldError sincroniza el texto y aria-invalid', () => {
  const attrs = new Map();
  const fields = [{
    setAttribute(name, value) { attrs.set(name, value); },
    removeAttribute(name) { attrs.delete(name); },
  }];
  const previous = globalThis.document;
  globalThis.document = {
    querySelectorAll(selector) {
      assert.equal(selector, '[aria-describedby~="err"]');
      return fields;
    },
  };
  try {
    const err = { id: 'err', textContent: '' };
    setFieldError(err, 'Fallo');
    assert.equal(err.textContent, 'Fallo');
    assert.equal(attrs.get('aria-invalid'), 'true');
    setFieldError(err, '');
    assert.equal(err.textContent, '');
    assert.ok(!attrs.has('aria-invalid'));
  } finally {
    globalThis.document = previous;
  }
});
