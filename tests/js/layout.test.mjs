import { test } from 'node:test';
import assert from 'node:assert/strict';
import { roomLayout, spread, babySpots, visibleTags, SPOTS, BABIES_SHOWN } from '../../mallow/web/js/layout.js';

const h = (id, state, firstSeen) => ({ id, state, firstSeen });

test('the wheel holds two runners; more working hamsters run on the floor beside it', () => {
  const p = roomLayout([h('a', 'working', 1), h('b', 'working', 2), h('c', 'working', 3), h('d', 'working', 4)], 'day');
  assert.deepEqual(['a', 'b', 'c', 'd'].map((id) => p.get(id).pose), ['wheel', 'wheel', 'run', 'run']);
  assert.deepEqual([p.get('a').slot, p.get('b').slot], [0, 1]);
  assert.ok(p.get('a').inWheel && !p.get('c').inWheel);
  assert.ok(p.get('c').x < 700 && p.get('d').x < 700, 'beside the wheel');
});

test('poses follow the state', () => {
  const p = roomLayout([h('a', 'needs_ok', 1), h('b', 'your_turn', 2), h('c', 'idle', 3)], 'night');
  assert.deepEqual(['a', 'b', 'c'].map((id) => p.get(id).pose), ['sign', 'wave', 'sleep']);
  assert.ok(p.get('b').x > p.get('a').x, 'your turn waits by the door, on the right');
});

test('in Knight everyone working fights the dragon and nobody is in a wheel', () => {
  const p = roomLayout([h('a', 'working', 1), h('b', 'working', 2), h('c', 'working', 3)], 'knight');
  for (const id of ['a', 'b', 'c']) { assert.equal(p.get(id).pose, 'fight'); assert.equal(p.get(id).inWheel, false); }
});

test('six hamsters never stand on each other and stay inside the room', () => {
  const states = ['needs_ok', 'your_turn', 'working', 'idle'];
  for (const theme of ['day', 'knight']) {
    const S = theme === 'knight' ? SPOTS.knight : SPOTS.home;
    for (let mask = 0; mask < 4 ** 6; mask += 37) {
      const hs = Array.from({ length: 6 }, (_, i) => h(`s${i}`, states[Math.floor(mask / 4 ** i) % 4], i));
      const p = roomLayout(hs, theme);
      const floor = [...p.values()].filter((q) => !q.inWheel).map((q) => q.x).sort((x, y) => x - y);
      for (let i = 1; i < floor.length; i++) assert.ok(floor[i] - floor[i - 1] >= S.gap * 0.84 - 0.5, `${theme} ${mask}`);
      for (const x of floor) assert.ok(x >= S.lo && x <= S.hi, `${theme} ${mask} x=${x}`);
      assert.ok([...p.values()].filter((q) => q.inWheel).length <= 2);
    }
  }
});

test('the layout depends on the sessions, not the order they arrive in', () => {
  const hs = [h('a', 'working', 3), h('b', 'needs_ok', 1), h('c', 'working', 2), h('d', 'idle', 5)];
  assert.deepEqual([...roomLayout(hs, 'day')].sort(), [...roomLayout([...hs].reverse(), 'day')].sort());
});

test('hamsters get smaller as the room fills', () => {
  const sizes = (n) => [...roomLayout(Array.from({ length: n }, (_, i) => h(`s${i}`, 'idle', i)), 'day').values()]
    .map((q) => q.size / (q.y === SPOTS.home.back ? 0.94 : 1));
  assert.ok(sizes(3).every((s) => s === 1));
  assert.ok(sizes(6).every((s) => Math.abs(s - 0.84) < 1e-9));
});

test('spread keeps the order, the gap and the bounds', () => {
  assert.deepEqual(spread([500, 500, 500], 80, 0, 1000), [500, 580, 660]);
  assert.deepEqual(spread([990, 995], 80, 0, 1000), [920, 1000]);
  assert.deepEqual(spread([10, 20, 30, 40], 100, 0, 150), [0, 50, 100, 150]);   // too tight: the gap shrinks to fit
  assert.deepEqual(spread([300, 100], 80, 0, 1000), [300, 100]);                 // answers in the order given
  assert.deepEqual(spread([], 80, 0, 100), []);
});

test('babies: at most 3; beside their hamster toward the middle, or in front of the wheel by slot', () => {
  const floorPlace = { inWheel: false, slot: 0, size: 1, y: 376 };
  const near = babySpots(floorPlace, 5, 430, 'day');
  assert.equal(near.length, BABIES_SHOWN);
  assert.ok(near.every((s) => s.x > 430));
  assert.ok(babySpots(floorPlace, 2, 800, 'day').every((s) => s.x < 800));
  const w0 = babySpots({ inWheel: true, slot: 0, size: 0.7, y: 0 }, 3, 0, 'day');
  const w1 = babySpots({ inWheel: true, slot: 1, size: 0.7, y: 0 }, 3, 0, 'day');
  assert.ok(Math.max(...w0.map((s) => s.x)) < Math.min(...w1.map((s) => s.x)));
});

test('name tags: everyone in a wide room; selected, needs-your-OK and hovered in a narrow one', () => {
  const hs = [h('a', 'working', 1), h('b', 'needs_ok', 2), h('c', 'idle', 3)];
  assert.deepEqual([...visibleTags(hs, 'c', 900)].sort(), ['a', 'b', 'c']);
  assert.deepEqual([...visibleTags(hs, 'c', 400)].sort(), ['b', 'c']);
  assert.deepEqual([...visibleTags(hs, 'c', 400, 'a')].sort(), ['a', 'b', 'c']);
});
