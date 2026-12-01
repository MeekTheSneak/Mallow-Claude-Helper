// Mallow's plugin state: what the status line, the reports and the pane draw from.

export type ActivityKind = 'edit' | 'read' | 'bash' | 'web' | 'agent' | 'plan' | 'think' | 'other'

export type Activity = { kind: ActivityKind; label: string }

/** A session's state, in the words of the app's protocol (spec 5.1). */
export type LiveState = 'working' | 'needs_ok' | 'your_turn' | 'idle' | 'ended'

export type Subagent = { id: string; type: string; label: string }

/** What state.ts knows about the session. Times are `$.clock.now()` milliseconds. */
export type Snapshot = {
  state: LiveState
  activity: Activity | null
  waitReason: string | null
  /** The tool a permission prompt is for, when known: that call finishing means it was answered. */
  waitTool: string | null
  subagents: Subagent[]
  /** When the state, the activity or the wait reason last changed. */
  changedAt: number
  /** When something last happened in the main conversation. */
  activeAt: number
  turnEndedAt: number | null
}

export type Limit = { kind: string; percent: number; resetsAt: string | null }

/** The session's meters: from `$.session.usage()`, `session.measure` and each turn's usage. */
export type Meters = {
  model: string
  ctxTokens: number
  ctxWindow: number
  ctxPct: number | null
  hitRate: number | null
  ttlSeconds: number
  /** True once a turn said which cache lifetime it wrote, so the guess from the plan stops. */
  ttlFromTurn: boolean
  limits: Limit[]
  costUsd: number | null
  /** The last tick's time: the pane redraws on it, so countdowns move. */
  now: number
}

export type Theme = 'auto' | 'day' | 'night' | 'knight'

export type Style = { theme: Theme; outfit: string }

/** Which picture of Mallow: one per state, asleep after a long idle. */
export type Pose = 'idle' | 'work' | 'alert' | 'turn' | 'sleep'

// ---- 1.0 shapes, used by the 1.0 register.tsx until Task 8 replaces it ----

export type Mode = 'idle' | 'work' | 'turn' | 'sleep' | 'alert' | 'eat' | 'dance' | 'pet'

export type Scene = { mode: Mode; busy: boolean; activity: Activity | null; at: number; bug: boolean; nonce: number }

export type Baby = { id: string; agentId: string | null; role: string; label: string; fur: string }

export type RateWindow = { kind: string; pct: number; resetsAt: string | null }

export type Meter = {
  model: string
  ctxTokens: number
  ctxWindow: number
  ctxPct: number
  hit: number | null
  rates: RateWindow[]
  usd: number | null
  lastEnd: number | null
  ttl: number
  now: number
}

export type FileRow = { path: string; abs: string; status: string; add: number; del: number }

export type Alert = { id: string; title: string; detail: string }

export type Prefs = { theme: Theme; outfit: string; sound: boolean; files: boolean }

export type Journal = { turns: number; edits: number; commands: number; fixes: number }

export type Pet = { mood: number; energy: number; streak: number; lastDay: string; fedAt: number }

declare module 'claude-code' {
  interface PluginState {
    mallow: {
      live: Snapshot
      meters: Meters
      style: Style
      app: string | null
      // 1.0 keys, removed in Task 8
      scene: Scene
      crew: Baby[]
      meter: Meter
      files: FileRow[]
      alerts: Alert[]
      seen: string[]
      prefs: Prefs
      journal: Journal
      pet: Pet
    }
  }
}
