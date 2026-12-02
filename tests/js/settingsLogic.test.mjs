import test from 'node:test';
import assert from 'node:assert/strict';
import { switchShape, needsRebuild } from '../../mallow/web/js/settingsLogic.js';

const a = [{ id: 'x', title: 'X', desc: 'd', recommended: true, on: false }, { id: 'y', title: 'Y', desc: 'e', on: true }];

test('toggling a switch does not change the shape, so the nodes are kept', () => {
  const shape = switchShape(a);
  const flipped = a.map((t) => ({ ...t, on: !t.on }));
  assert.equal(needsRebuild(shape, flipped), false);
});

test('a changed title, a new switch or the first render rebuilds', () => {
  const shape = switchShape(a);
  assert.equal(needsRebuild(shape, [{ ...a[0], title: 'Z' }, a[1]]), true);
  assert.equal(needsRebuild(shape, [...a, { id: 'z', title: 'Z', desc: '', on: false }]), true);
  assert.equal(needsRebuild(null, a), true);
});
