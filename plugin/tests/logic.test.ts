import { expect, test } from 'claude-code/testing'

import { activityFor, firstLine, furFor, rasterKey, roleFor, sortLimits, themeNow } from '../hooks/logic'

test('activities say what a tool call is doing', () => {
  expect(activityFor('Edit', { file_path: 'C:\\x\\src\\a.ts' })).toEqual({ kind: 'edit', label: 'editing src/a.ts' })
  expect(activityFor('Bash', { command: 'npm   test' })).toEqual({ kind: 'bash', label: 'running npm test' })
  expect(activityFor('AskUserQuestion', {})).toEqual({ kind: 'other', label: 'asking you a question' })
  expect(activityFor('ExitPlanMode', {}).kind).toBe('plan')
  expect(activityFor('mcp__github__create_issue', {}).label).toBe('using github')
})

test('small helpers', () => {
  expect(firstLine('\n  Fix the login page \nand more')).toBe('Fix the login page')
  expect(firstLine('')).toBe('')
  expect(roleFor('Explore')).toBe('explore')
  expect(furFor('abc')).toBe(furFor('abc'))
  expect(themeNow('auto', 22)).toBe('night')
  expect(themeNow('knight', 12)).toBe('knight')
  const limits = [{ kind: 'seven_day', percent: 1, resetsAt: null }, { kind: 'x', percent: 2, resetsAt: null },
    { kind: 'five_hour', percent: 3, resetsAt: null }]
  expect(sortLimits(limits).map(l => l.kind)).toEqual(['five_hour', 'seven_day', 'x'])
})

test('raster keys: two working frames, and Knight poses where they exist', () => {
  const has = (k: string) => ['k-idle', 'k-work1', 'k-work2', 'k-turn'].includes(k)
  expect(rasterKey('day', 'work', 0, has)).toBe('work1')
  expect(rasterKey('night', 'work', 1, has)).toBe('work2')
  expect(rasterKey('knight', 'work', 1, has)).toBe('k-work2')
  expect(rasterKey('knight', 'alert', 0, has)).toBe('alert')
  expect(rasterKey('knight', 'sleep', 0, has)).toBe('sleep')
  expect(rasterKey('day', 'turn', 0, has)).toBe('turn')
})
