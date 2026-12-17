import { isPlanar, planeScene, type PlaneScene } from '../model/plane'
import type { ProblemSpec, Report, Rules } from '../model/types'
import { highlightFor, lastCursor, pendingStep, tableauAt, unboundedHighlight } from '../model/walkthrough'
import type { SimplexEngine } from '../runtime/engine'
import { el, replaceChildren } from './dom'
import { planeView } from './planeView'
import { problemForm } from './problemForm'
import { outcomePanel, stepPanel } from './stepPanel'
import { basisSummary, tableauView } from './tableauView'

type View =
  | { kind: 'idle' }
  | { kind: 'failed'; error: string }
  /** The scene is computed once per report, and only for two variables: the cursor just picks what to draw of it. */
  | { kind: 'solved'; report: Report; cursor: number; scene: PlaneScene | null }

const DEFAULT_PROBLEM: ProblemSpec = {
  sense: 'max',
  variables: ['x1', 'x2', 'x3'],
  objective: ['3', '2', '5'],
  constraints: [
    { coefficients: ['5', '4', '1'], sense: '<=', rhs: '6' },
    { coefficients: ['3', '0', '2'], sense: '<=', rhs: '8' },
    { coefficients: ['4', '4', '2'], sense: '>=', rhs: '5' },
  ],
  entering_rule: 'bland',
  leaving_rule: 'minimum_ratio',
}

/** Wire the form, the walkthrough and the engine together, and re-render the results on every state change. */
export function mountApp(host: HTMLElement, engine: SimplexEngine): void {
  let view: View = { kind: 'idle' }
  const results = el('div', { class: 'results' })

  function show(next: View): void {
    view = next
    renderResults()
  }

  function move(delta: number): void {
    if (view.kind !== 'solved') return
    show({ ...view, cursor: clamp(view.cursor + delta, 0, lastCursor(view.report)) })
  }

  function renderResults(): void {
    if (view.kind === 'idle') {
      replaceChildren(
        results,
        el('p', { class: 'note placeholder', text: 'Enter a problem and press “Solve” to walk through the pivot steps.' }),
      )
      return
    }
    if (view.kind === 'failed') {
      replaceChildren(
        results,
        el('section', { class: 'panel error' }, [
          el('h3', { text: 'The problem was rejected' }),
          el('p', { text: view.error }),
        ]),
      )
      return
    }
    replaceChildren(results, ...walkthrough(view.report, view.cursor, view.scene, move))
  }

  const form = problemForm({
    rules: engine.rules,
    initial: defaultProblemFor(engine.rules),
    onSolve: (spec) => {
      try {
        const outcome = engine.solve(spec)
        show(outcome.ok ? solved(outcome.report) : { kind: 'failed', error: outcome.error })
      } catch (error) {
        // The bridge reports rejected problems as data, so reaching here means an unexpected bug: still tell the student.
        show({ kind: 'failed', error: `Unexpected error: ${error instanceof Error ? error.message : String(error)}` })
      }
    },
  })

  replaceChildren(host, form, results)
  renderResults()
}

function solved(report: Report): View {
  return { kind: 'solved', report, cursor: 0, scene: isPlanar(report) ? planeScene(report) : null }
}

function walkthrough(report: Report, cursor: number, scene: PlaneScene | null, move: (delta: number) => void): HTMLElement[] {
  const tableau = tableauAt(report, cursor)
  const step = pendingStep(report, cursor)
  const total = lastCursor(report)
  // Past the last step there is nothing pending to highlight — unless that is where an unbounded run stopped, in
  // which case the column that made it unbounded takes the place of a pivot that was never performed.
  const highlight = step ? highlightFor(tableau, step) : report.unbounded_direction ? unboundedHighlight(tableau, report.unbounded_direction) : null

  const tableauPanel = el('section', { class: 'panel tableau-panel' }, [
    el('header', { class: 'panel-header' }, [
      el('h2', { text: cursor === 0 ? 'Initial tableau' : `Tableau after step ${cursor}` }),
      navigation(cursor, total, move),
    ]),
    tableauView(tableau, highlight, report.sense),
    basisSummary(tableau, report.sense),
  ])
  return [
    scene ? el('div', { class: 'side-by-side' }, [tableauPanel, planeView(report, scene, cursor)]) : tableauPanel,
    step ? stepPanel(step, cursor + 1, total) : outcomePanel(report),
  ]
}

function navigation(cursor: number, total: number, move: (delta: number) => void): HTMLElement {
  return el('nav', { class: 'navigation' }, [
    navButton('‹ Back', () => move(-1), cursor === 0),
    el('span', { class: 'counter', text: `${cursor} / ${total}` }),
    navButton('Next ›', () => move(1), cursor === total),
  ])
}

function navButton(text: string, onClick: () => void, disabled: boolean): HTMLButtonElement {
  const button = el('button', { class: 'secondary', text, onClick })
  button.type = 'button'
  button.disabled = disabled
  return button
}

/** Fall back to whatever rules the bridge actually offers, so a renamed rule cannot leave the form unsolvable. */
function defaultProblemFor(rules: Rules): ProblemSpec {
  return { ...DEFAULT_PROBLEM, entering_rule: rules.defaults.entering, leaving_rule: rules.defaults.leaving }
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high)
}
