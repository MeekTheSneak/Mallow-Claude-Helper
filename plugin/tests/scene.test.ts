import { expect, test } from 'claude-code/testing'

import { SPR } from '../hooks/assets'
import { glanceSvg, poseFor, sceneSvg } from '../hooks/scene'

const crew = ['a', 'b', 'c'].map((id, i) => ({ id, role: ['explore', 'test', 'dev'][i] ?? 'dev', fur: ['cream', 'cocoa', 'smoke'][i] ?? 'ginger' }))
const POSES = ['idle', 'work', 'alert', 'turn', 'sleep'] as const

test('every room fits the pane limit and draws only pictures it has', () => {
  for (const theme of ['day', 'night', 'knight'] as const) {
    for (const pose of POSES) {
      const svg = sceneSvg({ theme, pose, outfit: 'flowers', crew }, 'Mallow')
      expect(svg.length > 1000 && svg.length <= 131_072, `${theme} ${pose}: ${svg.length}`).toBe(true)
      expect(svg.includes('href=""'), `${theme} ${pose} asks for a missing picture`).toBe(false)
      expect(SPR[poseFor(theme, pose)], `${theme} ${pose}`).toBeDefined()
    }
  }
})

test('the glance is Mallow alone, small enough for a widget', () => {
  for (const theme of ['day', 'knight'] as const) {
    for (const pose of POSES) {
      const svg = glanceSvg({ theme, pose, outfit: 'crown', crew: [] }, 'Mallow')
      expect(svg).toContain('viewBox="0 0 140 120"')
      expect(svg.includes('room-'), `${theme} ${pose}`).toBe(false)
      expect(svg.length).toBeLessThan(131_072)
    }
  }
})

test('the alt text is escaped', () => {
  expect(sceneSvg({ theme: 'day', pose: 'idle', outfit: 'none', crew: [] }, 'a <b> & "c"'))
    .toContain('<title>a &lt;b&gt; &amp; &quot;c&quot;</title>')
})
