"""As-of monthly reports and calendar segments of constant availability."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from itertools import pairwise
from math import isfinite
from typing import Literal

from .._errors import WellkitError
from .._validation import _iterable
from ..production import _availability_fraction
from .decline.arps_monthly import _first, _next


@dataclass(frozen=True)
class MonthlyReport:
    """A released monthly or month-to-date volume and exposure report."""

    month: date
    through: date
    available_on: date
    volume: float | None
    active_days: float | None


@dataclass(frozen=True)
class HistoryRow:
    """Observed normalization and elapsed time in the selected issue window."""

    month: date
    calendar_days: int
    elapsed_days: int
    reported_through: date | None
    available_on: date | None
    volume: float | None
    active_days: float | None
    cumulative_active_days: float | None
    calendar_rate: float | None
    active_rate: float | None
    availability: float | None
    closed: bool
    measured_zero: bool
    missing_volume: bool
    missing_exposure: bool
    incomplete_coverage: bool


@dataclass(frozen=True)
class MonthlyAvailability:
    """Fraction of each calendar day active within the named month."""

    month: date
    fraction: float


@dataclass(frozen=True)
class Interruption:
    """Zero availability from start inclusive to stop exclusive."""

    start: date
    stop: date


@dataclass(frozen=True)
class ForecastClock:
    """Age basis, future operations and explicit productive ages at issue."""

    mode: Literal["calendar", "productive"]
    monthly: Iterable[MonthlyAvailability] | None = None
    interruptions: Iterable[Interruption] | None = None
    primary_active_days: float | None = None
    hydrocarbon_active_days: float | None = None
    water_active_days: float | None = None


def _nonnegative(value, field, code):
    if type(value) in (float, int):
        try:
            number = float(value)
        except OverflowError as exc:
            raise WellkitError(f"{field} exceeds floating-point range",
                               code="numeric_range", field=field) from exc
        if isfinite(number) and number >= 0:
            return abs(number)
    raise WellkitError(f"{field} must be finite and nonnegative", code=code, field=field)


def _months(start, stop):
    while start < stop:
        if (start.year, start.month) == (stop.year, stop.month):
            yield start, stop
            return
        following = _next(start)
        yield start, min(stop, following)
        start = following


def _report_data(report, following):
    if type(report.through) is not date or not report.month < report.through <= following:
        raise WellkitError("report must cover a positive prefix of its month", code="invalid_history")
    if report.available_on < report.through:
        raise WellkitError("release precedes report coverage end", code="invalid_history")
    days = (report.through - report.month).days
    volume = (None if report.volume is None else
              _nonnegative(report.volume, "volume", "invalid_history"))
    active = (None if report.active_days is None else
              _nonnegative(report.active_days, "active_days", "invalid_history"))
    if active is not None and active > days:
        raise WellkitError("active days exceed report coverage", code="conflicting_history")
    if active == 0 and volume is not None and volume > 0:
        raise WellkitError("positive volume with zero active days", code="conflicting_history")
    return days, volume, active


def _divide(value, days):
    result = value / days
    if not isfinite(result) or (result == 0 and value > 0):
        raise WellkitError("normalized rate or fraction outside floating-point range",
                           code="numeric_range")
    return result


def prepare_monthly_history(
    reports: Iterable[MonthlyReport], *, start: date, cutoff: date,
) -> tuple[HistoryRow, ...]:
    """Select reports as of cutoff and normalize over their observed support."""
    _first(start)
    if type(cutoff) is not date or cutoff <= start:
        raise WellkitError("cutoff must be a date after start", code="invalid_history")
    return _history_at_release(reports, start, cutoff, cutoff)


def _reports_at_release(reports, start, stop, as_of):
    latest = {}
    releases = set()
    for report in _iterable(reports, "reports", code="invalid_history"):
        if not isinstance(report, MonthlyReport) or type(report.available_on) is not date:
            raise WellkitError("expected MonthlyReport with a release date", code="invalid_history")
        if report.available_on > as_of:
            continue
        _first(report.month)
        if not start <= report.month < stop:
            continue
        key = report.month, report.available_on
        if key in releases:
            raise WellkitError("duplicate release for the same month", code="conflicting_history")
        releases.add(key)
        previous = latest.get(report.month)
        if previous is None or report.available_on > previous.available_on:
            latest[report.month] = report
    return latest


def _history_at_release(reports, start, stop, as_of):
    latest = _reports_at_release(reports, start, stop, as_of)
    rows = []
    cumulative = Fraction(0)
    for month, end in _months(start, stop):
        report = latest.get(month)
        covered, volume, active = _report_data(report, _next(month)) if report else (0, None, None)
        days = (end - month).days
        complete = covered == days
        if active is None or not complete:
            cumulative = None
        elif cumulative is not None:
            cumulative += Fraction(active)
        rows.append(HistoryRow(
            month=month, calendar_days=days, elapsed_days=(end - start).days,
            reported_through=report.through if report else None,
            available_on=report.available_on if report else None,
            volume=volume, active_days=active,
            cumulative_active_days=None if cumulative is None else float(cumulative),
            calendar_rate=None if volume is None else _divide(volume, covered),
            active_rate=_divide(volume, active) if volume is not None and active else None,
            availability=None if active is None else _divide(active, covered),
            closed=active == 0, measured_zero=volume == 0,
            missing_volume=volume is None, missing_exposure=active is None,
            incomplete_coverage=not complete,
        ))
    return tuple(rows)


def _active_age(value, maximum, field):
    age = _nonnegative(value, field, "invalid_clock_age")
    if age > maximum:
        raise WellkitError(f"{field} exceeds its elapsed calendar age",
                           code="invalid_clock_age", field=field)
    return age


def _availability_segments(clock, start, horizon, uniform):
    """Yield (month, left, right, fraction) with calendar-day offsets."""
    months = dict(_months(start.replace(day=1), horizon))
    monthly, interruptions = clock.monthly, clock.interruptions
    if ((monthly is not None and interruptions is not None)
            or (uniform != 1 and (monthly is not None or interruptions is not None))):
        raise WellkitError("use only one availability scenario", code="invalid_availability")
    if monthly is not None:
        fractions = {}
        for item in _iterable(monthly, "monthly availability", code="invalid_availability"):
            if not isinstance(item, MonthlyAvailability) or type(item.month) is not date:
                raise WellkitError("expected dated MonthlyAvailability", code="invalid_availability")
            if item.month not in months or item.month in fractions:
                raise WellkitError("monthly availability must uniquely cover forecast months",
                                   code="invalid_availability")
            fractions[item.month] = _availability_fraction(item.fraction)
        if fractions.keys() != months.keys():
            raise WellkitError("missing availability for a forecast month", code="invalid_availability")
        for month, end in months.items():
            yield month, (max(month, start) - start).days, (end - start).days, fractions[month]
        return
    if interruptions is None:
        for month, end in months.items():
            yield month, (max(month, start) - start).days, (end - start).days, uniform
        return

    outages = list(_iterable(interruptions, "interruptions", code="invalid_interruption"))
    for item in outages:
        if (not isinstance(item, Interruption) or type(item.start) is not date
                or type(item.stop) is not date or not start <= item.start < item.stop <= horizon):
            raise WellkitError("interruption must be a positive dated interval inside the forecast",
                               code="invalid_interruption")
    outages.sort(key=lambda item: item.start)
    if any(left.stop > right.start for left, right in pairwise(outages)):
        raise WellkitError("interruptions must not overlap", code="invalid_interruption")
    remaining = iter(outages)
    outage = next(remaining, None)
    for month, end in months.items():
        cursor = max(month, start)
        while outage is not None and outage.start < end:
            if cursor < outage.start:
                yield month, (cursor - start).days, (outage.start - start).days, 1.0
                cursor = outage.start
            stop = min(outage.stop, end)
            yield month, (cursor - start).days, (stop - start).days, 0.0
            cursor = stop
            if cursor < outage.stop:
                break
            outage = next(remaining, None)
        if cursor < end:
            yield month, (cursor - start).days, (end - start).days, 1.0
