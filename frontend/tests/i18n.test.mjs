// Idiomas (2.15.0): tablas de traducción completas y coherentes, y el
// comportamiento de t()/tn()/detectLang().
import { describe, it, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { LANGS, LOCALES, detectLang, loadLang, serverText, t, tn, tp, useTable, currentLang, currentLocale } from '../../js/i18n/i18n.mjs';
import { createDomTranslator, createThemeLabel } from '../../js/i18n/dom.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const read = p => readFileSync(join(ROOT, p), 'utf8');
const LANG_CODES = Object.keys(LANGS).filter(c => c !== 'es');
const TABLES = Object.fromEntries(LANG_CODES.map(c => [c, JSON.parse(read(`js/i18n/${c}.json`))]));

const PH = /\{\w+\}/g;
const TAG = /<\/?\d+\/?>/g;
// El mes, como lo pida cada idioma (D-143): {monthOf} es «de octubre» y {monthIn}, «en octubre».
const asMonth = s => s.replace(/\{month(?:Of|In)\}/g, '{month}');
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
const CONTEXT = new RegExp(String.raw`\btp\(\s*` + STR + String.raw`,\s*` + STR, 'g');
const TWO = new RegExp(String.raw`\btn\([^,]+,\s*` + STR + String.raw`,\s*` + STR, 'g');

/** Claves literales de t('…'), N_('…'), tp('…', '…') y tn(n, '…', '…') en el código del frontal. */
function sourceKeys() {
  const unq = s => s.replace(/\\(.)/g, (m, c) => ({ n: '\n', "'": "'", '\\': '\\' }[c] ?? c));
  const keys = new Set();
  for (const f of sourceFiles()) {
    const src = read(f);
    for (const m of src.matchAll(ONE)) keys.add(unq(m[1]));
    for (const m of src.matchAll(TWO)) { keys.add(unq(m[1])); keys.add(unq(m[2])); }
    for (const m of src.matchAll(CONTEXT)) keys.add(`${unq(m[1])} (${unq(m[2])})`);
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
          assert.deepEqual(set(asMonth(f), PH), set(key, PH), `${code}: marcadores de «${key}»`);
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
    assert.ok(keys.has('Gasto (concepto)'), 'tp() no se está mirando');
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

/** Pone un idioma entero, como `app.js`: textos, meses y fechas. */
async function speak(code) {
  const { NR } = await import('./fake-dom.mjs'); // deja la lógica en globalThis.NR, que usa format.mjs
  const format = await import('../../js/core/format.mjs');
  useTable(code, TABLES[code] ?? null);
  NR.setLocaleText(code === 'es' ? null : format.localeText(currentLocale(), t('Desde {d}'), t('Hasta {d}')));
  return { NR, ...format };
}

/** Un navegador sin gallego, como los basados en Chrome: se lo salta y, si no se le pide otro, usa el suyo. */
async function withoutGalician(run) {
  const real = { DateTimeFormat: Intl.DateTimeFormat, NumberFormat: Intl.NumberFormat };
  for (const [name, Real] of Object.entries(real)) {
    Intl[name] = function (locales, options) {
      const known = [locales].flat().filter(l => !/^gl\b/.test(l));
      return new Real(known.length ? known : 'en-US', options);
    };
  }
  try { await run(); } finally { Object.assign(Intl, real); }
}

describe('fechas y meses de cada idioma', () => {
  afterEach(() => { useTable('es', null); globalThis.NR.setLocaleText(); mock.timers.reset(); });

  it('D-142: el gallego no depende de los idiomas que traiga el navegador', () => withoutGalician(async () => {
    const { NR, createFormat, dayInitial, fmtNum, monthText } = await speak('gl');
    assert.equal(NR.monthLabel('2026-12'), 'Decembro de 2026');
    assert.equal(monthText('2026-12'), 'decembro de 2026');
    assert.equal(NR.MESES.join(' '), 'xaneiro febreiro marzo abril maio xuño xullo agosto setembro outubro novembro decembro');
    assert.deepEqual(['2026-01', '2026-06', '2026-10'].map(NR.monthShort), ['xan', 'xuño', 'out']);
    assert.equal(NR.fmtDateES('2026-12-29'), '29/12/2026');
    assert.equal([0, 1, 2, 3, 4, 5, 6].map(dayInitial).join(''), 'LMMXVSD');
    assert.equal(fmtNum(1234.5), '1.234,50');
    assert.equal(createFormat(() => 'EUR').fmt(1234.5), '1.234,50\u00a0€');
  }));

  it('los demás idiomas toman los meses y los días de Intl', async () => {
    for (const [code, month, days] of [['en', 'December 2026', 'MTWTFSS'], ['de', 'Dezember 2026', 'MDMDFSS'], ['fr', 'Décembre 2026', 'LMMJVSD'], ['ja', '2026年12月', '月火水木金土日']]) {
      const { NR, dayInitial } = await speak(code);
      assert.equal(NR.monthLabel('2026-12'), month);
      assert.equal([0, 1, 2, 3, 4, 5, 6].map(dayInitial).join(''), days, code);
    }
    assert.equal((await speak('es')).dayInitial(2), 'X');
  });

  it('D-143: el mes solo lleva mayúscula en medio de una frase si el idioma la pide', async () => {
    const expected = {
      es: 'octubre de 2026', gl: 'outubro de 2026', en: 'October 2026', pt: 'outubro de 2026', de: 'Oktober 2026',
      fr: 'octobre 2026', it: 'ottobre 2026', ja: '2026年10月', zh: '2026年10月', ru: 'октябрь 2026 г.',
    };
    for (const [code, text] of Object.entries(expected)) assert.equal((await speak(code)).monthText('2026-10').replace(/\u00a0/g, ' '), text, code);
  });

  it('D-143: el mes va como lo pide cada frase', async () => {
    const all = async (code, form) => {
      const { NR, monthForms } = await speak(code);
      return NR.MESES.map(m => monthForms(m)[form]).join(', ');
    };
    assert.equal(await all('ru', 'monthOf'), 'января, февраля, марта, апреля, мая, июня, июля, августа, сентября, октября, ноября, декабря');
    assert.equal(await all('ru', 'monthIn'), 'январе, феврале, марте, апреле, мае, июне, июле, августе, сентябре, октябре, ноябре, декабре');
    assert.equal(await all('fr', 'monthOf'), 'de janvier, de février, de mars, d’avril, de mai, de juin, de juillet, d’août, de septembre, d’octobre, de novembre, de décembre');
    assert.equal(await all('it', 'monthIn'), 'a gennaio, a febbraio, a marzo, ad aprile, a maggio, a giugno, a luglio, ad agosto, a settembre, a ottobre, a novembre, a dicembre');
    assert.equal((await speak('ru')).monthForms('октябрь 2026 г.').monthOf, 'октября 2026 г.');
    for (const code of ['es', 'gl', 'en', 'pt', 'de', 'ja', 'zh']) {
      assert.equal(await all(code, 'monthOf'), await all(code, 'month'), code);
      assert.equal(await all(code, 'monthIn'), await all(code, 'month'), code);
    }
  });

  it('D-143: Inicio y el aviso de las plantillas dicen bien el mes', async () => {
    const { account, installDom, line, makeCtx } = await import('./fake-dom.mjs');
    const { createDashboardView } = await import('../../js/views/dashboard.mjs');
    const { createJournalView } = await import('../../js/views/journal.mjs');
    const move = (date, from, to, amount) => ({ id: date + from, n: 1, date, desc: 'x', lines: [line(to, amount, 0), line(from, 0, amount)] });
    const accounts = [account('banco', 'Activo'), account('casa', 'Gasto'), account('sueldo', 'Ingreso')];
    /** Los textos de una portada: patrimonio, resultado, ahorro y gráfico de gastos; y el de la plantilla. */
    const page = async (code, today, last, ahead) => {
      mock.timers.reset();
      mock.timers.enable({ apis: ['Date'], now: new Date(today + 'T12:00:00') });
      await speak(code);
      const { $ } = installDom();
      const ctx = makeCtx({ accounts,
        entries: [move(last + '-02', 'sueldo', 'banco', 10), move(today, 'sueldo', 'banco', 40), move(today, 'banco', 'casa', 10)],
        recurring: [{ id: 'r', desc: 'R', day: 1, lastRun: ahead, lines: move(today, 'banco', 'casa', 10).lines }] });
      createDashboardView(ctx).render();
      const journal = createJournalView(ctx);
      journal.bind();
      ctx.answers.confirm = false;
      await $('btnRunRecurring').click();
      const label = /aria-label="([^"]*)"/.exec($('spendBox').innerHTML)[1];
      const delta = id => $(id).innerHTML.replace(/^.*<\/span> [\d.,]+ € /, '');
      return [delta('kpiNetDelta'), delta('kpiResultDelta'), $('savingsRate').textContent, label, ctx.confirms[0].message.split('\n').find(l => l.includes('R'))]
        .map(s => s.replace(/[\u00a0\u202f]/g, ' '));
    };
    assert.deepEqual(await page('es', '2026-10-16', '2026-09', '2026-08'), [
      'más que a fin de septiembre', 'más que en septiembre hasta el día 16', 'Tasa de ahorro de octubre: 75 % de los ingresos.',
      'Gasto de octubre por categoría: casa 10,00 €', '· R: 2 meses, desde septiembre de 2026']);
    assert.deepEqual(await page('ru', '2026-10-16', '2026-09', '2026-08'), [
      'больше, чем на конец сентября', 'больше, чем в сентябре до 16-го числа', 'Норма сбережений за октябрь: 75 % доходов.',
      'Расходы за октябрь по категориям: casa 10,00 €', '· R: 2 месяца, с сентября 2026 г.']);
    assert.deepEqual(await page('fr', '2026-10-16', '2026-09', '2026-08'), [
      'de plus qu’à fin septembre', 'de plus qu’en septembre jusqu’au jour 16', 'Taux d’épargne d’octobre : 75 % des revenus.',
      'Dépenses d’octobre par catégorie : casa 10,00 €', '· R : 2 mois, depuis septembre 2026']);
    assert.deepEqual(await page('it', '2026-09-16', '2026-08', '2026-07'), [
      'in più rispetto a fine agosto', 'in più rispetto ad agosto fino al giorno 16', 'Tasso di risparmio di settembre: 75% delle entrate.',
      'Spesa di settembre per categoria: casa 10,00 €', '· R: 2 mesi, da agosto 2026']);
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
    await speak('en');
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
    assert.match($('recurringList').innerHTML, />generated: November 2026<[\s\S]*>pending</); // U-78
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

  it('una frase con un dato dentro se vuelve a traducir aunque la vista ya lo haya escrito (U-83)', () => {
    const text = data => ({ nodeType: 3, data, get textContent() { return this.data; } });
    const el = (nodeName, attrs, kids) => ({
      nodeType: 1, nodeName, id: attrs.id || '', childNodes: kids,
      get children() { return this.childNodes.filter(k => k.nodeType === 1); },
      get firstChild() { return this.childNodes[0] || null; },
      getAttribute: k => attrs[k] ?? null, setAttribute(k, v) { attrs[k] = v; }, hasAttribute: k => k in attrs,
      removeChild(k) { this.childNodes.splice(this.childNodes.indexOf(k), 1); }, appendChild(k) { this.childNodes.push(k); },
      get textContent() { return this.childNodes.map(k => k.textContent).join(''); },
      set textContent(v) { this.childNodes = [text(v)]; },
    });
    const name = el('SPAN', { id: 'userName' }, [text('contable')]);
    const hello = el('H2', {}, [text('Hola, '), name]);
    const version = el('SPAN', { id: 'appVersion', title: 'Versión de la aplicación' }, []);
    const tail = Object.keys(TABLES.gl).find(k => k.startsWith('NeverRed <0/>')).slice('NeverRed <0/>'.length);
    const foot = el('P', {}, [text('NeverRed '), version, text(tail)]);
    const steps = el('P', {}, [text('Lee las '), el('A', {}, [text('condiciones')]), text(' y la '), el('A', {}, [text('política de privacidad')]), text('.')]);
    const dom = createDomTranslator({ documentElement: el('DIV', {}, [hello, foot, steps]), createTextNode: text }, k => t(k));
    dom.apply();
    name.textContent = 'Ana'; // lo escribe Inicio
    version.textContent = 'v2.22.0'; // y lo escribe el arranque
    const own = steps.textContent = 'Texto que ha puesto una vista.'; // esto ya no es lo de la página
    for (const [lang, greeting] of [['gl', 'Ola, Ana'], ['ja', 'こんにちは、Ana'], ['es', 'Hola, Ana']]) {
      useTable(lang, TABLES[lang]);
      dom.apply();
      assert.equal(hello.textContent, greeting);
      assert.equal(foot.textContent, t('NeverRed <0/>' + tail).replace('<0/>', 'v2.22.0'));
      assert.equal(version.getAttribute('title'), t('Versión de la aplicación'));
      assert.equal(steps.textContent, own);
    }
    for (const c of LANG_CODES) assert.ok(TABLES[c]['Versión de la aplicación'], c);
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
