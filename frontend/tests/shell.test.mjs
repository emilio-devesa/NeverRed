// Infraestructura de la carcasa ESM (A-04.0, RC-01…RC-06).
// Primer test en ESM (.mjs): no hay package.json; los módulos del frontal que
// se puedan probar en Node serán .mjs y se importarán desde aquí.
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const read = rel => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const exists = rel => fs.existsSync(path.join(ROOT, rel));

const CONFIG = read('backend/config.py');
const APP = read('app.js');
const HTML = read('index.html');
const SW = read('sw.js');

function match1(re, text, what) {
  const m = re.exec(text);
  assert.ok(m, 'no se encontró ' + what);
  return m[1];
}

describe('carcasa ESM', () => {
  it('index.html carga el punto de entrada ESM', () => {
    assert.match(HTML, /<script type="module" src="js\/main\.mjs"><\/script>/);
    assert.doesNotMatch(HTML, /<script src="app\.js"><\/script>/);
    assert.ok(exists('js/main.mjs'), 'falta js/main.mjs');
    assert.match(read('js/main.mjs'), /import '\.\.\/app\.js';/);
  });

  it('las utilidades clásicas se cargan antes que el módulo', () => {
    const lib = HTML.indexOf('src="lib/contabilidad.js"');
    const served = HTML.indexOf('src="lib/served.js"');
    const main = HTML.indexOf('type="module" src="js/main.mjs"');
    assert.ok(lib !== -1 && served !== -1 && main !== -1);
    assert.ok(lib < main && served < main);
    assert.ok(exists('lib/served.js'), 'falta lib/served.js');
  });

  it('el build id de la carcasa es único y no es la versión de release', () => {
    const shell = match1(/^SHELL = "([^"]+)"/m, CONFIG, 'SHELL en config.py');
    const build = match1(/const NEVERRED_BUILD = '([^']+)';/, APP, 'NEVERRED_BUILD en app.js');
    const bust = match1(/styles\.css\?v=([^"'&]+)/, HTML, 'styles.css?v=');
    assert.ok(shell && build && bust);
    assert.equal(build, shell, 'app.js y backend/config.py usan build ids distintos');
    assert.equal(bust, shell, 'styles.css?v= y backend/config.py usan build ids distintos');
    // Sin caché nueva, una conexión lenta seguiría abriendo la carcasa anterior (D-117).
    assert.equal(match1(/const CACHE = '([^']+)';/, SW, 'CACHE'), 'neverred-' + shell, 'sw.js no renueva su caché');
    // Las páginas legales (S-49) cargan la misma hoja: mismo identificador.
    for (const page of ['privacidad.html', 'condiciones.html']) {
      assert.equal(match1(/styles\.css\?v=([^"'&]+)/, read(page), page), shell,
        page + ' usa otro styles.css?v=');
    }
    assert.notEqual(shell, match1(/VERSION = os\.environ\.get\("NEVERRED_VERSION", "([^"]+)"\)/,
      CONFIG, 'VERSION'), 'el build id no debe ser la versión de release');
  });

  it('D-117: index.html pide de una vez los módulos que se importan al arrancar, ni más ni menos', () => {
    const graph = [];
    for (const queue = ['js/main.mjs']; queue.length;) {
      const file = queue.shift();
      if (graph.includes(file)) continue;
      graph.push(file);
      for (const [, dep] of read(file).matchAll(/^(?:import|export)\b(?:[^'";]*?\bfrom)?\s*['"](\.[^'"]+)['"]/gm)) {
        queue.push(path.posix.join(path.posix.dirname(file), dep));
      }
    }
    assert.ok(graph.length >= 30, 'el análisis de los import se ha quedado corto');
    const listed = [...HTML.matchAll(/<link rel="modulepreload" href="([^"]+)" \/>/g)].map(m => m[1]);
    assert.deepEqual([...listed].sort(), [...graph].sort());
  });

  it('el service worker precarga todos los módulos del frontal', () => {
    const assets = match1(/const ASSETS = \[([\s\S]*?)\];/, SW, 'ASSETS');
    const list = [...assets.matchAll(/'([^']+)'/g)].map(m => m[1]);
    const modules = fs.readdirSync(path.join(ROOT, 'js'), { recursive: true })
      .filter(f => f.endsWith('.mjs'))
      .map(f => 'js/' + f.split(path.sep).join('/'));
    for (const m of modules) assert.ok(list.includes(m), 'ASSETS no incluye ' + m);
  });

  it('el service worker precarga toda la carcasa', () => {
    const assets = match1(/const ASSETS = \[([\s\S]*?)\];/, SW, 'ASSETS');
    const shell = match1(/const SHELL = new Set\(\[([\s\S]*?)\]\);/, SW, 'SHELL');
    const list = [...assets.matchAll(/'([^']+)'/g)].map(m => m[1]);
    const set = [...shell.matchAll(/'([^']+)'/g)].map(m => m[1]);
    for (const asset of list) {
      const url = asset === './' ? '/' : '/' + asset;
      assert.ok(set.includes(url), 'SHELL no incluye ' + url);
      const disk = asset === './' ? 'index.html' : asset;
      assert.ok(exists(disk), 'falta el asset ' + disk);
    }
    for (const asset of ['js/main.mjs', 'lib/served.js', 'lib/contabilidad.js']) {
      assert.ok(list.includes(asset), 'ASSETS no incluye ' + asset);
    }
  });

  it('los empaquetados y Docker copian js/ y lib/served.js', () => {
    assert.match(read('packaging/macos/build.sh'), /cp -R js "\$RES\/js"/);
    assert.match(read('packaging/linux/build.sh'), /cp -R js "\$DIR\/app\/js"/);
    assert.match(read('packaging/windows/build.ps1'),
      /Copy-Item \(Join-Path \$Root "js"\) \$ExeDir -Recurse/);
    for (const file of ['packaging/macos/build.sh', 'packaging/linux/build.sh',
      'packaging/windows/build.ps1']) {
      assert.match(read(file), /served\.js/, 'falta lib/served.js en ' + file);
      assert.match(read(file), /theme\.js/, 'falta lib/theme.js en ' + file);
    }
    assert.match(read('Dockerfile'), /^COPY js\/ js\/$/m);
  });

  it('el tema se fija en <head>, antes del primer pintado, en todas las páginas', () => {
    for (const page of ['index.html', 'privacidad.html', 'condiciones.html']) {
      const html = read(page);
      const head = html.slice(0, html.indexOf('</head>'));
      assert.match(head, /<script src="lib\/theme\.js"><\/script>/, 'falta lib/theme.js en ' + page);
      assert.match(html, /data-theme-toggle/, 'falta el botón de tema en ' + page);
    }
    assert.match(read('styles.css'), /:root\[data-theme="light"\] \{/);
    assert.doesNotMatch(read('styles.css'), /prefers-color-scheme/, 'el tema lo decide lib/theme.js');
  });

  it('el aviso de file:// solo se oculta cuando la carcasa llega por HTTP', () => {
    assert.match(HTML, /id="authFileWarn"[\s\S]*?Los módulos ES exigen HTTP/);
    assert.doesNotMatch(HTML, /id="authFileWarn"[^>]*\shidden/);
    assert.match(read('lib/served.js'), /classList\.add\('served'\)/);
    assert.match(read('styles.css'), /html\.served #authFileWarn \{ display: none; \}/);
  });
});
