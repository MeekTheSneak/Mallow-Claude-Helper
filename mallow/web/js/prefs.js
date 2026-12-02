/* Choices kept in this browser profile (the native window keeps its storage between launches). */
export const THEMES = ['auto', 'day', 'night', 'knight'];
export const OUTFITS = ['none', 'party', 'flowers', 'bow', 'beanie', 'chef', 'crown'];
export const OUTFIT_NAMES = { none: 'No hat', party: 'Party hat', flowers: 'Flower crown', bow: 'Bow', beanie: 'Beanie', chef: 'Chef hat', crown: 'Crown' };

function read(key, fallback, allowed) {
  try {
    const raw = localStorage.getItem(`mallow.${key}`);
    const v = raw === null ? fallback : JSON.parse(raw);
    return allowed.includes(v) ? v : fallback;
  } catch (e) {
    return fallback;
  }
}

export const prefs = { theme: read('theme', 'auto', THEMES), hat: read('hat', 'none', OUTFITS), sound: read('sound', false, [true, false]) };

export function setPref(key, value) {
  prefs[key] = value;
  try { localStorage.setItem(`mallow.${key}`, JSON.stringify(value)); } catch (e) { /* storage unavailable: it lasts this visit */ }
}
