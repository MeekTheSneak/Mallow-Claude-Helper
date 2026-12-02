/* Furs (spec 6.2): Mallow's own, then five tints made with an SVG colour filter. Each tint is a colour already
   painted in the room art. The filter maps each pixel's luminance onto the tint: the outline (luminance ~0.23)
   becomes the tint's ink, the fur (~0.80) its fur colour, and white stays white. */

export const FURS = [
  { id: 'mallow', name: "Mallow's own", tint: null },
  { id: 'sky', name: 'Sky', tint: { ink: '#24405E', shade: '#6FA3CF', fur: '#9CC8EC', light: '#D3E8F8' } },
  { id: 'rose', name: 'Rose', tint: { ink: '#5E2433', shade: '#D9828F', fur: '#F2A7B3', light: '#FAD6DC' } },
  { id: 'mint', name: 'Mint', tint: { ink: '#234A36', shade: '#5FAE84', fur: '#8FD0A8', light: '#D6EFDD' } },
  { id: 'lavender', name: 'Lavender', tint: { ink: '#3A2C5E', shade: '#9A86CF', fur: '#BFAEEB', light: '#E2D9F7' } },
  { id: 'cocoa', name: 'Cocoa', tint: { ink: '#3A2216', shade: '#7A4F35', fur: '#A47454', light: '#D9BBA3' } },
];

/** The SVG filter id for a fur index, or null for Mallow's own fur (and for no fur). */
export function filterId(fur) {
  const f = FURS[fur];
  return f && f.tint ? `fur-${f.id}` : null;
}

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

/** feComponentTransfer tables (R, G, B), 11 stops at luminance 0, 0.1 ... 1. */
export function tableValues(tint) {
  const K = rgb(tint.ink), S = rgb(tint.shade), F = rgb(tint.fur), L = rgb(tint.light), W = [1, 1, 1];
  const stops = [K.map((v) => v * 0.6), K.map((v) => v * 0.8), K, K, mix(K, S, 0.5), mix(K, S, 0.8), S, mix(S, F, 0.5), F, L, W];
  return [0, 1, 2].map((c) => stops.map((s) => +s[c].toFixed(3)).join(' '));
}

/** <filter> elements for the five tints, for a <defs> the whole page can reference. */
export function furFilterDefs() {
  const LUM = '.2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  0 0 0 1 0';
  return FURS.filter((f) => f.tint).map((f) => {
    const [r, g, b] = tableValues(f.tint);
    return `<filter id="fur-${f.id}" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="${LUM}"/>`
      + `<feComponentTransfer><feFuncR type="table" tableValues="${r}"/><feFuncG type="table" tableValues="${g}"/>`
      + `<feFuncB type="table" tableValues="${b}"/></feComponentTransfer></filter>`;
  }).join('');
}

/** A round portrait of a session's hamster in its fur; a session without a hamster gets an empty frame. */
export function portraitMarkup(fur, size = '') {
  const cls = size ? `portrait ${size}` : 'portrait';
  if (fur === undefined || fur === null || !FURS[fur]) return `<span class="${cls} none" aria-hidden="true" title="Not in the room"></span>`;
  const f = filterId(fur);
  return `<span class="${cls}" aria-hidden="true"><svg viewBox="36 18 230 230" focusable="false"><image href="sprites/m-idle.png" width="302" height="317"${f ? ` filter="url(#${f})"` : ''}/></svg></span>`;
}
