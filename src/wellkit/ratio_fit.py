"""Derive, fit and project one effective monthly surface production ratio."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from math import exp, hypot, isfinite, log, log1p, sqrt
from sys import float_info
from typing import Literal

from . import decline, production
from ._errors import WellkitError, _naming, _ValueRejection
from ._kernels.comparison import ComparisonFailure, ErrorMeasures
from ._kernels.decline.arps_monthly import _first
from ._kernels.production_clock import MonthlyReport as _MonthlyReport
from ._validation import why_excluded
from ._boundary import public as _public
from .multiphase import (
    _SCF_PER_MMSCF,
    GasMonthlyVolume,
    GasStandard,
    MonthlyRatio,
    MonthlyRatios,
    _checked,
    _given,
    _gas_standard,
    _number,
    _oil_months,
    _primary_volumes,
    ProjectedMonthlyRatios,
    _RatioKind,
    _reported_volumes,
    _rounded,
)

__stability__ = "stable"

__all__ = [
    "RatioCandidate",
    "RatioComparison",
    "ProjectedMonthlyRatios",
    "RatioCurveOutcome",
    "RatioEvaluationMonth",
    "RatioExclusion",
    "RatioFit",
    "RatioHistory",
    "RatioObservation",
    "RatioPrediction",
    "compare_monthly_ratio_fits",
    "derive_monthly_ratios",
    "fit_monthly_ratio",
    "project_monthly_ratios",
]

_RATIO_UNITS = {"GOR": "scf/STB", "WOR": "bbl/bbl", "CGR": "bbl/MMscf", "WGR": "bbl/MMscf"}
_Domain = Literal["time", "cumulative"]
_Method = Literal["power", "linear"]
_Volume = decline.MonthlyVolume | GasMonthlyVolume
_Forecast = Iterable[decline.MonthlyVolume] | Iterable[GasMonthlyVolume] | (
    production.MonthlyForecast | production.AvailabilityForecast | production.MonthlyFallbackForecast
)


@dataclass(frozen=True)
class RatioObservation:
    """Effective ratio and the two coordinates of its historical interval."""

    month: date
    time_days: float
    cumulative_primary: float
    value: float | None


@dataclass(frozen=True)
class RatioExclusion:
    """One month and the reason its ratio was excluded."""

    month: date
    reason: Literal["missing_associated", "zero_primary", "no_production",
                    "outside_window", "zero_ratio"]


@dataclass(frozen=True)
class RatioHistory:
    """Derived observations on one reporting basis, in chronological order."""

    kind: _RatioKind
    gas_basis: GasStandard
    prior_primary_volume: float
    observations: tuple[RatioObservation, ...]
    closing_primary_volume: Fraction
    exclusions: tuple[RatioExclusion, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class RatioFit:
    """One model, its historical support and diagnostics.

    reference, coordinate_min and coordinate_max are in coordinate_unit.
    residuals and rmse are in ratio_unit, as are the intercept and slope of a
    linear fit. A power fit has intercept = ln(ratio at reference, in
    ratio_unit) and a dimensionless slope.
    """

    kind: _RatioKind
    gas_basis: GasStandard
    domain: _Domain
    method: _Method
    origin: date
    through: date
    reference: float
    intercept: float
    slope: float
    fit_months: tuple[date, ...]
    skipped_months: tuple[date, ...]
    coordinate_min: float
    coordinate_max: float
    rank: int
    condition_number: float
    residuals: tuple[float, ...]
    rmse: float
    closing_primary_volume: Fraction = field(repr=False)
    exclusions: tuple[RatioExclusion, ...] = field(default=(), repr=False)
    coordinate_unit: Literal["days", "STB", "scf"] = field(init=False)
    ratio_unit: Literal["scf/STB", "bbl/bbl", "bbl/MMscf"] = field(init=False)

    def __post_init__(self):
        kind = self.kind if type(self.kind) is str else None
        if kind not in _RATIO_UNITS:
            raise _ValueRejection("invalid_kind", "kind", _given(self.kind),
                                  "GOR, WOR, CGR or WGR", unit="")
        cumulative = "scf" if kind in ("CGR", "WGR") else "STB"
        object.__setattr__(self, "coordinate_unit",
                           "days" if self.domain == "time" else cumulative)
        object.__setattr__(self, "ratio_unit", _RATIO_UNITS[kind])


@dataclass(frozen=True, kw_only=True)
class RatioCandidate:
    """One declared ratio equation and coordinate."""

    label: str
    domain: _Domain
    method: _Method


@dataclass(frozen=True)
class RatioEvaluationMonth:
    """One month of a comparison and the coverage of its two phase reports.

    Liquid volumes are in STB and gas volumes in scf. ``observed_ratio`` is in
    the ratio kind's unit. ``scored`` says the month's volumes are usable: it is False when
    ``exclusions`` is not empty.
    """

    month: date
    primary_available_on: date | None
    associated_available_on: date | None
    primary_volume: float | None
    associated_volume: float | None
    observed_ratio: float | None
    exclusions: tuple[str, ...]
    scored: bool


@dataclass(frozen=True)
class RatioPrediction:
    """Ratio in the ratio kind's unit and associated volume, in STB or scf, for one test month."""

    month: date
    ratio: float
    associated_volume: float


@dataclass(frozen=True)
class RatioCurveOutcome:
    """One candidate. A failed candidate has no predictions, test months or errors."""

    label: str
    domain: _Domain
    method: _Method
    status: Literal["fitted", "failed"]
    failure: ComparisonFailure | None
    fit: RatioFit | None
    fit_months: tuple[date, ...]
    test_months: tuple[date, ...]
    predictions: tuple[RatioPrediction, ...]
    errors: tuple[ErrorMeasures, ...]


@dataclass(frozen=True)
class RatioComparison:
    """Every declared candidate on the same months, in request order.

    history_rows are the months before test_start and test_rows the months from
    test_start up to test_stop. test_weights has one (month, weight) pair for
    each usable test month, and scored_months counts them, zero weights included.
    """

    kind: _RatioKind
    history_start: date
    test_start: date
    test_stop: date
    history_rows: tuple[RatioEvaluationMonth, ...]
    test_rows: tuple[RatioEvaluationMonth, ...]
    test_weights: tuple[tuple[date, float], ...]
    scored_months: int
    outcomes: tuple[RatioCurveOutcome, ...]
    scoring_basis: Literal["conditional on primary"] = "conditional on primary"


def compare_monthly_ratio_fits(
    kind: _RatioKind,
    primary: Iterable[_MonthlyReport],
    associated: Iterable[_MonthlyReport],
    *,
    gas_basis: GasStandard,
    history_start: date,
    test_start: date,
    test_stop: date,
    candidates: Iterable[RatioCandidate],
    test_weights: Iterable[tuple[date, float]] | None = None,
    prior_primary_volume: float = 0,
    as_of: date | None = None,
) -> RatioComparison:
    """Fit declared candidates before test_start and report their errors on later months.

    Fits use reports available by test_start. Errors use the months in
    [test_start, test_stop) as reported by test_stop, with the actual primary
    volume of each month. ``test_weights`` are (month, weight) pairs, one per
    usable test month; None weighs every month 1. Candidates are not ranked.
    ``as_of``, on or after test_stop, is one last release date for the fits and
    the errors: use it with reports loaded in bulk. The fits then see revisions
    published after test_start, so the errors are no longer those of a forecast
    made on that date.
    """
    from ._kernels.ratio_comparison import compare

    return compare(
        kind, primary, associated, gas_basis=gas_basis, history_start=history_start,
        test_start=test_start, test_stop=test_stop, candidates=candidates,
        test_weights=test_weights, prior_primary_volume=prior_primary_volume, as_of=as_of,
    )


def derive_monthly_ratios(
    kind: _RatioKind,
    primary: Iterable[_Volume],
    associated: Iterable[_Volume],
    *,
    gas_basis: GasStandard,
    prior_primary_volume: float = 0,
    allow_missing_associated: bool = False,
    allow_zero_primary: bool = False,
) -> RatioHistory:
    """Divide paired, realized monthly volumes in their declared surface units."""
    if kind not in ("GOR", "WOR", "CGR", "WGR"):
        raise WellkitError(f"kind must be GOR, WOR, CGR or WGR, got {kind!r}",
                           code="invalid_kind", field="kind")
    for field_name, option in (("allow_missing_associated", allow_missing_associated),
                               ("allow_zero_primary", allow_zero_primary)):
        if type(option) is bool:
            continue
        if type(option) is int and option.bit_length() > 128:
            label = f"an integer with {option.bit_length()} bits"
        else:
            label = repr(option)
        raise WellkitError(f"{field_name} must be True or False, got {label}",
                           code="invalid_exclusion", field=field_name)
    basis = _gas_standard(gas_basis)
    prior = _number(prior_primary_volume, "prior_primary_volume", "invalid_primary")
    is_gas = kind in ("CGR", "WGR")
    primary_volumes = _phase_volumes(primary, is_gas, phase="primary")
    associated_volumes = _phase_volumes(
        associated, kind == "GOR", phase="associated", allow_gaps=allow_missing_associated,
    )
    primary_months, associated_months = primary_volumes.keys(), associated_volumes.keys()
    if associated_months - primary_months or (
        not allow_missing_associated and primary_months != associated_months
    ):
        missing = sorted(primary_months - associated_months)
        extra = sorted(associated_months - primary_months)
        raise WellkitError(f"associated and primary months must match, missing {missing}, extra {extra}",
                           code="ratio_coverage")

    balance = Fraction(prior)
    origin = next(iter(primary_volumes))
    multiplier = _SCF_PER_MMSCF if is_gas else 1
    observations = []
    exclusions = []
    for month, days, cumulative, balance in _intervals(primary_volumes, origin, balance):
        main, secondary = primary_volumes[month], associated_volumes.get(month)
        value = None
        if secondary is None:
            exclusions.append(RatioExclusion(month, "missing_associated"))
        elif main:
            with _naming(month):
                value = _rounded(Fraction(secondary) * multiplier / Fraction(main), kind)
        elif not secondary:
            exclusions.append(RatioExclusion(month, "no_production"))
        elif allow_zero_primary:
            exclusions.append(RatioExclusion(month, "zero_primary"))
        else:
            raise WellkitError(f"associated volume {secondary} must be zero when primary volume is zero (month {month})",
                               code="zero_primary", context={"month": month})
        observations.append(RatioObservation(month, days, cumulative, value))
    return RatioHistory(kind, basis, prior, tuple(observations), balance, tuple(exclusions))


def _phase_volumes(records, is_gas, *, phase, allow_gaps=False):
    cls, name = (GasMonthlyVolume, "volume_scf") if is_gas else (decline.MonthlyVolume, "volume_bbl")
    if allow_gaps:
        return _reported_volumes(records, cls, name, phase=phase)
    return _primary_volumes(records, cls, name, phase=phase)


def _intervals(volumes, origin, balance):
    for month, volume in volumes.items():
        days = (month - origin).days + monthrange(month.year, month.month)[1] / 2
        exact_volume = Fraction(volume)
        with _naming(month):
            midpoint = _rounded(balance + exact_volume / 2, "mid-interval primary cumulative")
            balance += exact_volume
            _rounded(balance, "closing primary cumulative")
        yield month, days, midpoint, balance


def fit_monthly_ratio(
    history: RatioHistory,
    *,
    domain: _Domain,
    method: _Method,
    start: date | None = None,
    stop: date | None = None,
    exclude_zero_ratios: bool = False,
) -> RatioFit:
    """Fit the explicitly selected coordinate and equation to one ratio history."""
    _validate_history(history)
    _choice(domain, ("time", "cumulative"), "domain", "invalid_domain")
    _choice(method, ("power", "linear"), "method", "invalid_method")
    for name, month in (("start", start), ("stop", stop)):
        if month is None:
            continue
        try:
            _first(month)
        except WellkitError as exc:
            raise _ValueRejection(exc.code, name, _given(month), "a first-of-month datetime.date", unit="") from exc
    if start is not None and stop is not None and start >= stop:
        raise _ValueRejection("invalid_window", "stop", stop, f"a month after start {start}", unit="")
    if type(exclude_zero_ratios) is not bool:
        raise _ValueRejection("invalid_exclusion", "exclude_zero_ratios", _given(exclude_zero_ratios),
                              "True or False", unit="")

    derived = {exclusion.month: exclusion for exclusion in history.exclusions}
    included = []
    exclusions = []
    ratios = []
    for observation in history.observations:
        month, value = observation.month, observation.value
        if value is None:
            exclusions.append(derived.get(month) or RatioExclusion(month, "no_production"))
        elif (start is not None and month < start) or (stop is not None and month >= stop):
            exclusions.append(RatioExclusion(month, "outside_window"))
        elif exclude_zero_ratios and value == 0:
            exclusions.append(RatioExclusion(month, "zero_ratio"))
        else:
            included.append(observation)
            ratios.append(value)
    if len(included) < 3:
        raise _ValueRejection(
            "insufficient_history", "history", len(included), "at least 3 usable months"
            + why_excluded([(exclusion.month, exclusion.reason) for exclusion in exclusions]), unit="months")
    coordinates = [
        observation.time_days if domain == "time" else observation.cumulative_primary
        for observation in included
    ]
    reference = max(coordinates)
    if method == "power" and (min(coordinates) <= 0 or min(ratios) <= 0):
        raise _ValueRejection(
            "ratio_domain", "method", method,
            f"coordinates and ratios above 0 for a power fit; the smallest are {min(coordinates)!r} and "
            f"{min(ratios)!r} {_RATIO_UNITS[history.kind]} (exclude_zero_ratios=True omits zero ratios)",
            unit="")
    if min(coordinates) == reference:
        raise _ValueRejection("degenerate_fit", "domain", domain,
                              f"2 or more distinct coordinates; all {len(coordinates)} equal {reference!r}",
                              unit="")

    features = [_feature(x, reference, method) for x in coordinates]
    intercept, slope, rank, condition = _solve(features, ratios, method)
    residuals = tuple(
        observed - _predict(coordinate, reference, intercept, slope, method)
        for observed, coordinate in zip(ratios, coordinates, strict=True)
    )
    divisor = sqrt(len(residuals))
    rmse = hypot(*(residual / divisor for residual in residuals))
    return RatioFit(
        kind=history.kind, gas_basis=history.gas_basis, domain=domain, method=method,
        origin=history.observations[0].month, through=history.observations[-1].month,
        reference=reference, intercept=intercept, slope=slope,
        fit_months=tuple(observation.month for observation in included),
        skipped_months=tuple(exclusion.month for exclusion in exclusions),
        coordinate_min=min(coordinates), coordinate_max=reference, rank=rank,
        condition_number=condition, residuals=residuals, rmse=rmse,
        closing_primary_volume=history.closing_primary_volume,
        exclusions=tuple(exclusions),
    )


def _choice(value, choices, name, code):
    if type(value) is not str or value not in choices:
        raise _ValueRejection(code, name, _given(value), " or ".join(map(repr, choices)), unit="")


def _validate_history(history):
    def reject(name, value, expected):
        raise _ValueRejection("invalid_history", name, _given(value),
                              f"{expected}, as derive_monthly_ratios returns", unit="")

    def number(value, name, unit):
        _checked(value, name, "invalid_history", f"a finite number of 0 or more in {unit}", unit=unit)

    if not isinstance(history, RatioHistory):
        reject("history", history, "a RatioHistory")
    if type(history.kind) is not str or history.kind not in _RATIO_UNITS:
        reject("history.kind", history.kind, "GOR, WOR, CGR or WGR")
    _gas_standard(history.gas_basis)
    if type(history.observations) not in (tuple, list) or not history.observations:
        reject("history.observations", history.observations, "at least one RatioObservation")
    volume_unit = "scf" if history.kind in ("CGR", "WGR") else "STB"
    previous = None
    for index, row in enumerate(history.observations):
        name = f"history.observations[{index}]"
        if not isinstance(row, RatioObservation) or type(row.month) is not date or row.month.day != 1:
            reject(name, row, "a RatioObservation of a first-of-month date")
        if previous is not None and (
            12 * (row.month.year - previous.year) + row.month.month - previous.month != 1
        ):
            reject(f"{name}.month", row.month, f"the month after {previous}")
        previous = row.month
        with _naming(row.month):
            number(row.time_days, f"{name}.time_days", "days")
            number(row.cumulative_primary, f"{name}.cumulative_primary", volume_unit)
            if row.value is not None:
                number(row.value, f"{name}.value", _RATIO_UNITS[history.kind])
    closing = history.closing_primary_volume
    if not isinstance(closing, Fraction) or closing < 0:
        reject("history.closing_primary_volume", closing, "a nonnegative Fraction")
    if type(history.exclusions) not in (tuple, list) or not all(
            isinstance(row, RatioExclusion) and type(row.month) is date for row in history.exclusions):
        reject("history.exclusions", history.exclusions, "RatioExclusion records")


def _solve(features, ratios, method):
    import numpy as np
    from scipy.linalg import lstsq

    observed = np.asarray(ratios, dtype=float)
    scale = 1.0
    if method == "power":
        target = np.log(observed)
    else:
        scale = max(ratios) or 1.0
        target = observed / scale
    design = np.column_stack((np.ones(len(features)), features))
    try:
        coefficients, _, rank, singular = lstsq(design, target, cond=1e-12, lapack_driver="gelsd")
    except (ValueError, np.linalg.LinAlgError) as exc:
        raise _ValueRejection("fit_failed", "history", len(features),
                              "a least-squares solution", unit="months") from exc
    if rank != 2:
        raise _ValueRejection("degenerate_fit", "domain", int(rank),
                              f"rank 2 from {len(features)} fitted coordinates", unit="")
    intercept, slope = (float(coefficient) * scale for coefficient in coefficients)
    if min(ratios) == max(ratios):
        intercept = log(ratios[0]) if method == "power" else ratios[0]
        slope = 0.0
    if not isfinite(intercept) or not isfinite(slope):
        raise _ValueRejection("numeric_range", "coefficients", (intercept, slope),
                              "finite floating-point values", unit="")
    return intercept, slope, int(rank), float(singular[0] / singular[-1])


def _feature(coordinate, reference, method):
    if method == "linear":
        return (coordinate - reference) / reference
    if coordinate <= 0:
        raise _ValueRejection("ratio_domain", "coordinate", coordinate, "more than 0", unit="")
    if reference / 2 <= coordinate <= reference * 2:
        return log1p((coordinate - reference) / reference)
    return log(coordinate) - log(reference)


def _predict(coordinate, reference, intercept, slope, method):
    if method == "power":
        value = intercept + slope * _feature(coordinate, reference, method)
        try:
            ratio = exp(value)
        except OverflowError as exc:
            raise _ValueRejection("numeric_range", "fit", value,
                                  "a natural logarithm of the ratio within floating-point range",
                                  unit="") from exc
        if ratio == 0:
            raise _ValueRejection("numeric_range", "fit", value,
                                  "a power ratio above 0 in floating point", unit="")
        return ratio
    # Apply the full affine expression before rounding an extreme prediction.
    anchor = Fraction(intercept)
    term = Fraction(slope) * (Fraction(coordinate) - Fraction(reference)) / Fraction(reference)
    value = anchor + term
    if value >= 0:
        return _rounded(value, "linear ratio")
    tolerance = Fraction(32 * float_info.epsilon) * max(abs(anchor), abs(term))
    if abs(value) > tolerance:
        raise _ValueRejection("ratio_domain", "method", float(max(value, -Fraction(float_info.max))),
                          f"a linear ratio of 0 or more at coordinate {coordinate!r}", unit="")
    return 0.0


def _validate_projection_fit(fit):
    if not isinstance(fit, RatioFit):
        raise _ValueRejection("invalid_fit", "fit", type(fit).__name__, "a RatioFit", unit="")
    _choice(fit.domain, ("time", "cumulative"), "domain", "invalid_domain")
    _choice(fit.method, ("power", "linear"), "method", "invalid_method")
    if (type(fit.origin) is not date or type(fit.through) is not date
            or fit.origin.day != 1 or fit.through.day != 1 or fit.origin > fit.through):
        raise _ValueRejection("invalid_fit", "origin", _given(fit.origin),
                              f"a first-of-month date up to through {_given(fit.through)}", unit="")
    reference, lower, upper = (
        _checked(getattr(fit, name), name, "invalid_fit", f"a finite number above 0 {fit.coordinate_unit}",
                 unit=fit.coordinate_unit, strict=True)
        for name in ("reference", "coordinate_min", "coordinate_max"))
    if not lower < upper == reference:
        raise _ValueRejection("invalid_fit", "coordinate_min", lower,
                              f"less than coordinate_max {upper!r}, which equals reference {reference!r}",
                              unit=fit.coordinate_unit)
    linear = fit.method == "linear"
    _checked(fit.intercept, "intercept", "invalid_fit",
             f"a finite ratio of 0 or more in {fit.ratio_unit}" if linear else "a finite logarithm",
             floor=0 if linear else -float_info.max)
    _checked(fit.slope, "slope", "invalid_fit", "a finite number", floor=-float_info.max)
    if not isinstance(fit.closing_primary_volume, Fraction) or fit.closing_primary_volume < 0:
        raise _ValueRejection("invalid_fit", "closing_primary_volume", _given(fit.closing_primary_volume),
                              "a nonnegative Fraction", unit="")
    balance = _rounded(fit.closing_primary_volume, "closing primary cumulative")
    if fit.domain == "cumulative" and upper > balance:
        raise _ValueRejection("invalid_fit", "coordinate_max", upper,
                              f"at most closing_primary_volume {balance!r}", unit=fit.coordinate_unit)


def project_monthly_ratios(
    fit: RatioFit, primary: _Forecast, *, gas_basis: GasStandard, extrapolate: bool = False
) -> ProjectedMonthlyRatios:
    """Build a monthly ratio schedule for the complete months after the fit history."""
    _validate_projection_fit(fit)
    basis = _gas_standard(gas_basis)
    fit_basis = _gas_standard(fit.gas_basis)
    if fit.kind != "WOR" and basis != fit_basis:
        raise _ValueRejection(
            "gas_basis_mismatch", "gas_basis", (basis.pressure_psia, basis.temperature_f),
            f"the fit's {fit_basis.pressure_psia!r} psia and {fit_basis.temperature_f!r} degF",
            unit="psia, degF")
    if type(extrapolate) is not bool:
        raise _ValueRejection("invalid_extrapolation", "extrapolate", _given(extrapolate),
                              "True or False", unit="")
    is_gas = fit.kind in ("CGR", "WGR")
    records = primary if is_gas else _oil_months(primary)
    volumes = _phase_volumes(records, is_gas, phase="primary")
    start = next(iter(volumes))
    if 12 * (start.year - fit.through.year) + start.month - fit.through.month != 1:
        raise _ValueRejection("forecast_boundary", "primary", start,
                              f"a first month right after {fit.through}", unit="")

    values = []
    for month, days, cumulative, _ in _intervals(volumes, fit.origin, fit.closing_primary_volume):
        coordinate = days if fit.domain == "time" else cumulative
        if not extrapolate and not fit.coordinate_min <= coordinate <= fit.coordinate_max:
            error = _ValueRejection(
                "extrapolation_required", "extrapolate", extrapolate,
                f"True for {month} at {coordinate!r} {fit.coordinate_unit}, outside the fitted "
                f"{fit.coordinate_min!r} to {fit.coordinate_max!r}", unit="")
            error.context = {"month": month}
            raise error
        try:
            ratio = _predict(coordinate, fit.reference, fit.intercept, fit.slope, fit.method)
        except WellkitError as exc:
            error = _ValueRejection(exc.code, "month", month,
                                    f"a valid ratio in {fit.ratio_unit} from the fitted line ({exc})",
                                    unit="")
            error.context = {"month": month}
            raise error from exc
        values.append(MonthlyRatio(month, ratio))
    values = tuple(values)
    required_basis = basis if fit.kind != "WOR" else None
    required_primary = tuple(volumes.items()) if fit.domain == "cumulative" else None
    return ProjectedMonthlyRatios(fit.kind, values, required_basis, required_primary)


_public(__name__)
