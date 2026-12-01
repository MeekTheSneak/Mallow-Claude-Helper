// Mallow's state machine (spec 5.2): what each session event means for the session's state.
// Pure: no `$`, so every rule is tested on its own (plugin/tests/state.test.ts).
import type { AgentInfo } from 'claude-code'

import type { Pose, Snapshot, Subagent } from '../types'
import { activityFor, firstLine } from './logic'

export const YOUR_TURN_MS = 30 * 60_000
export const MAX_SUBAGENTS = 20

/** classic.Notification `notification_type` values, as Claude Code 2.1.322 and 2.1.330 send them. */
export const NEEDS_OK_NOTES: readonly string[] = ['permission_prompt', 'worker_permission_prompt', 'elicitation_dialog', 'elicitation_url_dialog']
export const ANSWERED_NOTES: readonly string[] = ['elicitation_complete', 'elicitation_response']
export const IDLE_NOTES: readonly string[] = ['idle_prompt']

const AGENT_TOOLS = ['Agent', 'Task']
const ASK_TOOL = 'AskUserQuestion'
const RUNNING = ['pending', 'running', 'waiting']

export type StateEvent =
  | { type: 'prompt'; at: number }
  | { type: 'toolStart'; at: number; tool: string; id: string; input: Record<string, unknown>; agentId?: string }
  | { type: 'toolEnd'; at: number; tool: string; id: string; agentId?: string }
  | { type: 'permission'; at: number; tool: string }
  | { type: 'notification'; at: number; kind: string; message: string }
  | { type: 'turnEnd'; at: number; agentId?: string }
  | { type: 'agents'; at: number; list: Subagent[] }
  | { type: 'tick'; at: number }
  | { type: 'end'; at: number }
  | { type: 'clear'; at: number }

export function initial(at: number): Snapshot {
  return { state: 'idle', activity: null, waitReason: null, waitTool: null, subagents: [], changedAt: at, activeAt: at, turnEndedAt: null }
}

/** `s` with `change` applied; `changedAt` moves only when the state, the activity or the wait reason does. */
function step(s: Snapshot, at: number, change: Partial<Snapshot>): Snapshot {
  const next = { ...s, ...change }
  const moved = next.state !== s.state || next.activity?.label !== s.activity?.label || next.waitReason !== s.waitReason
  return moved ? { ...next, changedAt: at } : next
}

const str = (input: Record<string, unknown>, key: string) => (typeof input[key] === 'string' ? (input[key] as string) : '')

const subKey = (list: readonly Subagent[]) => list.map(a => `${a.id}\u0000${a.type}\u0000${a.label}`).join('\u0001')

export function reduce(s: Snapshot, ev: StateEvent): Snapshot {
  if (ev.type === 'clear') return initial(ev.at)
  if (s.state === 'ended') return s
  switch (ev.type) {
    case 'prompt':
      return step(s, ev.at, { state: 'working', activity: { kind: 'think', label: 'thinking' }, waitReason: null, waitTool: null, activeAt: ev.at })
    case 'toolStart': {
      if (ev.agentId) return s                                     // a helper's own call: its row says what it does
      const subagents = AGENT_TOOLS.includes(ev.tool) && ev.id
        ? [...s.subagents.filter(a => a.id !== ev.id),
            { id: ev.id, type: str(ev.input, 'subagent_type'), label: firstLine(str(ev.input, 'description')).slice(0, 120) || 'helping out' }]
            .slice(-MAX_SUBAGENTS)
        : s.subagents
      const activity = activityFor(ev.tool, ev.input)
      if (ev.tool === ASK_TOOL) {
        return step(s, ev.at, { state: 'needs_ok', activity, waitReason: 'Claude asked you a question', waitTool: ASK_TOOL, subagents, activeAt: ev.at })
      }
      if (s.state === 'needs_ok') return step(s, ev.at, { activity, subagents, activeAt: ev.at })
      return step(s, ev.at, { state: 'working', activity, waitReason: null, waitTool: null, subagents, activeAt: ev.at })
    }
    case 'toolEnd': {
      const subagents = !ev.agentId && AGENT_TOOLS.includes(ev.tool) ? s.subagents.filter(a => a.id !== ev.id) : s.subagents
      const answered = s.state === 'needs_ok' && (s.waitTool === null || s.waitTool === ev.tool)
      return answered
        ? step(s, ev.at, { state: 'working', waitReason: null, waitTool: null, subagents, activeAt: ev.at })
        : step(s, ev.at, { subagents })
    }
    case 'permission':
      return step(s, ev.at, { state: 'needs_ok', waitReason: `${ev.tool} wants approval`, waitTool: ev.tool, activeAt: ev.at })
    case 'notification': {
      if (NEEDS_OK_NOTES.includes(ev.kind)) {
        if (s.state === 'needs_ok') return s                       // the prompt it is about is already known
        return step(s, ev.at, { state: 'needs_ok', waitReason: (firstLine(ev.message) || 'Claude is waiting for you').slice(0, 200), waitTool: null, activeAt: ev.at })
      }
      if (ANSWERED_NOTES.includes(ev.kind) && s.state === 'needs_ok' && s.waitTool === null) {
        return step(s, ev.at, { state: 'working', waitReason: null, activeAt: ev.at })
      }
      if (IDLE_NOTES.includes(ev.kind) && s.state === 'working') {
        return step(s, ev.at, { state: 'your_turn', activity: null, waitReason: null, waitTool: null, turnEndedAt: ev.at })
      }
      return s
    }
    case 'turnEnd':
      if (ev.agentId) return s
      return step(s, ev.at, { state: 'your_turn', activity: null, waitReason: null, waitTool: null, turnEndedAt: ev.at, activeAt: ev.at })
    case 'agents':
      return subKey(s.subagents) === subKey(ev.list) ? s : { ...s, subagents: ev.list.slice(0, MAX_SUBAGENTS) }
    case 'tick':
      return s.state === 'your_turn' && ev.at - (s.turnEndedAt ?? s.changedAt) >= YOUR_TURN_MS ? step(s, ev.at, { state: 'idle' }) : s
    case 'end':
      return step(s, ev.at, { state: 'ended', activity: null, waitReason: null, waitTool: null, subagents: [] })
    default:
      return s
  }
}

/** True when the app should hear about the change: state, activity, wait reason or helpers. */
export function reportWorthy(a: Snapshot, b: Snapshot): boolean {
  return a.state !== b.state || a.activity?.label !== b.activity?.label || a.waitReason !== b.waitReason
    || subKey(a.subagents) !== subKey(b.subagents)
}

export function poseOf(s: Snapshot, now: number): Pose {
  switch (s.state) {
    case 'working': return 'work'
    case 'needs_ok': return 'alert'
    case 'your_turn': return 'turn'
    default: return now - s.activeAt >= YOUR_TURN_MS ? 'sleep' : 'idle'
  }
}

/** The main conversation's helpers still at work, from `$.agent.list()` (background ones too). */
export function subagentsFrom(list: readonly AgentInfo[]): Subagent[] {
  return list
    .filter(a => !a.parentId && RUNNING.includes(String(a.status)))
    .slice(0, MAX_SUBAGENTS)
    .map(a => ({
      id: String(a.id),
      type: String(a.type ?? ''),
      label: firstLine(String((a as { label?: string }).label || a.description || '')).slice(0, 120) || 'working',
    }))
}
