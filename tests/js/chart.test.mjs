import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chartModel } from '../../mallow/web/js/chart.js';

const margin = { top: 10, right: 12, bottom: 24, left: 36 };

/** n days ending on `last` (UTC date string), values from a function. */
function makeDays(n, startIso, value = () => null) {
  const t0 = Date.parse(`${startIso}T00:00:00Z`);
  return Array.from({ length: n }, (_, i) => {
    const v = value(i);
    return { day: new Date(t0 + i * 86400000).toISOString().slice(0, 10), fiveHour: v, sevenDay: v === null ? null : v / 2 };
  });
}

test('days without a sample stay null: nothing is interpolated', () => {
  const days = makeDays(30, '2026-11-01', (i) => (i === 3 ? 20 : i === 10 ? 80 : i === 11 ? 40 : null));
  const m = chartModel({ days, width: 640, height: 220, margin });
  assert.equal(m.series.fiveHour.length, 30);
  assert.equal(m.series.fiveHour.filter(Boolean).length, 3);
  assert.equal(m.series.fiveHour.filter((p) => p === null).length, 27);
  assert.equal(m.series.sevenDay.filter(Boolean).length, 3);
  assert.deepEqual(m.series.fiveHour[3], { i: 3, v: 20, x: m.xAt(3), y: m.yAt(20) });
});

test('values clamp to 0..100 and y grows downward', () => {
  const days = makeDays(7, '2026-11-02', (i) => (i === 0 ? 130 : i === 1 ? -5 : 50));
  const m = chartModel({ days, width: 640, height: 220, margin });
  assert.equal(m.series.fiveHour[0].v, 100);
  assert.equal(m.series.fiveHour[1].v, 0);
  assert.ok(m.yAt(0) > m.yAt(100));
  assert.equal(m.yAt(100), margin.top);
  assert.equal(m.yAt(0), margin.top + m.plotH);
  assert.equal(m.series.fiveHour[0].y, margin.top);
  assert.deepEqual(m.yTicks, [0, 25, 50, 75, 100]);
});

test('90 days fit inside the plot, each in the centre of its slot', () => {
  for (const width of [320, 640, 1100]) {
    const m = chartModel({ days: makeDays(90, '2026-09-01', () => 10), width, height: 220, margin });
    assert.equal(m.plotW, width - margin.left - margin.right);
    assert.ok(m.step * 90 <= m.plotW, `step ${m.step} width ${width}`);
    assert.ok(m.xAt(0) > margin.left);
    assert.ok(m.xAt(89) < margin.left + m.plotW);
    assert.ok(Math.abs(m.xAt(1) - m.xAt(0) - m.step) < 1e-9);
  }
});

test('x ticks fall on Mondays, labelled like Nov 3', () => {
  // 2026-11-01 is a Sunday: the first Monday is index 1
  const days = makeDays(30, '2026-11-01', () => 10);
  const m = chartModel({ days, width: 700, height: 220, margin });
  assert.equal(m.xTicks[0].i, 1);
  assert.equal(m.xTicks[0].label, 'Nov 2');
  assert.deepEqual(m.xTicks.map((t) => t.i), [1, 8, 15, 22, 29]);
  assert.ok(m.xTicks.every((t) => new Date(`${days[t.i].day}T00:00:00Z`).getUTCDay() === 1));
  assert.equal(m.xTicks[1].label, 'Nov 9');
  const later = chartModel({ days: makeDays(30, '2026-11-02', () => 10), width: 700, height: 220, margin });
  assert.equal(later.xTicks[0].i, 0);
  assert.equal(later.xTicks[0].label, 'Nov 2');
});

test('labels never crowd each other, on any width or range', () => {
  for (const n of [7, 10, 13, 14, 30, 90]) {
    for (const width of [320, 420, 640, 1100]) {
      const m = chartModel({ days: makeDays(n, '2026-09-01', () => 10), width, height: 220, margin });
      assert.ok(m.xTicks.length >= 1, `${n} days at ${width}`);
      for (let k = 1; k < m.xTicks.length; k++) {
        const gap = m.xAt(m.xTicks[k].i) - m.xAt(m.xTicks[k - 1].i);
        assert.ok(gap >= 40, `${n} days at ${width}px: labels ${gap.toFixed(1)}px apart`);
      }
    }
  }
});

test('a short range ticks every day when there is room, else every 2nd or 7th', () => {
  const wide = chartModel({ days: makeDays(7, '2026-11-02', () => 1), width: 700, height: 220, margin });
  assert.deepEqual(wide.xTicks.map((t) => t.i), [0, 1, 2, 3, 4, 5, 6]);
  const narrow = chartModel({ days: makeDays(7, '2026-11-02', () => 1), width: 320, height: 220, margin });
  assert.deepEqual(narrow.xTicks.map((t) => t.i), [0, 2, 4, 6]);
});

test('no days gives an empty but valid model', () => {
  const m = chartModel({ days: [], width: 400, height: 200, margin });
  assert.deepEqual(m.series, { fiveHour: [], sevenDay: [] });
  assert.deepEqual(m.xTicks, []);
  assert.ok(m.plotW > 0 && m.plotH > 0);
});
