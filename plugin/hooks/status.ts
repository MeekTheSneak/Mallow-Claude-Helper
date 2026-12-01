// What Mallow says about a session: the status line, the pane's headline, meters and text-only
// form, the one plan-limit toast, and how usage readings become meters. Pure: no `$`, so every
// rule is tested on its own (plugin/tests/status.test.ts).
import type { Limit, Meters, Pose, Snapshot } from '../types'
import { bar, kTok, rateName, resetText, sortLimits } from './logic'

export const STATUS_MAX = 60
export const TOAST_AT = 90

export const EMPTY_METERS: Meters = {
  model: '', ctxTokens: 0, ctxWindow: 0, ctxPct: null, hitRate: null,
  ttlSeconds: 300, ttlFromTurn: false, limits: [], costUsd: null, now: 0,
}

/** `$.session.usage()` and `session.measure`, as far as Mallow reads them. */
export type UsageReading = {
  context: { tokens?: number; window: number; percent?: number }
  rateLimits: readonly { kind: string; percentUsed: number; resetsAt?: string }[]
  cost?: { usd: number }
}

/** A turn's `usage` (TurnUsage), as far as Mallow reads it. */
export type TurnReading = {
  model?: string
  input_tokens?: number
  cache_read_input_tokens?: number
  cache_creation_input_tokens?: number
  ephemeral_5m_input_tokens?: number
  ephemeral_1h_input_tokens?: number
}

export function applyUsage(m: Meters, u: UsageReading): Meters {
  const read = u.rateLimits.map(r => ({ kind: r.kind, percent: r.percentUsed, resetsAt: r.resetsAt ?? null }))
  const limits = read.length ? read : m.limits             // empty means "no reading yet", not "no limits"
  return {
    ...m,
    ctxTokens: u.context.tokens ?? m.ctxTokens,
    ctxWindow: u.context.window || m.ctxWindow,
    ctxPct: u.context.percent ?? m.ctxPct,
    limits,
    costUsd: u.cost ? u.cost.usd : m.costUsd,
    // until a turn says which cache it wrote: on a plan (limits) Claude Code writes the 1-hour cache
    ttlSeconds: m.ttlFromTurn ? m.ttlSeconds : limits.length ? 3600 : 300,
  }
}

export function applyTurn(m: Meters, u: TurnReading): Meters {
  const fromCache = u.cache_read_input_tokens ?? 0
  const total = (u.input_tokens ?? 0) + fromCache + (u.cache_creation_input_tokens ?? 0)
  const ttl = (u.ephemeral_1h_input_tokens ?? 0) > 0 ? 3600 : (u.ephemeral_5m_input_tokens ?? 0) > 0 ? 300 : null
  return {
    ...m,
    model: u.model || m.model,
    hitRate: total ? fromCache / total : m.hitRate,
    ttlSeconds: ttl ?? m.ttlSeconds,
    ttlFromTurn: m.ttlFromTurn || ttl !== null,
  }
}

/** How long the prompt cache stays warm: counted from the later of the last turn's end and the last
 *  activity, since each request refreshes it; null before the first turn. */
export function cacheLeftMs(s: Snapshot, m: Meters, now: number): number | null {
  return s.turnEndedAt === null ? null : Math.max(s.turnEndedAt, s.activeAt) + m.ttlSeconds * 1000 - now
}

/** `52m`, `4m`, `1h`, `1h 15m`: whole minutes, rounded up, at least one. */
export function shortTime(ms: number): string {
  const m = Math.max(1, Math.ceil(ms / 60_000))
  if (m < 60) return `${m}m`
  const h = Math.floor(m / 60), rest = m % 60
  return rest ? `${h}h ${rest}m` : `${h}h`
}

/** The status line under the prompt: the most useful parts first, cut to 60 characters. */
export function statusText(s: Snapshot, m: Meters, now: number): string | undefined {
  if (s.state === 'ended') return undefined
  const ctx = m.ctxPct === null ? null : `ctx ${Math.round(m.ctxPct)}%`
  const left = cacheLeftMs(s, m, now)
  const five = m.limits.find(l => l.kind === 'five_hour')
  const fiveText = five ? `5h ${Math.round(five.percent)}%` : null
  let parts: (string | null)[]
  if (s.state === 'working') parts = ['Mallow: working', ctx, left !== null && left > 0 ? `cache ${shortTime(left)}` : null, fiveText]
  else if (s.state === 'needs_ok') parts = ['Mallow: needs your OK']
  else if (s.state === 'your_turn') parts = ['Mallow: your turn', left === null ? null : left > 0 ? `cache ${shortTime(left)} left` : 'cache cold', ctx, fiveText]
  else parts = ['Mallow: idle', ctx, fiveText]
  let text = ''
  for (const p of parts) {
    if (!p) continue
    const next = text ? `${text} · ${p}` : p
    if (next.length > STATUS_MAX) break
    text = next
  }
  return text
}

export function headline(s: Snapshot): string {
  switch (s.state) {
    case 'working': return `Working: ${s.activity?.label ?? 'thinking'}`
    case 'needs_ok': return `Needs your OK: ${s.waitReason ?? 'waiting for approval'}`
    case 'your_turn': return 'Your turn'
    case 'ended': return 'Session ended'
    default: return 'Idle'
  }
}

/** What the picture says, for a reader that can't see it. */
export function altText(s: Snapshot, pose: Pose): string {
  switch (pose) {
    case 'work': return `Mallow is working: ${s.activity?.label ?? 'thinking'}`
    case 'alert': return `Mallow holds up a sign: ${s.waitReason ?? 'Claude needs your OK'}`
    case 'turn': return 'Mallow waves: your turn'
    case 'sleep': return 'Mallow is asleep'
    default: return 'Mallow is hanging out'
  }
}

export type MeterRow = { key: string; label: string; value: number | null; max: number; valueText: string }

export function meterRows(s: Snapshot, m: Meters, now: number): MeterRow[] {
  const rows: MeterRow[] = [{
    key: 'context', label: 'Context', value: m.ctxPct, max: 100,
    valueText: m.ctxPct === null ? 'no reading yet' : `${Math.round(m.ctxPct)}%${m.ctxTokens ? ` · ${kTok(m.ctxTokens)} of ${kTok(m.ctxWindow)}` : ''}`,
  }]
  const left = cacheLeftMs(s, m, now)
  const hit = m.hitRate === null ? '' : ` · ${Math.round(m.hitRate * 100)}% from cache last turn`
  rows.push({
    key: 'cache', label: 'Cache', value: left === null ? null : Math.max(0, left), max: m.ttlSeconds * 1000,
    valueText: left === null ? 'warms up with the first turn' : left > 0 ? `${shortTime(left)} left${hit}` : `cold for ${shortTime(-left)}${hit}`,
  })
  for (const l of sortLimits(m.limits)) {
    rows.push({ key: l.kind, label: rateName(l.kind), value: l.percent, max: 100,
      valueText: `${Math.round(l.percent)}% used${l.resetsAt ? ` · ${resetText(l.resetsAt, now)}` : ''}` })
  }
  if (!m.limits.length && m.costUsd !== null) {
    rows.push({ key: 'cost', label: 'Cost', value: null, max: 1, valueText: `$${m.costUsd.toFixed(2)} so far (an estimate)` })
  }
  return rows
}

/** One meter as text, with a bar when it has a value: the pane's form where Progress is missing. */
export function meterLine(r: MeterRow): string {
  return `${r.label}: ${r.value === null ? '' : `${bar((r.value / r.max) * 100)} `}${r.valueText}`
}

/** `/mallow meter`. */
export function meterText(s: Snapshot, m: Meters, now: number): string {
  const lines = meterRows(s, m, now).map(r => `${r.label}: ${r.valueText}`)
  if (m.model) lines.push(`Model: ${m.model}`)
  return lines.join('\n')
}

export type Toast = { kind: string; window: string; text: string }

/** Per limit kind: the window it last toasted for, and whether it may toast again. */
export type Fired = Record<string, { key: string; armed: boolean }>

export const REARM_BELOW = 80

/** A limit window's key: its reset time rounded down to the UTC hour, so jitter doesn't make a new window. */
export function windowKey(resetsAt: string | null): string {
  const t = resetsAt ? Date.parse(resetsAt) : NaN
  return Number.isFinite(t) ? new Date(Math.floor(t / 3_600_000) * 3_600_000).toISOString() : 'unknown'
}

/** The plan-limit toasts due now, and the new `fired` to keep: a kind toasts at 90% or more while
 *  armed, then stays quiet until it drops below 80% or its window changes. */
export function limitToasts(limits: readonly Limit[], fired: Readonly<Fired>, now: number): { toasts: Toast[]; fired: Fired } {
  const next: Fired = { ...fired }
  const toasts: Toast[] = []
  for (const l of limits) {
    const key = windowKey(l.resetsAt)
    let st = next[l.kind]
    if (st && (l.percent < REARM_BELOW || st.key !== key)) st = { key, armed: true }
    if (!st || st.armed) {
      if (l.percent >= TOAST_AT) {
        toasts.push({
          kind: l.kind,
          window: key,
          text: `Mallow: your ${rateName(l.kind).toLowerCase()} is ${Math.round(l.percent)}% used${l.resetsAt ? `, ${resetText(l.resetsAt, now)}` : ''}.`,
        })
        st = { key, armed: false }
      } else if (st) st = { key, armed: true }
    }
    if (st) next[l.kind] = st
  }
  return { toasts, fired: next }
}

export type Line = { text: string; bold?: true; dim?: true }

/** The whole pane as lines of text: the fallback where the build can't draw the pane's elements. */
export function paneLines(s: Snapshot, m: Meters, now: number, app: string | null): Line[] {
  const lines: Line[] = [{ text: headline(s), bold: true }]
  if (m.model) lines.push({ text: m.model, dim: true })
  for (const r of meterRows(s, m, now)) lines.push({ text: meterLine(r) })
  if (s.subagents.length) {
    lines.push({ text: `Helpers (${s.subagents.length})`, bold: true })
    for (const a of s.subagents) lines.push({ text: `${a.type || 'helper'} · ${a.label}` })
  }
  lines.push({ text: app ? `Mallow app: ${app}` : 'Mallow app: not running', dim: true })
  return lines
}
