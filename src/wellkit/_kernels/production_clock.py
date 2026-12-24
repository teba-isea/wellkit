"""As-of production reports and calendar segments of constant availability."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from itertools import pairwise
from math import isfinite
from typing import Literal, TypedDict

from .._errors import WellkitError, _naming
from .._validation import _iterable, shown, why_excluded
from ..production import _availability_fraction
from .decline.arps_monthly import _next
from .series.calendar import Period


@dataclass(frozen=True)
class MonthlyReport:
    """A released monthly or month-to-date volume and exposure report."""

    month: date
    through: date
    available_on: date
    volume: float | None
    active_days: float | None


@dataclass(frozen=True)
class MonthlyHistoryRow:
    """Observed volume in the supplied unit, rates in that unit per day, and ages in days."""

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
    restart: bool

    @property
    def calendar_age_days(self) -> float:
        return _calendar_midpoint(self)

    @property
    def productive_age_days(self) -> float | None:
        return _productive_midpoint(self)

    @property
    def exclusion(self) -> str | None:
        return _exclusion(self)


@dataclass(frozen=True)
class IntervalReport:
    """Released volume in the supplied volume unit and exposure in days for one period."""

    start: date
    stop: date
    available_on: date
    volume: float | None
    active_days: float | None


@dataclass(frozen=True)
class IntervalHistoryRow:
    """Observed volume in the supplied unit, rates in that unit per day, and ages in days."""

    period: Period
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

    @property
    def calendar_days(self) -> int:
        return self.period.days

    @property
    def calendar_age_days(self) -> float:
        return _calendar_midpoint(self)

    @property
    def productive_age_days(self) -> float | None:
        return _productive_midpoint(self)

    @property
    def exclusion(self) -> str | None:
        return _exclusion(self)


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
    """A declared scenario of future operation for the continuous forecasts.

    ``monthly`` gives the fraction of each day on, one value per forecast month, or
    ``interruptions`` the dates off; give at most one. With ``mode="calendar"`` the curves age
    every day, on or off. With ``"productive"`` they age only while on, from the productive ages
    you give, in days: ``primary_active_days`` from the primary curve's anchor or schedule start.
    ``hydrocarbon_active_days`` and ``water_active_days`` are ages of a ``PowerRatio``;
    leave them None with constant ratios. The clock does not predict downtime or
    model restarts, and the forecast result does not record it.
    """

    mode: Literal["calendar", "productive"]
    monthly: tuple[MonthlyAvailability, ...] | None = None
    interruptions: tuple[Interruption, ...] | None = None
    primary_active_days: float | None = None
    hydrocarbon_active_days: float | None = None
    water_active_days: float | None = None

    def __post_init__(self):
        # Any iterable is accepted. Keeping a tuple lets a clock be reused and serialized.
        for name in ("monthly", "interruptions"):
            value = getattr(self, name)
            if isinstance(value, Iterable):
                object.__setattr__(self, name, tuple(value))


def _nonnegative(value, field, code):
    if type(value) in (float, int):
        try:
            number = float(value)
        except OverflowError as exc:
            raise WellkitError(f"{field} exceeds floating-point range",
                               code="numeric_range", field=field) from exc
        if isfinite(number) and number >= 0:
            return abs(number)
    raise WellkitError(f"{field} must be finite and >= 0, got {value!r}", code=code, field=field)


def _months(start, stop):
    while start < stop:
        if (start.year, start.month) == (stop.year, stop.month):
            yield start, stop
            return
        following = _next(start)
        yield start, min(stop, following)
        start = following


def _monthly_through(report, following):
    if type(report.through) is not date or not report.month < report.through <= following:
        raise WellkitError(f"report for month {report.month} needs a through date after it and no later "
                           f"than {following}, got {shown(report.through)}",
                           code="invalid_history", field="through")
    return report.through


def _report_data(report, following):
    with _naming(report.month):
        return _covered_report_data(report, report.month, _monthly_through(report, following))


def _covered_report_data(report, start, through):
    if report.available_on < through:
        raise WellkitError(f"release {report.available_on} precedes report coverage end {through}",
                           code="invalid_history", field="available_on")
    days = (through - start).days
    volume = (None if report.volume is None else
              _nonnegative(report.volume, "volume", "invalid_history"))
    active = (None if report.active_days is None else
              _nonnegative(report.active_days, "active_days", "invalid_history"))
    if active is not None and active > days:
        raise WellkitError(f"active days {active} exceed report coverage of {days} days",
                           code="conflicting_history", field="active_days")
    if active == 0 and volume is not None and volume > 0:
        raise WellkitError(f"volume must be zero with zero active days, got {volume}",
                           code="conflicting_history", field="volume")
    return days, volume, active


def _divide(value, days):
    result = value / days
    if not isfinite(result) or (result == 0 and value > 0):
        raise WellkitError("normalized rate or fraction outside floating-point range",
                           code="numeric_range")
    return result


def _release_limit(as_of, cutoff, name="cutoff"):
    """The last release date to use: ``as_of``, or ``cutoff`` without one."""
    if as_of is None:
        return cutoff
    if type(as_of) is not date or as_of < cutoff:
        raise WellkitError(f"as_of must be a date on or after {name} {cutoff}, got {shown(as_of)}",
                           code="invalid_history", field="as_of")
    return as_of


def _why_too_few(exclusions, reports, limit):
    """How many observations a fit left out, why, and which of them a later ``as_of`` would bring back.

    ``exclusions`` are (month or period, reason) pairs, and ``reports`` a sequence.
    """
    absent = {getattr(row, "start", row) for row, reason in exclusions if reason == "missing_report"}
    late = {getattr(report, "month", None) or report.start for report in reports if report.available_on > limit}
    text = why_excluded(exclusions)
    if found := len(absent & late):
        text += f". {found} of them {'has a report' if found == 1 else 'have reports'} released after {limit}: " \
                "as_of sets the last release date to use"
    return text


def _refuse_report(report, index, kind):
    problem = (f"{shown(report)} is not one" if not isinstance(report, kind) else
               f"its available_on is {shown(report.available_on)}")
    raise WellkitError(f"expected {kind.__name__} with a release date, but in reports[{index}] {problem}",
                       code="invalid_history", field="reports" if kind is MonthlyReport else None)


def _reports_at_release(reports, start, stop, as_of):
    latest = {}
    releases = set()
    for index, report in enumerate(_iterable(reports, "reports", code="invalid_history")):
        if not isinstance(report, MonthlyReport) or type(report.available_on) is not date:
            _refuse_report(report, index, MonthlyReport)
        if report.available_on > as_of:
            continue
        month = report.month
        if type(month) is not date or month.day != 1:
            raise WellkitError(f"report month must be the first day of a month, got {shown(month)} in reports[{index}]",
                               code="invalid_history", field="month")
        if not start <= month < stop:
            continue
        key = month, report.available_on
        if key in releases:
            raise WellkitError(
                f"duplicate release on {report.available_on} for month {month}. "
                "At most one release per date is allowed for a month",
                code="conflicting_history", field="available_on",
            )
        releases.add(key)
        previous = latest.get(month)
        if previous is None or report.available_on > previous.available_on:
            latest[month] = report
    return latest


def prepare_monthly_history(
    reports: Iterable[MonthlyReport], *, start: date, cutoff: date, as_of: date | None = None,
) -> tuple[MonthlyHistoryRow, ...]:
    """Normalize the months of [start, cutoff) using releases through as_of (default cutoff)."""
    if type(start) is not date or type(cutoff) is not date or cutoff <= start:
        raise WellkitError(f"history needs dates with start < cutoff, got {shown(start)} and {shown(cutoff)}",
                           code="invalid_history")
    if start.day != 1:
        raise WellkitError(f"start must be the first day of a month, got {start}",
                           code="invalid_history", field="start")
    as_of = _release_limit(as_of, cutoff)
    if as_of > cutoff and cutoff.day != 1:
        raise WellkitError(f"cutoff must be the first day of a month when as_of is later, got {cutoff}",
                           code="invalid_history", field="cutoff")

    latest = _reports_at_release(reports, start, cutoff, as_of)

    def selected_month(month):
        report = latest.get(month)
        if report is None:
            return None
        return report, _monthly_through(report, _next(month))

    rows = []
    seen_eligible = gap = False
    for left, right, values in _history_rows(_months(start, cutoff), start, selected_month):
        row = MonthlyHistoryRow(month=left, calendar_days=(right - left).days, restart=False, **values)
        eligible = row.exclusion is None
        if eligible and gap and seen_eligible:
            row = replace(row, restart=True)
        gap = not eligible
        seen_eligible |= eligible
        rows.append(row)
    return tuple(rows)


def prepare_interval_history(
    reports: Iterable[IntervalReport], *, periods: Iterable[Period], start: date, cutoff: date,
    as_of: date | None = None,
) -> tuple[IntervalHistoryRow, ...]:
    """Normalize a declared partition of [start, cutoff) using releases through as_of (default cutoff)."""
    if type(start) is not date or type(cutoff) is not date or cutoff <= start:
        raise WellkitError(f"history needs dates with start < cutoff, got {start!r} and {cutoff!r}",
                           code="invalid_history")
    as_of = _release_limit(as_of, cutoff)
    grid = {}
    cursor = start
    for index, period in enumerate(_iterable(periods, "periods", code="invalid_history")):
        if not isinstance(period, Period):
            raise WellkitError(f"expected a declared Period, got {shown(period)} in periods[{index}]",
                               code="invalid_history")
        if period.start < cursor:
            raise WellkitError(f"periods cannot overlap or precede start, expected {cursor}, got {period.start}",
                               code="invalid_history", field="periods")
        if period.start > cursor:
            raise WellkitError(f"periods leave undeclared time from {cursor} to {period.start}",
                               code="invalid_history", field="periods")
        grid[period.start] = period
        cursor = period.stop
    if cursor < cutoff:
        raise WellkitError(f"periods leave undeclared time from {cursor} to cutoff {cutoff}",
                           code="invalid_history", field="periods")
    if cursor > cutoff:
        raise WellkitError(f"declared periods end at {cursor}, beyond cutoff {cutoff}",
                           code="invalid_history", field="periods")

    latest = {}
    releases = set()
    for index, report in enumerate(_iterable(reports, "reports", code="invalid_history")):
        if not isinstance(report, IntervalReport) or type(report.available_on) is not date:
            _refuse_report(report, index, IntervalReport)
        if report.available_on > as_of:
            continue
        if type(report.start) is not date or type(report.stop) is not date or report.start >= report.stop:
            raise WellkitError(f"report requires dates with start < stop, got {report.start!r} and {report.stop!r} "
                               f"in reports[{index}]",
                               code="invalid_history", field="reports")
        if report.stop <= start or report.start >= cutoff:
            continue
        period = grid.get(report.start)
        if period is None or period.stop != report.stop:
            raise WellkitError(f"report [{report.start}, {report.stop}) must match one declared period exactly",
                               code="invalid_history", field="reports")
        key = report.start, report.available_on
        if key in releases:
            raise WellkitError(
                f"duplicate release on {report.available_on} for [{report.start}, {report.stop}). "
                "At most one release per date is allowed for a period",
                code="conflicting_history", field="available_on",
            )
        releases.add(key)
        previous = latest.get(report.start)
        if previous is None or report.available_on > previous[0].available_on:
            latest[report.start] = report, report.stop

    edges = ((period.start, period.stop) for period in grid.values())
    return tuple(IntervalHistoryRow(period=grid[left], **values)
                 for left, _, values in _history_rows(edges, start, latest.get, key="period from"))


class _HistoryFields(TypedDict):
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


def _history_rows(edges, start, selected_report, *, key="month"):
    cumulative = Fraction(0)
    for left, end in edges:
        selected = selected_report(left)
        report, through = selected if selected else (None, None)
        with _naming(left, key):
            covered, volume, active = _covered_report_data(report, left, through) if selected else (0, None, None)
            calendar_rate = None if volume is None else _divide(volume, covered)
            active_rate = _divide(volume, active) if volume is not None and active else None
            availability = None if active is None else _divide(active, covered)
        days = (end - left).days
        complete = covered == days
        if active is None or not complete:
            cumulative = None
        elif cumulative is not None:
            cumulative += Fraction(active)
        yield left, end, _HistoryFields(
            elapsed_days=(end - start).days, reported_through=through,
            available_on=report.available_on if report else None,
            volume=volume, active_days=active,
            cumulative_active_days=None if cumulative is None else float(cumulative),
            calendar_rate=calendar_rate, active_rate=active_rate, availability=availability,
            closed=active == 0, measured_zero=volume == 0,
            missing_volume=volume is None, missing_exposure=active is None,
            incomplete_coverage=not complete,
        )


def _calendar_midpoint(row):
    return row.elapsed_days - row.calendar_days / 2


def _productive_midpoint(row):
    cumulative = row.cumulative_active_days
    return None if cumulative is None else cumulative - row.active_days / 2


def _exclusion(row):
    if row.reported_through is None:
        return "missing_report"
    if row.closed:
        return "closed"
    if row.measured_zero:
        return "measured_zero"
    if row.incomplete_coverage:
        return "incomplete_coverage"
    if row.missing_volume:
        return "missing_volume"
    if row.missing_exposure:
        return "missing_exposure"
    return None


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
                raise WellkitError(f"monthly availability must uniquely cover forecast months, got {item.month}",
                                   code="invalid_availability")
            with _naming(item.month):
                fractions[item.month] = _availability_fraction(item.fraction)
        if fractions.keys() != months.keys():
            missing = min(months.keys() - fractions.keys())
            raise WellkitError(f"missing availability for forecast month {missing}",
                               code="invalid_availability")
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
