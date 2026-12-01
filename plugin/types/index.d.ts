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
  /** The helper a permission prompt is for (null: the main conversation). */
  waitAgent: string | null
  /** Where the session returns to when the wait ends. */
  waitBack: 'working' | 'your_turn' | 'idle'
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

declare module 'claude-code' {
  interface PluginState {
    mallow: {
      live: Snapshot
      meters: Meters
      style: Style
      /** The running desktop app's address, or null. */
      app: string | null
    }
  }
}
