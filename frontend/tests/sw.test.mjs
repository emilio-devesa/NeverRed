// Tests del service worker sin navegador: se evalúa sw.js en un contexto vm
// con una Cache API mínima. No usa dependencias.
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const SRC = fs.readFileSync(path.join(HERE, '../../sw.js'), 'utf8');
const CACHE = (SRC.match(/const CACHE = '([^']+)'/) || [])[1];
const BASE = 'http://neverred.local/';

function response(opts = {}) {
  return {
    ok: opts.ok !== false,
    headers: {
      get(name) {
        return name.toLowerCase() === 'cache-control' ? (opts.cacheControl || null) : null;
      },
    },
    clone() { return this; },
  };
}

function makeEnv() {
  const store = new Map();
  const abs = u => (String(u).startsWith('http') ? String(u) : new URL(String(u), BASE).href);
  const cache = {
    async addAll(urls) { urls.forEach(u => store.set(abs(u), response())); },
    async put(req, res) { store.set(abs(req.url || req), res); },
    async keys() { return [...store.keys()].map(url => ({ url })); },
    async delete(key) { store.delete(abs(key.url || key)); },
    async match(req) { return store.get(abs(req.url || req)); },
  };
  const caches = {
    async open() { return cache; },
    async keys() { return [CACHE]; },
    async delete() {},
    async match(req, { ignoreSearch } = {}) {
      const url = abs(req.url || req);
      return store.get(ignoreSearch ? url.split('?')[0] : url);
    },
  };
  const listeners = {};
  const self = {
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    async skipWaiting() {},
    clients: { async claim() {} },
  };
  const sandbox = { self, caches, URL, Response, console, Promise, setTimeout };
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { store, listeners, sandbox, abs };
}

async function install(env) {
  let done;
  env.listeners.install[0]({ waitUntil: p => { done = p; } });
  await done;
  await new Promise(r => setTimeout(r, 5));
}

async function fetchThrough(env, url, res) {
  env.sandbox.fetch = async () => res;
  let done;
  const request = { url: env.abs(url), method: 'GET' };
  env.listeners.fetch[0]({ request, respondWith: p => { done = p; } });
  const returned = await done;
  await new Promise(r => setTimeout(r, 5));
  return returned;
}

/** Simula la red caída: el fetch del SW rechaza y entra el respaldo. */
async function fetchOffline(env, url) {
  env.sandbox.fetch = async () => { throw new Error('sin conexión'); };
  let done;
  const request = { url: env.abs(url), method: 'GET' };
  env.listeners.fetch[0]({ request, respondWith: p => { done = p; } });
  return done;
}

describe('service worker', () => {
  it('cachea estáticos normales', async () => {
    const env = makeEnv();
    await install(env);
    const r = response();
    assert.equal(await fetchThrough(env, '/assets/foto.png', r), r);
    assert.ok(env.store.has(env.abs('/assets/foto.png')));
  });

  it('no cachea respuestas no-store', async () => {
    const env = makeEnv();
    await install(env);
    await fetchThrough(env, '/assets/privado.png', response({ cacheControl: 'no-store' }));
    assert.equal(env.store.has(env.abs('/assets/privado.png')), false);
  });

  it('no cachea errores', async () => {
    const env = makeEnv();
    await install(env);
    await fetchThrough(env, '/assets/roto.png', response({ ok: false }));
    assert.equal(env.store.has(env.abs('/assets/roto.png')), false);
  });

  it('acota la caché y conserva la carcasa', async () => {
    const env = makeEnv();
    await install(env);
    const shell = ['/', '/index.html', '/styles.css', '/app.js', '/js/main.mjs',
      '/lib/contabilidad.js', '/lib/served.js', '/icon.svg', '/manifest.webmanifest'];
    for (let i = 0; i < 70; i++) {
      await fetchThrough(env, `/assets/foto-${i}.png`, response());
    }
    assert.equal(env.store.size, 64);
    for (const s of shell) assert.ok(env.store.has(env.abs(s)), 'falta ' + s);
  });

  it('precarga los módulos ESM y las utilidades clásicas', async () => {
    const env = makeEnv();
    await install(env);
    for (const s of ['/js/main.mjs', '/lib/served.js', '/lib/theme.js', '/lib/contabilidad.js', '/app.js']) {
      assert.ok(env.store.has(env.abs(s)), 'la instalación no precargó ' + s);
    }
  });

  it('con la red caída sirve el módulo cacheado', async () => {
    const env = makeEnv();
    await install(env);
    const cached = env.store.get(env.abs('/js/main.mjs'));
    assert.ok(cached);
    assert.equal(await fetchOffline(env, '/js/main.mjs'), cached);
  });

  it('nunca devuelve HTML para un módulo no cacheado (RC-03)', async () => {
    const env = makeEnv();
    await install(env);
    for (const url of ['/js/nuevo.mjs', '/js/otro.js', '/js/futuro/modulo.mjs']) {
      const r = await fetchOffline(env, url);
      assert.equal(r.type, 'error', url + ' devolvió HTML en vez de un error de red');
    }
    // El HTML sí puede caer a la carcasa (index.html) para navegación.
    const html = await fetchOffline(env, '/aviso.html');
    assert.notEqual(html.type, 'error');
  });

  /** Abre una página (`client`) o le pide un archivo. `net` es lo que hace la red. */
  function visit(env, url, { client, page = false, net, wait = 0 } = {}) {
    const asked = [];
    env.sandbox.fetch = req => { asked.push(req.url); return net(); };
    // Los 3 s no se esperan de verdad: son `wait` ms o, con Infinity, no llegan.
    env.sandbox.setTimeout = (fn, ms, ...args) => { env.waited = ms; return wait === Infinity ? 0 : setTimeout(fn, wait, ...args); };
    let done;
    env.listeners.fetch[0]({
      request: { url: env.abs(url), method: 'GET', mode: page ? 'navigate' : 'cors' },
      respondWith: p => { done = p; }, clientId: page ? '' : client, resultingClientId: page ? client : '',
    });
    return done.then(res => ({ res, asked }));
  }
  const settle = () => new Promise(r => setTimeout(r, 5));

  it('D-117: si la red no trae la página a tiempo, toda ella sale de la caché', async () => {
    const env = makeEnv();
    await install(env);
    const saved = u => env.store.get(env.abs(u));
    const [html, app] = [saved('/'), saved('/app.js')];
    let arrive;
    const { res } = await visit(env, '/', { client: 'lenta', page: true, net: () => new Promise(r => { arrive = r; }) });
    assert.equal(res, html);
    assert.equal(env.waited, 3000);
    // Sus archivos no se piden a la red: podrían ser de otra versión.
    const never = () => assert.fail('se ha pedido a la red');
    for (const u of ['/app.js', '/styles.css?v=1', '/js/i18n/de.json']) {
      const got = await visit(env, u, { client: 'lenta', net: never });
      assert.equal(got.res, saved(u.split('?')[0]), u);
    }
    // Y la página que llega tarde no se guarda junto a los módulos antiguos.
    arrive(response());
    await settle();
    assert.equal(saved('/'), html);
    // Lo que no está guardado sí se pide; sin red, un módulo nunca es HTML.
    const photo = response();
    assert.equal((await visit(env, '/assets/foto.png', { client: 'lenta', net: async () => photo })).res, photo);
    const lost = await visit(env, '/js/nuevo.mjs', { client: 'lenta', net: async () => { throw new Error('sin red'); } });
    assert.equal(lost.res.type, 'error');
    // Otra página, abierta desde la red, sigue recibiendo lo último.
    const fresh = response();
    assert.equal((await visit(env, '/', { client: 'rápida', page: true, net: async () => fresh, wait: 50 })).res, fresh);
    assert.equal((await visit(env, '/app.js', { client: 'rápida', net: async () => fresh })).res, fresh);
    await settle();
    assert.notEqual(saved('/app.js'), app);
  });

  it('D-117: sin red abre lo guardado al momento, y sin copia se espera a la red', async () => {
    const env = makeEnv();
    await install(env);
    const html = env.store.get(env.abs('/index.html'));
    const down = async () => { throw new Error('sin red'); };
    assert.equal((await visit(env, '/index.html', { client: 'a', page: true, net: down, wait: Infinity })).res, html);
    assert.equal((await visit(env, '/app.js', { client: 'a', net: () => assert.fail('mezcla') })).res, env.store.get(env.abs('/app.js')));
    // Una página que no está guardada, o un navegador que no dice cuál abre: como siempre.
    const slow = response(), late = () => new Promise(r => setTimeout(r, 20, slow));
    assert.equal((await visit(env, '/otra.html', { client: 'b', page: true, net: late })).res, slow);
    assert.equal((await visit(env, '/', { client: undefined, page: true, net: late })).res, slow);
    assert.equal((await visit(env, '/perdida.html', { client: 'c', page: true, net: down })).res, html);
  });

  it('S-75: no guarda lo que lleva la dirección, ni pierde la carcasa por ello', async () => {
    const env = makeEnv();
    await install(env);
    const shell = [...env.store.keys()];
    const open = url => visit(env, url, { client: 'c', page: true, net: async () => response(), wait: 50 });
    // Los enlaces de los correos llevan un código de un solo uso.
    await open('/?reset=SECRETO');
    await open('/#verify=SECRETO');
    await open('/index.html?reset=SECRETO#x');
    // Cada dirección distinta ocupaba un sitio y, a partir de la décima, echaba un archivo de la app.
    for (let i = 0; i < 40; i++) await open('/?utm_source=' + i);
    await fetchThrough(env, '/styles.css?v=2', response());
    await settle();
    assert.deepEqual([...env.store.keys()].sort(), shell.sort());
    // Y sin red se abre igual, venga con lo que venga.
    const down = async () => { throw new Error('sin red'); };
    assert.equal((await visit(env, '/?utm_source=99', { client: 'd', page: true, net: down })).res, env.store.get(env.abs('/')));
  });

  it('da por cerrada una página cuando consigue su cerrojo (D-113)', async () => {
    const env = makeEnv(), sent = [], locks = [], waits = [];
    env.sandbox.navigator = { locks: { request: (name, fn) => new Promise(done => { locks.push({ name, free: () => done(fn({ name })) }); }) } };
    env.sandbox.fetch = async (url, opts) => { await settle(); sent.push([url, opts.method, opts.headers['Content-Type'], JSON.parse(opts.body)]); return response(); };
    const tell = data => env.listeners.message[0]({ data, waitUntil: p => waits.push(p) });
    // La página lo repite en cada latido: se espera una sola vez.
    for (const data of [{ tab: 'a' }, { tab: 'a' }, { tab: 'b' }, null, {}, { otro: 1 }]) tell(data);
    assert.deepEqual(locks.map(l => l.name), ['a', 'b']);
    await settle();
    assert.deepEqual(sent, [], 'se despide de una página abierta');
    locks[0].free();
    assert.equal(waits.length, 2);
    await waits[0]; // hasta que sale el aviso, el navegador no puede parar el service worker
    assert.deepEqual(sent, [['/api/ping', 'POST', 'application/json', { tab: 'a', closing: true }]]);
  });

  it('precarga las tablas de idioma y las pide primero a la red (2.15.0)', async () => {
    const env = makeEnv();
    await install(env);
    for (const c of ['gl', 'en', 'pt', 'de', 'fr', 'it', 'ja', 'zh', 'ru']) {
      assert.ok(env.store.has(env.abs(`/js/i18n/${c}.json`)), 'la instalación no precargó ' + c);
    }
    // Con red, una tabla corregida sustituye a la guardada aunque CACHE no cambie.
    const fresh = response();
    assert.equal(await fetchThrough(env, '/js/i18n/de.json', fresh), fresh);
    // Sin red sirve la guardada, y una tabla que no está nunca cae a index.html.
    assert.ok(await fetchOffline(env, '/js/i18n/de.json'));
    assert.notEqual((await fetchOffline(env, '/js/i18n/de.json')).type, 'error');
    assert.equal((await fetchOffline(env, '/js/i18n/xx.json')).type, 'error');
  });
});
