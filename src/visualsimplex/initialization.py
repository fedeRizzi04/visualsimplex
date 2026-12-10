from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from visualsimplex.rules import EnteringCandidate, EnteringVariableRule, LeavingCandidate, LeavingVariableRule, ViolatedConstraintCandidate, ViolatedConstraintRule, bland_rule, first_violated_constraint_rule, minimum_ratio_rule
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


class InitializationPivotStep(PivotStep):

    def __init__(self, before : Tableau, entering_candidates : Iterable[EnteringCandidate], entering : Variable, leaving_candidates : Iterable[LeavingCandidate], leaving : Variable, pivot : Fraction, after : Tableau, violated_row_basic_var : Variable):
        super().__init__(before, entering_candidates, entering, leaving_candidates, leaving, pivot, after)
        self._violated_row_basic_var = violated_row_basic_var # basic variable used to identify the violated row being repaired

    @property
    def violated_row_basic_var(self) -> Variable:
        return self._violated_row_basic_var

    @property
    def description(self) -> str:
        return 'initialization pivot step'


class InitializationResult:
    '''Result of an initialization strategy, including every pivot and its mathematical outcome.

    The steps argument is read once when the result is built, so whatever a caller does afterwards with what it
    passed cannot reach the result. The property returns a read-only sequence that can be iterated more than once.
    '''

    def __init__(self, initial_tableau : Tableau, steps : Iterable[InitializationPivotStep], status : InitializationStatus, termination_reason : str):
        self._initial_tableau = initial_tableau
        self._steps : tuple[InitializationPivotStep, ...] = tuple(steps)
        self._status = status
        self._termination_reason = termination_reason

    @property
    def initial_tableau(self) -> Tableau:
        return self._initial_tableau

    @property
    def steps(self) -> Sequence[InitializationPivotStep]:
        return self._steps

    @property
    def status(self) -> InitializationStatus:
        return self._status

    @property
    def termination_reason(self) -> str:
        return self._termination_reason

    @property
    def final_tableau(self) -> Tableau:
        return self._steps[-1].after if self._steps else self._initial_tableau

    def __iter__(self) -> Iterator[InitializationPivotStep]:
        return iter(self._steps)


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
        current = tableau
        steps : list[InitializationPivotStep] = []
        visited_states : set[tuple[tuple[Variable, ...], Variable]] = set() # the next pivot depends on the basis in row order and on the row being repaired
        while not current.is_feasible_basis():
            violated_row_basic_var = self._choose_violated_constraint(current).basic_var # ValueError cannot be raised because the basis is not feasible, so there is at least one violated constraint
            for step in self._repair_constraint(current, violated_row_basic_var):
                state = (basis_by_row(step.before), violated_row_basic_var)
                if state in visited_states:
                    return InitializationResult(tableau, steps, InitializationStatus.CYCLING, cycling_reason(step.before))
                visited_states.add(state)
                steps.append(step)
                current = step.after
            if current.is_basic_variable(violated_row_basic_var) and current.get_value_for_basic_var(violated_row_basic_var) < 0:
                reason = f'constraint associated with {violated_row_basic_var} remains violated after its infeasibility has been minimized'
                return InitializationResult(tableau, steps, InitializationStatus.INFEASIBLE, reason)
        return InitializationResult(tableau, steps, InitializationStatus.FEASIBLE, 'a feasible basis has been reached')

    def _choose_violated_constraint(self, tableau : Tableau) -> ViolatedConstraintCandidate:
        '''given a tableau, this method returns the violated constraint to work on minimizing the violation'''
        candidates = tuple(ViolatedConstraintCandidate(row.basic_var, row.rhs) for row in tableau.rows if row.rhs < 0)
        return self.violated_constraint_rule(candidates)

    def _repair_constraint(self, tableau : Tableau, violated_row_basic_var : Variable) -> Iterator[InitializationPivotStep]:
        '''Yield the pivots that minimize the violation of one row: they stop when the row is satisfied, when no pivot can
        reduce its violation any further, or after the last-resort pivot on the violated row itself.'''
        current = tableau
        while current.get_value_for_basic_var(violated_row_basic_var) < 0:
            violated_row = next(row for row in current.rows if row.basic_var == violated_row_basic_var)
            entering_candidates = self._entering_candidates(current, violated_row.coefficients)
            if not entering_candidates:
                return
            entering = self.entering_rule(entering_candidates)
            entering_index = current.get_var_index(entering)
            leaving_candidates = self._leaving_candidates(current, entering_index, violated_row_basic_var)
            if leaving_candidates:
                leaving = self.leaving_rule(leaving_candidates)
            else: # no leaving candidates, then the last possibility is to pivot on the same row
                leaving = LeavingCandidate(violated_row_basic_var, violated_row.coefficients[entering_index], violated_row.rhs)
                leaving_candidates = (leaving,)
            after = current.pivot(entering, leaving.var)
            yield InitializationPivotStep(current, entering_candidates, entering, leaving_candidates, leaving.var, leaving.pivot, after, violated_row_basic_var)
            if leaving.var == violated_row_basic_var: # pivot on the same row
                return
            current = after

    def _entering_candidates(self, tableau : Tableau, coefficients : Sequence[Fraction]) -> tuple[EnteringCandidate, ...]:
        '''Return the candidates the entering rule chooses among: the variables whose coefficient in the violated row is negative.'''
        return tuple(EnteringCandidate(var, coefficient) for var, coefficient in zip(tableau.variables, coefficients) if coefficient < 0)

    def _leaving_candidates(self, tableau : Tableau, entering_index : int, violated_row_basic_var : Variable) -> tuple[LeavingCandidate, ...]:
        '''Return the candidates the leaving rule chooses among: the feasible rows other than the violated one admitting a positive pivot.'''
        return tuple(LeavingCandidate(row.basic_var, row.coefficients[entering_index], row.rhs)
                     for row in tableau.rows if row.basic_var != violated_row_basic_var and row.rhs >= 0 and row.coefficients[entering_index] > 0)
