// Geometry of the plane view, for problems with exactly two variables.
//
// Every line in the picture is where one variable is zero: the axes are x1 = 0 and x2 = 0, a constraint's line is
// where its slack is zero. The non-basic variables of a tableau are zero, so its basic solution is the point where
// their lines meet, and each pivot moves from one intersection of lines to another. Geometry is done in plain floats
// with a small tolerance, on normalized vectors so that it does not depend on how a constraint is scaled; the exact
// fractions are used for the labels and to tell whether a pivot moved the point.

import type { Fraction, ProblemConstraint, Report, Tableau, Variable } from './types'
import { columnOf, lastCursor, rowOf, tableauAt } from './walkthrough'

export interface Point {
  x: number
  y: number
}

export interface Segment {
  from: Point
  to: Point
}

/** A basic solution of the run. Infeasible ones come from the initialization. */
export interface PlanePoint extends Point {
  /** The exact coordinates as the tableau writes them, for the labels and for samePoint. */
  texts: string[]
  feasible: boolean
}

/** Square, so the view can use one scale on both axes and the improving arrow looks perpendicular to level lines. */
export interface Viewport {
  minX: number
  minY: number
  size: number
}

/** The line normal · p = offset, with a unit normal (zero for 0 ≤ b), so that excess is a distance. Oriented
 * whatever the sense: the feasible side is normal · p ≤ offset, the violated side (where the hatch marks go) is the
 * one `normal` points to. */
interface HalfPlane {
  variable: Variable
  label: string
  normal: Point
  offset: number
}

export interface PlaneLine extends HalfPlane {
  /** The part of the line inside the viewport: null when it misses it, and for 0·x ≤ b, which has no line at all. */
  segment: Segment | null
}

export interface PlaneScene {
  viewport: Viewport
  /** The axes first (identified by x1, x2), then the constraints in the order written (identified by their slack). */
  lines: PlaneLine[]
  /** The feasible region clipped to the viewport: empty when infeasible, possibly just a segment or a point. */
  region: Point[]
  /** The objective's gradient for a max, its opposite for a min, as a unit vector; null for a zero objective. */
  improving: Point | null
  /** The basic solution at every cursor: the path so far is points.slice(0, cursor + 1), and two equal consecutive
   * points (see samePoint) are a degenerate pivot, where the basis changes but the point does not. */
  points: PlanePoint[]
  /** For an unbounded run, the unit direction along which its last point can move forever while improving. */
  ray: Point | null
}

const EPS = 1e-9
/** Margin around the interesting points, as a fraction of their extent on each side. */
const PADDING = 0.15

export function isPlanar(report: Report): boolean {
  return report.original_variables.length === 2
}

export function planeScene(report: Report): PlaneScene {
  const variables = report.original_variables
  const halfPlanes = [
    ...variables.map((variable, index) => axis(variable, index)),
    ...report.constraints.map((constraint) => constraintHalfPlane(constraint, variables)),
  ]
  const points = Array.from({ length: lastCursor(report) + 1 }, (_, cursor) =>
    pointOf(tableauAt(report, cursor), variables),
  )
  const ray = unboundedRay(report)

  // Not the box of every intersection: two nearly parallel lines meet far away and would shrink everything else.
  const shown = [{ x: 0, y: 0 }, ...feasibleVertices(halfPlanes), ...points]
  if (ray) {
    // Reach along the ray as far again as the rest of the picture is wide, so the arrow has room to show.
    const last = points[points.length - 1]!
    const reach = extent(shown)
    shown.push({ x: last.x + ray.x * reach, y: last.y + ray.y * reach })
  }
  const viewport = squareAround(shown)

  const objective = report.objective.map(value)
  const sign = report.sense === 'max' ? 1 : -1
  return {
    viewport,
    lines: halfPlanes.map((line) => ({ ...line, segment: clipLine(line.normal, line.offset, viewport) })),
    region: clipRegion(viewport, halfPlanes),
    improving: unit({ x: sign * objective[0]!, y: sign * objective[1]! }),
    points,
    ray,
  }
}

/** The level line of the objective through a point, clipped to the viewport; null for a zero objective. */
export function levelLine(scene: PlaneScene, through: Point): Segment | null {
  const normal = scene.improving
  return normal && clipLine(normal, dot(normal, through), scene.viewport)
}

/** Exact, so a pivot that moves the point by a tiny amount is not mistaken for a degenerate one. */
export function samePoint(a: PlanePoint, b: PlanePoint): boolean {
  return a.texts.every((text, index) => text === b.texts[index])
}

function axis(variable: Variable, index: number): HalfPlane {
  return {
    variable,
    label: `${variable.symbol} ≥ 0`,
    normal: index === 0 ? { x: -1, y: 0 } : { x: 0, y: -1 },
    offset: 0,
  }
}

function constraintHalfPlane(constraint: ProblemConstraint, variables: Variable[]): HalfPlane {
  const [a, b] = constraint.coefficients.map(value)
  const atMost = constraint.sense === '<='
  const sign = atMost ? 1 : -1
  const length = Math.hypot(a!, b!)
  return {
    variable: constraint.slack,
    label: `${linearText(constraint.coefficients, variables)} ${atMost ? '≤' : '≥'} ${constraint.rhs.text}`,
    normal: length > 0 ? { x: (sign * a!) / length, y: (sign * b!) / length } : { x: 0, y: 0 },
    // 0 ≤ b has nothing to divide by: keeping just the sign of b decides it exactly, however small b is.
    offset: length > 0 ? (sign * value(constraint.rhs)) / length : sign * Math.sign(constraint.rhs.numerator),
  }
}

/** Written as the library prints it, e.g. `3x1 - 1/2x2`, but leaving out the zero terms. */
function linearText(coefficients: Fraction[], variables: Variable[]): string {
  const terms = coefficients.flatMap((coefficient, index) => {
    if (coefficient.numerator === 0) return []
    const magnitude = coefficient.text.replace('-', '')
    const sign = coefficient.numerator < 0 ? '-' : '+'
    return [`${sign} ${magnitude === '1' ? '' : magnitude}${variables[index]!.symbol}`]
  })
  // The first term carries no "+" and keeps its "-" attached.
  return terms.join(' ').replace(/^\+ /, '').replace(/^- /, '-') || '0'
}

/** Non-basic variables are zero, basic ones take their value from the basis. */
function pointOf(tableau: Tableau, variables: Variable[]): PlanePoint {
  const coordinates = variables.map((variable) => tableau.basis.find((entry) => entry.var.symbol === variable.symbol)?.value)
  const [x, y] = coordinates.map((coordinate) => (coordinate ? value(coordinate) : 0))
  return { x: x!, y: y!, texts: coordinates.map((coordinate) => coordinate?.text ?? '0'), feasible: tableau.is_feasible }
}

/** Raising the entering variable by t moves each basic variable by -t times its entry in the entering column. */
function unboundedRay(report: Report): Point | null {
  const entering = report.unbounded_direction
  if (!entering) return null
  const tableau = report.final_tableau
  const column = columnOf(tableau, entering)
  const [x, y] = report.original_variables.map((variable) => {
    if (variable.symbol === entering.symbol) return 1
    const row = tableau.rows[rowOf(tableau, variable)]
    return row ? -value(row.coefficients[column]!) : 0
  })
  return unit({ x: x!, y: y! })
}

/** The intersections of two lines, axes included, that satisfy every constraint. */
function feasibleVertices(halfPlanes: HalfPlane[]): Point[] {
  return halfPlanes.flatMap((first, index) =>
    halfPlanes.slice(index + 1).flatMap((second) => {
      const point = intersection(first, second)
      return point && halfPlanes.every((half) => excess(half, point) <= EPS) ? [point] : []
    }),
  )
}

function intersection(first: HalfPlane, second: HalfPlane): Point | null {
  const { normal: n, offset: d } = first
  const { normal: m, offset: e } = second
  const det = n.x * m.y - n.y * m.x
  if (Math.abs(det) < EPS) return null
  return { x: (d * m.y - n.y * e) / det, y: (n.x * e - d * m.x) / det }
}

function squareAround(points: Point[]): Viewport {
  const xs = points.map((point) => point.x)
  const ys = points.map((point) => point.y)
  const size = extent(points) * (1 + 2 * PADDING)
  return {
    minX: (Math.min(...xs) + Math.max(...xs) - size) / 2,
    minY: (Math.min(...ys) + Math.max(...ys) - size) / 2,
    size,
  }
}

/** The larger side of the points' bounding box; 1 when they collapse to a single point, which still needs room. */
function extent(points: Point[]): number {
  const spread = (values: number[]) => Math.max(...values) - Math.min(...values)
  const largest = Math.max(spread(points.map((point) => point.x)), spread(points.map((point) => point.y)))
  return largest < EPS ? 1 : largest
}

/** Liang–Barsky: walk the line as base + t·direction and keep the range of t inside both pairs of viewport edges. */
function clipLine(normal: Point, offset: number, viewport: Viewport): Segment | null {
  const squared = dot(normal, normal)
  if (squared < EPS) return null
  const base = { x: (normal.x * offset) / squared, y: (normal.y * offset) / squared }
  const direction = { x: -normal.y, y: normal.x }
  const [lowX, highX] = interval(base.x, direction.x, viewport.minX, viewport.minX + viewport.size)
  const [lowY, highY] = interval(base.y, direction.y, viewport.minY, viewport.minY + viewport.size)
  const low = Math.max(lowX, lowY)
  const high = Math.min(highX, highY)
  if (low >= high) return null
  const at = (t: number) => ({ x: base.x + t * direction.x, y: base.y + t * direction.y })
  return { from: at(low), to: at(high) }
}

/** The values of t for which start + t·step stays within [min, max]. */
function interval(start: number, step: number, min: number, max: number): [number, number] {
  if (Math.abs(step) < EPS) return start >= min && start <= max ? [-Infinity, Infinity] : [Infinity, -Infinity]
  const first = (min - start) / step
  const second = (max - start) / step
  return [Math.min(first, second), Math.max(first, second)]
}

/** Sutherland–Hodgman: cut the viewport's square by one half-plane at a time. */
function clipRegion(viewport: Viewport, halfPlanes: HalfPlane[]): Point[] {
  const { minX, minY, size } = viewport
  let polygon: Point[] = [
    { x: minX, y: minY },
    { x: minX + size, y: minY },
    { x: minX + size, y: minY + size },
    { x: minX, y: minY + size },
  ]
  for (const half of halfPlanes) {
    const clipped: Point[] = []
    polygon.forEach((current, index) => {
      const next = polygon[(index + 1) % polygon.length]!
      const a = excess(half, current)
      const b = excess(half, next)
      if (a <= EPS) clipped.push(current)
      // The edge crosses the line: keep the crossing point. Clamped to the edge, because a vertex kept within the
      // tolerance may lie just past the line, and the crossing would then be extrapolated outside the edge.
      if ((a <= EPS) !== (b <= EPS)) {
        const t = Math.min(Math.max(a / (a - b), 0), 1)
        clipped.push({ x: current.x + t * (next.x - current.x), y: current.y + t * (next.y - current.y) })
      }
    })
    polygon = withoutRepeats(clipped)
  }
  return polygon
}

/** A vertex lying on a cutting line comes out twice, once kept and once as the crossing. */
function withoutRepeats(polygon: Point[]): Point[] {
  const close = (a: Point, b: Point) => Math.abs(a.x - b.x) < EPS && Math.abs(a.y - b.y) < EPS
  const kept = polygon.filter((point, index) => index === 0 || !close(point, polygon[index - 1]!))
  if (kept.length > 1 && close(kept[0]!, kept[kept.length - 1]!)) kept.pop()
  return kept
}

/** The signed distance from the line: positive on the violated side, negative on the strictly feasible side. */
function excess(half: HalfPlane, point: Point): number {
  return dot(half.normal, point) - half.offset
}

/** Null for the zero vector, which has no direction. */
function unit(vector: Point): Point | null {
  const length = Math.hypot(vector.x, vector.y)
  return length > 0 ? { x: vector.x / length, y: vector.y / length } : null
}

function dot(a: Point, b: Point): number {
  return a.x * b.x + a.y * b.y
}

function value(fraction: Fraction): number {
  return fraction.numerator / fraction.denominator
}
