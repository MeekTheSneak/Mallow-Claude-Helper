// Reports to the Mallow desktop app (spec 5.1): what to send, where the app is, and sending it.
// The app runs on this computer only. When it doesn't answer, Mallow waits a minute and says nothing.
import type { EngineInterface } from 'claude-code'

import type { LiveState, Meters, Snapshot, Subagent } from '../types'

export const DEFAULT_PORT = 47321
export const HEARTBEAT_MS = 15_000
export const RETRY_MS = 60_000
export const PING_FRESH_MS = 60_000
export const FETCH_TIMEOUT_MS = 3_000

/** `p`, or a rejection once `ms` have passed: `$.http.fetch` has no timeout of its own. */
export function within<T>($: EngineInterface, ms: number, p: Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = $.clock.after(ms, () => reject(new Error('timed out')))
    p.then(v => { timer.cancel(); resolve(v) }, e => { timer.cancel(); reject(e) })
  })
}

function fetchWithin($: EngineInterface, url: string, init?: Parameters<EngineInterface['http']['fetch']>[1]) {
  return within($, FETCH_TIMEOUT_MS, $.http.fetch(url, init))
}

export type ReportBody = {
  v: 1
  session: string
  cwd: string
  title: string
  state: LiveState
  activity: string | null
  activityKind: string | null
  waitReason: string | null
  subagents: Subagent[]
  model: string
  context: { tokens: number; window: number; percent: number | null }
  cache: { lastTurnEnd: number | null; ttlSeconds: number; hitRate: number | null }
  limits: { kind: string; percent: number; resetsAt: string | null }[]
  costUsd: number | null
  sent: number
}

export type ReportInput = { session: string; cwd: string; title: string; snap: Snapshot; meters: Meters; now: number }

export const MAX_BODY_BYTES = 12_000                         // the app caps the body at 16 KB; bytes, not characters

/** The UTF-8 length of `text`. */
export function byteLength(text: string): number {
  if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(text).length
  let n = 0
  for (const ch of text) {
    const c = ch.codePointAt(0)!
    n += c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4
  }
  return n
}

/** The report, cut to the lengths the app keeps (mallow/plugin_state.py) and then, helper by helper
 *  from the end, to MAX_BODY_BYTES in UTF-8, so the app never refuses it for size. */
export function buildReport(a: ReportInput): ReportBody {
  const body = cutReport(a)
  while (body.subagents.length && byteLength(JSON.stringify(body)) > MAX_BODY_BYTES) body.subagents.pop()
  if (byteLength(JSON.stringify(body)) > MAX_BODY_BYTES) {     // only control characters in the fixed fields get here
    body.title = ''
    body.cwd = body.cwd.slice(0, 100)
  }
  return body
}

function cutReport(a: ReportInput): ReportBody {
  const { snap: s, meters: m } = a
  return {
    v: 1,
    session: a.session.slice(0, 80),
    cwd: a.cwd.slice(0, 500),
    title: a.title.slice(0, 200),
    state: s.state,
    activity: s.activity ? s.activity.label.slice(0, 120) : null,
    activityKind: s.activity ? s.activity.kind : null,
    waitReason: s.state === 'needs_ok' && s.waitReason ? s.waitReason.slice(0, 200) : null,
    subagents: s.subagents.slice(0, 20).map(x => ({ id: x.id.slice(0, 80), type: x.type.slice(0, 60), label: x.label.slice(0, 120) })),
    model: m.model.slice(0, 80),
    context: { tokens: m.ctxTokens, window: m.ctxWindow, percent: m.ctxPct },
    cache: { lastTurnEnd: s.turnEndedAt, ttlSeconds: m.ttlSeconds, hitRate: m.hitRate },
    limits: m.limits.slice(0, 6).map(l => ({ kind: l.kind.slice(0, 40), percent: l.percent, resetsAt: l.resetsAt ? l.resetsAt.slice(0, 40) : null })),
    costUsd: m.costUsd,
    sent: a.now,
  }
}

/** Where the app says its port: `<home>/.mallow/app.json` for each home folder named, once each. */
export function appFilePaths(homes: readonly (string | undefined)[]): string[] {
  const out: string[] = []
  for (const h of homes) {
    const home = (h ?? '').trim().replace(/[\\/]+$/, '')
    const path = `${home}/.mallow/app.json`
    if (home && !out.includes(path)) out.push(path)
  }
  return out
}

export function portFrom(text: string): number | null {
  try {
    const p = (JSON.parse(text) as { port?: unknown }).port
    return typeof p === 'number' && Number.isInteger(p) && p > 0 && p < 65536 ? p : null
  } catch {
    return null
  }
}

export function isMallowPing(text: string): boolean {
  try {
    return (JSON.parse(text) as { app?: unknown }).app === 'mallow'
  } catch {
    return false
  }
}

export const appUrl = (port: number): string => `http://127.0.0.1:${port}/`

/** What the plugin knows about the app: its port once a ping proved it, and when to try again. */
export type Link = { port: number | null; checkedAt: number; retryAt: number }

export const newLink = (): Link => ({ port: null, checkedAt: 0, retryAt: 0 })

/** The app's port: from app.json (HOME, then USERPROFILE), else 47321, and only once it answers
 *  `/api/ping` as Mallow, so no report goes to another program on a reused port. */
export async function findApp($: EngineInterface, link: Link, now: number): Promise<number | null> {
  if (link.port !== null && now - link.checkedAt < PING_FRESH_MS) return link.port
  const ports: number[] = []
  for (const file of appFilePaths([await $.env.get('HOME'), await $.env.get('USERPROFILE')])) {
    const port = portFrom(String(await $.fs.read(file).catch(() => '')))
    if (port !== null && !ports.includes(port)) ports.push(port)
  }
  if (!ports.includes(DEFAULT_PORT)) ports.push(DEFAULT_PORT)
  for (const port of ports) {
    try {
      const r = await fetchWithin($, `${appUrl(port)}api/ping`)
      if (r.ok && isMallowPing(r.text)) {
        link.port = port
        link.checkedAt = now
        return port
      }
    } catch { /* nothing listens there */ }
  }
  link.port = null
  link.retryAt = now + RETRY_MS
  return null
}

/** One post. On any failure: forget the port and wait RETRY_MS before the next try. */
export async function postReport($: EngineInterface, link: Link, body: ReportBody, now: number): Promise<boolean> {
  if (now < link.retryAt) return false                       // backing off: no ping, no post
  try {
    const port = await findApp($, link, now)
    if (port !== null) {
      const r = await fetchWithin($, `${appUrl(port)}api/plugin/state`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Mallow': '1' },
        body: JSON.stringify(body),
      })
      if (r.ok) return true
    }
  } catch { /* the app went away mid-call */ }
  link.port = null
  link.retryAt = now + RETRY_MS
  return false
}
