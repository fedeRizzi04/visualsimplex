from fractions import Fraction

import pytest

from visualsimplex import BalinskiGomoryInitializer, Constraint, ConstraintSense, Expression, LPProblem, Objective, OptimizationSense, PivotStep, SimplexAlgorithm, SimplexStatus, Term, VarKind, Variable, dantzig_rule
from visualsimplex.tableau import Tableau


def var(symbol, kind=VarKind.ORIGINAL):
    return Variable(kind, symbol)


def problem(objective_terms, constraints):
    return LPProblem(Objective(Expression(objective_terms), OptimizationSense.MINIMIZE), constraints)


def test_solve_inequality_form_rejects_a_problem_with_equality_constraints():
    x = var('x')
    equality_problem = problem((Term(x, Fraction(-1)),), (Constraint(Expression((Term(x, Fraction(1)),)), Fraction(4), ConstraintSense.EQ),))

    with pytest.raises(ValueError):
        SimplexAlgorithm().solve_inequality_form(equality_problem)


def test_simplex_algorithm_uses_the_configured_entering_and_leaving_rules():
    x1, x2 = var('x1'), var('x2')
    lp_problem = problem(
        (Term(x1, Fraction(-1)), Term(x2, Fraction(-2))),
        (Constraint(Expression((Term(x1, Fraction(1)), Term(x2, Fraction(1)))), Fraction(4), ConstraintSense.LE),),
    )
    choices = []

    def choose_first_entering(candidates):
        candidates = tuple(candidates)
        choices.append(candidates)
        return candidates[0]

    def choose_first_leaving(candidates):
        candidates = tuple(candidates)
        choices.append(candidates)
        return candidates[0]

    report = SimplexAlgorithm(choose_first_entering, choose_first_leaving).solve_inequality_form(lp_problem)
    step = next(iter(report.optimization_steps))

    assert report.status is SimplexStatus.OPTIMAL
    assert step.entering == x1
    assert step.leaving.symbol == 'sl0'
    assert len(choices) == 4
    assert tuple(step.entering for step in report.optimization_steps) == (x1, x2)
    assert tuple(report.initialization_steps) == ()
    assert tuple(report.steps) == tuple(report.optimization_steps)


def test_optimization_steps_record_the_candidates_each_choice_was_made_among():
    x1, x2 = var('x1'), var('x2')
    lp_problem = problem(
        (Term(x1, Fraction(-3)), Term(x2, Fraction(-2))),
        (
            Constraint(Expression((Term(x1, Fraction(1)), Term(x2, Fraction(1)))), Fraction(4), ConstraintSense.LE),
            Constraint(Expression((Term(x1, Fraction(1)), Term(x2, Fraction(3)))), Fraction(6), ConstraintSense.LE),
        ),
    )

    report = SimplexAlgorithm().solve_inequality_form(lp_problem)
    step = report.optimization_steps[0]

    assert tuple(candidate.var for candidate in step.entering_candidates) == (x1, x2)
    assert tuple(candidate.reduced_cost for candidate in step.entering_candidates) == (Fraction(-3), Fraction(-2))
    assert step.entering == x1
    assert tuple(candidate.var.symbol for candidate in step.leaving_candidates) == ('sl0', 'sl1')
    assert tuple(candidate.ratio for candidate in step.leaving_candidates) == (Fraction(4), Fraction(6))
    assert step.leaving in tuple(candidate.var for candidate in step.leaving_candidates)


def test_perform_pivot_records_no_candidates_when_no_rule_selected_the_pivot():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(1)),),
        (Constraint(Expression((Term(x, Fraction(1)),)), Fraction(4), ConstraintSense.LE),),
    )
    tableau = Tableau.from_canonical_form(lp_problem.from_inequality_form_to_canonical_form())
    leaving = next(iter(tableau.basic_variables))

    step = SimplexAlgorithm().perform_pivot(tableau, x, leaving)

    assert tuple(step.entering_candidates) == ()
    assert tuple(step.leaving_candidates) == ()


def test_simplex_report_contains_initialization_steps_before_optimization_steps():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(1)),),
        (
            Constraint(Expression((Term(x, Fraction(1)),)), Fraction(2), ConstraintSense.GE),
            Constraint(Expression((Term(x, Fraction(1)),)), Fraction(5), ConstraintSense.LE),
        ),
    )
    initializer = BalinskiGomoryInitializer()

    report = SimplexAlgorithm(initialization_strategy=initializer).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.OPTIMAL
    assert len(tuple(report.initialization_steps)) == 1
    assert len(tuple(report.optimization_steps)) == 1
    assert tuple(report) == (*report.initialization_steps, *report.optimization_steps)
    assert all(isinstance(step, PivotStep) for step in report)
    assert report.final_tableau.is_optimal_basis()
    assert str(report.initial_tableau) in str(report)
    assert all(str(step) in str(report) for step in report)
    assert report.termination_reason in str(report)


def test_simplex_algorithm_reports_an_unbounded_problem():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(-1)),),
        (Constraint(Expression((Term(x, Fraction(-1)),)), Fraction(0), ConstraintSense.LE),),
    )

    report = SimplexAlgorithm().solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.UNBOUNDED
    assert tuple(report.steps) == ()
    assert report.final_tableau is report.initial_tableau
    assert not report.final_tableau.is_optimal_basis()
    assert report.unbounded_direction == x


def test_unbounded_direction_is_the_entering_variable_chosen_by_the_rule():
    # x2 and x3 can grow forever from the start, but Dantzig's rule chooses x1 first and then x3
    lp_problem = LPProblem.from_coefficients('max', (3, 1, 2), [((1, 0, 0), '<=', 1)])

    report = SimplexAlgorithm(entering_rule=dantzig_rule).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.UNBOUNDED
    assert [step.entering.symbol for step in report.steps] == ['x1']
    assert report.unbounded_direction.symbol == 'x3'


def test_simplex_algorithm_reports_an_infeasible_problem_and_uses_the_initial_tableau_when_no_pivots_were_performed():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(1)),),
        (Constraint(Expression((Term(x, Fraction(1)),)), Fraction(-1), ConstraintSense.LE),),
    )

    report = SimplexAlgorithm().solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.INFEASIBLE
    assert tuple(report.steps) == ()
    assert report.final_tableau is report.initial_tableau
    assert report.termination_reason


def test_simplex_algorithm_preserves_steps_produced_before_infeasibility_is_proved():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(1)),),
        (
            Constraint(Expression((Term(x, Fraction(1)),)), Fraction(0), ConstraintSense.LE),
            Constraint(Expression((Term(x, Fraction(1)),)), Fraction(1), ConstraintSense.GE),
        ),
    )

    report = SimplexAlgorithm().solve_inequality_form(lp_problem)
    initialization_steps = tuple(report.initialization_steps)

    assert report.status is SimplexStatus.INFEASIBLE
    assert len(initialization_steps) == 1
    assert report.final_tableau is initialization_steps[-1].after


def test_perform_pivot_does_not_require_the_entering_variable_to_be_a_simplex_candidate():
    x = var('x')
    lp_problem = problem(
        (Term(x, Fraction(1)),),
        (Constraint(Expression((Term(x, Fraction(1)),)), Fraction(4), ConstraintSense.LE),),
    )
    tableau = Tableau.from_canonical_form(lp_problem.from_inequality_form_to_canonical_form())
    leaving = next(iter(tableau.basic_variables))

    step = SimplexAlgorithm().perform_pivot(tableau, x, leaving)

    assert step.entering == x
    assert step.leaving == leaving
    assert step.pivot == Fraction(1)
    assert step.after.is_basic_variable(x)
    assert not tableau.is_basic_variable(x)
    assert all(value in str(step) for value in (str(step.entering), str(step.leaving), str(step.pivot)))


BEALE_CONSTRAINTS = [(('1/4', -8, -1, 9), '<=', 0), (('1/2', -12, '-1/2', 3), '<=', 0), ((0, 0, 1, 0), '<=', 1)]


def test_simplex_stops_at_the_first_repeated_basis_when_the_rules_cycle():
    beale = LPProblem.from_coefficients('min', ('-3/4', 20, '-1/2', 6), BEALE_CONSTRAINTS)

    report = SimplexAlgorithm(entering_rule=dantzig_rule).solve_inequality_form(beale)

    assert report.status is SimplexStatus.CYCLING
    assert report.final_tableau.rows == report.initial_tableau.rows
    assert len(report.optimization_steps) == 6


def test_rules_that_cycle_can_hide_an_unbounded_direction_they_never_choose():
    # x5 can grow forever, but Dantzig's rule keeps cycling among the variables of Beale's example
    constraints = [((*coefficients, 0), sense, rhs) for coefficients, sense, rhs in BEALE_CONSTRAINTS]
    lp_problem = LPProblem.from_coefficients('min', ('-3/4', 20, '-1/2', 6, '-1/4'), constraints)

    assert SimplexAlgorithm(entering_rule=dantzig_rule).solve_inequality_form(lp_problem).status is SimplexStatus.CYCLING
    assert SimplexAlgorithm().solve_inequality_form(lp_problem).status is SimplexStatus.UNBOUNDED


def test_initialization_stops_at_the_first_repeated_basis_when_the_rules_cycle():
    beale_objective_as_violated_row = (('-3/4', 20, '-1/2', 6), '<=', -100)
    lp_problem = LPProblem.from_coefficients('min', (0, 0, 0, 0), [beale_objective_as_violated_row, *BEALE_CONSTRAINTS])

    report = SimplexAlgorithm(entering_rule=dantzig_rule).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.CYCLING
    assert report.final_tableau.rows == report.initial_tableau.rows
    assert len(report.initialization_steps) == 6
    assert not report.optimization_steps


def test_simplex_does_not_report_cycling_when_a_basis_returns_with_its_rows_in_a_different_order():
    rows = ((-4, -2, 1, -3), (-2, 4, 0, 1), (-5, 1, 5, 3), (-3, 1, 1, 3), (-2, -4, 2, 5))
    lp_problem = LPProblem.from_coefficients('min', (1, 5, 1, -2), [(row, '<=', 0) for row in rows])

    def first_minimum_ratio_in_row_order_rule(candidates):
        return min(candidates, key=lambda candidate: candidate.ratio)

    report = SimplexAlgorithm(entering_rule=dantzig_rule, leaving_rule=first_minimum_ratio_in_row_order_rule).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.OPTIMAL


def test_initialization_does_not_report_cycling_when_a_basis_returns_while_repairing_another_row():
    lp_problem = LPProblem.from_coefficients('min', (0, 0), [((-3, 2), '<=', -3), ((2, -3), '<=', -1), ((1, -2), '<=', 4)])

    def largest_ratio_rule(candidates):
        return max(candidates, key=lambda candidate: candidate.ratio)

    report = SimplexAlgorithm(leaving_rule=largest_ratio_rule).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.OPTIMAL


def test_initialization_report_ends_at_the_first_repeated_state_even_across_row_repairs():
    lp_problem = LPProblem.from_coefficients('min', (0, 0), [((3, -2), '<=', -2), ((-3, 2), '<=', 3), ((0, 3), '<=', 3)])

    def largest_ratio_rule(candidates):
        return max(candidates, key=lambda candidate: candidate.ratio)

    report = SimplexAlgorithm(leaving_rule=largest_ratio_rule).solve_inequality_form(lp_problem)

    assert report.status is SimplexStatus.CYCLING
    assert len(report.initialization_steps) == 2
