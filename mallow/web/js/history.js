/* The History tab: what past Claude Code sessions would cost at API prices, the plan-limit chart, the top findings,
   projects with their sessions, a session's detail, and the brief to give Claude. The app does the counting; this
   file asks for slices (range, project, search, sort, page) and draws them. */
import { getHistorySummary, getHistorySessions, getHistorySession, getHistoryExport, getLimits } from './api.js';
import { esc, plural, kTok } from './logic.js';
import { icon } from './art.js';
import {
  fmtUsd, pct, fmtDur, fmtDate, costNote, progressText, firstRunNote, leadText, findingView, kindIcon,
  sessionRowView, limitsLead,
} from './historyLogic.js';
import { drawChart, dayLabel } from './chart.js';

const $ = (s) => document.querySelector(s);
const PAGE = 25;
const LOAD_ERROR = "Mallow couldn't load your history. Open Mallow with its launcher, then reload.";
const findingAmt = (f) => (f.usd !== null && f.usd !== undefined ? `${fmtUsd(f.usd)} API-equivalent`
  : (f.tokens ? `${kTok(f.tokens)} tokens` : (f.count ? plural(f.count, 'read') : '')));
const prettyModel = (m) => m.replace(/^claude-/, '').replace(/(\d+)-(\d+)/g, '$1.$2').split('-').map((w) => (/^[a-z]+$/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' ');

export class History {
  constructor() {
    this.F = { range: '30', project: 'all', sort: 'new', q: '' };     // in memory only
    this.started = false;
    this.visible = false;
    this.timer = 0;              // the one poll timer while the index builds
    this.searchTimer = 0;
    this.summary = null;
    this.limits = null;
    this.gen = 0;                // bumped by every reload, so a slow answer for an old filter is dropped
    this.pages = new Map();      // project path -> { items, total, loaded }
    this.opener = null;
    this.exportText = '';
    this.exportName = '';
    this.bind();
  }

  bind() {
    document.querySelectorAll('#range button').forEach((b) => b.addEventListener('click', () => { this.setRange(b.dataset.v); this.reload(); }));
    $('#fProject').addEventListener('change', (e) => { this.F.project = e.target.value; this.reload(); });
    $('#fSort').addEventListener('change', (e) => { this.F.sort = e.target.value; this.pages.clear(); this.loadOpenProjects(this.gen); });
    $('#fQ').addEventListener('input', (e) => {
      clearTimeout(this.searchTimer);
      this.searchTimer = setTimeout(() => { this.F.q = e.target.value.trim(); this.reload(); }, 200);
    });
    $('#exportAll').addEventListener('click', (e) => this.openExport(this.F.project === 'all' ? null : this.F.project, e.currentTarget));
    $('#openSettings').addEventListener('click', () => $('#tab-settings').click());
    $('#findings').addEventListener('click', (e) => {
      const b = e.target.closest('[data-sid]');
      if (b) this.openSession(b.dataset.sid, b);
    });
    const projects = $('#projects');
    projects.addEventListener('click', (e) => {
      const ex = e.target.closest('[data-export]');
      if (ex) { e.preventDefault(); this.openExport(ex.dataset.export, ex); return; }
      const more = e.target.closest('[data-more]');
      if (more) { this.showAll(more.dataset.more, more); return; }
      const d = e.target.closest('[data-sid]');
      if (d) this.openSession(d.dataset.sid, d);
    });
    projects.addEventListener('toggle', (e) => {
      const det = e.target;
      if (det.matches && det.matches('details.proj') && det.open && !this.pages.has(det.dataset.path)) this.loadProject(det, this.gen);
    }, true);
    $('#sdClose').addEventListener('click', () => $('#sessionDlg').close());
    $('#sessionDlg').addEventListener('close', () => this.restoreFocus());
    $('#exp').addEventListener('close', () => this.restoreFocus());
    $('#expClose').addEventListener('click', () => $('#exp').close());
    $('#expCopy').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(this.exportText); } catch (e) { const t = $('#expText'); t.select(); document.execCommand('copy'); }
      $('#expOk').textContent = 'Copied. Paste it into your project.';
    });
    $('#expDl').addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([this.exportText], { type: 'text/markdown' }));
      a.download = this.exportName;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      $('#expOk').textContent = `Saved ${this.exportName}`;
    });
    if (typeof ResizeObserver !== 'undefined') {
      let w = 0;
      new ResizeObserver(() => {
        const now = $('#chartWrap').clientWidth;
        if (now && Math.abs(now - w) > 2 && this.limits) { w = now; this.drawLimits(); }
      }).observe($('#chartWrap'));
    }
  }

  setRange(v) {
    this.F.range = v;
    document.querySelectorAll('#range button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v)));
  }

  /** The first call loads; each later one refreshes, so the tab is current when you come back to it. */
  show() {
    this.visible = true;
    if (!this.started) {
      this.started = true;
      this.reload();
      setInterval(() => { if ($('#panel-history') && !$('#panel-history').hidden) this.reload(true); }, 5 * 60 * 1000);
    }
  }

  filters() { return { range: this.F.range, project: this.F.project, q: this.F.q }; }

  async reload(quiet = false) {
    clearTimeout(this.timer);
    const gen = ++this.gen;
    if (!quiet) this.pages.clear();
    try {
      const [summary, limits] = await Promise.all([getHistorySummary(this.filters()), getLimits(this.F.range).catch(() => null)]);
      if (gen !== this.gen) return;
      this.summary = summary;
      this.limits = limits;
      this.error(false);
      this.drawSummary();
      this.drawLimits();
      if (quiet) this.pages.clear();
      await this.drawProjects(gen);
      if (gen !== this.gen) return;
      document.documentElement.dataset.historyReady = '1';
      if (summary.building) this.timer = setTimeout(() => this.poll(), 2000);
    } catch (e) {
      if (gen !== this.gen) return;
      this.error(true);
      document.documentElement.dataset.historyReady = '1';
    }
  }

  /** While the index builds: refresh the summary only (cheap), until it settles. */
  async poll() {
    const gen = this.gen;
    try {
      const summary = await getHistorySummary(this.filters());
      if (gen !== this.gen) return;
      this.summary = summary;
      this.drawSummary();
      if (summary.building) this.timer = setTimeout(() => this.poll(), 2000);
      else this.reload(true);
    } catch (e) {
      if (gen === this.gen) this.timer = setTimeout(() => this.poll(), 4000);
    }
  }

  error(on) {
    const e = $('#hError');
    e.hidden = !on;
    e.textContent = on ? LOAD_ERROR : '';
    if (on) $('#repLead').textContent = '';
  }

  drawSummary() {
    const s = this.summary;
    const t = s.totals || {};
    $('#repLead').textContent = leadText(s);
    const prog = [progressText(s), firstRunNote(s)].filter(Boolean);
    const box = $('#hProgress');
    box.hidden = !prog.length;
    box.innerHTML = prog.map((x) => `<span>${esc(x)}</span>`).join('');
    $('#tSessions').textContent = String(t.sessions ?? 0);
    $('#tUsd').textContent = t.sessions ? fmtUsd(t.usd, t.unpricedSessions > 0) : '-';
    $('#tHit').textContent = t.sessions ? pct(t.hit) : '-';
    $('#costNote').textContent = s.empty ? '' : costNote(t, s.pricing);

    const sel = $('#fProject');
    const projects = s.projects || [];
    sel.innerHTML = `<option value="all">All projects</option>${projects.map((p) => `<option value="${esc(p.path)}">${esc(p.name)}</option>`).join('')}`;
    if (this.F.project !== 'all' && !projects.some((p) => p.path === this.F.project)) this.F.project = 'all';
    sel.value = this.F.project;

    const f = $('#findings');
    const list = s.findings || [];
    f.innerHTML = list.length ? list.map((x) => this.findingHTML(x)).join('')
      : `<p class="box-empty">${s.empty ? 'Nothing to show yet.' : 'Nothing big to report in this range.'}</p>`;
  }

  findingHTML(x) {
    const v = findingView(x);
    const money = x.usd !== null && x.usd !== undefined;
    const amt = money ? v.amount : (x.tokens ? `${kTok(x.tokens)} tokens` : (x.count ? plural(x.count, 'read') : ''));
    return `<article class="finding"><span class="f-ico">${icon(kindIcon(x.kind), 22, 'currentColor')}</span>
      <div class="f-main"><h3 class="f-k">${esc(v.title)}</h3><p class="f-d">${esc(v.detail)}</p><p class="f-fix">${esc(v.fix)}</p>
        <p class="f-where">${esc(v.in)}${v.more ? ` <span>${esc(v.more)}</span>` : ''}</p></div>
      <div class="f-side">${amt ? `<span class="f-amt">${esc(amt)}</span>` : ''}${money ? '<span class="f-cap">API-equivalent</span>' : ''}
        <button type="button" class="btn-s" data-sid="${esc(x.sid)}" aria-label="Open session: ${esc(x.title)}">Open session</button></div></article>`;
  }

  /* ---------------------------------------------------------------- plan limits */
  drawLimits() {
    const lim = this.limits;
    const days = (lim && lim.days) || [];
    const has = days.some((d) => typeof d.fiveHour === 'number' || typeof d.sevenDay === 'number');
    const svg = $('#limitChart');
    $('#limitEmpty').hidden = has;
    $('#limitEmptyText').textContent = limitsLead(has ? { samples: 1 } : { samples: 0 });
    svg.toggleAttribute('hidden', !has);
    $('#limTable').hidden = !has;
    $('#limTip').hidden = true;
    $('#chartWrap').hidden = !has;
    $('#limSummary').textContent = has ? this.limitSummary(days) : '';
    if (!has) { svg.replaceChildren(); $('#limRows').replaceChildren(); return; }
    drawChart(svg, $('#limTip'), days, { width: $('#chartWrap').clientWidth });
    $('#limRows').innerHTML = [...days].reverse().map((d) => {
      const c = (v) => (typeof v === 'number' ? `${Math.round(v)}%` : 'no reading');
      return `<tr><th scope="row">${esc(dayLabel({ day: d.day }).replace(': no reading', ''))}</th><td>${c(d.fiveHour)}</td><td>${c(d.sevenDay)}</td></tr>`;
    }).join('');
  }

  limitSummary(days) {
    const top = (k) => days.reduce((b, d) => (typeof d[k] === 'number' && (!b || d[k] > b[k]) ? d : b), null);
    const a = top('fiveHour'), w = top('sevenDay');
    const on = (d) => dayLabel({ day: d.day }).replace(': no reading', '');
    const out = [];
    if (a) out.push(`Highest 5-hour use was ${Math.round(a.fiveHour)}% on ${on(a)}`);
    if (w) out.push(`highest weekly use was ${Math.round(w.sevenDay)}% on ${on(w)}`);
    const s = out.join(', ');
    return s ? `${s[0].toUpperCase()}${s.slice(1)}.` : '';
  }

  /* ---------------------------------------------------------------- projects and their sessions */
  async drawProjects(gen) {
    const rows = this.summary.projects || [];
    const box = $('#projects');
    if (!rows.length) {
      box.innerHTML = `<p class="box-empty">${this.summary.empty ? 'Your sessions will be listed here.' : 'No sessions match. Try a wider range or clear the search.'}</p>`;
      return;
    }
    const openFirst = this.F.project !== 'all' ? rows.filter((p) => p.path === this.F.project) : rows.slice(0, 3);
    const openSet = new Set(openFirst.map((p) => p.path));
    box.innerHTML = rows.map((p) => {
      const unp = p.unpriced > 0;
      return `<details class="proj" data-path="${esc(p.path)}"${openSet.has(p.path) ? ' open' : ''}>
        <summary><span class="p-name" title="${esc(p.path)}">${esc(p.name)}</span>
          <span class="p-fig"><b>${esc(fmtUsd(p.usd, unp && p.usd > 0))}</b> API-equivalent</span>
          <span class="p-fig">${esc(plural(p.sessions, 'session'))}</span>
          <button type="button" class="btn-s" data-export="${esc(p.path)}" aria-label="Export for Claude: ${esc(p.name)}">Export for Claude</button></summary>
        <div class="p-body"><div class="p-rows" data-rows></div></div></details>`;
    }).join('');
    await this.loadOpenProjects(gen);
  }

  async loadOpenProjects(gen) {
    const open = [...document.querySelectorAll('#projects details.proj[open]')];
    await Promise.all(open.map((d) => this.loadProject(d, gen)));
  }

  async loadProject(det, gen, offset = 0, limit = PAGE) {
    const path = det.dataset.path;
    const rowsEl = det.querySelector('[data-rows]');
    try {
      const r = await getHistorySessions({ ...this.filters(), project: path, sort: this.F.sort, offset, limit });
      if (gen !== this.gen) return;
      const prev = offset ? this.pages.get(path) : null;
      const items = prev ? prev.items.concat(r.items) : r.items;
      this.pages.set(path, { items, total: r.total });
      this.drawRows(rowsEl, path, items, r.total);
    } catch (e) {
      if (gen === this.gen) rowsEl.innerHTML = `<p class="box-empty">${esc(LOAD_ERROR)}</p>`;
    }
  }

  drawRows(rowsEl, path, items, total) {
    rowsEl.innerHTML = items.map((it) => {
      const v = sessionRowView(it);
      return `<div class="sess-row"><span class="sr-t" title="${esc(it.title)}">${esc(v.title)}</span>
        <span class="sr-m"><span>${esc(v.when)}</span><span>${esc(v.dur)}</span><span class="sr-usd">${esc(v.usd)}<span class="vh"> API-equivalent cost</span></span>
        <span${v.hitBad ? ' class="bad"' : ''}>cache ${esc(v.hit)}</span>${v.flags ? `<span class="bad">${esc(v.flags)}</span>` : ''}</span>
        <button type="button" class="btn-s" data-sid="${esc(it.id)}" aria-label="Details: ${esc(it.title)}">Details</button></div>`;
    }).join('') + (items.length < total ? `<button type="button" class="rows-more" data-more="${esc(path)}">Show all ${total} sessions</button>` : '');
  }

  async showAll(path, btn) {
    const det = btn.closest('details.proj');
    const have = (this.pages.get(path) || { items: [] }).items.length;
    btn.disabled = true;
    btn.textContent = 'Loading';
    await this.loadProject(det, this.gen, have, 100);
    while (true) {
      const p = this.pages.get(path);
      if (!p || p.items.length >= p.total) break;
      await this.loadProject(det, this.gen, p.items.length, 100);
    }
  }

  /* ---------------------------------------------------------------- dialogs */
  restoreFocus() {
    const o = this.opener;
    this.opener = null;
    if (o && o.isConnected) o.focus();
  }

  async openSession(id, opener) {
    this.opener = opener;
    const gen = (this.openGen = (this.openGen || 0) + 1);
    const dlg = $('#sessionDlg');
    $('#sdTitle').textContent = 'Session';
    $('#sdBody').innerHTML = '<p class="h-note">Loading.</p>';
    dlg.showModal();
    $('#sdTitle').focus();
    try {
      const { session: s } = await getHistorySession(id);
      if (gen !== this.openGen) return;
      $('#sdTitle').textContent = s.title;
      $('#sdBody').innerHTML = this.sessionHTML(s);
    } catch (e) {
      if (gen === this.openGen) $('#sdBody').innerHTML = `<p class="h-error">${esc(LOAD_ERROR)}</p>`;
    }
  }

  sessionHTML(s) {
    const t = s.tok || {};
    const cw = (t.cw5 || 0) + (t.cw1h || 0);
    const tile = (l, v) => `<div class="m"><div class="m-l">${l}</div><div class="m-v">${(v || 0).toLocaleString('en-US')}</div></div>`;
    const bits = [plural(s.prompts || 0, 'prompt'), `${(s.calls || 0).toLocaleString('en-US')} model calls`, fmtDur(s.minutes)];
    if (s.subCalls) bits.push(`${s.subCalls} in subagents (${pct(s.subShare)} of usage)`);
    if (s.compactions) bits.push(plural(s.compactions, 'compaction'));
    const money = s.usd === null || s.usd === undefined ? 'No price for this model, so no dollar figure' : `${fmtUsd(s.usd, s.unpriced)} API-equivalent cost`;
    const where = [esc(s.project)].concat(s.branch ? [`branch ${esc(s.branch)}`] : []).join(', ');
    return `<p class="h-note">${where}</p><p class="sd-line">${esc(fmtDate(s.end))}: ${esc(money)}, cache hits ${pct(s.hit)}</p>
      <div class="sd-tiles">${tile('Uncached input', t.in)}${tile('Cache writes', cw)}${tile('Cache reads', t.cr)}${tile('Output', t.out)}${tile('Peak context', s.peak)}${tile('Start context', s.baseline)}</div>
      <p class="h-note">${esc(bits.join(', '))}</p>
      ${(s.models || []).length ? `<p class="h-note"><b>Models</b> ${esc(s.models.map(([m, u]) => `${prettyModel(m)} ${pct(u)}`).join(', '))}</p>` : ''}
      ${(s.tools || []).length ? `<p class="h-note"><b>Tools</b> ${esc(s.tools.map(([n, c]) => `${n} ${c}`).join(', '))}</p>` : ''}
      ${(s.findings || []).length ? `<h4 class="sd-h">Findings</h4>${s.findings.map((f) => `<div class="sd-find"><b>${esc(f.kind)}</b> ${findingAmt(f) ? `<span class="f-amt-s">${esc(findingAmt(f))}</span>` : ''}<p class="f-d">${esc(f.detail)}</p><p class="f-fix">${esc(f.fix)}</p></div>`).join('')}` : ''}`;
  }

  async openExport(project, opener) {
    this.opener = opener;
    const dlg = $('#exp');
    $('#expScope').textContent = 'Preparing the brief.';
    $('#expText').value = '';
    $('#expOk').textContent = '';
    dlg.showModal();
    $('#expTitle').focus();
    try {
      const r = await getHistoryExport({ ...this.filters(), project: project || 'all' });
      this.exportText = r.text;
      this.exportName = r.name;
      $('#expScope').textContent = `${r.scope}, ${plural(r.sessions, 'session')}, only fixes Claude can make`;
      $('#expText').value = r.text;
    } catch (e) {
      $('#expScope').textContent = LOAD_ERROR;
    }
  }
}
