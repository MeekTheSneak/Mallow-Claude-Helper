// Small pure helpers for Mallow's plugin: no `$`, so they can be tested on their own.
import type { Activity, Limit, Pose, Theme } from '../types'

export const THEMES = ['auto', 'day', 'night', 'knight'] as const
export const OUTFITS = ['none', 'party', 'flowers', 'bow', 'beanie', 'chef', 'crown'] as const
export const FURS = ['ginger', 'cream', 'cocoa', 'smoke'] as const

const short = (p: string, n = 34) => {
  const s = String(p || '').replace(/\\/g, '/')
  const parts = s.split('/').filter(Boolean)
  const tail = parts.slice(-2).join('/')
  return tail.length > n ? '...' + tail.slice(-(n - 3)) : tail || s.slice(0, n)
}

/** What a tool call looks like to Mallow: a kind (picks an icon in the app) and a short label. */
export function activityFor(tool: string, input: Record<string, unknown>): Activity {
  const str = (k: string) => (typeof input[k] === 'string' ? (input[k] as string) : '')
  switch (tool) {
    case 'Edit': case 'Write': case 'MultiEdit': case 'NotebookEdit':
      return { kind: 'edit', label: `editing ${short(str('file_path') || str('notebook_path'))}` }
    case 'Read':
      return { kind: 'read', label: `reading ${short(str('file_path'))}` }
    case 'Grep': case 'Glob':
      return { kind: 'read', label: `searching ${str('pattern').slice(0, 30)}` }
    case 'Bash': case 'PowerShell': {
      const cmd = str('command').trim().replace(/\s+/g, ' ')
      return { kind: 'bash', label: `running ${cmd.slice(0, 36)}${cmd.length > 36 ? '...' : ''}` }
    }
    case 'WebFetch': case 'WebSearch':
      return { kind: 'web', label: tool === 'WebSearch' ? 'searching the web' : 'reading a web page' }
    case 'Agent': case 'Task':
      return { kind: 'agent', label: `sending a helper: ${str('description').slice(0, 30)}` }
    case 'TodoWrite': case 'TaskCreate': case 'TaskUpdate':
      return { kind: 'plan', label: 'updating the plan' }
    case 'ExitPlanMode':
      return { kind: 'plan', label: 'showing you the plan' }
    case 'AskUserQuestion':
      return { kind: 'other', label: 'asking you a question' }
    default:
      return { kind: 'other', label: tool.startsWith('mcp__') ? `using ${tool.split('__')[1] || 'a tool'}` : `using ${tool}` }
  }
}

/** Which costume a helper wears in the room, from its subagent type. */
export function roleFor(type: string): string {
  const t = (type || '').toLowerCase()
  if (/explor|search|find/.test(t)) return 'explore'
  if (/plan|architect/.test(t)) return 'plan'
  if (/test|qa/.test(t)) return 'test'
  if (/review|critic/.test(t)) return 'review'
  if (/doc|writ/.test(t)) return 'docs'
  if (/secur|audit/.test(t)) return 'security'
  if (/code|dev|build|implement|general/.test(t)) return 'dev'
  return 'worker'
}

export function furFor(id: string): string {
  let h = 0
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0
  return FURS[h % FURS.length] ?? 'ginger'
}

export const kTok = (t: number) => (t >= 1000 ? `${Math.round(t / 1000)}k` : String(Math.round(t)))

/** A text bar: ▰▰▰▱▱▱ for 0..100. */
export function bar(pct: number, width = 10): string {
  const n = Math.max(0, Math.min(width, Math.round((pct / 100) * width)))
  return '▰'.repeat(n) + '▱'.repeat(width - n)
}

export function minutesLeft(ms: number): string {
  const m = Math.max(0, Math.round(ms / 60000))
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m} min`
}

export function resetText(iso: string | null, now: number): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (!Number.isFinite(t)) return ''
  const left = t - now
  if (left <= 0) return 'resetting now'
  return `resets in ${minutesLeft(left)}`
}

export function rateName(kind: string): string {
  return kind === 'five_hour' ? '5-hour limit' : kind === 'seven_day' ? 'Weekly limit'
    : kind === 'spend_limit' ? 'Spend limit' : kind.replace(/_/g, ' ')
}

/** Day, night or knight. Auto picks by the local hour. */
export function themeNow(pref: Theme, hour: number): 'day' | 'night' | 'knight' {
  if (pref !== 'auto') return pref
  return hour >= 20 || hour < 7 ? 'night' : 'day'
}

/** The first line of a text that isn't blank, trimmed. */
export function firstLine(text: string): string {
  return (String(text ?? '').split(/\r?\n/).find(l => l.trim()) ?? '').trim()
}

/** Plan limits in a steady order: 5-hour, weekly, then any other. */
export function sortLimits(limits: readonly Limit[]): Limit[] {
  const order = (k: string) => (k === 'five_hour' ? 0 : k === 'seven_day' ? 1 : 2)
  return [...limits].sort((a, b) => order(a.kind) - order(b.kind))
}

/** Which pixels.ts entry draws a pose: Knight's own where there is one, and two frames for work. */
export function rasterKey(theme: 'day' | 'night' | 'knight', pose: Pose, frame: 0 | 1, has: (key: string) => boolean): string {
  const base = pose === 'work' ? (frame ? 'work2' : 'work1') : pose
  return theme === 'knight' && has(`k-${base}`) ? `k-${base}` : base
}
