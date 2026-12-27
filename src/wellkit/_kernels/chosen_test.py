"""Which test of a well answers a question, and which tests were passed over on the way.

Every calculation that starts from "the last test" asks here, so they all agree on what a blank,
a rejected test and two records of one date mean. What is done with the test is up to the caller.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable
from dataclasses import fields
from datetime import date
from itertools import groupby

from .._validation import _rejection
from .pumped_test import (PumpedWellTest, Rates, basis_missing, basis_reason, blank_reason,
                          computable, read_rates)

_RATES = frozenset(item.name for item in fields(Rates)) - {"filled"}
# A value that is divided by another must lie here: far outside any well, and every ratio is finite.
SMALLEST, LARGEST = 1e-9, 1e9


def usable_speed(test: PumpedWellTest) -> float | None:
    """The speed of a test, or None when a rate cannot be divided by it."""
    speed = test.speed_rpm
    return float(speed) if speed is not None and SMALLEST <= speed <= LARGEST else None


class ChosenTest:
    """The test of one date that answers the question.

    Its ``date`` can always be read. ``test``, ``values`` (of the fields needed, in that order)
    and ``computed`` (those of them that were not reported) refuse with ``conflicting_tests`` when
    records of that date disagree, so no caller can pick one of them by accident.
    """

    __slots__ = ("date", "differs", "_found", "_field")

    def __init__(self, found, differs: bool, field: str):
        self.date, self.differs, self._found, self._field = found[0].date, differs, found, field

    def _agreed(self):
        if self.differs:
            raise _rejection(
                "conflicting_tests", self._field,
                f"two different records of this well are dated {self.date}; keep one, or mark the "
                "one you reject valid=False")
        return self._found

    @property
    def test(self) -> PumpedWellTest:
        return self._agreed()[0]

    @property
    def values(self) -> tuple[float, ...]:
        return self._agreed()[1]

    @property
    def computed(self) -> tuple[str, ...]:
        return self._agreed()[2]


class WellTests:
    """The tests of one well as one question reads them.

    ``needs`` names the fields without which a test does not answer; blank rates are computed only
    with ``compute_missing_rates``. ``ratios=True`` also passes over a needed value of 0 or below,
    which cannot be divided. ``uses(test)`` is whatever else the question takes from the test.
    Tests marked not valid, undated ones and those after ``as_of`` are not read.

    ``answering`` holds a ``ChosenTest`` for each date that answers, in date order. The records of
    a date that answer stand over those that do not, and conflict only when they differ in
    ``needs`` or ``uses``. The order given never matters.
    """

    def __init__(self, tests: Iterable[PumpedWellTest], needs: tuple[str, ...], *,
                 compute_missing_rates: bool, uses: Callable[[PumpedWellTest], object] | None = None,
                 ratios: bool = False, as_of: date | None = None, field: str = "tests"):
        self._field = field
        self.answering: list[ChosenTest] = []
        self.values_without_ratio = 0
        self._passed: list[tuple[date, str | None, str | None]] = []   # date, code and reason
        dated = sorted((t for t in tests if t.valid and t.date is not None
                        and (as_of is None or t.date <= as_of)), key=lambda t: t.date)
        for day, group in groupby(dated, key=lambda t: t.date):
            records = tuple(group)
            if len(records) > 1:         # an exactly repeated record is one test
                records = tuple(sorted(dict.fromkeys(records), key=repr))
            found = [self._read(test, needs, ratios, compute_missing_rates) for test in records]
            able = [item for item in found if item[1] is not None]
            if not able:
                self._passed.append((day, *self._why(records, needs, compute_missing_rates)))
                continue
            differs = len(able) > 1 and len({
                (values, uses and uses(test)) for test, values, _ in able}) > 1
            best = able[0] if len(able) == 1 else min(
                able, key=lambda item: (len(item[2]), repr(item[0])))
            self.answering.append(ChosenTest(best, differs, field))

    def _read(self, test, needs, ratios, compute_missing_rates):
        """(test, the values needed or None when one is missing, those of them computed)."""
        rates = read_rates(test, compute_missing_rates)
        values = tuple(getattr(rates if name in _RATES else test, name) for name in needs)
        if ratios:
            self.values_without_ratio += sum(v is not None and v <= 0 for v in values)
        if any(v is None or ratios and not SMALLEST <= v <= LARGEST for v in values):
            return test, None, ()
        return test, tuple(map(float, values)), tuple(n for n in needs if n in rates.filled)

    @staticmethod
    def _why(records, needs, compute_missing_rates) -> tuple[str | None, str | None]:
        """What would make a date answer: the basis of its water cut, or computing a blank rate."""
        subject, rates = f"the test of {records[0].date}", tuple(n for n in needs if n in _RATES)
        if any(basis_missing(test, *rates) for test in records):
            return "unknown_water_cut_basis", basis_reason(subject)
        blank = [] if compute_missing_rates else [n for t in records for n in computable(t, *rates)]
        if blank:
            return "rate_computable_not_reported", blank_reason(subject, blank)
        return None, None

    def latest(self, code: str, missing: str, *, until: date | None = None,
               ages: tuple[int, int] | None = None) -> ChosenTest:
        """The newest test that answers, among those ``ages[0]`` to ``ages[1]`` days before ``until``.

        Without one it refuses: with what the newest test passed over lacks, when that can be put
        right, else with ``code`` and ``missing``.
        """
        since = None
        for found in reversed(self.answering):
            age = 0 if ages is None else (until - found.date).days
            if ages is None or ages[0] <= age <= ages[1]:
                return found
            if age > ages[1]:
                since = found.date if found is self.answering[-1] else None
                break
        said, reason = self.why_passed(since)
        if said:
            code, missing = said, reason
        raise _rejection(code, self._field, missing)

    def why_passed(self, since: date | None) -> tuple[str | None, str | None]:
        """(code, reason) of the newest test after ``since`` that did not answer and could."""
        return next(((code, reason) for day, code, reason in reversed(self._passed)
                     if code and (since is None or day > since)), (None, None))

    def passed_over(self, since: date) -> int:
        """How many dates after ``since`` have tests and none that answers."""
        return len(self._passed) - bisect_right(self._passed, since, key=lambda item: item[0])

    @property
    def could_answer(self) -> list[tuple[date, str, str]]:
        """(date, code, reason) of every date that would answer once put right."""
        return [item for item in self._passed if item[1]]

    def before(self, day: date) -> "WellTests":
        """The same tests without those of ``day`` or later."""
        earlier = object.__new__(WellTests)
        earlier._field, earlier.values_without_ratio = self._field, self.values_without_ratio
        earlier.answering = self.answering[:bisect_left(self.answering, day, key=lambda t: t.date)]
        earlier._passed = self._passed[:bisect_left(self._passed, day, key=lambda item: item[0])]
        return earlier

    def __bool__(self) -> bool:
        return bool(self.answering or self._passed)
