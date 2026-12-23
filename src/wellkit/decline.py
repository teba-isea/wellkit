"""Fit decline curves, project on calendar months, and evaluate production limits.

See docs/python-api/decline.md for the contract of each operation.
"""
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Literal

from ._errors import WellkitError
from ._kernels.decline import anchoring as _anchoring
from ._kernels.decline import arps_free_b as _free_b
from ._kernels.decline import arps_general_fit as _fixed_b
from ._kernels.decline import arps_monthly as _exponential
from ._kernels.decline import arps_weighted as _weighted
from ._kernels.decline import classic_rate_cumulative_active as _cumulative_active
from ._kernels.decline import classic_rate_cumulative_bounds as _cumulative
from ._kernels.decline import classic_rate_time as _rate_time
from ._kernels.decline import classic_rate_time_refinement as _refinement
from ._kernels.decline import conventions as _conventions
from ._kernels.decline import forecast_limits as _limits
from ._kernels.decline import duong_rate_fit as _duong_rate_fit
from ._kernels.decline import historical_rate_window as _historical_rate
from ._kernels.decline import rate_curve_comparison as _rate_curve_comparison
from ._kernels.decline import rate_time_window as _windowed
from ._kernels.decline import transformed_rate as _transformed_rate
from ._kernels.decline.arps_free_b import FreeBMonthlyFit
from ._kernels.decline.arps_general import Arps
from ._kernels.decline.arps_general_fit import MonthlyFit, from_exponential
from ._kernels.decline.arps_monthly import ForecastRow, MonthlyVolume
from ._kernels.decline.arps_profiles import (
    ArpsDiagnostics, ArpsProfile, ArpsSegment,
)
from ._kernels.decline.arps_schedule import Schedule, Segment
from ._kernels.decline.arps_weighted import WeightedMonthlyFit
from ._kernels.decline.classic_cumulative_time import (
    CumulativeTimeFit, CumulativeTimePoint, fit_cumulative_time,
)
from ._kernels.decline.classic_production import (
    Plateau, ProductionCurve, Ramp, TargetEUR, solve_target_eur,
)
from ._kernels.decline.conventions import convert_decline
from ._kernels.decline.duong import Duong
from ._kernels.decline.duong_rate_fit import DuongRateFit, DuongRateOptions
from ._kernels.decline.forecast_limits import LimitedForecast, LimitedRow
from ._kernels.decline.historical_rate_window import (
    FitStart, HistoricalRateAttempt, HistoricalRateFit, HistoricalRateObservation,
    IntervalRateFit, IntervalRateObservation,
)
from ._kernels.decline.ple import PLE
from ._kernels.decline.rate_curve_comparison import (
    ArpsRateCandidate,
    TransformedRateCandidate,
    DuongRateCandidate,
    RateEvaluationMonth,
    RateCurveFailure,
    RateCurveEvaluation,
    RateCurveOutcome,
    RateCurveComparison,
)

from ._kernels.decline.rate_time_window import (
    EURScenario, EURSensitivity, RansacControls, RateTimeOptions, WindowedRateTimeFit,
)
from ._kernels.decline.sepd import SEPD
from ._kernels.decline.segmented_thm import (
    SegmentedTHM, THMExponentialTerminal, THMHyperbolicTerminal,
)
from ._kernels.decline.smooth_thm import SmoothTHM
from ._kernels.decline.transformed_rate import (
    TransformedRateOptions,
    TransformedRateObservation,
    TransformedRateTrial,
    TransformedRateFit,
)
from ._kernels.pvt import fetkovich_late as _late
from ._kernels.pvt import fetkovich_late_free_b as _late_free_b
from ._kernels.pvt.fetkovich_late import LateBDF, late_from_match
from ._kernels.series.calendar import Period
from ._validation import _iterable

__stability__ = "stable"

__all__ = [
    "ArpsRateCandidate",
    "DuongRateCandidate",
    "DuongRateFit",
    "DuongRateOptions",
    "RateCurveComparison",
    "RateCurveEvaluation",
    "RateCurveFailure",
    "RateCurveOutcome",
    "RateEvaluationMonth",
    "TransformedRateCandidate",
    "TransformedRateFit",
    "TransformedRateObservation",
    "TransformedRateOptions",
    "TransformedRateTrial",
    "compare_monthly_rate_curves",
    "fit_interval_rate",
    "fit_monthly_rate_duong",
    "fit_monthly_rate_transformed",
    "PLE", "SEPD", "Arps", "ArpsDiagnostics", "ArpsProfile", "ArpsSegment",
    "CumulativePoint", "CumulativeTimeFit", "CumulativeTimePoint", "Duong",
    "EURScenario", "EURSensitivity", "Exponential", "FitStart", "ForecastRow", "FreeB",
    "FreeBMonthlyFit", "HistoricalRateAttempt", "HistoricalRateFit", "HistoricalRateObservation",
    "Hyperbolic", "IntervalRateFit", "IntervalRateObservation", "LateBDF", "LateFit", "LateFreeB",
    "LimitedForecast", "LimitedRow", "MonthlyFit", "MonthlyVolume", "Plateau",
    "ProductionCurve", "Ramp", "RansacControls", "RateCumulativeBounds",
    "RateCumulativeFit", "RatePoint", "RateTimeFit", "RateTimeFixedB", "RateTimeFreeB",
    "RateTimeOptions", "RefinementControls", "Schedule", "Segment", "SegmentedTHM",
    "SmoothTHM", "THMExponentialTerminal", "THMHyperbolicTerminal", "TargetEUR",
    "WeightedExponential", "WeightedMonthlyFit", "WindowedRateTimeFit",
    "convert_decline", "effective_to_nominal", "eur_sensitivity", "fit_cumulative_time",
    "fit_late", "fit_monthly", "fit_monthly_rate_window", "fit_rate_cumulative", "fit_rate_time", "fit_rate_time_window",
    "forecast", "forecast_to_limits", "late_from_match", "nominal_to_effective",
    "reanchor", "scale_to_monthly_volume", "scale_to_rate", "solve_target_eur",
]


# The kernels share these classes with the public API. Stored specs use public names.
for _record in (Arps, ArpsDiagnostics, ArpsProfile, ArpsSegment, CumulativeTimeFit,
                CumulativeTimePoint, Duong, EURScenario, EURSensitivity, FitStart,
                HistoricalRateAttempt, HistoricalRateFit, HistoricalRateObservation,
                IntervalRateFit, IntervalRateObservation, LateBDF, PLE, Plateau,
                ProductionCurve, Ramp, RansacControls, RateTimeOptions, SEPD, Schedule, Segment,
                SegmentedTHM, SmoothTHM, THMExponentialTerminal, THMHyperbolicTerminal,
                TargetEUR, WindowedRateTimeFit, convert_decline, fit_cumulative_time,
                solve_target_eur,
                ArpsRateCandidate,
                DuongRateCandidate,
                DuongRateFit,
                DuongRateOptions,
                RateCurveComparison,
                RateCurveEvaluation,
                RateCurveFailure,
                RateCurveOutcome,
                RateEvaluationMonth,
                TransformedRateCandidate,
                TransformedRateFit,
                TransformedRateObservation,
                TransformedRateOptions,
                TransformedRateTrial):
    _record.__module__ = __name__


fit_cumulative_time.__stability__ = "experimental"


def fit_monthly_rate_window(
    reports, *, history_start: date, cutoff: date, options: RateTimeOptions,
    b: float | None = None, b_bounds: tuple[float, float] | None = None,
    window_start: date | None = None, window_stop: date | None = None,
    age_window_days: tuple[float, float] | None = None, last_n: int | None = None,
    start_rule: Literal["latest_peak"] | None = None, weights: Mapping[date, float] | None = None,
    half_life_months: float | None = None,
    base_weight: Literal["uniform", "exposure", "volume"] = "uniform",
    primary: FitStart = FitStart(), alternatives: Iterable[FitStart] = (),
) -> HistoricalRateFit:
    """Fit measured monthly active rates on calendar midpoints at a release cutoff."""
    return _historical_rate.fit(
        reports, history_start=history_start, cutoff=cutoff, options=options, b=b, b_bounds=b_bounds,
        window_start=window_start, window_stop=window_stop, age_window_days=age_window_days,
        last_n=last_n, start_rule=start_rule, weights=weights, half_life_months=half_life_months,
        base_weight=base_weight, primary=primary, alternatives=alternatives,
    )


fit_monthly_rate_window.__stability__ = "experimental"


_DEFAULT_INTERVAL_START = FitStart()


def fit_interval_rate(
    reports, *, periods: Iterable[Period], history_start: date, cutoff: date, options: RateTimeOptions,
    base_weight: Literal["uniform", "active_days"],
    b: float | None = None, b_bounds: tuple[float, float] | None = None,
    primary: FitStart = _DEFAULT_INTERVAL_START, alternatives: Iterable[FitStart] = (),
) -> IntervalRateFit:
    """Fit bounded Arps to measured active rates at declared period midpoints."""
    return _historical_rate._fit_intervals(
        reports, periods=periods, history_start=history_start, cutoff=cutoff, options=options,
        b=b, b_bounds=b_bounds, base_weight=base_weight, primary=primary, alternatives=alternatives,
    )


vars(fit_interval_rate)["__stability__"] = "experimental"


def fit_monthly_rate_transformed(
    reports, *, history_start: date, cutoff: date, options: TransformedRateOptions,
    b: float | None = None, b_grid: tuple[float, ...] | list[float] | None = None,
    window_start: date | None = None, window_stop: date | None = None,
    age_window_days: tuple[float, float] | None = None, last_n: int | None = None,
    start_rule: Literal["latest_peak"] | None = None, weights: Mapping[date, float] | None = None,
    half_life_months: float | None = None,
    base_weight: Literal["uniform", "exposure", "volume"] = "uniform",
) -> TransformedRateFit:
    """Fit a bounded Arps curve in transformed monthly active rates."""
    return _transformed_rate.fit(
        reports, history_start=history_start, cutoff=cutoff, options=options, b=b, b_grid=b_grid,
        window_start=window_start, window_stop=window_stop, age_window_days=age_window_days,
        last_n=last_n, start_rule=start_rule, weights=weights,
        half_life_months=half_life_months, base_weight=base_weight,
    )


fit_monthly_rate_transformed.__stability__ = "experimental"


def fit_monthly_rate_duong(
    reports, *, history_start: date, cutoff: date, options: DuongRateOptions,
    window_start: date | None = None, window_stop: date | None = None,
    age_window_days: tuple[float, float] | None = None, last_n: int | None = None,
    start_rule: Literal["latest_peak"] | None = None, weights: Mapping[date, float] | None = None,
    half_life_months: float | None = None,
    base_weight: Literal["uniform", "exposure", "volume"] = "uniform",
    primary: FitStart = FitStart(), alternatives: Iterable[FitStart] = (),
) -> DuongRateFit:
    """Fit an explicitly anchored Duong curve to monthly active rates."""
    return _duong_rate_fit.fit(
        reports, history_start=history_start, cutoff=cutoff, options=options,
        window_start=window_start, window_stop=window_stop, age_window_days=age_window_days,
        last_n=last_n, start_rule=start_rule, weights=weights, half_life_months=half_life_months,
        base_weight=base_weight, primary=primary, alternatives=alternatives,
    )


fit_monthly_rate_duong.__stability__ = "experimental"


def compare_monthly_rate_curves(
    reports, *, history_start: date, holdout_start: date, cutoff: date,
    candidates: Iterable[ArpsRateCandidate | TransformedRateCandidate | DuongRateCandidate],
    include_refit: bool, window_start: date | None = None, last_n: int | None = None,
    start_rule: Literal["latest_peak"] | None = None, weights: Mapping[date, float] | None = None,
    refit_weights: Mapping[date, float] | None = None, half_life_months: float | None = None,
    base_weight: Literal["uniform", "exposure", "volume"] = "uniform",
) -> RateCurveComparison:
    """Compare declared curves on common reserved monthly active rates."""
    return _rate_curve_comparison.compare(
        reports, history_start=history_start, holdout_start=holdout_start, cutoff=cutoff,
        candidates=candidates, include_refit=include_refit, window_start=window_start,
        last_n=last_n, start_rule=start_rule, weights=weights, refit_weights=refit_weights,
        half_life_months=half_life_months, base_weight=base_weight,
    )


compare_monthly_rate_curves.__stability__ = "experimental"


def forecast(curve: Arps | Duong | SEPD | PLE | Schedule | LateBDF | ProductionCurve | ArpsProfile,
             *, as_of: date, months: int) -> tuple[ForecastRow, ...]:
    """Project a decline curve onto calendar months after as_of."""
    try:
        return _exponential.forecast(curve, as_of=as_of, months=months)
    except WellkitError as error:
        if error.code != "outside_profile":
            raise
        # The curve names its own elapsed days; report the forecast argument instead.
        first_day_past = (as_of - curve.anchor).days + 1 > curve.end_days
        name, value = ("as_of", as_of) if first_day_past else ("months", months)
        raise WellkitError(f"{name}={value} reaches past end_days {curve.end_days!r} of the curve",
                           code="outside_profile", field=name) from error


def forecast_to_limits(curve: Arps | Schedule, *, start: date, horizon: date,
                       minimum_rate_bbl_day: float | None = None,
                       time_limit: date | None = None,
                       cumulative_limit_bbl: float | None = None,
                       cumulative_basis: str | None = None,
                       historical_bbl: float | None = None) -> LimitedForecast:
    """Project an Arps curve or schedule until the first declared limit or horizon."""
    return _limits.forecast_to_limits(
        curve, start=start, horizon=horizon, minimum_rate_bbl_day=minimum_rate_bbl_day,
        time_limit=time_limit, cumulative_limit_bbl=cumulative_limit_bbl,
        cumulative_basis=cumulative_basis, historical_bbl=historical_bbl)


def reanchor(curve: Arps, *, at: date) -> Arps:
    """Move an Arps curve's anchor forward while preserving its forecasts."""
    return _anchoring.reanchor(curve, at=at)


def scale_to_rate(curve: Arps, *, at: date, rate_bbl_day: float) -> Arps:
    """Reanchor an Arps curve and set its rate at the new anchor."""
    return _anchoring.scale_to_rate(curve, at=at, rate_bbl_day=rate_bbl_day)


def scale_to_monthly_volume(curve: Arps, *, observation: MonthlyVolume) -> Arps:
    """Reanchor and scale an Arps curve to match an observed monthly volume."""
    return _anchoring.scale_to_monthly_volume(curve, observation=observation)


def nominal_to_effective(nominal: float, *, interval: float, b: float,
                         convention: str, effective_unit: str) -> float:
    """Convert nominal decline to effective decline over an explicit interval."""
    return _conventions.nominal_to_effective(nominal, interval=interval, b=b,
                                             convention=convention, effective_unit=effective_unit)


def effective_to_nominal(effective: float, *, interval: float, b: float,
                         convention: str, effective_unit: str) -> float:
    """Convert effective decline over an explicit interval to nominal decline."""
    return _conventions.effective_to_nominal(effective, interval=interval, b=b,
                                             convention=convention, effective_unit=effective_unit)


@dataclass(frozen=True)
class RatePoint:
    """Instantaneous surface rate at the start of a calendar day."""
    at: date
    rate_bbl_day: float


def _window_rate_points(points, start, stop):
    _windowed.validate_window(start, stop)
    rows = []
    try:
        items = _iterable(points, "points", code="invalid_observation")
    except WellkitError as error:
        error.field = "points"
        raise
    for index, point in enumerate(items):
        if type(point) is not RatePoint or type(point.at) is not date:
            raise WellkitError("points must be RatePoint records with datetime.date values",
                               code="invalid_observation", field=f"points[{index}]")
        if start <= point.at < stop:
            rows.append((index, point.at, point.rate_bbl_day))
    return rows


def fit_rate_time_window(points, *, start: date, stop: date, options: RateTimeOptions,
                         b: float | None = None,
                         b_bounds: tuple[float, float] | None = None) -> WindowedRateTimeFit:
    """Fit instantaneous Arps rates in [start, stop) with an explicit estimator."""
    return _windowed.fit(_window_rate_points(points, start, stop), start=start, stop=stop,
                         b=b, b_bounds=b_bounds, options=options)


fit_rate_time_window.__stability__ = "experimental"


def eur_sensitivity(points: Iterable[RatePoint], *, start: date, stop: date,
                    b_scenarios: Iterable[float], as_of: date,
                    historical_bbl: float, minimum_rate_bbl_day: float,
                    options: RateTimeOptions) -> EURSensitivity:
    """Refit each declared b and add the rate-limited tail to common-date history.

    Stable with ``options.method="ordinary"``. ``"soft_l1"`` and ``"ransac"`` are experimental
    and, called directly from Python, emit no warning.
    """
    return _windowed.sensitivity(
        _window_rate_points(points, start, stop), start=start, stop=stop, b_scenarios=b_scenarios,
        as_of=as_of, historical_bbl=historical_bbl, minimum_rate_bbl_day=minimum_rate_bbl_day,
        options=options,
    )


@dataclass(frozen=True)
class CumulativePoint:
    """Instantaneous rate observed when cumulative production reached cumulative_bbl."""
    cumulative_bbl: float
    rate_bbl_day: float


@dataclass(frozen=True, kw_only=True)
class Exponential:
    max_decline_per_day: float = 1.0


@dataclass(frozen=True, kw_only=True)
class WeightedExponential:
    """Monthly integrated exponential fit with an explicit recency half-life."""

    half_life_months: float


@dataclass(frozen=True, kw_only=True)
class Hyperbolic:
    b: float
    max_decline_per_day: float = 1.0


@dataclass(frozen=True, kw_only=True)
class FreeB:
    __stability__ = "experimental"

    b_bounds: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]


def fit_monthly(history, spec, *, start: date | None = None, stop: date | None = None):
    """Fit an Arps curve to complete calendar-month volumes in [start, stop).

    The curve is anchored at ``start``, or at the first selected month when ``start`` is None.
    """
    if type(spec) is FreeB:
        data = _exponential.prepare(history, start=start, stop=stop)
        return _free_b.fit(data, b_bounds=spec.b_bounds,
                           decline_bounds_per_day=spec.decline_bounds_per_day)
    return _fit_stable_monthly(history, spec, start=start, stop=stop)


def _fit_stable_monthly(history, spec, *, start=None, stop=None,
                        _on_fit_inputs: _exponential._FitInputs | None = None):
    data = _exponential.prepare(history, start=start, stop=stop)
    kind = type(spec)
    if kind is Exponential:
        return from_exponential(_exponential.fit(data, max_decline_per_day=spec.max_decline_per_day,
                                                _on_fit_inputs=_on_fit_inputs))
    if kind is WeightedExponential:
        return _weighted._fit(data, half_life_months=spec.half_life_months, _on_fit_inputs=_on_fit_inputs)
    if kind is Hyperbolic:
        return _fixed_b.fit(data, b=spec.b, max_decline_per_day=spec.max_decline_per_day,
                            _on_fit_inputs=_on_fit_inputs)
    raise WellkitError("spec must be Exponential, WeightedExponential, Hyperbolic or FreeB", code="invalid_model")


@dataclass(frozen=True, kw_only=True)
class RefinementControls:
    __stability__ = "experimental"

    decline_steps: int = 4
    b_steps: int = 4
    profile_atol: float = 1e-12
    profile_rtol: float = 0.0
    starts: int = 3
    parameter_atol: float = 1e-6
    loss_atol: float = 1e-20
    loss_rtol: float = 1e-12
    ambiguity_distance: float = 0.02
    max_iter: int = 3000
    max_evaluations: int = 50000


@dataclass(frozen=True, kw_only=True)
class RateTimeFixedB:
    b: float
    reference_rate_bbl_day: float
    rate_bounds_bbl_day: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class RateTimeFreeB:
    __stability__ = "experimental"

    reference_rate_bbl_day: float
    rate_bounds_bbl_day: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    b_bounds: tuple[float, float]
    controls: RefinementControls = field(default_factory=RefinementControls)


@dataclass(frozen=True)
class RateTimeFit:
    status: str
    model: Arps | None
    objective: str
    loss: float | None
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]


def _day_offsets(points, origin):
    if type(origin) is not date:
        raise WellkitError("origin must be datetime.date without time", code='invalid_date')
    pairs = []
    for point in _iterable(points, "points", code="invalid_observation"):
        if type(point) is not RatePoint or type(point.at) is not date:
            raise WellkitError("points must be RatePoint records with datetime.date values", code='invalid_observation')
        pairs.append(((point.at - origin).days, point.rate_bbl_day))
    return tuple(pairs)


def fit_rate_time(points, spec, *, origin: date) -> RateTimeFit:
    """Fit Arps q0, D and b to dated instantaneous rates; the curve is anchored at origin."""
    pairs = _day_offsets(points, origin)
    kind = type(spec)
    if kind is RateTimeFixedB:
        fitted = _rate_time.fit_rate_time(
            pairs, anchor=0, b=spec.b, reference_rate=spec.reference_rate_bbl_day,
            rate_bounds=spec.rate_bounds_bbl_day, decline_bounds=spec.decline_bounds_per_day,
            missing="raise")
        return RateTimeFit("solved", Arps(origin, fitted.initial_rate, fitted.decline, fitted.b),
                           "transformed_fixed_b_sse", float(fitted.transformed_sse),
                           fitted.active_constraints, ())
    if kind is RateTimeFreeB:
        refined = _refinement.refine_rate_time(
            pairs, anchor=0, reference_rate=spec.reference_rate_bbl_day,
            rate_bounds=spec.rate_bounds_bbl_day, decline_bounds=spec.decline_bounds_per_day,
            b_bounds=spec.b_bounds, missing="raise", **asdict(spec.controls))
        solution = refined.solution
        if solution is None:
            return RateTimeFit(refined.status, None, "normalized_rate_sse", None, (),
                               refined.diagnostics)
        model = (Arps(origin, float(solution.initial_rate), float(solution.decline),
                      float(solution.b)) if solution.initial_rate > 0 else None)
        return RateTimeFit(refined.status, model, "normalized_rate_sse", float(solution.loss),
                           solution.active_constraints, refined.diagnostics)
    raise WellkitError("spec must be RateTimeFixedB or RateTimeFreeB", code='invalid_model')


@dataclass(frozen=True, kw_only=True)
class LateFreeB:
    __stability__ = "experimental"

    reference_rate_bbl_day: float
    rate_bounds_bbl_day: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    b_bounds: tuple[float, float]
    controls: RefinementControls = field(default_factory=RefinementControls)
    b_sensitivity_floor: float = 1e-6
    sensitivity_det_floor: float = 1e-8


@dataclass(frozen=True)
class LateFit:
    status: str
    identification: str
    model: LateBDF | None
    rate_sse_bbl2_day2: float | None
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]
    b_sensitivity_rms: float | None
    sensitivity_determinant: float | None


def fit_late(points, spec, *, origin: date, bdf_since: date, bdf_until: date,
             basis: str) -> LateFit:
    """Fit the declared late boundary-dominated Fetkovich branch to dated rates in [bdf_since, bdf_until]."""
    rows = []
    for point in _iterable(points, "points", code="invalid_observation"):
        if type(point) is not RatePoint:
            raise WellkitError("points must be RatePoint records", code='invalid_observation')
        rows.append((point.at, point.rate_bbl_day))
    kind = type(spec)
    if kind is RateTimeFixedB:
        if type(bdf_until) is not date:
            raise _late.FetkovichError("date_required")
        if type(bdf_since) is date and bdf_until < bdf_since:
            raise _late.FetkovichError("invalid_bdf_window")
        if any(type(at) is date and at > bdf_until for at, _ in rows):
            raise _late.FetkovichError("outside_declared_bdf_window")
        fitted = _late.fit_late(
            rows, origin=origin, bdf_since=bdf_since, b=spec.b, basis=basis,
            reference_rate_bbl_day=spec.reference_rate_bbl_day,
            rate_bounds_bbl_day=spec.rate_bounds_bbl_day,
            decline_bounds_per_day=spec.decline_bounds_per_day)
        return LateFit("solved", "b_fixed", fitted.model, fitted.rate_sse_bbl2_day2,
                       fitted.transformed_fit.active_constraints, fitted.diagnostics, None, None)
    if kind is LateFreeB:
        fitted = _late_free_b.fit_late_free_b(
            rows, origin=origin, bdf_since=bdf_since, bdf_until=bdf_until, basis=basis,
            reference_rate_bbl_day=spec.reference_rate_bbl_day,
            rate_bounds_bbl_day=spec.rate_bounds_bbl_day,
            decline_bounds_per_day=spec.decline_bounds_per_day, b_bounds=spec.b_bounds,
            controls=asdict(spec.controls), b_sensitivity_floor=spec.b_sensitivity_floor,
            sensitivity_det_floor=spec.sensitivity_det_floor)
        solution = fitted.refinement.solution
        sensitivity = fitted.sensitivity
        return LateFit(fitted.status, fitted.identification, fitted.model,
                       fitted.rate_sse_bbl2_day2,
                       () if solution is None else solution.active_constraints,
                       fitted.diagnostics,
                       None if sensitivity is None else sensitivity.column_rms[2],
                       None if sensitivity is None else sensitivity.normalized_gram_determinant)
    raise WellkitError("spec must be RateTimeFixedB or LateFreeB", code='invalid_model')


@dataclass(frozen=True, kw_only=True)
class RateCumulativeBounds:
    q0_bounds_bbl_day: tuple[float, float]
    minimum_fitted_rate_bbl_day: float
    decline_bounds_per_day: tuple[float, float | None] = (0.0, None)


@dataclass(frozen=True)
class RateCumulativeFit:
    q0_bbl_day: float
    decline_per_day: float
    b: float
    cumulative_origin_bbl: float
    transform_reference_rate_bbl_day: float
    transform_sse: float
    rate_sse_bbl2_day2: float
    fitted_rates_bbl_day: tuple[float, ...]
    residuals_bbl_day: tuple[float, ...]
    active_constraints: tuple[str, ...]
    underflowed: tuple[str, ...]


def fit_rate_cumulative(points, *, cumulative_origin_bbl: float, b: float,
                        bounds: RateCumulativeBounds | None = None) -> RateCumulativeFit:
    """Fit Arps q0 and D for a declared b to instantaneous rates against cumulative production."""
    pairs = []
    for point in _iterable(points, "points", code="invalid_observation"):
        if type(point) is not CumulativePoint:
            raise WellkitError("points must be CumulativePoint records", code='invalid_observation')
        pairs.append({"cumulative_bbl": point.cumulative_bbl, "rate_bbl_day": point.rate_bbl_day})
    if bounds is None:
        result = _cumulative.fit_rate_cumulative(
            pairs, cumulative_origin_bbl=cumulative_origin_bbl, fixed_b=b,
            rate_unit="bbl/d", cumulative_unit="bbl")
    elif type(bounds) is RateCumulativeBounds:
        try:
            q0_bounds = list(bounds.q0_bounds_bbl_day)
            decline_bounds = list(bounds.decline_bounds_per_day)
        except TypeError as exc:
            raise _cumulative.RateCumulativeError("invalid_constraints") from exc
        result = _cumulative_active.fit_rate_cumulative(
            pairs, cumulative_origin_bbl=cumulative_origin_bbl, fixed_b=b,
            rate_unit="bbl/d", cumulative_unit="bbl",
            q0_bounds_bbl_day=q0_bounds,
            minimum_fitted_rate_bbl_day=bounds.minimum_fitted_rate_bbl_day,
            decline_bounds_per_day=decline_bounds)
    else:
        raise WellkitError("bounds must be None or RateCumulativeBounds", code='invalid_constraints')
    return RateCumulativeFit(
        result["q0_bbl_day"], result["decline_per_day"], result["b"],
        result["cumulative_origin_bbl"], result["transform_reference_rate_bbl_day"],
        result["objective_value"], result["rate_sse"], tuple(result["fitted_rates_bbl_day"]),
        tuple(result["residuals_bbl_day"]), tuple(result.get("active_constraints", ())),
        tuple(name for name, flag in result["diagnostic_underflow"].items() if flag))
