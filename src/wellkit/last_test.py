"""The rate or intake pressure of a pumped well now: its last test, with a range learned from misses.

The central value is the last test, with rates brought to the current pump speed in proportion to
it. Nothing is fitted. The range comes from how past tests of the user's own wells missed the next
one a similar number of days after their last accepted test (split conformal prediction with a signed log ratio as score).
It is a range for what a test would read, not for a true rate. Field units.
"""
from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import exp, floor, log
from typing import Literal

from ._boundary import public as _public
from ._errors import WellkitError
from ._validation import _date, _number, _rejection, shown
from .pumped_test import PumpedWellTest, _tests, _wells
from ._kernels.chosen_test import LARGEST, SMALLEST, ChosenTest, WellTests

__stability__ = "stable"

__all__ = ["PastMiss", "PastMisses", "RateNow", "AgeRange", "NextTest", "NewTest",
           "suggest_age_limits", "learn_misses", "rate_now", "next_test_due", "compare_new_test"]

Quantity = Literal["liquid_without_diluent", "liquid_with_diluent", "oil", "intake_pressure"]

# Field name, and whether the value is taken as proportional to pump speed.
_QUANTITIES = {"liquid_without_diluent": ("liquid_without_diluent_stb_day", True),
               "liquid_with_diluent": ("liquid_with_diluent_stb_day", True),
               "oil": ("oil_rate_stb_day", True),
               "intake_pressure": ("intake_pressure_psi", False)}
# Conventions of Wellkit, not of the source: fewer than these and no range is given.
_MIN_MISSES, _MIN_WELLS = 30, 10
_SPEED_CHANGE = 0.1


@dataclass(frozen=True, kw_only=True)
class PastMiss:
    """How one test differed from the one before it: ``log_miss = ln(read / expected)``.

    ``age_days`` counts from the last earlier test that was accepted (``valid``), which is the
    test before it unless that one was rejected.
    """

    well: str
    date: date
    age_days: int
    log_miss: float


@dataclass(frozen=True, kw_only=True)
class PastMisses:
    """The past misses of one quantity, and the age classes the user chose for them.

    With ``age_limits_days=(30, 90)`` the classes are 0 to 30 days and 31 to 90 days since the
    last accepted test. ``pressure_basis`` is that of the tests behind intake pressure misses.
    ``values_not_positive`` counts readings or speeds of 0 or below, which have no ratio and are
    left out. ``tests_skipped_computable`` counts tests left out only because the rate is not
    reported: ``compute_missing_rates=True``, or a ``water_cut_basis``, would give it.
    ``dates_conflicting`` counts dates of a well whose records disagree; they are not used.
    """

    quantity: Quantity
    age_limits_days: tuple[int, ...]
    misses: tuple[PastMiss, ...]
    pressure_basis: Literal["gauge", "absolute"] | None = None
    values_not_positive: int = 0
    tests_skipped_computable: int = 0
    dates_conflicting: int = 0


@dataclass(frozen=True, kw_only=True)
class RateNow:
    """The last test carried to ``as_of``, with the range for a test taken then.

    ``value``, ``low``, ``high`` and ``test_value`` are in STB/d for rates and psi for intake
    pressure. The central value comes from the test of ``test_date``, ``age_days`` old; the range
    is that of ``valid_age_days``, the days since the last accepted test (the same test unless
    it was rejected). ``past_misses`` and ``past_wells`` are what the range was made of;
    ``own_well_misses`` of them come from this well. ``diagnostics`` holds
    ``last_test_not_valid``, ``later_test_skipped`` (a newer test has no usable value or speed),
    ``speed_changed`` (10 % or more since the test), ``own_well_in_range`` and
    ``own_misses_left_out`` (misses of this well that the question could not have known).

    The test the value comes from is also compared, at ``level``, with the range that the tests
    before it gave for its date and speed (as ``compare_new_test``).
    ``last_test_outside_expected_range`` says it is outside ``last_test_expected_low`` to
    ``last_test_expected_high``: either the well changed or the test is wrong, and ``value``
    still follows that test. A good test falls outside with a frequency near ``1 - level``.
    ``last_test_not_judged`` says no such comparison was possible.
    """

    quantity: Quantity
    as_of: date
    value: float
    low: float
    high: float
    level: float
    test_date: date
    age_days: int
    valid_age_days: int
    test_value: float
    past_misses: int
    past_wells: int
    own_well_misses: int
    diagnostics: tuple[str, ...]
    computed_rates: tuple[str, ...] = ()
    last_test_expected_low: float | None = None
    last_test_expected_high: float | None = None


@dataclass(frozen=True, kw_only=True)
class AgeRange:
    """The range width in one age class, as a fraction of the central value; None if unknown."""

    from_days: int
    to_days: int
    relative_width: float | None
    past_misses: int
    past_wells: int


@dataclass(frozen=True, kw_only=True)
class NextTest:
    """When the range of a well becomes wider than the user's limit.

    ``after_days`` counts from ``valid_test_date``, the last accepted test: it is the first day of the first age class that is
    too wide, so 0 means that even a test just taken is not that precise. It is None when no
    class up to ``known_through_days`` is too wide, which ``diagnostics`` explains:
    ``within_limit`` (all classes are narrow enough) or ``too_few_misses`` (a class has no range).
    ``age_days`` is the age of that test at the date asked, and
    ``last_test_older_than_learned_range`` says it is older than any past miss learned from: a
    well silent for long, not merely one that is due.
    """

    quantity: Quantity
    level: float
    max_relative_width: float
    valid_test_date: date
    after_days: int | None
    due_date: date | None
    known_through_days: int | None
    ranges: tuple[AgeRange, ...]
    diagnostics: tuple[str, ...]
    age_days: int = 0


@dataclass(frozen=True, kw_only=True)
class NewTest:
    """A new test against the range that the earlier tests gave for its date and speed.

    ``p_value`` is the two-sided conformal p-value: ``outside_range`` is true exactly when it is
    at most ``1 - level``. A surprising test is a reason to test again, not to discard it: a real
    change of the well looks the same.
    """

    observed: float
    p_value: float
    outside_range: bool
    expected: RateNow
    computed_rates: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class _RateNowRow:
    """One well of ``_rates_now``. ``status`` is "ok" or the code of the refusal ``reason``."""

    well: str
    status: str
    reason: str | None
    speed_source: Literal["given", "last_test"] | None
    rate_now: RateNow | None


def _text(value, field: str) -> str:
    if type(value) is not str or not value:
        raise _rejection("invalid_well", field, f"{field} must be a non-empty well name, got "
                         f"{shown(value)}")
    return value


def _level(level) -> float:
    return _number(level, "invalid_level", "level", "fraction", above=0, maximum=1 - 1e-6)


def _spec(quantity) -> tuple[str, bool]:
    if type(quantity) is not str or quantity not in _QUANTITIES:
        raise _rejection("invalid_option", "quantity",
                         f"quantity must be one of {', '.join(map(repr, _QUANTITIES))}")
    return _QUANTITIES[quantity]


def _positive(value, code: str, field: str, unit: str) -> float:
    return _number(value, code, field, unit, minimum=SMALLEST, maximum=LARGEST)


def _speed(test: PumpedWellTest) -> float | None:
    speed = test.speed_rpm
    return float(speed) if speed is not None and SMALLEST <= speed <= LARGEST else None


def _read(tests, quantity: str, compute_missing_rates: bool, field: str = "tests",
          as_of: date | None = None, rejected_too: bool = True) -> WellTests:
    """The tests of one well as ``quantity`` reads them, all dated up to ``as_of`` and in order."""
    name, by_speed = _spec(quantity)
    rows = _tests(tests, field)
    for index, test in enumerate(rows):
        if test.date is None:
            raise _rejection("invalid_date", f"{field}[{index}].date",
                             f"{field}[{index}] has no date")
        if index and test.date < rows[index - 1].date:
            raise _rejection("unordered_tests", f"{field}[{index}].date",
                             f"{field} must be in date order; pumped_test.by_well sorts them")
    if as_of is not None and rows and rows[-1].date > as_of:
        raise _rejection("test_after_as_of", "tests", "tests must not be dated after the date asked")
    return WellTests(rows, (name, "speed_rpm") if by_speed else (name,), ratios=True,
                     compute_missing_rates=compute_missing_rates, field=field,
                     uses=None if by_speed else lambda t: (_speed(t), t.pressure_basis),
                     rejected_too=rejected_too)


def _basis(tests: Sequence[ChosenTest], quantity: str, known: str | None, field: str) -> str | None:
    """The one basis of the intake pressures of ``tests``, ``known`` included."""
    if quantity != "intake_pressure":
        return known
    for found in tests:
        if found.differs:
            continue
        if known is not None and found.test.pressure_basis != known:
            raise _rejection("mixed_pressure_basis", field,
                             "intake pressures must all be gauge or all absolute")
        known = found.test.pressure_basis
    return known


def _limits(age_limits_days) -> tuple[int, ...]:
    limits = tuple(age_limits_days) if isinstance(age_limits_days, Sequence) else ()
    if (not limits or any(type(v) is not int or v < 1 or v > 100_000 for v in limits)
            or any(b <= a for a, b in zip(limits, limits[1:]))):
        raise _rejection("invalid_age_limits", "age_limits_days",
                         "age_limits_days must be increasing whole numbers of days, each at least 1")
    return limits


def learn_misses(wells: Mapping[str, Sequence[PumpedWellTest]], *, quantity: Quantity,
                 age_limits_days: Sequence[int],
        compute_missing_rates: bool = False) -> PastMisses:
    """Collect how past tests of many wells missed the next one.

    Every valid test is compared with the last earlier-dated test of the same well that has the
    value, valid or not (an exactly repeated record counts once): rates as
    ``value x speed_now / speed_then``, pressure unchanged. Its age is counted from the last
    earlier-dated valid test; without one, or beyond the last limit, it is left out. Blank rates
    are computed only with ``compute_missing_rates``; every operation here takes that option.
    At least one age class must hold 30 misses
    from 10 wells.
    """
    limits = _limits(age_limits_days)
    misses, basis, skipped, conflicting, blank = _collect(wells, quantity, limits[-1],
                                                          compute_missing_rates)
    counts = [[m for m in misses if low <= m.age_days <= high]
              for low, high in _classes(limits)]
    if not any(len(c) >= _MIN_MISSES and len({m.well for m in c}) >= _MIN_WELLS for c in counts):
        raise _rejection("too_few_misses", "wells",
                         f"no age class has {_MIN_MISSES} past misses from {_MIN_WELLS} wells: "
                         f"{_described(misses, limits)}. suggest_age_limits chooses classes from "
                         "the spacing of your tests", value=len(misses))
    return PastMisses(quantity=quantity, age_limits_days=limits, misses=tuple(misses),
                      pressure_basis=basis, values_not_positive=skipped,
                      dates_conflicting=conflicting,
                      tests_skipped_computable=blank)


def _collect(wells, quantity: str, oldest: int, compute_missing_rates: bool):
    """Every miss up to ``oldest`` days, the pressure basis and the counts of what was left out."""
    by_speed = _spec(quantity)[1]
    _wells(wells)
    misses, basis, skipped, conflicting, blank, unbased = [], None, 0, 0, 0, []
    for well, tests in wells.items():
        _text(well, "wells")
        read = _read(tests, quantity, compute_missing_rates, f"wells.{well}")
        basis = _basis(read.answering, quantity, basis, f"wells.{well}")
        skipped += read.values_without_ratio
        blank += len(read.could_answer)
        unbased += [(day, reason) for day, code, reason in read.could_answer
                    if code == "unknown_water_cut_basis"]
        last = accepted = None   # the last test of an earlier date, and the last valid one
        for found in read.answering:
            if found.differs:
                conflicting += 1
                continue
            if found.valid and accepted is not None:
                age = (found.date - accepted.date).days
                if age <= oldest:
                    expected = last.values[0] * (found.values[1] / last.values[1]
                                                 if by_speed else 1.0)
                    misses.append(PastMiss(well=well, date=found.date, age_days=age,
                                           log_miss=log(found.values[0] / expected)))
            last = found
            accepted = found if found.valid else accepted
    if unbased and not misses:
        raise _rejection("unknown_water_cut_basis", "wells", max(unbased)[1])
    return misses, basis, skipped, conflicting, blank


def _described(misses, limits: tuple[int, ...]) -> str:
    parts = []
    for low, high in _classes(limits):
        chosen = [m for m in misses if low <= m.age_days <= high]
        parts.append(f"{low} to {high} days has {len(chosen)} from "
                     f"{len({m.well for m in chosen})} wells")
    return "; ".join(parts)


def suggest_age_limits(wells: Mapping[str, Sequence[PumpedWellTest]], *, quantity: Quantity,
                       most_classes: int,
        compute_missing_rates: bool = False) -> tuple[int, ...]:
    """Age classes that each hold enough past misses, from the spacing of your own tests.

    The ages of all past misses are cut into at most ``most_classes`` classes of about equal
    count, each with at least 30 misses from 10 wells. The last limit is the oldest age seen.
    It reads only ages, never how large the misses were.
    """
    if type(most_classes) is not int or most_classes < 1:
        raise _rejection("invalid_option", "most_classes",
                         "most_classes must be a whole number of at least 1")
    misses = _collect(wells, quantity, 100_000, compute_missing_rates)[0]
    misses.sort(key=lambda m: m.age_days)
    size = max(_MIN_MISSES, -(-len(misses) // most_classes))
    limits, count, seen = [], 0, set()
    for index, miss in enumerate(misses):
        count, _ = count + 1, seen.add(miss.well)
        ends_age = index + 1 == len(misses) or misses[index + 1].age_days != miss.age_days
        if ends_age and count >= size and len(seen) >= _MIN_WELLS:
            limits.append(max(1, miss.age_days))
            count, seen = 0, set()
    if count and limits:  # what is left does not fill a class: it joins the last one
        rest = misses[-count:]
        if count >= _MIN_MISSES and len(seen) >= _MIN_WELLS and len(limits) < most_classes:
            limits.append(rest[-1].age_days)
        else:
            limits[-1] = rest[-1].age_days
    if not limits:
        raise _rejection("too_few_misses", "wells",
                         f"{len(misses)} past misses from {len({m.well for m in misses})} wells "
                         f"do not fill one class of {_MIN_MISSES} from {_MIN_WELLS} wells",
                         value=len(misses))
    return tuple(limits)


def _classes(limits: tuple[int, ...]) -> list[tuple[int, int]]:
    return [(0 if i == 0 else limits[i - 1] + 1, high) for i, high in enumerate(limits)]


# The last set of misses found valid, and its index. A field asks the same one for every test; a
# tuple of frozen records cannot change, so checking and sorting it once is enough.
_checked: list = [None]
_indexed: list = [None, None]


def _learned(misses) -> tuple[tuple[int, ...], tuple[PastMiss, ...]]:
    if misses is _checked[0] and misses is not None:
        return misses.age_limits_days, misses.misses
    if type(misses) is not PastMisses:
        raise _rejection("invalid_misses", "misses",
                         f"misses must be a last_test.PastMisses, got {shown(misses)}")
    _spec(misses.quantity)
    limits = _limits(misses.age_limits_days)
    for index, miss in enumerate(misses.misses):
        if type(miss) is not PastMiss or type(miss.age_days) is not int or miss.age_days < 0:
            raise _rejection("invalid_misses", f"misses.misses[{index}]",
                             "each miss must be a PastMiss with a whole non-negative age")
        _text(miss.well, f"misses.misses[{index}].well")
        _date(miss.date, f"misses.misses[{index}].date")
        _number(miss.log_miss, "invalid_misses", f"misses.misses[{index}].log_miss",
                "log ratio", minimum=-100, maximum=100)
    if type(misses.age_limits_days) is tuple and type(misses.misses) is tuple:
        _checked[0] = misses
    return limits, tuple(misses.misses)


def _rank(count: int, wells: int, level: float) -> int:
    """The k of the k-th smallest and k-th largest miss that end the range; 0: no range."""
    if count < _MIN_MISSES or wells < _MIN_WELLS:
        return 0
    return floor((count + 1) * (1 - level) / 2 + 1e-9)     # k = floor((n + 1) (1 - level) / 2)


def _calibration(rows, low: int, high: int, level: float):
    """Sorted log misses of one age class, their wells, and the rank of the range ends (0: none)."""
    chosen = [m for m in rows if low <= m.age_days <= high]
    values = sorted(m.log_miss for m in chosen)
    wells = len({m.well for m in chosen})
    return values, wells, _rank(len(values), wells, level)


class _Without(Sequence):
    """A sorted list read as if the items at the increasing positions ``removed`` were not there."""

    def __init__(self, values: list[float], removed: list[int]):
        self._values, self._removed = values, removed

    def __len__(self) -> int:
        return len(self._values) - len(self._removed)

    def __getitem__(self, index: int) -> float:
        position = index + len(self) if index < 0 else index
        if not 0 <= position < len(self):
            raise IndexError(index)
        # removed[i] - i is the number of kept items before the i-th removed one.
        skipped = bisect_right(range(len(self._removed)), position,
                               key=lambda i: self._removed[i] - i)
        return self._values[position + skipped]


def _index(misses, limits: tuple[int, ...], learned):
    """The misses of each age class sorted by size and, for each well, by date."""
    if misses is _indexed[0]:
        return _indexed[1]
    ordered = sorted(learned, key=lambda m: m.date)
    classes = []
    for low, high in _classes(limits):
        chosen = [miss for miss in ordered if low <= miss.age_days <= high]
        values, own = [], {}
        for miss in sorted(chosen, key=lambda m: m.log_miss):
            own.setdefault(miss.well, ([], []))[1].append((miss.date, len(values)))
            values.append(miss.log_miss)
        for well, (dates, places) in own.items():
            places.sort()                       # by date: where each of its misses is in values
            dates.extend(day for day, _ in places)
            places[:] = [place for _, place in places]
        classes.append((values, own, {}))
    index = classes, {miss.well: miss.date for miss in ordered}     # the last date of each well
    if misses is _checked[0]:
        _indexed[:] = misses, index
    return index


def _kept(entry, well: str, as_of: date, before: bool):
    """(sorted misses, their wells, those of ``well``) of one class, leaving out the misses of
    ``well`` dated from ``as_of`` on (``before``) or after it."""
    values, own, previous = entry
    dates, places = own.get(well, ((), ()))
    cut = (bisect_left if before else bisect_right)(dates, as_of)
    # A field asks the dates of a well in order, so the last answer is often a few places away.
    start, removed = previous.get(well, (None, None))
    if start is None or not start <= cut <= start + 32:
        removed = sorted(places[cut:])
    elif cut > start:
        removed = removed.copy()     # a new list: a view of the old one may still be read
        for place in places[start:cut]:
            del removed[bisect_left(removed, place)]
    previous[well] = cut, removed
    return _Without(values, removed), len(own) - bool(dates and not cut), cut


def _latest(read: WellTests, quantity: str) -> tuple[ChosenTest, ChosenTest]:
    """The test the value comes from, and the last valid one, which dates the information."""
    name, by_speed = _spec(quantity)
    used = read.latest("no_test", f"no test has {name}{' and speed_rpm' if by_speed else ''}")
    accepted = next((found for found in reversed(read.answering) if found.valid), None)
    if accepted is None:
        raise _rejection("no_test", "tests", "no valid test to count the age of the information from")
    return used, accepted


def _estimate(read: WellTests, misses, well: str, as_of: date, speed_rpm, level: float, *,
              before: bool) -> tuple[RateNow, list[float]]:
    limits, learned = _learned(misses)
    well = _text(well, "well")
    _basis(read.answering, misses.quantity, misses.pressure_basis, "tests")
    used, accepted = _latest(read, misses.quantity)
    by_speed = _spec(misses.quantity)[1]
    test_value, test_speed = used.values[0], used.values[1] if by_speed else _speed(used.test)
    if speed_rpm is not None:
        speed_rpm = _positive(speed_rpm, "invalid_speed", "speed_rpm", "rpm")
    elif by_speed:
        raise _rejection("invalid_speed", "speed_rpm", "a rate needs the current speed_rpm")
    accepted.test                               # refuses when the records of its date disagree
    age = (as_of - accepted.date).days
    if age > limits[-1]:
        raise _rejection("stale_test", "as_of", f"the last valid test is {age} days old and the "
                         f"learned range ends at {limits[-1]}", value=age, unit="days",
                         limit=limits[-1])
    # A well never helps to judge a date with its own misses from that date (or later).
    classes, last_dates = _index(misses, limits, learned)
    number, (low_day, high_day) = next(
        (i, c) for i, c in enumerate(_classes(limits)) if c[0] <= age <= c[1])
    values, wells, own = _kept(classes[number], well, as_of, before)
    rank = _rank(len(values), wells, level)
    if not rank:
        counts = [_kept(entry, well, as_of, before)[:2] for entry in classes]
        described = "; ".join(f"{low} to {high} days has {len(chosen)} from {count} wells"
                              for (low, high), (chosen, count) in zip(_classes(limits), counts))
        raise _rejection(
            "too_few_misses", "misses",
            f"the age class {low_day} to {high_day} days, where an information {age} days old "
            f"falls, has {len(values)} past misses from {wells} wells, too few for a range at this "
            f"level. The classes: {described}. Widen the classes, or take them from "
            "suggest_age_limits", value=len(values))
    value = test_value * (speed_rpm / test_speed if by_speed else 1.0)
    flags = []
    if not used.valid:
        flags.append("last_test_not_valid")
    if read.passed_over(used.date):
        flags.append("later_test_skipped")
    if speed_rpm is not None and test_speed is not None and (
            abs(speed_rpm / test_speed - 1) >= _SPEED_CHANGE - 1e-12):
        flags.append("speed_changed")
    if own:
        flags.append("own_well_in_range")
    latest = last_dates.get(well)
    if latest is not None and (latest >= as_of if before else latest > as_of):
        flags.append("own_misses_left_out")
    result = RateNow(
        quantity=misses.quantity, as_of=as_of, value=value,
        low=value * exp(values[rank - 1]), high=value * exp(values[-rank]), level=level,
        test_date=used.date, age_days=(as_of - used.date).days, valid_age_days=age,
        test_value=test_value, past_misses=len(values),
        past_wells=wells, own_well_misses=own, diagnostics=tuple(flags),
        computed_rates=used.computed)
    return result, values


def _answer(read: WellTests, misses, well: str, as_of: date, speed_rpm,
            level: float) -> tuple[RateNow, str | None]:
    """``rate_now``, and what a row has to say about the test behind it."""
    result = _estimate(read, misses, well, as_of, speed_rpm, level, before=False)[0]
    used, earlier = _latest(read, misses.quantity)[0], read.before(result.test_date)
    try:
        if not earlier:
            raise WellkitError("there is no earlier test")
        check = _compare(earlier, used, misses, well, level)
    except WellkitError as error:
        return (replace(result, diagnostics=(*result.diagnostics, "last_test_not_judged")),
                f"the test of {used.date} could not be judged against earlier ones: {error}")
    low, high = check.expected.low, check.expected.high
    result = replace(result, last_test_expected_low=low, last_test_expected_high=high)
    if not check.outside_range:
        return result, None
    return (replace(result, diagnostics=(*result.diagnostics, "last_test_outside_expected_range")),
            f"the test of {used.date} reads {result.test_value:.4g}, outside {low:.4g} to "
            f"{high:.4g} expected from the tests before it at level {level:g}: either the well "
            "changed or the test is wrong. The value given follows this test; test again "
            "before relying on it")


def rate_now(tests: Sequence[PumpedWellTest], *, misses: PastMisses, well: str, as_of: date,
             speed_rpm: float | None, level: float,
        compute_missing_rates: bool = False) -> RateNow:
    """The quantity of ``misses`` on ``as_of`` at ``speed_rpm``, from the last test of one well.

    ``well`` is its name in ``learn_misses``; misses of that well dated after ``as_of`` are left
    out. ``speed_rpm`` is required for rates. For intake pressure it may be None; it does not
    move the value and only sets the ``speed_changed`` diagnostic.
    """
    tests, as_of, level = _tests(tests), _date(as_of, "as_of"), _level(level)
    _learned(misses)
    read = _read(tests, misses.quantity, compute_missing_rates, as_of=as_of)
    return _answer(read, misses, well, as_of, speed_rpm, level)[0]


def next_test_due(tests: Sequence[PumpedWellTest], *, misses: PastMisses, well: str, as_of: date,
                  max_relative_width: float, level: float,
        compute_missing_rates: bool = False) -> NextTest:
    """The day the range of this well gets wider than ``max_relative_width``.

    The width is ``(high - low) / value``: 0.4 is a range of 40 % of the central value from end
    to end, at an unchanged pump speed. It moves in steps at the edges of the age classes.
    """
    limits, learned = _learned(misses)
    well, as_of, level = _text(well, "well"), _date(as_of, "as_of"), _level(level)
    width_limit = _number(max_relative_width, "invalid_width", "max_relative_width", "fraction",
                          above=0)
    read = _read(tests, misses.quantity, compute_missing_rates, as_of=as_of)
    _basis(read.answering, misses.quantity, misses.pressure_basis, "tests")
    used, accepted = _latest(read, misses.quantity)
    used.test, accepted.test                    # refuse when the records of a date disagree
    age = (as_of - accepted.date).days
    kept = tuple(m for m in learned if m.well != well or m.date <= as_of)
    ranges = []
    for low_day, high_day in _classes(limits):
        values, wells, rank = _calibration(kept, low_day, high_day, level)
        width = exp(values[-rank]) - exp(values[rank - 1]) if rank else None
        ranges.append(AgeRange(from_days=low_day, to_days=high_day, relative_width=width,
                               past_misses=len(values), past_wells=wells))
    after = known = None
    flags = ["within_limit"]
    for item in ranges:
        if item.relative_width is None:
            flags = ["too_few_misses"]
            break
        known = item.to_days
        if item.relative_width > width_limit:
            after, flags = item.from_days, []
            break
    if known is None:
        raise _rejection("too_few_misses", "misses",
                         "the first age class has too few past misses for a range at this level: "
                         f"{_described(kept, limits)}", value=ranges[0].past_misses)
    if after is None and age > limits[-1]:     # "no test due" cannot be said of an old test
        raise _rejection("stale_test", "as_of", f"the last valid test is {age} days old and the "
                         f"learned range ends at {limits[-1]}", value=age, unit="days",
                         limit=limits[-1])
    if age > limits[-1]:
        flags = [*flags, "last_test_older_than_learned_range"]
    return NextTest(
        age_days=age, quantity=misses.quantity, level=level, max_relative_width=width_limit,
        valid_test_date=accepted.date, after_days=after,
        due_date=None if after is None else accepted.date + timedelta(after),
        known_through_days=known, ranges=tuple(ranges), diagnostics=tuple(flags))


def compare_new_test(tests: Sequence[PumpedWellTest], new_test: PumpedWellTest, *, misses: PastMisses,
                     well: str, level: float,
        compute_missing_rates: bool = False) -> NewTest:
    """How unusual ``new_test`` is, given the earlier ``tests`` of the same well.

    All ``tests`` must be dated before it. Its own miss, if ``misses`` was learned with it, is
    left out together with any later miss of the well.
    """
    level = _level(level)
    _learned(misses)
    new = _new(new_test, misses.quantity, compute_missing_rates)
    tests = _tests(tests)
    earlier = _read(tests, misses.quantity, compute_missing_rates)
    if tests and tests[-1].date >= new.date:
        raise _rejection("test_after_as_of", "tests", "tests must be dated before new_test")
    return _compare(earlier, new, misses, well, level)


def _new(test: PumpedWellTest, quantity: str, compute_missing_rates: bool) -> ChosenTest:
    """The test to judge, whether it was accepted or not."""
    return _read((test,), quantity, compute_missing_rates, "new_test", rejected_too=True).latest(
        "no_test", f"new_test lacks {quantity} or the speed it needs")


def _compare(earlier: WellTests, new: ChosenTest, misses, well: str, level: float) -> NewTest:
    """``new`` against the range that the tests before it give for its date and speed."""
    by_speed = _spec(misses.quantity)[1]
    _basis((new,), misses.quantity, misses.pressure_basis, "new_test")
    observed = new.values[0]
    speed = new.values[1] if by_speed else _speed(new.test)
    expected, values = _estimate(earlier, misses, well, new.date, speed, level, before=True)
    miss = log(observed / expected.value)
    # Compare on the scale of the result, so that "outside" agrees with low and high exactly.
    below = bisect_right(values, miss + 1e-12)
    above = len(values) - bisect_left(values, miss - 1e-12)
    p_value = min(1.0, 2 * (min(below, above) + 1) / (len(values) + 1))
    outside = p_value <= 1 - level + 1e-12
    return NewTest(observed=observed, p_value=p_value, outside_range=outside, expected=expected,
                   computed_rates=new.computed)


def _each(wells, one):
    """(well, status, reason, result) of ``one(well, tests)`` for every well."""
    _wells(wells)
    for well in sorted(wells):
        try:
            yield well, "ok", None, one(well, wells[well])
        except WellkitError as error:
            yield well, error.code, str(error), None


def _rates_now(wells: Mapping[str, Sequence[PumpedWellTest]], *, misses: PastMisses, as_of: date,
              speed_rpm: Mapping[str, float], speed_otherwise: Literal["last_test", "refuse"],
              level: float,
        compute_missing_rates: bool = False) -> tuple[_RateNowRow, ...]:
    """``rate_now`` for every well, one row each; a well that cannot be answered says why.

    ``speed_rpm`` gives the current speed of the wells you know. For the others
    ``speed_otherwise="last_test"`` takes the speed of the last test that has one, which assumes
    it was not changed since; ``"refuse"`` leaves a rate unanswered. Intake pressure needs none.
    """
    _learned(misses)
    as_of, level = _date(as_of, "as_of"), _level(level)
    if not isinstance(speed_rpm, Mapping):
        raise _rejection("invalid_speed", "speed_rpm", "speed_rpm must map wells to their speed")
    if speed_otherwise not in ("last_test", "refuse"):
        raise _rejection("invalid_option", "speed_otherwise",
                         "speed_otherwise must be 'last_test' or 'refuse'")
    sources, notes = {}, {}

    def one(well, tests):
        speed, sources[well] = speed_rpm.get(well), "given"
        read = _read(tests, misses.quantity, compute_missing_rates, as_of=as_of)
        if speed is None:
            sources[well] = None
            if speed_otherwise == "last_test" and read.answering:
                last = read.answering[-1]
                speed, sources[well] = None if last.differs else _speed(last.test), "last_test"
        result, about = _answer(read, misses, well, as_of, speed, level)
        notes[well] = "; ".join(filter(None, (
            read.why_passed(result.test_date)[1], about))) or None
        return result

    return tuple(_RateNowRow(well=well, status=status,
                             reason=reason if result is None else notes[well],
                             speed_source=sources.get(well), rate_now=result)
                 for well, status, reason, result in _each(wells, one))


for _record in (PastMiss, PastMisses, RateNow, AgeRange, NextTest, NewTest, _RateNowRow):
    _record.__module__ = __name__


_public(__name__)
