"""Explicit Gregorian date periods; no inferred observations or time zones."""
from ..._boundary import plain_number
from ..._validation import _iterable, _pairs, shown
from ._error import SeriesError, refused
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite

__all__ = ["Period", "PeriodGroup", "CalendarDifference", "ElapsedTime",
           "AverageDailyRate", "group_observations", "shift_date", "difference_dates",
           "elapsed_time", "average_daily_rate"]


def _date(value):
    if type(value) is not date:
        raise refused("date_required", value, "a datetime.date without time")
    return value


@dataclass(frozen=True)
class Period:
    """Positive half-open interval [start, stop)."""
    start: date
    stop: date

    def __post_init__(self):
        _date(self.start)
        _date(self.stop)
        if self.stop <= self.start:
            raise SeriesError("invalid_period", f"invalid_period: stop {self.stop} must be after start {self.start}")

    @property
    def days(self):
        return (self.stop - self.start).days


@dataclass(frozen=True)
class PeriodGroup:
    period: Period
    observations: tuple[tuple[date, object], ...]


def group_observations(observations, *, periods):
    """Group (date, value) pairs in ordered, disjoint explicit periods.

    Empty periods remain empty. Values are opaque and never summed. Repeated
    dates retain input order. Every supplied observation must belong to a period.
    """
    periods = tuple(_iterable(periods, "periods", code="invalid_iterable"))
    for i, period in enumerate(periods):
        if not isinstance(period, Period):
            raise SeriesError("period_required", f"period_required: periods[{i}] is {shown(period)}. Expected a Period")
        if i and periods[i - 1].stop > period.start:
            raise SeriesError("unordered_or_overlapping_periods", f"unordered_or_overlapping_periods: periods[{i}] "
                              f"starts {period.start}, before {periods[i - 1].stop}")
    rows = []
    for at, value in _pairs(observations, "observations", code="invalid_pairs"):
        if type(at) is not date:
            raise SeriesError("date_required", f"date_required: observations[{len(rows)}] has {shown(at)}. "
                              "Expected a datetime.date without time")
        rows.append((at, plain_number(value)))
    rows.sort(key=lambda row: row[0])
    grouped = [[] for _ in periods]
    index = 0
    for at, value in rows:
        while index < len(periods) and at >= periods[index].stop:
            index += 1
        if index == len(periods) or at < periods[index].start:
            raise SeriesError("observation_outside_periods", f"observation_outside_periods: no period covers {at}")
        grouped[index].append((at, value))
    return tuple(PeriodGroup(p, tuple(rows)) for p, rows in zip(periods, grouped))


def shift_date(at: date, *, months: int = 0, days: int = 0,
               month_end: str) -> date:
    """Shift months first, then days; month_end must be 'clip' or 'raise'.

    Clip only an unavailable day to the target month's last day. A source
    month-end is not otherwise sticky. Overflow is a ValueError.
    """
    _date(at)
    if type(months) is not int or type(days) is not int:
        raise SeriesError("integer_offset_required")
    if month_end not in ("clip", "raise"):
        raise SeriesError("invalid_month_end_policy")
    year, month0 = divmod((at.year - 1) * 12 + at.month - 1 + months, 12)
    year += 1
    if not 1 <= year <= 9999:
        raise SeriesError("date_out_of_range")
    last = monthrange(year, month0 + 1)[1]
    if at.day > last and month_end == "raise":
        raise SeriesError("day_unavailable")
    try:
        return date(year, month0 + 1, min(at.day, last)) + timedelta(days=days)
    except OverflowError as exc:
        raise SeriesError("date_out_of_range") from exc


@dataclass(frozen=True)
class CalendarDifference:
    months: int
    days: int


def difference_dates(start: date, stop: date, *, month_end: str) -> CalendarDifference:
    """Directed whole months then residual days, reconstructing stop exactly.

    Months are shifted directly from start, not iteratively. With 'raise', an
    unavailable candidate day rejects the difference, just as shift_date does.
    """
    _date(start)
    _date(stop)
    months = (stop.year - start.year) * 12 + stop.month - start.month
    candidate = shift_date(start, months=months, month_end=month_end)
    if stop >= start and candidate > stop:
        months -= 1
    elif stop < start and candidate < stop:
        months += 1
    candidate = shift_date(start, months=months, month_end=month_end)
    return CalendarDifference(months, (stop - candidate).days)


@dataclass(frozen=True)
class ElapsedTime:
    days: int
    months: float


def elapsed_time(start: date, stop: date) -> ElapsedTime:
    """Signed days and anniversary-based fractional months, without gap removal.

    Orient from the earlier date; clip monthly anniversaries directly from it.
    Fraction = residual days / days between surrounding anniversaries.
    """
    _date(start)
    _date(stop)
    lo, hi = sorted((start, stop))
    diff = difference_dates(lo, hi, month_end="clip")
    months = float(diff.months)
    if diff.days:
        before = shift_date(lo, months=diff.months, month_end="clip")
        # Only the length is needed; avoid requiring year 10000 at date.max.
        target_index = (lo.month - 1 + diff.months + 1)
        year = lo.year + target_index // 12
        month = target_index % 12 + 1
        next_day = min(lo.day, monthrange(year, month)[1])
        if year <= 9999:
            length = (date(year, month, next_day) - before).days
        else:
            length = (date.max - before).days + next_day
        months += diff.days / length
    sign = 1 if stop >= start else -1
    return ElapsedTime((stop - start).days, sign * months)


@dataclass(frozen=True)
class AverageDailyRate:
    period: Period
    volume: float
    volume_unit: str
    calendar_days: int
    average_rate: float
    rate_unit: str


def average_daily_rate(volume: float, *, period: Period,
                       volume_unit: str) -> AverageDailyRate:
    """Average a nonnegative measured volume over all calendar days of period."""
    if not isinstance(period, Period):
        raise SeriesError("period_required")
    if not isinstance(volume_unit, str) or not volume_unit.strip():
        raise SeriesError("volume_unit_required")
    if type(volume) not in (int, float):
        raise refused("invalid_volume", volume, "a finite number of 0 or more")
    try:
        value = float(volume)
    except OverflowError as exc:
        raise refused("invalid_volume", volume, "a number within float range") from exc
    if not isfinite(value) or value < 0:
        raise refused("invalid_volume", volume, "a finite number of 0 or more")
    return AverageDailyRate(period, value, volume_unit, period.days,
                            value / period.days, volume_unit + "/day")
