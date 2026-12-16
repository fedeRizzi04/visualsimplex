from fractions import Fraction

import pytest

from visualsimplex import Constraint, ConstraintSense, Expression, LPProblem, Objective, OptimizationSense, Term, VarDomain, VarKind, Variable
from visualsimplex.rules import EnteringCandidate, LeavingCandidate, bland_rule, dantzig_rule, minimum_ratio_rule
from visualsimplex.tableau import Tableau, TableauRow, _get_basic_var


def var(symbol, kind=VarKind.ORIGINAL):
    return Variable(kind, symbol)


def make_tableau(costs, *constraints):
    '''Tableau of min costs * x subject to coefficients * x <= rhs, for each (coefficients, rhs), on its slack basis.'''
    problem = LPProblem.from_coefficients("min", costs, [(coefficients, "<=", rhs) for coefficients, rhs in constraints])
    return Tableau.from_canonical_form(problem.from_inequality_form_to_canonical_form())


@pytest.mark.parametrize(
    ("expression", "basic_vars"),
    [
        (Expression((Term(var("x"), Fraction(1)),)), frozenset((var("s", VarKind.SLACK),))),
        (Expression((Term(var("s1", VarKind.SLACK), Fraction(1)), Term(var("s2", VarKind.SLACK), Fraction(1)))), frozenset((var("s1", VarKind.SLACK), var("s2", VarKind.SLACK)))),
    ],
)
def test_get_basic_var_rejects_missing_or_ambiguous_basic_variables(expression, basic_vars):
    with pytest.raises(ValueError):
        _get_basic_var(expression, basic_vars)


X, S = var("x"), var("s", VarKind.SLACK)


@pytest.mark.parametrize(
    ("variables", "costs", "rows", "expected_error"),
    [
        ((S, X), (0, -1), (TableauRow((1, 2), 4, S),), "natural order"),
        ((Variable(VarKind.ORIGINAL, "x", VarDomain.FREE), S), (-1, 0), (TableauRow((2, 1), 4, S),), "non-negative"),
        ((X, S), (-1,), (TableauRow((2, 1), 4, S),), "one coefficient per variable"),
        ((X, S), (-1, 0), (TableauRow((2,), 4, S),), "one coefficient per variable"),
        ((X, S), (-1, 0), (TableauRow((2, 2), 4, S),), "basic variable s"),
        ((X, S), (-1, 1), (TableauRow((2, 1), 4, S),), "basic variable s"),
        ((X, S), (-1, 0), (TableauRow((2, 1), 4, S), TableauRow((3, 1), 6, S)), "basic variable s"),
    ],
    ids=("unordered-variables", "free-variable", "missing-cost", "short-row", "non-unitary-basic-column", "basic-variable-with-a-cost", "repeated-basic-variable"),
)
def test_tableau_rejects_inconsistent_parts(variables, costs, rows, expected_error):
    with pytest.raises(ValueError, match=expected_error):
        Tableau(variables, costs, rows)


def test_lookups_reject_variables_that_do_not_belong():
    tableau = make_tableau((0,), ((2,), 1), ((-3,), 2))
    x, s1, _ = tableau.variables

    assert tableau.get_var_index(s1) == 1
    assert tuple(tableau.get_constraints_coefficient(x)) == (2, -3)
    with pytest.raises(ValueError, match="unknown"):
        tableau.get_var_index(var("unknown"))
    with pytest.raises(ValueError, match="not part of this tableau variables"):
        tableau.get_constraints_coefficient(var("unknown"))
    with pytest.raises(ValueError, match="not a basic var"):
        tableau.get_value_for_basic_var(x)


@pytest.mark.parametrize(
    ("costs", "constraints", "optimal", "unbounded"),
    [
        ((0, 2), (((0, 1), 0), ((1, 0), 3)), True, False),
        ((-1,), (((0,), 0), ((2,), 1)), False, False),
        ((-1,), (((0,), 0), ((0,), 1)), False, True),
        ((0,), (), True, False),
    ],
    ids=("zero-boundaries", "eligible-pivot", "zero-pivot-column", "no-constraints"),
)
def test_feasible_basis_outcomes(costs, constraints, optimal, unbounded):
    tableau = make_tableau(costs, *constraints)

    assert tableau.is_feasible_basis()
    assert tableau.is_optimal_basis() is optimal
    assert tableau.is_unbounded_problem() is unbounded


def test_infeasible_basis_is_not_optimal_and_rejects_primal_simplex_selection():
    tableau = make_tableau((-1,), ((2,), -4), ((1,), 3))
    x = tableau.variables[0]

    assert not tableau.is_feasible_basis()
    assert not tableau.is_optimal_basis()
    for select in (
        tableau.entering_candidates,
        lambda: tableau.entering_variable(bland_rule),
        lambda: tableau.leaving_variable(x, minimum_ratio_rule),
        tableau.unbounded_directions,
    ):
        with pytest.raises(ValueError, match="require a feasible basis"):
            select()


def test_entering_candidates_are_the_negative_reduced_costs_and_the_rule_chooses_among_them():
    tableau = make_tableau((-1, 0, -2), ((1, 1, 1), 1))
    x1, _, x3, _ = tableau.variables

    assert tableau.entering_candidates() == (EnteringCandidate(x1, -1), EnteringCandidate(x3, -2))
    assert tableau.entering_variable(bland_rule) == x1
    assert tableau.entering_variable(dantzig_rule) == x3


def test_leaving_candidates_ignore_non_positive_pivots_and_the_rule_chooses_among_them():
    tableau = make_tableau((-1,), ((2,), 8), ((1,), 3), ((0,), 0), ((-2,), 1))
    x, s1, s2, *_ = tableau.variables
    first, second = LeavingCandidate(s1, 2, 8), LeavingCandidate(s2, 1, 3)

    assert tableau.leaving_candidates(x) == (first, second)
    assert tableau.leaving_variable(x, minimum_ratio_rule) == second
    assert tableau.leaving_variable(x, lambda candidates: candidates[0]) == first


def test_leaving_variable_accepts_a_degenerate_pivot_and_breaks_ratio_ties_by_variable_order():
    tableau = make_tableau((-1,), ((2,), 0), ((1,), 0))
    x, s1, _ = tableau.variables

    assert tableau.leaving_variable(x, minimum_ratio_rule) == LeavingCandidate(s1, 2, 0)


def test_unbounded_directions_are_the_entering_variables_that_can_grow_forever():
    tableau = make_tableau((-1, -2, 0), ((1, 0, 1), 1), ((0, -1, 0), 2))
    x2 = tableau.variables[1]

    # x1 can enter too, but it still has an eligible pivot in the first row
    assert tableau.unbounded_directions() == (x2,)
    with pytest.raises(ValueError, match="unbounded"):
        tableau.leaving_variable(x2, minimum_ratio_rule)


def test_pivot_returns_the_transformed_tableau_without_mutating_the_original():
    tableau = make_tableau((-3, -2), ((1, 1), 4), ((2, 1), 5))
    x1, x2, s1, s2 = tableau.variables
    before = str(tableau)

    result = tableau.pivot(x1, s2)

    half = Fraction(1, 2)
    assert result.basic_variables == (x1, s1)
    assert result.non_basic_variables == (x2, s2)
    assert result.objective_tableau_value == 15 * half
    assert result.objective_value == -15 * half
    assert tuple(cost for _, cost in result.reduced_costs) == (0, -half, 0, 3 * half)
    assert result.rows == (TableauRow((0, half, 1, -half), 3 * half, s1), TableauRow((1, half, 0, half), 5 * half, x1))
    assert str(tableau) == before
    assert not tableau.pivot(x1, s1).is_feasible_basis()


@pytest.mark.parametrize(
    ("entering", "leaving", "expected_error"),
    [(2, 3, "must be a non-basic variable"), (0, 1, "not a basic variable"), (0, 2, "zero coefficient")],
)
def test_pivot_rejects_algebraically_invalid_pivots(entering, leaving, expected_error):
    tableau = make_tableau((-1, 0), ((0, 1), 1), ((1, 0), -1))

    with pytest.raises(ValueError, match=expected_error):
        tableau.pivot(tableau.variables[entering], tableau.variables[leaving])


def test_pivot_accepts_a_negative_pivot_on_an_infeasible_row():
    tableau = make_tableau((2,), ((-1,), -4))
    x, s = tableau.variables

    assert tableau.pivot(x, s).rows == (TableauRow((1, -1), 4, x),)


def test_tableau_row_string_contains_rhs_and_coefficients():
    row = TableauRow((Fraction(-1, 2), Fraction(0), Fraction(3)), Fraction(5, 4), var("s", VarKind.SLACK))

    assert str(row) == "5/4 | -1/2  0  3"


def test_lp_problem_to_tableau_integration_preserves_variable_and_constraint_alignment():
    x1, x2 = var("x1"), var("x2")
    problem = LPProblem(
        Objective(Expression((Term(x1, Fraction(10, 3)), Term(x2, Fraction(3)))), OptimizationSense.MAXIMIZE),
        (
            Constraint(Expression((Term(x1, Fraction(1)), Term(x2, Fraction(1)))), Fraction(400), ConstraintSense.LE),
            Constraint(Expression((Term(x1, Fraction(2)), Term(x2, Fraction(1)))), Fraction(5), ConstraintSense.LE),
        ),
    )

    canonical_problem = problem.from_inequality_form_to_canonical_form()
    tableau = Tableau.from_canonical_form(canonical_problem, Fraction(7, 2))

    assert tuple(variable.symbol for variable in tableau.variables) == ("x1", "x2", "sl0", "sl1")
    assert tableau._reduced_cost_coefficients == (Fraction(-10, 3), Fraction(-3), Fraction(0), Fraction(0))
    assert tableau._rows == (
        TableauRow((Fraction(1), Fraction(1), Fraction(1), Fraction(0)), Fraction(400), var("sl0", VarKind.SLACK)),
        TableauRow((Fraction(2), Fraction(1), Fraction(0), Fraction(1)), Fraction(5), var("sl1", VarKind.SLACK)),
    )
    assert tuple(tableau.entering_candidate_variables()) == (x1, x2)
    assert str(tableau) == (
        "    |    x1  x2  sl0  sl1\n"
        "7/2 | -10/3  -3    0    0\n"
        "400 |     1   1    1    0\n"
        "  5 |     2   1    0    1\n"
        "Basis: sl0 = 400, sl1 = 5\n"
        "Objective value: -7/2"
    )
    assert str(Tableau.from_canonical_form(canonical_problem)) == (
        "    |    x1  x2  sl0  sl1\n"
        "  0 | -10/3  -3    0    0\n"
        "400 |     1   1    1    0\n"
        "  5 |     2   1    0    1\n"
        "Basis: sl0 = 400, sl1 = 5\n"
        "Objective value: 0"
    )
