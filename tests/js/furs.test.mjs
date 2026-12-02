import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FURS, filterId, tableValues, furFilterDefs, portraitMarkup } from '../../mallow/web/js/furs.js';

test("six furs: Mallow's own, then five tints", () => {
  assert.equal(FURS.length, 6);
  assert.equal(FURS[0].tint, null);
  assert.deepEqual(FURS.map((f) => f.id), ['mallow', 'sky', 'rose', 'mint', 'lavender', 'cocoa']);
  assert.equal(filterId(0), null);
  assert.equal(filterId(1), 'fur-sky');
  assert.equal(filterId(9), null);
  assert.equal(filterId(undefined), null);
});

test('a tint keeps white white and maps the fur and the outline to its own colours', () => {
  const [r, g, b] = tableValues(FURS[1].tint).map((s) => s.split(' ').map(Number));
  for (const ch of [r, g, b]) { assert.equal(ch.length, 11); assert.equal(ch[10], 1); }
  assert.deepEqual([r[8], g[8], b[8]], [0.612, 0.784, 0.925]);   // luminance 0.8, Mallow's fur: #9CC8EC
  assert.deepEqual([r[2], g[2], b[2]], [0.141, 0.251, 0.369]);   // luminance 0.2, the outline: #24405E
});

test('filter markup: one sRGB filter per tint, none for Mallow', () => {
  const defs = furFilterDefs();
  assert.equal((defs.match(/<filter /g) || []).length, 5);
  assert.equal((defs.match(/color-interpolation-filters="sRGB"/g) || []).length, 5);
  assert.ok(defs.includes('id="fur-cocoa"'));
  assert.ok(!defs.includes('fur-mallow'));
});

test('portraits wear their fur; a session outside the room gets an empty frame', () => {
  assert.match(portraitMarkup(2), /filter="url\(#fur-rose\)"/);
  assert.doesNotMatch(portraitMarkup(0), /filter=/);
  assert.match(portraitMarkup(undefined), /class="portrait none"/);
  assert.match(portraitMarkup(1, 'lg'), /class="portrait lg"/);
});
