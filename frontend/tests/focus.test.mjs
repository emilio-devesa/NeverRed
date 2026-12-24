// El foco del teclado al repintar una lista (U-36), con un árbol mínimo. En el
// navegador real lo recorre `focusScenario` de e2e/e2e.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const { paintList } = await import('../../js/core/util.mjs');

const focusable = node => Object.assign(node, { focus() { document.activeElement = this; } });

/** Lista cuyo «HTML» es JSON: cada fila, una lista de controles («edit:a»), y un
 *  control suelto detrás de las filas, un texto («#btnMore»). */
function makeList(content) {
  let rows = [], controls = [];
  const control = text => {
    const [name, value] = text.split(':');
    return focusable({ id: text[0] === '#' ? text.slice(1) : '', dataset: value ? { [name]: value } : {} });
  };
  const box = focusable({
    contains: el => rows.includes(el) || controls.includes(el),
    querySelectorAll: sel => (sel.includes('.entry') ? rows : controls),
    set innerHTML(html) {
      controls = [];
      rows = [];
      for (const item of JSON.parse(html)) {
        const own = [item].flat().map(control);
        controls.push(...own);
        if (Array.isArray(item)) rows.push(focusable({ item, contains: el => own.includes(el) }));
      }
    },
  });
  const paint = (items, gone) => paintList(box, JSON.stringify(items), gone);
  globalThis.document = { activeElement: null };
  paint(content);
  return { box, paint, focus: i => controls[i].focus(), row: i => rows[i], control: i => controls[i] };
}
const entry = id => [`edit:${id}`, `del:${id}`];

test('U-36: el foco sigue en el mismo control aunque su fila cambie de sitio', () => {
  const list = makeList([entry('a'), entry('b'), entry('c')]);
  list.focus(5); // «Eliminar» de c
  list.paint([entry('c'), entry('a'), entry('b')]);
  assert.equal(document.activeElement, list.control(1));
});

test('U-36: al quitar una fila, el foco va a la que ocupa su lugar, no a su botón', () => {
  const list = makeList([entry('a'), entry('b'), entry('c')]);
  list.focus(3);
  list.paint([entry('a'), entry('c')]);
  assert.equal(document.activeElement, list.row(1));
  assert.equal(document.activeElement.tabIndex, -1, 'la fila no se puede enfocar');
  list.focus(3); // la última: queda la anterior
  list.paint([entry('a')]);
  assert.equal(document.activeElement, list.row(0));
  list.focus(1);
  list.paint([]);
  assert.equal(document.activeElement, list.box);
});

test('U-36: las filas numeradas heredan el número, pero no el foco del botón', () => {
  const list = makeList([['remove:0'], ['remove:1'], ['remove:2']]);
  list.focus(1);
  list.paint([['remove:0'], ['remove:1']], true);
  assert.equal(document.activeElement, list.row(1));
});

test('U-36: «Mostrar más» lleva a la primera fila nueva', () => {
  const list = makeList([entry('a'), entry('b'), '#btnMore']);
  list.focus(4);
  list.paint([entry('a'), entry('b'), '#btnMore']); // nada nuevo: sigue en el botón
  assert.equal(document.activeElement, list.control(4));
  list.paint([entry('a'), entry('b'), entry('c'), entry('d'), '#btnMore']);
  assert.equal(document.activeElement, list.row(2));
});

test('U-36: un control sin nombre propio deja el foco en su fila, y fuera de la lista no se toca', () => {
  const list = makeList([['enlace'], ['enlace']]);
  list.focus(1);
  list.paint([['enlace'], ['enlace']]);
  assert.equal(document.activeElement, list.row(1));
  const outside = document.activeElement = { id: 'buscar' };
  list.paint([['enlace']]);
  assert.equal(document.activeElement, outside);
});
