/* The History tab: Mallow 1.0's report of past sessions, moved here as it was (phase 4 redesigns it), minus the
   per-session mood face (spec 6.2's cut list). Two 1.0 bugs fixed on the way: one progress timer at a time, and
   the date range isn't switched to "All" while history is still being read. */
// Stopgap until the History tab is rewritten (batch C): the old whole-report call is gone.
const getReport = async () => ({ sessions: [], building: false, generated: new Date().toISOString() });
import { esc, baseName as base, kTok } from './logic.js';
import { icon } from './art.js';

const $ = (s) => document.querySelector(s);
const pct = (x) => `${Math.round(x * 100)}%`;
const fmtU = (u) => (u >= 1e6 ? `${(u / 1e6).toFixed(1)}M` : u >= 1e3 ? `${Math.round(u / 1e3)}k` : String(Math.round(u)));
const fmtDate = (s) => (s ? new Date(s).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '');
const fmtDay = (s) => (s ? new Date(s).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '');
const fmtDur = (m) => (m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`);
const KIND_ICON = { 'Cold cache': 'other', 'Big tool result': 'read', 'Re-read file': 'read', 'Heavy start': 'plan', 'Long session': 'think', 'Subagent heavy': 'agent' };
const PAGE = 25;

function thrift(hit, wr) { return Math.max(0, Math.min(100, Math.round(100 * (0.7 * Math.min(hit / 0.9, 1) + 0.3 * Math.max(0, 1 - wr * 3))))); }
function prettyModel(m) { return m.replace(/^claude-/, '').replace(/(\d+)-(\d+)/g, '$1.$2').split('-').map((w) => (/^[a-z]+$/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' '); }
function chipFor(w) { return w === 'claude' ? '<span class="chip claude">Claude can fix</span>' : w === 'you' ? '<span class="chip you">Your habit</span>' : w === 'info' ? '<span class="chip info">fyi</span>' : ''; }

function findingHTML(f, s, clickable) {
  const tag = clickable ? 'button' : 'div';
  return `<${tag} class="finding${clickable ? '' : ' static'}" ${clickable ? `data-sid="${esc(s.id)}" type="button"` : ''}>
    <span class="ico${f.who === 'claude' ? ' claude' : ''}">${icon(KIND_ICON[f.kind] || 'other', 24)}</span>
    <span class="main"><span class="k">${esc(f.kind)} ${chipFor(f.who)}</span><span class="d" style="display:block">${esc(f.detail)}</span><span class="f" style="display:block">${esc(f.fix)}</span>${clickable ? `<span class="in" style="display:block">in "${esc(s.title)}"</span>` : ''}</span>
    ${f.units ? `<span class="amt">${fmtU(f.units)}<small>units</small></span>` : ''}</${tag}>`;
}

function sessionHTML(s) {
  const t = s.tok, cw = (t.cw5 || 0) + (t.cw1h || 0);
  const extras = [`${s.prompts} prompt${s.prompts === 1 ? '' : 's'}`, `${s.calls} model calls`];
  if (s.subCalls) extras.push(`${s.subCalls} in subagents (${pct(s.subShare)} of usage)`);
  if (s.compactions) extras.push(`${s.compactions} compactions`);
  if (s.branch) extras.push(`branch ${s.branch}`);
  return `<details class="sess" id="s-${esc(s.id)}" data-sid="${esc(s.id)}"><summary>
    <span class="t">${esc(s.title)}</span><span class="mini">${fmtDate(s.end)}</span><span class="mini">${fmtDur(s.minutes)}</span>
    <span class="mini">${fmtU(s.cost)} units</span><span class="mini${s.hit < 0.7 ? ' bad' : ''}">cache ${pct(s.hit)}</span>
    ${s.findings.length ? `<span class="mini bad">${s.findings.length} flag${s.findings.length > 1 ? 's' : ''}</span>` : ''}</summary>
    <div class="sess-body"><div class="tiles">
      <div><span>Uncached in</span><b>${(t.in || 0).toLocaleString()}</b></div><div><span>Cache writes</span><b>${cw.toLocaleString()}</b></div>
      <div><span>Cache reads</span><b>${(t.cr || 0).toLocaleString()}</b></div><div><span>Output</span><b>${(t.out || 0).toLocaleString()}</b></div>
      <div><span>Peak context</span><b>${s.peak.toLocaleString()}</b></div><div><span>Start context</span><b>${s.baseline.toLocaleString()}</b></div></div>
    <div class="note">${esc(extras.join(' · '))}<br>Models: ${esc(s.models.map(([m, u]) => `${prettyModel(m)} ${pct(u)}`).join(', '))}${s.tools.length ? `<br>Tools: ${esc(s.tools.map(([n, c]) => `${n} ${c}`).join(', '))}` : ''}</div>
    ${s.findings.map((f) => findingHTML(f, s, false)).join('')}</div></details>`;
}

function brief(ss, scope) {
  const byP = {};
  ss.forEach((s) => { (byP[s.project] = byP[s.project] || []).push(s); });
  const parts = [];
  Object.entries(byP).forEach(([p, list]) => {
    const items = [];
    const bases = list.map((s) => s.baseline).filter(Boolean).sort((a, b) => a - b);
    const med = bases.length ? bases[Math.floor(bases.length / 2)] : 0;
    if (med >= 30000) items.push(`Sessions here start with about ${kTok(med)} tokens loaded before any work. Review CLAUDE.md and anything it imports, and cut what isn't needed in every session. Then list the MCP servers, plugins and skills this setup loads, and point out any this project doesn't use.`);
    const big = {};
    list.forEach((s) => s.findings.forEach((f) => {
      if (f.kind === 'Big tool result' && f.who === 'claude') {
        const key = `${f.tool}|${f.target}`;
        const e = big[key] = big[key] || { tool: f.tool, target: f.target || '(no target)', toks: 0, n: 0 };
        e.toks = Math.max(e.toks, f.toks); e.n += 1;
      }
    }));
    const groups = { Read: [], Bash: [], other: [] };
    Object.values(big).sort((a, b) => b.toks - a.toks).forEach((e) => groups[e.tool === 'Read' ? 'Read' : e.tool === 'Bash' ? 'Bash' : 'other'].push(e));
    const li = (e) => `   - ${e.tool === 'Read' || e.tool === 'Bash' ? '' : `${e.tool}: `}${e.target} (about ${kTok(e.toks)} tokens${e.n > 1 ? `, ${e.n} times` : ''})`;
    if (groups.Read.length) items.push(`These files were read in full and were large:\n${groups.Read.slice(0, 6).map(li).join('\n')}\n   Add a CLAUDE.md rule to read them by line range, and a few lines outlining what is in each so a full read is rarely needed. If one is this big because it does too much, suggest how to split it.`);
    if (groups.Bash.length) items.push(`These commands printed very long output:\n${groups.Bash.slice(0, 5).map(li).join('\n')}\n   Add a CLAUDE.md note on how to run each one quietly (a quiet flag, or piping through tail or grep), and use that form from now on.`);
    if (groups.other.length) items.push(`These tool calls returned large results:\n${groups.other.slice(0, 5).map(li).join('\n')}\n   Add guidance for narrowing them, like tighter search patterns or result limits.`);
    const rr = {};
    list.forEach((s) => s.findings.forEach((f) => { if (f.kind === 'Re-read file') rr[f.target] = Math.max(rr[f.target] || 0, f.count); }));
    const rre = Object.entries(rr).sort((a, b) => b[1] - a[1]).slice(0, 6);
    if (rre.length) items.push(`These files were re-read many times in one session:\n${rre.map(([t, n]) => `   - ${t} (${n} times)`).join('\n')}\n   Add a short summary of each to CLAUDE.md covering what lives where.`);
    const subs = list.filter((s) => s.findings.some((f) => f.kind === 'Subagent heavy')).length;
    if (subs) items.push(`Subagents used most of the usage in ${subs} session${subs > 1 ? 's' : ''}. Add a CLAUDE.md rule: use subagents for wide searches across many files, and handle quick lookups directly.`);
    if (!items.length) return;
    const d0 = fmtDay(list.map((s) => s.start).sort()[0]), ends = list.map((s) => s.end).sort(), d1 = fmtDay(ends[ends.length - 1]);
    const when = d0 === d1 ? `on ${d0}` : `from ${d0} to ${d1}`;
    parts.push(`## ${base(p)}\nPath: ${p}\nBased on ${list.length} Claude Code session${list.length > 1 ? 's' : ''} ${when}.\n\n${items.map((t, i) => `${i + 1}. ${t}`).join('\n\n')}`);
  });
  if (!parts.length) return `# Claude Code usage review\n\nNothing in ${scope} needs changes from Claude right now.\n`;
  return `# Claude Code usage review\n\nThese are patterns from my recent sessions that waste usage. Please make the changes below. Keep each new CLAUDE.md rule to one line, and show me the diff before committing.\n\n${parts.join('\n\n')}\n`;
}

export class History {
  constructor() {
    this.report = null;
    this.F = { range: '30', project: 'all', sort: 'new', q: '' };
    this.showAll = new Set();          // projects whose full session list is expanded
    this.started = false;
    this.timer = 0;                    // the one progress timer while history is being read
    this.briefText = '';
    this.briefName = '';
    this.searchTimer = 0;
    document.querySelectorAll('#range button').forEach((b) => b.addEventListener('click', () => { this.setRange(b.dataset.v); this.render(); }));
    $('#fProject').addEventListener('change', (e) => { this.F.project = e.target.value; this.render(); });
    $('#fSort').addEventListener('change', (e) => { this.F.sort = e.target.value; this.render(); });
    $('#fQ').addEventListener('input', (e) => {
      clearTimeout(this.searchTimer);
      this.searchTimer = setTimeout(() => { this.F.q = e.target.value.trim().toLowerCase(); this.render(); }, 200);
    });
    $('#sessions').addEventListener('click', (e) => {
      const b = e.target.closest('[data-more]');
      if (b) { this.showAll.add(b.dataset.more); this.render(); }
    });
    $('#report').addEventListener('click', (e) => {
      const ex = e.target.closest('[data-export]');
      if (ex) { this.openExport(ex.dataset.export); return; }
      const fd = e.target.closest('button.finding[data-sid]');
      if (!fd) return;
      const d = document.getElementById(`s-${fd.dataset.sid}`);
      if (d) { d.open = true; d.scrollIntoView({ block: 'start' }); d.classList.remove('flash'); void d.offsetWidth; d.classList.add('flash'); }
    });
    $('#exportAll').addEventListener('click', () => this.openExport(this.F.project === 'all' ? null : this.F.project));
    $('#expCopy').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(this.briefText); } catch (e) { const t = $('#expText'); t.select(); document.execCommand('copy'); }
      $('#expOk').textContent = 'Copied. Paste it into your project.';
    });
    $('#expDl').addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([this.briefText], { type: 'text/markdown' }));
      a.download = this.briefName;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      $('#expOk').textContent = `Saved ${this.briefName}`;
    });
    $('#expClose').addEventListener('click', () => $('#exp').close());
  }

  show() {
    if (this.started) return;
    this.started = true;
    this.load();
    setInterval(() => this.load(), 5 * 60 * 1000);
  }

  async load() {
    clearTimeout(this.timer);
    try {
      this.report = await getReport();
      const report = this.report;
      const projects = [...new Set(report.sessions.map((s) => s.project))].sort((a, b) => base(a).localeCompare(base(b)));
      const sel = $('#fProject'), cur = this.F.project;
      sel.innerHTML = `<option value="all">All projects</option>${projects.map((p) => `<option value="${esc(p)}">${esc(base(p))}</option>`).join('')}`;
      sel.value = projects.includes(cur) ? cur : 'all';
      const now = Date.parse(report.generated);
      if (!report.building && this.F.range === '30' && !report.sessions.some((s) => now - Date.parse(s.end) <= 30 * 864e5)) this.setRange('all');
      this.render();
      if (report.building) {
        const p = report.progress || {};
        if (p.total) $('#repLead').textContent = `Reading your session history: ${p.done.toLocaleString()} of ${p.total.toLocaleString()} files. Mallow saves what he reads, so this is quick next time.`;
        this.timer = setTimeout(() => this.load(), 3000);
      }
    } catch (e) {
      $('#repLead').textContent = 'Session history shows up here when Mallow is opened with its launcher.';
    }
  }

  filtered() {
    const report = this.report, F = this.F;
    if (!report) return [];
    const now = Date.parse(report.generated);
    return report.sessions.filter((s) => {
      if (F.range !== 'all' && now - Date.parse(s.end) > (+F.range) * 864e5) return false;
      if (F.project !== 'all' && s.project !== F.project) return false;
      if (F.q && !`${s.title} ${s.project} ${s.branch}`.toLowerCase().includes(F.q)) return false;
      return true;
    });
  }

  render() {
    const report = this.report, F = this.F;
    if (!report) return;
    const ss = this.filtered();
    let cost = 0, waste = 0, cr = 0, den = 0;
    ss.forEach((s) => { cost += s.cost; waste += s.waste; cr += s.tok.cr || 0; den += s.den; });
    const hit = den ? cr / den : 0, wr = cost ? waste / cost : 0, score = thrift(hit, wr);
    const label = F.range === 'all' ? 'all time' : `the last ${F.range} days`;
    const none = !report.sessions.length;
    $('#repLead').textContent = none ? `No Claude Code sessions yet. Mallow reads them from ${report.root || 'your .claude/projects folder'} as you use Claude Code.`
      : ss.length ? `${ss.length} session${ss.length === 1 ? '' : 's'} from ${label}. Usage is in relative units: cached reads are cheap, cache writes and output cost more, and bigger models multiply it.`
        : `No sessions from ${label}${F.q ? ' match your search' : ''}.`;
    $('#dialV').textContent = ss.length ? score : '-';
    $('#dialArc').setAttribute('stroke-dasharray', `${((ss.length ? score : 0) / 100) * 276.5} 277`);
    $('#fHit').textContent = ss.length ? pct(hit) : '-';
    $('#fUse').textContent = fmtU(cost);
    $('#fWaste').textContent = fmtU(waste);
    $('#fCount').textContent = ss.length;

    const all = [];
    ss.forEach((s) => s.findings.forEach((f) => all.push([f, s])));
    const top = all.filter(([f]) => f.units > 0).sort((x, y) => y[0].units - x[0].units).slice(0, 8);
    const kinds = {};
    all.forEach(([f]) => { kinds[f.kind] = (kinds[f.kind] || 0) + 1; });
    let h = top.length ? '' : `<div class="box-empty">${ss.length ? 'Nothing big to report here. Mallow approves.' : 'Nothing to show yet.'}</div>`;
    top.forEach(([f, s]) => { h += findingHTML(f, s, true); });
    const rest = Object.entries(kinds).filter(([k]) => !top.some(([f]) => f.kind === k));
    if (rest.length) h += `<p class="also">Also seen: ${rest.map(([k, n]) => `${esc(k.toLowerCase())} (${n})`).join(', ')}. Open a session for details.</p>`;
    $('#findings').innerHTML = h;

    const byP = {};
    ss.forEach((s) => { (byP[s.project] = byP[s.project] || []).push(s); });
    const order = Object.entries(byP).sort((x, y) => y[1].reduce((t, s) => t + s.cost, 0) - x[1].reduce((t, s) => t + s.cost, 0));
    const sorter = { new: (x, y) => Date.parse(y.end) - Date.parse(x.end), cost: (x, y) => y.cost - x.cost, waste: (x, y) => y.waste - x.waste }[F.sort];
    const narrowed = F.range !== 'all' || F.q || F.project !== 'all';
    h = order.length ? '' : `<div class="box-empty">${none ? 'Your sessions will be listed here.' : narrowed ? 'No sessions match. Try a wider range or clear the search.' : 'No sessions to show.'}</div>`;
    order.forEach(([p, list]) => {
      h += `<div class="proj"><div class="proj-head"><h3 title="${esc(p)}">${esc(base(p))}</h3><span class="mini">${fmtU(list.reduce((t, s) => t + s.cost, 0))} units</span><button type="button" class="btn small ghost" data-export="${esc(p)}">Export for Claude</button></div>`;
      const sorted = list.sort(sorter), shown = this.showAll.has(p) ? sorted : sorted.slice(0, PAGE);
      shown.forEach((s) => { h += sessionHTML(s); });
      if (shown.length < sorted.length) h += `<button type="button" class="btn small ghost more" data-more="${esc(p)}">Show all ${sorted.length} sessions</button>`;
      h += '</div>';
    });
    const open = new Set([...document.querySelectorAll('details.sess[open]')].map((d) => d.dataset.sid));   // keep open ones open
    $('#sessions').innerHTML = h;
    document.querySelectorAll('details.sess').forEach((d) => { if (open.has(d.dataset.sid)) d.open = true; });
  }

  setRange(v) {
    this.F.range = v;
    document.querySelectorAll('#range button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v)));
  }

  openExport(project) {
    const F = this.F;
    const ss = project ? this.filtered().filter((s) => s.project === project) : this.filtered();
    const scope = project ? base(project) : (F.project === 'all' ? 'all projects' : base(F.project));
    this.briefText = brief(ss, scope);
    this.briefName = `claude-usage-brief-${(project ? base(project) : F.project === 'all' ? 'all' : base(F.project)).replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.md`;
    $('#expScope').textContent = `${scope} · ${ss.length} session${ss.length === 1 ? '' : 's'} · only fixes Claude can make`;
    $('#expText').value = this.briefText;
    $('#expOk').textContent = '';
    $('#exp').showModal();
  }
}
