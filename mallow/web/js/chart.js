/* The plan-limit chart. This half is pure geometry (Node-tested); the SVG drawing is added with the History tab. */
import { MONTHS } from './historyLogic.js';

const DEFAULT_MARGIN = { top: 8, right: 12, bottom: 24, left: 36 };
const LABEL_GAP = 44;           // least pixels between two x labels
const clamp = (v) => Math.max(0, Math.min(100, v));

/** "2026-11-03" -> { label: "Nov 3", monday: true } */
function dayInfo(day) {
  const [y, m, d] = String(day).split('-').map(Number);
  if (!y || !m || !d) return { label: String(day), monday: false };
  return { label: `${MONTHS[m - 1]} ${d}`, monday: new Date(Date.UTC(y, m - 1, d)).getUTCDay() === 1 };
}

/**
 * days: the API's day entries ({day, fiveHour, sevenDay}, at most 90). Missing values stay null: a gap is never
 * drawn through. SVG y grows downward, so yAt(100) is the top of the plot.
 */
export function chartModel({ days = [], width = 640, height = 220, margin = DEFAULT_MARGIN } = {}) {
  const m = { ...DEFAULT_MARGIN, ...margin };
  const n = days.length;
  const plotW = Math.max(1, width - m.left - m.right);
  const plotH = Math.max(1, height - m.top - m.bottom);
  let step = plotW / Math.max(1, n);
  if (step * Math.max(1, n) > plotW) step *= 1 - Number.EPSILON;
  const xAt = (i) => m.left + step * (i + 0.5);
  const yAt = (v) => m.top + plotH * (1 - clamp(v) / 100);
  const point = (i, v) => (typeof v === 'number' && Number.isFinite(v)
    ? { i, v: clamp(v), x: xAt(i), y: yAt(v) } : null);
  const series = { fiveHour: days.map((d, i) => point(i, d.fiveHour)), sevenDay: days.map((d, i) => point(i, d.sevenDay)) };

  let xTicks = [];
  const info = days.map((d) => dayInfo(d.day));
  if (n < 14) {                                    // a short range: every day, or every 2nd, or every 7th, whatever fits
    const k = [1, 2, 7].find((x) => step * x >= LABEL_GAP) || 7;
    for (let i = 0; i < n; i += k) xTicks.push({ i, label: info[i].label });
  } else {                                         // the first day of each week, thinned until the labels clear each other
    const mondays = info.map((x, i) => (x.monday ? i : -1)).filter((i) => i >= 0);
    const every = Math.max(1, Math.ceil(LABEL_GAP / (7 * step)));
    xTicks = mondays.filter((_, j) => j % every === 0).map((i) => ({ i, label: info[i].label }));
  }
  return { plotW, plotH, xAt, yAt, yTicks: [0, 25, 50, 75, 100], xTicks, series, step };
}

/* ---------------------------------------------------------------- drawing (DOM; not unit-tested) */
const NS = 'http://www.w3.org/2000/svg';
const el = (name, attrs = {}, text) => {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
};
const SERIES = [
  { key: 'fiveHour', label: '5-hour', cls: 's1' },
  { key: 'sevenDay', label: 'Week', cls: 's2' },
];

/** "Nov 20: 5-hour 87%, week 41%"; days with no reading say so. */
export function dayLabel(d) {
  const info = dayInfo(d.day).label;
  const parts = [];
  if (typeof d.fiveHour === 'number') parts.push(`5-hour ${Math.round(d.fiveHour)}%`);
  if (typeof d.sevenDay === 'number') parts.push(`week ${Math.round(d.sevenDay)}%`);
  return parts.length ? `${info}: ${parts.join(', ')}` : `${info}: no reading`;
}

/** Break a series into runs of consecutive points, so a gap is never drawn through. */
export function runs(points) {
  const out = [];
  let cur = [];
  for (const p of points) {
    if (p) cur.push(p);
    else if (cur.length) { out.push(cur); cur = []; }
  }
  if (cur.length) out.push(cur);
  return out;
}

/**
 * Draws the daily-peak chart into svg. Two lines (5-hour solid, week dashed) with 2 px surface rings on the points,
 * direct labels at each line's last point, one focusable column per day (arrow keys move between them) that shows
 * tip. Every non-null day value gets a circle.pt.
 */
export function drawChart(svg, tip, days, { width, height = 220 } = {}) {
  const wrap = svg.parentElement;
  const W = Math.max(280, Math.round(width || wrap.clientWidth || 640));
  const m = chartModel({ days, width: W, height, margin: { right: 58 } });
  const M = { top: 8, left: 36 };
  svg.replaceChildren();
  svg.setAttribute('viewBox', `0 0 ${W} ${height}`);
  svg.setAttribute('width', String(W));
  svg.setAttribute('height', String(height));

  for (const t of m.yTicks) {
    const y = m.yAt(t);
    svg.append(el('line', { class: t === 0 ? 'ax' : 'grid', x1: M.left, x2: M.left + m.plotW, y1: y, y2: y }));
    svg.append(el('text', { class: 'ytick', x: M.left - 6, y: y + 4, 'text-anchor': 'end' }, `${t}%`));
  }
  for (const t of m.xTicks) svg.append(el('text', { class: 'xtick', x: m.xAt(t.i), y: M.top + m.plotH + 17, 'text-anchor': 'middle' }, t.label));

  const r = m.step >= 10 ? 4 : 3;
  const lastPts = [];
  for (const s of SERIES) {
    const pts = m.series[s.key];
    for (const run of runs(pts)) {
      if (run.length > 1) svg.append(el('path', { class: `ln ${s.cls}`, d: run.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('') }));
    }
    for (const p of pts) if (p) svg.append(el('circle', { class: `pt ${s.cls}`, cx: p.x.toFixed(1), cy: p.y.toFixed(1), r }));
    const last = [...pts].reverse().find(Boolean);
    if (last) lastPts.push({ s, last });
  }
  // direct labels: right of each line's last point, nudged apart when they would touch
  lastPts.sort((a, b) => a.last.y - b.last.y);
  let prev = -99;
  for (const { s, last } of lastPts) {
    let y = last.y + 4;
    if (y - prev < 14) y = prev + 14;
    prev = y;
    const x = Math.min(last.x + r + 6, W - 40);
    svg.append(el('text', { class: `dl ${s.cls}`, x, y }, s.label));
  }

  // one column per day: the keyboard and pointer target, and the tooltip source
  const cross = el('line', { class: 'cross', y1: M.top, y2: M.top + m.plotH, hidden: '' });
  svg.append(cross);
  const cols = days.map((d, i) => {
    const c = el('rect', { class: 'col', x: (m.xAt(i) - m.step / 2).toFixed(1), y: M.top, width: m.step.toFixed(2), height: m.plotH, tabindex: i === 0 ? '0' : '-1', 'aria-label': dayLabel(d) });
    c.dataset.i = String(i);
    svg.append(c);
    return c;
  });
  const show = (i) => {
    const d = days[i];
    const x = m.xAt(i);
    cross.removeAttribute('hidden');
    cross.setAttribute('x1', x); cross.setAttribute('x2', x);
    tip.textContent = dayLabel(d);
    tip.hidden = false;
    const w = tip.offsetWidth;
    const top = Math.min(...[m.series.fiveHour[i], m.series.sevenDay[i]].filter(Boolean).map((p) => p.y), M.top + m.plotH / 2);
    tip.style.left = `${Math.max(0, Math.min(W - w, x - w / 2))}px`;
    tip.style.top = `${Math.max(0, top - 40)}px`;
  };
  const hide = () => { cross.setAttribute('hidden', ''); tip.hidden = true; };
  cols.forEach((c, i) => {
    c.addEventListener('pointerenter', () => show(i));
    c.addEventListener('focus', () => show(i));
    c.addEventListener('blur', hide);
  });
  svg.addEventListener('pointerleave', () => { if (!svg.contains(document.activeElement) || document.activeElement === svg) hide(); else show(+document.activeElement.dataset.i); });
  svg.addEventListener('keydown', (e) => {
    const cur = cols.indexOf(document.activeElement);
    const j = { ArrowRight: cur + 1, ArrowLeft: cur - 1, Home: 0, End: cols.length - 1 }[e.key];
    if (cur < 0 || j === undefined || j < 0 || j >= cols.length) return;
    e.preventDefault();
    cols[cur].tabIndex = -1; cols[j].tabIndex = 0; cols[j].focus();
  });
  svg.addEventListener('pointerdown', (e) => { const c = e.target.closest && e.target.closest('.col'); if (c) show(+c.dataset.i); });
  return m;
}
