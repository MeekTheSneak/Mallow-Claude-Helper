// The /mallow pane. On the terminal: a pixel-art Mallow (a Raster of half-block cells) above the
// session's state, meters, helpers and a link to the desktop app. In the desktop app and VS Code:
// his room as an SVG above the same. As a desktop widget: Mallow and one status line.
import type { EngineInterface } from 'claude-code'

import type { Meters, Snapshot, Style } from '../types'
import { furFor, rasterKey, roleFor, themeNow } from './logic'
import { PIXELS, RASTER_COLUMNS, RASTER_ROWS } from './pixels'
import { glanceSvg, sceneSvg } from './scene'
import type { Look } from './scene'
import { poseOf } from './state'
import { altText, headline, meterLine, meterRows, paneLines, statusText } from './status'

export const PANE = 'mallow'
export const RASTER_KEY = 'mallow'
const REPO_URL = 'https://github.com/MeekTheSneak/Mallow-Claude-Helper'

export type PaneData = { snap: Snapshot; meters: Meters; style: Style; app: string | null; now: number }

/** The parts of a Pane's `ui.render` input the pane reads. */
export type PaneEvent = { surface: string; props: { placement?: string } }

// Element tables differ per surface and per Claude Code build (2.1.322 has no Progress), so the
// pane looks each one up and draws text where one is missing.
type Element = (props: Record<string, unknown>) => unknown
function elements($: EngineInterface, e: PaneEvent) {
  return $.ui.resolve(e as never) as unknown as Record<string, Element | undefined>
}

function lookOf(d: PaneData): Look {
  return {
    theme: themeNow(d.style.theme, new Date(d.now).getHours()),
    pose: poseOf(d.snap, d.now),
    outfit: d.style.outfit,
    crew: d.snap.subagents.slice(0, 3).map(a => ({ id: a.id, role: roleFor(a.type), fur: furFor(a.id) })),
  }
}

export function drawPane($: EngineInterface, e: PaneEvent, d: PaneData) {
  const { Box, Text, Button, Link, Raster, Svg, Progress } = elements($, e)
  const look = lookOf(d)
  const alt = altText(d.snap, look.pose)

  if (e.surface !== 'terminal' && e.props.placement === 'widget') {
    const svg = glanceSvg(look, alt)
    return (
      <Box flexDirection="column">
        {Svg && svg ? <Svg source={svg} alt={alt} isInteractive /> : null}
        <Text>{statusText(d.snap, d.meters, d.now) ?? headline(d.snap)}</Text>
      </Box>
    )
  }

  // the terminal draws a Raster; a build without one fails this hook and its .catch draws text
  let picture
  if (e.surface === 'terminal') {
    const cells = PIXELS[rasterKey(look.theme, look.pose, 0, k => k in PIXELS)] ?? PIXELS['idle']
    picture = <Raster key={RASTER_KEY} columns={RASTER_COLUMNS} rows={RASTER_ROWS} cells={cells} />
  } else {
    const svg = sceneSvg(look, alt)
    picture = Svg && svg ? <Svg source={svg} alt={alt} isInteractive /> : <Text dimColor>{alt}</Text>
  }
  const app = d.app
  const appPart = !app
    ? <Link href={REPO_URL} label="The Mallow app isn't running · get it" />
    : e.surface === 'terminal'
      ? <Link href={app} label="Open the Mallow app" />
      : <Button key="app" label="Open the Mallow app" onPress={() => { void openUrl($, app) }} />

  return (
    <Box flexDirection="column" gap={1}>
      {picture}
      <Box flexDirection="column">
        <Text bold>{headline(d.snap)}</Text>
        {d.meters.model ? <Text dimColor>{d.meters.model}</Text> : null}
      </Box>
      <Box flexDirection="column">
        {meterRows(d.snap, d.meters, d.now).map(r => (Progress && r.value !== null
          ? <Progress label={r.label} value={r.value} max={r.max} valueText={r.valueText} />
          : <Text>{meterLine(r)}</Text>))}
      </Box>
      {d.snap.subagents.length > 0 ? (
        <Box flexDirection="column">
          <Text bold>Helpers ({d.snap.subagents.length})</Text>
          {d.snap.subagents.map(a => <Text>{a.type || 'helper'} · <Text dimColor>{a.label}</Text></Text>)}
        </Box>
      ) : null}
      {appPart}
    </Box>
  )
}

/** The whole pane as text: what the `.catch` draws when the build refuses the full pane. */
export function drawPaneText($: EngineInterface, e: PaneEvent, d: PaneData) {
  const { Box, Text } = elements($, e)
  return (
    <Box flexDirection="column">
      {paneLines(d.snap, d.meters, d.now, d.app).map(l =>
        l.bold ? <Text bold>{l.text}</Text> : l.dim ? <Text dimColor>{l.text}</Text> : <Text>{l.text}</Text>)}
    </Box>
  )
}

/** Opens a web address in the person's browser: explorer on Windows, then open, then xdg-open. */
export async function openUrl($: EngineInterface, url: string): Promise<boolean> {
  const windows = (await $.env.get('OS')) === 'Windows_NT'
  const tries = windows ? [['explorer.exe', url]] : [['open', url], ['xdg-open', url]]
  for (const argv of tries) {
    try {
      const r = await $.process.run(argv)
      if (windows || r.exitCode === 0) return true              // explorer reports 1 even when it worked
    } catch { /* not on this system */ }
  }
  return false
}
