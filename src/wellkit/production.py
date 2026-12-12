"""Fit and forecast surface oil volumes with one explicit calendar cutoff."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise
from math import isfinite
from typing import Literal

from . import decline
from ._errors import WellkitError
from ._kernels.decline.arps_free_b import FitError as _FreeBFitError
from ._kernels.decline.arps_general_fit import FitError as _HyperbolicFitError
from ._kernels.decline.arps_monthly import FitError as _ExponentialFitError
from ._kernels.decline.arps_monthly import (
    _forecast_start,
    _next,
    _validate_max_decline,
)
from ._kernels.decline.arps_monthly import prepare as _prepare
from ._validation import _iterable

__all__ = [
    "MonthlyComparison",
    "MonthlyComparisonRow",
    "MonthlyForecast",
    "PersistenceOnly",
    "PersistenceRow",
    "compare_monthly",
    "compare_monthly_or_persistence",
    "forecast_monthly",
]


@dataclass(frozen=True)
class MonthlyForecast:
    """The fitted history, excluded month labels, and projection from the cutoff."""

    fit: decline.MonthlyFit | decline.FreeBMonthlyFit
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
    model: decline.Exponential | decline.Hyperbolic | decline.FreeB,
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
    model: decline.Exponential | decline.Hyperbolic | decline.FreeB,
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
            "last fitted monthly volume must be finite and positive",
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
                "comparison volumes must be finite and positive", code="numeric_range"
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
    model: decline.Exponential | decline.Hyperbolic | decline.FreeB,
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
                "persistence volume is outside the numeric range", code="numeric_range"
            )
        rows.append(PersistenceRow(end - timedelta(days=1), volume))
        begin = end
    return PersistenceOnly(
        as_of=as_of,
        last_observed=last_observed,
        months_since_last_observation=(
            (as_of.year - month.year) * 12 + as_of.month - month.month
        ),
        fit_error_code=fit_error_code,
        rows=tuple(rows),
    )


def _fit_and_forecast(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential | decline.Hyperbolic | decline.FreeB,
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
