import { expect, test } from 'claude-code/testing'

import {
  ANSWERED_NOTES, IDLE_NOTES, NEEDS_OK_NOTES, YOUR_TURN_MS, initial, poseOf, reduce, reportWorthy, subagentsFrom,
} from '../hooks/state'
import type { StateEvent } from '../hooks/state'
import type { Snapshot } from '../types'

const T = 1_000_000
const play = (events: StateEvent[], from: Snapshot = initial(T)) => events.reduce((s, ev) => reduce(s, ev), from)
const bash = (at: number, command: string, agentId?: string): StateEvent =>
  ({ type: 'toolStart', at, tool: 'Bash', id: `t${at}`, input: { command }, agentId })
const finish = (at: number, tool = 'Bash', agentId?: string): StateEvent => ({ type: 'toolEnd', at, tool, id: `t${at}`, agentId })
const note = (at: number, kind: string, message = ''): StateEvent => ({ type: 'notification', at, kind, message })

test('a prompt, a tool call and the end of the turn', () => {
  let s = initial(T)
  expect([s.state, s.activity, s.changedAt]).toEqual(['idle', null, T])
  s = reduce(s, { type: 'prompt', at: T + 1 })
  expect([s.state, s.activity]).toEqual(['working', { kind: 'think', label: 'thinking' }])
  s = reduce(s, bash(T + 2, 'npm test'))
  expect([s.state, s.activity, s.changedAt]).toEqual(['working', { kind: 'bash', label: 'running npm test' }, T + 2])
  s = reduce(s, finish(T + 3))
  expect([s.state, s.changedAt]).toEqual(['working', T + 2])
  s = reduce(s, { type: 'turnEnd', at: T + 4 })
  expect(s).toMatchObject({ state: 'your_turn', activity: null, waitReason: null, turnEndedAt: T + 4, activeAt: T + 4 })
})

test('a permission request waits for its tool, and that call finishing answers it', () => {
  let s = play([{ type: 'prompt', at: T }, bash(T + 1, 'rm -rf build'), { type: 'permission', at: T + 2, tool: 'Bash' }])
  expect(s).toMatchObject({ state: 'needs_ok', waitReason: 'Bash wants approval', waitTool: 'Bash' })
  s = reduce(s, { type: 'toolStart', at: T + 3, tool: 'Read', id: 'r1', input: { file_path: '/w/a.ts' } })
  expect(s.state).toBe('needs_ok')                            // another call starting doesn't answer it
  s = reduce(s, finish(T + 4, 'Read'))
  expect(s.state).toBe('needs_ok')                            // nor does another tool finishing
  s = reduce(s, finish(T + 5, 'Bash'))
  expect(s).toMatchObject({ state: 'working', waitReason: null, waitTool: null })
  const helper = play([{ type: 'prompt', at: T }, { type: 'permission', at: T + 1, tool: 'Edit', agentId: 'agent-1' }])
  expect(reduce(helper, finish(T + 2, 'Edit', 'agent-1')).state).toBe('working')   // a helper's prompt: its own result answers it
})

test("a helper's result doesn't answer the main session's prompt, and the other way round", () => {
  const main = play([{ type: 'prompt', at: T }, { type: 'permission', at: T + 1, tool: 'Read' }])
  expect(reduce(main, finish(T + 2, 'Read', 'agent-1')).state).toBe('needs_ok')    // a helper's Read result
  expect(reduce(main, finish(T + 3, 'Read')).state).toBe('working')                // the main thread's own
  const helper = play([{ type: 'prompt', at: T }, { type: 'permission', at: T + 1, tool: 'Read', agentId: 'agent-1' }])
  expect(reduce(helper, finish(T + 2, 'Read')).state).toBe('needs_ok')             // main's Read isn't the helper's
  expect(reduce(helper, finish(T + 3, 'Read', 'agent-2')).state).toBe('needs_ok')  // nor another helper's
  const note1 = play([{ type: 'prompt', at: T }, note(T + 1, 'permission_prompt', 'Claude needs your permission')])
  expect(reduce(note1, finish(T + 2, 'Bash', 'agent-1')).state).toBe('needs_ok')   // a wait known only by its notification
  expect(reduce(note1, finish(T + 3, 'Bash')).state).toBe('working')
})

test('a prompt answered after the main turn ended goes back to your turn', () => {
  const ended = play([{ type: 'prompt', at: T }, { type: 'turnEnd', at: T + 1 },
    { type: 'permission', at: T + 2, tool: 'Edit', agentId: 'agent-1' }])
  expect(ended.state).toBe('needs_ok')
  expect(reduce(ended, finish(T + 3, 'Edit', 'agent-1'))).toMatchObject({ state: 'your_turn', waitReason: null })
  const byNote = play([{ type: 'prompt', at: T }, { type: 'turnEnd', at: T + 1 }, note(T + 2, 'elicitation_dialog', 'asks')])
  expect(reduce(byNote, note(T + 3, 'elicitation_complete')).state).toBe('your_turn')
})

test('an event that changes nothing returns the same object', () => {
  const s = play([{ type: 'prompt', at: T }, bash(T + 1, 'ls')])
  expect(reduce(s, finish(T + 2))).toBe(s)
  expect(reduce(s, { type: 'tick', at: T + 3 })).toBe(s)
})

test('notification types sent by Claude Code 2.1.322 and 2.1.330', () => {
  expect(NEEDS_OK_NOTES).toEqual(['permission_prompt', 'worker_permission_prompt', 'elicitation_dialog', 'elicitation_url_dialog'])
  expect(ANSWERED_NOTES).toEqual(['elicitation_complete', 'elicitation_response'])
  expect(IDLE_NOTES).toEqual(['idle_prompt'])
  const working = play([{ type: 'prompt', at: T }])
  expect(reduce(working, note(T + 9, 'permission_prompt', 'Claude needs your permission to use Bash')))
    .toMatchObject({ state: 'needs_ok', waitReason: 'Claude needs your permission to use Bash', waitTool: null })
  const asked = reduce(working, { type: 'permission', at: T + 1, tool: 'Bash' })
  expect(reduce(asked, note(T + 7, 'permission_prompt', 'Claude needs your permission to use Bash')).waitReason).toBe('Bash wants approval')
  const mcp = reduce(working, note(T + 9, 'elicitation_dialog', 'github asks for a repository'))
  expect(mcp.state).toBe('needs_ok')
  expect(reduce(mcp, note(T + 10, 'elicitation_complete')).state).toBe('working')
  expect(reduce(working, note(T + 9, 'idle_prompt', 'Claude is waiting for your input'))).toMatchObject({ state: 'your_turn', turnEndedAt: T + 9 })
  const turn = play([{ type: 'prompt', at: T }, { type: 'turnEnd', at: T + 1 }])
  expect(reduce(turn, note(T + 60_000, 'idle_prompt'))).toEqual(turn)
  expect(reduce(initial(T), note(T + 1, 'idle_prompt'))).toEqual(initial(T))
  for (const other of ['auth_success', 'agent_completed', 'agent_needs_input', 'computer_use_enter', 'push_notification', 'plugin_notification']) {
    expect(reduce(working, note(T + 9, other))).toEqual(working)
  }
})

test('AskUserQuestion waits on the person until it is answered', () => {
  let s = play([{ type: 'prompt', at: T }, { type: 'toolStart', at: T + 1, tool: 'AskUserQuestion', id: 'q1', input: {} }])
  expect(s).toMatchObject({ state: 'needs_ok', waitReason: 'Claude asked you a question' })
  s = reduce(s, { type: 'toolEnd', at: T + 2, tool: 'AskUserQuestion', id: 'q1' })
  expect(s.state).toBe('working')
})

test("a helper's own calls and turns don't change the session's state", () => {
  const turn = play([{ type: 'prompt', at: T }, { type: 'turnEnd', at: T + 1 }])
  expect(reduce(turn, bash(T + 2, 'ls', 'agent-1'))).toEqual(turn)
  expect(reduce(turn, finish(T + 3, 'Bash', 'agent-1'))).toEqual(turn)
  expect(reduce(turn, { type: 'turnEnd', at: T + 4, agentId: 'agent-1' })).toEqual(turn)
})

test('helpers: added by the Agent tool, then kept by the agent list', () => {
  let s = reduce(play([{ type: 'prompt', at: T }]),
    { type: 'toolStart', at: T + 1, tool: 'Agent', id: 'toolu_1', input: { description: 'find the parser', subagent_type: 'Explore' } })
  expect(s.subagents).toEqual([{ id: 'toolu_1', type: 'Explore', label: 'find the parser' }])
  expect(s.activity).toEqual({ kind: 'agent', label: 'sending a helper: find the parser' })
  const listed = subagentsFrom([
    { id: 'a1', type: 'Explore', description: 'find the parser', label: 'Reading parser.py\nmore', status: 'running' },
    { id: 'a2', type: 'Plan', description: 'nested', status: 'running', parentId: 'a1' },
    { id: 'a3', type: 'general-purpose', description: 'done already', status: 'completed' },
  ] as never)
  expect(listed).toEqual([{ id: 'a1', type: 'Explore', label: 'Reading parser.py' }])
  s = reduce(s, { type: 'agents', at: T + 2, list: listed })
  expect(s.subagents).toEqual(listed)
  s = reduce(s, { type: 'toolEnd', at: T + 3, tool: 'Agent', id: 'toolu_1' })
  expect(s.subagents).toEqual(listed)                          // the list says when a1 is done, not the call
  expect(reduce(s, { type: 'agents', at: T + 4, list: [] }).subagents).toEqual([])
})

test('your turn becomes idle after 30 minutes, and Mallow falls asleep', () => {
  const s = play([{ type: 'prompt', at: T }, { type: 'turnEnd', at: T + 1 }])
  expect(reduce(s, { type: 'tick', at: T + YOUR_TURN_MS }).state).toBe('your_turn')
  const idle = reduce(s, { type: 'tick', at: T + 1 + YOUR_TURN_MS })
  expect(idle.state).toBe('idle')
  expect(poseOf(idle, T + 1 + YOUR_TURN_MS)).toBe('sleep')
  expect(poseOf(initial(T), T + 60_000)).toBe('idle')
  expect(poseOf(initial(T), T + YOUR_TURN_MS)).toBe('sleep')
  expect(poseOf(play([{ type: 'prompt', at: T }]), T)).toBe('work')
  expect(poseOf(play([{ type: 'prompt', at: T }, { type: 'permission', at: T, tool: 'Bash' }]), T)).toBe('alert')
  expect(poseOf(s, T + 2)).toBe('turn')
})

test('ended is final until /clear starts over', () => {
  const ended = play([{ type: 'prompt', at: T }, { type: 'end', at: T + 1 }])
  expect(ended).toMatchObject({ state: 'ended', activity: null, subagents: [] })
  const later: StateEvent[] = [{ type: 'prompt', at: T + 2 }, bash(T + 3, 'ls'), { type: 'turnEnd', at: T + 4 }, { type: 'tick', at: T + 5 }]
  for (const ev of later) expect(reduce(ended, ev)).toEqual(ended)
  expect(reduce(ended, { type: 'clear', at: T + 6 })).toEqual(initial(T + 6))
})

test('what counts as a change worth reporting', () => {
  const s = play([{ type: 'prompt', at: T }])
  expect(reportWorthy(s, { ...s, activeAt: T + 5 })).toBe(false)
  expect(reportWorthy(s, { ...s, state: 'needs_ok' })).toBe(true)
  expect(reportWorthy(s, { ...s, activity: { kind: 'read', label: 'reading a.ts' } })).toBe(true)
  expect(reportWorthy(s, { ...s, waitReason: 'x' })).toBe(true)
  expect(reportWorthy(s, { ...s, subagents: [{ id: 'a', type: '', label: 'x' }] })).toBe(true)
})
