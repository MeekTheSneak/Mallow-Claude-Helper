import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  fmtUsd, pct, fmtDur, fmtDay, fmtDate, base, kTok, queryString, costNote, progressText, firstRunNote, leadText,
  findingView, kindIcon, sessionRowView, limitsLead,
} from '../../mallow/web/js/historyLogic.js';

test('fmtUsd', () => {
  for (const [n, want, atLeast] of [[null, '-'], [undefined, '-'], [0, '$0.00'], [0.004, '<$0.01'], [0.42, '$0.42'],
    [12.345, '$12.35'], [999.994, '$999.99'], [1234.5, '$1,235'], [12.3, '$12.30+', true], [0.004, '<$0.01+', true]]) {
    assert.equal(fmtUsd(n, atLeast), want, String(n));
  }
  assert.equal(fmtUsd(null, true), '-');
  assert.equal(fmtUsd(999.999), '$1,000');
});

test('costNote names the check date and never says you paid', () => {
  const none = costNote({ unpricedSessions: 0, unpricedModels: [] }, { checked: '2026-12-01' });
  assert.match(none, /checked 2026-12-01/);
  assert.match(none, /^API-equivalent cost is what these tokens would cost at Anthropic's standard API prices/);
  assert.doesNotMatch(none, /you paid/i);
  assert.doesNotMatch(none, /left out/);
  const one = costNote({ unpricedSessions: 1, unpricedModels: ['claude-3-5-haiku-20241022'] }, { checked: '2026-12-01' });
  assert.match(one, /1 session uses a model Mallow has no price for \(claude-3-5-haiku-20241022\), so its dollars are left out\./);
  const three = costNote({ unpricedSessions: 3, unpricedModels: ['a', 'b'] }, { checked: '2026-12-01' });
  assert.match(three, /3 sessions use a model Mallow has no price for \(a, b\), so their dollars are left out\./);
  const many = costNote({ unpricedSessions: 5, unpricedModels: ['a', 'b', 'c', 'd', 'e'] }, { checked: '2026-12-01' });
  assert.match(many, /\(a, b, c and 2 more\)/);
  assert.doesNotMatch(many, /you paid/i);
});

test('queryString leaves out the defaults and encodes the rest', () => {
  assert.equal(queryString({ range: '30', project: 'all', q: '', sort: 'new', offset: 0, limit: 25 }), '');
  assert.equal(queryString({}), '');
  assert.equal(queryString({ range: '7', sort: 'cost', offset: 25 }), 'range=7&sort=cost&offset=25');
  assert.equal(queryString({ project: 'C:\\x y', q: 'a&b' }), 'project=C%3A%5Cx%20y&q=a%26b');
  assert.equal(queryString({ limit: 50 }), 'limit=50');
});

test('progress, first-run note, lead and limits lead', () => {
  const building = (done, total, empty = false) => ({ building: true, progress: { done, total }, empty });
  assert.equal(progressText(building(12, 40)), 'Reading 12 of 40 files');
  assert.equal(progressText(building(1, 1)), 'Reading 1 of 1 file');
  assert.equal(progressText(building(0, 0)), 'Reading your session history');
  assert.equal(progressText({ building: false, progress: { done: 3, total: 3 } }), '');
  const note = 'The first read of a long history takes a while. It is saved, so later starts are quick.';
  assert.equal(firstRunNote(building(12, 40, true)), note);
  assert.equal(firstRunNote(building(40, 40, true)), '');
  assert.equal(firstRunNote(building(12, 40, false)), '');
  assert.equal(firstRunNote({ building: false, progress: { done: 0, total: 40 }, empty: true }), '');

  assert.equal(leadText({ empty: true, root: 'C:\\Users\\me\\.claude\\projects' }),
    'No Claude Code sessions yet. Mallow reads them from C:\\Users\\me\\.claude\\projects as you use Claude Code.');
  assert.equal(leadText({ empty: false, range: '30', totals: { sessions: 0 } }), 'No sessions in the last 30 days match your search.');
  assert.equal(leadText({ empty: false, range: 'all', totals: { sessions: 0 } }), 'No sessions match your search.');
  assert.equal(leadText({ empty: false, range: '30', totals: { sessions: 12 } }), '12 sessions from the last 30 days');
  assert.equal(leadText({ empty: false, range: '30', totals: { sessions: 1 } }), '1 session from the last 30 days');
  assert.equal(leadText({ empty: false, range: 'all', totals: { sessions: 4 } }), '4 sessions from all time');
  assert.equal(leadText({ empty: false, range: '7', totals: { sessions: 4 } }), '4 sessions from the last 7 days');

  assert.equal(limitsLead({ samples: 0 }), 'Plan-limit history starts when the Mallow plugin is installed.');
  assert.equal(limitsLead({ samples: 40 }), 'Highest 5-hour and weekly use per day.');
});

test('findingView merges the other sessions and shows - without a figure', () => {
  const f = { kind: 'Heavy start', title: 'Fix the nav', usd: 0.27003, detail: 'd', fix: 'x', sessions: 4 };
  assert.deepEqual(findingView(f), { title: 'Heavy start', amount: '$0.27', detail: 'd', fix: 'x',
    in: 'in "Fix the nav"', more: 'and 3 more sessions' });
  assert.equal(findingView({ ...f, usd: null }).amount, '-');
  assert.equal(findingView({ ...f, sessions: 1 }).more, '');
  assert.equal(findingView({ ...f, sessions: 2 }).more, 'and 1 more session');
  assert.equal(kindIcon('Cold cache'), 'other');
  assert.equal(kindIcon('Big tool result'), 'read');
  assert.equal(kindIcon('Re-read file'), 'read');
  assert.equal(kindIcon('Heavy start'), 'plan');
  assert.equal(kindIcon('Long session'), 'think');
  assert.equal(kindIcon('Subagent heavy'), 'agent');
  assert.equal(kindIcon('Something new'), 'other');
});

test('sessionRowView', () => {
  const item = { title: 'T', start: '2026-11-20T10:00:00Z', minutes: 125, usd: 1.5, unpriced: true, hit: 0.62, flags: 2 };
  assert.deepEqual(sessionRowView(item, 'UTC'), { title: 'T', when: 'Nov 20', dur: '2h 5m', usd: '$1.50+', hit: '62%',
    hitBad: true, flags: '2 flags' });
  const ok = sessionRowView({ ...item, unpriced: false, usd: null, hit: 0.7, flags: 0, minutes: 45 }, 'UTC');
  assert.equal(ok.usd, '-');
  assert.equal(ok.hitBad, false);
  assert.equal(ok.flags, '');
  assert.equal(ok.dur, '45m');
  assert.equal(sessionRowView({ ...item, flags: 1 }, 'UTC').flags, '1 flag');
});

test('base, fmtDur, kTok, pct and dates', () => {
  assert.equal(base('C:\\a\\b'), 'b');
  assert.equal(base('/a/b/'), 'b');
  assert.equal(base(''), '');
  assert.equal(fmtDur(0), '0m');
  assert.equal(fmtDur(45), '45m');
  assert.equal(fmtDur(120), '2h');
  assert.equal(fmtDur(125), '2h 5m');
  assert.equal(kTok(950), '950');
  assert.equal(kTok(45000), '45k');
  assert.equal(kTok(1_500_000), '1.5M');
  assert.equal(pct(0.874), '87%');
  assert.equal(pct(1), '100%');
  assert.equal(fmtDay('2026-11-20T10:00:00Z', 'UTC'), 'Nov 20');
  assert.equal(fmtDate('2026-11-20T10:00:00Z', 'UTC'), 'Nov 20, 2026');
  assert.equal(fmtDay('2026-11-20T23:30:00Z', 'Pacific/Auckland'), 'Nov 21');
  assert.equal(fmtDay('nonsense', 'UTC'), '');
  assert.equal(fmtDay(null, 'UTC'), '');
});
