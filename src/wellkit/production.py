"""Fit and forecast surface oil volumes with one explicit calendar cutoff."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from logging import getLogger
from math import exp, fsum, isfinite
from statistics import median
from sys import float_info
from typing import TYPE_CHECKING, Literal, NoReturn

from . import decline
from ._errors import WellkitError, _naming
from ._kernels.decline.arps_free_b import FitError as _FreeBFitError
from ._kernels.decline.arps_general_fit import FitError as _HyperbolicFitError
from ._kernels.decline.arps_monthly import FitError as _ExponentialFitError
from ._kernels.decline.arps_monthly import Model as _ExponentialModel
from ._kernels.decline.arps_monthly import (
    _finite_number,
    _forecast_start,
    _next,
    _validate_max_decline,
)
from ._kernels.decline.arps_monthly import prepare as _prepare
from ._kernels.decline.conventions import effective_to_nominal as _effective_to_nominal
from ._kernels.decline.monthly_thm import MonthlyTHMFit as _MonthlyTHMFit
from ._kernels.decline.monthly_thm import fit_first_peak as _fit_first_peak
from ._kernels.decline.segmented_thm import _Segment
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._removed import refuse_removed_member as _refuse_removed_member
from ._removed import refuse_removed_method as _refuse_removed_method
from ._removed import refuses_removed_arguments as _refuses_removed_arguments
from ._validation import _iterable, point_out, shown
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "AvailabilityForecast",
    "AvailabilityVolume",
    "MonthlyComparison",
    "MonthlyComparisonRow",
    "MonthlyFallbackForecast",
    "MonthlyForecast",
    "MonthlyTotal",
    "MonthlyTotals",
    "PersistenceForecast",
    "PersistenceOnly",
    "PersistenceRow",
    "ScenarioVolume",
    "VolumeCalibration",
    "VolumeInterval",
    "compare_monthly",
    "compare_monthly_or_persistence",
    "forecast_monthly",
    "forecast_monthly_with_availability",
    "forecast_monthly_with_fallback",
    "monthly_volumes_from_daily",
    "persist_monthly",
    "project_monthly_from_recent_rates",
    "volume_prediction_interval",
]


@dataclass(frozen=True)
class MonthlyForecast:
    """The fitted history, excluded month labels, and projection from the cutoff."""

    fit: decline.MonthlyFit | decline.WeightedMonthlyFit | decline.FreeBMonthlyFit
    used_months: tuple[date, ...]
    excluded_months: tuple[date, ...]
    forecast: tuple[decline.ForecastRow, ...]
    volume_unit: str = field(default="bbl", init=False)
    rate_unit: str = field(default="bbl/d", init=False)
    volume_basis: str = field(default="surface", init=False)


@dataclass(frozen=True)
class MonthlyComparisonRow:
    """Projected surface volumes in bbl for one complete calendar month."""

    month_end: date
    fitted_bbl: float
    rescaled_bbl: float
    persistence_bbl: float


@dataclass(frozen=True)
class MonthlyComparison:
    """One fitted forecast, its last-month residual, and two comparison scenarios."""

    fitted: MonthlyForecast
    last_observed: decline.MonthlyVolume
    last_fitted_bbl: float
    last_residual_bbl: float
    scale_factor: float
    rows: tuple[MonthlyComparisonRow, ...]


@dataclass(frozen=True)
class PersistenceRow:
    """Surface volume in bbl at the last observed calendar-day average rate."""

    month_end: date
    persistence_bbl: float


@dataclass(frozen=True)
class PersistenceOnly:
    """Calendar-rate reference and reason for a rejected monthly fit."""

    as_of: date
    last_observed: decline.MonthlyVolume
    months_since_last_observation: int
    fit_error_code: str
    rows: tuple[PersistenceRow, ...]
    review_required: Literal[True] = field(default=True, init=False)
    volume_unit: str = field(default="bbl", init=False)
    volume_basis: str = field(default="surface", init=False)


@dataclass(frozen=True)
class MonthlyTotal:
    """One calendar month of daily reports. reported_volume is in the unit supplied.

    reported_days, null_days and absent_days add to the days of the month up to
    through. zero_days are reported days whose volume is 0. exclusion is None
    only when every day of a finished month is known.
    """

    month: date
    reported_days: int
    zero_days: int
    null_days: int
    absent_days: int
    reported_volume: float
    exclusion: Literal["in_progress", "no_reports", "missing_days"] | None


@dataclass(frozen=True)
class MonthlyTotals:
    """Every calendar month from the first report to the month of through."""

    through: date
    absent_day: Literal["unknown", "closed"]
    months: tuple[MonthlyTotal, ...]

    @property
    def history(self) -> tuple[decline.MonthlyVolume, ...]:
        """The months with no exclusion, for a surface volume in bbl."""
        return tuple(decline.MonthlyVolume(row.month, row.reported_volume)
                     for row in self.months if row.exclusion is None)

    @property
    def as_of(self) -> date:
        """The last month end on or before through."""
        through = self.through
        if through.day == monthrange(through.year, through.month)[1]:
            return through
        if through.replace(day=1) == date.min:
            raise WellkitError(f"no month end exists on or before through = {through}",
                               code="calendar_domain", field="through")
        return through.replace(day=1) - timedelta(days=1)


def _daily_rows(days: Iterable[tuple[date, float | None]], through: date) -> dict[date, float | None]:
    """The rows on or before through by day, refusing what cannot be read."""

    def refuse(message: str, code: str) -> NoReturn:
        raise WellkitError(message, code=code, field="days")

    try:
        pairs = iter(days)
    except TypeError:
        refuse(f"days must be iterable, got {shown(days)}", "invalid_observation")
    rows: dict[date, float | None] = {}
    for index, row in enumerate(pairs):
        try:
            day, value = row
        except (TypeError, ValueError):
            refuse(f"days must hold (date, volume) pairs, got {shown(row)} in days[{index}]",
                   "invalid_observation")
        if type(day) is not date:
            refuse(f"expected datetime.date (no time component), got {shown(day)} in days[{index}]",
                   "date_required")
        if day > through:
            continue
        if day in rows:
            refuse(f"day {day} is repeated in days[{index}], with {shown(value)} after "
                   f"{shown(rows[day])}. Send one row for each day", "duplicate_date")
        if value is not None and not (_finite_number(value) and value >= 0):
            refuse(f"a volume must be finite and nonnegative, got {shown(value)} in days[{index}]. "
                   "Use None for a missing value, also in place of a pandas NaN", "invalid_volume")
        rows[day] = value
    return rows


def monthly_volumes_from_daily(
    days: Iterable[tuple[date, float | None]],
    *,
    through: date,
    absent_day: Literal["unknown", "closed"] = "unknown",
) -> MonthlyTotals:
    """Sum daily volumes by calendar month and mark the months that are not complete.

    days holds (date, volume) pairs in any order, for one well or lease and one
    phase, in any one volume unit. A volume of 0 is a measurement. None is
    unknown. through is the last day whose report should have arrived; later
    rows are ignored after their date is checked.

    A day without a row is unknown. With absent_day="closed" it adds no volume,
    but only between the first and the last row, in a month that has a row. A
    month is excluded as in_progress, no_reports or missing_days, in that order
    of precedence. No missing day is estimated and no volume is scaled.

    history is for oil or water in bbl. For gas, take reported_volume from the
    months whose exclusion is None. For a month left out after the peak,
    forecast_monthly_with_fallback reports missing_month and uses the recent
    rate instead of a curve.
    This function cannot tell whether an absent day was closed or lost, nor
    whether a reported volume is right.
    """
    if type(through) is not date:
        raise WellkitError(f"through must be a datetime.date without a time, got {shown(through)}",
                           code="date_required", field="through")
    if (through.year, through.month) == (date.max.year, 12):
        raise WellkitError(f"through = {through} is in a month whose end cannot be computed",
                           code="calendar_domain", field="through")
    if not isinstance(absent_day, str) or absent_day not in ("unknown", "closed"):
        raise WellkitError(f"absent_day must be 'unknown' or 'closed', got {shown(absent_day)}",
                           code="invalid_options", field="absent_day")
    rows = _daily_rows(days, through)
    if not rows:
        raise WellkitError("days has no row on or before through", code="insufficient_data", field="days")
    first, last = min(rows), max(rows)
    by_month: dict[date, list[float | None]] = {}
    for day, value in rows.items():
        by_month.setdefault(day.replace(day=1), []).append(value)
    months = []
    month = first.replace(day=1)
    while month <= through:
        length = monthrange(month.year, month.month)[1]
        end = month.replace(day=length)
        stop = min(end, through)
        values = by_month.get(month, [])
        reported = [value for value in values if value is not None]
        null_days = len(values) - len(reported)
        absent_days = stop.day - len(values)
        unknown = null_days + absent_days
        if absent_day == "closed" and values:
            unknown -= (min(stop, last) - max(month, first)).days + 1 - len(values)
        try:
            volume = fsum(reported)
        except OverflowError:
            raise WellkitError(f"the sum of the month {month} exceeds floating-point range",
                               code="numeric_range", field="days") from None
        exclusion: Literal["in_progress", "no_reports", "missing_days"] | None = (
            "in_progress" if through < end else "no_reports" if not values
            else "missing_days" if unknown else None)
        months.append(MonthlyTotal(month, len(reported), sum(value == 0 for value in reported),
                                   null_days, absent_days, volume, exclusion))
        month = end + timedelta(days=1)
    return MonthlyTotals(through, absent_day, tuple(months))


def forecast_monthly(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential
    | decline.WeightedExponential
    | decline.Hyperbolic
    | decline.FreeB,
    *,
    as_of: date,
    months: int,
    start: date | None = None,
) -> MonthlyForecast:
    """Fit complete months through as_of and project months after that month end.

    start is an optional inclusive month start. The first forecast row marks
    as_of with zero incremental and cumulative production.
    """
    fitted, _ = _fit_and_forecast(
        history, model, as_of=as_of, months=months, start=start
    )
    return fitted


def compare_monthly(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential
    | decline.WeightedExponential
    | decline.Hyperbolic
    | decline.FreeB,
    *,
    as_of: date,
    months: int,
    start: date | None = None,
) -> MonthlyComparison:
    """Compare the fitted curve with monthly-volume scaling and persistence.

    Both alternatives use the last observation in the fit window. The residual
    is observed minus fitted, and the scale factor is observed divided by fitted.
    Persistence holds the last observed monthly average daily rate constant.
    Rows cover the complete months after as_of.
    """
    fitted, last_observed = _fit_and_forecast(
        history, model, as_of=as_of, months=months, start=start
    )
    curve = fitted.fit.model
    month = last_observed.month
    observed_days = monthrange(month.year, month.month)[1]
    observed_bbl = float(last_observed.volume_bbl)
    last_fitted_bbl = curve.volume(month, month + timedelta(days=observed_days))
    if not isfinite(last_fitted_bbl) or last_fitted_bbl <= 0:
        raise WellkitError(
            f"last fitted monthly volume must be finite and positive (month {month})",
            code="numeric_range",
        )
    scale_factor = observed_bbl / last_fitted_bbl
    if not isfinite(scale_factor) or scale_factor <= 0:
        raise WellkitError(
            "monthly scale factor must be finite and positive", code="numeric_range"
        )

    # Integrate per observed barrel before multiplying by the measured total.
    # Rounding a tiny observation to a daily rate first can erase an entire month.
    unit = decline.scale_to_monthly_volume(
        curve, observation=decline.MonthlyVolume(month, 1.0)
    )
    rows = []
    day = timedelta(days=1)
    for previous, row in pairwise(fitted.forecast):
        begin = previous.month_end + day
        end = row.month_end + day
        rescaled_bbl = observed_bbl * unit.volume(begin, end)
        persistence_bbl = _persisted_volume(
            observed_bbl, observed_days, row.month_end.day
        )
        # Every scenario starts from a positive total and stays positive at
        # finite times. A rounded zero would look like a physical shut-in.
        volumes = (row.volume_bbl, rescaled_bbl, persistence_bbl)
        if not all(isfinite(value) and value > 0 for value in volumes):
            raise WellkitError(
                f"comparison volumes must be finite and positive (month {begin})", code="numeric_range"
            )
        rows.append(MonthlyComparisonRow(row.month_end, *volumes))
    return MonthlyComparison(
        fitted=fitted,
        last_observed=last_observed,
        last_fitted_bbl=last_fitted_bbl,
        last_residual_bbl=observed_bbl - last_fitted_bbl,
        scale_factor=scale_factor,
        rows=tuple(rows),
    )


def compare_monthly_or_persistence(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential
    | decline.WeightedExponential
    | decline.Hyperbolic
    | decline.FreeB,
    *,
    as_of: date,
    months: int,
    start: date | None = None,
) -> MonthlyComparison | PersistenceOnly:
    """Keep a calendar-rate reference for review if the monthly fit is rejected.

    A persistence-only result requires a valid request with at least one
    observation. Projection and comparison errors still raise WellkitError.
    """
    stop = _forecast_start(as_of, months)
    observations = tuple(_iterable(history, "history", code="invalid_observation"))
    try:
        return compare_monthly(
            observations, model, as_of=as_of, months=months, start=start
        )
    except (_ExponentialFitError, _HyperbolicFitError, _FreeBFitError) as exc:
        if exc.code is None:
            raise
        if type(model) is decline.Exponential:
            _validate_max_decline(model.max_decline_per_day)
        data = _prepare(observations, start=start, stop=stop)
        return _persistence_only(
            data.observations[-1],
            as_of=as_of,
            forecast_start=stop,
            months=months,
            fit_error_code=exc.code,
        )


def _persisted_volume(
    observed_bbl: float, observed_days: int, future_days: int
) -> float:
    return observed_bbl * (future_days / observed_days)


def _persistence_only(
    last_observed: decline.MonthlyVolume,
    *,
    as_of: date,
    forecast_start: date,
    months: int,
    fit_error_code: str,
) -> PersistenceOnly:
    reference = _persistence_forecast(
        last_observed, as_of=as_of, forecast_start=forecast_start, months=months
    )
    return PersistenceOnly(
        as_of=reference.as_of,
        last_observed=reference.last_observed,
        months_since_last_observation=reference.months_since_last_observation,
        fit_error_code=fit_error_code,
        rows=reference.rows,
    )


@dataclass(frozen=True)
class PersistenceForecast:
    """Reference based on the latest total in the requested observation window."""

    as_of: date
    last_observed: decline.MonthlyVolume
    months_since_last_observation: int
    rows: tuple[PersistenceRow, ...]
    volume_unit: str = field(default="bbl", init=False)
    volume_basis: str = field(default="surface", init=False)


def persist_monthly(
    history: Iterable[decline.MonthlyVolume],
    *,
    as_of: date,
    months: int,
    start: date | None = None,
) -> PersistenceForecast:
    """Carry the most recent calendar-day average into future months."""
    stop = _forecast_start(as_of, months)
    data = _prepare(history, start=start, stop=stop)
    return _persistence_forecast(
        data.observations[-1], as_of=as_of, forecast_start=stop, months=months
    )


def _persistence_forecast(
    last_observed: decline.MonthlyVolume,
    *,
    as_of: date,
    forecast_start: date,
    months: int,
) -> PersistenceForecast:
    month = last_observed.month
    observed_days = monthrange(month.year, month.month)[1]
    observed_bbl = float(last_observed.volume_bbl)
    rows = []
    begin = forecast_start
    for _ in range(months):
        end = _next(begin)
        volume = _persisted_volume(observed_bbl, observed_days, (end - begin).days)
        if not isfinite(volume) or (volume == 0 and last_observed.volume_bbl > 0):
            raise WellkitError(
                f"persistence volume is outside the numeric range (month {begin})", code="numeric_range"
            )
        rows.append(PersistenceRow(end - timedelta(days=1), volume))
        begin = end
    return PersistenceForecast(
        as_of=as_of,
        last_observed=last_observed,
        months_since_last_observation=(
            (as_of.year - month.year) * 12 + as_of.month - month.month
        ),
        rows=tuple(rows),
    )


def _fit_and_forecast(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential
    | decline.WeightedExponential
    | decline.Hyperbolic
    | decline.FreeB,
    *,
    as_of: date,
    months: int,
    start: date | None,
) -> tuple[MonthlyForecast, decline.MonthlyVolume]:
    stop = _forecast_start(as_of, months)
    observations = tuple(_iterable(history, "history", code="invalid_observation"))
    try:
        fit = decline.fit_monthly(observations, model, start=start, stop=stop)
        forecast = decline.forecast(fit.model, as_of=as_of, months=months)
    except WellkitError:
        raise
    except OverflowError as exc:
        raise WellkitError(
            "unrepresentable fit or projection", code="numeric_range"
        ) from exc
    except (TypeError, ValueError) as exc:
        raise WellkitError("invalid fit or projection", code="invalid_input") from exc

    used = []
    excluded = []
    for observation in observations:
        if fit.model.anchor <= observation.month < stop:
            used.append(observation)
        else:
            excluded.append(observation.month)
    used.sort(key=lambda observation: observation.month)
    fitted = MonthlyForecast(
        fit,
        tuple(observation.month for observation in used),
        tuple(sorted(excluded)),
        forecast,
    )
    return fitted, used[-1]


@dataclass(frozen=True)
class AvailabilityVolume:
    """Calendar-month oil and observed operating hours, or None when unknown."""

    observation: decline.MonthlyVolume
    on_stream_hours: float | None


@dataclass(frozen=True)
class ScenarioVolume:
    """Projected surface oil in bbl over a full calendar month."""

    month_end: date
    volume_bbl: float


@dataclass(frozen=True)
class AvailabilityForecast:
    """Exponential fit of full-availability equivalents and a future scenario."""

    full_availability: MonthlyForecast
    omitted_months: tuple[date, ...]
    future_fraction: float
    rows: tuple[ScenarioVolume, ...]


def _availability_fraction(value: float) -> float:
    if not _finite_number(value) or not 0 <= value <= 1:
        raise WellkitError(
            "availability fraction must be in [0, 1]", code="invalid_availability"
        )
    fraction = float(value)
    if (fraction == 0 and value > 0) or (fraction == 1 and value < 1):
        raise WellkitError(
            "availability fraction is outside floating-point range",
            code="numeric_range",
        )
    return fraction


def _nonnegative_float(value: float) -> float:
    """Convert an already validated value without replacing a positive value by zero."""
    result = float(value)
    if value > 0 and result == 0:
        raise WellkitError(
            "positive input is below floating-point range", code="numeric_range"
        )
    return result


def forecast_monthly_with_availability(
    history: Iterable[AvailabilityVolume],
    *,
    as_of: date,
    months: int,
    future_fraction: float,
    start: date | None = None,
) -> AvailabilityForecast:
    """Adjust historical volumes for observed uptime and evaluate a scenario."""
    stop = _forecast_start(as_of, months)
    fraction = _availability_fraction(future_fraction)
    observations = []
    hours = {}
    for index, row in enumerate(_iterable(history, "history", code="invalid_observation")):
        if not isinstance(row, AvailabilityVolume) or not isinstance(
            row.observation, decline.MonthlyVolume
        ):
            raise WellkitError(
                f"history must contain AvailabilityVolume records, but history[{index}] is {type(row).__name__}",
                code="invalid_observation",
            )
        obs = row.observation
        observations.append(obs)
        if type(obs.month) is date:
            hours[obs.month] = row.on_stream_hours
    data = _prepare(observations, start=start, stop=stop)

    normalized = []
    omitted = []
    for obs in data.observations:
        active = hours[obs.month]
        calendar_hours = 24 * monthrange(obs.month.year, obs.month.month)[1]
        if active is not None:
            if not _finite_number(active) or not 0 <= active <= calendar_hours:
                raise WellkitError(
                    f"hours must fit the calendar month {obs.month}: expected 0 to "
                    f"{calendar_hours}, got {shown(active)}", code="invalid_availability"
                )
            if active == 0 and obs.volume_bbl > 0:
                raise WellkitError(
                    f"positive volume with zero hours in {obs.month}: {obs.volume_bbl} bbl", code="invalid_availability"
                )
        if active is None or active == 0:
            omitted.append(obs.month)
            continue
        with _naming(obs.month):
            volume_bbl = _nonnegative_float(obs.volume_bbl)
            known_hours = _nonnegative_float(active)
        try:
            volume = float(
                Fraction(volume_bbl) * calendar_hours / Fraction(known_hours)
            )
        except OverflowError as exc:
            raise WellkitError(
                f"normalized volume of {obs.month} exceeds floating-point range", code="numeric_range"
            ) from exc
        normalized.append(decline.MonthlyVolume(obs.month, volume))

    fitted = forecast_monthly(
        normalized, decline.Exponential(), as_of=as_of, months=months, start=start
    )
    curve = fitted.fit.model
    exponential = _ExponentialModel(
        curve.anchor, curve.q0_bbl_day, curve.decline_per_day
    )
    rows = []
    day = timedelta(days=1)
    for previous, row in pairwise(fitted.forecast):
        volume = row.volume_bbl * fraction
        if volume < float_info.min and fraction > 0:
            volume = exponential._scaled_volume(
                previous.month_end + day, row.month_end + day, fraction
            )
        if volume == 0 and fraction > 0:
            raise WellkitError(
                f"scenario volume of {row.month_end.replace(day=1)} is below floating-point range", code="numeric_range"
            )
        rows.append(ScenarioVolume(row.month_end, volume))
    return AvailabilityForecast(fitted, tuple(omitted), fraction, tuple(rows))


def project_monthly_from_recent_rates(
    previous: decline.MonthlyVolume,
    latest: decline.MonthlyVolume,
    *,
    last_on_stream_fraction: float,
    coefficients: Iterable[tuple[float, float, float]],
) -> tuple[ScenarioVolume, ...]:
    """Project monthly volumes using two calendar rates and caller-supplied coefficients."""
    data = _prepare((previous, latest))
    if _next(previous.month) != latest.month:
        raise WellkitError(
            f"expected consecutive previous and latest months, got {previous.month} and {latest.month}", code="invalid_window"
        )
    fraction = _availability_fraction(last_on_stream_fraction)
    volumes = []
    for row in data.observations:
        with _naming(row.month):
            volumes.append(_nonnegative_float(row.volume_bbl))
    prior_volume, last_volume = volumes
    if fraction == 0 and last_volume > 0:
        raise WellkitError(
            f"positive volume with zero availability in {latest.month}", code="invalid_availability"
        )
    weights = tuple(
        _iterable(coefficients, "coefficients", code="invalid_coefficients")
    )
    begin = _next(latest.month)
    _forecast_start(begin - timedelta(days=1), len(weights))
    # Round only the final monthly volume. A tiny exposure can underflow
    # before a large coefficient restores the product to a finite range.
    prior_rate = (
        Fraction(prior_volume)
        / monthrange(previous.month.year, previous.month.month)[1]
    )
    last_rate = (
        Fraction(last_volume) / monthrange(latest.month.year, latest.month.month)[1]
    )
    active = Fraction(fraction)
    rates = (last_rate, prior_rate * active, prior_rate * (1 - active))
    rows = []
    for index, weight in enumerate(weights):
        if (
            not isinstance(weight, (tuple, list))
            or len(weight) != 3
            or not all(_finite_number(value) and value >= 0 for value in weight)
        ):
            raise WellkitError(
                f"expected triples of finite nonnegative coefficients, got {shown(weight)} "
                f"in coefficients[{index}]",
                code="invalid_coefficients",
            )
        end = _next(begin)
        exact_volume = (end - begin).days * sum(
            rate * Fraction(_nonnegative_float(value))
            for rate, value in zip(rates, weight, strict=True)
        )
        try:
            volume = float(exact_volume)
        except OverflowError as exc:
            raise WellkitError(
                f"projected volume of {begin} exceeds floating-point range", code="numeric_range"
            ) from exc
        if not isfinite(volume) or (volume == 0 and exact_volume > 0):
            raise WellkitError(
                f"projected volume of {begin} is outside floating-point range", code="numeric_range"
            )
        rows.append(ScenarioVolume(end - timedelta(days=1), volume))
        begin = end
    return tuple(rows)


# The assumed decline: loss of the rate above the base in the first year, Arps b and months of the base.
_FIRST_YEAR_LOSS = 0.65
_ASSUMED_B = 1.0
_BASE_MONTHS = 12


def _assumed_decline(
    history: Iterable[decline.MonthlyVolume], *, as_of: date, months: int
) -> tuple[Literal["assumed_decline", "last_rate"], tuple[ScenarioVolume, ...]]:
    """Decline the part of the last rate above an earlier base, or repeat a last rate at the base.

    The base is the median rate of up to 12 reported months before the latest highest rate. The part
    above it declines from that peak month and loses 65 % in one year with b = 1: the middle of the
    60 to 70 % first-year decline that EIA reported for Eagle Ford wells in 2014. It was not tuned.
    """
    stop = _forecast_start(as_of, months)
    rows = _prepare(history, stop=stop).observations
    rates = tuple(
        float(row.volume_bbl) / monthrange(row.month.year, row.month.month)[1] for row in rows
    )
    if any(rate == 0 and row.volume_bbl > 0 for row, rate in zip(rows, rates, strict=True)):
        raise WellkitError("monthly average rate rounds to zero", code="numeric_range")

    peak = max(range(len(rates)), key=lambda index: (rates[index], index))
    base = median(rates[max(0, peak - _BASE_MONTHS):peak]) if peak else 0.0
    excess = rates[-1] - base
    last = rows[-1]
    if excess <= 0:
        return "last_rate", _last_rate(last, as_of=as_of, forecast_start=stop, months=months)

    curve = _Segment(0, _effective_to_nominal(_FIRST_YEAR_LOSS, interval=365.25, b=_ASSUMED_B), _ASSUMED_B)
    origin = _month_middle(rows[peak].month)
    last_decay, _ = curve.state(_month_middle(last.month) - origin)
    projected = []
    begin = stop
    for _ in range(months):
        end = _next(begin)
        decay, _ = curve.state(_month_middle(begin) - origin)
        volume = (base + excess * exp(last_decay - decay)) * (end - begin).days
        if not isfinite(volume) or volume == 0:
            raise WellkitError("projected volume is outside floating-point range", code="numeric_range")
        projected.append(ScenarioVolume(end - timedelta(days=1), volume))
        begin = end
    return "assumed_decline", tuple(projected)


def _last_rate(last: decline.MonthlyVolume, **request) -> tuple[ScenarioVolume, ...]:
    rows = _persistence_forecast(last, **request).rows
    return tuple(ScenarioVolume(row.month_end, row.persistence_bbl) for row in rows)


# The recommended forecast reads this many calendar months up to as_of. It declines the recent rate by the
# yearly change of the row of the well, from the table of the 24-month sealed test of Wellkit Lab.
_WINDOW_MONTHS = 60
_NEW_WELL_CHANGE = -0.4511554887171517
_YOUNG_WELL_CHANGE = -0.3096577932948017
_OTHER_CHANGE = -0.08935584246798628


@dataclass(frozen=True)
class MonthlyFallbackForecast:
    """Monthly surface oil volumes, the method that produced them and reasons to doubt them.

    ``source`` says what issued the volumes: ``blend``, the mean of a fitted curve and the declining
    rate; ``fit``, one fitted curve; ``assumed_decline`` or ``declining_rate``, no curve; ``last_rate``,
    the last rate repeated. ``blended_decline`` never says ``fit`` or ``last_rate``, and ``lease_scaled``
    never says ``blend`` or ``declining_rate``. Later releases may add methods, sources and codes, so
    handle a value you do not know.

    ``diagnostics`` names reasons to doubt the answer. A code reports, it does not act.
    ``recent_level_used`` and ``recent_start_assumed`` name a choice that the method made. An empty
    tuple does not mean that the forecast is accurate.

    - ``last_report_zero``: the last reported volume is zero.
    - ``last_month_low``: the last daily rate is under the median of up to six reports before it,
      divided by 1.5. It cannot tell a partial month from a real drop.
    - ``last_report_old``: the last report is more than two months before ``as_of``.
    - ``beyond_tested_horizon``: more than 24 months were requested of ``blended_decline``, or more
      than six of ``lease_scaled``.
    - ``kept_fixed_fit``: the lease-scaled fit failed and Recipe P supplied the curve.
    - ``recent_level_used``: the last rate is under half the median of the six before it, so the
      declining rate starts from the median of the last six.
    - ``short_history``: fewer than 24 reported months in the 60 that were read.
    - ``recent_start_assumed``: the first report is in the fifth month of those 60 or later and there
      are fewer than 48, so the well was read as a new one. Check that it really started there. If
      the file is cut, send all 60 months or use ``lease_scaled``.

    The last three never appear with ``lease_scaled``.

    ``curve_parameters`` and ``parameters_at_bound`` describe the fitted curve only, and are empty
    without one. They do not carry the date of age zero. They do not reproduce the volumes when
    ``source`` is ``blend``.

    The record does not say how wrong the forecast can be. The fields are stable. The wording of
    ``fit_failure_message`` is not.
    """

    as_of: date
    method: Literal["blended_decline", "lease_scaled"]
    source: Literal["blend", "fit", "assumed_decline", "declining_rate", "last_rate"]
    last_observed: decline.MonthlyVolume
    months_since_last_observation: int
    forecast: tuple[ScenarioVolume, ...]
    fit_failure_code: str | None
    fit_failure_message: str | None
    diagnostics: tuple[str, ...]
    curve_parameters: tuple[tuple[str, float], ...]
    parameters_at_bound: tuple[tuple[str, Literal["lower", "upper"]], ...]
    _kept_fixed_fit_reason: str | None = field(default=None, repr=False, compare=False)

    def __setstate__(self, state: dict) -> None:
        if "diagnostics" not in state:
            raise WellkitError(
                "this forecast was pickled by Wellkit 0.7.0 or earlier. Run the forecast again",
                code="unsupported_serialization",
            )
        self.__dict__.update(state)

    def __getattr__(self, name: str) -> NoReturn:
        _refuse_removed_member(name)

@_refuses_removed_arguments("production.forecast_monthly_with_fallback")
def forecast_monthly_with_fallback(
    history: Iterable[decline.MonthlyVolume],
    *,
    as_of: date,
    months: int,
    method: Literal["recommended", "blended_decline", "lease_scaled"] = "recommended",
) -> MonthlyFallbackForecast:
    """Forecast monthly surface oil from a fitted decline curve and the recent rate.

    The policy uses the reported history through as_of. For a historical
    forecast, supply only reports and revisions available at that cutoff.
    The result identifies what produced the volumes, and its diagnostics name
    reasons to doubt the history or the request.

    recommended is blended_decline today and may become a better method in a
    minor release, with a changelog entry. blended_decline is the mean of the
    fitted decline curve and the recent rate, which declines as similar leases
    did. It reads the last 60 calendar months up to as_of. A file that is cut
    makes an old well look new, and its forecast too low. One sealed test on
    Texas oil leases covers it at 6, 12 and 24 months: at 24 the median error
    of a lease was 40.55 % and the total was 10.5 % low. The figures at 6 and
    12 months used a slightly different table. Beyond 24 months nothing is
    claimed.

    lease_scaled always keeps its calculation. It bounds the starting rate by
    the highest reported rate. It tries that second fit only after Recipe P, a
    fit with a starting rate of 10 to 10,000 bbl/d, succeeds, and keeps Recipe P
    if the second fit fails. After a refusal of Recipe P, the last rate above an
    earlier base loses 65 % in its first year, or the last rate is repeated.

    Neither method gives a range of error, knows whether the well will keep
    producing, or forecasts added wells. There is no evidence for gas.
    """
    if not isinstance(method, str) or method not in ("recommended", "blended_decline", "lease_scaled"):
        _refuse_removed_method(method)
        raise WellkitError("method must be 'recommended', 'blended_decline' or 'lease_scaled'",
                           code="invalid_method", field="method")
    rows = tuple(_iterable(history, "observations", code="invalid_observation"))
    if method != "lease_scaled":
        return _blended_decline(rows, as_of=as_of, months=months)
    fit, kept, failure = _curve(rows, as_of=as_of, months=months)
    if fit is None:
        source, forecast = _fallback(rows, as_of, months)
    else:
        source, forecast = "fit", tuple(ScenarioVolume(row.month_end, row.volume_bbl) for row in fit.forecast)
    return _fallback_result(rows, source, forecast, as_of=as_of, method="lease_scaled", tested_months=6,
                            fit=fit, failure=failure, kept=kept)


def _curve(
    rows: tuple[decline.MonthlyVolume, ...], *, as_of: date, months: int
) -> tuple[_MonthlyTHMFit | None, str | None, WellkitError | None]:
    """The lease-scaled curve and why Recipe P's was kept, or the refusal that leaves no curve."""
    try:
        fixed = _fit_first_peak(rows, as_of=as_of, months=months)
    except WellkitError as error:
        if error.code not in ("insufficient_data", "fit_failed", "numeric_range", "missing_month"):
            raise
        return None, None, error
    fit, kept = _lease_scaled_fit(rows, fixed, as_of=as_of, months=months)
    return fit, kept, None


def _months_after(month: date, count: int) -> date:
    """The first day of the month ``count`` months after ``month``, never before year 1."""
    year, index = divmod(max(month.year * 12 + month.month - 1 + count, 12), 12)
    return date(year, index + 1, 1)


def _blended_decline(
    rows: tuple[decline.MonthlyVolume, ...], *, as_of: date, months: int
) -> MonthlyFallbackForecast:
    """The mean of the lease-scaled curve and the declining recent rate. The order of the steps is fixed."""
    # Every month up to as_of is validated, also those that the window then drops.
    reported = _prepare(rows, stop=_forecast_start(as_of, months)).observations
    start = _months_after(as_of, 1 - _WINDOW_MONTHS)
    window = tuple(row for row in reported if row.month >= start)
    if not window:
        raise WellkitError(
            f"no report in the {_WINDOW_MONTHS} months up to as_of {as_of}. "
            f"The last reported month is {reported[-1].month}",
            code="insufficient_data", field="history")
    fit, kept, failure = _curve(window, as_of=as_of, months=months)
    base_source, base = _fallback(window, as_of, months)

    rates = tuple(float(row.volume_bbl) / monthrange(row.month.year, row.month.month)[1] for row in window)
    recent_level_used = len(rates) > 1 and rates[-1] < 0.5 * median(rates[-7:-1])
    volumes = [row.volume_bbl for row in base]
    if recent_level_used:
        level = median(rates[-6:])
        if rates[-1] > 0:
            volumes = [volume * min(level / rates[-1], 50) for volume in volumes]
        else:
            volumes = [level * row.month_end.day for row in base]

    # A start later than the fourth month of the window is a start that the history shows.
    new = window[0].month >= _months_after(start, 4) and len(window) < 48
    change = _OTHER_CHANGE if not new else _NEW_WELL_CHANGE if len(window) < 36 else _YOUNG_WELL_CHANGE
    volumes = [volume * exp(change * k / 12) for k, volume in enumerate(volumes, 1)]
    if fit is not None:
        volumes = [(row.volume_bbl + volume) / 2 for row, volume in zip(fit.forecast, volumes, strict=True)]
    for row, volume in zip(base, volumes, strict=True):
        if not isfinite(volume):
            raise WellkitError(f"forecast volume of the month ending {row.month_end} is outside "
                               "floating-point range", code="numeric_range")

    if fit is not None:
        source = "blend"
    else:
        source = "assumed_decline" if base_source == "assumed_decline" else "declining_rate"
    forecast = tuple(ScenarioVolume(row.month_end, volume) for row, volume in zip(base, volumes, strict=True))
    notes = tuple(code for code, applies in (
        ("recent_level_used", recent_level_used),
        ("short_history", len(window) < 24),
        ("recent_start_assumed", new),
    ) if applies)
    return _fallback_result(window, source, forecast, as_of=as_of, method="blended_decline", tested_months=24,
                            fit=fit, failure=failure, kept=kept, notes=notes)


def _fallback_result(
    rows: tuple[decline.MonthlyVolume, ...],
    source: Literal["blend", "fit", "assumed_decline", "declining_rate", "last_rate"],
    forecast: tuple[ScenarioVolume, ...],
    *,
    as_of: date,
    method: Literal["blended_decline", "lease_scaled"],
    tested_months: int,
    notes: tuple[str, ...] = (),
    fit: _MonthlyTHMFit | None = None,
    failure: WellkitError | None = None,
    kept: str | None = None,
) -> MonthlyFallbackForecast:
    """Describe volumes already issued from a history that the issuing method validated."""
    reported = sorted((row for row in rows if row.month <= as_of), key=lambda row: row.month)
    last = reported[-1]
    elapsed = (as_of.year - last.month.year) * 12 + as_of.month - last.month.month
    *before, last_rate = (
        float(row.volume_bbl) / monthrange(row.month.year, row.month.month)[1] for row in reported[-7:]
    )
    diagnostics = tuple(code for code, applies in (
        ("last_report_zero", last.volume_bbl == 0),
        ("last_month_low", bool(before) and last_rate < median(before) / 1.5),
        ("last_report_old", elapsed > 2),
        ("beyond_tested_horizon", len(forecast) > tested_months),
        ("kept_fixed_fit", kept is not None),
    ) if applies) + notes
    return MonthlyFallbackForecast(
        as_of=as_of,
        method=method,
        source=source,
        last_observed=last,
        months_since_last_observation=elapsed,
        forecast=forecast,
        fit_failure_code=failure.code if failure else None,
        fit_failure_message=str(failure) if failure else None,
        diagnostics=diagnostics,
        curve_parameters=fit.parameters if fit else (),
        parameters_at_bound=fit.active_bounds if fit else (),
        _kept_fixed_fit_reason=kept,
    )


def _fallback(
    rows: tuple[decline.MonthlyVolume, ...], as_of: date, months: int
) -> tuple[Literal["assumed_decline", "last_rate"], tuple[ScenarioVolume, ...]]:
    if sum(row.volume_bbl > 0 for row in rows if row.month <= as_of) >= 3:
        try:
            return _assumed_decline(rows, as_of=as_of, months=months)
        except WellkitError as error:
            if error.code != "numeric_range":
                raise
    stop = _forecast_start(as_of, months)
    last = _prepare(rows, stop=stop).observations[-1]
    return "last_rate", _last_rate(last, as_of=as_of, forecast_start=stop, months=months)


def _lease_scaled_fit(
    rows: tuple[decline.MonthlyVolume, ...], fixed: _MonthlyTHMFit, *, as_of: date, months: int
) -> tuple[_MonthlyTHMFit, str | None]:
    try:
        highest = max(
            row.volume_bbl / monthrange(row.month.year, row.month.month)[1]
            for row in rows if row.month <= as_of
        )
        candidate = _fit_first_peak(
            rows, as_of=as_of, months=months, q0_bounds_bbl_day=(0.01 * highest, 10 * highest)
        )
    except WellkitError as error:
        return fixed, error.code or "wellkit_error"
    except Exception as error:
        getLogger(__name__).debug("Lease-scaled fit crashed. Keeping the fixed fit.", exc_info=True)
        return fixed, f"crash_{type(error).__name__}"

    if tuple(row.month_end for row in candidate.forecast) != tuple(
        row.month_end for row in fixed.forecast
    ):
        raise WellkitError("lease-scaled fit returned the wrong months", code="invalid_forecast_calendar")
    if any(not isfinite(row.volume_bbl) or row.volume_bbl < 0 for row in candidate.forecast):
        return fixed, "invalid_forecast"
    return candidate, None


def _month_middle(month: date) -> float:
    return month.toordinal() + monthrange(month.year, month.month)[1] / 2


@dataclass(frozen=True)
class VolumeCalibration:
    """A forecast, its observed volume and a scale fixed at the cutoff, all in bbl."""

    forecast_bbl: float
    observed_bbl: float
    scale_bbl: float


@dataclass(frozen=True)
class VolumeInterval:
    """Signed-error interval and the ranks used to construct it."""

    lower_bbl: float
    upper_bbl: float
    nominal_coverage: float
    observations: int
    tail_rank: int


def _check_interval_volume(volume: float, scale: float) -> None:
    if not _finite_number(volume) or volume < 0:
        raise WellkitError(
            f"expected a finite nonnegative volume, got {shown(volume)}", code="invalid_volume"
        )
    if not _finite_number(scale) or scale <= 0:
        raise WellkitError(f"scale must be finite and positive, got {shown(scale)}", code="invalid_scale")
    if float(scale) == 0:
        raise WellkitError("scale is below floating-point range", code="invalid_scale")
    _nonnegative_float(volume)


def volume_prediction_interval(
    calibration: Iterable[VolumeCalibration],
    *,
    forecast_bbl: float,
    scale_bbl: float,
    coverage: float,
) -> VolumeInterval:
    """Apply two signed-error ranks from comparable forecasts with known outcomes."""
    _check_interval_volume(forecast_bbl, scale_bbl)
    if (
        not _finite_number(coverage)
        or not 0 < coverage < 1
        or not 0 < float(coverage) < 1
    ):
        raise WellkitError("coverage must be in (0, 1)", code="invalid_coverage")
    errors = []
    for index, row in enumerate(_iterable(calibration, "calibration", code="invalid_observation")):
        if not isinstance(row, VolumeCalibration):
            raise WellkitError(
                f"expected VolumeCalibration records, got {shown(row)} in calibration[{index}]",
                code="invalid_observation",
            )
        try:
            _check_interval_volume(row.forecast_bbl, row.scale_bbl)
            _check_interval_volume(row.observed_bbl, row.scale_bbl)
        except WellkitError as error:
            point_out(error, f"calibration[{index}]")
            raise
        error = (
            Fraction(float(row.observed_bbl)) - Fraction(float(row.forecast_bbl))
        ) / Fraction(float(row.scale_bbl))
        errors.append(error)
    n = len(errors)
    rank = (n + 1) * (1 - Fraction(str(float(coverage)))) // 2
    if rank == 0:
        raise WellkitError(
            f"too few calibration observations for finite ranks, got {n}",
            code="insufficient_data",
        )
    errors.sort()
    center, scale = Fraction(float(forecast_bbl)), Fraction(float(scale_bbl))
    limits = tuple(
        max(Fraction(0), center + scale * error)
        for error in (errors[rank - 1], errors[n - rank])
    )
    try:
        lower, upper = map(float, limits)
    except OverflowError as exc:
        raise WellkitError(
            "interval exceeds floating-point range", code="numeric_range"
        ) from exc
    if any(
        exact > 0 and rounded == 0
        for exact, rounded in zip(limits, (lower, upper), strict=True)
    ):
        raise WellkitError(
            "positive interval limit is below floating-point range",
            code="numeric_range",
        )
    return VolumeInterval(lower, upper, float(coverage), n, rank)


if not TYPE_CHECKING:
    def __getattr__(name):
        _refuse_removed_attribute(__name__, name)


_public(__name__)
