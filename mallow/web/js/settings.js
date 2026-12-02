/* The Settings tab: look and sound, the notifications switch (spec 6.4), and Mallow 1.0's Claude Code switches
   and start-up option, moved here. Phase 4 redesigns this tab. */
import { getSettings, postSettings } from './api.js';
import { esc } from './logic.js';
import { prefs, OUTFITS, OUTFIT_NAMES } from './prefs.js';

const $ = (s) => document.querySelector(s);
const SAVED = 'Saved. It applies to Claude Code sessions you start from now on, and your old setting is kept so switching it off puts it back.';
const UNREACHABLE = "Mallow isn't reachable, so nothing changed. Is his window still open?";

export class Settings {
  constructor({ onTheme, onHat, onSound }) {
    this.state = null;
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
    this.renderLook();
  }

  show() { this.call(); }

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

  render() {
    const s = this.state;
    if (!s) return;
    $('#hTune').innerHTML = (s.switches || []).map((t) => `<li><div class="what"><b>${esc(t.title)}${t.recommended ? '<span class="rec">recommended</span>' : ''}</b><span>${esc(t.desc)}</span></div>`
      + `<label class="switch"><input type="checkbox" data-tune="${esc(t.id)}" ${t.on ? 'checked' : ''} aria-label="${esc(t.title)}"><i></i></label></li>`).join('');
    $('#hStartup').checked = !!s.startup;
    $('#startupRow').hidden = !String(s.platform).startsWith('win');
    $('#notify').checked = !!s.notify;
  }

  renderLook() {
    document.querySelectorAll('#themes button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.pick === prefs.theme)));
    $('#outfit').value = prefs.hat;
    $('#sound').checked = !!prefs.sound;
  }
}
