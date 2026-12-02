/* The Live tab's words (spec 6.1): the top bar's one-line summary and plan-limit meters, one row per session (the
   room's cast; the rest behind "Show N more") and the selected session's detail. The rows are a listbox: Up, Down,
   Home and End move the selection, which the room follows. The rules behind the words are in logic.js. */
import { esc, baseName, cap, kTok, plural, STATE_LABEL, NOTES_MAX, rowsView, summaryText, summaryTone, limitMeters,
  rowCacheTimer, ctxInfo, cacheInfo, activityText, rowLabel } from './logic.js';
import { portraitMarkup, filterId } from './furs.js';
import { ICONS } from './art.js';
import { BABIES_SHOWN } from './layout.js';

const $ = (s) => document.querySelector(s);
export const PLUGIN_LINE = '/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper';
const ROLE_NAMES = { explore: 'Explorer', plan: 'Planner', test: 'Tester', review: 'Reviewer', docs: 'Librarian', dev: 'Coder', security: 'Guard', worker: 'Helper' };
const STATE_ICONS = {
  working: '<path d="M19.5 12a7.5 7.5 0 0 1-13.3 4.8M4.5 12a7.5 7.5 0 0 1 13.3-4.8"/><path d="M18 3.5v3.7h-3.7M6 20.5v-3.7h3.7"/>',
  needs_ok: '<path d="M12 4.5v9.5"/><path d="M12 19v.01"/>',
  your_turn: '<path d="M4.5 5.5h15v10h-9l-4.5 3.5v-3.5h-1.5z"/>',
  idle: '<path d="M7.5 7h9l-9 10h9"/>',
};

function svgIcon(paths, size = 14) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${paths}</svg>`;
}

/** A state chip: icon and words, never colour alone. */
export function stateChip(state) {
  const s = STATE_LABEL[state] ? state : 'idle';
  return `<span class="state" data-state="${s}">${svgIcon(STATE_ICONS[s])}<span>${STATE_LABEL[s]}</span></span>`;
}

function activityIcon(r) {
  if (r.state === 'working') return svgIcon(ICONS[(r.activity && r.activity.kind) || 'think'] || ICONS.think, 18);
  return svgIcon(r.state === 'idle' ? ICONS.other : STATE_ICONS[r.state], 18);
}

function babyThumb(fur) {
  const f = filterId(fur);
  return `<span class="thumb" aria-hidden="true"><svg viewBox="10 4 214 214" focusable="false"><image href="sprites/b-ginger-idle.png" width="234" height="242"${f ? ` filter="url(#${f})"` : ''}/></svg></span>`;
}

export class Sessions {
  constructor({ onSelect, onDismiss }) {
    this.onSelect = onSelect;
    this.onDismiss = onDismiss;
    this.el = { summary: $('#summary'), summaryText: $('#summaryText'), limits: $('#limits'), rows: $('#rows'),
      count: $('#rowsCount'), more: $('#rowsMore'), empty: $('#rowsEmpty'), deck: $('.deck'), detail: $('#detail'),
      announcer: $('#announcer') };
    this.v = { records: [], limits: [], roomIds: [], furs: new Map(), selected: null, now: Date.now() / 1000, connected: false };
    this.expanded = false;
    this.copied = false;
    this.keys = { limits: '', rows: '', detail: '' };
    this.said = [];
    this.sayTimer = 0;
    this.el.rows.addEventListener('click', (e) => { const li = e.target.closest('[role="option"]'); if (li) this.onSelect(li.dataset.id); });
    this.el.rows.addEventListener('keydown', (e) => this.onRowsKey(e));
    this.el.more.addEventListener('click', () => { this.expanded = !this.expanded; this.draw(); });
    this.el.detail.addEventListener('click', (e) => {
      const ack = e.target.closest('[data-ack]');
      if (ack) { this.onDismiss(ack.dataset.ack); return; }
      if (e.target.closest('#copyPlugin')) this.copy();
    });
  }

  /** view: any of {records, limits, roomIds, furs, selected, now, connected}. */
  render(view) {
    Object.assign(this.v, view);
    this.draw();
  }

  draw() {
    this.drawSummary();
    this.drawLimits();
    this.drawRows();
    this.drawDetail();
  }

  drawSummary() {
    const { connected, records } = this.v, el = this.el;
    if (!connected) {
      el.summary.dataset.tone = 'offline';
      el.summaryText.textContent = location.protocol === 'file:' ? 'Open Mallow with its launcher' : 'Not connected to Mallow';
      return;
    }
    if (this.v.renderError) {
      el.summary.dataset.tone = 'offline';
      el.summaryText.textContent = 'Mallow could not draw this update. Reload the window to try again.';
      return;
    }
    el.summary.dataset.tone = summaryTone(records);
    el.summaryText.textContent = summaryText(records);
  }

  drawLimits() {
    const ms = limitMeters(this.v.limits, this.v.now * 1000);
    this.el.limits.hidden = !ms.length;
    const key = JSON.stringify(ms);
    if (key === this.keys.limits) return;
    this.keys.limits = key;
    this.el.limits.innerHTML = ms.map((m) => `<div class="limit" data-level="${m.level}" role="group" aria-label="${esc(`${m.name} limit ${m.pct}%${m.reset ? `, resets ${m.reset}` : ''}`)}">`
      + `<span class="limit-name">${esc(m.name)}</span><span class="limit-pct">${m.pct}%</span>`
      + `<span class="limit-bar" aria-hidden="true"><i style="--p:${(m.pct / 100).toFixed(3)}"></i></span>`
      + `<span class="limit-reset">${m.reset ? `resets ${esc(m.reset)}` : ''}</span></div>`).join('');
  }

  rowSig(r, now) {
    return [r.id, r.state, r.title, r.project, activityText(r, now), ctxInfo(r).short, !!rowCacheTimer(r, now),
      r.alertCount || 0, (r.subagents || []).length, !!r.estimated, this.v.furs.get(r.id) ?? -1];
  }

  drawRows() {
    const { records, roomIds, now, selected, connected } = this.v, el = this.el;
    const { shown, rest } = rowsView(records, roomIds);
    if (!rest.length) this.expanded = false;
    const list = this.expanded ? [...shown, ...rest] : shown;
    el.count.textContent = records.length ? String(records.length) : '';
    el.more.hidden = !rest.length;
    el.more.textContent = this.expanded ? 'Show fewer' : `Show ${rest.length} more`;
    el.more.setAttribute('aria-expanded', String(this.expanded));
    el.empty.hidden = records.length > 0 || !connected;
    el.deck.toggleAttribute('data-empty', !records.length);
    const tabStop = list.some((r) => r.id === selected) ? selected : (list[0] && list[0].id);
    const key = JSON.stringify([list.map((r) => this.rowSig(r, now)), selected, tabStop, shown.length]);
    if (key === this.keys.rows) { this.tickRows(now); return; }
    this.keys.rows = key;
    const active = document.activeElement;
    const focusId = active && el.rows.contains(active) ? active.dataset.id : null;
    el.rows.innerHTML = list.map((r, i) => this.rowHTML(r, now, r.id === tabStop, this.expanded && i === shown.length)).join('');
    if (focusId) {
      const li = el.rows.querySelector(`[data-id="${CSS.escape(focusId)}"]`);
      if (li) li.focus();
    }
  }

  /* the cache timers count down in place, so a click is never lost to a re-render */
  tickRows(now) {
    for (const t of this.el.rows.querySelectorAll('[data-timer]')) {
      const r = this.v.records.find((x) => x.id === t.dataset.timer);
      const left = r && rowCacheTimer(r, now);
      if (left) t.lastElementChild.textContent = left;
    }
  }

  rowHTML(r, now, tabbable, restFirst) {
    const sel = r.id === this.v.selected, ctx = ctxInfo(r).short, timer = rowCacheTimer(r, now);
    const subs = (r.subagents || []).length;
    const m1 = (ctx ? `<span title="Context">${esc(ctx)}</span>` : '')
      + (r.alertCount ? `<span class="r-notes">${svgIcon(ICONS.note, 13)}${plural(r.alertCount, 'note')}</span>` : '');
    const m2 = (timer ? `<span class="r-timer" data-timer="${esc(r.id)}" title="The cache cools in">${svgIcon(ICONS.timer, 13)}<span>${timer}</span></span>` : '')
      + (subs ? `<span>${plural(subs, 'subagent')}</span>` : '')
      + (r.estimated ? '<span class="r-est" title="From the transcript. Install the Mallow plugin for exact status.">estimated</span>' : '');
    return `<li role="option" class="row" data-id="${esc(r.id)}" data-state="${esc(r.state)}" aria-selected="${sel}" tabindex="${tabbable ? 0 : -1}" aria-label="${esc(rowLabel(r, now))}"${restFirst ? ' data-rest-first' : ''}>`
      + `${portraitMarkup(this.v.furs.get(r.id))}${stateChip(r.state)}`
      + `<span class="r-l1"><span class="r-proj">${esc(baseName(r.project) || 'Session')}</span><span class="r-title">${esc(r.title)}</span></span>`
      + `<span class="r-l2">${esc(cap(activityText(r, now)))}</span>`
      + `<span class="r-m1">${m1}</span><span class="r-m2">${m2}</span></li>`;
  }

  onRowsKey(e) {
    const opts = [...this.el.rows.querySelectorAll('[role="option"]')];
    const i = opts.indexOf(document.activeElement);
    if (i < 0) return;
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.onSelect(opts[i].dataset.id); return; }
    const j = { ArrowDown: Math.min(opts.length - 1, i + 1), ArrowUp: Math.max(0, i - 1), Home: 0, End: opts.length - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    opts[j].focus();
    this.onSelect(opts[j].dataset.id);           // selection follows focus
  }

  drawDetail() {
    const { records, selected, now, furs } = this.v, d = this.el.detail;
    const r = records.find((x) => x.id === selected);
    if (!r) { d.hidden = true; this.keys.detail = ''; return; }
    d.hidden = false;
    const fur = furs.get(r.id), ctx = ctxInfo(r), cache = cacheInfo(r, now);
    const notes = (r.alerts || []).slice(0, NOTES_MAX), subs = r.subagents || [];
    const key = JSON.stringify([r.id, r.state, r.title, r.project, r.branch, r.model, r.estimated, activityText(r, now),
      ctx, cache.cold, cache.value === '-', r.ctxKnown, r.ctxWindow, subs.map((s) => [s.id, s.role, s.label]),
      notes.map((n) => n.id), r.alertCount, fur ?? -1, this.copied]);
    if (key === this.keys.detail) { this.tickDetail(cache); return; }
    this.keys.detail = key;
    const active = document.activeElement;
    const had = active && d.contains(active) ? (active.dataset.ack || active.id || 'detailTitle') : null;
    d.innerHTML = this.detailHTML(r, fur, ctx, cache, notes, subs, now);
    if (had) {                                    // keep the keyboard where it was, or on the next note
      const back = d.querySelector(`[data-ack="${CSS.escape(had)}"]`) || d.querySelector(`[id="${CSS.escape(had)}"]`)
        || d.querySelector('[data-ack]') || d.querySelector('#notesTitle') || d.querySelector('#detailTitle');
      if (back) back.focus();
    }
  }

  tickDetail(cache) {
    const d = this.el.detail;
    const v = d.querySelector('[data-cache-v]'), bar = d.querySelector('[data-cache-bar]'), n = d.querySelector('[data-cache-n]');
    if (v) v.textContent = cache.value;
    if (bar) bar.style.setProperty('--p', cache.share.toFixed(3));
    if (n) n.textContent = cache.note;
  }

  detailHTML(r, fur, ctx, cache, notes, subs, now) {
    const name = baseName(r.project) || 'Session';
    const meta = (r.branch ? `<span>Branch ${esc(r.branch)}</span>` : '')
      + (r.estimated ? '<span>Estimated from the transcript</span>' : '');
    const win = r.ctxKnown && r.ctxWindow ? `${kTok(r.ctxWindow)} token window` : 'Window not known yet';
    let h = `<header class="d-head">${portraitMarkup(fur, 'lg')}<div class="d-id"><h2 class="d-name" id="detailTitle" tabindex="-1">${esc(name)}</h2>`
      + `<p class="d-title">${esc(r.title)}</p>${meta ? `<p class="d-meta">${meta}</p>` : ''}</div>${stateChip(r.state)}</header>`;
    h += `<p class="d-activity" data-state="${esc(r.state)}">${activityIcon(r)}<span>${esc(cap(activityText(r, now)))}</span></p>`;
    h += '<div class="d-meters">'
      + `<div class="m${ctx.hot ? ' hot' : ''}"><div class="m-l"><span>Context</span><span class="m-v">${esc(ctx.value)}</span></div>`
      + `<div class="m-bar" aria-hidden="true"><i style="--p:${ctx.share.toFixed(3)}"></i></div><div class="m-n">${esc(ctx.note)}</div></div>`
      + `<div class="m${cache.cold ? ' cold' : ''}"><div class="m-l"><span>Cache</span><span class="m-v" data-cache-v>${esc(cache.value)}</span></div>`
      + `<div class="m-bar" aria-hidden="true"><i data-cache-bar style="--p:${cache.share.toFixed(3)}"></i></div><div class="m-n" data-cache-n>${esc(cache.note)}</div></div>`
      + `<div class="m"><div class="m-l"><span>Model</span></div><span class="m-v m-model">${esc(r.model || 'Not known yet')}</span><div class="m-n">${esc(win)}</div></div>`
      + '</div>';
    if (subs.length) {
      h += `<section class="d-sec"><h3>Subagents <span class="count">${subs.length}</span></h3><ul class="helpers">`
        + subs.slice(0, BABIES_SHOWN).map((s) => `<li>${babyThumb(fur)}<span class="h-role">${esc(ROLE_NAMES[s.role] || s.type || 'Helper')}</span><span class="h-label">${esc(s.label)}</span></li>`).join('')
        + `</ul>${subs.length > BABIES_SHOWN ? `<p class="d-more">and ${subs.length - BABIES_SHOWN} more</p>` : ''}</section>`;
    }
    if (r.alertCount) {
      const count = r.alertCount > notes.length ? `newest ${notes.length} of ${r.alertCount}` : String(r.alertCount);
      h += `<section class="d-sec"><h3 id="notesTitle" tabindex="-1">Notes <span class="count">${count}</span></h3><ul class="d-notes">`
        + notes.map((n) => `<li class="d-note"><span class="d-note-t">${esc(n.title)}</span><p>${esc(n.detail)}</p><button type="button" class="btn-s" data-ack="${esc(n.id)}" aria-label="Dismiss: ${esc(n.title)}">Dismiss</button></li>`).join('')
        + '</ul></section>';
    }
    if (r.estimated) {
      h += `<p class="d-est">Estimated from the transcript, so Mallow can't see permission prompts here. Install the Mallow plugin in Claude Code for exact status: <code>${esc(PLUGIN_LINE)}</code> <button type="button" class="btn-s" id="copyPlugin">${this.copied ? 'Copied' : 'Copy'}</button></p>`;
    }
    return h;
  }

  async copy() {
    try {
      await navigator.clipboard.writeText(PLUGIN_LINE);
    } catch (e) {
      this.announce("Couldn't copy. Select the line and copy it by hand");
      return;
    }
    this.copied = true;
    this.draw();
    this.announce('Copied the install line');
    setTimeout(() => { this.copied = false; this.draw(); }, 2000);
  }

  /** Say something through the polite live region; messages within 0.8 s are read together. */
  announce(text) {
    this.said.push(text);
    clearTimeout(this.sayTimer);
    this.sayTimer = setTimeout(() => {
      const msg = `${this.said.join('. ')}.`;
      this.said = [];
      this.el.announcer.textContent = '';
      setTimeout(() => { this.el.announcer.textContent = msg; }, 50);   // cleared first, so a repeat is read again
    }, 800);
  }
}
