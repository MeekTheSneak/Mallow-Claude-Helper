import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  pickRoom, rowsView, assignFurs, defaultSelection, summaryText, summaryTone, clockFmt, cacheLeft, rowCacheTimer,
  ctxInfo, cacheInfo, activityText, timeText, resetText, limitMeters, rowLabel, effectiveTheme, esc, baseName, kTok,
  plural, cap,
} from '../../mallow/web/js/logic.js';

const rec = (id, state, firstSeen, extra = {}) => ({ id, state, firstSeen, project: `C:\\work\\${id}`, title: `Title ${id}`, ...extra });

test('the room takes needs-your-OK first, then your turn, working, idle; ties by first seen; at most 6', () => {
  const rs = [rec('a', 'idle', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 9), rec('d', 'your_turn', 4),
    rec('e', 'working', 1), rec('f', 'idle', 0), rec('g', 'your_turn', 3), rec('h', 'needs_ok', 5)];
  assert.deepEqual(pickRoom(rs), ['h', 'c', 'g', 'd', 'e', 'b']);
  assert.deepEqual(pickRoom(rs.slice(0, 2)), ['b', 'a']);
});

test('rows are the room set in first-seen order; the rest wait behind Show N more', () => {
  const rs = [rec('a', 'idle', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 9)];
  const v = rowsView(rs, ['c', 'b']);
  assert.deepEqual(v.shown.map((r) => r.id), ['b', 'c']);
  assert.deepEqual(v.rest.map((r) => r.id), ['a']);
});

test('a newcomer takes the first free fur, oldest first', () => {
  let furs = assignFurs(new Map(), [rec('b', 'working', 2), rec('a', 'idle', 1)]);
  assert.deepEqual([...furs].sort(), [['a', 0], ['b', 1]]);
  furs = assignFurs(furs, [rec('b', 'working', 2), rec('c', 'working', 3)]);   // a left: its fur is free again
  assert.deepEqual([...furs].sort(), [['b', 1], ['c', 0]]);
  furs = assignFurs(furs, [rec('b', 'working', 2), rec('c', 'working', 3), rec('d', 'idle', 4)]);
  assert.equal(furs.get('d'), 2);
});

test('a fur never changes while its session stays in the room', () => {
  const steps = [['a'], ['a', 'b'], ['b'], ['b', 'c', 'd'], ['a', 'b', 'c', 'd', 'e', 'f'], ['b', 'f']];
  let furs = new Map();
  let prev = new Set();
  for (const ids of steps) {
    const before = new Map(furs);
    furs = assignFurs(furs, ids.map((id) => rec(id, 'working', id.charCodeAt(0))));
    for (const id of ids) if (prev.has(id)) assert.equal(furs.get(id), before.get(id), id);
    assert.equal(new Set(furs.values()).size, ids.length);
    for (const f of furs.values()) assert.ok(f >= 0 && f < 6);
    prev = new Set(ids);
  }
});

test('the selection stays while its session lives, else goes to the one that needs the person most', () => {
  const rs = [rec('a', 'working', 1), rec('b', 'your_turn', 2)];
  assert.equal(defaultSelection(rs, 'a'), 'a');
  assert.equal(defaultSelection(rs, 'gone'), 'b');
  assert.equal(defaultSelection(rs, null), 'b');
  assert.equal(defaultSelection([], 'a'), null);
});

test('with no pick the selection follows need; a pick holds until its session ends', () => {
  const before = [rec('a', 'working', 1), rec('b', 'working', 2)];
  const after = [rec('a', 'working', 1), rec('b', 'needs_ok', 2)];
  assert.equal(defaultSelection(before, null), 'a');
  assert.equal(defaultSelection(after, null), 'b');      // an auto-selected 'a' is not held
  assert.equal(defaultSelection(after, 'a'), 'a');       // a picked 'a' is
  assert.equal(defaultSelection([after[1]], 'a'), 'b');  // until it ends
});

test('the summary line names the states in order of urgency', () => {
  assert.equal(summaryText([]), 'No sessions right now');
  assert.equal(summaryText([rec('a', 'working', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 3)]), '1 needs your OK, 2 working');
  assert.equal(summaryText([rec('a', 'needs_ok', 1), rec('b', 'needs_ok', 2), rec('c', 'your_turn', 3), rec('d', 'idle', 4)]),
    '2 need your OK, 1 ready for you, 1 idle');
  assert.equal(summaryTone([rec('a', 'working', 1), rec('c', 'your_turn', 3)]), 'your_turn');
  assert.equal(summaryTone([]), 'idle');
});

test('clock times', () => {
  assert.equal(clockFmt(59), '0:59');
  assert.equal(clockFmt(252.9), '4:12');
  assert.equal(clockFmt(3725), '1:02:05');
  assert.equal(clockFmt(-5), '0:00');
});

test("the row shows the cache timer only on the person's turn, near the end of the cache", () => {
  const now = 1000;
  const r = (state, left, ttl) => rec('a', state, 1, { cacheExpires: now + left, cacheTtl: ttl });
  assert.equal(rowCacheTimer(r('your_turn', 240, 3600), now), '4:00');
  assert.equal(rowCacheTimer(r('your_turn', 360, 3600), now), null);
  assert.equal(rowCacheTimer(r('working', 240, 3600), now), null);
  assert.equal(rowCacheTimer(r('needs_ok', 240, 3600), now), null);
  assert.equal(rowCacheTimer(r('idle', 240, 3600), now), '4:00');   // a turn over 30 minutes old shows as idle
  assert.equal(rowCacheTimer(r('your_turn', 50, 300), now), '0:50');
  assert.equal(rowCacheTimer(r('your_turn', 90, 300), now), null);
  assert.equal(rowCacheTimer(r('your_turn', -5, 300), now), null);
  assert.equal(rowCacheTimer(rec('a', 'your_turn', 1), now), null);
  assert.equal(cacheLeft(rec('a', 'idle', 1), now), null);
});

test('context: a share of a known window, tokens only when the window is a guess', () => {
  const known = ctxInfo(rec('a', 'working', 1, { ctx: 340000, ctxWindow: 1000000, ctxKnown: true }));
  assert.equal(known.short, '34%');
  assert.equal(known.note, '340k of 1M tokens');
  assert.equal(known.hot, false);
  assert.equal(ctxInfo(rec('a', 'working', 1, { ctx: 170000, ctxWindow: 200000, ctxKnown: true })).hot, true);
  const guess = ctxInfo(rec('a', 'working', 1, { ctx: 120000, ctxWindow: 200000, ctxKnown: false }));
  assert.equal(guess.short, '120k');
  assert.equal(guess.share, 0);
  assert.equal(guess.note, 'Window size not known yet');
  assert.equal(ctxInfo(rec('a', 'working', 1, { ctx: 0 })).short, '');
});

test('the cache meter', () => {
  const now = 10000;
  const warm = cacheInfo(rec('a', 'your_turn', 1, { cacheExpires: now + 3130, cacheTtl: 3600 }), now);
  assert.equal(warm.value, '52:10');
  assert.equal(warm.cold, false);
  assert.ok(Math.abs(warm.share - 3130 / 3600) < 1e-9);
  assert.match(cacheInfo(rec('a', 'working', 1, { cacheExpires: now + 10, cacheTtl: 300 }), now).note, /warm while Claude works/);
  const cold = cacheInfo(rec('a', 'idle', 1, { cacheExpires: now - 720, cacheTtl: 300 }), now);
  assert.equal(cold.value, 'Cold');
  assert.match(cold.note, /^Expired 12 min ago\./);
  assert.equal(cacheInfo(rec('a', 'idle', 1), now).value, '-');
});

test('the activity line for each state', () => {
  assert.equal(activityText(rec('a', 'needs_ok', 1, { waitReason: 'Bash wants approval' }), 0), 'Bash wants approval');
  assert.equal(activityText(rec('a', 'needs_ok', 1), 0), 'Waiting for your OK');
  assert.equal(activityText(rec('a', 'working', 1, { activity: { kind: 'bash', label: 'run npm test' } }), 0), 'run npm test');
  assert.equal(activityText(rec('a', 'working', 1), 0), 'Thinking');
  assert.equal(activityText(rec('a', 'your_turn', 1), 0), 'Waiting for your reply');
  assert.equal(activityText(rec('a', 'idle', 1, { at: Date.UTC(2026, 11, 1, 15, 40) / 1000 }), 0, 'UTC'), 'Idle since 3:40 pm');
  assert.equal(cap('run npm test'), 'Run npm test');
});

test('times and limit resets read like a person wrote them', () => {
  assert.equal(timeText(Date.UTC(2026, 11, 1, 16, 10), 'UTC'), '4:10 pm');
  assert.equal(timeText(Date.UTC(2026, 11, 1, 9, 0), 'UTC'), '9 am');
  assert.equal(timeText(Date.UTC(2026, 11, 1, 0, 5), 'UTC'), '12:05 am');
  const now = Date.UTC(2026, 11, 1, 12, 0);   // a Tuesday
  assert.equal(resetText('2026-12-01T16:10:00Z', now, 'UTC'), '4:10 pm');
  assert.equal(resetText('2026-12-04T09:00:00Z', now, 'UTC'), 'Fri 9 am');
  assert.equal(resetText('not a date', now, 'UTC'), '');
});

test('plan-limit meters: 5-hour and weekly only, with a level and a reset time', () => {
  const now = Date.UTC(2026, 11, 1, 12, 0);
  const ms = limitMeters([
    { kind: 'seven_day', percent: 71.4, resetsAt: '2026-12-04T09:00:00Z' },
    { kind: 'five_hour', percent: 92.6, resetsAt: '2026-12-01T16:10:00Z' },
    { kind: 'seven_day_opus', percent: 5, resetsAt: null }], now, 'UTC');
  assert.deepEqual(ms, [
    { kind: 'five_hour', name: '5-hour', pct: 93, level: 'hot', reset: '4:10 pm' },
    { kind: 'seven_day', name: 'Week', pct: 71, level: 'mid', reset: 'Fri 9 am' }]);
  assert.deepEqual(limitMeters([], now), []);
  assert.equal(limitMeters([{ kind: 'five_hour', percent: 23 }], now)[0].level, 'ok');
});

test('a row reads as one sentence to a screen reader', () => {
  const r = rec('clip-hunter', 'needs_ok', 1, { waitReason: 'Bash wants approval', ctx: 340000, ctxWindow: 1000000,
    ctxKnown: true, alertCount: 2, subagents: [{}], estimated: false });
  assert.equal(rowLabel(r, 0), 'clip-hunter, Needs your OK, Bash wants approval, context 34%, 2 notes, 1 subagent');
});

test('Auto is Day from 7 am to 7 pm', () => {
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 6, 59)), 'night');
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 7, 0)), 'day');
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 19, 0)), 'night');
  assert.equal(effectiveTheme('knight', new Date(2026, 11, 1, 3, 0)), 'knight');
  assert.equal(effectiveTheme('nonsense', new Date(2026, 11, 1, 12, 0)), 'day');
});

test('small text helpers', () => {
  assert.equal(esc('<a href="x">&\'</a>'), '&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;');
  assert.equal(baseName('C:\\work\\clip-hunter\\'), 'clip-hunter');
  assert.equal(baseName('/home/me/app'), 'app');
  assert.equal(baseName(''), '');
  assert.equal(kTok(999), '999');
  assert.equal(kTok(120000), '120k');
  assert.equal(kTok(1000000), '1M');
  assert.equal(kTok(1500000), '1.5M');
  assert.equal(plural(1, 'note'), '1 note');
  assert.equal(plural(3, 'note'), '3 notes');
});
