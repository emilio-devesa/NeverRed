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
// Con el contraste alto de Windows, los colores los pone el sistema: esas reglas van aparte.
const FORCED = [...CSS.matchAll(/@media \(forced-colors: active\) \{/g)].map(match => blockAt(CSS, match.index + match[0].length - 1));
const PLAIN = FORCED.reduce((css, block) => css.replace(block, ''), CSS);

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

test('U-71: el recuadro del foco se distingue de todo lo que puede tener detrás, en los dos temas', () => {
  const rings = [...PLAIN.matchAll(/[\s;{]outline:\s*([^;}]+)/g)].map(match => match[1]);
  assert.ok(rings.length);
  for (const ring of rings) assert.match(ring, /^[23]px solid var\(--accent\)$/, `un recuadro distinto de los demás: ${ring}`);
  for (const index of [0, 1]) {
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    // La franja de los avisos es translúcida y va sobre el fondo de la página.
    const [r, g, b, alpha] = resolve(vars, '--bad-soft').match(/[\d.]+/g).map(Number);
    const strip = '#' + rgb(resolve(vars, '--bg')).map((under, i) => Math.round([r, g, b][i] * alpha + under * (1 - alpha)).toString(16).padStart(2, '0')).join('');
    // En las pestañas del móvil va por dentro y pisa su borde (U-70). El de la elegida es más oscuro: por eso ahí
    // mide un píxel más (U-72).
    const behind = { ...Object.fromEntries(['--bg', '--panel', '--panel2', '--topbar', '--green-bg', '--red-bg', '--line'].map(name => [name, resolve(vars, name)])), strip };
    for (const [name, color] of Object.entries(behind)) {
      const ratio = contrast(resolve(vars, '--accent'), color);
      assert.ok(ratio >= 3, `sobre ${name}, ${ratio.toFixed(2)}:1; WCAG 1.4.11 pide 3:1`);
    }
  }
});

test('U-72: el borde de las casillas y lo que marca lo elegido llegan a 3:1 en los dos temas', () => {
  for (const index of [0, 1]) {
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    // `--panel2` es el relleno de una casilla y el de la pestaña elegida; `--green-bg`, el de la subpestaña.
    for (const [mark, behind] of [['--line-strong', ['--panel', '--panel2', '--bg', '--topbar']], ['--green-strong', ['--panel', '--panel2', '--bg', '--green-bg']]]) {
      for (const name of behind) {
        const ratio = contrast(resolve(vars, mark), resolve(vars, name));
        assert.ok(ratio >= 3, `${mark} sobre ${name}, ${ratio.toFixed(2)}:1; WCAG 1.4.11 pide 3:1`);
      }
    }
  }
  assert.match(CSS, /\ninput, select \{[^}]*border: 1px solid var\(--line-strong\);/);
  // Va después de la que comparte con la que está bajo el ratón, que lo tiene más claro.
  assert.match(CSS, /\.tab\.active, \.tab:hover \{[^}]*border-color: var\(--line\); \}[^{}]*\.tab\.active \{ border-color: var\(--line-strong\); \}/);
  assert.match(CSS, /\.subtab\.active \{[^}]*border-color: var\(--green-strong\);/);
  assert.match(CSS, /label\.check input \{[^}]*accent-color: var\(--green-strong\); \}/);
  for (const side of ['before', 'after']) assert.match(CSS, new RegExp(`\\.drop-${side} \\{ box-shadow: 0 -?3px 0 var\\(--green-strong\\); \\}`));
  // El contraste alto de Windows iguala los fondos y los bordes, también los transparentes.
  assert.match(CSS, /@media \(forced-colors: active\) \{ \.tab:not\(\.active\), \.subtab:not\(\.active\) \{ border-color: Canvas; \} \}/);
});

test('U-72: una casilla con un error no se distingue de las demás solo por el color', () => {
  // Los dos bordes tienen ya casi la misma luz: el del error es el doble de grueso, sin mover nada.
  assert.match(CSS, /input\[aria-invalid="true"\], select\[aria-invalid="true"\] \{ border-color: var\(--red\); box-shadow: 0 0 0 1px var\(--red\); \}/);
  // Las de verificación no tienen borde, y un error de otro dato del formulario no las marca.
  assert.match(CSS, /label\.check input \{[^}]*border: none; box-shadow: none;/);
});

test('U-73: el texto de ejemplo de una casilla se lee y no parece un dato ya escrito', () => {
  // Sin `opacity`, Firefox lo aclara por su cuenta.
  assert.match(CSS, /\n::placeholder \{ color: var\(--placeholder\); opacity: 1; \}/);
  for (const index of [0, 1]) {
    const vars = { ...parseVars(rootBlocks()[0]), ...parseVars(rootBlocks()[index]) };
    const [hint, typed] = ['--placeholder', '--text'].map(name => contrast(resolve(vars, name), resolve(vars, '--panel2')));
    assert.ok(hint >= 4.5, `${hint.toFixed(2)}:1; WCAG 1.4.3 pide 4,5:1`);
    assert.ok(hint * 2 < typed, `${hint.toFixed(2)}:1, y lo escrito, ${typed.toFixed(2)}:1`);
  }
});

test('U-74: con el contraste alto de Windows no desaparece nada de lo que se dibuja', () => {
  const rules = css => [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{};]+)\{([^{}]*)\}/g)]
    .map(([, selectors, body]) => ({ selectors: selectors.split(',').map(x => x.trim()), body }));
  // Quita los fondos y las sombras, salvo a quien los conserva y a lo que lleva dentro.
  const keep = rules(FORCED.join('')).find(rule => rule.body.includes('forced-color-adjust: none;'));
  assert.ok(keep, 'desaparecen todas las barras');
  const { selectors: kept, body: palette } = keep;
  const inside = { 'hbar-fill': '.hbar-track', 'hbar-avg': '.hbar-track', 'wf-zero': '.hbar-track', 'budget-pace': '.budget-bar' };
  // Estos no se distinguen solo por el fondo o la sombra, o tienen su propia regla, más abajo.
  const apart = ['.btn.primary', '.entry .entry-actions', 'input[aria-invalid="true"]', 'select[aria-invalid="true"]', '.ticker-card.drop-before', '.ticker-card.drop-after'];
  const used = new Set();
  for (const { selectors, body } of rules(PLAIN)) {
    if (!/background: (#|repeating-|var\(--(green|warn|red|text|muted)\))|box-shadow: (?!none|var\(--shadow\))/.test(body)) continue;
    for (const selector of selectors.filter(x => !apart.includes(x))) {
      assert.ok(kept.some(x => selector.includes(x)) || kept.includes(inside[selector.split('.').at(-1)]), `${selector} desaparece`);
      for (const [, name] of body.matchAll(/var\((--[\w-]+)\)/g)) used.add(name);
    }
  }
  assert.ok(used.size >= 6, 'no se han mirado las barras');
  // Los colores del tema que usan, también lo que dibuja el código, salen de la paleta de Windows, que puede ser
  // clara con el tema oscuro, o al revés.
  for (const name of ['ui/charts.mjs', 'views/reports.mjs', 'views/tools.mjs']) {
    const code = fs.readFileSync(path.join(HERE, '../../js', name), 'utf8');
    for (const [, color] of code.matchAll(/var\((--[\w-]+)\)/g)) used.add(color);
  }
  for (const name of used) assert.match(palette, new RegExp(`${name}: Canvas(Text)?;`), `${name} sigue siendo el del tema`);
  for (const drawn of ['.assets-chart', '.heatmap']) assert.ok(kept.includes(drawn), `${drawn} usa los colores del tema`);
  // Las rayas de fondo no compiten con los datos, ni la del mes se confunde con las de un límite superado.
  assert.match(FORCED.join(''), /\.assets-chart line \{ stroke-opacity: \.5; \}/);
  assert.match(FORCED.join(''), /\.budget-pace \{ background: CanvasText; box-shadow: 0 0 0 2px Canvas; \}/);
  // El error de una casilla y el sitio donde cae un valor de Mercado se marcaban con una sombra.
  assert.match(FORCED.join(''), /input\[aria-invalid="true"\]:not\(:focus, \[type="checkbox"\]\), select\[aria-invalid="true"\]:not\(:focus\) \{ outline: 2px solid CanvasText; \}/);
  for (const [side, edge] of [['before', 'top'], ['after', 'bottom']]) assert.match(FORCED.join(''), new RegExp(`\\.drop-${side} \\{ border-${edge}-width: 3px; padding-${edge}: 14px; \\}`));
});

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
  // U-75: tampoco desde el código. El verde y el rojo de los rellenos no se leen como texto en el tema claro.
  const js = path.join(HERE, '../../js');
  for (const name of fs.readdirSync(js, { recursive: true }).filter(x => x.endsWith('.mjs'))) {
    assert.doesNotMatch(fs.readFileSync(path.join(js, name), 'utf8'), /\.color = [^;]*(#[0-9a-f]{3}|var\(--(green|red|warn)\))/i, name);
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
