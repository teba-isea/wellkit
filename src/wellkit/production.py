"""Audit, fit and forecast surface oil volumes with an explicit calendar cutoff."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from math import isfinite
from sys import float_info
from typing import Literal

from . import decline
from ._errors import WellkitError
from ._kernels.decline.arps_free_b import FitError as _FreeBFitError
from ._kernels.decline.arps_general_fit import FitError as _HyperbolicFitError
from ._kernels.decline.arps_monthly import FitError as _ExponentialFitError
from ._kernels.decline.arps_monthly import Model as _ExponentialModel
from ._kernels.decline.arps_monthly import (
    _finite_number,
    _first,
    _forecast_start,
    _next,
    _validate_max_decline,
)
from ._kernels.decline.arps_monthly import prepare as _prepare
from ._validation import _iterable

__stability__ = "stable"

__all__ = [
    "AvailabilityForecast",
    "AvailabilityVolume",
    "MonthlyComparison",
    "MonthlyComparisonRow",
    "MonthlyForecast",
    "MonthlyHistoryAudit",
    "MonthlyHistoryAuditRow",
    "PersistenceForecast",
    "PersistenceOnly",
    "PersistenceRow",
    "ScenarioVolume",
    "VolumeCalibration",
    "VolumeInterval",
    "audit_monthly_history",
    "compare_monthly",
    "compare_monthly_or_persistence",
    "forecast_monthly",
    "forecast_monthly_with_availability",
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
                "persistence volume is outside the numeric range", code="numeric_range"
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
class MonthlyHistoryAuditRow:
    """Original measurements, exposure and diagnostics for one calendar month."""

    month: date
    calendar_days: int
    volume_bbl: float | int | None
    on_stream_hours: float | int | None
    measured_zero: bool | None
    exposure: Literal["missing", "unknown", "off", "active"]
    calendar_rate_bbl_day: float | None
    producing_rate_bbl_day: float | None
    equivalent_bbl: float | None
    used_for_persistence: bool
    availability_omission_reason: Literal["missing_month", "unknown_hours", "zero_hours"] | None
    review_reasons: tuple[str, ...]


@dataclass(frozen=True)
class MonthlyHistoryAudit:
    """Complete calendar ledger and reference observation through the cutoff."""

    as_of: date
    requested_start: date | None
    effective_start: date
    leading_missing: int
    internal_missing: int
    trailing_missing: int
    last_observed: decline.MonthlyVolume
    months_since_last_observation: int
    review_required: bool
    excluded_before: tuple[date, ...]
    excluded_after: tuple[date, ...]
    rows: tuple[MonthlyHistoryAuditRow, ...]
    volume_basis: Literal["surface"] = field(default="surface", init=False)
    volume_unit: Literal["bbl"] = field(default="bbl", init=False)
    rate_unit: Literal["bbl/d"] = field(default="bbl/d", init=False)


def audit_monthly_history(
    history: Iterable[AvailabilityVolume],
    *,
    as_of: date,
    start: date | None = None,
    volume_basis: Literal["surface"],
    volume_unit: Literal["bbl"],
) -> MonthlyHistoryAudit:
    """Report calendar coverage, observed exposure and reasons to review.

    Use one well's complete monthly surface oil totals in bbl and explicitly
    supply None for unknown hours. The latest reported total is the persistence
    reference, even when zero. The audit never infers an operating event.
    """
    if type(volume_basis) is not str or volume_basis != "surface":
        raise WellkitError(
            "volume_basis must be 'surface'", code="invalid_unit", field="volume_basis"
        )
    if type(volume_unit) is not str or volume_unit != "bbl":
        raise WellkitError(
            "volume_unit must be 'bbl'", code="invalid_unit", field="volume_unit"
        )
    try:
        stop = _forecast_start(as_of, 0)
    except WellkitError as exc:
        exc.field = "as_of"
        raise
    if start is not None:
        try:
            _first(start)
        except WellkitError as exc:
            exc.field = "start"
            raise
        if start >= stop:
            raise WellkitError(
                "start must be on or before as_of", code="invalid_window", field="start"
            )

    try:
        indexed_history = enumerate(history)
    except TypeError as exc:
        raise WellkitError(
            "history must be iterable", code="invalid_observation", field="history"
        ) from exc
    selected = {}
    excluded_before = []
    excluded_after = []
    for index, entry in indexed_history:
        context = {"index": index}
        if not isinstance(entry, AvailabilityVolume):
            raise WellkitError(
                "history must contain AvailabilityVolume records",
                code="invalid_observation", field="history", context=context,
            )
        observation = entry.observation
        if not isinstance(observation, decline.MonthlyVolume):
            raise WellkitError(
                "observation must be a MonthlyVolume record",
                code="invalid_observation", field="observation", context=context,
            )
        month = observation.month
        try:
            _first(month)
        except WellkitError as exc:
            exc.field = "month"
            exc.context = context
            raise
        if start is not None and month < start:
            excluded_before.append(month)
        elif month >= stop:
            excluded_after.append(month)
        else:
            if month in selected:
                raise WellkitError(
                    "duplicate month", code="duplicate_month", field="month", context=context
                )
            _validate_audit_measurements(entry, context)
            selected[month] = (entry, context)
    if not selected:
        raise WellkitError(
            "no monthly observations in audit window", code="insufficient_data", field="history"
        )

    first, last = min(selected), max(selected)
    effective_start = start if start is not None else first
    rows = []
    leading = internal = trailing = 0
    month = effective_start
    while month < stop:
        calendar_days = monthrange(month.year, month.month)[1]
        if month in selected:
            entry, context = selected[month]
            row = _audited_month(entry, calendar_days, month == last, context)
        else:
            if month < first:
                leading += 1
            elif month > last:
                trailing += 1
            else:
                internal += 1
            row = MonthlyHistoryAuditRow(
                month, calendar_days, None, None, None, "missing", None, None, None,
                False, "missing_month", ("missing_month",),
            )
        rows.append(row)
        month = _next(month)
    return MonthlyHistoryAudit(
        as_of=as_of,
        requested_start=start,
        effective_start=effective_start,
        leading_missing=leading,
        internal_missing=internal,
        trailing_missing=trailing,
        last_observed=selected[last][0].observation,
        months_since_last_observation=trailing,
        review_required=any(row.review_reasons for row in rows),
        excluded_before=tuple(sorted(excluded_before)),
        excluded_after=tuple(sorted(excluded_after)),
        rows=tuple(rows),
    )


def _validate_audit_measurements(
    entry: AvailabilityVolume, context: dict[str, object]
) -> None:
    observation = entry.observation
    volume = observation.volume_bbl
    hours = entry.on_stream_hours
    if observation.complete is not True:
        raise WellkitError(
            "explicit partial month", code="partial_month", field="complete", context=context
        )
    if not isinstance(volume, (float, int)) or not _finite_number(volume) or volume < 0:
        raise WellkitError(
            "expected finite nonnegative surface oil volume",
            code="invalid_volume", field="volume_bbl", context=context,
        )
    if hours is None:
        return
    month = observation.month
    calendar_hours = 24 * monthrange(month.year, month.month)[1]
    if (
        not isinstance(hours, (float, int))
        or not _finite_number(hours)
        or not 0 <= hours <= calendar_hours
    ):
        raise WellkitError(
            "hours must fit the calendar month",
            code="invalid_availability", field="on_stream_hours", context=context,
        )
    if hours == 0 and volume > 0:
        raise WellkitError(
            "positive volume with zero hours",
            code="invalid_availability", field="on_stream_hours", context=context,
        )


def _audited_month(
    entry: AvailabilityVolume, days: int, used_for_persistence: bool, context: dict[str, object]
) -> MonthlyHistoryAuditRow:
    volume = entry.observation.volume_bbl
    hours = entry.on_stream_hours
    measured_zero = volume == 0
    calendar_hours = 24 * days
    review_reasons = tuple(
        reason for reason, applies in (
            ("measured_zero", measured_zero),
            ("limited_hours", hours is not None and hours < calendar_hours),
        ) if applies
    )
    exact_volume = Fraction(float(volume) if isinstance(volume, float) else volume)
    calendar_rate = _round_audit_value(exact_volume / days, "calendar_rate_bbl_day", context)
    producing_rate = equivalent = omission_reason = None
    if hours is None:
        exposure = "unknown"
        omission_reason = "unknown_hours"
    elif hours == 0:
        exposure = "off"
        omission_reason = "zero_hours"
    else:
        exposure = "active"
        # Keep the exact active-hours ratio for both final roundings.
        exact_hours = Fraction(float(hours) if isinstance(hours, float) else hours)
        exact_rate = exact_volume * 24 / exact_hours
        producing_rate = _round_audit_value(exact_rate, "producing_rate_bbl_day", context)
        equivalent = _round_audit_value(exact_rate * days, "equivalent_bbl", context)
    return MonthlyHistoryAuditRow(
        month=entry.observation.month,
        calendar_days=days,
        volume_bbl=volume,
        on_stream_hours=hours,
        measured_zero=measured_zero,
        exposure=exposure,
        calendar_rate_bbl_day=calendar_rate,
        producing_rate_bbl_day=producing_rate,
        equivalent_bbl=equivalent,
        used_for_persistence=used_for_persistence,
        availability_omission_reason=omission_reason,
        review_reasons=review_reasons,
    )


def _round_audit_value(value: Fraction, field: str, context: dict[str, object]) -> float:
    try:
        rounded = float(value)
    except OverflowError as exc:
        raise WellkitError(
            "derived value exceeds binary64 range",
            code="numeric_range", field=field, context=context,
        ) from exc
    if rounded == 0 and value > 0:
        raise WellkitError(
            "positive derived value rounds to zero",
            code="numeric_range", field=field, context=context,
        )
    return rounded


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
                    "hours must fit the calendar month", code="invalid_availability"
                )
            if active == 0 and obs.volume_bbl > 0:
                raise WellkitError(
                    "positive volume with zero hours", code="invalid_availability"
                )
        if active is None or active == 0:
            omitted.append(obs.month)
            continue
        volume_bbl = _nonnegative_float(obs.volume_bbl)
        known_hours = _nonnegative_float(active)
        try:
            volume = float(
                Fraction(volume_bbl) * calendar_hours / Fraction(known_hours)
            )
        except OverflowError as exc:
            raise WellkitError(
                "normalized volume exceeds floating-point range", code="numeric_range"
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
                "scenario volume is below floating-point range", code="numeric_range"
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
            "expected consecutive previous and latest months", code="invalid_window"
        )
    fraction = _availability_fraction(last_on_stream_fraction)
    prior_volume, last_volume = (
        _nonnegative_float(row.volume_bbl) for row in data.observations
    )
    if fraction == 0 and last_volume > 0:
        raise WellkitError(
            "positive volume with zero availability", code="invalid_availability"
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
                "projected volume exceeds floating-point range", code="numeric_range"
            ) from exc
        if not isfinite(volume) or (volume == 0 and exact_volume > 0):
            raise WellkitError(
                "projected volume is outside floating-point range", code="numeric_range"
            )
        rows.append(ScenarioVolume(end - timedelta(days=1), volume))
        begin = end
    return tuple(rows)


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
