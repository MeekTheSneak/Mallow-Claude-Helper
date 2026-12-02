/* The Settings tab: the Mallow plugin's status and install line, look and sound, the notifications switch, Claude
   Code's switches and start-up option, the old trims hook retry, and what this copy of Mallow is. */
import { getSettings, postSettings, retryTrims } from './api.js';
import { esc, plural } from './logic.js';
import { icon } from './art.js';
import { switchShape, needsRebuild } from './settingsLogic.js';
import { prefs, OUTFITS, OUTFIT_NAMES } from './prefs.js';

const $ = (s) => document.querySelector(s);
const SAVED = 'Saved. It applies to Claude Code sessions you start from now on, and your old setting is kept so switching it off puts it back.';
const UNREACHABLE = "Mallow isn't reachable, so nothing changed. Is his window still open?";
const REFRESH_MS = 30000;

/** "3 hours ago" for a past epoch in seconds. */
export function heardAgo(lastSeen, nowSec) {
  const s = Math.max(0, nowSec - lastSeen);
  const m = Math.round(s / 60), h = Math.round(s / 3600), d = Math.round(s / 86400);
  if (s < 90) return 'just now';
  if (m < 60) return `${plural(m, 'minute')} ago`;
  if (h < 24) return `${plural(h, 'hour')} ago`;
  return `${plural(d, 'day')} ago`;
}

export class Settings {
  constructor({ onTheme, onHat, onSound }) {
    this.state = null;
    this.timer = 0;
    this.shape = null;
    $('#outfit').innerHTML = OUTFITS.map((o) => `<option value="${o}">${esc(OUTFIT_NAMES[o])}</option>`).join('');
    document.querySelectorAll('#themes button').forEach((b) => b.addEventListener('click', () => { onTheme(b.dataset.pick); this.renderLook(); }));
    $('#outfit').addEventListener('change', (e) => onHat(e.target.value));
    $('#sound').addEventListener('change', (e) => onSound(e.target.checked));
    $('#notify').addEventListener('change', (e) => this.setNotify(e.target));
    $('#hStartup').addEventListener('change', (e) => this.call({ action: 'startup', enabled: e.target.checked }));
    $('#hTune').addEventListener('change', async (e) => {
      const t = e.target;
      if (!t.dataset.tune) return;
      const r = await this.call({ action: 'switch', id: t.dataset.tune, enabled: t.checked });
      const msg = $('#tMsg');
      msg.hidden = false;
      msg.textContent = !r ? UNREACHABLE : r.ok ? SAVED : r.message;
    });
    $('#pluginCopy').addEventListener('click', () => this.copyLine());
    $('#trimsRetry').addEventListener('click', () => this.retry());
    this.renderLook();
  }

  /** Fetches the state now, and again every 30 s while this tab is the one showing. */
  show() {
    this.call();
    if (!this.timer) this.timer = setInterval(() => { if (!$('#panel-settings').hidden) this.call(); }, REFRESH_MS);
  }

  async call(body) {
    try {
      this.state = await (body ? postSettings(body) : getSettings());
      this.render();
      return this.state;
    } catch (e) {
      return null;
    }
  }

  async setNotify(box) {
    const r = await this.call({ action: 'notify', enabled: box.checked });
    const msg = $('#notifyMsg');
    msg.hidden = false;
    if (!r) { box.checked = !box.checked; msg.textContent = UNREACHABLE; return; }
    msg.textContent = !r.ok ? r.message : r.notify ? "On. Mallow tells you through your computer's notifications." : 'Off.';
  }

  async copyLine() {
    const line = (this.state && this.state.plugin && this.state.plugin.installLine) || $('#pluginLine').textContent;
    const btn = $('#pluginCopy');
    try { await navigator.clipboard.writeText(line); } catch (e) {
      const r = document.createRange();
      r.selectNodeContents($('#pluginLine'));
      const sel = getSelection();
      sel.removeAllRanges(); sel.addRange(r);
      document.execCommand('copy');
    }
    btn.textContent = 'Copied';
    clearTimeout(this.copyTimer);
    this.copyTimer = setTimeout(() => { btn.textContent = 'Copy'; }, 2000);
  }

  async retry() {
    const btn = $('#trimsRetry');
    btn.disabled = true;
    const msg = $('#trimsMsg');
    try {
      const r = await retryTrims();
      this.state = r;
      msg.hidden = false;
      const backup = r.trims && r.trims.backup;
      msg.textContent = r.ok ? `Removed.${backup ? ` A backup of your settings is in ${backup}` : ''}` : r.message;
      this.render();
      if (r.ok) { $('#trimsBlock').hidden = false; $('#trimsText').textContent = 'The old trims hook is gone from your Claude Code settings.'; }
    } catch (e) {
      msg.hidden = false;
      msg.textContent = UNREACHABLE;
    }
    btn.disabled = false;
  }

  render() {
    const s = this.state;
    if (!s) return;
    this.renderPlugin(s.plugin || { state: 'missing' });
    const list = s.switches || [];
    if (needsRebuild(this.shape, list)) {        // rebuilt only when the list itself changed, so keyboard focus stays on its switch
      this.shape = switchShape(list);
      $('#hTune').innerHTML = list.map((t) => `<li><div class="what"><label for="tune-${esc(t.id)}"><b>${esc(t.title)}${t.recommended ? '<span class="rec">recommended</span>' : ''}</b><span>${esc(t.desc)}</span></label></div>`
        + `<label class="switch"><input type="checkbox" id="tune-${esc(t.id)}" data-tune="${esc(t.id)}"><i></i></label></li>`).join('');
    }
    for (const t of list) {
      const box = document.getElementById(`tune-${t.id}`);
      if (box) box.checked = !!t.on;
    }
    $('#hStartup').checked = !!s.startup;
    $('#startupRow').hidden = !String(s.platform).startsWith('win');
    $('#notify').checked = !!s.notify;

    const tr = s.trims || {};
    const block = $('#trimsBlock');
    if (tr.needsRetry) {
      block.hidden = false;
      $('#trimsRetry').hidden = false;
      $('#trimsText').textContent = `Mallow couldn't remove his old trims hook from your Claude Code settings (${s.settingsPath || 'settings.json'}). Fix the file if it has an error, then try again.`;
    } else if ($('#trimsMsg').hidden) {
      block.hidden = true;
      $('#trimsRetry').hidden = true;
    } else {
      $('#trimsRetry').hidden = true;
    }
    const a = s.about || {};
    $('#aVersion').textContent = a.version || '-';
    $('#aDir').textContent = a.dataDir || '-';
    $('#aPrices').innerHTML = a.pricingUrl
      ? `Prices checked ${esc(a.pricingChecked)}, from <a href="${esc(a.pricingUrl)}" target="_blank" rel="noopener noreferrer">Anthropic's pricing page</a>`
      : `Prices checked ${esc(a.pricingChecked || '-')}`;
    document.documentElement.dataset.settingsReady = '1';
  }

  renderPlugin(p) {
    const box = $('#pluginStatus');
    box.dataset.state = p.state;
    const chip = $('#pluginChip');
    const ok = p.state !== 'missing';
    chip.dataset.state = p.state === 'live' ? 'working' : p.state === 'installed' ? 'idle' : 'needs_ok';
    chip.innerHTML = ok ? `${icon('check', 14, 'currentColor')}Installed: live status is exact`
      : `${icon('note', 14, 'currentColor')}Not installed: install it for exact status and plan limits`;
    const now = Date.now() / 1000;
    $('#pluginSub').textContent = p.state === 'live' ? `${plural(p.liveSessions || 0, 'session')} ${p.liveSessions === 1 ? 'is' : 'are'} reporting now`
      : p.state === 'installed' ? `Last heard from the plugin ${p.lastSeen ? heardAgo(p.lastSeen, now) : `within ${plural(p.days || 7, 'day')}`}`
        : 'Mallow still shows your sessions from their transcripts. It just can\'t see permission prompts or plan limits without the plugin.';
    $('#pluginInstall').hidden = ok;
    if (!ok) {
      $('#pluginLine').textContent = p.installLine || '';
      $('#shellLine').textContent = p.shellLine || '';
    }
  }

  renderLook() {
    document.querySelectorAll('#themes button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.pick === prefs.theme)));
    $('#outfit').value = prefs.hat;
    $('#sound').checked = !!prefs.sound;
  }
}
