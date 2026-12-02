/* The window's rules and words, with no DOM: which sessions get a place in the room, furs, rows, selection,
   the summary line, timers, meters and labels (spec 6.1 to 6.3). Tested under Node (tests/js). */

export const PRIORITY = { needs_ok: 0, your_turn: 1, working: 2, idle: 3 };
export const ROOM_MAX = 6;          // hamsters in the room (spec 6.2)
export const NOTES_MAX = 3;         // notes in the detail (spec 6.3)
export const FUR_COUNT = 6;         // Mallow's own fur, then five tints
export const STATE_LABEL = { working: 'Working', needs_ok: 'Needs your OK', your_turn: 'Your turn', idle: 'Idle' };

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

export function baseName(p) {
  const parts = String(p || '').split(/[\\/]/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : '';
}

export function kTok(t) {
  if (t >= 1e6) return `${+(t / 1e6).toFixed(1)}M`;
  if (t >= 1000) return `${Math.round(t / 1000)}k`;
  return String(Math.round(t || 0));
}

export function byFirstSeen(a, b) {
  return (a.firstSeen ?? 0) - (b.firstSeen ?? 0) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
}

export function byPriority(a, b) {
  return (PRIORITY[a.state] ?? 9) - (PRIORITY[b.state] ?? 9) || byFirstSeen(a, b);
}

/** Ids of the sessions that get a hamster: needs your OK, then your turn, working, idle; ties by first seen. */
export function pickRoom(records, max = ROOM_MAX) {
  return [...records].sort(byPriority).slice(0, max).map((r) => r.id);
}

/** Rows: the sessions in the room, in the order they were first seen; the rest wait behind "Show N more". */
export function rowsView(records, roomIds) {
  const inRoom = new Set(roomIds);
  const ordered = [...records].sort(byFirstSeen);
  return { shown: ordered.filter((r) => inRoom.has(r.id)), rest: ordered.filter((r) => !inRoom.has(r.id)) };
}

/** Furs for the hamsters in the room. A hamster keeps its fur while it stays; a newcomer takes the first fur
    nobody wears, oldest session first. Maps session id -> fur index (0 = Mallow's own). */
export function assignFurs(prev, roomRecords, count = FUR_COUNT) {
  const next = new Map();
  for (const r of roomRecords) if (prev.has(r.id)) next.set(r.id, prev.get(r.id));
  const used = new Set(next.values());
  for (const r of [...roomRecords].sort(byFirstSeen)) {
    if (next.has(r.id)) continue;
    let fur = 0;
    while (used.has(fur)) fur += 1;
    if (fur >= count) continue;
    next.set(r.id, fur);
    used.add(fur);
  }
  return next;
}

/** Keep the selection while that session lives; otherwise the session that most needs the person. */
export function defaultSelection(records, current) {
  if (current && records.some((r) => r.id === current)) return current;
  const top = [...records].sort(byPriority)[0];
  return top ? top.id : null;
}

/** The top bar's one line, most urgent first: "1 needs your OK, 2 working, 1 ready for you". */
export function summaryText(records) {
  const n = { needs_ok: 0, your_turn: 0, working: 0, idle: 0 };
  for (const r of records) if (r.state in n) n[r.state] += 1;
  const parts = [];
  if (n.needs_ok) parts.push(`${n.needs_ok} ${n.needs_ok === 1 ? 'needs' : 'need'} your OK`);
  if (n.your_turn) parts.push(`${n.your_turn} ready for you`);
  if (n.working) parts.push(`${n.working} working`);
  if (n.idle) parts.push(`${n.idle} idle`);
  return parts.length ? parts.join(', ') : 'No sessions right now';
}

export function summaryTone(records) {
  for (const s of ['needs_ok', 'your_turn', 'working']) if (records.some((r) => r.state === s)) return s;
  return 'idle';
}

/** m:ss, or h:mm:ss from an hour up. */
export function clockFmt(secs) {
  const s = Math.max(0, Math.floor(secs));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}

/** Seconds of cache left (negative once cold), or null when not known. */
export function cacheLeft(rec, nowSec) {
  return rec && rec.cacheExpires ? rec.cacheExpires - nowSec : null;
}

/** The row's cache timer (spec 6.3): only on the person's turn, and only in the last 5 minutes of a 1-hour
    cache or the last minute of a 5-minute one. A turn that ended over 30 minutes ago shows as idle (spec 5.2)
    but is still the person's turn, so idle counts too: otherwise a 1-hour cache could never show its last 5. */
export function rowCacheTimer(rec, nowSec) {
  if (!rec || (rec.state !== 'your_turn' && rec.state !== 'idle')) return null;
  const left = cacheLeft(rec, nowSec);
  if (left === null || left <= 0) return null;
  const lead = (rec.cacheTtl || 300) > 600 ? 300 : 60;
  return left <= lead ? clockFmt(left) : null;
}

/** Context: a share of the window when the window is known, otherwise only the tokens. */
export function ctxInfo(rec) {
  const tokens = rec.ctx || 0, win = rec.ctxWindow || 0;
  if (!tokens) return { short: '', value: '-', note: 'Nothing sent yet', share: 0, hot: false };
  if (rec.ctxKnown && win) {
    const share = Math.min(1, tokens / win), pct = `${Math.round(share * 100)}%`;
    return { short: pct, value: pct, note: `${kTok(tokens)} of ${kTok(win)} tokens`, share, hot: share >= 0.8 };
  }
  return { short: kTok(tokens), value: kTok(tokens), note: 'Window size not known yet', share: 0, hot: false };
}

export function agoText(secs) {
  const m = secs / 60, h = m / 60, d = h / 24;
  if (m < 1) return 'just now';
  if (m < 60) return `${Math.round(m)} min ago`;
  if (h < 24) return `${Math.round(h)} h ago`;
  return `${plural(Math.round(d), 'day')} ago`;
}

/** The detail's cache tile. */
export function cacheInfo(rec, nowSec) {
  const left = cacheLeft(rec, nowSec);
  if (left === null) return { value: '-', note: 'No cache yet', share: 0, cold: false };
  if (left > 0) {
    const busy = rec.state === 'working' || rec.state === 'needs_ok';
    return { value: clockFmt(left), note: busy ? 'Kept warm while Claude works' : 'Reply before it runs out to keep the next message cheap',
      share: Math.min(1, left / (rec.cacheTtl || 300)), cold: false };
  }
  return { value: 'Cold', note: `Expired ${agoText(-left)}. The next message re-sends the conversation at full price.`, share: 0, cold: true };
}

function dateParts(ms, timeZone, opts) {
  const out = {};
  for (const p of new Intl.DateTimeFormat('en-US', { timeZone, ...opts }).formatToParts(new Date(ms))) out[p.type] = p.value;
  return out;
}

/** "4:10 pm", "9 am". */
export function timeText(ms, timeZone) {
  const p = dateParts(ms, timeZone, { hour: 'numeric', minute: '2-digit', hourCycle: 'h12' });
  return `${p.hour}${p.minute === '00' ? '' : `:${p.minute}`} ${String(p.dayPeriod || '').toLowerCase()}`;
}

/** When a limit resets: "4:10 pm" today, "Fri 9 am" on another day. */
export function resetText(iso, nowMs, timeZone) {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return '';
  const day = (ms) => { const p = dateParts(ms, timeZone, { year: 'numeric', month: '2-digit', day: '2-digit' }); return `${p.year}-${p.month}-${p.day}`; };
  const time = timeText(t, timeZone);
  return day(t) === day(nowMs) ? time : `${dateParts(t, timeZone, { weekday: 'short' }).weekday} ${time}`;
}

/** What the session is doing, in one line. */
export function activityText(rec, nowSec, timeZone) {
  if (rec.state === 'needs_ok') return rec.waitReason || 'Waiting for your OK';
  if (rec.state === 'working') return rec.activity && rec.activity.label ? rec.activity.label : 'Thinking';
  if (rec.state === 'your_turn') return 'Waiting for your reply';
  return rec.at ? `Idle since ${timeText(rec.at * 1000, timeZone)}` : 'Idle';
}

const LIMIT_NAMES = { five_hour: '5-hour', seven_day: 'Week' };

/** The top bar's plan-limit meters: 5-hour then weekly; [] hides them (no plugin has reported). */
export function limitMeters(limits, nowMs, timeZone) {
  const out = [];
  for (const kind of ['five_hour', 'seven_day']) {
    const l = (limits || []).find((x) => x.kind === kind);
    if (!l) continue;
    const pct = Math.max(0, Math.min(100, Math.round(l.percent)));
    out.push({ kind, name: LIMIT_NAMES[kind], pct, level: pct >= 90 ? 'hot' : pct >= 70 ? 'mid' : 'ok',
      reset: l.resetsAt ? resetText(l.resetsAt, nowMs, timeZone) : '' });
  }
  return out;
}

/** A row as one sentence for screen readers. */
export function rowLabel(rec, nowSec) {
  const bits = [baseName(rec.project) || 'Session', STATE_LABEL[rec.state] || 'Idle', activityText(rec, nowSec)];
  const ctx = ctxInfo(rec).short;
  if (ctx) bits.push(`context ${ctx}`);
  const timer = rowCacheTimer(rec, nowSec);
  if (timer) bits.push(`cache cools in ${timer}`);
  if (rec.alertCount) bits.push(plural(rec.alertCount, 'note'));
  const subs = (rec.subagents || []).length;
  if (subs) bits.push(plural(subs, 'subagent'));
  if (rec.estimated) bits.push('estimated');
  return bits.join(', ');
}

/** Day, Night or Knight as chosen; Auto (or anything unknown) is Day from 7 am to 7 pm. */
export function effectiveTheme(choice, date = new Date()) {
  if (choice === 'day' || choice === 'night' || choice === 'knight') return choice;
  const h = date.getHours();
  return h >= 7 && h < 19 ? 'day' : 'night';
}
