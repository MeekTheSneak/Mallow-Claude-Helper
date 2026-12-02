// The plugin as a session sees it: hooks below stand for the engine and the Mallow app.
import { expect, mock, test } from 'claude-code/testing'

import { PIXELS } from '../hooks/pixels'

const T0 = Date.parse('2026-12-01T15:00:00Z')
const R1 = '2026-12-01T18:00:00Z'
const APP = 'http://127.0.0.1:50123/'
const USAGE = { startedAt: 0, context: { tokens: 120_000, window: 200_000, percent: 60 },
  rateLimits: [{ kind: 'five_hour', percentUsed: 23, resetsAt: R1 }] }
const TURN = { answer: 'done', durationMs: 4000, isAborted: false, turnId: 't1', reason: 'answer' }

type Post = { url: string; headers: Record<string, string>; body: Record<string, any> }

function world(on: any, opts: { app?: boolean; ping?: string; store?: Record<string, unknown>; usage?: unknown } = {}) {
  const w = {
    clock: mock.clock(on, { now: T0 }),
    sid: 'sess-1', app: opts.app ?? true, ping: opts.ping ?? '{"app":"mallow","version":6}',
    fetches: 0, posts: [] as Post[], statuses: [] as (string | undefined)[], toasts: [] as string[],
    hang: false, freeze: false, resumeTo: '', opens: 0, blits: [] as Record<string, unknown>[], runs: [] as string[][], panes: [] as unknown[], agents: [] as unknown[],
  }
  mock.store(on, opts.store)
  mock.env(on, { HOME: 'C:\\Users\\tester', OS: 'Windows_NT' })
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('session.end', (_: unknown, e: { sessionId: string; reason: string }) => {
    if (e.reason === 'clear' || e.reason === 'resume') w.sid = w.resumeTo || 'sess-2'                   // the engine goes on under a new id
    return { sessionId: e.sessionId }
  })
  on('session.id', () => ({ value: w.sid }))
  on('session.usage', () => ({ value: opts.usage ?? USAGE }))
  on('command.register', () => ({ value: { command: 'mallow' } }))
  on('agent.list', () => ({ value: w.agents }))
  on('ui.open', () => { w.opens++; return { value: { isPlaced: true } } })
  on('ui.panes', () => ({ value: w.panes }))
  on('ui.status', (_: unknown, e: { text?: string }) => {
    if (w.freeze) return new Promise(() => {})
    w.statuses.push(e.text)
    return { value: undefined }
  })
  on('ui.toast', (_: unknown, e: { text: string }) => { w.toasts.push(e.text); return { value: undefined } })
  on('ui.blit', (_: unknown, e: Record<string, unknown>) => { w.blits.push(e); return { value: {} } })
  on('process.run', (_: unknown, e: { argv: string[] }) => {
    w.runs.push([...e.argv])
    return { value: { exitCode: 1, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('fs.read', (_: unknown, e: { path: string }) => {
    if (w.app && /[\\/]\.mallow[\\/]app\.json$/.test(e.path)) return { value: '{"port": 50123, "pid": 1, "version": 6}' }
    throw new Error('ENOENT: no such file')
  })
  on('http.fetch', (_: unknown, e: { url: string; init?: { headers?: Record<string, string>; body?: string } }) => {
    w.fetches++
    if (w.hang) return new Promise(() => {})                     // an app that took the connection and never answers
    if (!w.app) throw new Error('connect ECONNREFUSED')
    if (e.url.endsWith('/api/ping')) return { value: { status: 200, ok: true, headers: {}, text: w.ping } }
    w.posts.push({ url: e.url, headers: e.init?.headers ?? {}, body: JSON.parse(e.init?.body ?? '{}') })
    return { value: { status: 200, ok: true, headers: {}, text: '{"ok": true}' } }
  })
  on('prompt.submit', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('turn.complete', (_: unknown, e: { answer: string }) => ({ text: e.answer }))
  on('session.measure', (_: unknown, e: { changed: string[] }) => ({ changed: e.changed }))
  on('classic.PermissionRequest', () => ({}))
  on('classic.Notification', () => ({}))
  on('classic.SubagentStart', () => ({}))
  on('classic.SubagentStop', () => ({}))
  return w
}

type World = ReturnType<typeof world>

async function start($: any, w: World) {
  await $.session.start({ cwd: 'C:\\work\\app', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
}

// The conversation's rows, as the engine appends them: the model's tool call, then the tool's result.
let rows = 0
const rowId = () => `row-${++rows}`
async function toolStart($: any, tool: string, input: Record<string, unknown>, id: string, agentId?: string) {
  const message = { type: 'assistant', role: 'assistant', content: [{ type: 'tool_use', id, name: tool, input }] }
  const done = await $.session.append({ message, door: 'response', origin: { kind: 'model', model: 'm' }, uuid: rowId(), agentId } as never)
  expect(done.message).toEqual(message)                           // the row is stored as it came
}
async function toolEnd($: any, tool: string, id: string, agentId?: string, isError = false) {
  const message = { type: 'user', role: 'user', content: [{ type: 'tool_result', tool_use_id: id, content: 'ok', ...(isError ? { is_error: true } : {}) }] }
  const done = await $.session.append({ message, door: 'tool-result', origin: { kind: 'tool', tool }, uuid: rowId(), agentId } as never)
  expect(done.message).toEqual(message)
}

const PANE = (surface: string, placement = 'dock') => ({
  plugin: 'mallow', surface, component: 'Pane', requestId: 'mallow',
  props: { title: 'Mallow', isFocused: false, bodyColumns: 60, placement, scroll: { offset: 0, bodyRows: 40 }, view: {} },
}) as never

test('each state change is reported to the app with the protocol fields; nothing opens', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'Fix the login page\nand its tests' })
  await w.clock.settle()
  await toolStart($, 'Bash', { command: 'npm test' }, 'tu1')    // rows pass through untouched (checked inside)
  await w.clock.settle()
  await toolEnd($, 'Bash', 'tu1')
  await w.clock.settle()
  await toolStart($, 'Bash', { command: 'rm -rf build' }, 'tu2')
  await w.clock.settle()
  await $.classic.PermissionRequest({ tool_name: 'Bash', tool_input: { command: 'rm -rf build' } } as never)
  await w.clock.settle()
  await toolEnd($, 'Bash', 'tu2')
  await w.clock.settle()
  await $.turn.complete({ ...TURN, usage: { model: 'claude-opus-5-5', input_tokens: 10, cache_read_input_tokens: 110_000,
    cache_creation_input_tokens: 2000, output_tokens: 300, ephemeral_5m_input_tokens: 0, ephemeral_1h_input_tokens: 2000 } } as never)
  await w.clock.settle()
  const states = w.posts.map(p => p.body.state).filter((s, i, all) => i === 0 || s !== all[i - 1])
  expect(states).toEqual(['idle', 'working', 'needs_ok', 'working', 'your_turn'])
  const ask = w.posts.find(p => p.body.state === 'needs_ok')!
  expect(ask.url).toBe(`${APP}api/plugin/state`)
  expect(ask.headers).toEqual({ 'Content-Type': 'application/json', 'X-Mallow': '1' })
  expect(ask.body).toMatchObject({ v: 1, session: 'sess-1', cwd: 'C:\\work\\app', title: 'Fix the login page',
    waitReason: 'Bash wants approval', activityKind: 'bash' })
  expect(w.posts.at(-1)!.body).toMatchObject({ state: 'your_turn', model: 'claude-opus-5-5', activity: null,
    context: { tokens: 120_000, window: 200_000, percent: 60 }, cache: { lastTurnEnd: T0, ttlSeconds: 3600 },
    limits: [{ kind: 'five_hour', percent: 23, resetsAt: R1 }], sent: T0 })
  expect(w.statuses.at(-1)).toBe('Mallow: your turn · cache 1h left · ctx 60% · 5h 23%')
  expect(w.opens).toBe(0)
  expect(w.toasts).toEqual([])
})

test('a heartbeat every 15 s', async ($, on) => {
  const w = world(on)
  await start($, w)
  expect(w.posts).toHaveLength(1)
  await w.clock.advance(15_000)
  expect(w.posts).toHaveLength(2)
  await w.clock.advance(30_000)
  expect(w.posts).toHaveLength(4)
  expect(w.posts.every(p => p.body.state === 'idle')).toBe(true)
})

test('with no app running it waits a minute between tries and shows nothing', async ($, on) => {
  const w = world(on, { app: false })
  await start($, w)
  expect(w.fetches).toBe(1)                                      // one ping on the default port
  await w.clock.advance(45_000)
  expect(w.fetches).toBe(1)
  await w.clock.advance(15_000)
  expect(w.fetches).toBe(2)
  expect(w.posts).toEqual([])
  expect(w.toasts).toEqual([])
  expect(w.statuses.every(s => s === undefined || s.startsWith('Mallow: '))).toBe(true)
})

test('a port that answers but is not Mallow gets no report', async ($, on) => {
  const w = world(on, { ping: '{"name":"something else"}' })
  await start($, w)
  expect(w.fetches).toBe(2)                                      // the app file's port, then 47321
  expect(w.posts).toEqual([])
})

test('session.end reports ended, clears the status line and stops the heartbeat', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.session.end({ reason: 'prompt_input_exit', sessionId: 'sess-1', resume: { id: 'sess-1' } } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-1', state: 'ended' })
  expect(w.statuses.at(-1)).toBeUndefined()
  const n = w.posts.length
  await w.clock.advance(60_000)
  expect(w.posts).toHaveLength(n)
})

test('/clear ends the old conversation and reports the new one', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'first task' })
  await w.clock.settle()
  await $.session.end({ reason: 'clear', sessionId: 'sess-1', resume: { id: 'sess-1' } } as never)
  await w.clock.settle()
  expect(w.posts.slice(-2).map(p => [p.body.session, p.body.state, p.body.title]))
    .toEqual([['sess-1', 'ended', 'first task'], ['sess-2', 'idle', '']])
  await w.clock.advance(15_000)
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-2', state: 'idle' })
  expect(w.posts.slice(-3).every(p => p.body.session === 'sess-2' || p.body.state === 'ended')).toBe(true)
})

test('one toast when a plan limit passes 90%, once per limit window', async ($, on) => {
  const w = world(on)
  await start($, w)
  const measure = async (percentUsed: number, resetsAt: string) => {
    await $.session.measure({
      context: { tokens: 120_000, window: 200_000, percent: 60 }, rateLimits: [{ kind: 'five_hour', percentUsed, resetsAt }], changed: ['rateLimits'],
    } as never)
    await w.clock.settle()                                        // the state work runs behind the hook
  }
  await measure(85, R1)
  await measure(91, R1)
  await measure(96, R1)
  await w.clock.advance(15_000)
  expect(w.toasts).toEqual(['Mallow: your 5-hour limit is 91% used, resets in 3h 0m.'])
  await measure(92, '2026-12-01T23:00:00Z')
  expect(w.toasts).toHaveLength(2)
})

test('/mallow opens the pane; meter, theme, outfit and app answer', async ($, on) => {
  const w = world(on)
  await start($, w)
  const run = async (args: string) => (await $.command.run({ command: 'mallow', args } as never)).text
  expect(await run('')).toBe('Mallow is in the side pane.')
  expect(w.opens).toBe(1)
  const meter = await run('meter')
  expect(meter).toMatch(/^Context: 60% · 120k of 200k$/m)
  expect(meter).toMatch(/^5-hour limit: 23% used · resets in 3h 0m$/m)
  expect(await run('theme knight')).toBe('Theme: knight.')
  expect(await run('theme purple')).toBe('Themes: auto, day, night, knight. Now: knight.')
  expect(await run('outfit crown')).toBe('Mallow is wearing: crown.')
  expect(await run('app')).toBe(`Opened the Mallow app: ${APP}`)
  expect(w.runs).toEqual([['explorer.exe', APP]])
  expect(await run('dance')).toMatch(/^Try \/mallow/)
  const ui = await $.ui.mount(PANE('desktop'))
  expect(String((await ui.find({ type: 'Svg' }))?.props.source)).toContain('id="room-knight"')
  await ui.unmount()
})

test('terminal pane: the Raster Mallow, meters, a link to the app; frames swap only while open and working', async ($, on) => {
  const w = world(on)
  await start($, w)
  const ui = await $.ui.mount(PANE('terminal'))
  const raster = await ui.find({ type: 'Raster' })
  expect(raster?.key).toBe('mallow')
  expect(raster?.props).toMatchObject({ columns: 24, rows: 12, cells: PIXELS.idle })
  expect(await ui.find({ type: 'Text', text: 'Idle' })).toBeDefined()
  const context = (await ui.find({ type: 'Progress' })) ?? (await ui.find({ type: 'Text', text: /^Context: / }))
  expect(context?.text).toMatch(/Context/)                       // a Progress where the build has one, else text
  expect((await ui.find({ type: 'Link' }))?.props.href).toBe(APP)
  await ui.unmount()

  await $.prompt.submit({ text: 'go' })
  await w.clock.advance(1_000)
  expect(w.blits).toEqual([])                                     // the pane isn't open
  await $.turn.complete(TURN as never)
  w.panes = [{ id: 'mallow', title: 'Mallow', isShown: true, isFocused: false, isPlaced: true }]
  await $.prompt.submit({ text: 'again' })
  await w.clock.settle()
  await w.clock.advance(400)
  expect(w.blits[0]).toEqual({ requestId: 'mallow', key: 'mallow', cells: PIXELS.work2 })
  await w.clock.advance(400)
  expect(w.blits[1]!.cells).toBe(PIXELS.work1)
  await $.turn.complete(TURN as never)
  await w.clock.settle()
  const n = w.blits.length
  await w.clock.advance(2_000)
  expect(w.blits).toHaveLength(n)
})

test('desktop pane draws the room; the widget draws Mallow and one status line', async ($, on) => {
  const w = world(on)
  await start($, w)
  const ui = await $.ui.mount(PANE('desktop'))
  const svg = await ui.find({ type: 'Svg' })
  expect(String(svg?.props.source)).toContain('id="room-')
  expect(svg?.props.alt).toBe('Mallow is hanging out')
  expect(await ui.find({ type: 'Text', text: 'Idle' })).toBeDefined()
  await ui.press({ key: 'app' })
  expect(w.runs).toEqual([['explorer.exe', APP]])
  await ui.unmount()
  const vscode = await $.ui.mount(PANE('vscode'))
  expect(await vscode.find({ type: 'Text', text: 'Idle' })).toBeDefined()
  await vscode.unmount()
  const widget = await $.ui.mount(PANE('desktop', 'widget'))
  expect(String((await widget.find({ type: 'Svg' }))?.props.source)).toContain('viewBox="0 0 140 120"')
  expect((await widget.find({ type: 'Text' }))?.text).toBe('Mallow: idle · ctx 60% · 5h 23%')
  expect(await widget.find({ type: 'Button' })).toBeUndefined()
  expect(await widget.find({ type: 'Link' })).toBeUndefined()
  await widget.unmount()
})

test('helpers come from the Agent tool and from the agent list', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'look around' })
  await toolStart($, 'Agent', { description: 'find the parser', subagent_type: 'Explore', prompt: 'Find the parser.' }, 'tu-agent')
  await w.clock.settle()
  expect(w.posts.some(p => p.body.subagents.some((a: { label: string }) => a.label === 'find the parser'))).toBe(true)
  w.agents = [{ id: 'a1', type: 'Explore', description: 'find the parser', label: 'Reading parser.py', status: 'running' }]
  await $.classic.SubagentStart({ agent_id: 'a1', agent_type: 'Explore' } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.subagents).toEqual([{ id: 'a1', type: 'Explore', label: 'Reading parser.py' }])
  w.agents = []
  await $.classic.SubagentStop({ stop_hook_active: false, agent_id: 'a1', agent_transcript_path: '', agent_type: 'Explore' } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.subagents).toEqual([])
})

test('rows of a helper and a result with no start leave the session alone', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'go' })
  await w.clock.settle()
  await toolStart($, 'Bash', { command: 'make' }, 'h1', 'agent-1')
  await toolEnd($, 'Bash', 'h1', 'agent-1')
  await toolEnd($, 'Read', 'never-started')
  await w.clock.settle()
  expect(w.posts.map(p => p.body.activity)).toEqual([null, 'thinking'])
})

test('a permission prompt ends with the same tool result, errors included', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'go' })
  await toolStart($, 'Edit', { file_path: 'C:\work\app\a.py' }, 'e1')
  await $.classic.PermissionRequest({ tool_name: 'Edit', tool_input: {} } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ state: 'needs_ok', waitReason: 'Edit wants approval' })
  await toolEnd($, 'Edit', 'e1', undefined, true)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ state: 'working' })
})

test('a window another session already toasted for stays quiet (the store says so)', async ($, on) => {
  const high = { ...USAGE, rateLimits: [{ kind: 'five_hour', percentUsed: 95, resetsAt: R1 }] }
  const w = world(on, { usage: high, store: { toasted: { five_hour: { key: '2026-12-01T18:00:00.000Z', armed: false } } } })
  await start($, w)
  await w.clock.advance(15_000)
  expect(w.toasts).toEqual([])                                    // another session's toast, found in the store
})

test('the same high limit with an empty store does toast', async ($, on) => {
  const w = world(on, { usage: { ...USAGE, rateLimits: [{ kind: 'five_hour', percentUsed: 95, resetsAt: R1 }] } })
  await start($, w)
  await w.clock.advance(15_000)
  expect(w.toasts).toHaveLength(1)
})

// ---------------------------------------------------------------- the final review's fixes
const resumed = (w: World) => ({ reason: 'resume', sessionId: w.sid, resume: { id: w.sid } }) as never

test('/resume in the same process: the old conversation ends, the new one is reported and the heartbeat goes on', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'first task' })
  await w.clock.settle()
  await $.session.end(resumed(w))
  await w.clock.settle()
  expect(w.posts.slice(-2).map(p => [p.body.session, p.body.state])).toEqual([['sess-1', 'ended'], ['sess-2', 'idle']])
  expect(w.statuses.at(-1)).toMatch(/^Mallow: idle/)
  await w.clock.advance(15_000)
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-2', state: 'idle' })
  await $.prompt.submit({ text: 'second' })
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-2', state: 'working', title: 'second' })
})

test('a session.start after an ended snapshot starts it afresh; a reload mid-session keeps what it knew', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'go' })
  await w.clock.settle()
  await start($, w)                                               // a reload: the same conversation goes on
  expect(w.posts.at(-1)!.body.state).toBe('working')
  await $.session.end({ reason: 'other', sessionId: 'sess-1', resume: { id: 'sess-1' } } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('ended')
  w.sid = 'sess-3'
  await start($, w)
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-3', state: 'idle' })
})

test('no row, prompt, answer or turn waits for state work', async ($, on) => {
  const w = world(on)
  await start($, w)
  w.freeze = true                                                 // from here the state work never finishes
  await $.prompt.submit({ text: 'go' })                           // each of these still returns at once
  await toolStart($, 'Bash', { command: 'ls' }, 'q1')
  await toolEnd($, 'Bash', 'q1')
  const answer = await $.classic.PermissionRequest({ tool_name: 'Bash', tool_input: {} } as never)
  expect(answer).toBeDefined()
  await $.classic.Notification({ notification_type: 'idle_prompt', message: '' } as never)
  const text = await $.turn.complete(TURN as never)
  expect(text.text).toBe('done')
  await $.session.measure({ context: USAGE.context, rateLimits: USAGE.rateLimits, changed: ['rateLimits'] } as never)
})

test('a row without tool blocks does no state work', async ($, on) => {
  const w = world(on)
  await start($, w)
  const before = w.statuses.length
  await $.session.append({ message: { type: 'assistant', role: 'assistant', content: [{ type: 'text', text: 'hi' }] },
    door: 'response', origin: { kind: 'model', model: 'm' }, uuid: rowId() } as never)
  await w.clock.settle()
  expect(w.statuses).toHaveLength(before)
})

test('a fetch that never answers stops nothing: reports time out, back off 60 s, then go on', async ($, on) => {
  const w = world(on)
  await start($, w)
  const sent = w.posts.length
  const base = w.fetches
  w.hang = true
  await w.clock.advance(15_000)                                   // the heartbeat's post never gets an answer
  expect(w.fetches).toBe(base + 1)
  await w.clock.advance(45_000)                                   // timed out after 3 s: a failure, so a quiet minute follows
  expect(w.fetches).toBe(base + 1)
  w.hang = false
  await w.clock.advance(30_000)                                   // and Mallow reports again
  expect(w.posts.length).toBeGreaterThan(sent)
})

test('/mallow app does not hang on an app that never answers', async ($, on) => {
  const w = world(on)
  await start($, w)
  w.hang = true
  await w.clock.advance(61_000)                                   // let the known port go stale
  const run = $.command.run({ command: 'mallow', args: 'app' } as never)
  await w.clock.advance(10_000)
  expect((await run).text).toMatch(/^The Mallow app isn't running/)
})

test('/mallow answers are for the person alone', async ($, on) => {
  const w = world(on)
  await start($, w)
  for (const args of ['', 'meter', 'theme night', 'outfit crown', 'app', 'dance']) {
    expect((await $.command.run({ command: 'mallow', args } as never)).isTextDisplayOnly).toBe(true)
  }
})

test("a helper's tool result doesn't clear the main session's wait", async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'go' })
  await toolStart($, 'Read', { file_path: 'a.py' }, 'r-main')
  await $.classic.PermissionRequest({ tool_name: 'Read', tool_input: {} } as never)
  await toolStart($, 'Read', { file_path: 'b.py' }, 'r-helper', 'agent-1')
  await toolEnd($, 'Read', 'r-helper', 'agent-1')
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('needs_ok')
  await toolEnd($, 'Read', 'r-main')
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('working')
})

test("a helper's prompt answered after the main turn ended returns to your turn", async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.prompt.submit({ text: 'go' })
  await $.turn.complete(TURN as never)
  await w.clock.settle()
  await toolStart($, 'Edit', { file_path: 'a.py' }, 'e-helper', 'agent-1')
  await $.classic.PermissionRequest({ tool_name: 'Edit', tool_input: {}, agent_id: 'agent-1' } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('needs_ok')
  await toolEnd($, 'Edit', 'e-helper', 'agent-1')
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('your_turn')
})

test('a turn started by a slash command or a wake-up shows as working', async ($, on) => {
  const w = world(on)
  on('turn.start', (_: unknown, e: { turnId: string }) => ({ turnId: e.turnId }))
  await start($, w)
  await $.turn.start({ text: '', turnId: 't-wake' } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('working')
  await $.turn.complete(TURN as never)
  await w.clock.settle()
  await $.turn.start({ text: 'helper job', turnId: 't-h', agentId: 'agent-1' } as never)
  await w.clock.settle()
  expect(w.posts.at(-1)!.body.state).toBe('your_turn')            // a helper's turn is not the main thread's
})

test('the pane inline on the main screen keeps a still pose; docked, it animates', async ($, on) => {
  const w = world(on)
  await start($, w)
  w.panes = [{ id: 'mallow', title: 'Mallow', isShown: true, isFocused: false, isPlaced: true }]
  const inline = await $.ui.mount(PANE('terminal', 'inline'))
  await $.prompt.submit({ text: 'go' })
  await w.clock.settle()
  await w.clock.advance(2_000)
  expect(w.blits).toEqual([])
  await inline.unmount()
  await $.turn.complete(TURN as never)
  await w.clock.settle()
  const docked = await $.ui.mount(PANE('terminal', 'dock'))
  await $.prompt.submit({ text: 'again' })
  await w.clock.settle()
  await w.clock.advance(800)
  expect(w.blits.length).toBeGreaterThan(0)
  await docked.unmount()
})

test('resuming back to an earlier session (A, B, A) reports it again', async ($, on) => {
  const w = world(on)
  await start($, w)
  await $.session.end(resumed(w))                                 // A ends, B begins
  await w.clock.settle()
  w.resumeTo = 'sess-1'
  await $.session.end(resumed(w))                                 // B ends, A is back
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-1', state: 'idle' })
  await w.clock.advance(15_000)
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-1', state: 'idle' })
  await $.prompt.submit({ text: 'back again' })
  await w.clock.settle()
  expect(w.posts.at(-1)!.body).toMatchObject({ session: 'sess-1', state: 'working' })
})
