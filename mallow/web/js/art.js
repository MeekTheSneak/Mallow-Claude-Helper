/* Mallow artwork: hand-made sprites (web/sprites) placed in an SVG scene.
   sprites.json holds each sprite's pixel size and measured anchors:
   headX / headW = where the head sits and how wide it is, facing = which way it looks. */

export const INK = '#5A3424';
export let SPR = {};                                   // filled from sprites/sprites.json by loadSprites()

export async function loadSprites() {
  const r = await fetch('sprites/sprites.json');
  if (!r.ok) throw new Error(`sprites.json: ${r.status}`);
  SPR = await r.json();
  // wait for the pictures so "ready" means they can be painted; a missing file or a slow disk cannot hold the page past 5 s
  const loads = Object.keys(SPR).filter((n) => !n.startsWith('room-')).map((name) => new Promise((done) => {
    const i = new Image();
    i.onload = i.onerror = () => done();
    i.src = `sprites/${name}.png`;
  }));
  await Promise.race([Promise.all(loads), new Promise((done) => setTimeout(done, 5000))]);
}

/* world height (scene units) of each kind of character, measured on a reference pose */
export const WORLD = { mallow: 118, baby: 64, dragon: 212 };
export function kFor(kind) {
  const ref = kind === 'mallow' ? 'm-idle' : kind === 'baby' ? 'b-ginger-idle' : 'd-awake';
  return WORLD[kind] / SPR[ref].h;
}

/* where hats and gear sit. w = width as a share of head width; dy = share of the sprite's height
   from the top to the item's bottom edge (head items) or center (eye and neck items); dx = sideways nudge */
const WEAR = {
  'h-party': { w: 0.40, dy: 0.17 }, 'h-crown': { w: 0.50, dy: 0.15 }, 'h-flowers': { w: 0.84, dy: 0.17 },
  'h-bow': { w: 0.36, dy: 0.16, dx: 0.30 }, 'h-beanie': { w: 0.86, dy: 0.30 }, 'h-chef': { w: 0.60, dy: 0.18 },
  'h-helmet': { w: 1.06, dy: 0.40 },
  'g-explorer': { w: 1.02, dy: 0.25 }, 'g-hardhat': { w: 0.84, dy: 0.25 }, 'g-cap': { w: 0.84, dy: 0.24 },
  'g-guard': { w: 0.92, dy: 0.40 }, 'g-knight': { w: 0.9, dy: 0.40 },
  'g-goggles': { w: 0.80, dy: 0.45, eyes: true }, 'g-glasses': { w: 0.78, dy: 0.46, eyes: true },
  'g-scarf': { w: 0.80, dy: 0.66, neck: true }, 'g-bandana': { w: 0.56, dy: 0.70, neck: true },
  // side views (running): drawn facing left like the runners, so they flip with the body
  'gs-explorer': { w: 0.94, dy: 0.31 }, 'gs-hardhat': { w: 0.84, dy: 0.30 }, 'gs-cap': { w: 0.9, dy: 0.29, dx: -0.08 },
  'gs-guard': { w: 0.9, dy: 0.46 }, 'gs-knight': { w: 0.9, dy: 0.47 },
  'gs-goggles': { w: 0.44, dy: 0.50, eyes: true, ex: 0.04 }, 'gs-glasses': { w: 0.44, dy: 0.51, eyes: true, ex: 0.04 },
};
/* head center as a share of sprite width, where the measured value is pulled off by a sword or a side view */
const HEAD_FIX = { 'k-swing': 0.57, 'k-victory': 0.57 };
/* side views: the crown of the head sits this far from the body's anchor, as a share of head width
   (negative = toward the face). Mallow's body is longer than a baby's, so his head is nearer the middle. */
const SIDE_HEAD = { m: -0.06, b: -0.2 };
export const HAT_SPRITE = { party: 'h-party', crown: 'h-crown', flowers: 'h-flowers', bow: 'h-bow', beanie: 'h-beanie', chef: 'h-chef', helmet: 'h-helmet' };
export const GEAR_SPRITE = { explore: 'g-explorer', plan: 'g-hardhat', test: 'g-goggles', review: 'g-glasses', docs: 'g-glasses', dev: 'g-cap', security: 'g-guard', knight: 'g-knight' };
const SIDE_GEAR = { 'g-explorer': 'gs-explorer', 'g-hardhat': 'gs-hardhat', 'g-cap': 'gs-cap', 'g-guard': 'gs-guard', 'g-knight': 'gs-knight', 'g-goggles': 'gs-goggles', 'g-glasses': 'gs-glasses' };

/* Four-frame cycles from the second art round, with the older two-frame poses as a fallback. */
function cycle(prefix, frame, old) {
  const name = prefix + ((frame % 4) + 1);
  return SPR[name] ? name : old[frame % old.length];
}

/* Which picture to show for a hamster right now. */
export function mallowPose(look, cls, frame, blink, knight) {
  if (cls === 'sleep' || look.face === 'sleep') return 'm-sleep';
  if (cls === 'walk') return cycle('m-walk', frame, ['m-walk1', 'm-walk2']);
  if (cls === 'run') return cycle('m-run', frame, ['m-run1', 'm-run2']);
  if (knight) {
    if (cls === 'fight') return cycle('k-swing', frame, ['k-swing', 'k-ready']);
    if (cls === 'cheer' || look.face === 'cheer') return 'k-victory';
    if (look.item === 'sword' && cls === 'groom') return 'k-polish';
    if (cls === 'idle' && !look.item && look.face === 'normal') return blink ? 'm-blink' : 'k-ready';
  }
  if (cls === 'wave') return 'm-wave';
  if (cls === 'cheer') return 'm-cheer';
  if (cls === 'dance') return 'm-dance';
  if (cls === 'stretch') return 'm-stretch';
  if (cls === 'chew' || look.item === 'seed') return 'm-eat';
  if (cls === 'alertpose' || look.item === 'sign') return 'm-alert';
  if (look.item === 'mug') return 'm-sip';
  if (look.item === 'book') return 'm-read';
  if (look.face === 'worried') return 'm-worried';
  if (look.face === 'happy' || look.face === 'cheer') return 'm-blink';
  return blink ? 'm-blink' : 'm-idle';
}

export function babyPose(look, cls, frame = 0) {
  const f = look.fur || 'ginger';
  if (cls === 'run' || cls === 'walk') return cycle(`b-${f}-run`, frame, [`b-${f}-run`]);
  if (cls.startsWith('wave')) return `b-${f}-wave`;
  if (cls === 'fight') return `b-${f}-sword`;
  return `b-${f}-idle`;
}

/* poses that already have their gear drawn in */
export function hasOwnHelmet(name) { return /^k-swing\d$/.test(name); }

/* the x of the body's fixed point inside a sprite (sequence frames carry one; others use the middle) */
function anchorOf(spr) { return spr.anchorX != null ? spr.anchorX : spr.w / 2; }

/* An overlay (hat or gear) drawn on a sprite, in the sprite's own local box. */
function wearMarkup(item, spr, k, w, h, ref, name) {
  const sideView = spr.facing === 'left' && spr.anchorX != null;     // a running or walking frame
  const side = sideView && SIDE_GEAR[item] && SPR[SIDE_GEAR[item]];
  if (side) item = SIDE_GEAR[item];
  const meta = SPR[item], p = WEAR[item];
  if (!meta || !p) return '';
  if (p.eyes && !side && spr.facing !== 'front') return '';    // front glasses only make sense on a front-facing face
  // size and height come from the character's reference pose, so raised arms or a sign don't stretch the hat
  const headW = ref ? ref.headW : spr.headW, refH = (ref ? ref.h : spr.h) * k;
  const iw = headW * k * p.w, ih = iw * meta.h / meta.w;
  const ax = anchorOf(spr);
  let cx;
  if (sideView) cx = ((SIDE_HEAD[name[0]] ?? -0.15) + (p.dx || 0) + (p.ex || 0)) * headW * k;
  else {
    const fix = HEAD_FIX[name] || HEAD_FIX[name.replace(/\d$/, '')];
    const headX = fix ? fix * spr.w : spr.headX;
    cx = (headX - ax) * k + (p.dx || 0) * headW * k;
  }
  if (p.neck) cx = 0;
  const top = -spr.h * k;                     // the sprite's own top, since a running or sitting body is lower than standing
  const hh = sideView ? spr.h * k : refH;
  const y = p.eyes || p.neck ? top + p.dy * hh - ih / 2 : top + p.dy * hh - ih;
  return `<image href="sprites/${item}.png" x="${(cx - iw / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${iw.toFixed(1)}" height="${ih.toFixed(1)}"/>`;
}

/* Full markup for a character standing with its feet at (0, 0). opts.filter: an SVG filter id for the body
   only (a fur tint); the shadow, hats and gear keep their own colours. */
export function characterMarkup(name, opts) {
  const spr = SPR[name];
  if (!spr) return '';
  const k = opts.k;
  const w = spr.w * k, h = spr.h * k, ax = anchorOf(spr) * k;
  const facing = spr.facing;
  const mirror = (facing === 'left' && opts.faceRight) || (facing === 'right' && !opts.faceRight);
  const bodyW = Math.min(w, (spr.headW || spr.w) * k * 1.05);
  const filter = opts.filter ? ` filter="url(#${opts.filter})"` : '';
  let s = opts.shadow === false ? '' : `<ellipse class="shadow" cx="0" cy="-1" rx="${(bodyW * 0.36).toFixed(1)}" ry="${Math.max(3, bodyW * 0.06).toFixed(1)}"/>`;
  s += `<g class="spr"><g${mirror ? ' transform="scale(-1 1)"' : ''}>`;
  s += `<image href="sprites/${name}.png" x="${(-ax).toFixed(1)}" y="${(-h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}"${filter}/>`;
  const ref = opts.ref ? SPR[opts.ref] : null;
  for (const item of opts.wear || []) s += wearMarkup(item, spr, k, w, h, ref, name);
  s += '</g></g>';
  return s;
}

/* A prop or critter with its base at (0, 0), scaled to a target height in scene units. */
export function propMarkup(name, height, extraClass = '') {
  const m = SPR[name];
  if (!m) return '';
  const h = height, w = m.w * h / m.h;
  return `<image class="${extraClass}" href="sprites/${name}.png" x="${(-w / 2).toFixed(1)}" y="${(-h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}"/>`;
}
export function propWidth(name, height) { const m = SPR[name]; return m ? m.w * height / m.h : 0; }

/* tiny icons drawn in a 24 x 24 box */
export const ICONS = {
  edit: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
  bash: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 10l3 2-3 2M12 15h5"/>',
  read: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>',
  web: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c3 3 3 14 0 17M12 3.5c-3 3-3 14 0 17"/>',
  agent: '<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 19c1-3 3-4 5-4s4 1 5 4M11 19c1-3 3-4 5-4s4 1 5 4"/>',
  plan: '<path d="M7 4h10v16H7z"/><path d="M10 9h4M10 13h4M10 17h2"/>',
  think: '<path d="M7 17a5 5 0 1 1 3-9 5 5 0 0 1 9 3 4 4 0 0 1-2 6z"/><circle cx="6" cy="21" r="1.2"/>',
  other: '<circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 2"/>',
  note: '<path d="M12 3.5 2.8 20h18.4z"/><path d="M12 10v4.5"/><path d="M12 17.5v.01"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  timer: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 10v3.5l2.5 1.5M10 2.5h4"/>',
};
export function icon(kind, size = 20, color = INK) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[kind] || ICONS.other}</svg>`;
}
