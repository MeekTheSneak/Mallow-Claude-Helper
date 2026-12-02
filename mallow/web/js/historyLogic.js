/* What the History tab says and decides, as pure functions (no DOM), so Node can test it. */
import { baseName, kTok, plural } from './logic.js';

export { kTok };
export const base = baseName;

export const PRICING_CHECKED = '2026-12-01';
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const RANGE_LABEL = { 7: 'the last 7 days', 30: 'the last 30 days', 90: 'the last 90 days', all: 'all time' };

/** API-equivalent dollars: "-" for no figure, "<$0.01" for a trace, "$1,235" from 1,000. atLeast adds "+". */
export function fmtUsd(n, atLeast = false) {
  if (n === null || n === undefined || !Number.isFinite(n)) return '-';
  const plus = atLeast ? '+' : '';
  if (n <= 0) return `$0.00${plus}`;
  if (n < 0.01) return `<$0.01${plus}`;
  if (n >= 1000 || n.toFixed(2) === '1000.00') return `$${Math.round(n).toLocaleString('en-US')}${plus}`;
  return `$${n.toFixed(2)}${plus}`;
}

export const pct = (x) => `${Math.round((Number.isFinite(x) ? x : 0) * 100)}%`;

export function fmtDur(minutes) {
  const m = Math.max(0, Math.round(minutes || 0));
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return m % 60 ? `${h}h ${m % 60}m` : `${h}h`;
}

function dateOf(iso, timeZone, opts) {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return null;
  const out = {};
  for (const p of new Intl.DateTimeFormat('en-US', { timeZone, ...opts }).formatToParts(new Date(t))) out[p.type] = p.value;
  return out;
}

/** "Nov 20" */
export function fmtDay(iso, timeZone) {
  const p = dateOf(iso, timeZone, { month: 'short', day: 'numeric' });
  return p ? `${p.month} ${p.day}` : '';
}

/** "Nov 20, 2026" */
export function fmtDate(iso, timeZone) {
  const p = dateOf(iso, timeZone, { month: 'short', day: 'numeric', year: 'numeric' });
  return p ? `${p.month} ${p.day}, ${p.year}` : '';
}

const DEFAULTS = { range: '30', project: 'all', q: '', sort: 'new', offset: 0, limit: 25 };

/** The query string for the history calls: only values that differ from the defaults, encoded. No leading "?". */
export function queryString(params = {}) {
  const out = [];
  for (const key of Object.keys(DEFAULTS)) {
    const v = params[key];
    if (v === undefined || v === null || String(v) === String(DEFAULTS[key])) continue;
    out.push(`${key}=${encodeURIComponent(v)}`);
  }
  return out.join('&');
}

/** The footnote under the dollars. totals: {unpricedSessions, unpricedModels}; pricing: {checked}. */
export function costNote(totals, pricing) {
  const checked = (pricing && pricing.checked) || PRICING_CHECKED;
  let text = `API-equivalent cost is what these tokens would cost at Anthropic's standard API prices (checked ${checked}). `
    + 'It is not your bill: Claude Code plans are billed differently.';
  const n = (totals && totals.unpricedSessions) || 0;
  if (n > 0) {
    const ids = (totals.unpricedModels || []).slice();
    const shown = ids.slice(0, 3).join(', ') + (ids.length > 3 ? ` and ${ids.length - 3} more` : '');
    const which = ids.length ? ` (${shown})` : '';
    text += n === 1
      ? ` 1 session uses a model Mallow has no price for${which}, so its dollars are left out.`
      : ` ${n} sessions use a model Mallow has no price for${which}, so their dollars are left out.`;
  }
  return text;
}

/** "Reading 12 of 40 files" while the index builds. status: the summary (or any {building, progress}). */
export function progressText(status) {
  if (!status || !status.building) return '';
  const { done = 0, total = 0 } = status.progress || {};
  return total > 0 ? `Reading ${done} of ${plural(total, 'file')}` : 'Reading your session history';
}

/** Shown only during the first read of a long history, before any session is known. */
export function firstRunNote(status) {
  if (!status || !status.building || !status.empty) return '';
  const { done = 0, total = 0 } = status.progress || {};
  return done < total ? 'The first read of a long history takes a while. It is saved, so later starts are quick.' : '';
}

export function leadText(summary) {
  const s = summary || {};
  if (s.empty) return `No Claude Code sessions yet. Mallow reads them from ${s.root || 'your Claude Code folder'} as you use Claude Code.`;
  const n = (s.totals && s.totals.sessions) || 0;
  const label = RANGE_LABEL[s.range] || RANGE_LABEL[30];
  if (n === 0) return s.range === 'all' ? 'No sessions match your search.' : `No sessions in ${label} match your search.`;
  return `${plural(n, 'session')} from ${label}`;
}

const ICONS = { 'Cold cache': 'other', 'Big tool result': 'read', 'Re-read file': 'read', 'Heavy start': 'plan',
  'Long session': 'think', 'Subagent heavy': 'agent' };
export const kindIcon = (kind) => ICONS[kind] || 'other';

export function findingView(f) {
  const others = (f.sessions || 1) - 1;
  return {
    title: f.kind,
    amount: fmtUsd(f.usd),
    detail: f.detail,
    fix: f.fix,
    in: f.title ? `in "${f.title}"` : '',
    more: others > 0 ? `and ${others} more ${others === 1 ? 'session' : 'sessions'}` : '',
  };
}

export function sessionRowView(item, timeZone) {
  return {
    title: item.title,
    when: fmtDay(item.start || item.end, timeZone),
    dur: fmtDur(item.minutes),
    usd: fmtUsd(item.usd, item.unpriced),
    hit: pct(item.hit),
    hitBad: item.hit < 0.7,
    flags: item.flags ? plural(item.flags, 'flag') : '',
  };
}

export const limitsLead = (limits) => (limits && limits.samples > 0
  ? 'Highest 5-hour and weekly use per day.'
  : 'Plan-limit history starts when the Mallow plugin is installed.');
