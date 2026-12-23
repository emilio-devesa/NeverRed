// Idiomas (2.15.0): tablas de traducción completas y coherentes, y el
// comportamiento de t()/tn()/detectLang().
import { describe, it, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { LANGS, LOCALES, detectLang, loadLang, t, tn, useTable, currentLang } from '../../js/i18n/i18n.mjs';
import { createDomTranslator } from '../../js/i18n/dom.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = p => readFileSync(join(ROOT, p), 'utf8');
const LANG_CODES = Object.keys(LANGS).filter(c => c !== 'es');
const TABLES = Object.fromEntries(LANG_CODES.map(c => [c, JSON.parse(read(`js/i18n/${c}.json`))]));

const PH = /\{\w+\}/g;
const TAG = /<\/?\d+\/?>/g;
const set = (s, re) => [...new Set(s.match(re) || [])].sort();
const forms = v => (typeof v === 'string' ? [v] : Object.values(v));

/** Claves literales de t('…'), N_('…') y tn(n, '…', '…') en el código del frontal. */
function sourceKeys() {
  const files = ['app.js'];
  const walk = dir => {
    for (const e of readdirSync(join(ROOT, dir), { withFileTypes: true })) {
      const p = `${dir}/${e.name}`;
      if (e.isDirectory()) { if (e.name !== 'i18n') walk(p); } else if (p.endsWith('.mjs')) files.push(p);
    }
  };
  walk('js');
  const STR = String.raw`'((?:[^'\\\n]|\\.)*)'`;
  const unq = s => s.replace(/\\(.)/g, (m, c) => ({ n: '\n', "'": "'", '\\': '\\' }[c] ?? c));
  const keys = new Set();
  for (const f of files) {
    const src = read(f);
    for (const m of src.matchAll(new RegExp(String.raw`\b(?:t|N_)\(\s*` + STR, 'g'))) keys.add(unq(m[1]));
    for (const m of src.matchAll(new RegExp(String.raw`\btn\([^,]+,\s*` + STR + String.raw`,\s*` + STR, 'g'))) {
      keys.add(unq(m[1])); keys.add(unq(m[2]));
    }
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

  it('cada data-i18n-key del HTML tiene traducción en todos los idiomas', () => {
    const keys = [...read('index.html').matchAll(/data-i18n-key="([^"]+)"/g)].map(m => m[1]);
    assert.ok(keys.includes('Cuenta (de usuario)'));
    for (const [code, table] of Object.entries(TABLES)) {
      for (const k of keys) assert.ok(Object.hasOwn(table, k), `${code}: ${k}`);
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

  it('usa las categorías de plural de cada idioma', () => {
    useTable('ru', TABLES.ru);
    assert.equal(tn(1, '{n} cuenta', '{n} cuentas'), '1 счёт');
    assert.equal(tn(3, '{n} cuenta', '{n} cuentas'), '3 счёта');
    assert.equal(tn(5, '{n} cuenta', '{n} cuentas'), '5 счетов');
    assert.equal(tn(21, '{n} cuenta', '{n} cuentas'), '21 счёт');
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
