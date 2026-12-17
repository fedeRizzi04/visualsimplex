from collections.abc import Sequence
from fractions import Fraction
from typing import Any
from visualsimplex import Constraint, EnteringCandidate, InitializationPivotStep, LeavingCandidate, OptimizationSense, PivotStep, SimplexReport, Tableau, TableauRow, Variable, VarKind

Json = dict[str, Any]

INITIALIZATION_PHASE = 'initialization'
OPTIMIZATION_PHASE = 'optimization'


def encode_fraction(value : Fraction) -> Json:
    '''Encode an exact rational.

    Numerator and denominator are kept apart so a client can typeset a real fraction, while the ready-made text spares
    every client from reimplementing the "1" denominator case.
    '''
    return {'numerator': value.numerator, 'denominator': value.denominator, 'text': str(value)}


def encode_variable(variable : Variable) -> Json:
    return {'symbol': variable.symbol, 'kind': variable.kind.name.lower()}


def encode_entering_candidate(candidate : EnteringCandidate) -> Json:
    return {'var': encode_variable(candidate.var), 'coeff': encode_fraction(candidate.coeff)}


def encode_leaving_candidate(candidate : LeavingCandidate) -> Json:
    return {
        'var': encode_variable(candidate.var),
        'pivot': encode_fraction(candidate.pivot),
        'rhs': encode_fraction(candidate.rhs),
        'ratio': encode_fraction(candidate.ratio),
    }


def encode_row(row : TableauRow) -> Json:
    return {
        'basic_var': encode_variable(row.basic_var),
        'coefficients': [encode_fraction(coefficient) for coefficient in row.coefficients],
        'rhs': encode_fraction(row.rhs),
    }


def encode_tableau(tableau : Tableau, opt_sense : OptimizationSense) -> Json:
    '''Encode a tableau. Coefficient lists follow the order of `variables`, exactly as they do in the tableau itself.

    Three objective values are reported because they answer three different questions. `objective_tableau_value` is
    the quantity literally held in the tableau's top-left cell, updated by the same row-reduction as every other row
    — by that "-w" convention it is never the canonical minimum itself, only its negation, and it is what a tableau
    rendering should display next to the reduced costs it is consistent with. `objective_value` is the resolved
    canonical-form (minimization) value, i.e. -objective_tableau_value. `original_objective_value` is the same
    solution measured in the problem the user wrote: for a maximization it differs from objective_value by a sign
    (and, incidentally, equals objective_tableau_value), and showing the canonical one would tell a student their
    maximum is negative.
    '''
    basic_variables = frozenset(tableau.basic_variables)
    return {
        'variables': [{**encode_variable(variable), 'is_basic': variable in basic_variables} for variable in tableau.variables],
        'reduced_costs': [encode_fraction(reduced_cost) for _, reduced_cost in tableau.reduced_costs],
        'rows': [encode_row(row) for row in tableau.rows],
        'basis': [{'var': encode_variable(variable), 'value': encode_fraction(tableau.get_value_for_basic_var(variable))}
                  for variable in tableau.basic_variables],
        'objective_tableau_value': encode_fraction(tableau.objective_tableau_value),
        'objective_value': encode_fraction(tableau.objective_value),
        'original_objective_value': encode_fraction(_in_original_sense(tableau.objective_value, opt_sense)),
        'is_feasible': tableau.is_feasible_basis(),
        'is_optimal': tableau.is_optimal_basis(),
        'text': str(tableau),
    }


def _in_original_sense(objective_value : Fraction, opt_sense : OptimizationSense) -> Fraction:
    '''Undo the negation that turned a maximization into the minimization the canonical form requires.'''
    return -objective_value if opt_sense is OptimizationSense.MAXIMIZE else objective_value


def encode_step(step : PivotStep, phase : str, opt_sense : OptimizationSense) -> Json:
    '''Encode a pivot step together with the candidates each choice was made among.

    Only the resulting tableau is carried: the tableau a step starts from is the previous step's `after`, or the
    report's `initial_tableau` for the first one, so embedding it again would double the payload for nothing.
    '''
    return {
        'phase': phase,
        'description': step.description,
        'entering_candidates': [encode_entering_candidate(candidate) for candidate in step.entering_candidates],
        'entering': encode_variable(step.entering),
        'leaving_candidates': [encode_leaving_candidate(candidate) for candidate in step.leaving_candidates],
        'leaving': encode_variable(step.leaving),
        'pivot': encode_fraction(step.pivot),
        'violated_row_basic_var': encode_variable(step.violated_row_basic_var) if isinstance(step, InitializationPivotStep) else None,
        'after': encode_tableau(step.after, opt_sense),
        'text': str(step),
    }


def encode_problem_constraint(constraint : Constraint, canonical_constraint : Constraint, variables : Sequence[Variable]) -> Json:
    '''Encode a constraint as the user wrote it, together with the slack the canonical form gave it.

    The slack is taken by kind from the canonical constraint at the same position rather than guessed from its name:
    it is zero exactly on the constraint's line, which is what lets a client tell which lines a basic solution lies on.
    A ">=" constraint is flipped to "<=" before getting its slack, so every constraint has one of kind SLACK.
    '''
    slack = next(term.var for term in canonical_constraint.expr if term.var.kind is VarKind.SLACK)
    return {
        'coefficients': [encode_fraction(constraint.expr.coefficient_of(variable)) for variable in variables],
        'sense': constraint.sense.value,
        'rhs': encode_fraction(constraint.rhs),
        'slack': encode_variable(slack),
    }


def encode_report(report : SimplexReport) -> Json:
    '''Encode a complete run: the problem, the starting tableau, every pivot in execution order and the final outcome.

    The original problem is also given in structured form, its coefficient lists aligned with `original_variables`.
    These follow the natural order the tableau uses for its columns, not the order in which they were declared: the
    library keeps no public record of the latter, and agreeing with the tableau is what a client needs anyway.
    A variable missing from an expression gets a 0, so every list has one entry per variable.
    '''
    opt_sense = report.original_problem.opt_sense()
    original_variables = sorted(set(report.original_problem.get_variables()))
    return {
        'problem': str(report.original_problem),
        'original_variables': [encode_variable(variable) for variable in original_variables],
        'objective': [encode_fraction(report.original_problem.objective.expr.coefficient_of(variable)) for variable in original_variables],
        'constraints': [encode_problem_constraint(constraint, canonical_constraint, original_variables)
                        for constraint, canonical_constraint in zip(report.original_problem, report.canonical_problem.problem)],
        'canonical_problem': str(report.canonical_problem.problem),
        'sense': opt_sense.value,
        'initial_tableau': encode_tableau(report.initial_tableau, opt_sense),
        'steps': [
            *(encode_step(step, INITIALIZATION_PHASE, opt_sense) for step in report.initialization_steps),
            *(encode_step(step, OPTIMIZATION_PHASE, opt_sense) for step in report.optimization_steps),
        ],
        'final_tableau': encode_tableau(report.final_tableau, opt_sense),
        'status': report.status.value,
        'termination_reason': report.termination_reason,
        'unbounded_direction': encode_variable(report.unbounded_direction) if report.unbounded_direction else None,
    }
