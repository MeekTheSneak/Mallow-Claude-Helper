/* Pure helpers for the Settings tab (no DOM), so they can be tested with Node. */

/** What the switch list looks like apart from which switches are on. The list is rebuilt only when this changes,
 *  so a refresh or a toggle never destroys the checkbox the keyboard is on. */
export function switchShape(list) {
  return JSON.stringify((list || []).map((t) => [t.id, t.title, t.desc, !!t.recommended]));
}

/** Whether the list's nodes must be rebuilt for the new switches (true) or only their checked state set (false). */
export function needsRebuild(prevShape, list) {
  return prevShape !== switchShape(list);
}
