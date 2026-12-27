"""What was measured after a job on a well, against a baseline fixed at the job date.

``job_outcome`` fixes the baseline, carries it over a review window after the job and reports the
measured gain, downtime, the oil of the days that were measured and the other dated changes known. ``monthly_rate`` turns one month of volumes into a record. When the data do not
allow an answer the result says ``not_known_yet`` and what is missing; a blank is never read as
zero. Field units, oil and liquid in stock-tank barrels per day, liquid without any injected diluent.

The result gives no range and no verdict, and does not say what caused the gain: on public data a
gain could not be told from the noise of wells without any job often enough to be useful
(specs/job-outcome.md). Who signed the job concludes.
"""
from bisect import bisect_left
from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from math import exp, fsum, isfinite
from statistics import median
from typing import Literal, NamedTuple

from ._boundary import public as _public
from .decline import MonthlyVolume
from ._errors import WellkitError
from ._validation import _date, _iterable, _number, _rejection, shown
from .production import forecast_monthly_with_fallback

__stability__ = "stable"

__all__ = ["JobRate", "JobEvent", "JobOutcome", "job_outcome", "monthly_rate"]

RateBasis = Literal["producing_day", "calendar_day"]
BaselineMethod = Literal["forecast", "level"]

_EVENT_GUARD_DAYS = 30          # changes this long before the job are named too
_STOPPED_AFTER_DAYS = 62        # no producing record this close to the job: the well was stopped
_FEWEST_BEFORE = 6
_FEWEST_AFTER_DAY_RECORDS = 2
_FEWEST_DAYS_AFTER = 7
_FEWEST_FIELD_WELLS = 5
_SHORTEST_BASELINE_DAYS = 30
_HISTORY_DAYS = 365             # records before the job that must show a producing well
_LEVEL_DAYS = 182
_ANNUAL_CHANGE = -0.08935584246798628     # established leases, as in production
_MISSING = {
    "oil_rates_before_job": f"at least {_FEWEST_BEFORE} oil rates above 0 before the job",
    "longer_baseline": f"oil rates spread over at least {_SHORTEST_BASELINE_DAYS} days before the job",
    "production_before_job": "a producing well just before the job (it was stopped, or there is no "
                             f"record in the {_STOPPED_AFTER_DAYS} days before it)",
    "oil_rates_after_job": "oil rates after the job inside the review window "
                           f"(at least {_FEWEST_AFTER_DAY_RECORDS} days or tests, or one full month)",
    "days_after_job": f"at least {_FEWEST_DAYS_AFTER} days of data after the job",
    "review_window_end": "the end of the review window",
    "hours_on_before_job": "hours on (uptime_fraction) of records before the job ({before} without them)",
    "hours_on_after_job": "hours on (uptime_fraction) of records after the job ({after} without them)",
    "forecastable_history": "a monthly history that the library's forecast accepts",
    "event_list": "the list of other dated changes, so other changes are not known "
                  "(an empty list says there were none)",
}


@dataclass(frozen=True, kw_only=True)
class JobRate:
    """The rates of one day, test or month of a well.

    ``period="day"`` is a daily record or a test on ``date``; ``"month"`` is a month, ``date`` its
    first day. Rates are per producing day under ``rate_basis="producing_day"`` and per calendar
    day under ``"calendar_day"``. ``uptime_fraction`` is the share of the day or month the well
    produced, 0 for a day fully down and None when not recorded. A rate of None is blank; with
    ``uptime_fraction=0`` the rates are not read on the producing-day basis.
    """

    date: date
    oil_rate_stb_day: float | None
    liquid_rate_stb_day: float | None = None
    uptime_fraction: float | None = None
    period: Literal["day", "month"] = "day"

    def __post_init__(self):
        _date(self.date, "date")
        for name, code in (("oil_rate_stb_day", "invalid_rate"), ("liquid_rate_stb_day", "invalid_rate")):
            value = getattr(self, name)
            if value is not None:
                _number(value, code, name, "STB/d", minimum=0, maximum=1e9)
        if self.uptime_fraction is not None:
            _number(self.uptime_fraction, "invalid_fraction", "uptime_fraction", "fraction",
                    minimum=0, maximum=1)
        if self.period not in ("day", "month"):
            raise _rejection("invalid_option", "period",
                             f"period must be 'day' or 'month', got {shown(self.period)}")
        if self.period == "month" and self.date.day != 1:
            raise _rejection("invalid_date", "date",
                             f"date of a month must be its first day, got {self.date}")


@dataclass(frozen=True, kw_only=True)
class JobEvent:
    """Another dated change of the well. ``end_date`` None: a change on ``date``, or no end reported."""

    date: date
    kind: str
    end_date: date | None = None

    def __post_init__(self):
        _date(self.date, "date")
        if type(self.kind) is not str or not self.kind.strip():
            raise _rejection("invalid_events", "kind", f"kind must be a text, got {shown(self.kind)}")
        if self.end_date is not None and _date(self.end_date, "end_date") < self.date:
            raise _rejection("invalid_date", "end_date",
                             f"end_date {self.end_date} is before date {self.date}")


@dataclass(frozen=True, kw_only=True)
class JobOutcome:
    """What was measured after a job, over ``window_start`` to ``window_end``.

    ``status`` is ``"known"`` when there is a rate gain and ``"not_known_yet"`` otherwise;
    ``missing`` names everything that could not be answered and ``reason`` says it in words.
    The baseline and actual rates are means over the records after the job, weighted by the time
    each stands for; ``gain_oil_rate_stb_day`` is their difference. ``baseline_method`` is
    ``"forecast"`` (monthly data) or ``"level"`` (days and tests). ``field_ratio`` is what the
    ``field_wells`` other wells made against their own baselines in the same window, by which the
    baseline was multiplied, or None.

    ``measured_days`` of the window have a measured oil rate and time on, or were fully down with no
    oil reported; ``unmeasured_days`` are the rest of ``review_days``. ``measured_gain_oil_bbl`` is the
    oil above the baseline well over the measured days only, downtime included: nothing is assumed
    of the unmeasured ones, and a spot test stands for its own day only. It is computed record by
    record and summed, as ``measured_gain_from_rate_bbl`` (the rate change over the time
    on) plus ``measured_gain_from_uptime_bbl`` (the change of time on at the baseline rate); on
    the calendar-day basis downtime cannot be told apart and the last two are None.

    ``uptime_before`` and ``uptime_after`` are means over the records that state the time on:
    ``records_without_hours_before`` and ``records_without_hours_after`` count those that do not.
    On the producing-day basis any of them puts ``hours_on_before_job`` or ``hours_on_after_job``
    in ``missing``; what can still be measured is given.

    There is no verdict: ``diagnostics`` always holds ``no_verdict_no_range_passed_its_test``.
    ``other_events`` names the other known changes in the dates, empty when the list given holds
    none, and is None when no list was given: other changes are then not known.
    """

    status: Literal["known", "not_known_yet"]
    missing: tuple[str, ...]
    reason: str | None
    rate_basis: RateBasis
    window_start: date
    window_end: date
    records_before: int
    records_after: int
    baseline_method: BaselineMethod
    field_ratio: float | None
    field_wells: int
    baseline_oil_rate_stb_day: float | None
    actual_oil_rate_stb_day: float | None
    gain_oil_rate_stb_day: float | None
    gain_liquid_rate_stb_day: float | None
    uptime_before: float | None
    uptime_after: float | None
    records_without_hours_before: int
    records_without_hours_after: int
    measured_days: int | None
    unmeasured_days: int | None
    measured_gain_oil_bbl: float | None
    measured_gain_from_rate_bbl: float | None
    measured_gain_from_uptime_bbl: float | None
    other_events: tuple[JobEvent, ...] | None
    diagnostics: tuple[str, ...]


def monthly_rate(month: date, *, oil_stb: float | None, water_stb: float | None = None,
                 producing_days: float | None = None,
                 rate_basis: RateBasis = "producing_day") -> JobRate:
    """One month of volumes as a ``JobRate`` with ``period="month"``.

    On the producing-day basis the rates are volume over ``producing_days`` and are blank when the
    days are blank or 0. On the calendar-day basis they are volume over the days of the month.
    ``water_stb`` blank leaves the liquid rate blank. Oil above 0 with 0 producing days is a
    contradiction: the time on is then not known.
    """
    basis = _basis(rate_basis)
    if _date(month, "month").day != 1:
        raise _rejection("invalid_date", "month", f"month must be the first day of a month, got {month}")
    length = monthrange(month.year, month.month)[1]
    oil = None if oil_stb is None else _number(oil_stb, "invalid_volume", "oil_stb", "stb",
                                               minimum=0, maximum=1e10)
    water = None if water_stb is None else _number(water_stb, "invalid_volume", "water_stb", "stb",
                                                   minimum=0, maximum=1e10)
    days = None if producing_days is None else _number(
        producing_days, "invalid_producing_days", "producing_days", "days", minimum=0,
        maximum=length)
    divisor = length if basis == "calendar_day" else days or None
    uptime = None if days is None or (days == 0 and oil) else days / length
    return JobRate(
        date=month, period="month", uptime_fraction=uptime,
        oil_rate_stb_day=None if oil is None or divisor is None else oil / divisor,
        liquid_rate_stb_day=None if oil is None or water is None or divisor is None
        else (oil + water) / divisor)


def _basis(value) -> str:
    if value not in ("producing_day", "calendar_day"):
        raise _rejection("invalid_option", "rate_basis",
                         f"rate_basis must be 'producing_day' or 'calendar_day', got {shown(value)}")
    return value


def _records(values, name: str, kind: type, code: str) -> tuple:
    rows = tuple(_iterable(values, name, code=code))
    for index, row in enumerate(rows):
        if type(row) is not kind:
            raise _rejection(code, name, f"{name}[{index}] must be a {kind.__name__}")
    return rows


def _first(row: JobRate) -> date:
    return row.date


def _last(row: JobRate) -> date:
    if row.period == "day":
        return row.date
    return row.date.replace(day=monthrange(row.date.year, row.date.month)[1])


def _length(row: JobRate) -> int:
    return (_last(row) - _first(row)).days + 1


def _day_number(row: JobRate, origin: date) -> float:
    return (row.date - origin).days + (_length(row) - 1) / 2.0


def _weight(row: JobRate, basis: str) -> float:
    """The producing time a record stands for, or its calendar time when that is not known."""
    if basis == "producing_day" and row.uptime_fraction is not None:
        return _length(row) * row.uptime_fraction
    return float(_length(row))


def _has_rate(row: JobRate, basis: str) -> bool:
    return row.oil_rate_stb_day is not None and not (
        basis == "producing_day" and row.uptime_fraction == 0)


def _mean(values: list[float], weights: list[float]) -> float:
    return fsum(v * w for v, w in zip(values, weights)) / fsum(weights)


def _uptime(rows: list[JobRate]) -> float | None:
    """The share of time on over the records that state it, or None when none does."""
    rows = [row for row in rows if row.uptime_fraction is not None]
    if not rows:
        return None
    return _mean([row.uptime_fraction for row in rows], [float(_length(row)) for row in rows])


def _producing_just_before(rows: list[JobRate], job_date: date, basis: str) -> bool:
    """Whether the latest record before the job shows oil, close enough to it."""
    said = [row for row in rows if row.oil_rate_stb_day is not None or row.uptime_fraction == 0]
    if not said:
        return False
    latest = said[-1]
    return (latest.uptime_fraction != 0 and (latest.oil_rate_stb_day or 0) > 0
            and (job_date - _last(latest)).days <= _STOPPED_AFTER_DAYS)


def _add_months(day: date, count: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + count, 12)
    return date(year, month + 1, 1)


class _Estimate(NamedTuple):
    """The window of one job date: what is missing, or the baseline, the real rate and the scale."""

    missing: tuple
    before: list
    after: list
    fitted: list
    rated: list
    weights: list
    base: list | None      # baseline rate of each rated record
    baseline: float | None
    actual: float | None
    known: list = []             # records after the job whose oil volume is measured
    known_base: list = []        # baseline rate of each


def _estimate(rows: list, *, job_date: date, end: date, stop: date, as_of: date, basis: str,
              period: str, method: str) -> _Estimate:
    """``rows`` in date order. Nothing from ``job_date`` on enters the baseline."""
    low = bisect_left(rows, job_date - timedelta(days=_HISTORY_DAYS), key=_first)
    cut = bisect_left(rows, job_date, key=_first)
    before = [row for row in rows[low:cut] if _last(row) < job_date and _last(row) <= as_of]
    until = min(stop, as_of)
    after = [row for row in rows[bisect_left(rows, end + timedelta(days=1), key=_first):]
             if _last(row) <= until]
    fitted = [row for row in before if _has_rate(row, basis) and row.oil_rate_stb_day > 0]
    rated = [row for row in after if _has_rate(row, basis)]
    missing = []
    if as_of < stop:
        missing.append("review_window_end")
    if not _producing_just_before(before, job_date, basis):
        missing.append("production_before_job")
    if len(fitted) < _FEWEST_BEFORE:
        missing.append("oil_rates_before_job")
    elif (_last(fitted[-1]) - fitted[0].date).days < _SHORTEST_BASELINE_DAYS:
        missing.append("longer_baseline")
    if not rated or (period == "day" and len(rated) < _FEWEST_AFTER_DAY_RECORDS):
        missing.append("oil_rates_after_job")
    elif (_last(rated[-1]) - end).days < _FEWEST_DAYS_AFTER:
        missing.append("days_after_job")
    nothing = _Estimate(tuple(missing), before, after, fitted, rated, [], None, None, None)
    if missing:
        return nothing
    known = [row for row in after if _volume_known(row, basis)]
    needed = [row for row in after if _has_rate(row, basis) or _volume_known(row, basis)]
    rates = (_forecast_rates(rows[:cut], job_date, needed, basis) if method == "forecast"
             else _level_rates(fitted, job_date, needed))
    if rates is None:
        return nothing._replace(missing=("forecastable_history",))
    of_date = {row.date: rate for row, rate in zip(needed, rates)}
    base = [of_date[row.date] for row in rated]
    weights = [_weight(row, basis) for row in rated]
    if not fsum(weights) > 0:
        return nothing._replace(missing=("oil_rates_after_job",))
    return _Estimate((), before, after, fitted, rated, weights, base, _mean(base, weights),
                     _mean([row.oil_rate_stb_day for row in rated], weights),
                     known, [of_date[row.date] for row in known])


def _level_rates(fitted: list, job_date: date, rated: list) -> list:
    """The median recent rate, declining as established leases do."""
    recent = [row for row in fitted if (job_date - _last(row)).days <= _LEVEL_DAYS] or fitted[-3:]
    level = median(row.oil_rate_stb_day for row in recent)
    at = median(_day_number(row, job_date) for row in recent)
    return [level * exp(_ANNUAL_CHANGE * (_day_number(row, job_date) - at) / 365.25) for row in rated]


def _forecast_rates(history: list, job_date: date, rated: list, basis: str) -> list | None:
    """The library's recommended monthly forecast, made at the month end before the job."""
    month = job_date.replace(day=1)
    volumes = [MonthlyVolume(row.date, row.oil_rate_stb_day * _length(row))
               for row in history if _last(row) < month and _has_rate(row, basis)]
    ahead = (rated[-1].date.year - month.year) * 12 + rated[-1].date.month - month.month + 1
    try:
        result = forecast_monthly_with_fallback(volumes, as_of=month - timedelta(days=1), months=ahead)
    except (WellkitError, OverflowError):
        return None
    forecast = {row.month_end: row.volume_bbl for row in result.forecast}
    rates = [forecast[_last(row)] / _length(row) for row in rated]
    return rates if all(rate > 0 for rate in rates) else None


def _series(values, name: str, as_of: date) -> list:
    """One well's records up to ``as_of`` in date order, one period and one record a date.

    Records that end after ``as_of`` are dropped before anything is checked between them, so data
    added later never changes or refuses an earlier answer.
    """
    given = _records(values, name, JobRate, "invalid_rates")
    if not given:
        raise _rejection("invalid_rates", name, f"{name} must hold at least one JobRate")
    rows = sorted((row for row in given if _last(row) <= as_of), key=_first)
    if any(row.period != rows[0].period for row in rows):
        raise _rejection("invalid_rates", name, f"{name} mixes days and months; give one period")
    for earlier, later in zip(rows, rows[1:]):
        if earlier.date == later.date:
            raise _rejection("conflicting_records", name, f"{name} has two records of {later.date}")
    return rows


def _overlapping(events, job_date: date, stop: date, as_of: date) -> tuple:
    """The events known on ``as_of`` that fall from 30 days before the job to ``stop``."""
    guard = job_date - timedelta(days=_EVENT_GUARD_DAYS)
    return tuple(sorted((event for event in events
                         if event.date <= min(stop, as_of) and (event.end_date or event.date) >= guard),
                        key=lambda event: (event.date, event.kind)))


def _volume_known(row: JobRate, basis: str) -> bool:
    """An oil rate with its time on, or a day or month fully down that reports no oil."""
    if basis == "calendar_day":
        return row.oil_rate_stb_day is not None
    if row.uptime_fraction == 0:
        return not row.oil_rate_stb_day
    return row.uptime_fraction is not None and row.oil_rate_stb_day is not None


def _volumes(known: list, base: list, uptime_before: float | None, basis: str) -> tuple:
    """Oil above the baseline well, record by record and then summed: total, rate part, uptime part.

    A record of ``length`` days made ``rate * time on``; the baseline well, ``base * uptime_before *
    length``. All None when no record is measured or the time on before the job is not known.
    """
    calendar = basis == "calendar_day"
    if not known or (not calendar and uptime_before is None):
        return None, None, None
    if calendar:
        return fsum((row.oil_rate_stb_day - b) * _length(row) for row, b in zip(known, base)), None, None
    from_rate, from_uptime = [], []
    for row, b in zip(known, base):
        on = _length(row) * row.uptime_fraction
        from_rate.append(((row.oil_rate_stb_day or 0.0) - b) * on)
        from_uptime.append(b * (on - uptime_before * _length(row)))
    return fsum(from_rate + from_uptime), fsum(from_rate), fsum(from_uptime)


def _window(job_date: date, job_end_date: date | None, review_days: int) -> tuple[date, date, date]:
    """The last day of the job, and the first and last day of the review window."""
    _date(job_date, "job_date")
    end = job_date if job_end_date is None else _date(job_end_date, "job_end_date")
    if end < job_date:
        raise _rejection("invalid_date", "job_end_date",
                         f"job_end_date {end} is before job_date {job_date}")
    if type(review_days) is not int or not 1 <= review_days <= 36500:
        raise _rejection("invalid_window", "review_days",
                         f"review_days must be a whole number of days from 1 to 36500, got {shown(review_days)}")
    try:
        job_date - timedelta(days=max(_EVENT_GUARD_DAYS, _HISTORY_DAYS))
        return end, end + timedelta(days=1), end + timedelta(days=review_days)
    except OverflowError:
        raise _rejection("invalid_date", "job_date", "the windows fall outside the calendar") from None


def job_outcome(rates: Sequence[JobRate], *, job_date: date, as_of: date, review_days: int,
                job_end_date: date | None = None, rate_basis: RateBasis = "producing_day",
                events: Sequence[JobEvent] | None = None,
                cohort: Mapping[str, Sequence[JobRate]] | None = None) -> JobOutcome:
    """The measured gain after a job against a baseline fixed before it. No verdict.
    The oil volume covers only the measured days, a spot test standing for its own day: it is not
    the total gain of the window.

    ``rates`` holds the days, tests or months of one well, before and after the job, all with the
    same ``period``. The baseline is fixed at ``job_date`` and sees nothing later of this well: for
    months the recommended forecast of ``production``, for days and tests the median rate of the
    182 days before the job declining as established leases do. ``cohort`` holds other wells with
    no job in those dates: with 5 or more that can be answered, the baseline is multiplied by the
    median of their real rate over their own baseline. The review window runs from the day after
    ``job_end_date`` (``job_date`` when None) for ``review_days`` days; records and events after
    ``as_of`` are not read, and until ``as_of`` reaches the end of the window the outcome is not known. A month
    counts only when it lies wholly before the job or wholly inside the window. ``events`` are the
    other dated changes of the well: those between 30 days before the job and the end of the window
    are named in ``other_events``.
    """
    basis = _basis(rate_basis)
    _date(as_of, "as_of")
    rates = _records(rates, "rates", JobRate, "invalid_rates")
    rows = _series(rates, "rates", as_of)
    period = rows[0].period if rows else rates[0].period
    method = "forecast" if period == "month" else "level"
    if cohort is not None and not isinstance(cohort, Mapping):
        raise _rejection("invalid_rates", "cohort", "cohort must map each well to its records")
    others_rates = {name: _series(values, f"cohort[{name!r}]", as_of) for name, values in (cohort or {}).items()}
    if any(values and values[0].period != period for values in others_rates.values()):
        raise _rejection("invalid_rates", "cohort", f"cohort must hold {period}s, as rates does")
    end, start, stop = _window(job_date, job_end_date, review_days)
    changes = None if events is None else _records(events, "events", JobEvent, "invalid_events")

    window_of = {"job_date": job_date, "end": end, "stop": stop, "as_of": as_of, "basis": basis,
                 "period": period, "method": method}
    estimate = _estimate(rows, **window_of)
    missing, diagnostics = list(estimate.missing), []
    before, after, rated = estimate.before, estimate.after, estimate.rated
    blocked = bool(missing)
    uptime_before, uptime_after = _uptime(before), _uptime(after)
    silent_before = sum(row.uptime_fraction is None for row in before)
    silent_after = sum(row.uptime_fraction is None for row in after)
    baseline = actual = gain = liquid = ratio = None
    total = from_rate = from_uptime = measured = unmeasured = None
    ratios = []
    if not blocked:
        for values in others_rates.values():
            other = _estimate(values, **window_of)
            if not other.missing:
                ratios.append(other.actual / other.baseline)
        # A field that mostly stopped would zero the baseline; no correction then.
        if len(ratios) >= _FEWEST_FIELD_WELLS and median(ratios) > 0:
            ratio = median(ratios)
        elif others_rates:
            diagnostics.append("too_few_field_wells")
        baseline = estimate.baseline * (1.0 if ratio is None else ratio)
        actual = estimate.actual
        gain = actual - baseline
        if not isfinite(gain):
            raise _rejection("numeric_range", "rates", "the baseline is not representable")
        liquid = _liquid_gain(estimate.fitted, rated, job_date, estimate.weights)
        if liquid is None:
            diagnostics.append("liquid_gain_not_known")

    if basis == "producing_day":
        if silent_before:
            missing.append("hours_on_before_job")
        if silent_after:
            missing.append("hours_on_after_job")
    else:
        diagnostics.append("downtime_not_separated")
    if not blocked:
        measured = sum(_length(row) for row in estimate.known)
        unmeasured = review_days - measured
        if unmeasured:
            diagnostics.append("window_has_unmeasured_days")
        factor = 1.0 if ratio is None else ratio
        total, from_rate, from_uptime = _volumes(
            estimate.known, [factor * b for b in estimate.known_base], uptime_before, basis)
    diagnostics.append("no_verdict_no_range_passed_its_test")

    others = None
    if changes is None:
        missing.append("event_list")
    else:
        others = _overlapping(changes, job_date, stop, as_of)
    words = "; ".join(_MISSING[name].format(before=silent_before, after=silent_after) for name in missing)
    return JobOutcome(
        status="not_known_yet" if blocked else "known", missing=tuple(missing),
        reason=f"missing: {words}" if missing else None, rate_basis=basis, window_start=start,
        window_end=stop, records_before=len(estimate.fitted), records_after=len(rated),
        baseline_method=method, field_ratio=ratio, field_wells=len(ratios),
        baseline_oil_rate_stb_day=baseline, actual_oil_rate_stb_day=actual,
        gain_oil_rate_stb_day=gain, gain_liquid_rate_stb_day=liquid, uptime_before=uptime_before,
        uptime_after=uptime_after, records_without_hours_before=silent_before,
        records_without_hours_after=silent_after, measured_days=measured, unmeasured_days=unmeasured,
        measured_gain_oil_bbl=total, measured_gain_from_rate_bbl=from_rate,
        measured_gain_from_uptime_bbl=from_uptime, other_events=others,
        diagnostics=tuple(diagnostics))


def _liquid_gain(fitted: list, rated: list, job_date: date, weights: list) -> float | None:
    """Liquid against the median of the recent rate, or None when a liquid rate is blank."""
    recent = [row for row in fitted if (job_date - _last(row)).days <= _LEVEL_DAYS] or fitted[-3:]
    if any(row.liquid_rate_stb_day is None for row in (*recent, *rated)):
        return None
    return (_mean([row.liquid_rate_stb_day for row in rated], weights)
            - median(row.liquid_rate_stb_day for row in recent))


_public(__name__)
