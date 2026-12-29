// Contraste AAA de los dos temas (U-06, AD-08).
// Parsea los dos bloques de variables de styles.css (`:root` y
// `:root[data-theme="light"]`) y comprueba los pares reales
// de texto sobre fondo. No sustituye la revisión visual ni Lighthouse.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const CSS = fs.readFileSync(path.join(HERE, '../../styles.css'), 'utf8');

function blockAt(src, open) {
  let depth = 0;
  for (let i = open; i < src.length; i += 1) {
    if (src[i] === '{') depth += 1;
    else if (src[i] === '}') {
      depth -= 1;
      if (depth === 0) return src.slice(open + 1, i);
    }
  }
  throw new Error('bloque CSS sin cerrar');
}

function rootBlocks() {
  const blocks = [];
  for (const match of CSS.matchAll(/:root(?:\[data-theme="light"\])?\s*\{/g)) {
    blocks.push(blockAt(CSS, CSS.indexOf('{', match.index)));
  }
  return blocks;
}

function parseVars(block) {
  const vars = {};
  for (const match of block.matchAll(/(--[A-Za-z0-9-]+)\s*:\s*([^;]+);/g)) {
    vars[match[1]] = match[2].trim();
  }
  return vars;
}

function resolve(vars, name) {
  const raw = vars[name];
  assert.ok(raw, `falta la variable ${name}`);
  const ref = raw.match(/^var\((--[A-Za-z0-9-]+)\)$/);
  return ref ? resolve(vars, ref[1]) : raw;
}

function rgb(hex) {
  const value = hex.trim().replace(/^#/, '');
  const full = value.length === 3
    ? value.split('').map(c => c + c).join('')
    : value;
  assert.match(full, /^[0-9a-fA-F]{6}$/, `color no soportado: ${hex}`);
  return [0, 2, 4].map(i => parseInt(full.slice(i, i + 2), 16));
}

function luminance(hex) {
  const [r, g, b] = rgb(hex).map(c => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}

const PAIRS = [
  ['--text', '--bg'],
  ['--text', '--panel'],
  ['--text', '--panel2'],
  ['--text', '--topbar'],
  ['--muted', '--bg'],
  ['--muted', '--panel'],
  ['--muted', '--panel2'],
  ['--green-text', '--bg'],
  ['--green-text', '--panel'],
  ['--green-text', '--panel2'],
  ['--green-text', '--green-bg'],
  ['--red-text', '--bg'],
  ['--red-text', '--panel'],
  ['--red-text', '--panel2'],
  ['--red-text', '--red-bg'],
  ['--link', '--bg'],
  ['--link', '--panel'],
  ['--link', '--panel2'],
  ['--on-green', '--green'],
  ['--on-red', '--danger-bg'],
];

test('styles.css declara los dos temas', () => {
  assert.equal(rootBlocks().length, 2, 'faltan los dos bloques :root');
});

for (const [index, name] of [[0, 'oscuro'], [1, 'claro']]) {
  test(`contraste AAA en el tema ${name}`, () => {
    // El tema claro hereda del bloque base los tokens que no redefine.
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    for (const [fg, bg] of PAIRS) {
      const ratio = contrast(resolve(vars, fg), resolve(vars, bg));
      assert.ok(
        ratio >= 7,
        `${fg} sobre ${bg} = ${ratio.toFixed(2)}:1; AAA exige 7:1`,
      );
    }
  });
}

test('N-19: lo que señala el recorrido se distingue de lo oscurecido en los dos temas', () => {
  const shade = Number(CSS.match(/\.tour-hole \{[^}]*rgba\(0, 0, 0, (\.\d+)\)/)[1]);
  const dark = hex => '#' + rgb(hex).map(c => Math.round(c * (1 - shade)).toString(16).padStart(2, '0')).join('');
  for (const index of [0, 1]) {
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    const bg = resolve(vars, '--bg');
    // En el tema claro lo dice la luz; en el oscuro, que ya lo es, el contorno.
    const seen = Math.max(contrast(bg, dark(bg)), contrast(resolve(vars, '--accent'), dark(bg)));
    assert.ok(seen >= 3, `${seen.toFixed(2)}:1`);
  }
});

test('los textos usan tokens semánticos, no colores fijos', () => {
  assert.ok(!/[\s;{]color:\s*#[0-9a-fA-F]{3,8}/.test(CSS),
    'hay un color de texto fijo; usa una variable semántica');
  for (const rule of [
    '.badge.ok { background: var(--green-bg); color: var(--green-text);',
    '.badge.bad { background: var(--red-bg); color: var(--red-text);',
    '\na { color: var(--link); }',
    '.error { color: var(--red-text);',
    '.btn.primary { background: var(--green); border-color: var(--green); color: var(--on-green);',
    '.btn.danger { background: var(--danger-bg); border-color: var(--danger-bg); color: var(--on-red);',
    '.entry-lines td { padding: 3px 4px; border-top: 1px solid var(--line); color: var(--text); }',
    '.amount-pos, .trend-up { color: var(--green-text); }',
    '.amount-neg, .trend-down { color: var(--red-text); }',
    '.trend-flat { color: var(--muted); }',
    '.file-warn a { color: var(--red-text);',
  ]) {
    assert.ok(CSS.includes(rule), `falta la regla esperada: ${rule}`);
  }
});

test('U-17: los gráficos usan colores del tema y se leen en los dos', () => {
  const read = name => fs.readFileSync(path.join(HERE, '../../js/views', name), 'utf8');
  for (const name of ['dashboard.mjs', 'tools.mjs', 'reports.mjs']) {
    assert.ok(!/#[0-9a-fA-F]{6}/.test(read(name)), `${name} tiene un color fijo`);
  }
  // Trazos de la cotización: 3:1. El texto de los lienzos es `--muted`: 4,5:1.
  for (const index of [0, 1]) {
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    for (const token of ['--green-text', '--red-text', '--muted']) {
      for (const bg of ['--panel', '--panel2']) {
        assert.ok(contrast(resolve(vars, token), resolve(vars, bg)) >= 4.5, `${token} sobre ${bg}`);
      }
    }
  }
});
