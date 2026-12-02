#!/usr/bin/env node
/* Opens Mallow in a headless Edge or Chrome over the DevTools protocol (Node's own fetch and WebSocket, no
   packages), waits until the room has settled, measures the Live tab, and saves a screenshot per theme and size.

   node tools/page_check.mjs --url http://127.0.0.1:PORT/ --out DIR --name three
        [--sizes 1240x900,420x560] [--themes day,night] [--browser PATH] [--eval FILE] [--tab history|settings]
        [--reduced 1]

   Prints one JSON line per screenshot. Exit 3: no browser found. Exit 1: the page never got ready.
   --tab opens that tab before the screenshots (the Live measurements then read 0), waits up to 10 s for
   html[data-TAB-ready="1"] (exit 1 and "FAIL tab TAB never got ready" otherwise), and adds to each line:
   tab, tabReady, tabText (the panel's innerText, at most 6000 characters) and counts
   {findings, projects, sessionRows, chartPoints, chartEmpty, pluginState, trimsRetry}, read from the tabs' DOM
   contract (#findings .finding, #projects .proj, #sessions .sess-row, #limitChart .pt, #limitEmpty not hidden,
   #pluginStatus[data-state], #trimsRetry not hidden).
   --reduced 1 emulates prefers-reduced-motion: reduce.
   --frames N --interval MS skips the measuring: at the first size and theme it saves N screenshots,
   NAME-f000.png ... one every MS milliseconds (timed from the end of each capture), and prints
   {"frame": i, "file": "..."} per frame (tools/make_capture.py turns them into a GIF).
   MALLOW_CHECK_NO_SANDBOX=1 adds --no-sandbox to the browser (needed on the Linux CI runner; never set it otherwise). */
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BROWSERS = {
  win32: ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    `${process.env.LOCALAPPDATA || ''}/Google/Chrome/Application/chrome.exe`],
  darwin: ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium'],
  linux: ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/usr/bin/microsoft-edge'],
};

const MEASURE = `(() => {
  const box = (s) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect() : null; };
  const live = box('#panel-live'), room = box('#room'), more = document.querySelector('#rowsMore');
  return {
    vw: innerWidth, vh: innerHeight,
    docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight,
    liveTop: live ? live.top : -1, liveH: live ? live.height : -1, liveBottom: live ? live.bottom : -1,
    roomH: room ? room.height : -1,
    rows: document.querySelectorAll('#rows [role="option"]').length,
    notes: document.querySelectorAll('#detail .d-note').length,
    hamsters: document.querySelectorAll('#actors .hamster:not(.leaving)').length,
    more: more && !more.hidden ? more.textContent.trim() : '',
    summary: (document.querySelector('#summaryText') || {}).textContent || '',
    wheelOn: !!document.querySelector('.wheel-spin.on'),
  };
})()`;

const tabMeasure = (tab) => `(() => {
  const shown = (s) => { const e = document.querySelector(s); return !!e && !e.hidden && e.getClientRects().length > 0; };
  const panel = document.querySelector('#panel-' + ${JSON.stringify(tab)});
  const status = document.querySelector('#pluginStatus');
  return {
    tab: ${JSON.stringify(tab)},
    tabReady: document.documentElement.dataset[${JSON.stringify(tab + 'Ready')}] === '1',
    tabText: panel ? panel.innerText.slice(0, 6000) : '',
    counts: {
      findings: document.querySelectorAll('#findings .finding').length,
      projects: document.querySelectorAll('#projects .proj').length,
      sessionRows: document.querySelectorAll('#sessions .sess-row').length,
      chartPoints: document.querySelectorAll('#limitChart .pt').length,
      chartEmpty: shown('#limitEmpty'),
      pluginState: status ? status.dataset.state || null : null,
      trimsRetry: shown('#trimsRetry'),
    },
  };
})()`;

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) if (argv[i].startsWith('--')) { out[argv[i].slice(2)] = argv[i + 1]; i += 1; }
  return out;
}

function findBrowser(given) {
  const list = [given, process.env.MALLOW_BROWSER, ...(BROWSERS[process.platform] || BROWSERS.linux)].filter(Boolean);
  return list.find((p) => existsSync(p)) || null;
}

async function connect(profile) {
  const file = join(profile, 'DevToolsActivePort');
  let port = null;
  for (let i = 0; i < 150 && !port; i++) {
    if (existsSync(file)) port = readFileSync(file, 'utf8').split(/\r?\n/)[0].trim() || null;
    if (!port) await sleep(100);
  }
  if (!port) throw new Error('the browser never opened its DevTools port');
  let page = null;
  for (let i = 0; i < 50 && !page; i++) {
    try { page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch { /* not yet */ }
    if (!page) await sleep(100);
  }
  if (!page) throw new Error('the browser has no page to drive');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error('could not reach the page')); });
  let id = 0;
  const waiting = new Map();
  const errors = [];                     // the page's uncaught errors and console errors, for a failure message
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); }
    if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') errors.push(d.params.args.map((x) => x.value ?? x.description).join(' '));
  };
  const send = (method, params = {}) => new Promise((ok, fail) => {
    const n = ++id;
    waiting.set(n, (d) => (d.error ? fail(new Error(`${method}: ${d.error.message}`)) : ok(d.result)));
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await Promise.race([send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }),
      sleep(10000).then(() => { throw new Error('the page did not answer'); })]);
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  return { send, evaluate, errors, close: () => ws.close() };
}

async function waitFor(cdp, expression, ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if (await cdp.evaluate(expression)) return true; } catch { /* the page is loading */ }
    await sleep(200);
  }
  return false;
}

async function main() {
  const a = parseArgs(process.argv.slice(2));
  const browser = findBrowser(a.browser);
  if (!browser) { console.error('No Edge or Chrome found. Pass --browser PATH or set MALLOW_BROWSER.'); process.exit(3); }
  const sizes = (a.sizes || '1240x900,420x560').split(',').map((s) => s.split('x').map(Number));
  const themes = (a.themes || 'day').split(',');
  mkdirSync(a.out, { recursive: true });
  const profile = mkdtempSync(join(tmpdir(), 'mallow-check-'));
  const flags = ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=0', `--user-data-dir=${profile}`];
  if (process.env.MALLOW_CHECK_NO_SANDBOX === '1') flags.push('--no-sandbox');
  const proc = spawn(browser, [...flags, 'about:blank'], { stdio: 'ignore' });
  let cdp = null;
  try {
    cdp = await connect(profile);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    if (a.reduced) await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    const ready = "document.documentElement.dataset.ready === '1'";
    const load = async () => {              // forget the old page's flag first, so we never read it after navigating
      for (let attempt = 0; attempt < 2; attempt++) {
        await cdp.evaluate('delete document.documentElement.dataset.ready; true').catch(() => {});
        await cdp.send('Page.navigate', { url: a.url });
        if (await waitFor(cdp, ready, 15000)) return true;
      }
      console.error(`page errors: ${cdp.errors.slice(-5).join(' | ') || 'none'}`);
      return false;
    };
    for (const theme of themes) {
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: sizes[0][0], height: sizes[0][1], deviceScaleFactor: 1, mobile: false });
      if (!(await load())) { console.error('Mallow never got ready (no data-ready="1").'); process.exitCode = 1; return; }
      await cdp.evaluate(`localStorage.setItem('mallow.theme', ${JSON.stringify(JSON.stringify(theme))}); true`);
      if (!(await load())) { console.error('Mallow never got ready after the theme change.'); process.exitCode = 1; return; }
      if (a.tab) {
        await cdp.evaluate(`document.getElementById('tab-${a.tab}').click(); true`);
        const key = `${a.tab}Ready`;
        if (!(await waitFor(cdp, `document.documentElement.dataset[${JSON.stringify(key)}] === '1'`, 10000))) {
          console.error(`FAIL tab ${a.tab} never got ready`);
          console.error(`page errors: ${cdp.errors.slice(-5).join(' | ') || 'none'}`);
          process.exitCode = 1;
          return;
        }
        await sleep(500);
      }
      if (a.frames) {
        const [w, h] = sizes[0];
        await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
        await sleep(1500);
        const every = Number(a.interval) || 125;
        for (let i = 0; i < Number(a.frames); i++) {
          const t0 = Date.now();
          const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
          const file = join(a.out, `${a.name}-f${String(i).padStart(3, '0')}.png`);
          writeFileSync(file, Buffer.from(shot.data, 'base64'));
          console.log(JSON.stringify({ frame: i, file }));
          await sleep(Math.max(0, every - (Date.now() - t0)));
        }
        return;
      }
      for (const [w, h] of sizes) {
        await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
        await sleep(w === sizes[0][0] && h === sizes[0][1] ? 1500 : 300);       // the first size: let big images decode
        const settled = await waitFor(cdp, "document.documentElement.dataset.settled === '1'", 15000);
        await sleep(400);
        let checks = null;
        if (a.eval) {          // a script to run before the screenshot; with design-craft's checks.js it returns their result
          checks = await cdp.evaluate(`${readFileSync(a.eval, 'utf8')}\n;typeof designChecks !== 'undefined' ? JSON.stringify(designChecks.runAll()) : null`);
          await sleep(300);
        }
        const m = await cdp.evaluate(MEASURE);        // after --eval, so a script that expands a row is measured
        const tabRow = a.tab ? await cdp.evaluate(tabMeasure(a.tab)) : {};
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
        const file = join(a.out, `${a.name}-${theme}-${w}x${h}.png`);
        writeFileSync(file, Buffer.from(shot.data, 'base64'));
        console.log(JSON.stringify({ name: a.name, theme, ...m, settled, checks, ...tabRow, file }));
      }
    }
  } finally {
    if (cdp) cdp.close();
    proc.kill();
    await sleep(500);
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { /* Windows may still hold a file */ }
  }
}

main().catch((e) => { console.error(e.message || e); process.exit(2); });
