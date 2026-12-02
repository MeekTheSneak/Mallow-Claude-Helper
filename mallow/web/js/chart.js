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
