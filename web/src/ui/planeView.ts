import { levelLine, samePoint, type PlaneLine, type PlanePoint, type PlaneScene, type Point } from '../model/plane'
import type { Report, Step, Variable } from '../model/types'
import { pendingStep } from '../model/walkthrough'
import { classes, el, svg } from './dom'

/** Side of the square plot in SVG units. The margins around it hold the tick numbers and the names of the axes. */
const SIZE = 360
const MARGIN = { left: 30, right: 22, top: 18, bottom: 22 }
/** Screen lengths, so hatches and arrows look the same however large the problem's numbers are. */
const HATCH = { length: 7, spacing: 10 }
const ARROW = 40
const HEAD = 7

/**
 * The problem drawn in the plane of its two variables, at the same cursor as the tableau: the lines where each
 * variable is zero (hatched on the side they forbid), the feasible region, the objective, and the basic solutions
 * visited so far. The pending pivot is shown on the lines with the tableau's colors: the point leaves the line of
 * the entering variable and reaches the line of the leaving one.
 */
export function planeView(report: Report, scene: PlaneScene, cursor: number): HTMLElement {
  const toScreen = projection(scene)
  const step = pendingStep(report, cursor)
  const current = scene.points[cursor]!
  const at = toScreen(current)
  const names = report.original_variables.map((variable) => variable.symbol)
  const [xName, yName] = names
  const origin = toScreen({ x: 0, y: 0 })
  const width = SIZE + MARGIN.left + MARGIN.right
  const height = SIZE + MARGIN.top + MARGIN.bottom
  const ray = cursor === scene.points.length - 1 && scene.ray ? screenDirection(scene.ray) : null
  const improving = scene.improving && screenDirection(scene.improving)
  const level = levelLine(scene, current)
  const text = caption(scene, cursor, step)
  const tickValues = ticks(scene)
  const lines = lineLayers(scene.lines, toScreen, step)

  return el('section', { class: 'panel plane-panel' }, [
    el('header', { class: 'panel-header' }, [
      el('h2', { text: 'Plane view' }),
      el('span', { class: 'counter', text: coordinates(names, current) }),
    ]),
    svg(
      'svg',
      {
        class: 'plane',
        viewBox: `${-MARGIN.left} ${-MARGIN.top} ${width} ${height}`,
        width,
        height,
        role: 'img',
        'aria-label': `The constraints of the problem in the plane of ${xName} and ${yName}, with the feasible region and the basic solutions visited up to this tableau.`,
      },
      [
        // A nested svg clips its content to the plot, so lines and hatches stop at its edges.
        svg('svg', { width: SIZE, height: SIZE }, [
          region(scene, toScreen),
          ...grid(tickValues, toScreen),
          ...lines.drawings,
          level &&
            svg('line', { class: 'plane-level', ...endpoints(toScreen(level.from), toScreen(level.to)) }, [
              title('Level line of the objective through the current point'),
            ]),
          ...lines.labels,
        ]),
        ...tickNumbers(tickValues, toScreen),
        svg('text', { class: 'plane-axis-name', x: SIZE + 5, y: origin.y, 'dominant-baseline': 'middle' }, [xName!]),
        svg('text', { class: 'plane-axis-name', x: origin.x, y: -7, 'text-anchor': 'middle' }, [yName!]),
        ...path(names, scene, cursor, toScreen),
        ray &&
          svg('g', { class: 'plane-ray' }, [
            title('The objective improves forever along this direction'),
            ...arrow(at, plus(at, ray, distanceToEdge(at, ray) - 1)),
          ]),
        improving &&
          svg('g', { class: 'plane-objective' }, [
            title('Direction in which the objective improves'),
            ...arrow(at, plus(at, improving, ARROW)),
            svg('text', { ...xy(plus(at, improving, ARROW + 9)), 'text-anchor': 'middle', 'dominant-baseline': 'middle' }, ['z']),
          ]),
      ],
    ),
    text && el('p', { class: 'note plane-caption', text }),
  ])
}

/** One scale for both axes, which keeps right angles right; y grows upwards in the problem and downwards on screen. */
function projection({ viewport: { minX, minY, size } }: PlaneScene): (point: Point) => Point {
  const scale = SIZE / size
  return (point) => ({ x: (point.x - minX) * scale, y: SIZE - (point.y - minY) * scale })
}

/** A direction of the problem as a unit vector on screen, where the y flip turns it upside down. */
function screenDirection(direction: Point): Point | null {
  const length = Math.hypot(direction.x, direction.y)
  return length < 1e-12 ? null : { x: direction.x / length, y: -direction.y / length }
}

/** Stroked too, so a region that is just a segment still shows; a single point gets a small dot of its own. */
function region(scene: PlaneScene, toScreen: (point: Point) => Point): SVGElement | null {
  const screen = scene.region.map(toScreen)
  if (screen.length === 0) return null
  if (screen.length === 1) return svg('circle', { class: 'plane-region', ...xy(screen[0]!, 'c'), r: 6 })
  return svg('polygon', { class: 'plane-region', points: pointList(screen) })
}

/**
 * Each line with the hatch marks on its violated side and, in a second list, the name of the variable that is zero
 * on it. The labels are drawn after all the lines, so that no line covers one. A label goes near one end of its line,
 * on the feasible side so it does not sit on the hatches; when that spot is taken by another label, it goes near the
 * other end.
 */
function lineLayers(
  lines: PlaneLine[],
  toScreen: (point: Point) => Point,
  step: Step | null,
): { drawings: SVGElement[]; labels: SVGElement[] } {
  const drawings: SVGElement[] = []
  const labels: SVGElement[] = []
  const taken: Box[] = []
  for (const line of lines) {
    if (!line.segment) continue
    const from = toScreen(line.segment.from)
    const to = toScreen(line.segment.to)
    const violated = screenDirection(line.normal)!
    const symbol = line.variable.symbol
    const className = lineClass(line, step)
    const tooltip = `${line.label} (${symbol} = 0 on this line)`
    drawings.push(
      svg('g', { class: className }, [
        title(tooltip),
        svg('line', endpoints(from, to)),
        svg('path', { class: 'plane-hatch', d: hatchMarks(from, to, violated) }),
      ]),
    )
    const ends = [labelSpot(to, from, violated, symbol), labelSpot(from, to, violated, symbol)]
    const spot = ends.find((end) => !taken.some((box) => overlap(box, end.box))) ?? ends[0]!
    taken.push(spot.box)
    labels.push(
      svg('g', { class: className }, [
        title(tooltip),
        svg('text', { ...xy(spot.at), 'text-anchor': spot.anchor, 'dominant-baseline': 'middle' }, [symbol]),
      ]),
    )
  }
  return { drawings, labels }
}

/** Slanted at 45° like in a textbook: half along the line, half towards the violated side. */
function hatchMarks(from: Point, to: Point, violated: Point): string {
  const length = Math.hypot(to.x - from.x, to.y - from.y)
  const along = { x: (to.x - from.x) / length, y: (to.y - from.y) / length }
  const hatch = { x: ((violated.x + along.x) * HATCH.length) / Math.SQRT2, y: ((violated.y + along.y) * HATCH.length) / Math.SQRT2 }
  let marks = ''
  for (let t = HATCH.spacing / 2; t < length; t += HATCH.spacing) {
    marks += `M${round(from.x + along.x * t)} ${round(from.y + along.y * t)}l${round(hatch.x)} ${round(hatch.y)}`
  }
  return marks
}

interface Box {
  left: number
  right: number
  top: number
  bottom: number
}

type Anchor = 'start' | 'end'

/**
 * Near the end of the line, on its feasible side and written away from the hatches. Always inside the plot: when the
 * text would run out of it, it is written towards the middle instead. The box assumes the 10px monospace font.
 */
function labelSpot(end: Point, start: Point, violated: Point, symbol: string): { at: Point; anchor: Anchor; box: Box } {
  const length = Math.hypot(end.x - start.x, end.y - start.y)
  const along = { x: (end.x - start.x) / length, y: (end.y - start.y) / length }
  const near = plus(plus(end, along, -8), violated, -10)
  const at = { x: Math.min(Math.max(near.x, 2), SIZE - 2), y: Math.min(Math.max(near.y, 7), SIZE - 7) }
  // On a steep line the text runs away from the hatches, on a flat one back along the line from its end.
  // Anchored at its 'end' the text is written leftwards from `at`, at its 'start' rightwards.
  let leftwards = along.x > 0
  if (Math.abs(violated.x) > 0.5) leftwards = violated.x > 0
  let anchor: Anchor = 'start'
  if (leftwards) anchor = 'end'
  if (!inside(labelBox(at, anchor, symbol))) {
    anchor = 'start'
    if (at.x > SIZE / 2) anchor = 'end'
  }
  return { at, anchor, box: labelBox(at, anchor, symbol) }
}

function labelBox(at: Point, anchor: Anchor, symbol: string): Box {
  const width = symbol.length * 6 + 4
  let left = at.x
  if (anchor === 'end') left = at.x - width
  return { left, right: left + width, top: at.y - 7, bottom: at.y + 7 }
}

function inside(box: Box): boolean {
  return box.left >= 0 && box.top >= 0 && box.right <= SIZE && box.bottom <= SIZE
}

function overlap(a: Box, b: Box): boolean {
  return a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom
}

function lineClass(line: PlaneLine, step: Step | null): string {
  const symbol = line.variable.symbol
  return classes(
    'plane-line',
    step?.violated_row_basic_var?.symbol === symbol && 'is-violated',
    step?.entering.symbol === symbol && 'is-entering',
    step?.leaving.symbol === symbol && 'is-leaving',
  )
}

/** Faint lines at a round step, so coordinates can be read off the picture. */
function grid({ xs, ys }: Ticks, toScreen: (point: Point) => Point): SVGElement[] {
  return [
    ...xs.map((x) => toScreen({ x, y: 0 }).x).map((sx) => svg('line', { class: 'plane-grid', ...endpoints({ x: sx, y: 0 }, { x: sx, y: SIZE }) })),
    ...ys.map((y) => toScreen({ x: 0, y }).y).map((sy) => svg('line', { class: 'plane-grid', ...endpoints({ x: 0, y: sy }, { x: SIZE, y: sy }) })),
  ]
}

function tickNumbers({ xs, ys }: Ticks, toScreen: (point: Point) => Point): SVGElement[] {
  const number = (value: number) => String(Number(value.toPrecision(12)))
  return [
    ...xs.map((x) => svg('text', { class: 'plane-tick', x: round(toScreen({ x, y: 0 }).x), y: SIZE + 14, 'text-anchor': 'middle' }, [number(x)])),
    ...ys.map((y) => svg('text', { class: 'plane-tick', x: -5, y: round(toScreen({ x: 0, y }).y), 'text-anchor': 'end', 'dominant-baseline': 'middle' }, [number(y)])),
  ]
}

interface Ticks {
  xs: number[]
  ys: number[]
}

/** About six ticks per axis, at a step of 1, 2 or 5 times a power of ten. */
function ticks({ viewport: { minX, minY, size } }: PlaneScene): Ticks {
  const rough = size / 6
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 5, 10].map((factor) => factor * power).find((candidate) => candidate >= rough)!
  const within = (min: number) => {
    const values: number[] = []
    for (let index = Math.ceil(min / step); index * step <= min + size; index++) values.push(index * step)
    return values
  }
  return { xs: within(minX), ys: within(minY) }
}

/** The basic solutions visited so far, joined in order; the infeasible ones of the initialization are hollow. */
function path(names: string[], scene: PlaneScene, cursor: number, toScreen: (point: Point) => Point): SVGElement[] {
  const visited = scene.points.slice(0, cursor + 1)
  const screen = visited.map(toScreen)
  const heads = screen.slice(1).flatMap((to, index) => {
    const from = screen[index]!
    const length = Math.hypot(to.x - from.x, to.y - from.y)
    // No room for an arrowhead, or no direction to show at all after a degenerate pivot.
    if (length < HEAD) return []
    const middle = { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 }
    const direction = { x: (to.x - from.x) / length, y: (to.y - from.y) / length }
    return [arrowHead(plus(middle, direction, HEAD / 2), direction)]
  })
  const dots = visited.map((point, index) =>
    svg(
      'circle',
      {
        class: classes('plane-point', index === cursor && 'is-current', !point.feasible && 'is-infeasible'),
        ...xy(screen[index]!, 'c'),
        r: index === cursor ? 5 : 3,
      },
      [title(`${index === 0 ? 'Start' : `After step ${index}`}: ${coordinates(names, point)}${point.feasible ? '' : ', infeasible'}`)],
    ),
  )
  return [svg('g', { class: 'plane-path' }, [svg('polyline', { points: pointList(screen) }), ...heads]), ...dots]
}

function caption(scene: PlaneScene, cursor: number, step: Step | null): string | null {
  // Past the last step only an unbounded run has something left to point at.
  if (!step) return scene.ray && 'Unbounded: the objective improves forever along the red arrow.'
  const violated = step.violated_row_basic_var && lineOf(scene, step.violated_row_basic_var)
  const moves = !samePoint(scene.points[cursor]!, scene.points[cursor + 1]!)
  return [
    violated ? `The point violates ${violated.label}${violated.segment ? ' (in red)' : ', outside the picture'}.` : null,
    ...(moves
      ? [
          `${step.entering.symbol} enters: the point leaves the line ${lineName(scene, step.entering)}.`,
          `${step.leaving.symbol} leaves: the point reaches the line ${lineName(scene, step.leaving)}.`,
        ]
      : [`Degenerate pivot: ${step.entering.symbol} enters and ${step.leaving.symbol} leaves the basis, but the point does not move.`]),
  ]
    .filter(Boolean)
    .join(' ')
}

/** The axes are better known by their equation, a constraint by the inequality the student wrote. */
function lineName(scene: PlaneScene, variable: Variable): string {
  const line = lineOf(scene, variable)
  const name = line && variable.kind !== 'original' ? `of ${line.label}` : `${variable.symbol} = 0`
  return line && !line.segment ? `${name}, outside the picture` : name
}

function lineOf(scene: PlaneScene, variable: Variable): PlaneLine | undefined {
  return scene.lines.find((line) => line.variable.symbol === variable.symbol)
}

function coordinates(names: string[], point: PlanePoint): string {
  return `(${names.join(', ')}) = (${point.texts.join(', ')})`
}

/** How far a ray from a point inside the plot travels before leaving it. */
function distanceToEdge(start: Point, direction: Point): number {
  const reach = (position: number, step: number) => (step > 1e-12 ? (SIZE - position) / step : step < -1e-12 ? -position / step : Infinity)
  return Math.min(reach(start.x, direction.x), reach(start.y, direction.y))
}

function arrow(from: Point, to: Point): SVGElement[] {
  const length = Math.hypot(to.x - from.x, to.y - from.y)
  const direction = { x: (to.x - from.x) / length, y: (to.y - from.y) / length }
  return [svg('line', endpoints(from, plus(to, direction, -HEAD / 2))), arrowHead(to, direction)]
}

function arrowHead(tip: Point, direction: Point): SVGElement {
  const back = plus(tip, direction, -HEAD)
  const side = { x: (-direction.y * HEAD) / 2, y: (direction.x * HEAD) / 2 }
  return svg('polygon', { class: 'plane-head', points: pointList([tip, plus(back, side, 1), plus(back, side, -1)]) })
}

function title(text: string): SVGElement {
  return svg('title', {}, [text])
}

function plus(point: Point, direction: Point, times: number): Point {
  return { x: point.x + direction.x * times, y: point.y + direction.y * times }
}

function endpoints(from: Point, to: Point): Record<string, number> {
  return { x1: round(from.x), y1: round(from.y), x2: round(to.x), y2: round(to.y) }
}

function xy(point: Point, prefix = ''): Record<string, number> {
  return { [`${prefix}x`]: round(point.x), [`${prefix}y`]: round(point.y) }
}

function pointList(points: Point[]): string {
  return points.map((point) => `${round(point.x)},${round(point.y)}`).join(' ')
}

/** One decimal is finer than a pixel and keeps the markup short. */
function round(value: number): number {
  return Math.round(value * 10) / 10
}
