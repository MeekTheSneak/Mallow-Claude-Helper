import { expect, test } from 'claude-code/testing'

import { FETCH_TIMEOUT_MS, RETRY_MS, appFilePaths, buildReport, isMallowPing, newLink, portFrom, postReport } from '../hooks/report'
import { initial, reduce } from '../hooks/state'
import {
  EMPTY_METERS, applyTurn, applyUsage, headline, limitToasts, meterRows, meterText, paneLines, shortTime, statusText,
} from '../hooks/status'
import type { Meters, Snapshot } from '../types'

const NOW = Date.parse('2026-12-01T15:00:00Z')
const R1 = '2026-12-01T18:00:00Z'
const MIN = 60_000
const meters: Meters = {
  ...EMPTY_METERS, model: 'claude-opus-5-5', ctxTokens: 68_000, ctxWindow: 200_000, ctxPct: 34, hitRate: 0.94,
  ttlSeconds: 3600, ttlFromTurn: true, now: NOW,
  limits: [{ kind: 'seven_day', percent: 41, resetsAt: '2026-12-03T15:00:00Z' }, { kind: 'five_hour', percent: 23, resetsAt: R1 }],
}
const snap = (patch: Partial<Snapshot>): Snapshot => ({ ...initial(NOW), activeAt: patch.turnEndedAt ?? NOW, ...patch })

test('the status line, as the spec spells it', () => {
  expect(statusText(snap({ state: 'working', turnEndedAt: NOW - 8 * MIN, activeAt: NOW - 8 * MIN }), meters, NOW)).toBe('Mallow: working · ctx 34% · cache 52m · 5h 23%')
  // each request refreshes the cache: while working it counts from the latest activity, not the last turn's end
  expect(statusText(snap({ state: 'working', turnEndedAt: NOW - 90 * MIN, activeAt: NOW - 2 * MIN }), meters, NOW)).toBe('Mallow: working · ctx 34% · cache 58m · 5h 23%')
  expect(statusText(snap({ state: 'needs_ok', waitReason: 'Bash wants approval' }), meters, NOW)).toBe('Mallow: needs your OK')
  expect(statusText(snap({ state: 'your_turn', turnEndedAt: NOW - 56 * MIN }), meters, NOW)).toBe('Mallow: your turn · cache 4m left · ctx 34% · 5h 23%')
  expect(statusText(snap({ state: 'your_turn', turnEndedAt: NOW - 70 * MIN }), meters, NOW)).toBe('Mallow: your turn · cache cold · ctx 34% · 5h 23%')
  expect(statusText(snap({ state: 'idle' }), EMPTY_METERS, NOW)).toBe('Mallow: idle')
  expect(statusText(snap({ state: 'ended' }), meters, NOW)).toBeUndefined()
})

test('the status line stays within 60 characters', () => {
  const big = { ...meters, ctxPct: 100, limits: [{ kind: 'five_hour', percent: 100, resetsAt: R1 }] }
  for (const state of ['working', 'needs_ok', 'your_turn', 'idle'] as const) {
    expect((statusText(snap({ state, turnEndedAt: NOW - MIN }), big, NOW) ?? '').length).toBeLessThanOrEqual(60)
  }
})

test('short times', () => {
  expect([shortTime(52 * MIN), shortTime(4 * MIN - 1), shortTime(1), shortTime(60 * MIN), shortTime(75 * MIN)])
    .toEqual(['52m', '4m', '1m', '1h', '1h 15m'])
})

test('the headline names what the session is doing', () => {
  expect(headline(snap({ state: 'working', activity: { kind: 'bash', label: 'running npm test' } }))).toBe('Working: running npm test')
  expect(headline(snap({ state: 'working' }))).toBe('Working: thinking')
  expect(headline(snap({ state: 'needs_ok', waitReason: 'Bash wants approval' }))).toBe('Needs your OK: Bash wants approval')
  expect(headline(snap({ state: 'your_turn' }))).toBe('Your turn')
  expect(headline(snap({ state: 'idle' }))).toBe('Idle')
})

test('meters for the pane and /mallow meter', () => {
  const rows = meterRows(snap({ state: 'your_turn', turnEndedAt: NOW - 10 * MIN }), meters, NOW)
  expect(rows.map(r => r.label)).toEqual(['Context', 'Cache', '5-hour limit', 'Weekly limit'])
  expect(rows[0]).toEqual({ key: 'context', label: 'Context', value: 34, max: 100, valueText: '34% · 68k of 200k' })
  expect(rows[1]).toEqual({ key: 'cache', label: 'Cache', value: 50 * MIN, max: 60 * MIN, valueText: '50m left · 94% from cache last turn' })
  expect(rows[2]!.valueText).toBe('23% used · resets in 3h 0m')
  expect(meterText(snap({}), EMPTY_METERS, NOW)).toBe('Context: no reading yet\nCache: warms up with the first turn')
  const api = { ...EMPTY_METERS, costUsd: 1.234 }
  expect(meterRows(snap({}), api, NOW).at(-1)).toEqual({ key: 'cost', label: 'Cost', value: null, max: 1, valueText: '$1.23 so far (an estimate)' })
})

test('usage readings become meters', () => {
  const sub = applyUsage(EMPTY_METERS, { context: { tokens: 120_000, window: 200_000, percent: 60 }, rateLimits: [{ kind: 'five_hour', percentUsed: 23, resetsAt: R1 }] })
  expect(sub).toMatchObject({ ctxTokens: 120_000, ctxWindow: 200_000, ctxPct: 60, ttlSeconds: 3600, limits: [{ kind: 'five_hour', percent: 23, resetsAt: R1 }] })
  expect(applyUsage(sub, { context: { window: 200_000 }, rateLimits: [] }).limits).toEqual(sub.limits)
  const api = applyUsage(EMPTY_METERS, { context: { window: 200_000 }, rateLimits: [], cost: { usd: 0.5 } })
  expect([api.ttlSeconds, api.costUsd]).toEqual([300, 0.5])
  const turned = applyTurn(api, { model: 'claude-opus-5-5', input_tokens: 10, cache_read_input_tokens: 90, cache_creation_input_tokens: 0 })
  expect([turned.model, turned.hitRate, turned.ttlSeconds, turned.ttlFromTurn]).toEqual(['claude-opus-5-5', 0.9, 300, false])
  const hour = applyTurn(api, { input_tokens: 0, cache_read_input_tokens: 0, cache_creation_input_tokens: 500, ephemeral_1h_input_tokens: 500, ephemeral_5m_input_tokens: 0 })
  expect([hour.ttlSeconds, hour.ttlFromTurn]).toEqual([3600, true])
  expect(applyUsage(hour, { context: { window: 200_000 }, rateLimits: [] }).ttlSeconds).toBe(3600)
})

test('one toast per limit window, from 90%', () => {
  const lim = (percent: number, resetsAt: string | null = R1) => [{ kind: 'five_hour', percent, resetsAt }]
  expect(limitToasts(lim(89.9), {}, NOW).toasts).toEqual([])
  const first = limitToasts(lim(91), {}, NOW)
  expect(first.toasts).toEqual([{ kind: 'five_hour', window: '2026-12-01T18:00:00.000Z', text: 'Mallow: your 5-hour limit is 91% used, resets in 3h 0m.' }])
  expect(first.fired).toEqual({ five_hour: { key: '2026-12-01T18:00:00.000Z', armed: false } })
  // not again at 95, nor with resetsAt jitter inside the same hour
  const again = limitToasts(lim(95, '2026-12-01T18:00:07Z'), first.fired, NOW)
  expect(again.toasts).toEqual([])
  expect(again.fired).toEqual(first.fired)
  // re-arms below 80 and fires again
  const dropped = limitToasts(lim(70), first.fired, NOW)
  expect(dropped.toasts).toEqual([])
  expect(dropped.fired.five_hour).toEqual({ key: '2026-12-01T18:00:00.000Z', armed: true })
  expect(limitToasts(lim(92), dropped.fired, NOW).toasts).toHaveLength(1)
  // between 80 and 90 stays disarmed
  expect(limitToasts(lim(85), first.fired, NOW).fired.five_hour!.armed).toBe(false)
  // a new window (another hour) re-arms
  expect(limitToasts(lim(93, '2026-12-01T23:00:00Z'), first.fired, NOW).toasts).toHaveLength(1)
  // no reset time: once, then quiet until it drops below 80
  const none = limitToasts([{ kind: 'seven_day', percent: 95, resetsAt: null }], {}, NOW)
  expect(none.toasts[0]!.text).toBe('Mallow: your weekly limit is 95% used.')
  expect(limitToasts([{ kind: 'seven_day', percent: 96, resetsAt: null }], none.fired, NOW).toasts).toEqual([])
  const low = limitToasts([{ kind: 'seven_day', percent: 10, resetsAt: null }], none.fired, NOW)
  expect(limitToasts([{ kind: 'seven_day', percent: 91, resetsAt: null }], low.fired, NOW).toasts).toHaveLength(1)
})

test('the report carries the protocol fields, cut to what the app keeps', () => {
  const s = reduce(reduce(initial(NOW), { type: 'prompt', at: NOW }), { type: 'permission', at: NOW, tool: 'Bash' })
  expect(buildReport({ session: 'sess-1', cwd: 'C:\\work\\app', title: 'Fix the login page', snap: s, meters, now: NOW })).toEqual({
    v: 1, session: 'sess-1', cwd: 'C:\\work\\app', title: 'Fix the login page', state: 'needs_ok',
    activity: 'thinking', activityKind: 'think', waitReason: 'Bash wants approval', subagents: [],
    model: 'claude-opus-5-5', context: { tokens: 68_000, window: 200_000, percent: 34 },
    cache: { lastTurnEnd: null, ttlSeconds: 3600, hitRate: 0.94 },
    limits: [{ kind: 'seven_day', percent: 41, resetsAt: '2026-12-03T15:00:00Z' }, { kind: 'five_hour', percent: 23, resetsAt: R1 }],
    costUsd: null, sent: NOW,
  })
  const long = 'x'.repeat(5000)
  const huge = buildReport({
    session: long, cwd: long, title: long, now: NOW,
    snap: { ...s, waitReason: long, activity: { kind: 'other', label: long },
      subagents: Array.from({ length: 50 }, (_, i) => ({ id: `${i}${long}`, type: long, label: long })) },
    meters: { ...meters, model: long, limits: Array.from({ length: 10 }, () => ({ kind: long, percent: 1, resetsAt: long })) },
  })
  expect(bytes(huge)).toBeLessThanOrEqual(12_000)
  expect(huge.subagents).toHaveLength(20)
  const answered = reduce(s, { type: 'toolEnd', at: NOW, tool: 'Bash', id: 'x' })
  expect(buildReport({ session: 's', cwd: '', title: '', snap: answered, meters, now: NOW }).waitReason).toBeNull()
})

const bytes = (b: unknown) => new TextEncoder().encode(JSON.stringify(b)).length

test('the 16 KB cap counts bytes: CJK labels on 20 helpers are trimmed to fit', () => {
  const cjk = '日本語'.repeat(60)
  const s = reduce(initial(NOW), { type: 'prompt', at: NOW })
  const body = buildReport({
    session: cjk, cwd: cjk.repeat(4), title: cjk, now: NOW,
    snap: { ...s, subagents: Array.from({ length: 20 }, (_, i) => ({ id: `${i}${cjk}`, type: cjk, label: cjk })) },
    meters: { ...meters, model: cjk },
  })
  expect(JSON.stringify(body).length).toBeLessThan(16 * 1024)    // under the app's cap in characters, but...
  expect(bytes(body)).toBeLessThanOrEqual(12_000)                  // ...it is bytes the app counts
  expect(body.subagents.length).toBeGreaterThan(0)
  expect(body.subagents.length).toBeLessThan(20)
})

test('finding the app: the app file under each home, checked by a ping', () => {
  expect(appFilePaths(['C:\\Users\\t\\', 'C:\\Users\\t', undefined, ''])).toEqual(['C:\\Users\\t/.mallow/app.json'])
  expect(appFilePaths(['/home/t', 'C:\\Users\\t'])).toEqual(['/home/t/.mallow/app.json', 'C:\\Users\\t/.mallow/app.json'])
  expect(portFrom('{"port": 47400, "pid": 1}')).toBe(47400)
  for (const bad of ['{"port": "47400"}', '{"port": 0}', '{"port": 70000}', '{"port": 1.5}', 'nope', '']) {
    expect(portFrom(bad)).toBeNull()
  }
  expect(isMallowPing('{"app":"mallow","version":6}')).toBe(true)
  expect(isMallowPing('{"app":"other"}')).toBe(false)
  expect(isMallowPing('<html>')).toBe(false)
})

test('the text-only pane', () => {
  const s = { ...snap({ state: 'working', activity: { kind: 'bash', label: 'running npm test' } }),
    subagents: [{ id: 'a1', type: 'Explore', label: 'find the parser' }] }
  expect(paneLines(s, meters, NOW, 'http://127.0.0.1:47321/').map(l => l.text)).toEqual([
    'Working: running npm test', 'claude-opus-5-5',
    'Context: ▰▰▰▱▱▱▱▱▱▱ 34% · 68k of 200k', 'Cache: warms up with the first turn',
    '5-hour limit: ▰▰▱▱▱▱▱▱▱▱ 23% used · resets in 3h 0m', 'Weekly limit: ▰▰▰▰▱▱▱▱▱▱ 41% used · resets in 48h 0m',
    'Helpers (1)', 'Explore · find the parser', 'Mallow app: http://127.0.0.1:47321/',
  ])
  expect(paneLines(snap({}), EMPTY_METERS, NOW, null).at(-1)).toEqual({ text: 'Mallow app: not running', dim: true })
})

// a stand-in for `$`: the app answers pings while `up`, and every call is counted
function fakeEngine() {
  const calls: string[] = []
  const world = { up: true, hang: false }
  const timers: { ms: number; fn: () => void }[] = []             // $.clock.after, fired by the test
  const $ = {
    clock: { after: (ms: number, fn: () => void) => {
      const drop = () => { const i = timers.indexOf(t); if (i >= 0) timers.splice(i, 1) }
      const t = { ms, fn: () => { drop(); fn() } }
      timers.push(t)
      return { cancel: drop }
    } },
    env: { get: async (name: string) => (name === 'HOME' ? '/home/t' : undefined) },
    fs: { read: async () => '{"port": 47400}' },
    http: {
      fetch: async (url: string) => {
        calls.push(url)
        if (world.hang) return new Promise(() => {})               // an app that took the connection and never answers
        if (!world.up) throw new Error('refused')
        const ok = (text: string) => ({ status: 200, ok: true, headers: {}, text })
        return url.endsWith('/api/ping') ? ok('{"app":"mallow"}') : ok('{}')
      },
    },
  }
  return { $: $ as never, calls, world, timers }
}
const body = buildReport({ session: 's', cwd: '', title: '', snap: initial(NOW), meters, now: NOW })

test('a report goes out after a successful ping', async () => {
  const { $, calls } = fakeEngine()
  const link = newLink()
  expect(await postReport($, link, body, NOW)).toBe(true)
  expect(calls).toEqual(['http://127.0.0.1:47400/api/ping', 'http://127.0.0.1:47400/api/plugin/state'])
  expect(link.retryAt).toBe(0)
})

test('when the app is closed Mallow backs off for 60 s, then recovers', async () => {
  const { $, calls, world } = fakeEngine()
  const link = newLink()
  world.up = false
  expect(await postReport($, link, body, NOW)).toBe(false)
  expect(link.retryAt).toBe(NOW + RETRY_MS)
  expect(calls.some(c => c.endsWith('/api/plugin/state'))).toBe(false)
  const tried = calls.length
  expect(await postReport($, link, body, NOW + RETRY_MS - 1)).toBe(false)
  expect(calls).toHaveLength(tried)                          // within the back-off: no fetch at all
  world.up = true
  expect(await postReport($, link, body, NOW + RETRY_MS)).toBe(true)
  expect(calls.at(-1)).toBe('http://127.0.0.1:47400/api/plugin/state')
})

test('a failed post also backs off', async () => {
  const { $, calls } = fakeEngine()
  const link = newLink()
  const fetch = ($ as never as { http: { fetch: (u: string) => Promise<unknown> } }).http.fetch
  ;($ as never as { http: { fetch: unknown } }).http.fetch = async (u: string) =>
    u.endsWith('/api/plugin/state') ? { status: 500, ok: false, headers: {}, text: '' } : fetch(u)
  expect(await postReport($, link, body, NOW)).toBe(false)
  expect(link.retryAt).toBe(NOW + RETRY_MS)
  const n = calls.length
  expect(await postReport($, link, body, NOW + 1000)).toBe(false)
  expect(calls).toHaveLength(n)
})

const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve() }

test('a fetch that never answers times out after about 3 s and backs off like any failure', async () => {
  const { $, calls, world, timers } = fakeEngine()
  const link = newLink()
  world.hang = true
  const sent = postReport($, link, body, NOW)
  await flush()
  expect(timers).toHaveLength(1)
  expect(timers[0]!.ms).toBe(FETCH_TIMEOUT_MS)
  expect(FETCH_TIMEOUT_MS).toBeLessThanOrEqual(3_000)
  for (let i = 0; i < 4 && timers.length; i++) { timers[0]!.fn(); await flush() }   // each ping (the app file's port, then 47321) times out
  expect(await sent).toBe(false)
  expect(link.retryAt).toBe(NOW + RETRY_MS)
  expect(calls.every(c => c.endsWith('/api/ping'))).toBe(true)
  world.hang = false
  expect(await postReport($, link, body, NOW + RETRY_MS)).toBe(true)  // and it recovers
})

test('a post that never answers also times out', async () => {
  const { $, world, timers } = fakeEngine()
  const link = newLink()
  expect(await postReport($, link, body, NOW)).toBe(true)
  world.hang = true
  const sent = postReport($, link, body, NOW + 1000)
  await flush()
  timers[0]!.fn()
  expect(await sent).toBe(false)
  expect(link.retryAt).toBe(NOW + 1000 + RETRY_MS)
})
