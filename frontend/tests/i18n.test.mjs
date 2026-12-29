// Idiomas (2.15.0): tablas de traducción completas y coherentes, y el
// comportamiento de t()/tn()/detectLang().
import { describe, it, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { LANGS, LOCALES, detectLang, loadLang, serverText, t, tn, useTable, currentLang } from '../../js/i18n/i18n.mjs';
import { createDomTranslator, createThemeLabel } from '../../js/i18n/dom.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = p => readFileSync(join(ROOT, p), 'utf8');
const LANG_CODES = Object.keys(LANGS).filter(c => c !== 'es');
const TABLES = Object.fromEntries(LANG_CODES.map(c => [c, JSON.parse(read(`js/i18n/${c}.json`))]));

const PH = /\{\w+\}/g;
const TAG = /<\/?\d+\/?>/g;
const set = (s, re) => [...new Set(s.match(re) || [])].sort();
const forms = v => (typeof v === 'string' ? [v] : Object.values(v));

/** Los archivos del frontal que pintan textos. */
function sourceFiles() {
  const files = ['app.js'];
  const walk = dir => {
    for (const e of readdirSync(join(ROOT, dir), { withFileTypes: true })) {
      const p = `${dir}/${e.name}`;
      if (e.isDirectory()) { if (e.name !== 'i18n') walk(p); } else if (p.endsWith('.mjs')) files.push(p);
    }
  };
  walk('js');
  return files;
}
const STR = String.raw`'((?:[^'\\\n]|\\.)*)'`;
const ONE = new RegExp(String.raw`\b(?:t|N_)\(\s*` + STR, 'g');
const TWO = new RegExp(String.raw`\btn\([^,]+,\s*` + STR + String.raw`,\s*` + STR, 'g');

/** Claves literales de t('…'), N_('…') y tn(n, '…', '…') en el código del frontal. */
function sourceKeys() {
  const unq = s => s.replace(/\\(.)/g, (m, c) => ({ n: '\n', "'": "'", '\\': '\\' }[c] ?? c));
  const keys = new Set();
  for (const f of sourceFiles()) {
    const src = read(f);
    for (const m of src.matchAll(ONE)) keys.add(unq(m[1]));
    for (const m of src.matchAll(TWO)) { keys.add(unq(m[1])); keys.add(unq(m[2])); }
  }
  return keys;
}

describe('tablas de idioma', () => {
  it('hay una tabla por idioma, con su región de Intl', () => {
    assert.deepEqual(Object.keys(LANGS), Object.keys(LOCALES));
    assert.deepEqual(LANG_CODES.sort(), ['de', 'en', 'fr', 'gl', 'it', 'ja', 'pt', 'ru', 'zh']);
    for (const c of Object.keys(LOCALES)) assert.doesNotThrow(() => new Intl.NumberFormat(LOCALES[c]));
  });

  it('cada traducción conserva marcadores, etiquetas y espacios de los extremos', () => {
    for (const [code, table] of Object.entries(TABLES)) {
      for (const [key, value] of Object.entries(table)) {
        assert.ok(typeof value === 'string' || (value && typeof value.other === 'string'), `${code}: ${key}`);
        for (const f of forms(value)) {
          assert.ok(f.trim(), `${code}: vacía ${key}`);
          assert.deepEqual(set(f, PH), set(key, PH), `${code}: marcadores de «${key}»`);
          assert.deepEqual(set(f, TAG), set(key, TAG), `${code}: etiquetas de «${key}»`);
          assert.equal(f.match(/^\s*/)[0], key.match(/^\s*/)[0], `${code}: inicio de «${key}»`);
          assert.equal(f.match(/\s*$/)[0], key.match(/\s*$/)[0], `${code}: final de «${key}»`);
        }
      }
    }
  });

  it('todas las tablas tienen las mismas claves', () => {
    const base = Object.keys(TABLES.en).sort();
    for (const [code, table] of Object.entries(TABLES)) assert.deepEqual(Object.keys(table).sort(), base, code);
  });

  it('cada texto marcado en el código tiene traducción en todos los idiomas', () => {
    const keys = sourceKeys();
    assert.ok(keys.size > 500, `solo ${keys.size} claves: ¿ha cambiado el formato de t()?`);
    for (const [code, table] of Object.entries(TABLES)) {
      const missing = [...keys].filter(k => !Object.hasOwn(table, k));
      assert.deepEqual(missing, [], `${code}: sin traducir`);
    }
  });

  it('U-33: ningún texto en español se pinta sin pasar por t()', () => {
    // Lo que queda del código sin comentarios ni llamadas a t(), tn() y N_(): ni letras
    // del español, ni atributos visibles o etiquetas con el texto ya escrito.
    const signs = [/^.*[áéíóúñü¿¡«»ÁÉÍÓÚÑ].*$/gm,
      /\b(?:aria-label|title|placeholder|label|alt)="[^"$]*[a-zA-Z]{3}[^"]*"/g,
      /<\w[^<>`]*>[^<>$`'{}();=]*[a-zA-Z]{3}[^<>$`'{}();=]*</g];
    for (const f of sourceFiles()) {
      if (f === 'js/core/constants.mjs') continue; // el plan base, que se traduce al usarlo
      const src = read(f).replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[\s;{}(,])\/\/.*$/gm, '$1')
        .replace(TWO, '').replace(ONE, '').replace('/[a-zñ]/', ''); // la letra del avatar
      for (const sign of signs) assert.deepEqual(src.match(sign), null, f);
    }
  });

  it('cada data-i18n-key del HTML tiene traducción en todos los idiomas', () => {
    const keys = [...read('index.html').matchAll(/data-i18n-key="([^"]+)"/g)].map(m => m[1]);
    assert.ok(keys.includes('Cuenta (de usuario)'));
    for (const [code, table] of Object.entries(TABLES)) {
      for (const k of keys) assert.ok(Object.hasOwn(table, k), `${code}: ${k}`);
    }
  });

  it('U-53: la cuenta «Capital inicial» no se llama como el capital de una inversión', () => {
    const [, key] = /<label data-i18n-key="([^"]+)">Capital inicial<input type="number" id="yldInitial"/.exec(read('index.html')) || [];
    assert.ok(key, 'el simulador usa la clave de la cuenta');
    for (const [code, table] of Object.entries(TABLES)) {
      const name = table['Capital inicial'];
      const hint = Object.entries(table).find(([k]) => k.startsWith('Para poner un saldo inicial'))[1];
      assert.ok(hint.includes(name), `${code}: el aviso nombra otra cuenta`);
      if (code === 'ja' || code === 'zh') assert.notEqual(name, table[key], code);
    }
  });

  it('los nombres del plan base y los tipos de cuenta están traducidos', () => {
    const names = [...read('js/core/constants.mjs').matchAll(/name: '([^']+)'/g)].map(m => m[1]);
    assert.ok(names.length >= 10);
    for (const [code, table] of Object.entries(TABLES)) {
      for (const k of [...names, 'Activo', 'Pasivo', 'Patrimonio', 'Ingreso', 'Gasto']) {
        assert.ok(Object.hasOwn(table, k), `${code}: ${k}`);
      }
    }
  });
});

describe('t() y tn()', () => {
  it('ningún módulo tapa la función con una variable (D-124)', () => {
    // Con otra `t` a mano, el t('…') que se añada ahí llamaría a un número.
    const shadow = n => new RegExp([
      String.raw`\b(?:const|let|var|function)\s+${n}\b`, // const t = …
      String.raw`(?<![\w.$])${n}\s*=>`, // t => …
      String.raw`\((?:[^()]*,\s*)?${n}(?:\s*[,=][^()]*)?\)\s*(?:=>|\{)`, // (a, t) => … y f(a, t) {
      String.raw`\b(?:const|let|var)\s*[[{](?:[^\]}=]*[\s,:])?${n}\s*[,\]}]`, // const [a, t] = …
    ].join('|'));
    for (const line of ['const t = 1;', 'x.map(t => t.id)', 'f: (a, t) => 1', 'async g(t) {', 'const [k, t] = p;']) {
      assert.match(line, shadow('t'));
    }
    const hits = [];
    let modules = 0;
    for (const file of sourceFiles()) {
      const code = read(file);
      const names = code.match(/^import \{([^}]*)\} from '[^']*\/i18n\.mjs';/m);
      if (!names) continue;
      modules++;
      for (const n of names[1].split(',').map(s => s.trim()).filter(s => ['t', 'tn', 'N_'].includes(s))) {
        code.split('\n').forEach((line, i) => { if (shadow(n).test(line)) hits.push(`${file}:${i + 1}: ${line.trim()}`); });
      }
    }
    assert.ok(modules > 15);
    assert.deepEqual(hits, []);
  });
  afterEach(() => useTable('es', null));

  it('en español devuelve el texto con sus marcadores sustituidos', () => {
    useTable('es', null);
    assert.equal(t('Saldo de {name}', { name: 'Caja' }), 'Saldo de Caja');
    assert.equal(tn(1, '{n} cuenta', '{n} cuentas'), '1 cuenta');
    assert.equal(tn(3, '{n} cuenta', '{n} cuentas'), '3 cuentas');
    assert.equal(t(undefined), undefined); // t(data.error) || t('…')
  });

  it('traduce y, si falta la entrada, deja el español', () => {
    useTable('en', TABLES.en);
    assert.equal(currentLang(), 'en');
    assert.equal(t('Saldo de {name}', { name: 'Cash' }), 'Balance of Cash');
    assert.equal(t('Texto que no existe'), 'Texto que no existe');
    assert.equal(tn(1, '{n} cuenta', '{n} cuentas'), '1 account');
    assert.equal(tn(2, '{n} cuenta', '{n} cuentas'), '2 accounts');
  });

  it('U-33: un texto del servidor con datos dentro se traduce por su plantilla', () => {
    const text = 'Cuota de la API: reintenta en {seconds} s.';
    const data = { error: 'Cuota de la API: reintenta en 40 s.', i18n: { text, params: { seconds: 40 } } };
    assert.equal(serverText(data), data.error);
    useTable('en', TABLES.en);
    assert.equal(serverText(data), 'API quota: try again in 40 s.');
    assert.equal(serverText({ error: 'Sesión no válida.' }), TABLES.en['Sesión no válida.']);
    assert.equal(serverText({ notice: data.error, i18n: data.i18n }, 'notice'), 'API quota: try again in 40 s.');
    assert.equal(serverText({}), undefined, 'permite serverText(data) || t(…)');
  });

  it('U-52: el nombre de una persona no usa la palabra de las cuentas contables', () => {
    assert.match(read('index.html'), /id="regNameRow">Tu nombre<input/);
    assert.doesNotMatch(read('js/ui/settings.mjs'), /t\('Nombre'\)/);
    for (const code of ['ru', 'zh']) assert.ok(!TABLES[code]['Tu nombre'].includes(TABLES[code].Nombre), code);
  });

  it('U-33: el botón del tema dice en cada idioma a cuál se cambia', () => {
    const attrs = { 'data-theme': 'dark' }, handlers = {};
    const button = { title: '', setAttribute(k, v) { this[k] = v; } };
    const label = createThemeLabel({
      documentElement: { getAttribute: k => attrs[k] }, querySelectorAll: () => [button],
      addEventListener: (type, fn) => { handlers[type] = fn; },
    }, t);
    useTable('fr', TABLES.fr);
    label();
    assert.deepEqual([button['aria-label'], button.title], ['Passer au thème clair', 'Passer au thème clair']);
    attrs['data-theme'] = 'light';
    button['aria-label'] = 'Cambiar a tema oscuro'; // lo que escribe lib/theme.js en cada cambio
    handlers['neverred-theme']();
    assert.equal(button['aria-label'], 'Passer au thème sombre');
  });

  it('usa las categorías de plural de cada idioma', () => {
    useTable('ru', TABLES.ru);
    assert.equal(tn(1, '{n} cuenta', '{n} cuentas'), '1 счёт');
    assert.equal(tn(3, '{n} cuenta', '{n} cuentas'), '3 счёта');
    assert.equal(tn(5, '{n} cuenta', '{n} cuentas'), '5 счетов');
    assert.equal(tn(21, '{n} cuenta', '{n} cuentas'), '21 счёт');
  });

  it('W-26: lo que se compone en el código también sigue el idioma', async () => {
    const { account, installDom, line, makeCtx } = await import('./fake-dom.mjs');
    const { repairDocument } = await import('../../js/core/document.mjs');
    const { createHistory, snapshotSize } = await import('../../js/data/history.mjs');
    const { createJournalView } = await import('../../js/views/journal.mjs');
    const notes = (code, n) => {
      const out = [];
      useTable(code, TABLES[code]);
      const entry = id => ({ id, date: '2026-12-01', lines: [line('a', 1, 0), line('b', 0, 1)] });
      repairDocument({ accounts: [account('a', 'Activo'), account('b', 'Gasto')], entries: Array.from({ length: n }, (_, i) => entry('e' + i)) }, out);
      return out;
    };
    assert.deepEqual(notes('en', 1), ['1 entry had no description.']);
    assert.deepEqual(notes('en', 2), ['2 entries had no description.']);
    assert.deepEqual(notes('ru', 3), ['У 3 проводок не было описания.']);

    const { $ } = installDom();
    useTable('en', TABLES.en);
    assert.equal(snapshotSize(1536 * 1024), '1.5 MB');
    const entries = [{ id: 'e1', n: 1, date: '2026-12-01', desc: 'Rent', lines: [line('a', 1, 0), line('b', 0, 1)] }];
    const tpl = (id, lastRun) => ({ id, desc: id, day: 1, lines: entries[0].lines, lastRun });
    const ctx = makeCtx({ accounts: [account('a', 'Activo'), account('b', 'Gasto')], entries, recurring: [tpl('r1', '2026-11'), tpl('r2')] });
    const journal = createJournalView(ctx);
    const labels = [];
    const cell = { value: '', validity: {}, setAttribute: (k, v) => labels.push(v) };
    $('entryLines').querySelectorAll = sel => (sel === 'tr' ? [{ querySelector: () => cell, querySelectorAll: () => [cell, cell] }] : []);
    journal.bind();
    journal.render();
    assert.match($('recurringList').innerHTML, />generated 2026-11<[\s\S]*>pending</);
    await $('diarioList').handlers.click({ target: { dataset: { dupe: 'e1' } } });
    assert.equal($('entryDesc').value, 'Rent (copy)');
    assert.deepEqual([...new Set(labels)], ['Account, line 1', 'Debit, line 1', 'Credit, line 1', 'Remove line 1']);

    globalThis.fetch = async () => ({ ok: true, json: async () => ({ snapshots: [{ id: 1, created_at: Date.UTC(2026, 11, 24, 12) / 1000, reason: 'auto', size: 10 }] }) });
    createHistory(ctx).bind();
    await $('btnHistory').handlers.click();
    assert.match($('historyList').innerHTML, />24\/12\/2026, /);
  });

  it('data-i18n-key traduce con su clave propia y en español deja el texto original', () => {
    // Un árbol mínimo: <div><p data-i18n-key="Cuenta (de usuario)">Cuenta</p><p>Cuenta</p></div>
    const text = data => ({ nodeType: 3, data });
    const el = (nodeName, attrs, kids) => ({
      nodeType: 1, nodeName, childNodes: kids, children: kids.filter(k => k.nodeType === 1),
      getAttribute: a => (a in attrs ? attrs[a] : null), hasAttribute: a => a in attrs,
      get textContent() { return kids.map(k => k.data ?? k.textContent).join(''); },
    });
    const menu = el('P', { 'data-i18n-key': 'Cuenta (de usuario)' }, [text('Cuenta')]);
    const column = el('P', {}, [text('Cuenta')]);
    const dom = createDomTranslator({ documentElement: el('DIV', {}, [menu, column]) }, k => t(k));
    useTable('ru', TABLES.ru);
    dom.apply();
    assert.equal(menu.childNodes[0].data, 'Учётная запись');
    assert.equal(column.childNodes[0].data, 'Счёт');
    useTable('es', null);
    dom.apply();
    assert.equal(menu.childNodes[0].data, 'Cuenta');
    assert.equal(column.childNodes[0].data, 'Cuenta');
  });

  it('un idioma desconocido o una tabla que no carga dejan el español', async () => {
    assert.equal(useTable('xx', {}), 'es');
    const failing = async () => ({ ok: false, status: 404 });
    assert.equal(await loadLang('de', failing), 'es');
    assert.equal(t('Guardar'), 'Guardar');
    const ok = async url => ({ ok: true, json: async () => JSON.parse(read(url)) });
    assert.equal(await loadLang('de', ok), 'de');
    assert.equal(t('Guardar'), 'Speichern');
  });

  it('elige el idioma del navegador si lo tenemos', () => {
    assert.equal(detectLang(['pt-BR', 'en']), 'pt');
    assert.equal(detectLang(['zh-Hans-CN']), 'zh');
    assert.equal(detectLang(['nl-NL', 'gl']), 'gl');
    assert.equal(detectLang(['nl-NL']), 'es');
    assert.equal(detectLang(undefined), 'es');
  });
});
