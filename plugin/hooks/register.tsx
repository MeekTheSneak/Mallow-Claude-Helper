// Mallow for Claude Code: a quiet status line, the /mallow pane, and live reports to the Mallow
// desktop app (spec section 9). Every hook here only watches: rows, prompts and turns pass through
// unchanged, nothing calls a model, and the pane opens only when the person types /mallow. Tools are
// seen in the conversation's rows (session.append), never by hooking tool.call, which would stop a
// tool from moving to the background.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Style, Theme } from '../types'
import { OUTFITS, THEMES, firstLine, rasterKey, themeNow } from './logic'
import { PANE, RASTER_KEY, drawPane, drawPaneText, openUrl } from './pane'
import type { PaneData } from './pane'
import { PIXELS } from './pixels'
import { HEARTBEAT_MS, appUrl, buildReport, findApp, newLink, postReport, within } from './report'
import { initial, reduce, reportWorthy, subagentsFrom } from './state'
import type { StateEvent } from './state'
import { EMPTY_METERS, applyTurn, applyUsage, limitToasts, meterText, statusText } from './status'
import type { Fired } from './status'

type $T = EngineInterface

const FRAME_MS = 400
const SUBAGENT_SETTLE_MS = 2_000
const EXIT_WAIT_MS = 1_500                                      // an exit stays fast even when the app is slow
const HELP = 'Try /mallow, or /mallow meter, /mallow theme <auto|day|night|knight>, /mallow outfit <name>, /mallow app.'

const live = atom({ plugin: 'mallow', key: 'live' } as const, initial(0))
const meters = atom({ plugin: 'mallow', key: 'meters' } as const, EMPTY_METERS)
const style = atom({ plugin: 'mallow', key: 'style' } as const, { theme: 'auto', outfit: 'none' } as Style)
const app = atom({ plugin: 'mallow', key: 'app' } as const, null as string | null)

// what lives only as long as this copy of the module (a reload starts these over)
const mem = {
  link: newLink(),
  cwd: '',
  title: '',
  ended: new Set<string>(),                     // session ids that said goodbye: never reported again
  tools: new Map<string, string>(),             // tool_use id -> tool name, from a tool's start row to its result row
  started: false,
  tick: null as { cancel: () => void } | null,
  anim: null as { cancel: () => void } | null,
  frame: 0 as 0 | 1,
  pushing: false,
  again: false,
  q: Promise.resolve() as Promise<unknown>,       // state work still to do, in the order the rows came
  inline: false,                                 // the pane is drawn inline on the main screen: a still pose, no frames
}

/** State work never holds up a row, a prompt or an answer: it runs behind them, one job at a time. */
function later(job: () => Promise<unknown>) {
  mem.q = mem.q.then(job).catch(() => {})
}

// ------------------------------------------------------------ state, status line, reports
async function feed($: $T, ev: StateEvent) {
  const was = await read($, live)
  if (reduce(was, ev) === was) return
  const is = await update($, live, s => reduce(s, ev))
  if (!reportWorthy(was, is)) return
  await showStatus($)
  void pushReport($)
  if (was.state !== 'working' && is.state === 'working') void animate($)
}

async function showStatus($: $T) {
  $.ui.status(statusText(await read($, live), await read($, meters), await $.clock.now()))
}

/** Sends the session's report now; a call made while one is in flight sends once more after it. */
async function pushReport($: $T) {
  if (mem.pushing) {
    mem.again = true
    return
  }
  mem.pushing = true
  try {
    do {
      mem.again = false
      const now = await $.clock.now()
      if (now < mem.link.retryAt) return                       // the app didn't answer lately: wait quietly
      const session = await $.session.id()
      if (mem.ended.has(session)) return
      await postReport($, mem.link, buildReport({
        session, cwd: mem.cwd, title: mem.title, snap: await read($, live), meters: await read($, meters), now,
      }), now)
      const url = mem.link.port === null ? null : appUrl(mem.link.port)
      if ((await read($, app)) !== url) await update($, app, () => url)
    } while (mem.again)
  } catch { /* reporting never gets in the way */ } finally {
    mem.pushing = false
  }
}

async function refreshAgents($: $T) {
  let list
  try {
    list = await $.agent.list()
  } catch {
    return                                                     // an older build: the Agent tool calls alone
  }
  await feed($, { type: 'agents', at: await $.clock.now(), list: subagentsFrom(list) })
}

/** One toast when a plan limit passes 90%. What has toasted lives in the store, so sessions side by
 *  side don't each toast the same window: read before, written after. */
async function limitToast($: $T) {
  const saved = (await $.store.get('toasted').catch(() => undefined)) as Fired | undefined
  const before: Fired = saved && typeof saved === 'object' ? saved : {}
  const due = limitToasts((await read($, meters)).limits, before, await $.clock.now())
  if (JSON.stringify(due.fired) !== JSON.stringify(before)) await $.store.set('toasted', due.fired).catch(() => {})
  for (const t of due.toasts) $.ui.toast(t.text, { timeoutMs: 10_000 })
}

async function tick($: $T) {
  try {
    const now = await $.clock.now()
    const usage = await $.session.usage().catch(() => null)
    await update($, meters, m => ({ ...(usage ? applyUsage(m, usage) : m), now }))
    await feed($, { type: 'tick', at: now })
    await refreshAgents($)
    later(() => limitToast($))
    await showStatus($)
    if ((await read($, live)).state === 'working') void animate($)
  } catch { /* the next tick tries again */ }
  void pushReport($)
}

// ------------------------------------------------------------ the working frames (terminal pane only)
async function animate($: $T) {
  if (mem.anim || mem.inline) return
  const panes = await $.ui.panes().catch(() => [])
  if (mem.anim || mem.inline || !panes.some(p => p.id === PANE && p.isShown && p.isPlaced)) return
  mem.anim = $.clock.every(FRAME_MS, () => { void frame($) })
}

async function frame($: $T) {
  if (mem.inline || (await read($, live)).state !== 'working') return stopAnim()
  mem.frame = mem.frame ? 0 : 1
  const theme = themeNow((await read($, style)).theme, new Date(await $.clock.now()).getHours())
  const cells = PIXELS[rasterKey(theme, 'work', mem.frame, k => k in PIXELS)]
  const r = cells
    ? await $.ui.blit({ requestId: PANE, key: RASTER_KEY, cells }).catch(() => ({ deny: 'failed' }))
    : { deny: 'no cells' }
  if (r.deny) stopAnim()                                       // not on screen, or not a terminal: stop till the next change
}

function stopAnim() {
  mem.anim?.cancel()
  mem.anim = null
  mem.frame = 0
}

// ------------------------------------------------------------ prefs, the pane's data, /mallow
async function loadStyle($: $T) {
  const saved = (await $.store.get('prefs').catch(() => undefined)) as Partial<Style> | undefined
  if (!saved || typeof saved !== 'object') return
  await update($, style, d => ({
    theme: (THEMES as readonly string[]).includes(String(saved.theme)) ? (saved.theme as Theme) : d.theme,
    outfit: (OUTFITS as readonly string[]).includes(String(saved.outfit)) ? String(saved.outfit) : d.outfit,
  }))
}

async function setStyle($: $T, change: Partial<Style>): Promise<Style> {
  const s = await update($, style, d => ({ ...d, ...change }))
  await $.store.set('prefs', s).catch(() => {})
  return s
}

async function paneData($: $T): Promise<PaneData> {
  const m = await read($, meters)
  return { snap: await read($, live), meters: m, style: await read($, style), app: await read($, app), now: m.now || (await $.clock.now()) }
}

async function runCommand($: $T, args: string): Promise<string> {
  const [sub = '', ...rest] = args.trim().split(/\s+/)
  const arg = rest.join(' ').toLowerCase()
  switch (sub.toLowerCase()) {
    case '': case 'open': {
      const opened = await $.ui.open({ id: PANE, title: 'Mallow' })
      void animate($)
      return opened.isPlaced ? 'Mallow is in the side pane.' : `Mallow's pane is waiting: ${opened.reason}`
    }
    case 'meter':
      return meterText(await read($, live), await read($, meters), await $.clock.now())
    case 'theme':
      if (!(THEMES as readonly string[]).includes(arg)) return `Themes: ${THEMES.join(', ')}. Now: ${(await read($, style)).theme}.`
      return `Theme: ${(await setStyle($, { theme: arg as Theme })).theme}.`
    case 'outfit':
      if (!(OUTFITS as readonly string[]).includes(arg)) return `Outfits: ${OUTFITS.join(', ')}. Now: ${(await read($, style)).outfit}.`
      return `Mallow is wearing: ${(await setStyle($, { outfit: arg })).outfit}.`
    case 'app': {
      const port = await findApp($, mem.link, await $.clock.now())
      if (port === null) return "The Mallow app isn't running. Start it from its desktop shortcut, or with: python -m mallow"
      mem.link.retryAt = 0
      const url = appUrl(port)
      return (await openUrl($, url)) ? `Opened the Mallow app: ${url}` : `The Mallow app is at ${url}`
    }
    default:
      return HELP
  }
}

/** After these the process goes on under another session id (and no session.start fires for it). */
function goesOn(reason: string): boolean {
  return reason === 'clear' || reason === 'resume'
}

export const register: Register = on => {
  // ---------------------------------------------------------------- start: never opens the pane
  on('session.start', async ($, e, next) => {
    try {
      await $.command.register({
        name: 'mallow',
        description: 'Open Mallow, or: meter, theme <name>, outfit <name>, app',
        argumentHint: '[meter|theme|outfit|app]',
      })
    } catch { /* reports and the status line still work */ }
    mem.started = true
    try {
      mem.cwd = e.cwd
      mem.ended.delete(await $.session.id())
      const now = await $.clock.now()
      await update($, live, s => (s.changedAt === 0 || s.state === 'ended' ? initial(now) : s))   // a reload keeps what it knew
      await loadStyle($)
    } catch { /* first run */ }
    mem.tick?.cancel()
    mem.tick = $.clock.every(HEARTBEAT_MS, () => { void tick($) })
    void tick($)
    return next(e)
  })

  // ---------------------------------------------------------------- what the session does
  on('prompt.submit', async ($, e, next) => {
    try {
      if (!e.command) {
        if (!e.isMeta && !mem.title) mem.title = firstLine(e.text).slice(0, 200)
        later(async () => feed($, { type: 'prompt', at: await $.clock.now() }))
      }
    } catch { /* never in the way of a prompt */ }
    return next(e)
  }).catch(($, e, next) => next(e))

  // Every turn of the main thread shows as working, however it began: a typed prompt, a slash command,
  // a skill, a wake-up. prompt.submit above only keeps the title.
  on('turn.start', async ($, e, next) => {
    const done = next(e)
    if (!e.agentId) later(async () => feed($, { type: 'prompt', at: await $.clock.now() }))
    return done
  }).catch(($, e, next) => next(e))

  // A tool's start is the assistant row holding its tool_use block; its end is the user row holding the
  // tool_result. Both pass on unchanged, and a row with no tool block costs nothing.
  on('session.append', { door: 'response' }, async ($, e, next) => {
    const done = next(e)
    try {
      const starts: { tool: string; id: string; input: Record<string, unknown> }[] = []
      for (const b of mem.started && e.message.type === 'assistant' ? e.message.content : []) {
        if (b.type !== 'tool_use' || typeof b.id !== 'string' || typeof b.name !== 'string') continue
        if (!e.agentId) mem.tools.set(b.id, b.name)
        starts.push({ tool: b.name, id: b.id, input: b.input && typeof b.input === 'object' ? (b.input as Record<string, unknown>) : {} })
      }
      if (starts.length) {
        later(async () => {
          const at = await $.clock.now()
          for (const t of starts) await feed($, { type: 'toolStart', at, tool: t.tool, id: t.id, input: t.input, agentId: e.agentId })
        })
      }
    } catch { /* drawing only */ }
    return done
  }).catch(($, e, next) => next(e))

  on('session.append', { door: 'tool-result' }, async ($, e, next) => {
    const done = next(e)
    try {
      const ends: { tool: string; id: string }[] = []
      for (const b of mem.started && e.message.type === 'user' ? e.message.content : []) {
        if (b.type !== 'tool_result' || typeof b.tool_use_id !== 'string') continue
        const id = b.tool_use_id
        const tool = mem.tools.get(id) ?? (e.origin.kind === 'tool' ? e.origin.tool : '')
        if (!e.agentId) mem.tools.delete(id)
        if (tool) ends.push({ tool, id })                        // a result whose start was never seen is left alone
      }
      if (ends.length) {
        later(async () => {
          const at = await $.clock.now()
          for (const t of ends) {
            await feed($, { type: 'toolEnd', at, tool: t.tool, id: t.id, agentId: e.agentId })
            if (!e.agentId && (t.tool === 'Agent' || t.tool === 'Task')) void refreshAgents($)
          }
        })
      }
    } catch { /* drawing only */ }
    return done
  }).catch(($, e, next) => next(e))

  on('classic.PermissionRequest', async ($, e, next) => {
    const answer = await next(e)
    // no decision from a settings hook: the person is being asked (a helper's prompt names the helper)
    if (!answer.decision) {
      later(async () => feed($, { type: 'permission', at: await $.clock.now(), tool: String(e.tool_name), agentId: e.agent_id }))
    }
    return answer
  }).catch(($, e, next) => next(e))

  on('classic.Notification', async ($, e, next) => {
    later(async () => feed($, { type: 'notification', at: await $.clock.now(), kind: String(e.notification_type ?? ''), message: String(e.message ?? '') }))
    return next(e)
  }).catch(($, e, next) => next(e))

  on('classic.SubagentStart', async ($, e, next) => {
    const answer = await next(e)
    void refreshAgents($)
    return answer
  }).catch(($, e, next) => next(e))

  on('classic.SubagentStop', async ($, e, next) => {
    const answer = await next(e)
    void refreshAgents($)
    $.clock.after(SUBAGENT_SETTLE_MS, () => { void refreshAgents($) })   // its row may still read running
    return answer
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (e.agentId) return done
    later(async () => {
      const usage = await $.session.usage().catch(() => null)
      await update($, meters, m => {
        const turned = e.usage ? applyTurn(m, e.usage) : m
        return usage ? applyUsage(turned, usage) : turned
      })
      await feed($, { type: 'turnEnd', at: await $.clock.now() })
    })
    return done
  })

  on('session.measure', async ($, e, next) => {
    later(async () => {
      await update($, meters, m => applyUsage(m, e))
      await limitToast($)
      await showStatus($)
    })
    return next(e)
  })

  on('session.end', async ($, e, next) => {
    try {
      const at = await $.clock.now()
      await within($, EXIT_WAIT_MS, mem.q).catch(() => {})     // what the rows left to do is done first, if it is quick
      stopAnim()
      $.ui.status(undefined)
      const ended = await update($, live, s => reduce(s, { type: 'end', at }))
      mem.ended.add(e.sessionId)
      if (at >= mem.link.retryAt) {
        const goodbye = buildReport({
          session: e.sessionId, cwd: mem.cwd, title: mem.title, snap: ended, meters: await read($, meters), now: at,
        })
        await within($, EXIT_WAIT_MS, postReport($, mem.link, goodbye, at)).catch(() => {})
      }
      if (!goesOn(e.reason)) {
        mem.tick?.cancel()
        mem.tick = null
      }
    } catch { /* exits stay fast */ }
    const done = await next(e)
    if (goesOn(e.reason)) {
      // /clear or /resume: the process goes on under a new session id, and no session.start follows
      try {
        mem.title = ''
        mem.tools.clear()
        mem.ended.delete(await $.session.id())                  // resuming back to an earlier id reports it again
        mem.cwd = await $.session.cwd().catch(() => mem.cwd)
        const at = await $.clock.now()
        await update($, live, s => reduce(s, { type: 'clear', at }))
        await showStatus($)
        void pushReport($)
      } catch { /* the next tick reports */ }
    }
    return done
  })

  // ---------------------------------------------------------------- /mallow and the pane
  on('command.run', { command: 'mallow' }, async ($, e) => {
    if (e.presentation) mem.inline = !e.presentation.isFullscreen
    // the answer is for the person alone: nothing here reaches what Claude reads
    return { text: await runCommand($, e.args), isTextDisplayOnly: true as const }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    mem.inline = e.surface === 'terminal' && e.props.placement === 'inline'
    return drawPane($, e, await paneData($))
  })
    .catch(async ($, e) => drawPaneText($, e, await paneData($)))
}
