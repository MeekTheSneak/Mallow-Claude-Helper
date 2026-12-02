/* Where each hamster stands (spec 6.2). Pure: room.js walks them there. Scene units, 1000 x 428.
   Working: on the wheel (2 runners), then running on the floor beside it; Knight: fighting the dragon.
   Needs your OK: holding the sign, centre stage. Your turn: waving at the door. Idle: asleep. */
import { byFirstSeen } from './logic.js';
import { wheelGeom } from './rooms.js';

export const BABIES_SHOWN = 3;
export const WHEEL_RUNNERS = 2;
export const WHEEL_ANGLES = [22, -22];       // degrees from the bottom of the wheel
export const WHEEL_SIZE = 0.7;
export const SPOTS = {
  home: {
    lo: 330, hi: 950, gap: 122, floor: 376, back: 352,
    run: [400, 476, 552, 628], sign: [560, 644, 476, 728, 392, 812],
    wave: [796, 712, 628, 544, 460, 376], sleep: [430, 514, 598, 682, 766, 850],
  },
  knight: {
    lo: 80, hi: 600, gap: 104, floor: 372, back: 348,
    fight: [548, 470, 392, 314, 236, 158], sign: [400, 320, 480, 240, 560, 160],
    wave: [176, 264, 352, 440, 528, 600], sleep: [220, 300, 140, 380, 460, 540],
  },
};

/** Positions as close as possible to the wanted ones, at least `gap` apart (less when they can't fit), inside
    [lo, hi]. Answers in the order given. */
export function spread(wants, gap, lo, hi) {
  const n = wants.length;
  if (!n) return [];
  const idx = wants.map((_, i) => i).sort((a, b) => wants[a] - wants[b] || a - b);
  const g = n > 1 ? Math.min(gap, (hi - lo) / (n - 1)) : gap;
  const xs = idx.map((i) => Math.min(hi, Math.max(lo, wants[i])));
  for (let k = 1; k < n; k++) xs[k] = Math.max(xs[k], xs[k - 1] + g);
  if (xs[n - 1] > hi) {
    xs[n - 1] = hi;
    for (let k = n - 2; k >= 0; k--) xs[k] = Math.min(xs[k], xs[k + 1] - g);
  }
  const out = new Array(n);
  idx.forEach((i, k) => { out[i] = Math.round(Math.max(lo, xs[k]) * 10) / 10; });
  return out;
}

/** Where each hamster goes. hamsters: [{id, state, firstSeen}] (at most 6), any order.
    Returns Map id -> {pose, inWheel, slot, x, y, rot, size, flip}. */
export function roomLayout(hamsters, theme) {
  const knight = theme === 'knight';
  const S = knight ? SPOTS.knight : SPOTS.home;
  const scale = hamsters.length <= 3 ? 1 : hamsters.length === 4 ? 0.92 : 0.84;
  const out = new Map(), floor = [], taken = {};
  let runners = 0;
  for (const h of [...hamsters].sort(byFirstSeen)) {
    let pose = 'sleep';
    if (h.state === 'needs_ok') pose = 'sign';
    else if (h.state === 'your_turn') pose = 'wave';
    else if (h.state === 'working') pose = knight ? 'fight' : 'run';
    if (pose === 'run' && runners < WHEEL_RUNNERS) {
      const slot = runners++, g = wheelGeom(), deg = WHEEL_ANGLES[slot], a = (deg * Math.PI) / 180;
      out.set(h.id, { pose: 'wheel', inWheel: true, slot, x: g.cx + Math.sin(a) * g.rin, y: g.cy + Math.cos(a) * g.rin,
        rot: -deg, size: WHEEL_SIZE, flip: -1 });
      continue;
    }
    const list = S[pose], i = taken[pose] || 0;
    taken[pose] = i + 1;
    floor.push({ id: h.id, pose, want: list[Math.min(i, list.length - 1)] });
  }
  const xs = spread(floor.map((f) => f.want), S.gap * scale, S.lo, S.hi);
  floor.map((f, i) => i).sort((a, b) => xs[a] - xs[b]).forEach((i, rank) => {
    const f = floor[i], back = rank % 2 === 1;
    out.set(f.id, { pose: f.pose, inWheel: false, slot: rank, x: xs[i], y: back ? S.back : S.floor, rot: 0,
      size: scale * (back ? 0.94 : 1), flip: f.pose === 'run' ? -1 : 1 });
  });
  return out;
}

/** Where a hamster's babies stand: beside it, toward the middle of the room, or in front of the wheel stand
    while it runs in the wheel. where: {inWheel, slot, size, y}; x: the hamster's current x. */
export function babySpots(where, count, x, theme) {
  const n = Math.min(BABIES_SHOWN, count);
  const S = theme === 'knight' ? SPOTS.knight : SPOTS.home;
  const out = [];
  if (where.inWheel) {
    const start = where.slot === 0 ? 74 : 214;
    for (let i = 0; i < n; i++) out.push({ x: start + i * 42, y: S.floor + 10 });
    return out;
  }
  const dir = x > (S.lo + S.hi) / 2 ? -1 : 1;
  for (let i = 0; i < n; i++) out.push({ x: x + dir * (54 + i * 36) * (where.size || 1), y: where.y + 10 });
  return out;
}

/** Which hamsters show a name tag: all of them in a room 640 px wide or more; in a narrower one only the
    selected session, those that need an OK, and the hovered hamster. */
export function visibleTags(hamsters, selectedId, roomPx, hoveredId = null) {
  if (roomPx >= 640) return new Set(hamsters.map((h) => h.id));
  return new Set(hamsters.filter((h) => h.id === selectedId || h.id === hoveredId || h.state === 'needs_ok').map((h) => h.id));
}
