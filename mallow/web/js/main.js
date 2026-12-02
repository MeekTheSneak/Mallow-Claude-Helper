/* Mallow's window: polls the app every second and hands the live records to the room and the rows; tabs, the
   one-time notice, the theme, and what the page tells the app about itself (spec 6). */
import * as api from './api.js';
import { prefs, setPref } from './prefs.js';
import { effectiveTheme, pickRoom, assignFurs, defaultSelection } from './logic.js';
import { loadSprites } from './art.js';
import { furFilterDefs } from './furs.js';
import { Room } from './room.js';
import { Sessions } from './sessions.js';
import { History } from './history.js';
import { Settings } from './settings.js';

const $ = (s) => document.querySelector(s);
const html = document.documentElement;
const app = { seq: null, offset: 0, connected: false, records: [], limits: [], roomIds: [], furs: new Map(),
  selected: null, picked: null, acked: new Set(), dismissed: new Set() };
let sessions = null;
let room = null;

/* keyboard use turns transitions off (design-craft motion rule) */
addEventListener('keydown', () => { html.dataset.input = 'keyboard'; });
addEventListener('pointerdown', () => { delete html.dataset.input; });

const nowSec = () => Date.now() / 1000 + app.offset;
const view = () => ({ records: app.records, limits: app.limits, roomIds: app.roomIds, furs: app.furs,
  selected: app.selected, now: nowSec(), connected: app.connected, renderError: app.renderError });

function applyTheme() {
  const t = effectiveTheme(prefs.theme);
  html.dataset.theme = t;
  room.setTheme(t);
}

/* a click or key on a session: this is the person's pick, and it stays while that session lives */
function select(id) {
  if (!id) return;
  if (id === app.picked && id === app.selected) return;
  app.picked = id;
  app.selected = id;
  room.setSelected(id);
  sessions.render(view());
  sendView();
}

/* a dismissed note goes at once; it stays hidden if a poll in flight still lists it */
function dismiss(id) {
  app.dismissed.add(id);
  app.records = app.records.map((r) => hideDismissed(r));
  sessions.render(view());
  api.ack(id).catch(() => {});
}
function hideDismissed(r) {
  const all = r.alerts || [];
  const alerts = all.filter((a) => !app.dismissed.has(a.id));
  return alerts.length === all.length ? r : { ...r, alerts, alertCount: Math.max(0, (r.alertCount || 0) - (all.length - alerts.length)) };
}

function handleEvent(ev) {
  const who = ev.project || 'A session';
  if (ev.type === 'state' && ev.from) {
    if (ev.to === 'needs_ok') {
      sessions.announce(`${who} needs your OK`);
      room.sfx('ding');
    } else if (ev.to === 'your_turn' && (ev.from === 'working' || ev.from === 'needs_ok')) {
      sessions.announce(`Your turn in ${who}`);
      room.say(ev.session, 'Your turn!', 4000);
      room.sfx('tada');
    }
  } else if (ev.type === 'ended') {
    sessions.announce(`${who} ended`);
  }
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
  const first = app.seq === null || data.seq < app.seq;     // a restarted app counts events from zero again
  app.seq = data.seq;
  app.connected = true;
  app.records = (data.records || []).map(hideDismissed);
  app.limits = data.limits || [];
  app.roomIds = pickRoom(app.records);
  const inRoom = app.roomIds.map((id) => app.records.find((r) => r.id === id));
  app.furs = assignFurs(app.furs, inRoom);
  const picked = app.picked;
  if (app.picked && !app.records.some((r) => r.id === app.picked)) app.picked = null;
  app.selected = defaultSelection(app.records, app.picked);   // follows need until the person picks one
  room.update(inRoom, app.furs);
  room.setSelected(app.selected);
  sessions.render(view());
  if (!first) for (const ev of data.events || []) handleEvent(ev);
  renderNotice(data.notices || []);
  if (picked !== app.picked) sendView();                       // a picked session that ended stops counting as seen
}

async function poll() {
  let data;
  try {
    data = await api.getLive(app.seq ?? 0);
  } catch (e) {
    console.error(e);
    app.connected = false;
    sessions.render(view());
    return;
  }
  try {
    onLive(data);
    app.renderError = false;
    html.dataset.ready = '1';
  } catch (e) {                                  // the app answered; the page failed drawing it
    console.error(e);
    app.renderError = true;                      // drawSummary keeps the message through the per-second redraws
    try { sessions.render(view()); } catch (e2) { console.error(e2); }
  }
}
async function loop() { await poll(); setTimeout(loop, 1000); }        // one request at a time

/* the app decides notifications (spec 6.4), so it needs to know what the window shows */
let viewKey = '';
const inFront = () => document.visibilityState === 'visible' && document.hasFocus();
function sendView(force = false) {
  const key = `${app.picked}|${inFront()}`;   // only the person's pick counts as seen; the default does not
  if (!force && key === viewKey) return;
  viewKey = key;
  api.sendView(app.picked, inFront()).catch(() => { viewKey = ''; });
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
  $('#furDefs').innerHTML = furFilterDefs();
  sessions = new Sessions({ onSelect: select, onDismiss: dismiss });
  room = new Room({ svg: $('#scene'), roomEl: $('#room'), tagsEl: $('#tags'), bubbleEl: $('#bubble'), onSelect: select });
  const history = new History();
  const settings = new Settings({
    onTheme: (v) => { setPref('theme', v); applyTheme(); },
    onHat: (v) => { setPref('hat', v); room.setHat(v); },
    onSound: (v) => { setPref('sound', v); room.setSound(v); },
  });
  initTabs(history, settings);
  try {
    await loadSprites();
  } catch (e) {
    $('#summaryText').textContent = "Mallow couldn't load his pictures. Open him with the launcher.";
    return;
  }
  room.setHat(prefs.hat);
  room.setSound(prefs.sound);
  applyTheme();
  setInterval(applyTheme, 20000);
  setInterval(() => sessions.render({ now: nowSec() }), 1000);         // cache timers
  setInterval(() => { html.dataset.settled = room.isSettled() ? '1' : '0'; }, 250);
  sendView(true);
  loop();
}
start();
