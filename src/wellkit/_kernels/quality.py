"""Flags for well tests and dated series. Nothing here deletes or changes a value.

See specs/quality.md for the rules, the sources and the measured false-alarm rates.
"""

from bisect import insort
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from datetime import date as Day
from functools import lru_cache
from itertools import groupby, pairwise
from math import exp, inf, isfinite, log, log10, sqrt
from numbers import Real
from statistics import median as _median
from typing import Literal

from .._errors import WellkitError
from .._validation import _iterable, _pairs, shown
from .pumped_test import PumpedWellTest
from .chosen_test import WellTests
from .pumped_test import read_rates

Trend = Literal["level", "line"]
Scale = Literal["linear", "log"]
Severity = Literal["error", "suspect"]

_MAD_TO_SIGMA = 1.4826
_MAX_NEIGHBORS = 30
_MAX_SHIFT_ROWS = 500
_MAX_LAG = 20
_SEED = 20260101
# How decisive a code is; see Flag.rank. Every other code is statistical (4).
_RANKS = {"negative_value": 1, "water_cut_above_one": 1, "efficiency_above_maximum": 1,
          "pressure_order": 1, "below_limit": 1, "above_limit": 1, "duplicate_row": 2,
          "liquid_balance": 3, "diluent_balance": 3, "water_cut_mismatch": 3,
          "gas_ratio_mismatch": 3, "efficiency_mismatch": 3, "efficiency_above_one": 3}


@dataclass(frozen=True)
class Flag:
    """One finding about one input row. ``index`` is the position of the row in the input.

    ``rank`` orders findings by how decisive they are: 1 outside a physical bound or a limit you
    gave, 2 a copy of another row, 3 two reported values contradict each other (one is wrong or
    they are defined differently), 4 unusual and worth a look.
    """

    index: int
    date: Day | None
    code: str
    field: str
    value: float | None
    limit: float | None
    reason: str
    severity: Severity
    rank: int = field(init=False, default=4)

    def __post_init__(self):
        object.__setattr__(self, "rank", _RANKS.get(self.code, 4))


@dataclass(frozen=True)
class DefinitionMismatch:
    """A rule that fails in most rows: the columns probably differ in definition or unit.

    It stands for the flags of the rows in ``indices``. ``median_ratio`` is the median of
    value / expected over them, None when no expected value is positive.
    """

    code: str
    field: str
    against: str
    rows_checked: int
    indices: tuple[int, ...]
    median_ratio: float | None
    reason: str


@dataclass(frozen=True)
class FlagReport:
    rows: int
    flags: tuple[Flag, ...]
    mismatches: tuple[DefinitionMismatch, ...] = ()
    efficiency_not_judged: tuple[int, ...] = ()

    @property
    def ranked(self) -> tuple[Flag, ...]:
        """The flags, the most decisive first."""
        return tuple(sorted(self.flags, key=lambda f: (f.rank, f.index, f.code, f.field)))


@dataclass(frozen=True)
class OutlierReport:
    """``unjudged`` holds the positions that had too few neighbours or no usable value.

    ``latest_unjudged`` is the position of the latest observation when it is one of them, so that
    no flag on it says nothing about it; None when it was judged.
    """

    rows: int
    flags: tuple[Flag, ...]
    unjudged: tuple[int, ...]
    latest_unjudged: int | None = None


@dataclass(frozen=True)
class Event:
    """Something that happened to the well, which is not an error in the data.

    ``before`` and ``after`` are values for a stop or restart, segment medians for a level shift
    and days of silence for a gap.
    """

    date: Day
    kind: Literal["stop", "restart", "gap", "level_shift"]
    before: float | None
    after: float | None
    explained_by: str | None = None


@dataclass(frozen=True)
class EventReport:
    rows: int
    events: tuple[Event, ...]


@dataclass(frozen=True)
class ReviewedRow:
    index: int
    date: Day
    value: float | None
    use: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class SeriesReview:
    """Every input row, with whether to use it and why not. No row is removed or edited."""

    rows: tuple[ReviewedRow, ...]
    flags: tuple[Flag, ...]
    events: tuple[Event, ...]

    @property
    def used(self) -> tuple[tuple[date, float], ...]:
        """Date and value of the rows marked for use, in date order."""
        return tuple(sorted((row.date, row.value) for row in self.rows
                            if row.use and row.value is not None))


@dataclass(frozen=True)
class LineFit:
    """``inliers`` are input positions. Theil-Sen keeps every point."""

    method: Literal["theil_sen", "ransac"]
    slope: float
    intercept: float
    residual_scale: float
    inlier_threshold: float | None
    inliers: tuple[int, ...]


# ---------------------------------------------------------------- validation

def _refuse(message, code, field):
    raise WellkitError(message, code=code, field=field)


def _is_finite(value):
    try:
        return isfinite(value)
    except OverflowError:
        return False


def _number(value, field, code, *, minimum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, Real) or not _is_finite(value) \
            or (minimum is not None and value < minimum) or (positive and value <= 0):
        bound = " above 0" if positive else "" if minimum is None else f" of at least {minimum}"
        _refuse(f"{field} must be a finite real number{bound}, got {shown(value)}", code, field)
    return float(value)


def _whole(value, field, minimum):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        _refuse(f"{field} must be a whole number of at least {minimum}, got {shown(value)}",
                "invalid_count", field)
    return value


def _choice(value, choices, field):
    if value not in choices:
        _refuse(f"{field} must be one of {', '.join(map(repr, choices))}, got {shown(value)}",
                f"invalid_{field}", field)
    return value


def _is_day(value):
    return isinstance(value, date) and not isinstance(value, datetime)


def _series(observations):
    """(day, value or None) in input order."""
    rows = []
    for index, (day, value) in enumerate(_pairs(observations, "observations", code="invalid_series")):
        field = f"observations[{index}]"
        if not _is_day(day):
            _refuse(f"{field} needs a date, got {shown(day)}", "invalid_series", field)
        if value is not None:
            value = _number(value, field, "invalid_series")
        rows.append((day, value))
    if not rows:
        _refuse("observations has no rows", "invalid_series", "observations")
    return rows


def _order(rows):
    """Positions sorted by date, then value, so a tie does not depend on the input order."""
    return sorted(range(len(rows)),
                  key=lambda i: (rows[i][0], rows[i][1] is not None, rows[i][1] or 0.0, i))


def _sorted_flags(flags):
    return tuple(sorted(flags, key=lambda f: (f.index, f.code, f.field)))


# ---------------------------------------------------------------- point checks

_RATES = ("oil_rate_stb_day", "water_rate_stb_day", "liquid_without_diluent_stb_day",
          "diluent_rate_stb_day", "liquid_with_diluent_stb_day")
_VALUES = (*_RATES, "water_cut", "gas_rate_mscf_day", "gor_scf_stb", "speed_rpm", "volumetric_efficiency",
           "displacement_bbl_day_per_rpm", "intake_pressure_psi", "pump_discharge_pressure_psi",
           "reservoir_pressure_psi", "casing_pressure_psi", "wellhead_pressure_psi", "uptime_fraction")
# A pump cannot deliver more than it displaces. An efficiency computed from the pump constant
# carries the errors of the constant, the speed and the rates, so it has 5 % more. A convention
# of Wellkit, not from a source.
MOST_REPORTED_EFFICIENCY = 1.0
MOST_COMPUTED_EFFICIENCY = 1.05
# (lower, upper, why): the lower one cannot exceed the upper one.
_PRESSURE_ORDER = (
    ("casing_pressure_psi", "intake_pressure_psi", "the gas column adds pressure below the casing head"),
    ("intake_pressure_psi", "pump_discharge_pressure_psi", "a running pump adds pressure"),
    ("wellhead_pressure_psi", "pump_discharge_pressure_psi", "the tubing column lies above the pump discharge"),
    ("intake_pressure_psi", "reservoir_pressure_psi", "a producing well draws down from reservoir pressure"),
)


@dataclass(frozen=True, slots=True)
class _Check:
    """One check that a test lets be made by itself, and how it came out.

    ``impossible`` says what a failure means: the test cannot be true and no value may come from
    it. Otherwise the test is doubtful: its values are given and the doubt is named.
    """

    kind: str
    code: str
    field: str
    against: str
    broken: bool
    value: float
    limit: float
    reason: str
    impossible: bool = False


def _own_checks(row: PumpedWellTest, tolerance: float, most_reported: float):
    """Every check that the values of one test allow. All rules and limits of a test are here."""
    for name in _VALUES:
        value = getattr(row, name)
        if value is not None:
            yield _Check("negative_values", "negative_value", name, "0", value < 0, float(value),
                         0.0, f"{name} cannot be negative", name in (*_RATES, "water_cut"))
    if row.water_cut is not None:
        yield _Check("water_cut_limit", "water_cut_above_one", "water_cut", "1", row.water_cut > 1,
                     float(row.water_cut), 1.0, "water cut is a fraction of the liquid", True)
    for code, name, expected, terms in row.identities():
        value = float(getattr(row, name))
        broken = abs(value - expected) > tolerance * max(abs(value), abs(expected))
        yield _Check("sums", code, name, terms, broken, value, expected,
                     f"{terms} gives {expected:.6g}" + _slip_note(value, expected) if broken else "",
                     code != "gas_ratio_mismatch")      # the gas enters no liquid rate
    for low, high, why in _PRESSURE_ORDER:
        a, b = getattr(row, low), getattr(row, high)
        if a is not None and b is not None:
            yield _Check("pressure_order", "pressure_order", low, high, a > b, float(a), float(b),
                         f"{low} exceeds {high}: {why}")
    if row.volumetric_efficiency is not None:
        yield _Check("efficiency_limit", "efficiency_above_maximum", "volumetric_efficiency",
                     "max_efficiency", row.volumetric_efficiency > most_reported,
                     float(row.volumetric_efficiency), most_reported,
                     "a pump cannot deliver more than it displaces; check the pump constant, the "
                     "speed or free flow")
    if (computed := _computed_efficiency(row)) is not None:
        yield _Check("efficiency_limit", "efficiency_above_one", "volumetric_efficiency",
                     "displacement x speed", computed > MOST_COMPUTED_EFFICIENCY, computed,
                     MOST_COMPUTED_EFFICIENCY, "the pump delivers more than constant x speed: check "
                     "the constant, the speed or the rates")


def _computed_efficiency(row: PumpedWellTest) -> float | None:
    """Liquid through the pump over constant x speed; diluent counts when it enters below."""
    if not (row.speed_rpm or 0) > 0 or not (row.displacement_bbl_day_per_rpm or 0) > 0:
        return None
    rates = read_rates(row, True)
    pumped = rates.liquid_without_diluent_stb_day
    if pumped is None:
        return None
    if row.diluent_injection == "below_pump":
        pumped += rates.diluent_rate_stb_day or 0
    efficiency = pumped / row.speed_rpm / row.displacement_bbl_day_per_rpm
    return efficiency if isfinite(efficiency) else None


@dataclass(frozen=True)
class Verdict:
    """Whether one test can be true, from its own values.

    No value may come from a test with something ``impossible``. What is ``doubtful`` goes with the
    values it gives. ``checks`` names the kinds of check its values allowed: the others were not made.
    """

    impossible: tuple[_Check, ...]
    doubtful: tuple[_Check, ...]
    checks: tuple[str, ...]


def verdict(test: PumpedWellTest, balance_tolerance: float) -> Verdict:
    """The one judgement of a test that every question about a well takes."""
    made = tuple(_own_checks(test, balance_tolerance, MOST_REPORTED_EFFICIENCY))
    broken = [check for check in made if check.broken]
    return Verdict(tuple(check for check in broken if check.impossible),
                   tuple(check for check in broken if not check.impossible),
                   tuple(dict.fromkeys(check.kind for check in made)))


def check_tests(
    tests: Iterable[PumpedWellTest], *, balance_tolerance: float,
    efficiency_rate: Literal["liquid_with_diluent_stb_day", "liquid_without_diluent_stb_day"] | None = None,
    efficiency_tolerance: float | None = None, max_efficiency: float = MOST_REPORTED_EFFICIENCY,
    limits: Mapping[str, tuple[float | None, float | None]] | None = None,
    mismatch_share: float | None = None, mismatch_min_rows: int = 10,
    low_efficiency_share: float | None = 0.5,
) -> FlagReport:
    """Flag impossible, inconsistent and duplicated well tests.

    ``balance_tolerance`` is the relative difference allowed in each identity: liquid without diluent =
    oil + water, liquid with diluent = that plus diluent, water cut = water / liquid without diluent, GOR = 1000 gas / oil. To check
    efficiency = rate / (displacement x speed), say which rate went through the pump
    (``efficiency_rate``) and give ``efficiency_tolerance``. ``max_efficiency`` is the limit of a
    reported efficiency. Reported or not, liquid over constant x speed, with the diluent that enters
    below the pump, is flagged ``efficiency_above_one`` above 1.05. ``limits`` adds your own
    (lowest, highest) range per field; either end can be None.

    ``efficiency_far_below_own_past`` marks a test whose efficiency is below
    ``low_efficiency_share`` times the median of the earlier tests of the same well with
    the same pump constant, neither rejected nor impossible, at least 3 of them; None turns it off. The efficiency is computed
    from ``efficiency_rate`` when given and possible, else the reported one.
    ``efficiency_not_judged`` lists the latest test of each well that could not be compared.

    With ``mismatch_share`` (0.5 up to 1), a rule that fails in more than that share of the rows
    that can be checked, and in at least ``mismatch_min_rows`` rows checked, is reported once in
    ``mismatches`` and not row by row. Pass one source at a time: columns are defined per source.
    """
    rows = tuple(_iterable(tests, "tests", code="invalid_tests"))
    if not rows:
        _refuse("tests has no rows", "invalid_tests", "tests")
    for index, row in enumerate(rows):
        field = f"tests[{index}]"
        if not isinstance(row, PumpedWellTest):
            _refuse(f"{field} must be a PumpedWellTest, got {type(row).__name__}", "invalid_tests", field)
        if row.date is not None and not _is_day(row.date):
            _refuse(f"{field}.date must be a date, got {shown(row.date)}", "invalid_tests", field)
        if row.well is not None and not isinstance(row.well, str):
            _refuse(f"{field}.well must be a name, got {shown(row.well)}", "invalid_tests", field)
        for name in _VALUES:
            if (value := getattr(row, name)) is not None:
                _number(value, f"{field}.{name}", "invalid_tests")
    tolerance = _number(balance_tolerance, "balance_tolerance", "invalid_tolerance", minimum=0)
    maximum = _number(max_efficiency, "max_efficiency", "invalid_limit", positive=True)
    if efficiency_rate is not None:
        _choice(efficiency_rate, ("liquid_with_diluent_stb_day", "liquid_without_diluent_stb_day"), "efficiency_rate")
    if (efficiency_rate is None) != (efficiency_tolerance is None):
        _refuse("efficiency_rate and efficiency_tolerance go together", "invalid_tolerance",
                "efficiency_tolerance")
    if efficiency_tolerance is not None:
        efficiency_tolerance = _number(efficiency_tolerance, "efficiency_tolerance",
                                       "invalid_tolerance", minimum=0)
    ranges = _ranges(limits)
    if mismatch_share is not None:
        mismatch_share = _number(mismatch_share, "mismatch_share", "invalid_limit")
        if not 0.5 <= mismatch_share < 1:
            _refuse("mismatch_share must be at least 0.5 and below 1", "invalid_limit", "mismatch_share")
    _whole(mismatch_min_rows, "mismatch_min_rows", 2)
    if low_efficiency_share is not None:
        low_efficiency_share = _number(low_efficiency_share, "low_efficiency_share",
                                       "invalid_limit", positive=True)
        if not low_efficiency_share < 1:
            _refuse("low_efficiency_share must be below 1", "invalid_limit",
                    "low_efficiency_share")

    flags: list[Flag] = []
    # Per rule and column pair: rows that could be checked, and (flag, value / expected) of failures.
    checked: Counter = Counter()
    failed: dict[tuple[str, str, str], list[tuple[Flag, float | None]]] = {}
    sound = {index for index, row in enumerate(rows) if row.valid}
    for index, row in enumerate(rows):
        def add(code, field, value, limit, reason, severity="error", index=index, row=row):
            flags.append(Flag(index, row.date, code, field, value, limit, reason, severity))

        def rule(code, field, against, broken, value, limit, reason, index=index, row=row):
            key = (code, field, against)
            checked[key] += 1
            if broken:
                ratio = value / limit if limit is not None and limit > 0 else None
                flag = Flag(index, row.date, code, field, value, limit, reason, "error")
                failed.setdefault(key, []).append((flag, ratio))

        for check in _own_checks(row, tolerance, maximum):
            if check.broken and check.impossible:
                sound.discard(index)
            if check.code != "negative_value":
                rule(check.code, check.field, check.against, check.broken, check.value,
                     check.limit, check.reason)
            elif check.broken:        # a wrong sign is not a difference of definition
                add(check.code, check.field, check.value, check.limit, check.reason)
        for name, (lower, upper) in ranges.items():
            value = getattr(row, name)
            if value is None:
                continue
            if lower is not None and value < lower:
                add("below_limit", name, float(value), lower, f"{name} is below the limit given")
            if upper is not None and value > upper:
                add("above_limit", name, float(value), upper, f"{name} is above the limit given")

        if efficiency_rate is not None:
            rate = getattr(row, efficiency_rate)
            if None not in (rate, row.volumetric_efficiency, row.speed_rpm, row.displacement_bbl_day_per_rpm):
                swept = row.speed_rpm * row.displacement_bbl_day_per_rpm
                if swept > 0:
                    expected = rate / swept
                    broken = abs(row.volumetric_efficiency - expected) > efficiency_tolerance * max(row.volumetric_efficiency, expected)
                    rule("efficiency_mismatch", "volumetric_efficiency", f"{efficiency_rate} / (displacement x speed)",
                         broken, float(row.volumetric_efficiency), float(expected),
                         f"{efficiency_rate} / (displacement x speed) gives {expected:.6g}")
                elif rate > 0:
                    add("rate_without_speed", "speed_rpm", float(row.speed_rpm), 0.0,
                        "the pump reports a rate while it displaces nothing", "suspect")
    _duplicates(rows, sound, flags)
    not_judged = () if low_efficiency_share is None else _low_efficiency(
        rows, sound, efficiency_rate, low_efficiency_share, flags)
    mismatches = []
    for key, found in sorted(failed.items()):
        code, name, against = key
        total = checked[key]
        if mismatch_share is None or total < mismatch_min_rows or len(found) <= mismatch_share * total:
            flags.extend(flag for flag, _ in found)
            continue
        ratios = [ratio for _, ratio in found if ratio is not None]
        median = float(_median(ratios)) if ratios else None
        note = "" if median is None else f"; the median of value / expected is {median:.3g}"
        mismatches.append(DefinitionMismatch(
            code, name, against, total, tuple(flag.index for flag, _ in found), median,
            f"{code} fails in {len(found)} of {total} rows: check how {name} and {against} are "
            f"defined and their units{note}"))
    return FlagReport(len(rows), _sorted_flags(flags), tuple(mismatches), not_judged)


def _ranges(limits):
    if limits is None:
        return {}
    if not isinstance(limits, Mapping):
        _refuse("limits must map a field name to (lowest, highest)", "invalid_limit", "limits")
    ranges = {}
    for name, pair in limits.items():
        field = f"limits.{name}"
        if name not in _VALUES:
            _refuse(f"limits names no PumpedWellTest value: {shown(name)}", "invalid_limit", field)
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            _refuse(f"{field} must be (lowest, highest)", "invalid_limit", field)
        lower, upper = (None if end is None else _number(end, field, "invalid_limit") for end in pair)
        if lower is not None and upper is not None and lower > upper:
            _refuse(f"{field} has lowest above highest", "invalid_limit", field)
        ranges[name] = (lower, upper)
    return ranges


def _slip_note(value, expected):
    if value > 0 and expected > 0:
        decades = log10(value / expected)
        if round(decades) and abs(decades - round(decades)) < 0.02:
            return f" (the value is 10^{round(decades)} times that: likely a unit slip)"
    return ""


_PAST_TESTS = 3   # a convention of Wellkit: fewer earlier tests give no comparison


def _efficiency_of(row, efficiency_rate):
    if efficiency_rate is not None:
        rate = getattr(row, efficiency_rate)
        if None not in (rate, row.speed_rpm, row.displacement_bbl_day_per_rpm):
            swept = row.speed_rpm * row.displacement_bbl_day_per_rpm
            if swept > 0 and rate >= 0:
                return float(rate / swept)
    value = row.volumetric_efficiency
    return None if value is None or value < 0 else float(value)


def _low_efficiency(rows, sound, efficiency_rate, share, flags) -> tuple[int, ...]:
    """Flag efficiencies far below the well's earlier ones; return the latest rows not judged.
    Only the ``sound`` rows, neither rejected nor impossible, make the past."""
    wells: dict[object, list[int]] = {}
    for index, row in enumerate(rows):
        if row.date is not None:
            wells.setdefault(row.well, []).append(index)
    not_judged = []
    for found in wells.values():
        found.sort(key=lambda i: rows[i].date)
        # Efficiencies of the earlier sound tests, kept sorted, for each pump displacement.
        past_by_pump: dict = {}
        for day, same_day in groupby(found, key=lambda i: rows[i].date):
            tests = [(i, rows[i], _efficiency_of(rows[i], efficiency_rate)) for i in same_day]
            for index, row, value in tests:
                past = past_by_pump.get(row.displacement_bbl_day_per_rpm, ())
                if value is None or len(past) < _PAST_TESTS:
                    if day == rows[found[-1]].date:
                        not_judged.append(index)
                    continue
                usual = float(_median(past))
                if value < share * usual:
                    flags.append(Flag(
                        index, row.date, "efficiency_far_below_own_past", "volumetric_efficiency",
                        value, share * usual,
                        f"efficiency {value:.3g} against a median of {usual:.3g} in {len(past)} "
                        "earlier tests: a worn or failing pump, or a wrong rate or unit",
                        "suspect"))
            for index, row, value in tests:
                if index in sound and value is not None:
                    insort(past_by_pump.setdefault(row.displacement_bbl_day_per_rpm, []), value)
    return tuple(sorted(not_judged))


def _duplicates(rows, sound, flags):
    names = tuple(field.name for field in fields(PumpedWellTest))
    seen: dict = {}
    for index, row in enumerate(rows):
        if row.date is None:
            continue
        values = tuple(getattr(row, n) for n in names if n not in ("date", "well"))
        seen.setdefault((row.well, row.date), []).append((index, values))
    for (_, day), group in seen.items():
        first: dict = {}
        for index, values in group:
            if values in first:
                flags.append(Flag(index, day, "duplicate_row", "date", None, None,
                                  f"same values as row {first[values]}", "error"))
            else:
                first[values] = index
        # A rejected or impossible row does not cast doubt on the one that stands.
        standing = [index for index in first.values() if index in sound]
        if len(standing) > 1:
            for index in standing:
                flags.append(Flag(index, day, "conflicting_rows", "date", None, None,
                                  "another row of the same date reports different values", "suspect"))


def check_series(
    observations: Iterable[tuple[date, float | None]], *, field: str = "value",
    lowest: float | None = None, highest: float | None = None, stale_count: int | None = None,
    slip_window_days: float | None = None, slip_tolerance_decades: float | None = None,
    min_neighbors: int = 4,
) -> FlagReport:
    """Flag out-of-range, duplicated, stale and unit-slipped values of one dated series.

    ``stale_count`` flags the repeats once a nonzero value has been reported that many times in a
    row. A unit slip is a value whose ratio to the median of its neighbours within
    ``slip_window_days`` is within ``slip_tolerance_decades`` of 10, 100, 1000 or their inverses.
    """
    import numpy as np

    rows = _series(observations)
    if not isinstance(field, str) or not field:
        _refuse("field must be a non-empty name", "invalid_series", "field")
    lowest = None if lowest is None else _number(lowest, "lowest", "invalid_limit")
    highest = None if highest is None else _number(highest, "highest", "invalid_limit")
    if lowest is not None and highest is not None and lowest > highest:
        _refuse("lowest is above highest", "invalid_limit", "lowest")
    if stale_count is not None:
        _whole(stale_count, "stale_count", 2)
    _whole(min_neighbors, "min_neighbors", 2)
    if (slip_window_days is None) != (slip_tolerance_decades is None):
        _refuse("slip_window_days and slip_tolerance_decades go together", "invalid_window",
                "slip_tolerance_decades")
    if slip_window_days is not None:
        window = _number(slip_window_days, "slip_window_days", "invalid_window", positive=True)
        tolerance = _number(slip_tolerance_decades, "slip_tolerance_decades", "invalid_tolerance",
                            positive=True)
        if tolerance >= 0.5:
            _refuse("slip_tolerance_decades must be below 0.5, or every value is near some power",
                    "invalid_tolerance", "slip_tolerance_decades")

    flags: list[Flag] = []

    def add(index, code, value, limit, reason, severity):
        flags.append(Flag(index, rows[index][0], code, field, value, limit, reason, severity))

    for index, (_, value) in enumerate(rows):
        if value is None:
            continue
        if lowest is not None and value < lowest:
            add(index, "below_limit", value, lowest, "below the limit given", "error")
        if highest is not None and value > highest:
            add(index, "above_limit", value, highest, "above the limit given", "error")

    order = _order(rows)
    seen: dict = {}
    for index in order:
        day, value = rows[index]
        if (day, value) in seen:
            add(index, "duplicate_row", value, None, f"same date and value as row {seen[day, value]}", "error")
        else:
            seen[day, value] = index
    days = Counter(day for day, _ in seen)
    for (day, value), index in seen.items():
        if days[day] > 1:
            add(index, "conflicting_rows", value, None,
                "another row of the same date reports a different value", "suspect")

    unique = list(seen.values())
    if stale_count is not None:
        run: list[int] = []
        previous = None
        for index in unique:
            value = rows[index][1]
            run = run + [index] if value is not None and value != 0 and value == previous else [index]
            previous = value
            if len(run) >= stale_count:
                for repeat in run[1:] if len(run) == stale_count else run[-1:]:
                    add(repeat, "stale_value", value, float(stale_count),
                        f"repeats the value of {rows[run[0]][0]}; a measurement rarely does", "suspect")

    if slip_window_days is not None:
        positive = [i for i in unique if rows[i][1] is not None and rows[i][1] > 0]
        for index in positive:
            day, value = rows[index]
            near = [rows[i][1] for i in positive
                    if i != index and abs((rows[i][0] - day).days) <= window]
            if len(near) < min_neighbors:
                continue
            median = float(np.median(near))
            decades = log10(value / median)
            power = round(decades)
            if power and abs(power) <= 3 and abs(decades - power) <= tolerance:
                add(index, "unit_slip", value, median,
                    f"about 10^{power} times the median of its neighbours", "suspect")
    return FlagReport(len(rows), _sorted_flags(flags))


# ---------------------------------------------------------------- outliers

def _fit_windows(x, y, at, trend):
    """Prediction at ``at`` and robust scale of each row of ``y``, observed at times ``x``."""
    import numpy as np

    if trend == "level":
        predicted = np.median(y, axis=1)
        residual = y - predicted[:, None]
    else:
        i, j = np.triu_indices(len(x), 1)
        keep = x[j] != x[i]
        if keep.any():
            i, j = i[keep], j[keep]
            slope = np.median((y[:, j] - y[:, i]) / (x[j] - x[i]), axis=1)
        else:
            slope = np.zeros(len(y))
        residual = y - slope[:, None] * x
        intercept = np.median(residual, axis=1)
        residual -= intercept[:, None]
        predicted = intercept + slope * at
    centre = np.median(residual, axis=1)
    return predicted, _MAD_TO_SIGMA * np.median(np.abs(residual - centre[:, None]), axis=1)


@lru_cache(maxsize=4096)
def _outlier_threshold(offsets, trend, alpha):
    """1 - alpha quantile of |y0 - prediction| / scale for Gaussian noise at these times."""
    import numpy as np

    x = np.asarray(offsets, dtype=float)
    draws = max(4000, int(np.ceil(40 / alpha)))
    noise = np.random.default_rng(_SEED).standard_normal((draws, len(x) + 1))
    predicted, scale = _fit_windows(x, noise[:, 1:], 0.0, trend)
    with np.errstate(divide="ignore"):
        statistic = np.abs(noise[:, 0] - predicted) / scale
    return float(np.quantile(statistic, 1 - alpha))


def find_outliers(
    observations: Iterable[tuple[date, float | None]], *, half_window_days: float,
    trend: Trend, scale: Scale, false_alarm_rate: float, min_neighbors: int = 5,
    min_scale: float = 0.0, breaks: Iterable[date] = (), field: str = "value",
) -> OutlierReport:
    """Flag values far from what their neighbours in time predict.

    Each value is compared with the median (``trend="level"``, a Hampel identifier) or the
    Theil-Sen line (``trend="line"``) of the other values within ``half_window_days``, at most
    the 30 nearest, in units of 1.4826 times their median absolute deviation. The threshold is
    simulated for the times of each window, so that ``false_alarm_rate`` of clean values with
    independent Gaussian noise are flagged. ``scale="log"`` judges ratios, for positive values.
    ``min_scale`` is the smallest noise to assume, in value units or log units. A window does not
    cross a date in ``breaks``: a new level starts there.
    """
    import numpy as np

    rows = _series(observations)
    half = _number(half_window_days, "half_window_days", "invalid_window", positive=True)
    _choice(trend, ("level", "line"), "trend")
    _choice(scale, ("linear", "log"), "scale")
    alpha = _number(false_alarm_rate, "false_alarm_rate", "invalid_false_alarm_rate")
    if not 0.001 <= alpha <= 0.2:
        _refuse(f"false_alarm_rate must lie between 0.001 and 0.2, got {shown(false_alarm_rate)}",
                "invalid_false_alarm_rate", "false_alarm_rate")
    _whole(min_neighbors, "min_neighbors", 4)
    if min_neighbors > _MAX_NEIGHBORS:
        _refuse(f"min_neighbors cannot exceed {_MAX_NEIGHBORS}", "invalid_count", "min_neighbors")
    floor = _number(min_scale, "min_scale", "invalid_limit", minimum=0)
    cuts = tuple(_iterable(breaks, "breaks", code="invalid_series"))
    if not all(map(_is_day, cuts)):
        _refuse("breaks must be dates", "invalid_series", "breaks")

    order = [i for i in _order(rows) if rows[i][1] is not None and (scale == "linear" or rows[i][1] > 0)]
    y = np.array([rows[i][1] if scale == "linear" else log(rows[i][1]) for i in order])
    days = np.array([rows[i][0].toordinal() for i in order], dtype=float)
    part = np.array([sum(rows[i][0] >= cut for cut in cuts) for i in order])
    flags, judged = [], set()
    for position, index in enumerate(order):
        offsets = days - days[position]
        near = np.flatnonzero((np.abs(offsets) <= half) & (part == part[position]))
        near = near[near != position]
        if len(near) < min_neighbors:
            continue
        near = np.sort(near[np.argsort(np.abs(offsets[near]), kind="stable")[:_MAX_NEIGHBORS]])
        x = offsets[near]
        predicted, spread = _fit_windows(x, y[near][None, :], 0.0, trend)
        expected, spread = float(predicted[0]), max(float(spread[0]), floor)
        # A spread that is only rounding noise says nothing about the noise of the measurement.
        if spread <= 1e-12 * max(1.0, abs(expected)):
            continue
        judged.add(index)
        key = tuple(x.tolist()) if trend == "line" else (0.0,) * len(x)
        threshold = _outlier_threshold(key, trend, alpha)
        distance = float(y[position]) - expected
        if abs(distance) > threshold * spread:
            bound = expected + threshold * spread * (1 if distance > 0 else -1)
            back = (lambda v: v) if scale == "linear" else _safe_exp
            day, value = rows[index]
            flags.append(Flag(index, day, "outlier", field, value, back(bound),
                              f"{abs(distance) / spread:.3g} robust deviations from the {back(expected):.6g} "
                              f"its {len(near)} neighbours predict; the limit is {threshold:.3g}", "suspect"))
    unjudged = tuple(i for i in range(len(rows)) if i not in judged)
    latest = max(range(len(rows)), key=lambda i: (rows[i][0], i), default=None)
    return OutlierReport(len(rows), _sorted_flags(flags), unjudged,
                         latest if latest in unjudged else None)


def _safe_exp(value):
    return exp(min(value, 700.0))


# ---------------------------------------------------------------- events

def find_stops(
    observations: Iterable[tuple[date, float | None]], *, stopped_at_or_below: float,
    max_gap_days: float | None = None,
) -> EventReport:
    """Report stops and restarts of a rate or speed series, and silences longer than a limit.

    A stop is dated at the first stopped value and a restart at the first running one. A missing
    value says nothing about the state. A gap is dated at the report that ends it.
    """
    rows = _series(observations)
    limit = _number(stopped_at_or_below, "stopped_at_or_below", "invalid_limit")
    gap = None if max_gap_days is None else _number(max_gap_days, "max_gap_days", "invalid_window",
                                                     positive=True)
    events, previous = [], None
    for index in _order(rows):
        day, value = rows[index]
        if value is None:
            continue
        if previous is not None:
            before_day, before = previous
            if gap is not None and (day - before_day).days > gap:
                events.append(Event(day, "gap", float((day - before_day).days), None))
            if (before > limit) != (value > limit):
                events.append(Event(day, "stop" if value <= limit else "restart", before, value))
        previous = (day, value)
    return EventReport(len(rows), tuple(events))


def _remove_slope(x, y):
    """Subtract from each row the median slope of pairs at most a quarter of the rows (and 20) apart.

    A step changes a minority of those pairs, so it does not tilt the slope much.
    """
    import numpy as np

    pairs = [(i, i + lag) for lag in range(1, min(_MAX_LAG, max(3, len(x) // 4)) + 1) for i in range(len(x) - lag) if x[i + lag] != x[i]]
    if not pairs:
        return y
    i, j = map(list, zip(*pairs))
    return y - np.median((y[:, j] - y[:, i]) / (x[j] - x[i]), axis=1)[:, None] * x


def _raw_gains(y, min_segment):
    """Fall of the sum of absolute deviations from the median at each split of each row."""
    import numpy as np

    n = y.shape[1]

    def cost(part):
        return np.abs(part - np.median(part, axis=1)[:, None]).sum(axis=1)

    total = cost(y)
    return np.stack([total - cost(y[:, :k]) - cost(y[:, k:])
                     for k in range(min_segment, n - min_segment + 1)], axis=1)


def _beats_shuffles(x, y, trend, min_segment, alpha):
    """Whether at most ``alpha`` of the reorderings of these values split as well as their order.

    Rounded values repeat, their successive differences are often zero and the noise estimate
    from them collapses. Reordering needs no noise estimate: for values that are independent and
    identically distributed, however coarse, it passes at most ``alpha`` of the time.
    """
    import numpy as np

    values = y if trend == "level" else _remove_slope(x, y[None, :])[0]
    best = float(_raw_gains(values[None, :], min_segment).max())
    if best <= 1e-12 * max(1.0, float(np.abs(values).max())):
        return False
    draws = max(999, int(np.ceil(10 / alpha)) - 1)
    rng = np.random.default_rng(_SEED)
    as_good, left = 0, draws
    while left:
        size = min(left, 1000)
        left -= size
        shuffled = rng.permuted(np.tile(values, (size, 1)), axis=1)
        as_good += int((_raw_gains(shuffled, min_segment).max(axis=1) >= best * (1 - 1e-9)).sum())
        if as_good + 1 > alpha * (draws + 1):
            return False
    return True


def _jumps(values, resolution):
    """Whether two successive values differ by more than one rounding step.

    A rounded trend climbs one step at a time. About its own line that staircase moves with no
    noise at all, which neither a noise estimate nor reordering can tell from a change of level.
    """
    return any(abs(b - a) > resolution * (1 + 1e-9) for a, b in pairwise(values))


def _split_gains(x, y, trend, min_segment, floor):
    """Fall of the absolute-deviation cost at each split of each row, in robust noise units."""
    import numpy as np

    if trend == "line":
        y = _remove_slope(x, y)
    gains = _raw_gains(y, min_segment)
    step = np.diff(y, axis=1)
    sigma = _MAD_TO_SIGMA / sqrt(2) * np.median(np.abs(step - np.median(step, axis=1)[:, None]), axis=1)
    sigma = np.maximum(sigma, floor)
    tiny = 1e-12 * np.maximum(1.0, np.abs(y).max(axis=1))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(sigma[:, None] > tiny[:, None], gains / sigma[:, None],
                        np.where(gains > tiny[:, None], inf, 0.0))


@lru_cache(maxsize=4096)
def _shift_threshold(offsets, trend, min_segment, alpha):
    """1 - alpha quantile of the best split gain for Gaussian noise at these times."""
    import numpy as np

    x = np.asarray(offsets, dtype=float)
    draws = max(4000, min(20000, 1_000_000 // len(x)), int(np.ceil(40 / alpha)))
    noise = np.random.default_rng(_SEED).standard_normal((draws, len(x)))
    return float(np.quantile(_split_gains(x, noise, trend, min_segment, 0.0).max(axis=1), 1 - alpha))


def find_level_shifts(
    observations: Iterable[tuple[date, float | None]], *, trend: Trend, scale: Scale,
    false_alarm_rate: float, min_segment: int = 4, min_scale: float = 0.0,
    declared: Iterable[tuple[date, str]] = (), match_days: int = 0,
) -> EventReport:
    """Report changes of level by binary segmentation with an absolute-deviation cost.

    A segment is split where the sum of absolute deviations from the median falls most, if the
    fall, divided by a noise estimate from successive differences, exceeds what
    ``false_alarm_rate`` of clean segments with independent Gaussian noise reach. Each half is
    searched again. Where values of a segment repeat, as rounded data do, the split must also
    beat all but ``false_alarm_rate`` of random reorderings of the segment, and with
    ``trend="line"`` two successive values of it must differ by more than the smallest difference
    in the series. ``trend="line"`` first removes one median slope per segment, so that a steady
    decline is not read as a series of steps. A ``declared`` event (date, label), such as a speed
    change, explains a shift dated from ``match_days`` before it to ``match_days`` after it,
    also when the shift falls in the interval between two reports that holds the event.
    """
    import numpy as np

    rows = _series(observations)
    _choice(trend, ("level", "line"), "trend")
    _choice(scale, ("linear", "log"), "scale")
    alpha = _number(false_alarm_rate, "false_alarm_rate", "invalid_false_alarm_rate")
    if not 0.001 <= alpha <= 0.2:
        _refuse(f"false_alarm_rate must lie between 0.001 and 0.2, got {shown(false_alarm_rate)}",
                "invalid_false_alarm_rate", "false_alarm_rate")
    _whole(min_segment, "min_segment", 3)
    floor = _number(min_scale, "min_scale", "invalid_limit", minimum=0)
    _whole(match_days, "match_days", 0)
    changes = sorted(_pairs(declared, "declared", code="invalid_series"), key=lambda p: (str(p[0]), str(p[1])))
    for day, label in changes:
        if not _is_day(day) or not isinstance(label, str) or not label:
            _refuse("declared needs (date, label) pairs", "invalid_series", "declared")

    order = [i for i in _order(rows) if rows[i][1] is not None and (scale == "linear" or rows[i][1] > 0)]
    if len(order) > _MAX_SHIFT_ROWS:
        _refuse(f"at most {_MAX_SHIFT_ROWS} values are segmented at once, got {len(order)}",
                "series_too_long", "observations")
    days = [rows[i][0] for i in order]
    values = [rows[i][1] for i in order]
    distinct = sorted(set(values))
    resolution = min((b - a for a, b in pairwise(distinct)), default=0.0)
    y = np.array(values if scale == "linear" else [log(v) for v in values])
    x = np.array([day.toordinal() for day in days], dtype=float)

    cuts: list[int] = []
    pending = [(0, len(order))]
    while pending:
        start, stop = pending.pop()
        if stop - start < 2 * min_segment:
            continue
        times = x[start:stop] - x[start]
        gains = _split_gains(times, y[None, start:stop], trend, min_segment, floor)[0]
        best = int(np.argmax(gains))
        key = tuple(times.tolist()) if trend == "line" else (0.0,) * len(times)
        tied = len(set(values[start:stop])) < stop - start
        if gains[best] > _shift_threshold(key, trend, min_segment, alpha) and (
                not tied or _beats_shuffles(times, y[start:stop], trend, min_segment, alpha)
                and (trend == "level" or _jumps(values[start:stop], resolution))):
            cut = start + min_segment + best
            cuts.append(cut)
            pending += [(start, cut), (cut, stop)]

    events = []
    edges = [0, *sorted(cuts), len(order)]
    for left, cut, right in zip(edges, edges[1:], edges[2:]):
        matches = [label for day, label in changes
                   if (days[cut - 1] - day).days <= match_days and (day - days[cut]).days <= match_days]
        events.append(Event(days[cut], "level_shift", float(np.median(values[left:cut])),
                            float(np.median(values[cut:right])), "; ".join(matches) or None))
    return EventReport(len(rows), tuple(events))


# ---------------------------------------------------------------- summary

def review_series(
    observations: Iterable[tuple[date, float | None]], *, stopped_at_or_below: float,
    half_window_days: float, trend: Trend, scale: Scale, false_alarm_rate: float,
    declared: Iterable[tuple[date, str]] = (), match_days: int = 0,
    stale_count: int | None = None, slip_tolerance_decades: float | None = None,
    keep: Literal["all_levels", "last_level"] = "all_levels", field: str = "value",
    lowest: float | None = 0.0,
) -> SeriesReview:
    """Say which rows of a rate series to use, and why the others are not used.

    It runs ``find_stops``, ``find_level_shifts`` on the running values, ``check_series`` and
    ``find_outliers`` within each level, with ``false_alarm_rate`` for both statistics. A row is
    not used when it is missing, stopped, duplicated, a unit slip, stale or an outlier;
    ``keep="last_level"`` also leaves out the rows before the last level shift. Conflicting rows
    of one date stay in use and carry their reason. A value below ``lowest`` (0 for a rate; None
    for a signed series) is ``below_limit``: an impossible value, not a stop.
    """
    rows = _series(observations)
    _choice(keep, ("all_levels", "last_level"), "keep")
    declared = tuple(_iterable(declared, "declared", code="invalid_series"))
    checked = check_series(
        rows, field=field, lowest=lowest, stale_count=stale_count, slip_tolerance_decades=slip_tolerance_decades,
        slip_window_days=None if slip_tolerance_decades is None else half_window_days)
    impossible = {f.index for f in checked.flags if f.code == "below_limit"}
    stops = find_stops([(day, None if i in impossible else value) for i, (day, value) in enumerate(rows)],
                       stopped_at_or_below=stopped_at_or_below)
    bad = {f.index for f in checked.flags
           if f.code in ("below_limit", "duplicate_row", "unit_slip", "stale_value")}
    # Stopped, duplicated and slipped values are not levels of the running well.
    running = [(day, value if value is not None and value > stopped_at_or_below and i not in bad else None)
               for i, (day, value) in enumerate(rows)]
    shifts = find_level_shifts(running, trend=trend, scale=scale, false_alarm_rate=false_alarm_rate,
                               declared=declared, match_days=match_days)
    outliers = find_outliers(
        running, half_window_days=half_window_days, trend=trend, scale=scale,
        false_alarm_rate=false_alarm_rate, breaks=[e.date for e in shifts.events], field=field)
    flags = _sorted_flags((*checked.flags, *outliers.flags))
    reasons: dict[int, list[str]] = {}
    for flag in flags:
        reasons.setdefault(flag.index, []).append(flag.code)
    last = max((e.date for e in shifts.events), default=None)
    reviewed = []
    for index, (day, value) in enumerate(rows):
        why = reasons.get(index, [])
        if value is None:
            why = [*why, "missing_value"]
        elif value <= stopped_at_or_below and index not in impossible:
            why = [*why, "stopped"]
        if keep == "last_level" and last is not None and day < last:
            why = [*why, "before_last_shift"]
        reviewed.append(ReviewedRow(index, day, value, all(r == "conflicting_rows" for r in why),
                                    tuple(why)))
    events = tuple(sorted((*stops.events, *shifts.events), key=lambda e: (e.date, e.kind)))
    return SeriesReview(tuple(reviewed), flags, events)


# ---------------------------------------------------------------- repeatability

# Quantity, and how to read it from a test.
_REPEATED = ("oil", "water", "liquid_without_diluent", "liquid_with_diluent", "diluent",
             "water_fraction", "intake_pressure")
_MIN_PAIRS = 10


@dataclass(frozen=True)
class Repeatability:
    """How far two close tests of the same well differ, as one standard deviation of one test.

    ``relative_error`` is None with fewer than 10 pairs.
    """

    quantity: Literal["oil", "water", "liquid_without_diluent", "liquid_with_diluent",
                      "diluent", "water_fraction", "intake_pressure"]
    relative_error: float | None
    pairs: int
    wells: int


def _reading(test, quantity, compute_missing_rates):
    if quantity == "intake_pressure":
        return test.intake_pressure_psi
    rates = read_rates(test, compute_missing_rates)
    if quantity == "water_fraction":
        water, total = rates.water_rate_stb_day, rates.liquid_with_diluent_stb_day
        return None if water is None or not total else water / total
    name = f"{quantity}_rate_stb_day" if quantity in ("oil", "water", "diluent") \
        else f"{quantity}_stb_day"
    return getattr(rates, name)


def repeatability(wells: Mapping[str, Iterable[PumpedWellTest]], *, max_days: int,
                  max_speed_change_fraction: float,
                  compute_missing_rates: bool = False) -> tuple[Repeatability, ...]:
    """Estimate the error of one test from your own pairs of close tests, one row per quantity.

    A pair is two consecutive tests of a well, neither rejected, at most ``max_days`` apart whose speeds
    differ by at most ``max_speed_change_fraction``. The estimate is
    ``1.4826 median|ln(b / a)| / sqrt(2)``: the normal-consistent median absolute deviation
    about zero, halved in variance because both tests err. It holds what really changed between
    the two tests too, so it tends to overstate the meter. Readings of 0 or below are left out.
    Only reported rates count unless ``compute_missing_rates`` allows computing the blank ones.
    """
    _whole(max_days, "max_days", 1)
    limit = _number(max_speed_change_fraction, "max_speed_change_fraction", "invalid_limit",
                    minimum=0)
    if not isinstance(wells, Mapping) or not wells:
        _refuse("wells must map well names to their tests", "invalid_tests", "wells")
    found = {quantity: ([], set()) for quantity in _REPEATED}
    for well, tests in wells.items():
        rows = tuple(_iterable(tests, "wells", code="invalid_tests"))
        if any(type(row) is not PumpedWellTest or row.date is None for row in rows):
            _refuse("wells must hold dated pumped_test.PumpedWellTest records", "invalid_tests",
                    "wells")
        read = WellTests(rows, (), compute_missing_rates=compute_missing_rates, uses=lambda test: (
            test.speed_rpm, *(_reading(test, name, compute_missing_rates) for name in _REPEATED)))
        rows = [found.test for found in read.answering if not found.differs]
        for a, b in zip(rows, rows[1:]):
            if not 0 < (b.date - a.date).days <= max_days or not a.speed_rpm or not b.speed_rpm \
                    or a.speed_rpm < 0 or abs(b.speed_rpm / a.speed_rpm - 1) > limit + 1e-12:
                continue
            for quantity, (logs, names) in found.items():
                first, second = (_reading(test, quantity, compute_missing_rates)
                                 for test in (a, b))
                if first and second and first > 0 and second > 0:
                    logs.append(abs(log(second / first)))
                    names.add(well)
    return tuple(Repeatability(
        quantity, _MAD_TO_SIGMA * _median(logs) / sqrt(2) if len(logs) >= _MIN_PAIRS else None,
        len(logs), len(names)) for quantity, (logs, names) in found.items())


# ---------------------------------------------------------------- straight line

def fit_line(
    x: Iterable[float], y: Iterable[float], *, method: Literal["theil_sen", "ransac"],
    inlier_threshold: float | None = None, trials: int = 500, seed: int = 0,
) -> LineFit:
    """Fit y = intercept + slope x without letting a few wrong points set the line.

    ``theil_sen`` takes the median slope of all pairs, then the median intercept. ``ransac``
    takes the line through two points that keeps most points within ``inlier_threshold``
    (y units), and refits those by least squares; without a threshold it uses 2.5 robust
    deviations of the Theil-Sen residuals. It tries every pair when there are at most
    ``trials`` of them, and ``trials`` pairs drawn with ``seed`` otherwise.
    """
    import numpy as np

    _choice(method, ("theil_sen", "ransac"), "method")
    xs, ys = (tuple(_iterable(values, name, code="invalid_line")) for values, name in ((x, "x"), (y, "y")))
    if len(xs) != len(ys):
        _refuse(f"x has {len(xs)} values and y has {len(ys)}", "invalid_line", "y")
    if not 3 <= len(xs) <= 5000:
        _refuse(f"a robust line needs 3 to 5000 points, got {len(xs)}", "invalid_line", "x")
    xs = [_number(v, f"x[{i}]", "invalid_line") for i, v in enumerate(xs)]
    ys = [_number(v, f"y[{i}]", "invalid_line") for i, v in enumerate(ys)]
    _whole(trials, "trials", 1)
    _whole(seed, "seed", 0)
    if inlier_threshold is not None:
        if method != "ransac":
            _refuse("inlier_threshold applies to method='ransac'", "invalid_line", "inlier_threshold")
        inlier_threshold = _number(inlier_threshold, "inlier_threshold", "invalid_limit", positive=True)
    if len(set(xs)) < 2:
        _refuse("every x is the same, so no slope exists", "undetermined_line", "x")
    order = np.lexsort((ys, xs))
    a, b = np.array(xs)[order], np.array(ys)[order]
    with np.errstate(over="ignore", invalid="ignore"):
        i, j = np.triu_indices(len(a), 1)
        keep = a[j] != a[i]
        i, j = i[keep], j[keep]
        if method == "theil_sen" or inlier_threshold is None:
            step = max(1, len(i) // 2_000_000)
            slope = float(np.median((b[j[::step]] - b[i[::step]]) / (a[j[::step]] - a[i[::step]])))
            intercept = float(np.median(b - slope * a))
        inliers = np.ones(len(a), dtype=bool)
        if method == "ransac":
            threshold = inlier_threshold
            if threshold is None:
                residual = b - intercept - slope * a
                threshold = 2.5 * _MAD_TO_SIGMA * float(np.median(np.abs(residual - np.median(residual))))
                # Half the points on an exact line: keep those within rounding of it.
                threshold = max(threshold, 1e-9 * max(1.0, float(np.abs(b).max())))
            if len(i) > trials:
                drawn = np.random.default_rng(seed).choice(len(i), trials, replace=False)
                i, j = i[drawn], j[drawn]
            best = None
            for p, q in zip(i, j):
                m = (b[q] - b[p]) / (a[q] - a[p])
                distance = np.abs(b - b[p] - m * (a - a[p]))
                close = distance <= threshold
                score = (int(close.sum()), -float(distance[close].sum()))
                if best is None or score > best[0]:
                    best = (score, close)
            inliers = best[1]
            if len(set(a[inliers].tolist())) < 2:
                _refuse("no two inliers differ in x; widen inlier_threshold", "undetermined_line",
                        "inlier_threshold")
            centre = a[inliers].mean()
            dx = a[inliers] - centre
            slope = float(dx @ b[inliers] / (dx @ dx))
            intercept = float(b[inliers].mean() - slope * centre)
        else:
            threshold = None
        residual = (b - intercept - slope * a)[inliers]
        spread = _MAD_TO_SIGMA * float(np.median(np.abs(residual - np.median(residual))))
    if not (isfinite(slope) and isfinite(intercept) and isfinite(spread)):
        _refuse("the line exceeds floating-point range", "numeric_range", "y")
    return LineFit(method, slope, intercept, spread, threshold,
                   tuple(sorted(int(k) for k in order[inliers])))
