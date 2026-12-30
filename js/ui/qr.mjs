/* NeverRed — códigos QR para la verificación en dos pasos (N-10).
 *
 * Los dibuja la propia página: la clave no pasa por ningún otro servicio. Solo lo que
 * hace falta para un enlace `otpauth://`: texto en bytes, corrección de errores de nivel M
 * (se lee con un 15 % dañado) y el tamaño más pequeño en el que quepa. Sigue la norma
 * ISO/IEC 18004. En la matriz, 1 es negro, 0 blanco y `null`, sin asignar.
 *
 * El sitio de las marcas de alineación, el relleno y el recorrido en zigzag salen de la
 * biblioteca de Project Nayuki (MIT, AVISOS.md). */
import { esc } from '../core/util.mjs';

// Nivel M, de la versión 1 a la 40: bytes de corrección por bloque y número de bloques.
const EC_BYTES = [10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
  26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28];
const BLOCKS = [1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
  17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49];

const MASKS = [
  (x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, x => x % 3 === 0, (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => (x * y) % 2 + (x * y) % 3 === 0,
  (x, y) => ((x * y) % 2 + (x * y) % 3) % 2 === 0, (x, y) => ((x + y) % 2 + (x * y) % 3) % 2 === 0];

const binary = (n, width) => n.toString(2).padStart(width, '0');

/* ---------------- Corrección de errores (Reed-Solomon en GF(256)) ---------------- */
function multiply(a, b) {
  let out = 0;
  for (; b; b >>= 1) {
    if (b & 1) out ^= a;
    a = (a << 1) ^ (a & 128 ? 0x11d : 0);
  }
  return out;
}

/** Coeficientes de (x + 1)(x + 2)(x + 4)… con `count` factores, sin el primero, que es 1. */
function generator(count) {
  let poly = [1];
  for (let i = 0, root = 1; i < count; i++, root = multiply(root, 2)) {
    const before = poly;
    poly = [...before, 0].map((c, j) => c ^ (j ? multiply(before[j - 1], root) : 0));
  }
  return poly.slice(1);
}

function correction(data, poly) {
  const rest = [...data, ...poly.map(() => 0)];
  data.forEach((_, i) => {
    const lead = rest[i];
    if (lead) poly.forEach((c, j) => { rest[i + 1 + j] ^= multiply(c, lead); });
  });
  return rest.slice(data.length);
}

/* ---------------- Patrones fijos ---------------- */
/** `value` seguido de sus bits de control: el resto de dividirlo entre `poly`, de grado `bits`. */
function withCheck(value, poly, bits) {
  let rest = value << bits;
  for (let i = 20; i >= bits; i--) if ((rest >> i) & 1) rest ^= poly << (i - bits);
  return (value << bits) | rest;
}

/** Fila y columna de las marcas de alineación. */
function alignment(version) {
  if (version === 1) return [];
  const count = Math.floor(version / 7) + 2, last = version * 4 + 10;
  const gap = version === 32 ? 26 : Math.ceil((last - 6) / (count - 1) / 2) * 2;
  return [6, ...Array.from({ length: count - 1 }, (_, i) => last - gap * (count - 2 - i))];
}

/** La matriz con todo lo que no son datos. Deja sitio para el formato (`putFormat`). */
function frame(version) {
  const size = version * 4 + 17;
  const grid = Array.from({ length: size }, () => Array(size).fill(null));
  /** Cuadrado de anillos alternos alrededor de un centro. */
  const rings = (cx, cy, radius, white) => {
    for (let y = Math.max(0, cy - radius); y <= Math.min(size - 1, cy + radius); y++) {
      for (let x = Math.max(0, cx - radius); x <= Math.min(size - 1, cx + radius); x++) {
        grid[y][x] = white.includes(Math.max(Math.abs(x - cx), Math.abs(y - cy))) ? 0 : 1;
      }
    }
  };
  for (let i = 0; i < size; i++) grid[6][i] = grid[i][6] = i % 2 ? 0 : 1;
  for (const [x, y] of [[3, 3], [size - 4, 3], [3, size - 4]]) rings(x, y, 4, [2, 4]);
  const marks = alignment(version), end = size - 7;
  for (const y of marks) {
    for (const x of marks) {
      if (!((x === 6 && y === 6) || (x === 6 && y === end) || (x === end && y === 6))) rings(x, y, 2, [1]);
    }
  }
  if (version >= 7) {
    const bits = withCheck(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const a = size - 11 + i % 3, b = Math.floor(i / 3);
      grid[a][b] = grid[b][a] = (bits >> i) & 1;
    }
  }
  putFormat(grid, 0);
  return grid;
}

/** Nivel de corrección (M es 00) y máscara, dos veces, y el módulo que siempre es negro. */
function putFormat(grid, mask) {
  const size = grid.length, bits = withCheck(mask, 0x537, 10) ^ 0x5412;
  for (let i = 0; i < 15; i++) {
    const on = (bits >> i) & 1;
    if (i < 8) grid[i < 6 ? i : i + 1][8] = on; else grid[8][i === 8 ? 7 : 14 - i] = on;
    if (i < 8) grid[8][size - 1 - i] = on; else grid[size - 15 + i][8] = on;
  }
  grid[size - 8][8] = 1;
}

/* ---------------- Datos ---------------- */
/** Los bytes del texto repartidos en bloques, con su corrección y entrelazados. */
function codewords(bytes, version, room) {
  const bits = '0100' + binary(bytes.length, version < 10 ? 8 : 16) + bytes.map(b => binary(b, 8)).join('') + '0000';
  const data = bits.match(/.{8}/g).map(b => parseInt(b, 2));
  for (let pad = 0xec; data.length < room; pad ^= 0xec ^ 0x11) data.push(pad);
  const count = BLOCKS[version - 1], short = Math.floor(room / count), poly = generator(EC_BYTES[version - 1]);
  const blocks = [];
  for (let i = 0, at = 0; i < count; i++) {
    const size = short + (i >= count - room % count ? 1 : 0); // los últimos llevan uno más
    blocks.push(data.slice(at, at += size));
  }
  const mix = lists => Array.from({ length: Math.max(...lists.map(l => l.length)) },
    (_, i) => lists.filter(l => i < l.length).map(l => l[i])).flat();
  return [...mix(blocks), ...mix(blocks.map(b => correction(b, poly)))];
}

/** Escribe los datos en zigzag, de dos en dos columnas desde la derecha, con su máscara. */
function fill(empty, words, mask) {
  const grid = empty.map(row => [...row]), size = grid.length;
  let n = 0;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right = 5; // la columna 6 es un patrón fijo
    for (let i = 0; i < size; i++) {
      const y = (right + 1) & 2 ? i : size - 1 - i;
      for (const x of [right, right - 1]) {
        if (grid[y][x] !== null) continue;
        const bit = (words[n >> 3] >> (7 - (n & 7))) & 1; // al acabar los datos, 0
        grid[y][x] = bit ^ (MASKS[mask](x, y) ? 1 : 0);
        n++;
      }
    }
  }
  putFormat(grid, mask);
  return grid;
}

/** Lo que cuesta leerla, según la norma: rachas, manchas, falsas esquinas y desequilibrio. */
function penalty(grid) {
  const rows = grid.map(r => r.join('')), cols = grid.map((_, x) => grid.map(r => r[x]).join(''));
  let points = 0;
  for (const line of [...rows, ...cols]) {
    for (const run of line.match(/0{5,}|1{5,}/g) || []) points += run.length - 2;
    points += 40 * [...line.matchAll(/(?=10111010000|00001011101)/g)].length;
  }
  for (let y = 1; y < rows.length; y++) {
    for (let x = 1; x < rows.length; x++) {
      const four = grid[y][x] + grid[y - 1][x] + grid[y][x - 1] + grid[y - 1][x - 1];
      if (four === 0 || four === 4) points += 3;
    }
  }
  const dark = grid.flat().reduce((sum, m) => sum + m, 0) / rows.length ** 2;
  return points + 10 * Math.floor(Math.abs(dark - .5) * 20);
}

/** Matriz del código QR de un texto. `mask` solo se fija en las pruebas. */
export function qrMatrix(text, mask) {
  const bytes = [...new TextEncoder().encode(text)];
  for (let version = 1; version <= 40; version++) {
    const empty = frame(version);
    const free = empty.flat().filter(m => m === null).length;
    const room = Math.floor(free / 8) - EC_BYTES[version - 1] * BLOCKS[version - 1];
    // Delante van medio byte de modo y el contador, de uno o dos bytes; detrás, otro medio.
    if (bytes.length + (version < 10 ? 2 : 3) > room) continue;
    const words = codewords(bytes, version, room);
    const options = (mask === undefined ? MASKS.map((_, i) => i) : [mask]).map(m => fill(empty, words, m));
    const points = options.map(penalty);
    return options[points.indexOf(Math.min(...points))];
  }
  throw new RangeError('qr');
}

/** El código como SVG, con el margen blanco de cuatro módulos que necesitan los lectores
 *  también sobre un fondo oscuro. Cada módulo mide un número entero de píxeles. */
export function qrSvg(text, label) {
  const grid = qrMatrix(text), size = grid.length + 8;
  const side = size * Math.max(2, Math.floor(240 / size));
  const dark = grid.map((row, y) => [...row.join('').matchAll(/1+/g)]
    .map(m => `M${m.index + 4} ${y + 4}h${m[0].length}v1h-${m[0].length}z`).join('')).join('');
  return `<svg role="img" aria-label="${esc(label)}" viewBox="0 0 ${size} ${size}" width="${side}" height="${side}" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${size}v${size}H0z"/><path fill="#000" d="${dark}"/></svg>`;
}
