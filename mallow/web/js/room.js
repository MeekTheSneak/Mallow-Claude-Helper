/* The room (spec 6.2): every live session is a hamster. What it does is what its session is doing: on the wheel =
   working (2 runners; more run on the floor beside it), holding the sign = needs your OK, waving at the door =
   your turn, asleep = idle, walking out of the door = ended. In Knight, working means fighting the dragon.
   layout.js says where each one stands and furs.js what it wears. With prefers-reduced-motion nobody walks or
   runs: hamsters appear in their places and poses still change. */
import { SPR, WORLD, INK, kFor, characterMarkup, propMarkup, mallowPose, babyPose, hasOwnHelmet, HAT_SPRITE,
  GEAR_SPRITE } from './art.js';
import { layoutFor, roomMarkup, wheelMarkup } from './rooms.js';
import { roomLayout, babySpots, visibleTags, BABIES_SHOWN } from './layout.js';
import { filterId } from './furs.js';
import { esc, baseName } from './logic.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const FRAME_TIMES = { run: [95, 95, 95, 95], walk: [150, 150, 150, 150], fight: [520, 150, 130, 300] };
const DRAGON_TIMES = [700, 420, 260, 520];         // ready, breathe in, small flame, big flame
const WALK = 150, BABY_WALK = 190;                 // scene units per second
const FADE_MS = 300;
const SEED_LINES = ['Crunchy, thanks!', 'Mm, sunflower.', 'Saving half for later.', 'Best seed yet.'];

/* Each pose is built once and kept; switching poses only shows one and hides the last
   (rebuilding the picture every frame made characters blink out while it reloaded). */
class PoseStack {
  constructor(el) { this.el = el; this.map = new Map(); this.cur = null; this.curKey = null; }
  show(key, build) {
    if (key === this.curKey) return;
    let g = this.map.get(key);
    if (!g) {
      g = document.createElementNS(SVGNS, 'g');
      g.innerHTML = build();
      this.el.appendChild(g);
      this.map.set(key, g);
    }
    if (this.cur) this.cur.setAttribute('display', 'none');
    g.removeAttribute('display');
    this.cur = g;
    this.curKey = key;
  }
}

class Actor {
  constructor(layer, kind, id, behind = false) {
    this.kind = kind;
    this.look = { face: 'normal', item: null, hat: null, gear: null, fur: 'ginger' };
    this.filter = null;
    this.size = 1; this.x = 0; this.y = 0; this.rot = 0; this.flip = -1; this.shadow = true;
    this.cls = 'idle'; this.frame = 0; this.frameAt = 0;
    this.blinkUntil = 0; this.nextBlink = performance.now() + rand(2500, 5000);
    this.hop = null;
    this.el = document.createElementNS(SVGNS, 'g');
    this.el.dataset.id = id;
    this.el.setAttribute('class', `actor ${kind} idle`);
    this.poses = new PoseStack(this.el);
    if (behind && layer.firstChild) layer.insertBefore(this.el, layer.firstChild); else layer.appendChild(this.el);
  }

  setCls(c) {
    if (c === this.cls) return;
    this.el.classList.remove(this.cls);
    this.el.classList.add(c);
    this.cls = c;
    this.frame = 0;
  }

  pose(now, knight) {
    if (this.kind === 'mallow') return mallowPose(this.look, this.cls, this.frame, now < this.blinkUntil, knight);
    return babyPose(this.look, this.cls, this.frame);
  }

  wear(pose) {
    if (hasOwnHelmet(pose)) return [];
    if (this.kind === 'mallow') return pose !== 'm-sleep' && this.look.hat && HAT_SPRITE[this.look.hat] ? [HAT_SPRITE[this.look.hat]] : [];
    return this.look.gear && GEAR_SPRITE[this.look.gear] ? [GEAR_SPRITE[this.look.gear]] : [];
  }

  tick(now, env) {
    const times = FRAME_TIMES[this.cls];
    if (times && !env.reduced && now - this.frameAt > times[this.frame % times.length]) { this.frame = (this.frame + 1) % 4; this.frameAt = now; }
    if (this.cls === 'idle' && !env.reduced && now > this.nextBlink) { this.blinkUntil = now + 150; this.nextBlink = now + rand(2800, 5600); }
    const pose = this.pose(now, env.knight), wear = this.wear(pose);
    const key = [pose, this.flip, this.size.toFixed(3), wear.join(','), this.shadow, this.filter || ''].join('|');
    this.poses.show(key, () => characterMarkup(pose, { k: kFor(this.kind) * this.size, faceRight: this.flip === 1, wear,
      shadow: this.shadow, ref: this.kind === 'mallow' ? 'm-idle' : 'b-ginger-idle', filter: this.filter }));
    this.el.setAttribute('transform', `translate(${this.x.toFixed(1)} ${this.y.toFixed(1)}) rotate(${this.rot.toFixed(1)})`);
  }

  height() { return WORLD[this.kind] * this.size; }

  /* the top of the sprite shown, so tags and bubbles sit above hats and raised paws */
  headY() {
    const spr = SPR[this.poses.curKey ? this.poses.curKey.split('|')[0] : ''];
    const h = spr ? spr.h * kFor(this.kind) * this.size : this.height();
    const hat = this.look.hat || this.look.gear === 'knight' ? 0.22 : 0;
    return this.y - h * (1 + hat);
  }

  remove() { this.el.remove(); }
}

/* walking: true on arrival */
function stepTo(a, tx, dt, speed) {
  const d = tx - a.x;
  if (Math.abs(d) < 2) { a.x = tx; return true; }
  a.flip = d > 0 ? 1 : -1;
  a.x += Math.sign(d) * Math.min(Math.abs(d), speed * dt);
  return Math.abs(tx - a.x) < 2;
}
function hop(a, x1, y1, ms, then) { a.hop = { x0: a.x, y0: a.y, x1, y1, t0: performance.now(), ms, then }; }
function runHop(a, now) {
  if (!a.hop) return false;
  const h = a.hop, t = clamp((now - h.t0) / h.ms, 0, 1);
  a.x = h.x0 + (h.x1 - h.x0) * t;
  a.y = h.y0 + (h.y1 - h.y0) * t - Math.sin(Math.PI * t) * a.height() * 0.4;
  if (t >= 1) { const cb = h.then; a.hop = null; if (cb) cb(); }
  return true;
}

/* One session's hamster, its babies and its name tag. */
class Hamster {
  constructor(room, id) {
    this.room = room;
    this.id = id;
    this.actor = new Actor(room.layer, 'mallow', id);
    this.actor.el.classList.add('hamster');
    const select = (e) => { e.stopPropagation(); room.onSelect(id); };
    this.actor.el.addEventListener('click', select);
    this.actor.el.addEventListener('mouseenter', () => { room.hovered = id; });
    this.actor.el.addEventListener('mouseleave', () => { if (room.hovered === id) room.hovered = null; });
    this.tag = document.createElement('div');
    this.tag.className = 'tag off';
    this.tag.addEventListener('click', select);
    room.tagsEl.appendChild(this.tag);
    this.place = null;
    this.inWheel = false;
    this.leaving = false;
    this.gone = false;
    this.removeAt = 0;
    this.task = null;
    this.seed = null;
    this.lastPow = 0;
    this.fur = 0;
    this.tagKey = '';
    this.subagents = [];
    this.babies = new Map();
    const L = room.L();
    this.actor.x = L.door;
    this.actor.y = L.floor;
  }

  setInfo(info, fur) {
    this.subagents = info.subagents || [];
    this.fur = fur;
    this.actor.filter = filterId(fur);
    this.dress();
    const name = baseName(info.project) || 'Session';
    const key = `${name}|${info.state}`;
    if (key !== this.tagKey) {
      this.tagKey = key;
      this.tag.innerHTML = `${info.state === 'needs_ok' ? '<span class="bang">!</span>' : ''}<span>${esc(name)}</span>`;
      this.tag.title = name;
    }
  }

  /* outfits are worn by whoever has Mallow's own fur; in Knight everyone wears a helmet */
  dress() {
    const room = this.room;
    this.actor.look.hat = room.theme === 'knight' ? 'helmet' : this.fur === 0 && room.hat !== 'none' ? room.hat : null;
  }

  free() {
    return !this.leaving && !this.task && !this.actor.hop && !!this.place && (this.place.pose === 'wave' || this.place.pose === 'sleep');
  }

  fighting() {
    return !this.leaving && !!this.place && this.place.pose === 'fight' && Math.abs(this.actor.x - this.place.x) <= 2;
  }

  settled() {
    if (this.leaving || this.task || this.actor.hop || !this.place) return false;
    const there = this.place.inWheel ? this.inWheel : !this.inWheel && Math.abs(this.actor.x - this.place.x) <= 2;
    return there && [...this.babies.values()].every((b) => !b.leaving && b.atSpot);
  }

  leave() {
    this.leaving = true;
    this.cancelTask();
    this.actor.el.classList.add('leaving');
    this.syncBabies();
  }

  stay() {
    this.leaving = false;
    this.gone = false;
    this.actor.el.classList.remove('leaving', 'fade');
  }

  cancelTask() {
    this.task = null;
    if (this.seed) { this.seed.claimed = false; this.seed = null; }
  }

  destroy() {
    this.cancelTask();
    this.actor.remove();
    this.tag.remove();
    for (const b of this.babies.values()) b.actor.remove();
    this.babies.clear();
  }

  /* straight to its place: the first paint, a theme change */
  snap() {
    const a = this.actor, p = this.place;
    a.hop = null;
    this.cancelTask();
    this.dress();
    if (!p) return;
    this.inWheel = !!p.inWheel;
    a.x = p.x; a.y = p.y; a.rot = p.inWheel ? p.rot : 0; a.size = p.size; a.shadow = !p.inWheel;
    if (p.inWheel) { a.flip = -1; a.setCls('run'); }
    for (const b of this.babies.values()) { b.actor.x = a.x; b.actor.y = this.room.L().floor + 10; }
  }

  step(now, dt, env) {
    const a = this.actor, L = this.room.L();
    if (this.gone || runHop(a, now)) return;
    if (this.leaving) {
      if (this.inWheel) {
        this.inWheel = false; a.rot = 0; a.shadow = true; a.size = 1;
        if (!env.reduced) { hop(a, L.work, L.floor, 380); return; }
      }
      a.y = L.floor; a.size = 1;
      if (env.reduced || stepTo(a, L.door, dt, WALK)) {
        this.gone = true;
        this.removeAt = now + (env.reduced ? 0 : FADE_MS);
        a.el.classList.add('fade');
        a.setCls('idle');
        return;
      }
      a.setCls('walk');
      return;
    }
    const p = this.place;
    if (!p) return;
    if (this.task && p.pose !== 'wave' && p.pose !== 'sleep') this.cancelTask();     // called back to work
    if (this.task) { this.task(now, dt, env); return; }
    if (p.inWheel) {
      if (this.inWheel || env.reduced) {
        this.inWheel = true;
        a.x = p.x; a.y = p.y; a.rot = p.rot; a.size = p.size; a.flip = -1; a.shadow = false;
        a.setCls('run');
        return;
      }
      a.rot = 0; a.shadow = true; a.size = 1;
      if (Math.abs(a.x - L.work) > 2 || Math.abs(a.y - L.floor) > 2) { a.y = L.floor; a.setCls('walk'); stepTo(a, L.work, dt, WALK); return; }
      a.flip = -1; a.setCls('idle'); a.shadow = false; a.size = p.size;
      hop(a, p.x, p.y, 450, () => { this.inWheel = true; a.rot = p.rot; });
      return;
    }
    if (this.inWheel) {                              // out of the wheel first
      this.inWheel = false; a.rot = 0; a.shadow = true; a.size = p.size;
      if (!env.reduced) { hop(a, L.work, L.floor, 420); return; }
    }
    a.rot = 0; a.shadow = true; a.size = p.size;
    if (env.reduced) { a.x = p.x; a.y = p.y; }
    if (Math.abs(a.x - p.x) > 2) { a.y = p.y; a.setCls('walk'); stepTo(a, p.x, dt, WALK); return; }
    a.x = p.x; a.y = p.y;
    this.strike(p.pose, now, env);
  }

  /* hold the pose of its state */
  strike(pose, now, env) {
    const a = this.actor;
    if (pose === 'run') { a.flip = -1; a.setCls('run'); }
    else if (pose === 'fight') {
      a.flip = 1;
      a.setCls('fight');
      if (!env.reduced && now - this.lastPow > 1400) { this.lastPow = now; this.room.fxPow(a.x + 70 * a.size, a.y - 70 * a.size); }
    } else if (pose === 'sign') a.setCls('alertpose');
    else if (pose === 'wave') { a.flip = 1; a.setCls(env.knight ? 'cheer' : 'wave'); }
    else a.setCls('sleep');
  }

  /* a free hamster fetches a seed, eats it, and goes back to its place */
  fetch(seed) {
    const a = this.actor;
    let eatUntil = 0;
    this.seed = seed;
    seed.claimed = true;
    this.task = (now, dt, env) => {
      const L = this.room.L();
      if (!eatUntil) {
        const tx = clamp(seed.x - 38 * (Math.sign(seed.x - a.x) || 1), 40, 960);
        a.y = L.floor; a.size = Math.max(a.size, 0.84); a.rot = 0; a.shadow = true;
        if (!env.reduced && Math.abs(a.x - tx) > 2) { a.setCls('walk'); stepTo(a, tx, dt, WALK); return; }
        a.x = tx;
        a.flip = seed.x > a.x ? 1 : -1;
        this.room.eatSeed(seed);
        this.seed = null;
        eatUntil = now + 2200;
        a.setCls('chew');
        return;
      }
      if (now < eatUntil) return;
      this.task = null;
      this.room.hearts(a.x, a.headY());
      this.room.sfx('chirp');
      this.room.say(this.id, pick(SEED_LINES), 2200);
    };
  }

  /* babies: the session's subagents, at most 3 drawn, in their parent's fur */
  syncBabies() {
    const want = this.leaving ? [] : this.subagents.slice(0, BABIES_SHOWN);
    const ids = new Set(want.map((s) => s.id));
    want.forEach((s, i) => {
      let b = this.babies.get(s.id);
      if (!b) {
        b = { id: s.id, actor: new Actor(this.room.layer, 'baby', `${this.id}:${s.id}`, true), leaving: false, removeAt: 0, atSpot: false };
        b.actor.x = this.actor.x;
        b.actor.y = this.room.L().floor + 10;
        b.actor.el.addEventListener('click', (e) => { e.stopPropagation(); this.room.onSelect(this.id); });
        this.babies.set(s.id, b);
      } else if (b.leaving) {
        b.leaving = false;
        b.actor.el.classList.remove('fade');
      }
      b.order = i;
      b.role = s.role;
    });
    for (const b of this.babies.values()) {
      if (ids.has(b.id) || b.leaving) continue;
      b.leaving = true;
      b.removeAt = performance.now() + (this.room.reduced ? 0 : FADE_MS);
      b.actor.el.classList.add('fade');
    }
  }

  babiesStep(now, dt, env) {
    const live = [...this.babies.values()].filter((b) => !b.leaving).sort((x, y) => x.order - y.order);
    const floor = this.room.L().floor;
    const where = { inWheel: this.inWheel, slot: this.place ? this.place.slot : 0, size: this.actor.size, y: this.inWheel ? floor : this.actor.y };
    const spots = babySpots(where, live.length, this.actor.x, this.room.theme);
    const pose = this.place ? this.place.pose : 'sleep';
    live.forEach((b, i) => {
      const a = b.actor, s = spots[i];
      a.filter = this.actor.filter;
      a.look.gear = env.knight ? 'knight' : b.role;
      if (env.reduced) { a.x = s.x; a.y = s.y; }
      b.atSpot = Math.abs(a.x - s.x) <= 2;
      if (!b.atSpot) {
        a.y = s.y;
        a.setCls('walk');
        stepTo(a, s.x, dt, BABY_WALK);
      } else {
        a.x = s.x; a.y = s.y;
        a.flip = pose === 'fight' ? 1 : -1;
        a.setCls(this.inWheel || pose === 'run' ? 'run' : pose === 'fight' ? 'fight' : pose === 'wave' ? 'wave' : 'idle');
      }
      a.tick(now, env);
    });
    for (const b of [...this.babies.values()]) {
      if (!b.leaving) continue;
      b.actor.tick(now, env);
      if (now >= b.removeAt) { b.actor.remove(); this.babies.delete(b.id); }
    }
  }
}

export class Room {
  constructor({ svg, roomEl, tagsEl, bubbleEl, onSelect }) {
    this.svg = svg;
    this.roomEl = roomEl;
    this.tagsEl = tagsEl;
    this.bubbleEl = bubbleEl;
    this.onSelect = onSelect;
    this.layer = svg.querySelector('#actors');
    this.floorLayer = svg.querySelector('#floorLayer');
    this.fxLayer = svg.querySelector('#fx');
    this.theme = null;
    this.hat = 'none';
    this.sound = false;
    this.selected = null;
    this.hovered = null;
    this.primed = false;
    this.list = [];
    this.hamsters = new Map();
    this.seeds = [];
    this.dragon = null;
    this.dragonPoses = null;
    this.dragonCur = '';
    this.dragonFrame = 0;
    this.dragonAt = 0;
    this.dizzyUntil = 0;
    this.bubble = { id: null, until: 0 };
    this.actx = null;
    this.last = 0;
    const mq = matchMedia('(prefers-reduced-motion: reduce)');
    this.reduced = mq.matches;
    mq.addEventListener('change', (e) => { this.reduced = e.matches; });
    this.ring = document.createElementNS(SVGNS, 'ellipse');
    this.ring.setAttribute('class', 'sel-ring');
    this.ring.setAttribute('display', 'none');
    this.floorLayer.appendChild(this.ring);
    svg.addEventListener('click', (e) => this.floorClick(e));
    setInterval(() => this.updateClock(), 20000);
    requestAnimationFrame((t) => this.frame(t));
  }

  env() { return { knight: this.theme === 'knight', reduced: this.reduced }; }
  L() { return layoutFor(this.theme); }

  /** Draw the room for a theme ('day', 'night' or 'knight'); call after loadSprites(). */
  setTheme(t) {
    if (t === this.theme) return;
    this.theme = t;
    this.svg.querySelector('#roomArt').innerHTML = roomMarkup(t);
    this.svg.querySelector('#wheelLayer').innerHTML = wheelMarkup(t);
    this.updateClock();
    this.buildDragon();
    this.seeds.splice(0).forEach((s) => s.el.remove());
    const places = roomLayout(this.list, t);
    for (const h of [...this.hamsters.values()]) {
      if (h.leaving) { h.destroy(); this.hamsters.delete(h.id); continue; }
      h.place = places.get(h.id) || h.place;
      h.snap();
    }
    this.order();
  }

  setHat(hat) {
    this.hat = hat;
    for (const h of this.hamsters.values()) h.dress();
  }

  setSound(on) { this.sound = !!on; }
  setSelected(id) { this.selected = id; }

  /** list: the records that have a hamster (at most 6); furs: Map id -> fur index. */
  update(list, furs) {
    this.list = list;
    const places = roomLayout(list, this.theme);
    const keep = new Set();
    for (const info of list) {
      keep.add(info.id);
      let h = this.hamsters.get(info.id);
      if (!h) {
        h = new Hamster(this, info.id);
        this.hamsters.set(info.id, h);
      } else if (h.leaving) {
        h.stay();
      }
      h.setInfo(info, furs.get(info.id) ?? 0);
      h.place = places.get(info.id);
      h.syncBabies();
      if (!this.primed) h.snap();                    // the first paint: everyone already in place
    }
    for (const h of this.hamsters.values()) if (!keep.has(h.id) && !h.leaving) h.leave();
    this.primed = true;
    this.order();
  }

  /* back row first, so nearer hamsters overlap farther ones; babies stay behind all of them */
  order() {
    const hs = [...this.hamsters.values()].sort((a, b) => (a.actor.y - b.actor.y) || (a.actor.x - b.actor.x));
    for (const h of hs) this.layer.appendChild(h.actor.el);
  }

  isSettled() {
    return [...this.hamsters.values()].every((h) => h.settled()) && !this.seeds.some((s) => s.claimed);
  }

  updateClock() {
    const d = new Date(), h = d.getHours() % 12, m = d.getMinutes();
    const hh = this.svg.querySelector('.clock-h'), mm = this.svg.querySelector('.clock-m');
    if (hh) hh.setAttribute('transform', `rotate(${h * 30 + m / 2})`);
    if (mm) mm.setAttribute('transform', `rotate(${m * 6})`);
  }

  /* -------- seeds: click the floor, a free hamster (your turn or idle) eats it */
  floorClick(e) {
    if (!this.theme) return;
    const ctm = this.svg.getScreenCTM();
    if (!ctm) return;
    const pt = this.svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(ctm.inverse());
    if (p.y > this.L().back - 10) this.dropSeed(clamp(p.x, 40, 960));
  }

  dropSeed(x) {
    if (this.seeds.length >= 5) return;
    const el = document.createElementNS(SVGNS, 'g');
    el.innerHTML = `<g class="seed-drop">${propMarkup('p-seed', 20)}</g>`;
    el.setAttribute('transform', `translate(${x.toFixed(0)} ${this.L().floor + 4})`);
    this.floorLayer.appendChild(el);
    this.seeds.push({ x, el, claimed: false });
    this.sfx('pop');
  }

  seedTick() {
    const seed = this.seeds.find((s) => !s.claimed);
    if (!seed) return;
    const free = [...this.hamsters.values()].filter((h) => h.free());
    if (!free.length) return;
    const h = free.reduce((a, b) => (Math.abs(a.actor.x - seed.x) <= Math.abs(b.actor.x - seed.x) ? a : b));
    h.fetch(seed);
  }

  eatSeed(seed) {
    seed.el.remove();
    this.seeds = this.seeds.filter((s) => s !== seed);
  }

  /* -------- the dragon (Knight): fights while anyone fights, then is dizzy for a while, then sleeps */
  buildDragon() {
    if (this.dragon) { this.dragon.remove(); this.dragon = null; this.dragonCur = ''; }
    if (this.theme !== 'knight') return;
    const d = this.L().dragon;
    this.dragon = document.createElementNS(SVGNS, 'g');
    this.dragon.setAttribute('transform', `translate(${d.x} ${d.y})`);
    this.floorLayer.appendChild(this.dragon);
    this.dragonPoses = new PoseStack(this.dragon);
    this.setDragon('sleep');
  }

  dragonPose() {
    if (this.dragonCur === 'fight') return SPR['d-battle1'] ? `d-battle${this.dragonFrame + 1}` : (this.dragonFrame % 2 ? 'd-fire' : 'd-awake');
    return { sleep: 'd-sleep', dizzy: 'd-dizzy', awake: 'd-awake' }[this.dragonCur] || 'd-sleep';
  }

  renderDragon() {
    const pose = this.dragonPose();
    this.dragon.setAttribute('class', `actor dragon ${this.dragonCur}`);
    this.dragonPoses.show(pose, () => characterMarkup(pose, { k: kFor('dragon'), faceRight: false }));
  }

  setDragon(s) {
    if (!this.dragon || s === this.dragonCur) return;
    this.dragonCur = s;
    this.renderDragon();
  }

  dragonTick(now, env) {
    if (!this.dragon) return;
    const fighting = [...this.hamsters.values()].some((h) => h.fighting());
    if (fighting) this.setDragon('fight');
    else if (this.dragonCur === 'fight') { this.setDragon('dizzy'); this.dizzyUntil = now + 7000; }
    else if (this.dragonCur === 'dizzy' && now > this.dizzyUntil) this.setDragon('sleep');
    if (this.dragonCur === 'fight' && !env.reduced && now - this.dragonAt > DRAGON_TIMES[this.dragonFrame]) {
      this.dragonFrame = (this.dragonFrame + 1) % 4;
      this.dragonAt = now;
      this.renderDragon();
    }
  }

  /* -------- overlays: name tags, the selection ring, the speech bubble */
  overlay(el, x, y, pad) {          // an HTML element over a scene point, kept inside the room
    const ctm = this.svg.getScreenCTM();
    if (!ctm) return;
    const pt = this.svg.createSVGPoint();
    pt.x = x;
    pt.y = y;
    const p = pt.matrixTransform(ctm), r = this.roomEl.getBoundingClientRect();
    const w = el.offsetWidth, h = el.offsetHeight;
    const left = p.x - r.left - this.roomEl.clientLeft, top = p.y - r.top - this.roomEl.clientTop;
    el.style.left = `${clamp(left, w / 2 + pad, this.roomEl.clientWidth - w / 2 - pad)}px`;
    el.style.top = `${clamp(top, h + pad, this.roomEl.clientHeight - pad)}px`;
  }

  tagsTick() {
    const show = visibleTags(this.list, this.selected, this.roomEl.clientWidth, this.hovered);
    for (const h of this.hamsters.values()) {
      const on = !h.leaving && show.has(h.id);
      h.tag.classList.toggle('off', !on);
      h.tag.toggleAttribute('data-selected', h.id === this.selected);
      const lift = h.inWheel && h.place && h.place.slot === 1 ? 30 : 0;     // the two runners' tags, one above the other
      if (on) this.overlay(h.tag, h.actor.x, h.actor.headY() - 4 - lift, 4);
    }
    this.separateTags();
  }

  /* Tags that would sit on each other are lifted, left to right, until they clear (keeps names readable at 6). */
  separateTags() {
    const placed = [];
    const tags = [...this.hamsters.values()].map((h) => h.tag).filter((t) => !t.classList.contains('off'))
      .sort((a, b) => parseFloat(a.style.left) - parseFloat(b.style.left));
    for (const t of tags) {
      const w = t.offsetWidth, h = t.offsetHeight, left = parseFloat(t.style.left);
      let top = parseFloat(t.style.top);
      const hit = () => placed.find((q) => Math.abs(q.left - left) < (q.w + w) / 2 + 4 && top - h < q.top + 2 && q.top - q.h < top + 2);
      for (let i = 0; i < 4 && hit(); i++) top -= h + 3;
      t.style.top = `${Math.max(h + 4, top)}px`;
      placed.push({ left, top, w, h });
    }
  }

  ringTick() {
    const h = this.hamsters.get(this.selected);
    if (!h || h.leaving || h.inWheel || h.actor.hop) { this.ring.setAttribute('display', 'none'); return; }
    const a = h.actor, rx = 46 * a.size;
    this.ring.removeAttribute('display');
    this.ring.setAttribute('cx', a.x.toFixed(1));
    this.ring.setAttribute('cy', (a.y - 1).toFixed(1));
    this.ring.setAttribute('rx', rx.toFixed(1));
    this.ring.setAttribute('ry', (rx * 0.22).toFixed(1));
  }

  /** A short line in a speech bubble over a session's hamster. */
  say(id, text, ms = 3000) {
    if (!this.hamsters.has(id)) return;
    this.bubbleEl.textContent = text;
    this.bubble = { id, until: performance.now() + ms };
    this.bubbleEl.classList.add('show');
  }

  bubbleTick(now) {
    const b = this.bubble, h = b.id && this.hamsters.get(b.id);
    if (!h || h.leaving || now > b.until) {
      if (b.id) { this.bubbleEl.classList.remove('show'); this.bubble = { id: null, until: 0 }; }
      return;
    }
    this.overlay(this.bubbleEl, h.actor.x, h.actor.headY() - 30, 6);
  }

  /* -------- little effects (none with reduced motion) */
  fxAdd(markup, x, y, cls, vars, life = 1400) {
    if (this.reduced) return;
    const g = document.createElementNS(SVGNS, 'g');
    g.setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
    const inner = document.createElementNS(SVGNS, 'g');
    inner.setAttribute('class', cls);
    if (vars) inner.setAttribute('style', vars);
    inner.innerHTML = markup;
    g.appendChild(inner);
    this.fxLayer.appendChild(g);
    setTimeout(() => g.remove(), life);
  }

  hearts(x, y) {
    for (let i = 0; i < 3; i++) {
      setTimeout(() => this.fxAdd(`<path d="M0 -6 C-6 -14 -16 -6 -10 2 L0 12 L10 2 C16 -6 6 -14 0 -6Z" fill="#FF8FA3" stroke="${INK}" stroke-width="2.5" stroke-linejoin="round"/>`,
        x + rand(-22, 22), y, 'fx-float', `--dx:${rand(-16, 16).toFixed(0)}px`), i * 130);
    }
  }

  fxPow(x, y) {
    this.fxAdd(`<path d="M0 -22 L6 -8 L22 -10 L10 2 L18 16 L2 8 L-8 20 L-8 4 L-22 0 L-8 -8 Z" fill="#FFD45E" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>`,
      x + rand(-8, 8), y + rand(-10, 10), 'fx-pop', '', 600);
  }

  /* -------- sound (off unless switched on in Settings) */
  tone(f, t0, dur, type = 'sine', vol = 0.07) {
    const c = this.actx, o = c.createOscillator(), g = c.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f, c.currentTime + t0);
    g.gain.setValueAtTime(0, c.currentTime + t0);
    g.gain.linearRampToValueAtTime(vol, c.currentTime + t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + t0 + dur);
    o.connect(g).connect(c.destination);
    o.start(c.currentTime + t0);
    o.stop(c.currentTime + t0 + dur + 0.02);
  }

  sfx(name) {
    if (!this.sound) return;
    try { this.actx = this.actx || new AudioContext(); } catch (e) { return; }
    if (name === 'chirp') { this.tone(880, 0, 0.08); this.tone(1320, 0.08, 0.1); }
    else if (name === 'pop') { this.tone(620, 0, 0.06, 'triangle'); this.tone(310, 0.05, 0.08, 'triangle'); }
    else if (name === 'ding') { this.tone(1046, 0, 0.25, 'triangle', 0.08); this.tone(784, 0.18, 0.35, 'triangle', 0.08); }
    else if (name === 'tada') [523, 659, 784, 1046].forEach((f, i) => this.tone(f, i * 0.08, 0.14, 'square', 0.035));
  }

  /* -------- the frame loop */
  frame(now) {
    const dt = Math.min(0.05, (now - (this.last || now)) / 1000);
    this.last = now;
    if (this.theme) {
      const env = this.env();
      for (const h of [...this.hamsters.values()]) {
        h.step(now, dt, env);
        if (h.gone && now >= h.removeAt) { h.destroy(); this.hamsters.delete(h.id); continue; }
        h.actor.tick(now, env);
        h.babiesStep(now, dt, env);
      }
      this.seedTick();
      this.dragonTick(now, env);
      const spin = this.svg.querySelector('.wheel-spin');
      if (spin) {
        const runners = [...this.hamsters.values()].filter((h) => h.inWheel && !h.leaving).length;
        spin.classList.toggle('on', runners > 0 && !env.reduced);
        spin.classList.toggle('fast', runners >= 2);
      }
      this.tagsTick();
      this.ringTick();
      this.bubbleTick(now);
    }
    requestAnimationFrame((t) => this.frame(t));
  }
}
