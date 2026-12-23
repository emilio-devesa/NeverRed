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
    async match(req) { return store.get(abs(req.url || req)); },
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
