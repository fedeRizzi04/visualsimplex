from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from fractions import Fraction
from visualsimplex.rules import EnteringCandidate, LeavingCandidate
from visualsimplex.tableau import Tableau
from visualsimplex.value_objects import Variable


class PivotStep(ABC):
    '''Common description of a pivot and of the tableau transformation it produces.

    Each selection is recorded together with the candidates it was chosen among, so that a client can present which
    pivots were eligible and not only which one was performed. Both candidate sequences are empty when the pivot was
    performed directly rather than chosen by the selection rules.

    The candidate arguments are read once when the step is built, so whatever a caller does afterwards with what it
    passed cannot reach the step. Both properties return a read-only sequence that can be iterated more than once.
    '''

    def __init__(self, before : Tableau, entering_candidates : Iterable[EnteringCandidate], entering : Variable, leaving_candidates : Iterable[LeavingCandidate], leaving : Variable, pivot : Fraction, after : Tableau):
        self._before = before
        self._entering_candidates : tuple[EnteringCandidate, ...] = tuple(entering_candidates)
        self._entering = entering
        self._leaving_candidates : tuple[LeavingCandidate, ...] = tuple(leaving_candidates)
        self._leaving = leaving
        self._pivot = pivot
        self._after = after

    @property
    def before(self) -> Tableau:
        return self._before

    @property
    def entering_candidates(self) -> Sequence[EnteringCandidate]:
        return self._entering_candidates

    @property
    def entering(self) -> Variable:
        return self._entering

    @property
    def leaving_candidates(self) -> Sequence[LeavingCandidate]:
        return self._leaving_candidates

    @property
    def leaving(self) -> Variable:
        return self._leaving

    @property
    def pivot(self) -> Fraction:
        return self._pivot

    @property
    def after(self) -> Tableau:
        return self._after

    @property
    @abstractmethod
    def description(self) -> str:
        '''Returns a description of the pivot step'''

    def __str__(self) -> str:
        return f'{self.description}: {self.entering} enters the basis, {self.leaving} leaves the basis. The pivot value is: {self.pivot}'
