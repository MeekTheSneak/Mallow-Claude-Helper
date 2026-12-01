import { expect, test } from 'claude-code/testing'

import { appFilePaths, buildReport, isMallowPing, portFrom } from '../hooks/report'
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
const snap = (patch: Partial<Snapshot>): Snapshot => ({ ...initial(NOW), ...patch })

test('the status line, as the spec spells it', () => {
  expect(statusText(snap({ state: 'working', turnEndedAt: NOW - 8 * MIN }), meters, NOW)).toBe('Mallow: working · ctx 34% · cache 52m · 5h 23%')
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
  expect(limitToasts(lim(89.9), {}, NOW)).toEqual([])
  expect(limitToasts(lim(91), {}, NOW)).toEqual([{ kind: 'five_hour', window: R1, text: 'Mallow: your 5-hour limit is 91% used, resets in 3h 0m.' }])
  expect(limitToasts(lim(97), { five_hour: R1 }, NOW)).toEqual([])
  expect(limitToasts(lim(92, '2026-12-01T23:00:00Z'), { five_hour: R1 }, NOW)).toHaveLength(1)
  expect(limitToasts([{ kind: 'seven_day', percent: 95, resetsAt: null }], {}, NOW)[0]!.text).toBe('Mallow: your weekly limit is 95% used.')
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
  expect(JSON.stringify(huge).length).toBeLessThan(16 * 1024)
  expect(huge.subagents).toHaveLength(20)
  const answered = reduce(s, { type: 'toolEnd', at: NOW, tool: 'Bash', id: 'x' })
  expect(buildReport({ session: 's', cwd: '', title: '', snap: answered, meters, now: NOW }).waitReason).toBeNull()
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
