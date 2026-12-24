"""Chan water-oil ratio series and Hall pressure integral from prepared histories.

Contracts: specs/chan-water-oil-ratio.md and specs/hall-plot.md.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite, log10, sqrt
from numbers import Real
from typing import Literal

from .._errors import WellkitError, _naming
from .._validation import _iterable, shown
from .production_clock import IntervalHistoryRow, MonthlyHistoryRow
from .series.log_time import bourdet_derivative

HistoryRow = MonthlyHistoryRow | IntervalHistoryRow


@dataclass(frozen=True)
class ExcludedPeriod:
    """A period left out, identified by the days from the history start to its end."""

    elapsed_days: int
    reason: str


@dataclass(frozen=True)
class ChanPoint:
    """Water-oil ratio of one period at its midpoint age and the ratio's time derivative."""

    elapsed_days: int
    age_days: float
    water_oil_ratio: float
    water_oil_ratio_derivative_per_day: float | None
    window_complete: bool


@dataclass(frozen=True)
class ChanDiagnostic:
    """Chan series with the declared clock, gap rule and smoothing."""

    clock: Literal["calendar", "productive"]
    gaps: Literal["split", "bridge"]
    smoothing_decades: float
    points: tuple[ChanPoint, ...]
    excluded: tuple[ExcludedPeriod, ...]


@dataclass(frozen=True)
class HallPoint:
    """Cumulative volume and pressure integral at the end of one injection period."""

    elapsed_days: int
    injecting_days: float
    cumulative_volume: float
    pressure_difference_psi: float
    pressure_integral_psi_days: float
    derivative_psi_days: float | None
    window_complete: bool
    after_omitted_data: bool


@dataclass(frozen=True)
class HallPlot:
    """Hall series with the declared pressure reference, prior volume and smoothing."""

    reservoir_pressure_psi: float | Literal["omitted"]
    prior_volume: float
    smoothing_decades: float
    points: tuple[HallPoint, ...]
    excluded: tuple[ExcludedPeriod, ...]


@dataclass(frozen=True)
class HallSlope:
    """Least-squares straight line of the pressure integral against cumulative volume."""

    slope_psi_days_per_volume: float
    intercept_psi_days: float
    rms_residual_psi_days: float
    point_count: int
    first_volume: float
    last_volume: float
    spans_omitted_data: bool
    diagnostics: tuple[str, ...]


def _finite(value, field, code, *, minimum=None):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise WellkitError(f"{field} must be a finite real number, got {shown(value)}",
                           code=code, field=field)
    try:
        result = float(value)
    except OverflowError as exc:
        raise WellkitError(f"{field} exceeds floating-point range", code=code, field=field) from exc
    if not isfinite(result) or (minimum is not None and result < minimum):
        bound = "" if minimum is None else f" of at least {minimum}"
        raise WellkitError(f"{field} must be a finite real number{bound}, got {shown(value)}",
                           code=code, field=field)
    return result


def _representable(value, field):
    if not isfinite(value):
        raise WellkitError(f"{field} exceeds floating-point range", code="numeric_range", field=field)
    return value


def _rows(history, field):
    rows = tuple(_iterable(history, field, code="invalid_history"))
    if not rows:
        raise WellkitError(f"{field} has no periods", code="invalid_history", field=field)
    previous = None
    for index, row in enumerate(rows):
        if not isinstance(row, (MonthlyHistoryRow, IntervalHistoryRow)):
            raise WellkitError(f"{field}[{index}] must be a prepared history row, got {type(row).__name__}",
                               code="invalid_history", field=f"{field}[{index}]")
        if previous is not None and row.elapsed_days - row.calendar_days != previous.elapsed_days:
            raise WellkitError(f"{field}[{index}] starts {_start(row)} and must follow the period "
                               "before it, with no period removed or repeated", code="invalid_history", field=f"{field}[{index}]")
        previous = row
    return rows


def _period(row):
    return row.month if isinstance(row, MonthlyHistoryRow) else row.period


def _start(row):
    return row.month if isinstance(row, MonthlyHistoryRow) else row.period.start


def _derivative(abscissae, values, smoothing):
    """Bourdet dy/dln(x) for one run, with whether each window has data on both sides."""
    if len(abscissae) < 2:
        return [(None, False)] * len(abscissae)
    slopes = bourdet_derivative(abscissae, values, smoothing_decades=smoothing)
    first, last = log10(abscissae[0]), log10(abscissae[-1])
    result = []
    for index, (x, slope) in enumerate(zip(abscissae, slopes)):
        interior = 0 < index < len(abscissae) - 1
        position = log10(x)
        result.append((slope, interior and position - first >= smoothing and last - position >= smoothing))
    return result


def _chan_exclusion(oil, water, clock):
    for reason, applies in (
        ("missing_report", oil.reported_through is None or water.reported_through is None),
        ("closed", oil.closed or water.closed),
        ("incomplete_coverage", oil.incomplete_coverage or water.incomplete_coverage),
        ("missing_volume", oil.missing_volume or water.missing_volume),
        ("zero_oil", oil.volume == 0),
        ("unknown_clock", clock == "productive" and oil.productive_age_days is None),
    ):
        if applies:
            return reason
    return None


def chan_diagnostic(
    oil_history: Iterable[HistoryRow], water_history: Iterable[HistoryRow], *,
    clock: Literal["calendar", "productive"], gaps: Literal["split", "bridge"],
    smoothing_decades: float,
) -> ChanDiagnostic:
    """Return the water-oil ratio and its time derivative against productive time.

    Pass the rows of ``prepare_monthly_history`` or ``prepare_interval_history``
    for oil and for water over the same periods, in one volume unit, from a start
    at first production. A period's ratio is water volume over oil volume. Its age
    is the midpoint in calendar days or in productive days (``clock``). The
    derivative is dWOR/dt, per day, from ``series.bourdet_derivative`` with
    ``smoothing_decades``. ``gaps="split"`` differentiates each run of consecutive
    usable periods on its own, ``"bridge"`` differentiates across excluded periods.

    The result does not say why water is produced. Coning, channeling through
    layers and changes in operation can give the same curves. It also carries no
    noise estimate, so it does not say which derivative points are significant.
    """
    if clock not in ("calendar", "productive"):
        raise WellkitError(f"clock must be 'calendar' or 'productive', got {shown(clock)}",
                           code="invalid_clock", field="clock")
    if gaps not in ("split", "bridge"):
        raise WellkitError(f"gaps must be 'split' or 'bridge', got {shown(gaps)}",
                           code="invalid_gap_policy", field="gaps")
    smoothing = _finite(smoothing_decades, "smoothing_decades", "invalid_smoothing", minimum=0)
    oil_rows = _rows(oil_history, "oil_history")
    water_rows = _rows(water_history, "water_history")
    if len(oil_rows) != len(water_rows):
        raise WellkitError(f"oil and water histories need the same periods, got {len(oil_rows)} "
                           f"and {len(water_rows)}", code="shape_mismatch", field="water_history")

    runs, current, excluded = [], [], []
    for index, (oil, water) in enumerate(zip(oil_rows, water_rows)):
        field = f"water_history[{index}]"
        if type(oil) is not type(water) or _period(oil) != _period(water):
            raise WellkitError(f"{field} starts {_start(water)} and covers another period "
                               f"than oil_history[{index}], from {_start(oil)}",
                               code="shape_mismatch", field=field)
        if None not in (oil.active_days, water.active_days) and oil.active_days != water.active_days:
            raise WellkitError(f"{field} reports {water.active_days} active days and oil reports "
                               f"{oil.active_days} for the period from {_start(oil)}", code="conflicting_history", field=field)
        reason = _chan_exclusion(oil, water, clock)
        if reason:
            excluded.append(ExcludedPeriod(oil.elapsed_days, reason))
            if gaps == "split" and current:
                runs.append(current)
                current = []
            continue
        age = oil.calendar_age_days if clock == "calendar" else oil.productive_age_days
        with _naming(_start(oil), "period from"):
            ratio = _representable(water.volume / oil.volume, f"water_history[{index}].volume")
        current.append((oil.elapsed_days, float(age), ratio))
    if current:
        runs.append(current)

    points = []
    for run in runs:
        elapsed, ages, ratios = zip(*run)
        for day, age, ratio, (slope, complete) in zip(elapsed, ages, ratios,
                                                      _derivative(ages, ratios, smoothing)):
            rate = None if slope is None else _representable(slope / age, "water_oil_ratio")
            points.append(ChanPoint(day, age, ratio, rate, complete))
    return ChanDiagnostic(clock, gaps, smoothing, tuple(points), tuple(excluded))


def _hall_exclusion(row):
    for reason, applies in (
        ("missing_report", row.reported_through is None),
        ("closed", row.closed),
        ("incomplete_coverage", row.incomplete_coverage),
        ("missing_volume", row.missing_volume),
        ("missing_exposure", row.missing_exposure),
    ):
        if applies:
            return reason
    return None


def hall_plot(
    injection_history: Iterable[HistoryRow], pressures_psi: Iterable[float | None], *,
    reservoir_pressure_psi: float | Literal["omitted"], prior_volume: float,
    smoothing_decades: float,
) -> HallPlot:
    """Return the cumulative pressure-time integral against cumulative injection.

    Pass the prepared rows of the injected volume, where ``active_days`` are the
    days of injection, and one average injection pressure per row (None if
    unknown). Bottomhole pressure gives Hall's relation with injectivity. The
    integral adds (pressure - ``reservoir_pressure_psi``) times injecting days.
    ``"omitted"`` adds the pressure alone, so the slope then also moves with the
    injection rate. Both pressures must share one reference (absolute or gauge).
    ``prior_volume`` is what was injected before the first row, in the history's
    volume unit. The derivative is d(integral)/dln(cumulative volume).

    Periods with missing data add to neither axis. Slopes between later points
    keep their meaning, but the cumulative values are then lower than the true
    ones and ``after_omitted_data`` is set. The result does not say why the slope
    changes: skin, fracturing, fluid banks, reservoir pressure, another injected
    fluid or bad pressures can all bend the curve.

    A history in which no period can be used is refused with ``insufficient_points``;
    ``context["excluded"]`` counts the periods by reason.
    """
    if isinstance(reservoir_pressure_psi, str):
        if reservoir_pressure_psi != "omitted":
            raise WellkitError("reservoir_pressure_psi must be a pressure or 'omitted', "
                               f"got {shown(reservoir_pressure_psi)}",
                               code="invalid_pressure", field="reservoir_pressure_psi")
        reference, reservoir = "omitted", 0.0
    else:
        reference = reservoir = _finite(reservoir_pressure_psi, "reservoir_pressure_psi",
                                        "invalid_pressure", minimum=0)
    prior = _finite(prior_volume, "prior_volume", "invalid_volume", minimum=0)
    smoothing = _finite(smoothing_decades, "smoothing_decades", "invalid_smoothing", minimum=0)
    rows = _rows(injection_history, "injection_history")
    pressures = tuple(_iterable(pressures_psi, "pressures_psi", code="invalid_pressure"))
    if len(pressures) != len(rows):
        raise WellkitError(f"pressures_psi needs one value per period, got {len(pressures)} for "
                           f"{len(rows)} periods", code="shape_mismatch", field="pressures_psi")

    volume, integral = Fraction(prior), Fraction(0)
    omitted = False
    values, excluded = [], []
    for index, (row, pressure) in enumerate(zip(rows, pressures)):
        if pressure is not None:
            pressure = _finite(pressure, f"pressures_psi[{index}]", "invalid_pressure", minimum=0)
        reason = _hall_exclusion(row)
        if reason is None and pressure is None:
            reason = "missing_pressure"
        if reason:
            excluded.append(ExcludedPeriod(row.elapsed_days, reason))
            omitted = omitted or reason != "closed"
            continue
        difference = _representable(pressure - reservoir, f"pressures_psi[{index}]")
        volume += Fraction(row.volume)
        integral += Fraction(difference) * Fraction(row.active_days)
        try:
            point = (row.elapsed_days, float(row.active_days), float(volume), difference,
                     float(integral), omitted, row.volume > 0)
        except OverflowError as exc:
            raise WellkitError(f"cumulative values exceed floating-point range in the period from {_start(row)}", code="numeric_range",
                               field=f"injection_history[{index}]") from exc
        values.append(point)
    if not values:
        counts = dict(sorted(Counter(item.reason for item in excluded).items()))
        advice = (". A period needs active_days, its days of injection"
                  if "missing_exposure" in counts else "")
        raise WellkitError(
            "no period can be used, so the Hall plot would be empty. Periods excluded: "
            + ", ".join(f"{reason} {count}" for reason, count in counts.items()) + advice,
            code="insufficient_points", field="injection_history",
            context={"value": 0, "unit": "periods", "excluded": counts})

    # ln(W) needs positive volumes that increase: rows that add no volume get no derivative.
    usable = []
    for index, point in enumerate(values):
        if point[6] and (not usable or point[2] > values[usable[-1]][2]):
            usable.append(index)
    derivatives = dict(zip(usable, _derivative([values[i][2] for i in usable],
                                               [values[i][4] for i in usable], smoothing)))
    points = tuple(
        HallPoint(day, days, total, difference, area, *derivatives.get(index, (None, False)), after)
        for index, (day, days, total, difference, area, after, _) in enumerate(values)
    )
    return HallPlot(reference, prior, smoothing, points, tuple(excluded))


def hall_slope(plot: HallPlot, *, start_volume: float, stop_volume: float) -> HallSlope:
    """Fit a straight line to the Hall points with cumulative volume in the window.

    Both ends are inclusive. ``first_volume`` and ``last_volume`` give the data
    actually used, and nothing is extrapolated. With a reservoir pressure and
    bottomhole pressures the slope is pressure difference over rate, the inverse
    of the injectivity index averaged over the window. With ``"omitted"`` it is
    pressure over rate and is not an injectivity. Errors in cumulative data are
    correlated, so the residual is not a confidence interval.

    ``diagnostics`` holds ``nonpositive_pressure_difference`` when a period inside the fitted
    line injected for some days at a pressure not above ``reservoir_pressure_psi``. Water does
    not enter the reservoir against a higher pressure, so the two pressures probably differ in
    depth or reference and the slope is not the inverse of an injectivity. With ``"omitted"``
    there is no reservoir pressure to compare and nothing is reported.
    """
    if not isinstance(plot, HallPlot):
        raise WellkitError(f"plot must be a HallPlot, got {type(plot).__name__}",
                           code="invalid_history", field="plot")
    start = _finite(start_volume, "start_volume", "invalid_window", minimum=0)
    stop = _finite(stop_volume, "stop_volume", "invalid_window", minimum=0)
    if not start < stop:
        raise WellkitError(f"window needs start_volume < stop_volume, got {start} and {stop}",
                           code="invalid_window", field="stop_volume")
    chosen = [point for point in plot.points if start <= point.cumulative_volume <= stop]
    x = [Fraction(point.cumulative_volume) for point in chosen]
    y = [Fraction(point.pressure_integral_psi_days) for point in chosen]
    if len(set(x)) < 2:
        raise WellkitError(f"window [{start}, {stop}] holds {len(set(x))} distinct cumulative volumes, "
                           "a slope needs 2", code="insufficient_points", field="start_volume")
    mean_x, mean_y = sum(x) / len(x), sum(y) / len(y)
    slope = (sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
             / sum((a - mean_x) ** 2 for a in x))
    intercept = mean_y - slope * mean_x
    try:
        residuals = [float(b - intercept - slope * a) for a, b in zip(x, y)]
        result = float(slope), float(intercept), sqrt(fsum(r * r for r in residuals) / len(residuals))
    except OverflowError as exc:
        raise WellkitError("the fitted line exceeds floating-point range", code="numeric_range",
                           field="plot") from exc
    spans = any(item.reason != "closed"
                and chosen[0].elapsed_days < item.elapsed_days < chosen[-1].elapsed_days
                for item in plot.excluded)
    # The first chosen point only sets the level of the line: its period does not move the slope.
    against = plot.reservoir_pressure_psi != "omitted" and any(
        point.injecting_days > 0 and point.pressure_difference_psi <= 0 for point in chosen[1:])
    return HallSlope(*result, len(chosen), chosen[0].cumulative_volume, chosen[-1].cumulative_volume,
                     spans, ("nonpositive_pressure_difference",) if against else ())
