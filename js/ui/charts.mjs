/* NeverRed — gráficos pequeños del panel y de los informes (2.14.3).
 *
 * Devuelven marcado: barras en HTML (el texto se lee a cualquier ancho y las
 * anchuras se aplican luego con applyDynamicStyles, sin estilos inline por la
 * CSP) y SVG para el calendario y las columnas. Cada gráfico tiene al lado su
 * tabla o su resumen en texto: el color nunca es la única pista. */
import { axisWidth, fmtTick } from '../core/format.mjs';
import { NR } from '../core/nr.mjs';
import { niceTicks } from '../core/util.mjs';
import { currentLocale, t } from '../i18n/i18n.mjs';

const pct1 = x => Math.round(x * 10) / 10;

/** Agrupa en «Otros» lo que pasa de `max` filas, ya ordenadas de mayor a menor. */
export function topRows(rows, max, otherLabel = t('Otros')) {
  if (rows.length <= max) return rows;
  const rest = rows.slice(max - 1);
  return [...rows.slice(0, max - 1), {
    name: `${otherLabel} (${rest.length})`,
    value: rest.reduce((s, r) => s + r.value, 0),
    avg: rest.some(r => r.avg != null) ? rest.reduce((s, r) => s + (r.avg || 0), 0) : null,
    other: true,
  }];
}

/** Barras horizontales ordenadas: nombre, barra (con la marca de la media si
 *  la hay) y valor con su parte del total. rows: [{name, value, avg?}]. */
export function hbarsHTML(rows, { esc, fmt, total, avgLabel }) {
  const max = Math.max(...rows.map(r => Math.max(r.value, r.avg || 0)), 0.01);
  const body = rows.map(r => {
    const share = total > 0 ? Math.round((r.value / total) * 100) : 0;
    const avg = r.avg != null && r.avg > 0
      ? `<span class="hbar-avg" data-l="${pct1(Math.min(100, (r.avg / max) * 100))}" title="${esc(avgLabel)}: ${esc(fmt(r.avg))}"></span>` : '';
    return `<div class="hbar-row${r.other ? ' other' : ''}">
      <span class="hbar-name" title="${esc(r.name)}">${esc(r.name)}</span>
      <span class="hbar-track" aria-hidden="true"><span class="hbar-fill" data-w="${pct1((r.value / max) * 100)}"></span>${avg}</span>
      <span class="hbar-val">${esc(fmt(r.value))} <span class="muted small">${share} %</span></span>
    </div>`;
  }).join('');
  return `<div class="hbars">${body}</div>`;
}

/** Cascada horizontal: cada fila es un tramo [desde, hasta] sobre una escala
 *  común. steps: [{name, from, to, kind: 'in'|'out'|'total'}]. */
export function waterfallHTML(steps, { esc, fmt }) {
  const lo = Math.min(0, ...steps.map(s => Math.min(s.from, s.to)));
  const hi = Math.max(0.01, ...steps.map(s => Math.max(s.from, s.to)));
  const span = hi - lo;
  const at = v => pct1(((v - lo) / span) * 100);
  const zero = lo < 0 ? `<span class="wf-zero" data-l="${at(0)}"></span>` : '';
  return `<div class="hbars waterfall">` + steps.map(s => {
    const a = Math.min(s.from, s.to), b = Math.max(s.from, s.to);
    const neg = s.kind === 'total' && s.to < 0;
    const value = s.kind === 'out' ? -(s.from - s.to) : (s.kind === 'total' ? s.to : s.to - s.from);
    return `<div class="hbar-row wf-${s.kind}${neg ? ' neg' : ''}">
      <span class="hbar-name" title="${esc(s.name)}">${esc(s.name)}</span>
      <span class="hbar-track" aria-hidden="true">${zero}<span class="hbar-fill" data-l="${at(a)}" data-w="${pct1(Math.max(0.4, at(b) - at(a)))}"></span></span>
      <span class="hbar-val">${esc(fmt(value))}</span>
    </div>`;
  }).join('') + `</div>`;
}

/** Lunes de la semana de una fecha 'YYYY-MM-DD' (UTC, sin zona horaria). */
function mondayOf(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  const day = Date.UTC(y, m - 1, d);
  const wd = (new Date(day).getUTCDay() + 6) % 7; // 0 = lunes
  return day - wd * 86400000;
}
const isoOf = time => new Date(time).toISOString().slice(0, 10);

/** Niveles del calendario: 0 sin gasto; 1-4 por cuartiles de los días con
 *  gasto, para que un alquiler no deje todo lo demás en el primer tono. */
export function heatLevels(values) {
  const v = values.filter(x => x > 0).sort((a, b) => a - b);
  if (!v.length) return () => 0;
  const q = k => v[Math.min(v.length - 1, Math.floor((v.length * k) / 4))];
  const cuts = [q(1), q(2), q(3)];
  return x => (x <= 0 ? 0 : 1 + cuts.filter(c => x > c).length);
}

/** Calendario de gasto: una columna por semana (lunes arriba) hasta `end`.
 *  spend: {'YYYY-MM-DD': importe}. Devuelve el SVG. */
export function heatmapSVG(spend, { end, weeks, width, esc, fmt, dateLabel, color }) {
  const labelW = 22, top = 16;
  const cell = Math.max(9, Math.min(18, Math.floor((width - labelW) / weeks)));
  const W = labelW + cell * weeks, H = top + cell * 7 + 2;
  const first = mondayOf(end) - (weeks - 1) * 7 * 86400000;
  const level = heatLevels(Object.values(spend));
  const OPACITY = [0, 0.28, 0.5, 0.75, 1];
  let s = `<svg class="heatmap" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${esc(t('Gasto de cada día en las últimas {n} semanas', { n: weeks }))}">`;
  // Iniciales de lunes, miércoles, viernes y domingo en el idioma de la interfaz.
  const wd = new Intl.DateTimeFormat(currentLocale(), { weekday: 'narrow', timeZone: 'UTC' });
  [0, 2, 4, 6].forEach(r => {
    s += `<text x="0" y="${top + r * cell + cell - 3}" font-size="9" fill="var(--muted)">${esc(wd.format(new Date(Date.UTC(2024, 0, 1 + r))))}</text>`;
  });
  // Rótulo en la primera semana que empieza en un mes nuevo; nunca dos a
  // menos de tres semanas (no caben) ni pegado al borde derecho.
  let lastMonth = isoOf(first).slice(5, 7), lastLabel = -3;
  for (let w = 0; w < weeks; w++) {
    const monday = first + w * 7 * 86400000;
    const mk = isoOf(monday).slice(5, 7);
    if (mk !== lastMonth || w === 0) {
      if (w - lastLabel >= 3 && w < weeks - 2) {
        s += `<text x="${labelW + w * cell}" y="10" font-size="9" fill="var(--muted)">${NR.monthShort(isoOf(monday))}</text>`;
        lastLabel = w;
      }
      lastMonth = mk;
    }
    for (let r = 0; r < 7; r++) {
      const iso = isoOf(monday + r * 86400000);
      if (iso > end) continue;
      const v = spend[iso] || 0, lv = level(v);
      const x = labelW + w * cell, y = top + r * cell;
      const fill = lv ? `fill="${color}" fill-opacity="${OPACITY[lv]}"` : 'fill="var(--panel2)"';
      s += `<rect class="day" data-d="${iso}" x="${x + 1}" y="${y + 1}" width="${cell - 2}" height="${cell - 2}" rx="2" ${fill} stroke="var(--line)" stroke-width=".5"><title>${esc(dateLabel(iso))} · ${esc(v ? fmt(v) : t('sin gasto'))}</title></rect>`;
    }
  }
  return { svg: s + '</svg>', opacity: OPACITY };
}

/** Gasto de cada semana del calendario (lunes a domingo, la última hasta
 *  `end`), en céntimos exactos: [{monday, total, days}], la más reciente
 *  primero. */
export function weekTotals(spend, end, weeks) {
  const first = mondayOf(end) - (weeks - 1) * 7 * 86400000;
  const out = [];
  for (let w = 0; w < weeks; w++) {
    const monday = first + w * 7 * 86400000;
    let cents = 0, days = 0;
    for (let r = 0; r < 7; r++) {
      const iso = isoOf(monday + r * 86400000);
      if (iso > end || !spend[iso]) continue;
      cents += NR.toCents(spend[iso]);
      if (spend[iso] > 0) days++;
    }
    out.push({ monday: isoOf(monday), total: NR.fromCents(cents), days });
  }
  return out.reverse();
}

/** Columnas por mes (una sola serie). rows: [{label, value}]. */
export function columnsSVG(rows, { width, height = 150, color, esc, fmt, label, unit = '' }) {
  const W = width, H = height, padR = 8, padT = 8, padB = 20;
  const vals = rows.map(r => r.value).filter(v => v != null);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const scale = niceTicks(lo, hi || 1, 3), padL = axisWidth(scale, 10, unit);
  const Y = v => padT + (1 - (v - scale.lo) / (scale.hi - scale.lo)) * (H - padT - padB);
  const slot = (W - padL - padR) / rows.length, bw = Math.max(4, Math.min(28, slot * 0.6));
  const f1 = x => Math.round(x * 10) / 10;
  let s = `<svg class="assets-chart" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${esc(label)}">`;
  for (const v of scale.ticks) {
    s += `<line x1="${padL}" y1="${f1(Y(v))}" x2="${W - padR}" y2="${f1(Y(v))}" stroke="var(--line)"/>`;
    s += `<text x="${padL - 6}" y="${f1(Y(v) + 3)}" text-anchor="end" font-size="10" fill="var(--muted)">${esc(fmtTick(v, scale.decimals) + unit)}</text>`;
  }
  const step = Math.max(1, Math.ceil(rows.length / Math.floor((W - padL) / 34)));
  rows.forEach((r, i) => {
    const x = padL + i * slot + (slot - bw) / 2;
    const y0 = Y(0), y1 = Y(r.value || 0);
    if (r.value != null) s += `<rect x="${f1(x)}" y="${f1(Math.min(y0, y1))}" width="${f1(bw)}" height="${f1(Math.max(1, Math.abs(y1 - y0)))}" rx="3" fill="${color}"><title>${esc(r.label)} · ${esc(fmt(r.value))}</title></rect>`;
    // Contando desde el último: el mes en curso siempre lleva rótulo.
    if ((rows.length - 1 - i) % step === 0) s += `<text x="${f1(x + bw / 2)}" y="${H - 5}" text-anchor="middle" font-size="10" fill="var(--muted)">${esc(r.short || r.label)}</text>`;
  });
  return s + '</svg>';
}
