// Código QR de la verificación en dos pasos (N-10). Las huellas son de matrices hechas con
// otro generador (qrcode-generator 2.0.4), y las máscaras, las que elige Core Image de macOS.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { qrMatrix, qrSvg } from '../../js/ui/qr.mjs';

const URL_2FA = 'otpauth://totp/NeverRed:ana%40t.local?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP&issuer=NeverRed';
const lines = grid => grid.map(row => row.join('')).join('\n');

test('la matriz es la misma que da otro generador, del tamaño más pequeño al mayor', () => {
  for (const [text, version, mask, sha] of [
    ['a', 1, 3, '8503acd70f562cac'],
    [URL_2FA, 6, 4, 'fbb6a8a4036e22ff'],
    ['ñ'.repeat(5), 1, 7, 'c41485ecc746d1fe'], // dos bytes por letra
    ['x'.repeat(100), 6, 3, '57004a2bb3595724'],
    ['x'.repeat(120), 7, 2, 'b91b7e904d3e58a9'], // desde aquí, el tamaño va escrito en el código
    ['x'.repeat(200), 10, 2, '64e9db0f7dcfa486'], // el contador pasa a dos bytes y hay bloques desiguales
    ['x'.repeat(330), 13, 2, '4f9f0d39a316cc3e'],
    ['x'.repeat(900), 24, 2, '4302d9090bc09273'],
    ['x'.repeat(1500), 32, 3, '5c60535c2b5f5427'], // la única con otra separación entre las marcas
    ['x'.repeat(2331), 40, 3, '6e4c10d9089c60c4'], // lo máximo que cabe
  ]) {
    const grid = qrMatrix(text, mask);
    assert.equal(grid.length, version * 4 + 17, `versión de ${text.length} letras`);
    assert.equal(createHash('sha256').update(lines(grid)).digest('hex').slice(0, 16), sha, `versión ${version}`);
  }
  assert.throws(() => qrMatrix('x'.repeat(2332)), RangeError);
});

test('elige la máscara que mejor se lee', () => {
  for (const [text, mask] of [['a', 5], ['hola mundo', 2], ['x'.repeat(120), 2], ['y'.repeat(330), 1]]) {
    assert.equal(lines(qrMatrix(text)), lines(qrMatrix(text, mask)), text.slice(0, 12));
  }
});

test('el SVG tiene margen, colores fijos y nombre, y dice lo mismo que la matriz', () => {
  const svg = qrSvg(URL_2FA, 'Código "QR" <de> prueba');
  const grid = qrMatrix(URL_2FA), side = grid.length + 8;
  assert.match(svg, /^<svg role="img" aria-label="Código &quot;QR&quot; &lt;de&gt; prueba" /);
  assert.ok(svg.includes(`viewBox="0 0 ${side} ${side}"`));
  assert.equal(Number(/ width="(\d+)"/.exec(svg)[1]) % side, 0, 'con módulos de medio píxel cuesta leerlo');
  // Blanco y negro también en el tema oscuro: hay lectores que no entienden el código invertido.
  assert.deepEqual([...svg.matchAll(/fill="([^"]+)"/g)].map(m => m[1]), ['#fff', '#000']);
  assert.doesNotMatch(svg, /style=/, 'la CSP no deja estilos en línea');
  const drawn = Array.from({ length: side }, () => Array(side).fill(0));
  for (const [, x, y, w] of svg.matchAll(/M(\d+) (\d+)h(\d+)v1h-\d+z/g)) for (let i = 0; i < +w; i++) drawn[+y][+x + i] = 1;
  assert.equal(lines(drawn.slice(4, -4).map(row => row.slice(4, -4))), lines(grid));
  assert.equal(drawn.flat().filter(Boolean).length, grid.flat().filter(Boolean).length, 'hay algo en el margen');
});
