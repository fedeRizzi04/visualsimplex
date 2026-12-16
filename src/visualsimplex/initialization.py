from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from visualsimplex.rules import EnteringCandidate, EnteringVariableRule, LeavingCandidate, LeavingVariableRule, ViolatedConstraintCandidate, ViolatedConstraintRule, bland_rule, choose, first_violated_constraint_rule, minimum_ratio_rule
from visualsimplex.steps import PivotStep
from visualsimplex.tableau import Tableau
from visualsimplex.value_objects import Variable


class InitializationStatus(Enum):
    FEASIBLE = 'feasible'
    INFEASIBLE = 'infeasible'
    CYCLING = 'cycling'


def basis_by_row(tableau : Tableau) -> tuple[Variable, ...]:
    '''The basic variables in row order: the rules break ties in this order, so it is part of what a revisit repeats.'''
    return tuple(row.basic_var for row in tableau.rows)


def cycling_reason(tableau : Tableau) -> str:
    '''Explain why a run stopped on a basis it had already visited.'''
    basis = ', '.join(str(var) for var in basis_by_row(tableau))
    return f'the basis ({basis}) repeats an earlier one, so the pivot rules are cycling'


@dataclass(frozen=True)
class InitializationPivotStep(PivotStep):
    violated_row_basic_var : Variable # basic variable used to identify the violated row being repaired

    @property
    def description(self) -> str:
        return 'initialization pivot step'


@dataclass(frozen=True)
class InitializationResult:
    '''Result of an initialization strategy, including every pivot and its mathematical outcome.'''

    initial_tableau : Tableau
    steps : Sequence[InitializationPivotStep]
    status : InitializationStatus
    termination_reason : str

    def __post_init__(self):
        object.__setattr__(self, 'steps', tuple(self.steps))

    @property
    def final_tableau(self) -> Tableau:
        return self.steps[-1].after if self.steps else self.initial_tableau

    def __iter__(self) -> Iterator[InitializationPivotStep]:
        return iter(self.steps)


class InitializationStrategy(ABC):
    '''Strategy that returns its pivot steps together with the resulting initialization status.'''

    def run(self, tableau : Tableau) -> InitializationResult:
        '''Validate and execute the initialization strategy.'''
        if tableau.is_feasible_basis():
            raise ValueError('cannot initialize a tableau whose basis is already feasible')
        return self.initialize(tableau)

    @abstractmethod
    def initialize(self, tableau : Tableau) -> InitializationResult:
        pass


@dataclass(frozen=True)
class BalinskiGomoryInitializer(InitializationStrategy):
    violated_constraint_rule : ViolatedConstraintRule = first_violated_constraint_rule
    entering_rule : EnteringVariableRule = bland_rule
    leaving_rule : LeavingVariableRule = minimum_ratio_rule

    def initialize(self, tableau : Tableau) -> InitializationResult:
        '''Repair one violated row at a time, until the basis is feasible or a row cannot be repaired.'''
        current = tableau
        steps : list[InitializationPivotStep] = []
        visited_states : set[tuple[tuple[Variable, ...], Variable]] = set() # the next pivot depends on the basis in row order and on the row being repaired

        while not current.is_feasible_basis():
            violated_var = self._choose_violated_constraint(current).basic_var
            while current.is_basic_variable(violated_var) and current.get_value_for_basic_var(violated_var) < 0:
                state = (basis_by_row(current), violated_var)
                if state in visited_states:
                    return InitializationResult(tableau, steps, InitializationStatus.CYCLING, cycling_reason(current))
                visited_states.add(state)

                step = self._repair_step(current, violated_var)
                if step is None:
                    reason = f'constraint associated with {violated_var} remains violated after its infeasibility has been minimized'
                    return InitializationResult(tableau, steps, InitializationStatus.INFEASIBLE, reason)
                steps.append(step)
                current = step.after

        return InitializationResult(tableau, steps, InitializationStatus.FEASIBLE, 'a feasible basis has been reached')

    def _choose_violated_constraint(self, tableau : Tableau) -> ViolatedConstraintCandidate:
        '''Choose which violated row to repair next.'''
        candidates = tuple(ViolatedConstraintCandidate(row.basic_var, row.rhs) for row in tableau.rows if row.rhs < 0)
        return choose(self.violated_constraint_rule, candidates)

    def _repair_step(self, tableau : Tableau, violated_var : Variable) -> InitializationPivotStep | None:
        '''Perform one pivot towards satisfying a violated row, or return None when the row can never be satisfied.

        A degenerate pivot changes the basis but leaves the violation as it is.
        '''
        violated_row = tableau.row_of(violated_var)
        entering_candidates = tuple(EnteringCandidate(var, coefficient) for var, coefficient in zip(tableau.variables, violated_row.coefficients) if coefficient < 0)
        if not entering_candidates:
            return None
        entering = choose(self.entering_rule, entering_candidates)

        leaving_candidates = tableau.leaving_candidates(entering.var)
        if leaving_candidates:
            leaving = choose(self.leaving_rule, leaving_candidates)
        else: # no feasible row limits the entering variable, so it can grow until the violated row itself is satisfied
            leaving = LeavingCandidate(violated_var, entering.reduced_cost, violated_row.rhs)
            leaving_candidates = (leaving,)

        after = tableau.pivot(entering.var, leaving.var)
        return InitializationPivotStep(tableau, entering_candidates, entering.var, leaving_candidates, leaving.var, leaving.pivot, after, violated_var)
