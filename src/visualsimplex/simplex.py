from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import chain
from visualsimplex.initialization import BalinskiGomoryInitializer, InitializationPivotStep, InitializationResult, InitializationStatus, InitializationStrategy, basis_by_row, cycling_reason
from visualsimplex.lp_problem import CanonicalFormLPProblem, LPProblem
from visualsimplex.rules import EnteringCandidate, EnteringVariableRule, LeavingCandidate, LeavingVariableRule, bland_rule, choose, minimum_ratio_rule
from visualsimplex.steps import PivotStep
from visualsimplex.tableau import Tableau
from visualsimplex.value_objects import Variable


class SimplexStatus(Enum):
    '''Mathematical outcome reached by a complete simplex execution.'''

    OPTIMAL = 'optimal'
    UNBOUNDED = 'unbounded'
    INFEASIBLE = 'infeasible'
    CYCLING = 'cycling'


FAILED_INITIALIZATION_STATUS = {
    InitializationStatus.INFEASIBLE: SimplexStatus.INFEASIBLE,
    InitializationStatus.CYCLING: SimplexStatus.CYCLING,
}
'''Outcome of the whole execution when the initialization does not reach a feasible basis.'''


class SimplexPivotStep(PivotStep):
    '''Description of one pivot performed during primal-simplex optimization.'''

    @property
    def description(self) -> str:
        return 'primal-simplex pivot step'


@dataclass(frozen=True)
class SimplexReport:
    '''Structured report of initialization, optimization and the final mathematical outcome.

    Iterating over the report yields initialization pivot steps followed by primal-simplex pivot steps, preserving
    their execution order. The two phases remain separately available for clients that present them differently.
    unbounded_direction is the entering variable that can grow forever in the final tableau; it is None for every
    status other than UNBOUNDED.
    '''

    original_problem : LPProblem
    canonical_problem : CanonicalFormLPProblem
    initial_tableau : Tableau
    initialization_steps : Sequence[InitializationPivotStep]
    optimization_steps : Sequence[SimplexPivotStep]
    status : SimplexStatus
    termination_reason : str
    unbounded_direction : Variable | None = None

    def __post_init__(self):
        object.__setattr__(self, 'initialization_steps', tuple(self.initialization_steps))
        object.__setattr__(self, 'optimization_steps', tuple(self.optimization_steps))

    @property
    def steps(self) -> Iterator[PivotStep]:
        return chain(self.initialization_steps, self.optimization_steps)

    @property
    def final_tableau(self) -> Tableau:
        if self.optimization_steps:
            return self.optimization_steps[-1].after
        if self.initialization_steps:
            return self.initialization_steps[-1].after
        return self.initial_tableau

    def __iter__(self) -> Iterator[PivotStep]:
        return self.steps

    def __str__(self) -> str:
        lines = ['Initial tableau:', str(self.initial_tableau)]
        for index, step in enumerate(self, start=1):
            lines.extend(('', f'Step {index}: {step}', str(step.after)))
        lines.extend(('', f'Status: {self.status.value}', self.termination_reason))
        return '\n'.join(lines)


class SimplexAlgorithm:
    '''Run simplex automatically with configurable rules while keeping direct pivot execution permissive.'''

    def __init__(self, entering_rule : EnteringVariableRule = bland_rule, leaving_rule : LeavingVariableRule = minimum_ratio_rule, initialization_strategy : InitializationStrategy | None = None):
        self._entering_rule = entering_rule
        self._leaving_rule = leaving_rule
        self._initialization_strategy = initialization_strategy if initialization_strategy is not None else BalinskiGomoryInitializer(entering_rule=self._entering_rule, leaving_rule=self._leaving_rule)

    def solve_inequality_form(self, problem : LPProblem) -> SimplexReport:
        '''Solve an LP problem whose constraints are all inequalities and report every performed pivot.'''
        if not problem.is_in_inequality_form():
            raise ValueError('solve_inequality_form requires every constraint to be an inequality')

        canonical_problem = problem.from_inequality_form_to_canonical_form()
        initial_tableau = Tableau.from_canonical_form(canonical_problem)
        initialization = self._initialize(initial_tableau)
        optimization_steps : list[SimplexPivotStep] = []

        def finish(status : SimplexStatus, reason : str, unbounded_direction : Variable | None = None) -> SimplexReport:
            return SimplexReport(problem, canonical_problem, initial_tableau, initialization.steps, optimization_steps, status, reason, unbounded_direction)

        if initialization.status is not InitializationStatus.FEASIBLE:
            return finish(FAILED_INITIALIZATION_STATUS[initialization.status], initialization.termination_reason)

        current = initialization.final_tableau
        visited_bases : set[tuple[Variable, ...]] = set()
        while not current.is_optimal_basis():
            basis = basis_by_row(current)
            if basis in visited_bases:
                return finish(SimplexStatus.CYCLING, cycling_reason(current))
            visited_bases.add(basis)

            entering_candidates = current.entering_candidates()
            entering = choose(self._entering_rule, entering_candidates)

            leaving_candidates = current.leaving_candidates(entering.var)
            if not leaving_candidates:
                return finish(SimplexStatus.UNBOUNDED, 'an improving variable has no eligible leaving variable', entering.var)
            leaving = choose(self._leaving_rule, leaving_candidates)

            step = self.perform_pivot(current, entering.var, leaving.var, entering_candidates=entering_candidates, leaving_candidates=leaving_candidates)
            optimization_steps.append(step)
            current = step.after

        return finish(SimplexStatus.OPTIMAL, 'an optimal feasible basis has been reached')

    def _initialize(self, tableau : Tableau) -> InitializationResult:
        '''Find a first feasible basis, which takes no pivot when the starting one is already feasible.'''
        if tableau.is_feasible_basis():
            return InitializationResult(tableau, (), InitializationStatus.FEASIBLE, 'the starting basis is already feasible')
        return self._initialization_strategy.run(tableau)

    def perform_pivot(self, tableau : Tableau, entering : Variable, leaving : Variable, *, entering_candidates : Iterable[EnteringCandidate] = (), leaving_candidates : Iterable[LeavingCandidate] = ()) -> SimplexPivotStep:
        '''Perform and describe any algebraically valid pivot, even one that the selection rules would not choose.

        The candidates are the alternatives the pivot was chosen among: they are empty when no rule selected it.
        '''
        after = tableau.pivot(entering, leaving)
        pivot = tableau.row_of(leaving).coefficients[tableau.get_var_index(entering)]
        return SimplexPivotStep(tableau, entering_candidates, entering, leaving_candidates, leaving, pivot, after)
