"""Test rates against reported monthly volumes, and the sharing of a measured total."""

import math
from bisect import bisect_right
from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from typing import Literal

from .._errors import WellkitError
from .._validation import _iterable, shown

@dataclass(frozen=True)
class TestRate:
    well: str
    date: date
    rate_stb_day: float
    relative_error: float | None


@dataclass(frozen=True)
class ProducingTime:
    well: str
    month: date
    days: float


@dataclass(frozen=True)
class ReportedVolume:
    """A booked monthly volume."""

    well: str
    month: date
    volume_stb: float


@dataclass(frozen=True)
class TheoreticalVolume:
    """One well and month. ``status`` is "ok", or why there is no volume, said in ``reason``."""

    well: str
    month: date
    days: float
    volume_stb: float | None
    uncertainty_stb: float | None
    tests_used: int
    maximum_age_days: int | None
    status: Literal["ok", "no_prior_test", "stale_test", "conflicting_tests"] = "ok"
    reason: str | None = None


@dataclass(frozen=True)
class AllocatedShare:
    well: str
    theoretical_stb: float
    allocated_stb: float
    share: float | None


@dataclass(frozen=True)
class Allocation:
    month: date
    method: str
    total_stb: float
    theoretical_total_stb: float
    imbalance_stb: float
    factor: float | None
    shares: tuple[AllocatedShare, ...]


@dataclass(frozen=True)
class VolumeComparison:
    well: str
    month: date
    theoretical_stb: float | None
    reported_stb: float | None
    difference_stb: float | None
    ratio: float | None
    within_error: bool | None
    status: Literal["ok", "no_prior_test", "stale_test", "conflicting_tests"] = "ok"


def _reject(code, field, message):
    raise WellkitError(message, code=code, field=field)


def _number(value, field, where, *, positive=False):
    if not isinstance(value, bool) and isinstance(value, (int, float, Fraction)):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if finite and (value > 0 if positive else value >= 0):
            return value
    _reject("invalid_value", field, f"{field} must be finite and {'positive' if positive else 'nonnegative'}, "
            f"got {shown(value)} in {where}")


def _float(value, field):
    try:
        return float(value)
    except OverflowError:
        _reject("numeric_range", field, f"a result for {field} is outside the floating-point range")


def _records(values, kind, field):
    rows = tuple(_iterable(values, field, code="invalid_observation"))
    for index, row in enumerate(rows):
        if not isinstance(row, kind):
            _reject("invalid_observation", field, f"{field} must hold {kind.__name__} records, "
                    f"got {shown(row)} in {field}[{index}]")
    if not rows:
        _reject("insufficient_data", field, f"{field} is empty")
    return rows


def _well(row, where, field):
    if not isinstance(row.well, str) or not row.well:
        _reject("invalid_observation", field, f"well must be a non-empty string, got {shown(row.well)} in {where}")
    return row.well


def _date(value, where, field, *, month=False):
    if type(value) is not date:
        _reject("date_required", field, f"expected datetime.date without a time, got {shown(value)} in {where}")
    if month and value.day != 1:
        _reject("invalid_month", field, f"a month is given as its first day, got {value} in {where}")
    return value


def _days(value, month, where, field):
    days = _number(value, "days", where)
    length = monthrange(month.year, month.month)[1]
    if days > length:
        _reject("days_above_calendar", field, f"{shown(days)} producing days in {month:%Y-%m}, "
                f"which has {length} ({where})")
    return days


def _by_well_month(rows, field, check):
    found = {}
    for index, row in enumerate(rows):
        where = f"{field}[{index}]"
        key = _well(row, where, field), _date(row.month, where, field, month=True)
        if key in found:
            _reject("duplicate_month", field, f"{key[0]} {key[1]:%Y-%m} is repeated in {where}")
        check(row, where)
        found[key] = row
    return found


def theoretical_volumes(
    tests: Iterable[TestRate],
    times: Iterable[ProducingTime],
    *,
    between_tests: Literal["previous", "linear"],
    maximum_test_age_days: int,
) -> tuple[TheoreticalVolume, ...]:
    """Volume of each well and month that the test rates imply, for the declared producing days.

    The rate of each calendar day is that of the last test on or before it
    ("previous"), or a straight line to the next test ("linear"; the last test is
    held after it). The month is its mean daily rate times the producing days, so
    the days off are taken as spread evenly. The uncertainty propagates only the
    relative standard error of each test, taken as independent between tests.
    """
    if not isinstance(between_tests, str) or between_tests not in ("previous", "linear"):
        _reject("invalid_option", "between_tests", f"between_tests must be 'previous' or 'linear', got {shown(between_tests)}")
    if type(maximum_test_age_days) is not int or maximum_test_age_days < 0:
        _reject("invalid_option", "maximum_test_age_days",
                f"maximum_test_age_days must be a nonnegative integer, got {shown(maximum_test_age_days)}")
    by_well: dict[str, dict[date, TestRate]] = {}
    repeated: dict[str, str] = {}
    for index, test in enumerate(_records(tests, TestRate, "tests")):
        where = f"tests[{index}]"
        rows = by_well.setdefault(_well(test, where, "tests"), {})
        _date(test.date, where, "tests")
        _number(test.rate_stb_day, "rate_stb_day", where)
        if test.relative_error is not None:
            if _number(test.relative_error, "relative_error", where) > 1:
                _reject("invalid_value", "relative_error", "relative_error is a fraction of the rate, at most 1 "
                        f"(5 % is 0.05), got {shown(test.relative_error)} in {where}")
        if test.date in rows and rows[test.date] != test:
            repeated.setdefault(test.well, f"{test.well} has two different tests on {test.date} ({where}). Send one")
        rows[test.date] = test
    ordered = {well: sorted(rows.values(), key=lambda test: test.date) for well, rows in by_well.items()}
    wanted = _by_well_month(_records(times, ProducingTime, "times"), "times",
                            lambda row, where: _days(row.days, row.month, where, "times"))
    results = []
    for (well, month), time in sorted(wanted.items()):
        series = ordered.get(well, [])
        dates = [test.date for test in series]
        length = monthrange(month.year, month.month)[1]
        weights = [Fraction(0)] * len(series)
        oldest = 0
        refused = ("conflicting_tests", repeated[well]) if well in repeated else None
        for offset in range(0 if refused else length):
            day = month + timedelta(days=offset)
            last = bisect_right(dates, day) - 1
            if last < 0:
                refused = ("no_prior_test", f"{well} has no test on or before {day}, needed for {month:%Y-%m}")
                break
            age = (day - dates[last]).days
            if between_tests == "linear" and age and last + 1 < len(series):
                gap = (dates[last + 1] - dates[last]).days
                weights[last] += 1 - Fraction(age, gap)
                weights[last + 1] += Fraction(age, gap)
                age = min(age, gap - age)
            else:
                weights[last] += 1
            if age > maximum_test_age_days:
                refused = ("stale_test", f"{well} on {day}: the nearest usable test is {age} days away, "
                           f"above maximum_test_age_days = {maximum_test_age_days}")
                break
            oldest = max(oldest, age)
        if refused:
            results.append(TheoreticalVolume(well, month, time.days, None, None, 0, None, *refused))
            continue
        scale = Fraction(time.days) / length
        used = [(scale * weight * Fraction(test.rate_stb_day), test) for weight, test in zip(weights, series) if weight]
        volume = _float(sum(part for part, _ in used), "volume_stb")
        uncertainty = None
        if all(test.relative_error is not None for _, test in used):
            uncertainty = math.hypot(*(_float(part * Fraction(test.relative_error), "uncertainty_stb")
                                       for part, test in used))
        results.append(TheoreticalVolume(well, month, time.days, volume, uncertainty, len(used), oldest))
    return tuple(results)


def _volume_row(row, where):
    if row.status != "ok":
        return
    _number(row.volume_stb, "volume_stb", where)
    if row.uncertainty_stb is not None:
        _number(row.uncertainty_stb, "uncertainty_stb", where)


def _shares(booked, uncertainties, total, method):
    """Exact allocated volumes. Every argument is a sequence of, or one, Fraction."""
    theoretical = sum(booked)
    imbalance = total - theoretical
    if method == "proportional":
        if not theoretical:
            _reject("zero_theoretical_total", "volumes", "every theoretical volume is zero: there is no proportion to share by")
        return [total * volume / theoretical for volume in booked]
    weight = sum(value * value for value in uncertainties)
    if not weight:
        if imbalance:
            _reject("zero_uncertainty", "volumes", "every uncertainty is zero and the total differs "
                    "from the theoretical sum: no well can take the difference")
        return list(booked)
    return [volume + value * value / weight * imbalance for volume, value in zip(booked, uncertainties)]


def allocate_total(
    volumes: Iterable[TheoreticalVolume],
    *,
    total_stb: float,
    method: Literal["proportional", "by_uncertainty"],
) -> Allocation:
    """Share a measured total of one month between wells.

    "proportional" scales every theoretical volume by one factor. "by_uncertainty"
    gives each well the part of the imbalance in proportion to its squared
    uncertainty. A negative allocated volume is refused, never clipped.
    """
    if not isinstance(method, str) or method not in ("proportional", "by_uncertainty"):
        _reject("invalid_option", "method", f"method must be 'proportional' or 'by_uncertainty', got {shown(method)}")
    total = Fraction(_number(total_stb, "total_stb", "total_stb"))
    rows = _records(volumes, TheoreticalVolume, "volumes")
    found = _by_well_month(rows, "volumes", _volume_row)
    if len({month for _, month in found}) > 1:
        _reject("month_mismatch", "volumes", "a total belongs to one month: send the volumes of that month only")
    rows = [found[key] for key in sorted(found)]
    missing = [f"{row.well} ({row.status})" for row in rows if row.status != "ok"]
    if missing:
        _reject("incomplete_volumes", "volumes", "a total cannot be shared while wells of the "
                f"month have no volume: {', '.join(missing[:10])}. Give them a test, or take their "
                "production off the total and leave them out")
    if method == "by_uncertainty":
        for row in rows:
            if row.uncertainty_stb is None:
                _reject("missing_uncertainty", "volumes", f"{row.well} has no uncertainty_stb, needed by by_uncertainty")
    booked = [Fraction(row.volume_stb) for row in rows]
    uncertainties = [Fraction(row.uncertainty_stb or 0) for row in rows]
    allocated = _shares(booked, uncertainties, total, method)
    for row, value in zip(rows, allocated):
        if value < 0:
            _reject("negative_allocation", "total_stb", f"{row.well} would get a negative volume "
                    f"({_float(value, 'allocated_stb'):.6g} stb): the imbalance is larger than the method can place")
    theoretical = sum(booked)
    return Allocation(
        rows[0].month, method, _float(total, "total_stb"), _float(theoretical, "theoretical_total_stb"),
        _float(total - theoretical, "imbalance_stb"),
        _float(total / theoretical, "factor") if theoretical else None,
        tuple(AllocatedShare(row.well, _float(value, "theoretical_stb"), _float(part, "allocated_stb"),
                             _float(part / total, "share") if total else None)
              for row, value, part in zip(rows, booked, allocated)))


def compare_with_reported(
    volumes: Iterable[TheoreticalVolume],
    reported: Iterable[ReportedVolume],
    *,
    coverage_factor: float,
) -> tuple[VolumeComparison, ...]:
    """Set each theoretical volume beside the reported one. Neither is taken as the truth.

    ratio is reported over theoretical. within_error says whether the difference is
    at most coverage_factor times the theoretical uncertainty. It is None without
    an uncertainty or a reported volume. Reported rows with no theoretical volume
    are not listed.
    """
    factor = Fraction(_number(coverage_factor, "coverage_factor", "coverage_factor", positive=True))
    found = _by_well_month(_records(volumes, TheoreticalVolume, "volumes"), "volumes", _volume_row)
    booked = _by_well_month(_records(reported, ReportedVolume, "reported"), "reported",
                            lambda row, where: _number(row.volume_stb, "volume_stb", where))
    results = []
    for key, row in sorted(found.items()):
        theoretical = None if row.status != "ok" else Fraction(row.volume_stb)
        other = booked.get(key)
        difference = ratio = within = value = None
        if other is not None:
            value = Fraction(other.volume_stb)
        if other is not None and theoretical is not None:
            difference = _float(value - theoretical, "difference_stb")
            if theoretical:
                ratio = _float(value / theoretical, "ratio")
            if row.uncertainty_stb is not None:
                within = abs(value - theoretical) <= factor * Fraction(row.uncertainty_stb)
        results.append(VolumeComparison(*key, None if theoretical is None else _float(theoretical, "theoretical_stb"),
                                        None if value is None else _float(value, "reported_stb"),
                                        difference, ratio, within, row.status))
    return tuple(results)
