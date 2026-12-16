from visualsimplex.value_objects import Variable
from fractions import Fraction
from dataclasses import dataclass
from typing import Callable, Iterable, Sequence


def choose[Candidate](rule : Callable[[Sequence[Candidate]], Candidate], candidates : Sequence[Candidate]) -> Candidate:
    '''Apply a rule and check that it returned one of the candidates it was given.'''
    chosen = rule(candidates)
    if chosen not in candidates:
        raise ValueError('the rule returned a candidate that is not eligible')
    return chosen

# entering variable rules (from non basic to basic)

@dataclass(frozen=True)
class EnteringCandidate:
    var : Variable
    coeff : Fraction # in the reference row: the reduced cost during optimization, the violated-row coefficient during initialization

EnteringVariableRule = Callable[[Iterable[EnteringCandidate]], EnteringCandidate]
'''Rule for choosing which candidate variable enters the basis according to its coefficient in a reference row. The reference row is the objective row during primal-simplex optimization or a violated-constraint row during initialization. The rule must return one of the provided candidates.'''

def bland_rule(candidates : Iterable[EnteringCandidate]) -> EnteringCandidate:
    '''Bland rule: the first candidate with a negative coefficient'''
    try: 
        return next(c for c in candidates if c.coeff < Fraction(0))
    except StopIteration as e:
        raise ValueError('no candidates provided with negative coefficients') from e

def dantzig_rule(candidates : Iterable[EnteringCandidate]) -> EnteringCandidate:
    '''Dantzig rule: the candidate with the most negative coefficient'''
    try: 
        return min((c for c in candidates if c.coeff < Fraction(0)), key=lambda c: c.coeff)
    except ValueError as e :
        raise ValueError('no candidates provided with negative coefficients') from e

# leaving variable rules (from basic to non basic)

@dataclass(frozen=True)
class LeavingCandidate:
    var : Variable
    pivot : Fraction
    rhs : Fraction

    @property
    def ratio(self) -> Fraction:
        return self.rhs / self.pivot


LeavingVariableRule = Callable[[Iterable[LeavingCandidate]], LeavingCandidate]
'''Rule for choosing which basic variable leaves the basis for a fixed entering variable. Each candidate identifies an eligible pivot row through its basic variable and contains the pivot coefficient and the row right-hand side. The rule must return one of the provided candidates.'''

def minimum_ratio_rule(candidates : Iterable[LeavingCandidate]) -> LeavingCandidate:
    '''Choose the candidate with the minimum rhs/pivot ratio, breaking ties by the smallest variable as Bland's rule requires.'''
    try:
        return min(candidates, key=lambda candidate: (candidate.ratio, candidate.var))
    except ValueError as e:
        raise ValueError('no eligible leaving candidates provided') from e

# violated constraint rules

@dataclass(frozen=True)
class ViolatedConstraintCandidate:
    basic_var : Variable # basic var of the violated constraint
    rhs : Fraction


ViolatedConstraintRule = Callable[[Iterable[ViolatedConstraintCandidate]], ViolatedConstraintCandidate]
'''Rule for choosing which violated constraint to repair next during initialization. Each candidate identifies a violated constraint row through its basic variable and contains its negative right-hand side. The rule must return one of the provided candidates.'''

def first_violated_constraint_rule(candidates : Iterable[ViolatedConstraintCandidate]) -> ViolatedConstraintCandidate:
    '''Choose the first violated constraint, preserving tableau row order.'''
    try:
        return next(candidate for candidate in candidates if candidate.rhs < 0)
    except StopIteration as e:
        raise ValueError('no violated constraint candidates provided') from e
