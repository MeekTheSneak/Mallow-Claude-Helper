/* Mallow's window: tabs, the poll loop, the one-time notice, the theme, and what the page tells the app about
   itself. Task 7 adds the rows and the detail; Task 8 the room's hamsters. */
import * as api from './api.js';
import { prefs, setPref } from './prefs.js';
import { effectiveTheme, plural } from './logic.js';
import { loadSprites } from './art.js';
import { roomMarkup, wheelMarkup } from './rooms.js';
import { History } from './history.js';
import { Settings } from './settings.js';

const $ = (s) => document.querySelector(s);
const html = document.documentElement;
const app = { seq: null, offset: 0, records: [], selected: null, acked: new Set(), theme: null };

/* keyboard use turns transitions off (design-craft motion rule) */
addEventListener('keydown', () => { html.dataset.input = 'keyboard'; });
addEventListener('pointerdown', () => { delete html.dataset.input; });

function applyTheme() {
  const t = effectiveTheme(prefs.theme);
  html.dataset.theme = t;
  if (t === app.theme) return;
  app.theme = t;
  $('#roomArt').innerHTML = roomMarkup(t);
  $('#wheelLayer').innerHTML = wheelMarkup(t);
}

/* the one-time notice (spec 8.1); "Got it" hides it even if a poll in flight still lists it */
function renderNotice(list) {
  const n = list.find((x) => !app.acked.has(x.id));
  const box = $('#notice');
  box.hidden = !n;
  if (n && box.dataset.id !== n.id) { box.dataset.id = n.id; $('#noticeText').textContent = n.text; }
}
$('#noticeOk').addEventListener('click', () => {
  const id = $('#notice').dataset.id;
  if (!id) return;
  app.acked.add(id);
  $('#notice').hidden = true;
  api.ackNotice(id).catch(() => {});
});

function onLive(data) {
  app.offset = data.now - Date.now() / 1000;
  app.seq = data.seq;
  app.records = data.records || [];
  $('#summary').dataset.tone = 'idle';
  $('#summaryText').textContent = app.records.length ? plural(app.records.length, 'live session') : 'No sessions right now';
  renderNotice(data.notices || []);
}

function offline() {
  $('#summary').dataset.tone = 'offline';
  $('#summaryText').textContent = location.protocol === 'file:' ? 'Open Mallow with its launcher' : 'Not connected to Mallow';
}

async function poll() {
  try {
    onLive(await api.getLive(app.seq ?? 0));
    html.dataset.ready = '1';
  } catch (e) {
    console.error(e);
    offline();
  }
}
async function loop() { await poll(); setTimeout(loop, 1000); }        // one request at a time

/* the app decides notifications (spec 6.4), so it needs to know what the window shows */
let viewKey = '';
const inFront = () => document.visibilityState === 'visible' && document.hasFocus();
function sendView(force = false) {
  const key = `${app.selected}|${inFront()}`;
  if (!force && key === viewKey) return;
  viewKey = key;
  api.sendView(app.selected, inFront()).catch(() => { viewKey = ''; });
}
addEventListener('focus', () => sendView());
addEventListener('blur', () => sendView());
document.addEventListener('visibilitychange', () => sendView());
setInterval(() => { if (inFront()) sendView(true); }, 10000);

/* tabs: Left and Right move between them, Home and End jump (ARIA tabs pattern, automatic activation) */
function initTabs(history, settings) {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (tab, focus) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    }
    if (focus) tab.focus();
    if (tab.id === 'tab-history') history.show();
    if (tab.id === 'tab-settings') settings.show();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t, false));
    t.addEventListener('keydown', (e) => {
      const j = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      show(tabs[j], true);
    });
  });
}

async function start() {
  const history = new History();
  const settings = new Settings({
    onTheme: (v) => { setPref('theme', v); applyTheme(); },
    onHat: (v) => setPref('hat', v),
    onSound: (v) => setPref('sound', v),
  });
  initTabs(history, settings);
  try {
    await loadSprites();
  } catch (e) {
    $('#summaryText').textContent = "Mallow couldn't load his pictures. Open him with the launcher.";
    return;
  }
  applyTheme();
  setInterval(applyTheme, 20000);
  html.dataset.settled = '1';
  sendView(true);
  loop();
}
start();
