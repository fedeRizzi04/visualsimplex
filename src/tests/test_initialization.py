from dataclasses import FrozenInstanceError

import pytest

from visualsimplex import LPProblem
from visualsimplex.initialization import BalinskiGomoryInitializer, InitializationStatus
from visualsimplex.rules import EnteringCandidate, LeavingCandidate
from visualsimplex.tableau import Tableau


def make_tableau(costs, *constraints):
    '''Tableau of min costs * x subject to coefficients * x <= rhs, for each (coefficients, rhs), on its slack basis.'''
    problem = LPProblem.from_coefficients("min", costs, [(coefficients, "<=", rhs) for coefficients, rhs in constraints])
    return Tableau.from_canonical_form(problem.from_inequality_form_to_canonical_form())


def test_strategy_run_rejects_an_already_feasible_basis():
    with pytest.raises(ValueError, match="already feasible"):
        BalinskiGomoryInitializer().run(make_tableau((0,), ((1,), 1)))


def test_balinski_gomory_initializer_configuration_is_immutable():
    with pytest.raises(FrozenInstanceError):
        BalinskiGomoryInitializer().entering_rule = None


def test_balinski_gomory_optimizes_a_violated_constraint_until_it_becomes_feasible():
    tableau = make_tableau((2, 3), ((1, 0), 2), ((0, 1), 10), ((-1, -1), -4))
    x1, x2, s1, s2, s3 = tableau.variables

    initialization = BalinskiGomoryInitializer().run(tableau)
    first, second = initialization
    result = initialization.final_tableau

    assert initialization.status is InitializationStatus.FEASIBLE
    assert result.is_feasible_basis()
    assert result.basic_variables == (x1, x2, s3)
    assert result.get_value_for_basic_var(s3) == 8
    assert (first.entering, first.leaving, second.entering, second.leaving) == (x1, s1, x2, s2)
    assert first.violated_row_basic_var == second.violated_row_basic_var == s3
    assert first.entering_candidates == (EnteringCandidate(x1, -1), EnteringCandidate(x2, -1))
    assert first.leaving_candidates == (LeavingCandidate(s1, 1, 2),)


def test_balinski_gomory_uses_a_negative_pivot_when_the_auxiliary_problem_is_unbounded():
    tableau = make_tableau((2,), ((0,), 6), ((-1,), -4))
    x, s1, s2 = tableau.variables

    initialization = BalinskiGomoryInitializer().run(tableau)
    (step,) = initialization

    assert initialization.status is InitializationStatus.FEASIBLE
    assert initialization.final_tableau.basic_variables == (x, s1)
    assert initialization.final_tableau.get_value_for_basic_var(x) == 4
    assert step.pivot == -1
    assert step.entering_candidates == (EnteringCandidate(x, -1),)
    assert step.leaving_candidates == (LeavingCandidate(s2, -1, -4),)


def test_balinski_gomory_stops_optimizing_a_constraint_as_soon_as_its_rhs_is_non_negative():
    tableau = make_tableau((0, 0), ((1, 0), 2), ((-1, -1), -2))

    initialization = BalinskiGomoryInitializer().run(tableau)

    assert initialization.final_tableau.get_value_for_basic_var(tableau.variables[-1]) == 0
    assert len(initialization.steps) == 1


def test_balinski_gomory_detects_an_infeasible_problem():
    tableau = make_tableau((0,), ((1,), -1))

    initialization = BalinskiGomoryInitializer().run(tableau)

    assert initialization.status is InitializationStatus.INFEASIBLE
    assert initialization.steps == ()
    assert initialization.final_tableau is tableau
    assert initialization.termination_reason


def test_balinski_gomory_delegates_the_order_of_violated_constraints_to_the_given_rule():
    tableau = make_tableau((0, 0), ((-1, 0), -1), ((0, -1), -2))
    _, _, s1, s2 = tableau.variables

    initialization = BalinskiGomoryInitializer(violated_constraint_rule=lambda candidates: tuple(candidates)[-1]).run(tableau)

    assert initialization.status is InitializationStatus.FEASIBLE
    assert tuple(step.violated_row_basic_var for step in initialization) == (s2, s1)
