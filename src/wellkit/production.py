"""Fit and forecast surface oil volumes with one explicit calendar cutoff."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from logging import getLogger
from math import exp, isfinite
from statistics import median
from sys import float_info
from typing import Literal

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
from ._kernels.decline.monthly_modular import (
    ModularMonthlyForecast,
    MonthlyExponential,
    MonthlyFitDiagnostics,
    MonthlyObjective,
    MonthlyTHM,
    MonthlyWindow,
    THMRecipeP,
    _workflow as _modular_forecast,
)
from ._kernels.decline.segmented_thm import _Segment
from ._renamed import _deprecated, _renamed_arguments
from ._validation import _iterable
from ._warnings import _experimental_property, _mark_tiers

__stability__ = "stable"

__all__ = [
    "AssumedDeclineForecast",
    "AvailabilityForecast",
    "AvailabilityVolume",
    "AverageParts",
    "ModularMonthlyForecast",
    "MonthlyComparison",
    "MonthlyComparisonRow",
    "MonthlyExponential",
    "MonthlyFallbackForecast",
    "MonthlyFitDiagnostics",
    "MonthlyForecast",
    "MonthlyObjective",
    "MonthlyTHM",
    "MonthlyWindow",
    "PersistenceForecast",
    "PersistenceOnly",
    "PersistenceRow",
    "ScenarioVolume",
    "THMRecipeP",
    "VolumeCalibration",
    "VolumeInterval",
    "compare_monthly",
    "compare_monthly_or_persistence",
    "forecast_monthly",
    "forecast_monthly_assumed_decline",
    "forecast_monthly_modular",
    "forecast_monthly_with_availability",
    "forecast_monthly_with_fallback",
    "persist_monthly",
    "project_monthly_from_recent_rates",
    "volume_prediction_interval",
]


for _record in (ModularMonthlyForecast, MonthlyExponential, MonthlyFitDiagnostics,
                MonthlyObjective, MonthlyTHM, MonthlyWindow, THMRecipeP):
    _record.__module__ = __name__


def forecast_monthly_modular(
    history: Iterable[decline.MonthlyVolume],
    model: MonthlyExponential | MonthlyTHM | THMRecipeP,
    *,
    as_of: date,
    months: int,
    objective: MonthlyObjective | None = None,
    window: MonthlyWindow | None = None,
    zeros: Literal["retain", "reject"] | None = None,
    fallback: Literal["raise", "persistence"] = "raise",
    max_nfev: int | None = None,
) -> ModularMonthlyForecast:
    """Fit complete monthly average rates and integrate future calendar months.

    The first selected midpoint is age zero. NumPy and SciPy are direct
    dependencies imported only when a fit is solved.
    Pass THMRecipeP to select its fixed window, objective and zero policy.
    Set MonthlyTHM.gaps to "skip" to fit available observations on the
    original calendar midpoint clock.

    Deprecated. The next minor release removes this function and its records.
    """
    _deprecated("forecast_monthly_modular", "forecast_monthly_with_fallback")
    return _modular_forecast(
        history, model, as_of=as_of, months=months, objective=objective, window=window,
        zeros=zeros, fallback=fallback, max_nfev=max_nfev,
    )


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
    for row in _iterable(history, "history", code="invalid_observation"):
        if not isinstance(row, AvailabilityVolume) or not isinstance(
            row.observation, decline.MonthlyVolume
        ):
            raise WellkitError(
                "history must contain AvailabilityVolume records",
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
                    f"hours must fit the calendar month {obs.month}", code="invalid_availability"
                )
            if active == 0 and obs.volume_bbl > 0:
                raise WellkitError(
                    f"positive volume with zero hours in {obs.month}", code="invalid_availability"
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
    for weight in weights:
        if (
            not isinstance(weight, (tuple, list))
            or len(weight) != 3
            or not all(_finite_number(value) and value >= 0 for value in weight)
        ):
            raise WellkitError(
                "expected triples of finite nonnegative coefficients",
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


@dataclass(frozen=True)
class AssumedDeclineForecast:
    """Experimental volumes from an assumed decline of the rate above an earlier base."""

    as_of: date
    last_observed: decline.MonthlyVolume
    peak_month: date
    peak_rate_bbl_day: float
    base_rate_bbl_day: float
    base_used_months: tuple[date, ...]
    excess_rate_bbl_day: float
    first_year_loss: float
    b: float
    base_months: int
    status: Literal["assumed_decline", "persistence"]
    reason: Literal["last_rate_at_or_below_base"] | None
    forecast: tuple[ScenarioVolume, ...]
    fitted: Literal[False] = field(default=False, init=False)
    notice: str = field(
        default="Assumed-decline fallback, not a fitted curve. The cause of the jump is not verified.",
        init=False,
    )
    volume_unit: str = field(default="bbl", init=False)
    rate_unit: str = field(default="bbl/d", init=False)
    volume_basis: str = field(default="surface", init=False)

    @property
    def months_since_last_observation(self) -> int:
        """Calendar distance from the last reported month to the cutoff."""
        month = self.last_observed.month
        return (self.as_of.year - month.year) * 12 + self.as_of.month - month.month


def forecast_monthly_assumed_decline(
    history: Iterable[decline.MonthlyVolume],
    *,
    as_of: date,
    months: int,
    first_year_loss: float = 0.65,
    b: float = 1.0,
    base_months: int = 12,
) -> AssumedDeclineForecast:
    """Experimental forecast after a recent jump: an assumed decline, not a fitted curve.

    The base is the median rate of up to base_months reported months before the
    latest highest rate. The part of the last rate above the base declines from
    that peak month and loses first_year_loss, a fraction in (0, 1), in one year
    with Arps exponent b in [0, 1]. The base stays flat. A last rate at or below
    the base is repeated. The history needs three positive months.

    as_of selects production months. The function does not know when a volume was
    published or revised. For a historical forecast, supply only the volumes and
    revisions available at that cutoff.

    The 0.65 default is the middle of the 60 to 70 % first-year decline that EIA
    reported for Eagle Ford wells in 2014. It was not tuned.

    Deprecated. The next minor release removes this function and its record.
    """
    _deprecated("forecast_monthly_assumed_decline", "forecast_monthly_with_fallback")
    return _assumed_decline(history, as_of=as_of, months=months, first_year_loss=first_year_loss,
                            b=b, base_months=base_months)


def _assumed_decline(
    history: Iterable[decline.MonthlyVolume],
    *,
    as_of: date,
    months: int,
    first_year_loss: float,
    b: float,
    base_months: int,
) -> AssumedDeclineForecast:
    stop = _forecast_start(as_of, months)
    if not _finite_number(first_year_loss) or not 0 < first_year_loss < 1:
        raise WellkitError(
            "first_year_loss must be a fraction between zero and one",
            code="invalid_effective",
            field="first_year_loss",
        )
    if not _finite_number(b) or not 0 <= b <= 1:
        raise WellkitError("b must be between zero and one", code="invalid_b", field="b")
    if type(base_months) is not int or base_months < 1:
        raise WellkitError(
            "base_months must be a positive integer", code="invalid_window", field="base_months"
        )
    rows = _prepare(history, stop=stop).observations
    if sum(row.volume_bbl > 0 for row in rows) < 3:
        raise WellkitError(
            "an assumed decline needs three positive months", code="insufficient_data"
        )
    rates = tuple(
        float(row.volume_bbl) / monthrange(row.month.year, row.month.month)[1] for row in rows
    )
    if any(rate == 0 and row.volume_bbl > 0 for row, rate in zip(rows, rates, strict=True)):
        raise WellkitError("monthly average rate rounds to zero", code="numeric_range")

    peak = max(range(len(rates)), key=lambda index: (rates[index], index))
    first = max(0, peak - base_months)
    base = median(rates[first:peak]) if peak else 0.0
    excess = rates[-1] - base
    last = rows[-1]
    if excess > 0:
        status, reason = "assumed_decline", None
        nominal = _effective_to_nominal(first_year_loss, interval=365.25, b=b)
        curve = _Segment(0, nominal, float(b))
        origin = _month_middle(rows[peak].month)
        last_decay, _ = curve.state(_month_middle(last.month) - origin)
        projected = []
        begin = stop
        for _ in range(months):
            end = _next(begin)
            decay, _ = curve.state(_month_middle(begin) - origin)
            volume = (base + excess * exp(last_decay - decay)) * (end - begin).days
            if not isfinite(volume) or volume == 0:
                raise WellkitError(
                    "projected volume is outside floating-point range", code="numeric_range"
                )
            projected.append(ScenarioVolume(end - timedelta(days=1), volume))
            begin = end
    else:
        status, reason = "persistence", "last_rate_at_or_below_base"
        reference = _persistence_forecast(
            last, as_of=as_of, forecast_start=stop, months=months
        )
        projected = [ScenarioVolume(row.month_end, row.persistence_bbl) for row in reference.rows]
    return AssumedDeclineForecast(
        as_of=as_of,
        last_observed=last,
        peak_month=rows[peak].month,
        peak_rate_bbl_day=rates[peak],
        base_rate_bbl_day=base,
        base_used_months=tuple(row.month for row in rows[first:peak]),
        excess_rate_bbl_day=excess,
        first_year_loss=float(first_year_loss),
        b=float(b),
        base_months=base_months,
        status=status,
        reason=reason,
        forecast=tuple(projected),
    )


@dataclass(frozen=True)
class AverageParts:
    """Experimental: the two forecasts that an average gives equal weight, month by month."""

    fit: "MonthlyFallbackForecast"
    fallback: "MonthlyFallbackForecast"


@dataclass(frozen=True)
class MonthlyFallbackForecast:
    """Monthly surface oil volumes, the method that produced them and reasons to doubt them.

    ``source`` says what issued the volumes: ``fit``, one fitted curve; ``average``, the mean of
    a fitted curve and a fallback; ``assumed_decline`` or ``last_rate``, a fallback alone.
    Later releases may add methods, sources and codes, so handle a value you do not know.

    ``diagnostics`` names reasons to doubt the answer. The first three describe the history,
    whatever the method did about it. No code changes a volume, and an empty tuple does not
    mean that the forecast is accurate.

    - ``last_report_zero``: the last reported volume is zero.
    - ``last_month_low``: the last daily rate is under the median of up to six reports before it,
      divided by 1.5. It cannot tell a partial month from a real drop.
    - ``last_report_old``: the last report is more than two months before ``as_of``.
    - ``beyond_tested_horizon``: more than six months were requested.
    - ``kept_fixed_fit``: the lease-scaled fit failed and Recipe P supplied the curve.

    ``curve_parameters`` and ``parameters_at_bound`` describe the fitted curve only, and are empty
    without one. With any ``source`` other than ``fit`` that curve is one part of the forecast, so
    its parameters do not reproduce the volumes. They never carry the date of age zero.

    The record does not say how wrong the forecast can be. The fields are stable. The wording of
    ``fit_failure_message`` is not. Every property is experimental and stays out of JSON.
    """

    as_of: date
    method: Literal["lease_scaled", "average", "fixed"]
    source: Literal["average", "fit", "assumed_decline", "last_rate"]
    last_observed: decline.MonthlyVolume
    months_since_last_observation: int
    forecast: tuple[ScenarioVolume, ...]
    fit_failure_code: str | None
    fit_failure_message: str | None
    diagnostics: tuple[str, ...]
    curve_parameters: tuple[tuple[str, float], ...]
    parameters_at_bound: tuple[tuple[str, Literal["lower", "upper"]], ...]
    _detail: object = field(default=None, repr=False, compare=False)
    _kept_fixed_fit_reason: str | None = field(default=None, repr=False, compare=False)

    def __setstate__(self, state: dict) -> None:
        if "diagnostics" not in state:
            raise WellkitError(
                "this forecast was pickled by Wellkit 0.7.0 or earlier. Run the forecast again",
                code="unsupported_serialization",
            )
        self.__dict__.update(state)

    @_experimental_property
    def detail(
        self,
    ) -> AverageParts | ModularMonthlyForecast | AssumedDeclineForecast | PersistenceForecast | None:
        """Deprecated. Original record of what issued the volumes. None on a result loaded from JSON."""
        _deprecated("detail", "source, curve_parameters and diagnostics")
        return self._detail

    @_experimental_property
    def kept_fixed_fit_reason(self) -> str | None:
        """Experimental. Why the lease-scaled fit was not used. A result loaded from JSON keeps only the code."""
        return self._kept_fixed_fit_reason

    @_experimental_property
    def fitted(self) -> bool:
        """Deprecated. Use source."""
        _deprecated("fitted", 'source == "fit"')
        return self.source == "fit"

    @_experimental_property
    def starting_rate_range(self) -> Literal["fixed", "lease_scaled"] | None:
        """Deprecated. Use method and the kept_fixed_fit code."""
        _deprecated("starting_rate_range", "method and the kept_fixed_fit code in diagnostics")
        if self.source != "fit":
            return None
        return "fixed" if self.method == "fixed" or "kept_fixed_fit" in self.diagnostics else "lease_scaled"

    @_experimental_property
    def notice(self) -> str:
        """Deprecated. Use source and diagnostics."""
        _deprecated("notice", "source and diagnostics")
        scope = "Added wells are not forecast."
        if self.source == "fit":
            return scope
        if self.source == "average":
            text = (
                "Mean of a fitted curve and a fallback forecast, not a decline curve. "
                f"It has no parameters or ultimate recovery. {scope}"
            )
            if len(self.forecast) > 12:
                text += (
                    " Its sealed test covers six months. At 24 months or more, the fitted "
                    "curve alone had a lower total error in recent periods. Use lease_scaled."
                )
            return text
        return f"Fallback forecast, not a fitted curve. {scope}"


class _FormerChoice(str):
    """A method given through starting_rate_range, which has already warned."""


def _former_choice(value: object) -> _FormerChoice:
    if not isinstance(value, str) or value not in ("lease_scaled", "average", "auto", "fixed"):
        raise WellkitError(
            "starting_rate_range must be 'lease_scaled', 'average', 'auto' or 'fixed'",
            code="invalid_starting_rate_range",
            field="starting_rate_range",
        )
    return _FormerChoice(value)


@_renamed_arguments(starting_rate_range=("method", _former_choice))
def forecast_monthly_with_fallback(
    history: Iterable[decline.MonthlyVolume],
    *,
    as_of: date,
    months: int,
    method: Literal["recommended", "lease_scaled", "average", "auto", "fixed"] = "recommended",
) -> MonthlyFallbackForecast:
    """Fit a decline curve, or issue an assumed decline or the last rate after a fit refusal.

    The policy uses the reported history through as_of. For a historical
    forecast, supply only reports and revisions available at that cutoff.
    The result identifies what produced the surface oil volumes, and its
    diagnostics name reasons to doubt the history or the request.

    recommended is lease_scaled today and may become a better method in a minor
    release, with a changelog entry. lease_scaled always keeps its calculation.

    lease_scaled bounds the starting rate by the highest reported rate. It tries
    that second fit only after Recipe P succeeds, and keeps Recipe P if the
    second fit fails.

    average, auto and fixed are experimental and deprecated. The next minor
    release removes them. average is the mean of the lease_scaled curve and the
    fallback, month by month, and not a decline curve. fixed is Recipe P. auto
    uses lease_scaled only when the highest reported calendar-day rate through
    as_of is over 10,000 bbl/d, the upper starting-rate bound of Recipe P, and
    otherwise fixed.

    One sealed test covers the default: Texas oil leases, six months ahead. The
    median error of a lease was 31.8 % and the total was 8.0 % low. Under 1 bbl/d
    the median error was 74.9 %. Beyond six months the evidence is exploratory,
    and there is none for gas.

    The function gives no range of error, does not know whether the well will
    keep producing, and does not forecast added wells.
    """
    if not isinstance(method, str) or method not in (
        "recommended", "lease_scaled", "average", "auto", "fixed"
    ):
        raise WellkitError(
            "method must be 'recommended', 'lease_scaled', 'average', 'auto' or 'fixed'",
            code="invalid_method",
            field="method",
        )
    if method == "recommended":
        method = "lease_scaled"
    if method != "lease_scaled" and not isinstance(method, _FormerChoice):
        # One frame more than usual: the wrapper that accepts the former option name.
        _deprecated(f"method={method!r}", "method='lease_scaled'", stacklevel=4)
    method = str(method)
    rows = tuple(_iterable(history, "observations", code="invalid_observation"))
    recipe = THMRecipeP(seed=20261220, perturbation_stddev=1e-6)
    try:
        fit = _modular_forecast(
            rows, recipe, as_of=as_of, months=months, objective=None, window=None, zeros=None,
            fallback="raise", max_nfev=400,
        )
    except WellkitError as error:
        if error.code not in ("insufficient_data", "fit_failed", "numeric_range", "missing_month"):
            raise
        source, forecast, detail = _fallback(rows, as_of, months)
        return _fallback_result(
            rows, _resolved(method, rows, as_of), source, forecast, detail, as_of=as_of,
            failure_code=error.code, failure_message=str(error),
        )

    method = _resolved(method, rows, as_of)
    kept = None
    if method != "fixed":
        fit, kept = _lease_scaled_fit(rows, fit)
    forecast = tuple(ScenarioVolume(row.month_end, row.volume_bbl) for row in fit.forecast)
    if method != "average":
        return _fallback_result(rows, method, "fit", forecast, fit, as_of=as_of, kept=kept)
    curve = _fallback_result(rows, "lease_scaled", "fit", forecast, fit, as_of=as_of, kept=kept)
    parts = AverageParts(curve, _fallback_result(
        rows, method, *_fallback(rows, as_of, months), as_of=as_of
    ))
    # Halving each part first cannot overflow.
    mean = tuple(
        ScenarioVolume(one.month_end, one.volume_bbl / 2 + other.volume_bbl / 2)
        for one, other in zip(parts.fit.forecast, parts.fallback.forecast, strict=True)
    )
    return _fallback_result(rows, method, "average", mean, parts, as_of=as_of, kept=kept)


def _resolved(method: str, rows: tuple[decline.MonthlyVolume, ...], as_of: date) -> str:
    if method != "auto":
        return method
    return "lease_scaled" if _reported_rate_over(rows, as_of, 10_000) else "fixed"


def _fallback_result(
    rows: tuple[decline.MonthlyVolume, ...],
    method: str,
    source: str,
    forecast: tuple[ScenarioVolume, ...],
    detail: AverageParts | ModularMonthlyForecast | AssumedDeclineForecast | PersistenceForecast,
    *,
    as_of: date,
    failure_code: str | None = None,
    failure_message: str | None = None,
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
        ("beyond_tested_horizon", len(forecast) > 6),
        ("kept_fixed_fit", kept is not None),
    ) if applies)
    curve = detail.fit._detail if isinstance(detail, AverageParts) else detail
    fit = curve.fit if isinstance(curve, ModularMonthlyForecast) else None
    return MonthlyFallbackForecast(
        as_of=as_of,
        method=method,
        source=source,
        last_observed=last,
        months_since_last_observation=elapsed,
        forecast=forecast,
        fit_failure_code=failure_code,
        fit_failure_message=failure_message,
        diagnostics=diagnostics,
        curve_parameters=fit.parameters if fit else (),
        parameters_at_bound=fit.active_bounds if fit else (),
        _detail=detail,
        _kept_fixed_fit_reason=kept,
    )


def _fallback(
    rows: tuple[decline.MonthlyVolume, ...], as_of: date, months: int
) -> tuple[str, tuple[ScenarioVolume, ...], AssumedDeclineForecast | PersistenceForecast]:
    if sum(row.volume_bbl > 0 for row in rows if row.month <= as_of) >= 3:
        try:
            assumed = _assumed_decline(
                rows, as_of=as_of, months=months, first_year_loss=0.65, b=1.0, base_months=12
            )
        except WellkitError as error:
            if error.code != "numeric_range":
                raise
        else:
            source = "assumed_decline" if assumed.status == "assumed_decline" else "last_rate"
            return source, assumed.forecast, assumed

    reference = persist_monthly(rows, as_of=as_of, months=months)
    forecast = tuple(ScenarioVolume(row.month_end, row.persistence_bbl) for row in reference.rows)
    return "last_rate", forecast, reference


def _reported_rate_over(rows: tuple[decline.MonthlyVolume, ...], as_of: date, limit: float) -> bool:
    return any(
        float(row.volume_bbl) / monthrange(row.month.year, row.month.month)[1] > limit
        for row in rows if row.month <= as_of
    )


def _lease_scaled_fit(
    rows: tuple[decline.MonthlyVolume, ...], fixed: ModularMonthlyForecast
) -> tuple[ModularMonthlyForecast, str | None]:
    try:
        highest = max(
            row.volume_bbl / monthrange(row.month.year, row.month.month)[1]
            for row in rows if row.month <= fixed.as_of
        )
        candidate = _modular_forecast(
            rows,
            MonthlyTHM(
                q0_bounds_bbl_day=(0.01 * highest, 10 * highest),
                annual_secant_bounds=(1e-6, 0.8),
                final_b_bounds=(0.5, 1.5),
                telf_bounds_days=(5, 50),
            ),
            as_of=fixed.as_of,
            months=len(fixed.forecast),
            window=MonthlyWindow(mode="first_peak"),
            objective=MonthlyObjective(
                residual="log", loss="soft_l1", scale=0.35, log_offset_bbl_day=1e-6,
            ),
            zeros="retain",
            fallback="raise",
            max_nfev=400,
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
            "expected a finite nonnegative volume", code="invalid_volume"
        )
    if not _finite_number(scale) or scale <= 0:
        raise WellkitError("scale must be finite and positive", code="invalid_scale")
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
    for row in _iterable(calibration, "calibration", code="invalid_observation"):
        if not isinstance(row, VolumeCalibration):
            raise WellkitError(
                "expected VolumeCalibration records", code="invalid_observation"
            )
        _check_interval_volume(row.forecast_bbl, row.scale_bbl)
        _check_interval_volume(row.observed_bbl, row.scale_bbl)
        error = (
            Fraction(float(row.observed_bbl)) - Fraction(float(row.forecast_bbl))
        ) / Fraction(float(row.scale_bbl))
        errors.append(error)
    n = len(errors)
    rank = (n + 1) * (1 - Fraction(str(float(coverage)))) // 2
    if rank == 0:
        raise WellkitError(
            "too few calibration observations for finite ranks",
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


_mark_tiers(__name__)
