import type { ProblemSpec } from './types'

export interface Example {
  label: string
  description: string
  /** Each example brings its own rules: the cycling one, for instance, only cycles with Dantzig's rule. */
  spec: ProblemSpec
}

/** The polygon of the 2D examples: with Bland's rule the basic solution walks around it, one vertex per pivot. */
const POLYGON: ProblemSpec['constraints'] = [
  { coefficients: ['-1', '2'], sense: '<=', rhs: '8' },
  { coefficients: ['1', '1'], sense: '<=', rhs: '10' },
  { coefficients: ['1', '0'], sense: '<=', rhs: '7' },
]

const BLAND = { entering_rule: 'bland', leaving_rule: 'minimum_ratio' }

export const EXAMPLES: Example[] = [
  {
    label: '2D',
    description: 'Two variables, drawn in the plane: the basic solution moves from vertex to vertex up to the optimum',
    spec: {
      sense: 'max',
      variables: ['x1', 'x2'],
      objective: ['1', '2'],
      constraints: POLYGON,
      ...BLAND,
    },
  },
  {
    label: '2D with initialization',
    description: 'The origin violates the "≥" constraint, so a feasible basis is found first and then optimized',
    spec: {
      sense: 'max',
      variables: ['x1', 'x2'],
      objective: ['1', '2'],
      constraints: [...POLYGON, { coefficients: ['1', '1'], sense: '>=', rhs: '2' }],
      ...BLAND,
    },
  },
  {
    label: '2D degenerate',
    description: 'Three lines meet at the origin: the first pivot changes the basis but the point does not move',
    spec: {
      sense: 'max',
      variables: ['x1', 'x2'],
      objective: ['2', '1'],
      constraints: [
        { coefficients: ['1', '-1'], sense: '<=', rhs: '0' },
        { coefficients: ['1', '1'], sense: '<=', rhs: '6' },
        { coefficients: ['0', '1'], sense: '<=', rhs: '4' },
      ],
      ...BLAND,
    },
  },
  {
    label: '2D unbounded',
    description: 'The feasible region is unbounded and the objective grows forever along one of its edges',
    spec: {
      sense: 'max',
      variables: ['x1', 'x2'],
      objective: ['1', '1'],
      constraints: [
        { coefficients: ['-1', '1'], sense: '<=', rhs: '2' },
        { coefficients: ['1', '-2'], sense: '<=', rhs: '4' },
      ],
      ...BLAND,
    },
  },
  {
    label: '2D infeasible',
    description: 'No point of the square satisfies x1 + x2 ≥ 7, so there is no feasible basis',
    spec: {
      sense: 'max',
      variables: ['x1', 'x2'],
      objective: ['1', '1'],
      constraints: [
        { coefficients: ['1', '0'], sense: '<=', rhs: '3' },
        { coefficients: ['0', '1'], sense: '<=', rhs: '3' },
        { coefficients: ['1', '1'], sense: '>=', rhs: '7' },
      ],
      ...BLAND,
    },
  },
  {
    label: 'Cycling',
    description: "Beale's example: with Dantzig's rule the basis comes back to the initial one after six pivots",
    spec: {
      sense: 'min',
      variables: ['x1', 'x2', 'x3', 'x4'],
      objective: ['-3/4', '20', '-1/2', '6'],
      constraints: [
        { coefficients: ['1/4', '-8', '-1', '9'], sense: '<=', rhs: '0' },
        { coefficients: ['1/2', '-12', '-1/2', '3'], sense: '<=', rhs: '0' },
        { coefficients: ['0', '0', '1', '0'], sense: '<=', rhs: '1' },
      ],
      entering_rule: 'dantzig',
      leaving_rule: 'minimum_ratio',
    },
  },
]
