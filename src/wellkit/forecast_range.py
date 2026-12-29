"""Range of a monthly oil forecast, and of the total of many wells, learned from past forecasts.

The past forecasts are the records of ``production.back_forecast_activity``. The rule, its domain
and what was measured are in ``specs/forecast-range.md``.
"""

from bisect import insort
from calendar import monthrange
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from math import fsum, isfinite, sqrt
from statistics import median
from typing import Literal

from ._errors import WellkitError
from ._boundary import public as _public
from ._kernels.decline.arps_monthly import _finite_number
from ._validation import _iterable, point_out, shown
from .production import ActivityForecast, PastActivityForecast, ScenarioVolume, _past_horizon

__all__ = ["ForecastRanges", "WellRange", "monthly_forecast_ranges"]
__stability__ = "stable"

_COVERAGE = 0.8
# A miss is (observed - forecast) / forecast ** _SIZE_POWER: chosen on public wells, see the spec.
_SIZE_POWER = 0.65
_MIN_CASES = 30
_MIN_WELLS = 10
_MIN_PERIODS = 2
_MIN_DEPENDENCE = 0.25
_DEFAULT_CENTRE = "activity_forecast"
_LAST_CENTRE = "last_rate_mix"
_FROM_PAST = "from_past"


@dataclass(frozen=True)
class WellRange:
    """The forecast volume of one well over the horizon and its 80 % range, in surface bbl.

    The range is built around ``centre_bbl``: ``forecast_bbl`` with the ``activity_forecast``
    centre, or the mix of the last monthly rate and the activity path with ``last_rate_mix``.
    """

    well: str
    forecast_bbl: float
    lower_bbl: float
    upper_bbl: float
    centre_bbl: float


@dataclass(frozen=True)
class ForecastRanges:
    """Ranges of several wells and of their total over the ``months`` after ``as_of``.

    ``wells`` are in name order. ``total_centre_bbl`` is the sum of their ``centre_bbl``, the centre
    used; add ``forecast_bbl`` for the total of the forecasts. A limit of a well or of the total is
    the centre plus what past forecasts missed by, so a centre that mostly fell short or long can lie
    outside its own limits. ``total_lower_bbl`` and ``total_upper_bbl`` are not the sums of the
    well limits. ``dependence`` is the share, from 0.25 to 1, that says how much the wells miss
    together: 1 adds the distances to the limits, 0 would add their squares. ``cases`` past
    forecasts of ``past_wells`` wells, issued on ``cutoffs`` dates, taught the range. Forecasts of one
    well issued in the same calendar quarter overlap, so ``counted_cases`` counts each well and quarter
    once: the minimum and the order statistics go by it.
    ``periods`` counts the past target windows among those that do not overlap.

    ``centre`` says what the ranges are built around. ``"activity_forecast"`` is the forecasts sent.
    ``"last_rate_mix"`` is the same mix with the last monthly rate in place of the decline curve:
    ``(1 - weight)`` times the last rate plus ``weight`` times the activity path. ``requested_centre``
    is the argument of the call; with ``"from_past"`` the centre is the one whose ranges had the
    lower interval score when they were repeated at past issue dates.

    ``past_coverage`` is the check of the rule on ``past`` itself, for the requested centre: at each
    past issue date the range is learned, and with ``from_past`` its centre chosen, from the forecasts whose targets had ended, and it is the share of the
    ``past_coverage_cases`` forecasts issued then that fell inside. It is None when no date had
    enough history. It counts single wells, not totals.

    ``past_coverage_by_phase`` splits ``past_coverage`` by the issue month: January, April, July and
    October; February and every third month after; March and every third month after. None where no
    forecast was checked. Records every third month fill one of the three.

    ``diagnostics`` may hold ``fewer_than_four_periods``; ``wells_without_past``, for a forecast well
    with no record of its own, which takes the misses of the other wells; ``centre_by_default``, when
    ``from_past`` found no basis to choose a centre; and
    ``past_coverage_outside_70_90``, which says that the 80 % range did not hold on these records or in
    one of their phases; and ``past_coverage_one_phase``, which says that the records were issued in
    one phase only: another ``as_of`` can give a different check.
    """

    as_of: date
    months: int
    wells: tuple[WellRange, ...]
    total_centre_bbl: float
    total_lower_bbl: float
    total_upper_bbl: float
    dependence: float
    cases: int
    counted_cases: int
    past_wells: int
    cutoffs: int
    periods: int
    past_coverage: float | None
    past_coverage_cases: int
    past_coverage_by_phase: tuple[float | None, ...]
    centre: Literal["activity_forecast", "last_rate_mix"]
    requested_centre: Literal["from_past", "activity_forecast", "last_rate_mix"]
    diagnostics: tuple[str, ...]
    nominal_coverage: float = _COVERAGE
    volume_unit: Literal["bbl"] = "bbl"
    volume_basis: Literal["surface"] = "surface"


def _monthly_total(rows, as_of: date, months: int, field: str) -> float:
    """Add the first ``months`` rows, which must be the months after ``as_of`` in order."""
    if not isinstance(rows, tuple | list) or len(rows) < months:
        raise WellkitError(f"the forecast and its activity path need {months} months, as the past "
                           "forecasts have", code="invalid_horizon", field=field)
    total = []
    for index, row in enumerate(rows[:months], 1):
        year, month = divmod(as_of.year * 12 + as_of.month - 1 + index, 12)
        end = date(year, month + 1, monthrange(year, month + 1)[1])
        if not isinstance(row, ScenarioVolume) or row.month_end != end:
            raise WellkitError(f"month {index} after as_of must be a ScenarioVolume ending {end}",
                               code="invalid_month", field=field)
        if not (_finite_number(row.volume_bbl) and row.volume_bbl >= 0):
            raise WellkitError(f"expected a finite nonnegative volume, got {shown(row.volume_bbl)}",
                               code="invalid_volume", field=field)
        total.append(float(row.volume_bbl))
    return fsum(total)


def _forecasts(forecasts: Mapping, months: int) -> tuple[date, float, list]:
    """Return the shared date and weight, and ``(well, horizon volume, last-rate centre)`` by name.

    The last-rate centre is None when the forecast does not hold the last rate.
    """
    if not isinstance(forecasts, Mapping) or not forecasts:
        raise WellkitError(f"forecasts must map each well to its ActivityForecast, got {shown(forecasts)}",
                           code="invalid_observation", field="forecasts")
    for well in forecasts:
        if not isinstance(well, str) or not well:
            raise WellkitError(f"well must be a non-empty string, got {shown(well)}",
                               code="invalid_well", field="forecasts")
    shared = None
    volumes = []
    for well in sorted(forecasts):
        item = forecasts[well]
        field = f"forecasts[{well!r}]"
        if not isinstance(item, ActivityForecast):
            raise WellkitError(f"expected an ActivityForecast, got {shown(item)}",
                               code="invalid_observation", field=field)
        if shared is None:
            shared = item.as_of, item.weight
        if item.as_of != shared[0]:
            raise WellkitError(f"all forecasts must share as_of, got {shared[0]} and {item.as_of}",
                               code="invalid_date", field=field)
        if item.weight != shared[1]:
            raise WellkitError(f"all forecasts must share the weight, got {shared[1]} and {item.weight}",
                               code="invalid_weight", field=field)
        if "last_report_zero" in item.diagnostics:
            raise WellkitError(f"well {well!r} did not produce in the month of as_of. No past forecast "
                               "of a stopped well taught the range, so leave it out",
                               code="invalid_observation", field=field)
        volume = _monthly_total(item.forecast, item.as_of, months, field)
        if not (isfinite(volume) and volume > 0):
            raise WellkitError(f"forecast volume must be finite and positive, got {shown(volume)}",
                               code="invalid_volume", field=field)
        last = None
        rate = item.last_rate_bbl_day
        if rate is not None:
            if not (_finite_number(rate) and rate >= 0):
                raise WellkitError(f"last_rate_bbl_day must be finite and nonnegative, got {shown(rate)}",
                                   code="invalid_volume", field=field)
            path = _monthly_total(item.activity_path, item.as_of, months, field)
            days = sum(row.month_end.day for row in item.forecast[:months])
            last = (1 - item.weight) * float(rate) * days + item.weight * path
            if not isfinite(last):
                raise WellkitError("the last-rate centre is outside floating-point range",
                                   code="numeric_range", field=field)
        volumes.append((well, volume, last))
    return shared[0], shared[1], volumes


def _common_share(errors: list[float], dates: list[date]) -> float:
    """Share of the variance of the ranks of the misses that lies between cutoff dates."""
    order = sorted(range(len(errors)), key=errors.__getitem__)
    ranks = [0.0] * len(errors)
    position = 0
    for _, tied in groupby(order, key=errors.__getitem__):
        indices = list(tied)
        for index in indices:
            ranks[index] = position + (len(indices) - 1) / 2 - (len(errors) - 1) / 2
        position += len(indices)
    spread = fsum(rank * rank for rank in ranks)
    if spread == 0:
        return 1.0
    by_date = {}
    for day, rank in zip(dates, ranks, strict=True):
        by_date.setdefault(day, []).append(rank)
    between = fsum(fsum(group) ** 2 / len(group) for group in by_date.values())
    return min(1.0, between / spread)


def _ended(record: PastActivityForecast) -> date:
    """The first day after the month of the last target of a record."""
    year, month = divmod(record.last_target_month.year * 12 + record.last_target_month.month, 12)
    return date(year, month + 1, 1)


def _periods(issued: list[date], months: int) -> int:
    """Count the target windows of sorted issue dates that do not overlap."""
    periods, previous = 0, None
    for day in issued:
        index = day.year * 12 + day.month
        if previous is None or index - previous >= months:
            periods, previous = periods + 1, index
    return periods


def _score(low: float, high: float, forecast: float, observed: float) -> float:
    """The 80 % interval score of the range that the two misses give around one forecast."""
    size = forecast**_SIZE_POWER
    lower, upper = max(0.0, forecast + low * size), max(0.0, forecast + high * size)
    return upper - lower + 10 * max(0.0, lower - observed) + 10 * max(0.0, observed - upper)


def _quarter(record: PastActivityForecast) -> tuple:
    """The well and calendar quarter of a record: forecasts that share it count as one."""
    return record.well, record.issued.year, (record.issued.month - 1) // 3


def _taught(records, months: int) -> tuple[int, int, int]:
    """What the past forecasts teach from: wells, wells and quarters, periods that do not overlap."""
    return (len({record.well for record in records}), len({_quarter(record) for record in records}),
            _periods(sorted({record.issued for record in records}), months))


def _rank(cases: int, counted: int) -> int:
    """The rank from each end of ``cases`` sorted misses, at the level that ``counted`` allows."""
    return (counted + 1) // 10 * (cases + 1) // (counted + 1)


def _best(scored: list, centres: tuple, counted: int) -> str:
    """The centre with the lowest score on the scored dates, the first of them on a tie or default."""
    if len(centres) == 1 or counted < _MIN_CASES:
        return centres[0]
    return min(centres, key=lambda name: (fsum(row[1][name] for row in scored),
                                          centres.index(name)))


def _walk_forward(records: tuple, forecasts: dict, errors: dict, months: int) -> tuple:
    """Apply the rule at each past issue date with what had ended by then.

    Return the centre that the scores of all dates choose, or None when they are too few, the share
    and number of past forecasts inside the range chosen at their own date, and that share by phase.
    """
    ended = sorted(range(len(records)), key=lambda index: records[index].last_target_month)
    known = {name: [] for name in errors}
    wells, issued, counted = set(), set(), set()
    scored = []  # (day on which the targets had ended, score of each centre, well-quarters) by date
    inside, cases = [0, 0, 0], [0, 0, 0]
    position = 0
    for day, group in groupby(sorted(range(len(records)), key=lambda index: records[index].issued),
                              key=lambda index: records[index].issued):
        while position < len(ended) and _ended(records[ended[position]]) <= day + timedelta(1):
            index = ended[position]
            for name, values in errors.items():
                insort(known[name], values[index])
            wells.add(records[index].well)
            issued.add(records[index].issued)
            counted.add(_quarter(records[index]))
            position += 1
        if (len(counted) < _MIN_CASES or len(wells) < _MIN_WELLS
                or _periods(sorted(issued), months) < _MIN_PERIODS):
            continue
        rank = _rank(position, len(counted))
        group = list(group)
        ready = [row for row in scored if row[0] <= day + timedelta(1)]
        chosen = _best(ready, tuple(errors), len(set().union(*(row[2] for row in ready))))
        phase = (day.month - 1) % 3
        for index in group:
            cases[phase] += 1
            inside[phase] += known[chosen][rank - 1] <= errors[chosen][index] <= known[chosen][-rank]
        scores = {name: fsum(_score(known[name][rank - 1], known[name][-rank], forecasts[name][index],
                                    float(records[index].observed_bbl)) for index in group)
                  for name in errors}
        scored.append((_ended(records[group[0]]), scores, {_quarter(records[index]) for index in group}))
    total = len(set().union(*(row[2] for row in scored)))
    chosen = _best(scored, tuple(errors), total) if total >= _MIN_CASES else None
    share = sum(inside) / sum(cases) if sum(cases) else None
    by_phase = tuple(i / n if n else None for i, n in zip(inside, cases, strict=True))
    return chosen, share, sum(cases), by_phase


def monthly_forecast_ranges(
    past: tuple[PastActivityForecast, ...], forecasts: Mapping[str, ActivityForecast], *,
    centre: Literal["from_past", "activity_forecast", "last_rate_mix"] = _FROM_PAST,
    leave_own_out: bool = False,
) -> ForecastRanges:
    """Give the 80 % range of each well's forecast total, and of the total of all of them.

    ``past`` holds the records of one horizon from ``production.back_forecast_activity``, best of the
    same wells; all their target months must have ended by the ``as_of`` of the forecasts. Their
    horizon sets the range: 6-month records give the range of the next 6 months. ``forecasts`` maps
    each well to its ``production.forecast_monthly_with_activity`` with the same ``as_of`` and
    weight, for a well that produced in the month of ``as_of``.

    ``centre`` chooses what the ranges are built around. ``"from_past"``, the default, takes the
    forecast sent or ``"last_rate_mix"``, whichever gave the lower interval score on ``past``,
    walking forward; it takes the forecast sent when fewer than 30 past cases can be scored or a
    record or forecast has no positive last-rate mix. ``"activity_forecast"`` and
    ``"last_rate_mix"`` use that one, and ``past_coverage`` then belongs to it. Comparing the
    ``past_coverage`` of the two and then picking the better one looks better than it will do.

    Take the records from ``production.back_forecast_activity`` with ``step_months=1``: then every
    calendar month is learned from and checked. With ``leave_own_out`` the limits of each well come
    from the misses of the other wells; the choice of centre, ``past_coverage`` and the total still use
    all records.

    Each well takes the order statistics of the past misses ``(observed - forecast) / forecast **
    0.65`` from each end, at the rank that ``counted_cases`` allows: ``(n + 1) // 10`` of ``n`` misses
    when no two share a well and quarter. The total does not add the well limits: it
    mixes adding and adding in squares by the ``dependence`` that the past shows.
    """
    try:
        return _ranges(past, forecasts, centre, leave_own_out)
    except OverflowError as error:
        raise WellkitError("the volumes are outside floating-point range",
                           code="numeric_range") from error


def _ranges(past, forecasts, requested: str, leave_own_out: bool) -> ForecastRanges:
    if requested not in (_FROM_PAST, _DEFAULT_CENTRE, _LAST_CENTRE):
        raise WellkitError(f"centre must be {_FROM_PAST!r}, {_DEFAULT_CENTRE!r} or {_LAST_CENTRE!r}, "
                           f"got {shown(requested)}", code="invalid_model", field="centre")
    records = tuple(_iterable(past, "past", code="invalid_observation"))
    if not records:
        raise WellkitError(f"at least {_MIN_CASES} past forecasts are needed, got 0",
                           code="insufficient_data", field="past")
    first = records[0]
    if not isinstance(first, PastActivityForecast):
        raise WellkitError(f"expected PastActivityForecast records, got {shown(first)}",
                           code="invalid_observation", field="past")
    if type(first.issued) is not date or type(first.last_target_month) is not date:
        raise WellkitError("issued and last_target_month must be datetime.date without a time",
                           code="date_required", field="past")
    months = ((first.last_target_month.year - first.issued.year) * 12
              + first.last_target_month.month - first.issued.month)
    as_of, weight, volumes = _forecasts(forecasts, max(months, 0))

    horizons, seen = set(), set()
    for index, record in enumerate(records):
        try:
            horizons.add(_past_horizon(record, as_of))
        except WellkitError as error:
            point_out(error, f"past[{index}]")
            raise
        key = record.well, record.issued
        if key in seen:
            raise WellkitError(f"two past forecasts of well {record.well!r} issued on {record.issued}",
                               code="invalid_observation", field=f"past[{index}]")
        seen.add(key)
    if len(horizons) > 1:
        raise WellkitError(f"past forecasts must share one horizon, got {sorted(horizons)} months",
                           code="invalid_horizon", field="past")
    taught, counted, periods = _taught(records, months)
    if counted < _MIN_CASES:
        raise WellkitError(f"at least {_MIN_CASES} past forecasts of different wells or calendar "
                           f"quarters are needed, got {counted}", code="insufficient_data", field="past")
    if taught < _MIN_WELLS:
        raise WellkitError(f"past forecasts of at least {_MIN_WELLS} wells are needed, got "
                           f"{taught}", code="insufficient_data", field="past")
    if periods < _MIN_PERIODS:
        raise WellkitError(f"two past periods of {months} months that do not overlap are needed: the "
                           "cutoffs are too close together", code="insufficient_data", field="past")

    past_wells, issued = {record.well for record in records}, {record.issued for record in records}
    names = {_FROM_PAST: [_DEFAULT_CENTRE, _LAST_CENTRE]}.get(requested, [requested])
    sent, missed = {}, {}
    for name in tuple(names):
        sent[name], missed[name] = [], []
        usable = name == _DEFAULT_CENTRE or all(last is not None and last > 0 for _, _, last in volumes)
        for index, record in enumerate(records if usable else ()):
            leg = record.curve_bbl if name == _DEFAULT_CENTRE else record.last_rate_bbl
            forecast = (float("nan") if leg is None
                        else (1 - weight) * float(leg) + weight * float(record.path_bbl))
            error = ((float(record.observed_bbl) - forecast) / forecast**_SIZE_POWER
                     if 0 < forecast < float("inf") else float("nan"))
            if not isfinite(error):
                usable = False
                if name == _DEFAULT_CENTRE:
                    raise WellkitError("the miss of a past forecast is outside floating-point range "
                                       "or its forecast is zero", code="numeric_range",
                                       field=f"past[{index}]")
                break
            sent[name].append(forecast)
            missed[name].append(error)
        if not usable:
            if requested == _LAST_CENTRE:
                raise WellkitError("the last_rate_mix centre needs a positive last-rate mix in every "
                                   "past record and forecast", code="insufficient_data",
                                   field="centre")
            names.remove(name)
            del sent[name], missed[name]
    chosen, coverage, checked, by_phase = _walk_forward(records, sent, missed, months)
    centre = chosen or names[0]
    errors = missed[centre]
    ordered = sorted(errors)
    rank = _rank(len(errors), counted)
    low, high, middle = ordered[rank - 1], ordered[-rank], median(ordered)

    wells, centres, below, above = [], [], [], []
    for well, volume, last in volumes:
        base = volume if centre == _DEFAULT_CENTRE else last
        size = base**_SIZE_POWER
        lower, upper = max(0.0, base + low * size), max(0.0, base + high * size)
        median_bbl = max(0.0, base + middle * size)
        centres.append(median_bbl)
        below.append(median_bbl - lower)
        above.append(upper - median_bbl)
        if leave_own_out and well in past_wells:
            others = [(error, record) for error, record in zip(errors, records, strict=True)
                      if record.well != well]
            count = len({_quarter(record) for _, record in others})
            if count < _MIN_CASES or len(past_wells) - 1 < _MIN_WELLS:
                raise WellkitError(f"without well {well!r} the past forecasts are too few: "
                                   f"{_MIN_CASES} of {_MIN_WELLS} wells are needed",
                                   code="insufficient_data", field="past")
            rest = sorted(error for error, _ in others)
            k = _rank(len(rest), count)
            lower, upper = max(0.0, base + rest[k - 1] * size), max(0.0, base + rest[-k] * size)
        wells.append(WellRange(well, volume, lower, upper, base))

    dependence = max(_MIN_DEPENDENCE, _common_share(errors, [record.issued for record in records]))
    try:
        total = fsum(row.centre_bbl for row in wells)
        distances = [sqrt((1 - dependence) * fsum(d * d for d in side) + dependence * fsum(side) ** 2)
                     for side in (below, above)]
        middle_total = fsum(centres)
    except OverflowError as error:
        raise WellkitError("the total is outside floating-point range", code="numeric_range") from error
    lower, upper = max(0.0, middle_total - distances[0]), middle_total + distances[1]
    if not all(map(isfinite, (total, lower, upper, *(well.upper_bbl for well in wells)))):
        raise WellkitError("a range is outside floating-point range", code="numeric_range")
    notes = tuple(code for code, applies in (
        ("fewer_than_four_periods", periods < 4),
        ("wells_without_past", any(well not in past_wells for well, _, _ in volumes)),
        ("centre_by_default", requested == _FROM_PAST and (chosen is None or len(names) == 1)),
        ("past_coverage_outside_70_90", any(share is not None and not 0.7 <= share <= 0.9
                                            for share in (coverage, *by_phase))),
        ("past_coverage_one_phase", sum(share is not None for share in by_phase) == 1),
    ) if applies)
    return ForecastRanges(as_of, months, tuple(wells), total, lower, upper, dependence, len(records),
                          counted, len(past_wells), len(issued), periods, coverage, checked, by_phase,
                          centre, requested, notes)


_public(__name__)
