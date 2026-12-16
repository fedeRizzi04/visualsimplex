from fractions import Fraction

import pytest

from visualsimplex import VarKind, Variable
from visualsimplex.rules import EnteringCandidate, LeavingCandidate, ViolatedConstraintCandidate, bland_rule, choose, dantzig_rule, first_violated_constraint_rule, minimum_ratio_rule


def leaving_candidate(symbol, *, pivot, rhs):
    variable = Variable(VarKind.SLACK, symbol)
    return LeavingCandidate(variable, Fraction(pivot), Fraction(rhs))


def test_entering_rules_choose_among_the_negative_reduced_costs():
    x1, x2, x3 = (EnteringCandidate(Variable(VarKind.ORIGINAL, symbol), Fraction(cost)) for symbol, cost in (("x1", 1), ("x2", -1), ("x3", -2)))

    assert bland_rule((x1, x2, x3)) == x2
    assert dantzig_rule((x1, x2, x3)) == x3


def test_choose_rejects_a_candidate_that_was_not_provided():
    first = leaving_candidate("s1", pivot=1, rhs=1)
    second = leaving_candidate("s2", pivot=1, rhs=2)

    assert choose(minimum_ratio_rule, (first, second)) == first
    with pytest.raises(ValueError, match="not eligible"):
        choose(lambda candidates: second, (first,))


def test_minimum_ratio_rule_selects_the_smallest_rhs_over_pivot_ratio():
    first = leaving_candidate("s1", pivot=2, rhs=8)
    second = leaving_candidate("s2", pivot=1, rhs=3)

    assert minimum_ratio_rule((first, second)) == second


def test_minimum_ratio_rule_breaks_ties_by_the_smallest_variable_regardless_of_candidate_order():
    larger = leaving_candidate("s2", pivot=2, rhs=4)
    smaller = leaving_candidate("s1", pivot=1, rhs=2)

    assert minimum_ratio_rule((larger, smaller)) == smaller


def test_minimum_ratio_rule_rejects_an_empty_candidate_sequence():
    with pytest.raises(ValueError, match="no eligible leaving candidates"):
        minimum_ratio_rule(())


def test_first_violated_constraint_rule_preserves_tableau_row_order():
    first = ViolatedConstraintCandidate(Variable(VarKind.SLACK, "s1"), Fraction(-1))
    second = ViolatedConstraintCandidate(Variable(VarKind.SLACK, "s2"), Fraction(-3))

    assert first_violated_constraint_rule((first, second)) == first


def test_first_violated_constraint_rule_rejects_candidates_with_non_negative_rhs():
    candidate = ViolatedConstraintCandidate(Variable(VarKind.SLACK, "s"), Fraction(0))

    with pytest.raises(ValueError, match="no violated constraint candidates"):
        first_violated_constraint_rule((candidate,))
