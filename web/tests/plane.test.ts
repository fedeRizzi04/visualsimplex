import { describe, expect, it } from 'vitest'
import { levelLine, planeScene, samePoint, type PlaneLine, type PlaneScene, type Point } from '../src/model/plane'
import type { ConstraintSense, Fraction, OptimizationSense, Report, Tableau, Variable } from '../src/model/types'

// The runs below are transcribed from reports the bridge produces, keeping only what the plane view reads. A tableau
// is written row by row as basic variable → [value, ...coefficients over x1, x2, sl0, sl1, ...]; the coefficients are
// only needed by the tableau an unbounded run stops at.
type Rows = Record<string, number[]>

function report(
  sense: OptimizationSense,
  objective: number[],
  constraints: [number[], ConstraintSense, number][],
  tableaux: Rows[],
  unbounded: string | null = null,
): Report {
  const symbols = ['x1', 'x2', ...constraints.map((_, index) => `sl${index}`)]
  const tableau = (rows: Rows) => {
    const entries = Object.entries(rows)
    return {
      variables: symbols.map(variable),
      rows: entries.map(([symbol, [, ...coefficients]]) => ({
        basic_var: variable(symbol),
        coefficients: coefficients.map(fraction),
      })),
      basis: entries.map(([symbol, [value]]) => ({ var: variable(symbol), value: fraction(value!) })),
      is_feasible: entries.every(([, [value]]) => value! >= 0),
    } as unknown as Tableau
  }
  const [initial, ...after] = tableaux.map(tableau)
  return {
    original_variables: symbols.slice(0, 2).map(variable),
    objective: objective.map(fraction),
    constraints: constraints.map(([coefficients, sense, rhs], index) => ({
      coefficients: coefficients.map(fraction),
      sense,
      rhs: fraction(rhs),
      slack: variable(`sl${index}`),
    })),
    sense,
    initial_tableau: initial,
    steps: after.map((tableau) => ({ after: tableau })),
    final_tableau: after[after.length - 1] ?? initial,
    unbounded_direction: unbounded ? variable(unbounded) : null,
  } as unknown as Report
}

function variable(symbol: string): Variable {
  return { symbol, kind: symbol.startsWith('x') ? 'original' : 'slack' }
}

/** Good enough for the geometry, which reads only numerator / denominator, and for the integer labels tested here. */
function fraction(value: number): Fraction {
  return { numerator: value, denominator: 1, text: String(value) }
}

/** Rounded so that float noise does not matter, with -0 turned into 0. */
function rounded({ x, y }: Point): Point {
  return { x: Math.round(x * 1e6) / 1e6 + 0, y: Math.round(y * 1e6) / 1e6 + 0 }
}

function unit(x: number, y: number): Point {
  return rounded({ x: x / Math.hypot(x, y), y: y / Math.hypot(x, y) })
}

const TEXTBOOK_RUN: Rows[] = [
  { sl0: [4], sl1: [12], sl2: [18] },
  { x1: [4], sl1: [12], sl2: [6] },
  { x1: [4], x2: [3], sl1: [6] },
  { x1: [2], x2: [6], sl0: [2] },
]

describe('planeScene', () => {
  it('draws the textbook problem: its lines, feasible region and path of basic solutions', () => {
    const scene = planeScene(
      report(
        'max',
        [3, 5],
        [
          [[1, 0], '<=', 4],
          [[0, 2], '<=', 12],
          [[3, 2], '<=', 18],
        ],
        TEXTBOOK_RUN,
      ),
    )

    expect(scene.lines.map((line) => [line.variable.symbol, line.label])).toEqual([
      ['x1', 'x1 ≥ 0'],
      ['x2', 'x2 ≥ 0'],
      ['sl0', 'x1 ≤ 4'],
      ['sl1', '2x2 ≤ 12'],
      ['sl2', '3x1 + 2x2 ≤ 18'],
    ])
    const vertices = [
      { x: 0, y: 0 },
      { x: 4, y: 0 },
      { x: 4, y: 3 },
      { x: 2, y: 6 },
      { x: 0, y: 6 },
    ]
    expect(scene.region).toHaveLength(vertices.length)
    expect(scene.region.map(rounded)).toEqual(expect.arrayContaining(vertices))
    expect(scene.points).toEqual([
      { x: 0, y: 0, texts: ['0', '0'], feasible: true },
      { x: 4, y: 0, texts: ['4', '0'], feasible: true },
      { x: 4, y: 3, texts: ['4', '3'], feasible: true },
      { x: 2, y: 6, texts: ['2', '6'], feasible: true },
    ])
    expect(rounded(scene.improving!)).toEqual(unit(3, 5))

    const { minX, minY, size } = scene.viewport
    expect(minX < 0 && minY < 0 && minX + size > 4 && minY + size > 6).toBe(true)
  })

  it('draws the same picture however a constraint is scaled', () => {
    const scaled = (factor: number) =>
      planeScene(
        report(
          'max',
          [3, 5],
          [
            [[factor, 0], '<=', 4 * factor],
            [[0, 2 / factor], '<=', 12 / factor],
            [[3, 2], '<=', 18],
          ],
          TEXTBOOK_RUN,
        ),
      )
    const picture = (scene: PlaneScene) => ({
      region: scene.region.map(rounded),
      segments: scene.lines.map((line) => line.segment && [rounded(line.segment.from), rounded(line.segment.to)]),
    })

    expect(picture(scaled(1e-10))).toEqual(picture(scaled(1)))
  })

  it('starts outside a ≥ constraint, then follows an unbounded ray that improves the objective', () => {
    const scene = planeScene(
      report(
        'max',
        [1, 1],
        [
          [[1, -1], '<=', 1],
          [[1, 1], '>=', 2],
        ],
        [
          { sl0: [1], sl1: [-2] },
          { x1: [1], sl1: [-1] },
          { x1: [3 / 2, 1, 0, 1 / 2, -1 / 2], x2: [1 / 2, 0, 1, -1 / 2, -1 / 2] },
        ],
        'sl1',
      ),
    )

    const atLeastTwo = scene.lines[3]!
    expect(atLeastTwo.label).toBe('x1 + x2 ≥ 2')
    expect(scene.lines[2]!.label).toBe('x1 - x2 ≤ 1')
    const violated = ({ x, y }: Point) => atLeastTwo.normal.x * x + atLeastTwo.normal.y * y > atLeastTwo.offset
    expect(violated({ x: 0, y: 0 })).toBe(true)
    expect(violated({ x: 2, y: 2 })).toBe(false)
    expect(scene.points.map((point) => point.feasible)).toEqual([false, false, true])

    // Raising sl1 moves both basic variables by +1/2: away from the ≥ line, along x1 - x2 = 1.
    expect(rounded(scene.ray!)).toEqual(unit(1, 1))
    expect(scene.ray!.x * scene.improving!.x + scene.ray!.y * scene.improving!.y).toBeGreaterThan(0)
    const level = levelLine(scene, scene.points[2]!)!
    expect(level.from.x + level.from.y).toBeCloseTo(2)
    expect(level.to.x + level.to.y).toBeCloseTo(2)
  })

  it('takes the unbounded ray straight from the entering column when an original variable enters', () => {
    const scene = planeScene(
      report(
        'max',
        [1, 2],
        [
          [[-1, 1], '<=', 1],
          [[1, -2], '<=', 2],
        ],
        [{ sl0: [1], sl1: [2] }, { sl0: [3, 0, -1, 1, 1], x1: [2, 1, -2, 0, 1] }],
        'x2',
      ),
    )

    expect(scene.lines[2]!.label).toBe('-x1 + x2 ≤ 1')
    expect(rounded(scene.ray!)).toEqual(unit(2, 1))
  })

  it('has no region when infeasible, and no line for a constraint without variables', () => {
    const scene = planeScene(
      report(
        'min',
        [1, 1],
        [
          [[1, 1], '<=', 1],
          [[1, 1], '>=', 3],
          [[0, 0], '<=', 5],
        ],
        [{ sl0: [1], sl1: [-3], sl2: [5] }],
      ),
    )

    expect(scene.region).toEqual([])
    expect(scene.lines[4]).toMatchObject({ label: '0 ≤ 5', segment: null })
    expect(rounded(scene.improving!)).toEqual(unit(-1, -1))
  })

  it('invents no feasible points near an infeasible problem, and decides 0 ≤ b exactly', () => {
    // Infeasible for the bridge: x1 - 2e-9·x2 ≥ 1 + 1e-10 would need x2 ≤ -0.05 at x1 = 1.
    const nearlyFeasible = planeScene(
      report(
        'max',
        [1, 1],
        [
          [[1, 0], '<=', 1],
          [[1, -2e-9], '>=', 1.0000000001],
        ],
        [{ sl0: [1], sl1: [-1.0000000001] }, { x1: [1], sl1: [-1e-10] }],
      ),
    )
    const holds = (line: PlaneLine, { x, y }: Point) => line.normal.x * x + line.normal.y * y - line.offset < 1e-6
    expect(nearlyFeasible.region.every((point) => nearlyFeasible.lines.every((line) => holds(line, point)))).toBe(true)

    const negligible = planeScene(
      report(
        'max',
        [1, 1],
        [
          [[1, 1], '<=', 1],
          [[0, 0], '<=', -1e-10],
        ],
        [{ sl0: [1], sl1: [-1e-10] }],
      ),
    )
    expect(negligible.region).toEqual([])
  })

  it('keeps the point still on a degenerate pivot', () => {
    const scene = planeScene(
      report(
        'max',
        [2, 1],
        [
          [[1, 1], '<=', 2],
          [[1, 0], '<=', 1],
          [[1, -1], '<=', 0],
        ],
        [{ sl0: [2], sl1: [1], sl2: [0] }, { x1: [0], sl0: [2], sl1: [1] }, { x1: [1], x2: [1], sl1: [0] }],
      ),
    )

    const [start, degenerate, end] = scene.points
    expect(samePoint(start!, degenerate!)).toBe(true)
    expect(samePoint(degenerate!, end!)).toBe(false)
  })

  it('tells a tiny move from a degenerate pivot', () => {
    const scene = planeScene(report('max', [1, 0], [[[1, 0], '<=', 1e-10]], [{ sl0: [1e-10] }, { x1: [1e-10] }]))

    expect(samePoint(scene.points[0]!, scene.points[1]!)).toBe(false)
  })
})
