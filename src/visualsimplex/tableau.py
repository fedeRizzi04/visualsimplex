from __future__ import annotations
from collections.abc import Iterable, Iterator, Sequence, Set
from dataclasses import dataclass
from visualsimplex.value_objects import Constraint, ConstraintSense, Expression, Objective, OptimizationSense, Term, VarDomain, Variable
from visualsimplex.lp_problem import CanonicalFormLPProblem, LPProblem
from fractions import Fraction
from visualsimplex.rules import EnteringCandidate, EnteringVariableRule, LeavingCandidate, LeavingVariableRule

@dataclass(frozen=True)
class TableauRow:
    '''One constraint row of a tableau: its coefficients in the tableau variable order, its right-hand side and the
    basic variable that row resolves.
    '''

    coefficients : Sequence[Fraction]
    rhs : Fraction
    basic_var : Variable

    def __post_init__(self):
        object.__setattr__(self, 'coefficients', tuple(self.coefficients))

    def __str__(self) -> str:
        return self.format(len(str(self.rhs)), tuple(len(str(coefficient)) for coefficient in self.coefficients))

    def format(self, rhs_width : int, coefficient_widths : tuple[int, ...]) -> str:
        coefficients = "  ".join(f"{coefficient!s:>{width}}" for coefficient, width in zip(self.coefficients, coefficient_widths))
        return f"{self.rhs!s:>{rhs_width}} | {coefficients}"


def _get_basic_var(expr : Expression, basic_vars : Set[Variable]) -> Variable: 
    '''given an Expression instance (related to a constraint) and a set of basic vars in a canonical form of a problem 
       (that comprises the constraint having the expression as a parameter, 
        this function returns the basic var (if exists) in the expression'''
    
    basic_vars_in_expr = {t.var for t in expr if t.var in basic_vars and t.coeff == Fraction(1)}
    if len(basic_vars_in_expr) == 0:
        raise ValueError(f'The expression {expr}, given this set of basic vars: {basic_vars}, does not have a basic var with unitary coefficient')
    if len(basic_vars_in_expr) > 1:
        raise ValueError(f'an expression must have only one basic variable with unitary coefficient. \
                           The expression {expr}, given this set of basic vars: {basic_vars}, does not satisfy the previous constraint')
    return next(iter(basic_vars_in_expr))


def _update_row_coeffs_after_pivot(row_coeffs : Iterable[Fraction], normalized_pivot_row_coeffs : Iterable[Fraction], non_pivot_row_pivot_column_coeff : Fraction) -> Iterator[Fraction]:
    '''Updates the coefficients of a non-pivot tableau row during a simplex pivot step.

    Given a row R, a normalized pivot row P and the coefficient a of R in the pivot column,
    this function returns the coefficients of R' = R - aP. Because P has coefficient 1 in
    the pivot column, the same coefficient in R' is a - a * 1 = 0.

    Args:
        row_coeffs: coefficients of the non-pivot row R that must be transformed.
        normalized_pivot_row_coeffs: coefficients of the normalized pivot row P.
        non_pivot_row_pivot_column_coeff: coefficient a of R in the pivot column.

    Example:
        If R = (2, 3, 1), P = (1, 1/2, 0) and a = 2, then
        R' = R - aP = (2, 3, 1) - 2(1, 1/2, 0) = (0, 2, 1).
    '''
    return (row_coefficient - non_pivot_row_pivot_column_coeff * pivot_row_coefficient
            for row_coefficient, pivot_row_coefficient in zip(row_coeffs, normalized_pivot_row_coeffs))


class Tableau:


    # Tuples for reduced costs and for constraint expressions must follow the variable ordering (self._variables is ordered in natural ordering variables). 
    # Also the property variable must return a Sequence that produces variables accordingly to this ordering.
    # For example, if the variable ordering is (x1, x2, x3, sl1, sl2), then the reduced cost
    # tuple (2, 0, 1, 0, -1) represent a reduced cost of 2 for x1, of 0 for x2, etc...
    # The same must be true even for constraint tuples

    def __init__(self, variables : Iterable[Variable], reduced_costs : Iterable[Fraction], rows : Iterable[TableauRow], objective_tableau_coeff : Fraction = Fraction(0)):
        self._variables : tuple[Variable, ...] = tuple(variables)
        self._reduced_cost_coefficients : tuple[Fraction, ...] = tuple(reduced_costs)
        self._rows : tuple[TableauRow, ...] = tuple(rows)
        self._basic_vars : frozenset[Variable] = frozenset(row.basic_var for row in self._rows)
        self._objective_tableau_coeff : Fraction = objective_tableau_coeff
        self._validate()

    def _validate(self):
        # Bland's rule prevents cycling only if entering and leaving variables are compared in the same, natural, order
        if self._variables != tuple(sorted(set(self._variables))):
            raise ValueError('the variables of a tableau must be distinct and in natural order')
        if any(var.domain is not VarDomain.NON_NEGATIVE for var in self._variables):
            raise ValueError('the variables of a tableau must be non-negative')
        if any(len(coefficients) != len(self._variables) for coefficients in (self._reduced_cost_coefficients, *(row.coefficients for row in self._rows))):
            raise ValueError('a tableau must have one coefficient per variable in the reduced costs and in every row')
        for i, row in enumerate(self._rows):
            column = tuple(self.get_constraints_coefficient(row.basic_var))
            if column != tuple(int(i == j) for j in range(len(self._rows))) or self._reduced_cost_coefficients[self.get_var_index(row.basic_var)] != 0:
                raise ValueError(f'the column of the basic variable {row.basic_var} must be 1 in its own row and 0 elsewhere')

    @classmethod
    def from_canonical_form(cls, canonical_problem : CanonicalFormLPProblem, objective_tableau_coeff : Fraction = Fraction(0)) -> Tableau:
        '''Build the tableau that represents a canonical-form problem, with its variables in natural order.'''
        variables = tuple(sorted(canonical_problem.basic_vars | canonical_problem.non_basic_vars))
        objective_expr = canonical_problem.problem.objective.expr
        reduced_costs = tuple(objective_expr.coefficient_of(var) for var in variables)
        rows = tuple(TableauRow(tuple(constraint.expr.coefficient_of(var) for var in variables),
                                constraint.rhs,
                                _get_basic_var(constraint.expr, canonical_problem.basic_vars))
                     for constraint in canonical_problem.problem)
        return cls(variables, reduced_costs, rows, objective_tableau_coeff)


    @property
    def variables(self) -> Sequence[Variable]:
        '''returns the variables of the LP problem represented by this tableau. The order of the variables
        returned by this method defines the order of the reduced costs and constraint coefficients of this tableau
        '''
        return self._variables
    
    @property
    def basic_variables(self) -> Sequence[Variable]:
        return tuple(sorted(self._basic_vars))

    @property
    def non_basic_variables(self) -> Sequence[Variable]:
        return tuple(sorted(frozenset(self._variables) - self._basic_vars))

    @property
    def objective_value(self) -> Fraction:
        '''The resolved value of the canonical-form (minimization) objective at the current basis: -objective_tableau_value.

        This is a convenience reading, not the value literally stored in the tableau's top-left cell — see objective_tableau_value.
        '''
        return -self._objective_tableau_coeff

    @property
    def objective_tableau_value(self) -> Fraction:
        '''The value literally held by the top-left cell of the tableau (the "-w" convention).

        The objective row is updated by the exact same row-reduction as every other row, with the reduced costs
        playing the part of that row's coefficients: that is what pivot() applies to _objective_tableau_coeff. Reading
        that invariant back at any basis gives objective_tableau_value == -objective_value, always: this cell never holds the
        canonical minimum w itself, only its negation. If the original problem was a maximization (so w = -z by
        construction), this negation cancels the one from the sense conversion and objective_tableau_value == z instead.
        '''
        return self._objective_tableau_coeff

    @property
    def reduced_costs(self) -> Iterator[tuple[Variable, Fraction]]:
        return zip(self._variables, self._reduced_cost_coefficients)

    @property
    def rows(self) -> Sequence[TableauRow]:
        return self._rows


    def is_basic_variable(self, var : Variable) -> bool:
        return var in self._basic_vars


    def get_value_for_basic_var(self, var : Variable) -> Fraction:
        if not self.is_basic_variable(var):
            raise ValueError(f'{var} is not a basic var in the following tableau: \n{self}')
        return next(r.rhs for r in self._rows if r.basic_var == var)

    def is_feasible_basis(self) -> bool:
        return all(r.rhs >= 0 for r in self._rows)

    def is_optimal_basis(self) -> bool:
        return self.is_feasible_basis() and all(c >= Fraction(0) for c in self._reduced_cost_coefficients)

    def _require_feasible_basis(self):
        if not self.is_feasible_basis():
            raise ValueError('primal-simplex rules require a feasible basis')

    def entering_candidates(self) -> Sequence[EnteringCandidate]:
        '''Return the variables that could enter the basis on the next pivot step, paired with their reduced cost.

        A variable is eligible to enter when its reduced cost is negative: increasing it from 0 would improve the
        objective. These are exactly the candidates an entering rule (e.g. Bland's or Dantzig's) chooses among; the
        tableau is optimal when this is empty. Requires a feasible basis.
        '''
        self._require_feasible_basis()
        return tuple(EnteringCandidate(var, reduced_cost) for var, reduced_cost in self.reduced_costs if reduced_cost < 0)

    def entering_candidate_variables(self) -> Iterator[Variable]:
        '''Return just the variables from entering_candidates(), dropping their reduced cost.'''
        return (candidate.var for candidate in self.entering_candidates())

    def entering_variable(self, rule : EnteringVariableRule) -> Variable:
        '''Choose an entering variable for a primal-simplex step on a feasible tableau.'''
        candidates = self.entering_candidates()
        entering = rule(candidates)
        if entering not in (candidate.var for candidate in candidates):
            raise ValueError('the entering-variable rule returned a variable that is not eligible')
        return entering

    def leaving_candidates(self, entering : Variable) -> Sequence[LeavingCandidate]:
        '''Return the candidates a leaving rule chooses among for a fixed entering variable on a feasible tableau.'''
        self._require_feasible_basis()
        entering_index = self.get_var_index(entering)
        return tuple(LeavingCandidate(row.basic_var, row.coefficients[entering_index], row.rhs)
                     for row in self._rows if row.rhs >= 0 and row.coefficients[entering_index] > 0)

    def leaving_variable(self, entering : Variable, rule : LeavingVariableRule) -> LeavingCandidate:
        '''Choose a leaving variable that preserves feasibility during a primal-simplex step.'''
        self._require_feasible_basis()
        if entering not in self.entering_candidate_variables():
            raise ValueError(f'{entering} is not a candidate entering variable in the following tableau:\n{self}')
        candidates = self.leaving_candidates(entering)
        if not candidates:
            raise ValueError(f'{entering} has a negative reduced cost but no eligible pivot, the problem is unbounded!')

        selected = rule(candidates)
        if selected not in candidates:
            raise ValueError('the leaving-variable rule returned a candidate that is not eligible')
        return selected

    def unbounded_directions(self) -> Sequence[Variable]:
        '''Return the variables that can be improved without bound for the objective in this feasible tableau.

        A variable qualifies when it is an entering candidate (negative reduced cost, so increasing it from 0
        improves the objective) whose column has no positive coefficient in any row: no ratio test ever produces
        a leaving variable for it, so nothing stops it from growing to infinity while every row stays feasible.
        The tableau, and therefore the LP it represents, is unbounded exactly when this is non-empty.
        '''
        self._require_feasible_basis()
        var_constraint_coeffs : Iterator[tuple[Variable, Iterator[Fraction]]] = ((var, self.get_constraints_coefficient(var)) for var in self.entering_candidate_variables())
        return tuple(var for var, coeffs in var_constraint_coeffs if all(c <= Fraction(0) for c in coeffs))

    def is_unbounded_problem(self) -> bool:
        '''returns whether the problem represented by this tableau is unbounded, i.e. whether unbounded_directions()
        is non-empty. An unbounded problem is feasible: this only asks about tableaus with a feasible basis.'''
        return bool(self.unbounded_directions())

    def get_constraints_coefficient(self, var : Variable) -> Iterator[Fraction]:
        '''given a variable returns the coefficients of that variable for every constraint in the tableau'''
        if var not in self._variables:
            raise ValueError(f'{var} is not part of this tableau variables, that are: {self._variables}')
        index = self.get_var_index(var)
        return (row.coefficients[index] for row in self._rows)
            
    def get_var_index(self, var : Variable):
        '''
        Given a variable of the problem that represent this tableau, this method returns its index 
        in the order. For example, if the problem have variables (x1, x2, x3, sl1) in such ordering, then the index of
        sl1 is 3 
        '''
        try:
            index = self._variables.index(var)
        except ValueError as e: 
            raise ValueError(f'{var} is not part of {self}') from e
        return index


    def pivot(self, entering : Variable, leaving : Variable) -> Tableau:
        '''Perform the algebraic pivot selected by entering and leaving and return a new tableau.

        This method deliberately knows nothing about simplex pivot-selection rules or basis feasibility. It only
        requires entering to be non-basic, leaving to be basic and their pivot coefficient to be non-zero. Callers
        such as the primal-simplex algorithm or an initialization strategy are responsible for choosing a pivot
        that satisfies their own mathematical invariants.
        '''
        if entering not in self._variables:
            raise ValueError(f'{entering} is not part of this tableau variables')
        if entering in self._basic_vars:
            raise ValueError(f'{entering} must be a non-basic variable in the following tableau:\n{self}')
        if leaving not in self._basic_vars:
            raise ValueError(f'{leaving} is not a basic variable in the following tableau:\n{self}')

        entering_index = self.get_var_index(entering)
        pivot_row = next(row for row in self._rows if row.basic_var == leaving)
        pivot = pivot_row.coefficients[entering_index]
        if pivot == 0:
            raise ValueError('cannot pivot on a zero coefficient')

        normalized_coefficients = tuple(coefficient / pivot for coefficient in pivot_row.coefficients)
        normalized_rhs = pivot_row.rhs / pivot
        new_pivot_row = TableauRow(normalized_coefficients, normalized_rhs, entering)
        new_rows : list[TableauRow] = []
        for row in self._rows:
            if row.basic_var == leaving:
                new_rows.append(new_pivot_row)
            else:
                factor = row.coefficients[entering_index]
                new_coefficients = tuple(_update_row_coeffs_after_pivot(row.coefficients, normalized_coefficients, factor))
                new_rows.append(TableauRow(new_coefficients, row.rhs - factor * normalized_rhs, row.basic_var))

        objective_factor = self._reduced_cost_coefficients[entering_index]
        new_objective_coefficients = tuple(_update_row_coeffs_after_pivot(self._reduced_cost_coefficients, normalized_coefficients, objective_factor))
        new_objective_tableau_coeff = self._objective_tableau_coeff - objective_factor * normalized_rhs
        return Tableau(self._variables, new_objective_coefficients, new_rows, new_objective_tableau_coeff)

    def to_canonical_form_problem(self) -> CanonicalFormLPProblem:
        '''Write this tableau back as the canonical-form LP problem it represents.

        The objective value reached so far (objective_tableau_value) is not part of the result, because an
        Objective has no constant term.
        '''
        objective_terms = (Term(var, cost) for var, cost in self.reduced_costs if var not in self._basic_vars)
        objective = Objective(Expression(objective_terms), OptimizationSense.MINIMIZE)
        constraints = tuple(Constraint(Expression(Term(var, coefficient) for var, coefficient in zip(self._variables, row.coefficients)), row.rhs, ConstraintSense.EQ)
                            for row in self._rows)
        return CanonicalFormLPProblem(LPProblem(objective, constraints), self._basic_vars, frozenset(self._variables) - self._basic_vars)

    def __str__(self) -> str:
        objective_coefficient = self.objective_tableau_value
        rhs_width = max(len(str(value)) for value in (objective_coefficient, *(row.rhs for row in self._rows)))
        widths = tuple(max(len(str(var)), *(len(str(row.coefficients[i])) for row in self._rows), len(str(self._reduced_cost_coefficients[i]))) for i, var in enumerate(self._variables))
        header = f"{'':>{rhs_width}} | " + "  ".join(f"{var!s:>{width}}" for var, width in zip(self._variables, widths))
        objective = f"{objective_coefficient!s:>{rhs_width}} | " + "  ".join(f"{coefficient!s:>{width}}" for coefficient, width in zip(self._reduced_cost_coefficients, widths))
        basis = ", ".join(f"{var} = {self.get_value_for_basic_var(var)}" for var in self.basic_variables)
        return "\n".join((
            header,
            objective,
            *(row.format(rhs_width, widths) for row in self._rows),
            f"Basis: {basis}",
            f"Objective value: {self.objective_value}",
        ))
