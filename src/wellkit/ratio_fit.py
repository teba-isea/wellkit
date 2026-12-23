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
from ._errors import WellkitError
from ._kernels.decline.arps_monthly import _first
from ._kernels.production_clock import MonthlyReport as _MonthlyReport
from ._warnings import _warn_on_experimental_exports
from .multiphase import (
    _SCF_PER_MMSCF,
    _GasMonthlyVolume as GasMonthlyVolume,
    _GasStandard as GasStandard,
    _MonthlyRatio as MonthlyRatio,
    _MonthlyRatios as MonthlyRatios,
    _gas_standard,
    _number,
    _oil_months,
    _primary_volumes,
    ProjectedMonthlyRatios,
    _RatioKind,
    _reported_volumes,
    _rounded,
)

__stability__ = "experimental"

__all__ = [
    "RatioCandidate",
    "RatioComparison",
    "RatioCurveEvaluation",
    "ProjectedMonthlyRatios",
    "RatioCurveFailure",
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
    production.MonthlyForecast | production.AvailabilityForecast
)


@dataclass(frozen=True)
class RatioObservation:
    """Effective ratio and the two coordinates of its historical interval."""

    __stability__ = "stable"

    month: date
    time_days: float
    cumulative_primary: float
    value: float | None


@dataclass(frozen=True)
class RatioExclusion:
    """One month and the reason its ratio was excluded."""

    __stability__ = "stable"

    month: date
    reason: Literal["missing_associated", "zero_primary", "no_production",
                    "outside_window", "zero_ratio"]


@dataclass(frozen=True)
class RatioHistory:
    """Derived observations on one reporting basis, in chronological order."""

    __stability__ = "stable"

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

    __stability__ = "stable"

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
            got = repr(kind) if kind is not None else type(self.kind).__name__
            raise WellkitError(f"kind must be GOR, WOR, CGR or WGR, got {got}",
                               code="invalid_kind", field="kind")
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
    """A common month and the coverage of its two phase reports."""

    month: date
    primary_available_on: date | None
    associated_available_on: date | None
    primary_volume: float | None
    associated_volume: float | None
    observed_ratio: float | None
    exclusions: tuple[str, ...]
    scored: bool


@dataclass(frozen=True)
class RatioCurveFailure:
    stage: Literal["fit", "prediction"]
    code: str
    message: str
    month: date | None = None


@dataclass(frozen=True)
class RatioPrediction:
    month: date
    ratio: float
    associated_volume: float


@dataclass(frozen=True)
class RatioCurveEvaluation:
    predictions: tuple[RatioPrediction, ...]
    associated_volume_rmse: float | None
    ratio_rmse: float | None


@dataclass(frozen=True)
class RatioCurveOutcome:
    label: str
    domain: _Domain
    method: _Method
    status: Literal["fitted", "failed"]
    failure: RatioCurveFailure | None
    fit: RatioFit | None
    evaluation: RatioCurveEvaluation | None
    rank: int | None = None
    tied: bool = False


@dataclass(frozen=True)
class RatioComparison:
    history_start: date
    holdout_start: date
    cutoff: date
    training_months: tuple[RatioEvaluationMonth, ...]
    evaluation_months: tuple[RatioEvaluationMonth, ...]
    scored_months: int
    required_months: int
    order_status: Literal["ordered", "insufficient_evaluation_months", "insufficient_curves"]
    outcomes: tuple[RatioCurveOutcome, ...]
    scoring_basis: Literal["conditional on primary"] = "conditional on primary"


def compare_monthly_ratio_fits(
    kind: _RatioKind,
    primary: Iterable[_MonthlyReport],
    associated: Iterable[_MonthlyReport],
    *,
    gas_basis: GasStandard,
    history_start: date,
    holdout_start: date,
    cutoff: date,
    candidates: Iterable[RatioCandidate],
    prior_primary_volume: float = 0,
) -> RatioComparison:
    """Compare declared fits on common reserved months using actual primary volumes."""
    from ._kernels.ratio_comparison import compare

    return compare(
        kind, primary, associated, gas_basis=gas_basis, history_start=history_start,
        holdout_start=holdout_start, cutoff=cutoff, candidates=candidates,
        prior_primary_volume=prior_primary_volume,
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
            value = _rounded(Fraction(secondary) * multiplier / Fraction(main), kind)
        elif not secondary:
            exclusions.append(RatioExclusion(month, "no_production"))
        elif allow_zero_primary:
            exclusions.append(RatioExclusion(month, "zero_primary"))
        else:
            raise WellkitError(f"associated volume {secondary} must be zero when primary volume is zero",
                               code="zero_primary", context={"month": month})
        observations.append(RatioObservation(month, days, cumulative, value))
    return RatioHistory(kind, basis, prior, tuple(observations), balance, tuple(exclusions))


derive_monthly_ratios.__stability__ = "stable"


def _phase_volumes(records, is_gas, *, phase, allow_gaps=False):
    cls, name = (GasMonthlyVolume, "volume_scf") if is_gas else (decline.MonthlyVolume, "volume_bbl")
    if allow_gaps:
        return _reported_volumes(records, cls, name, phase=phase)
    return _primary_volumes(records, cls, name, phase=phase)


def _intervals(volumes, origin, balance):
    for month, volume in volumes.items():
        days = (month - origin).days + monthrange(month.year, month.month)[1] / 2
        exact_volume = Fraction(volume)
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
            got = month.isoformat() if type(month) is date else type(month).__name__
            raise WellkitError(f"{name} must be a first-of-month datetime.date, got {got}",
                               code=exc.code, field=name) from exc
    if start is not None and stop is not None and start >= stop:
        raise WellkitError(f"stop must be after start {start}, got {stop}",
                           code="invalid_window", field="stop")
    if type(exclude_zero_ratios) is not bool:
        raise WellkitError(f"exclude_zero_ratios must be True or False, got "
                           f"{type(exclude_zero_ratios).__name__}",
                           code="invalid_exclusion", field="exclude_zero_ratios")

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
        raise WellkitError(f"the fit requires at least 3 usable months, got {len(included)}",
                           code="insufficient_history", field="history")
    coordinates = [
        observation.time_days if domain == "time" else observation.cumulative_primary
        for observation in included
    ]
    reference = max(coordinates)
    if method == "power" and (min(coordinates) <= 0 or min(ratios) <= 0):
        raise WellkitError(f"a power fit requires coordinates and ratios above 0, got coordinate "
                           f"{min(coordinates)!r} and ratio {min(ratios)!r} {_RATIO_UNITS[history.kind]}; "
                           "set exclude_zero_ratios=True to omit zero ratios",
                           code="ratio_domain", field="method")
    if min(coordinates) == reference:
        raise WellkitError(f"the {len(coordinates)} fitted coordinates all equal {reference!r}; "
                           "a slope needs at least 2 distinct values",
                           code="degenerate_fit", field="domain")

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
        got = repr(value) if type(value) is str else type(value).__name__
        raise WellkitError(f"{name} must be {' or '.join(map(repr, choices))}, got {got}",
                           code=code, field=name)


def _validate_history(history):
    def reject(name, limit):
        raise WellkitError(f"{name} {limit}; derive the history with derive_monthly_ratios",
                           code="invalid_history", field=name)

    if not isinstance(history, RatioHistory):
        reject("history", f"must be a RatioHistory, got {type(history).__name__}")
    if type(history.kind) is not str or history.kind not in _RATIO_UNITS:
        reject("history.kind", "must be GOR, WOR, CGR or WGR")
    if type(history.observations) not in (tuple, list) or not history.observations:
        reject("history.observations", "must hold at least one RatioObservation")
    previous = None
    for index, row in enumerate(history.observations):
        name = f"history.observations[{index}]"
        if not isinstance(row, RatioObservation) or type(row.month) is not date or row.month.day != 1:
            reject(name, "must be a RatioObservation of a first-of-month date")
        if previous is not None and row.month <= previous:
            reject(name, "must follow the previous month")
        previous = row.month
        _number(row.time_days, f"{name}.time_days", "invalid_history")
        _number(row.cumulative_primary, f"{name}.cumulative_primary", "invalid_history")
        if row.value is not None:
            _number(row.value, f"{name}.value", "invalid_history")
    if not isinstance(history.closing_primary_volume, Fraction) or history.closing_primary_volume < 0:
        reject("history.closing_primary_volume", "must be a nonnegative Fraction")
    if type(history.exclusions) not in (tuple, list) or not all(
            isinstance(row, RatioExclusion) and type(row.month) is date for row in history.exclusions):
        reject("history.exclusions", "must hold RatioExclusion records")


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
        raise WellkitError("least-squares solve failed", code="fit_failed") from exc
    if rank != 2:
        raise WellkitError(f"the {len(features)} fitted coordinates are too close to identify a slope "
                           f"(rank {int(rank)}, needs 2)", code="degenerate_fit", field="domain")
    intercept, slope = (float(coefficient) * scale for coefficient in coefficients)
    if min(ratios) == max(ratios):
        intercept = log(ratios[0]) if method == "power" else ratios[0]
        slope = 0.0
    if not isfinite(intercept) or not isfinite(slope):
        raise WellkitError("ratio coefficients exceed floating-point range", code="numeric_range")
    return intercept, slope, int(rank), float(singular[0] / singular[-1])


def _feature(coordinate, reference, method):
    if method == "linear":
        return (coordinate - reference) / reference
    if coordinate <= 0:
        raise WellkitError("power ratios require a positive coordinate", code="ratio_domain")
    if reference / 2 <= coordinate <= reference * 2:
        return log1p((coordinate - reference) / reference)
    return log(coordinate) - log(reference)


def _predict(coordinate, reference, intercept, slope, method):
    if method == "power":
        value = intercept + slope * _feature(coordinate, reference, method)
        try:
            ratio = exp(value)
        except OverflowError as exc:
            raise WellkitError(f"power ratio exp({value!r}) exceeds floating-point range",
                               code="numeric_range", field="fit") from exc
        if ratio == 0:
            raise WellkitError(f"power ratio exp({value!r}) is below floating-point range",
                               code="numeric_range", field="fit")
        return ratio
    # Apply the full affine expression before rounding an extreme prediction.
    anchor = Fraction(intercept)
    term = Fraction(slope) * (Fraction(coordinate) - Fraction(reference)) / Fraction(reference)
    value = anchor + term
    if value >= 0:
        return _rounded(value, "linear ratio")
    tolerance = Fraction(32 * float_info.epsilon) * max(abs(anchor), abs(term))
    if abs(value) > tolerance:
        raise WellkitError(f"linear ratio is negative: {float(max(value, -Fraction(float_info.max)))!r} "
                           f"at coordinate {coordinate!r}, limit 0", code="ratio_domain", field="method")
    return 0.0


def _validate_projection_fit(fit):
    if not isinstance(fit, RatioFit):
        raise WellkitError(f"fit must be a RatioFit, got {type(fit).__name__}",
                           code="invalid_fit", field="fit")
    _choice(fit.domain, ("time", "cumulative"), "domain", "invalid_domain")
    _choice(fit.method, ("power", "linear"), "method", "invalid_method")
    if (type(fit.origin) is not date or type(fit.through) is not date
            or fit.origin.day != 1 or fit.through.day != 1 or fit.origin > fit.through):
        raise WellkitError("fit.origin and fit.through must be ordered first-of-month dates",
                           code="invalid_fit", field="origin")
    reference = _number(fit.reference, "reference", "invalid_fit", strict=True)
    lower = _number(fit.coordinate_min, "coordinate_min", "invalid_fit", strict=True)
    upper = _number(fit.coordinate_max, "coordinate_max", "invalid_fit", strict=True)
    if not lower < upper == reference:
        raise WellkitError(f"coordinate_min {lower!r} must be below coordinate_max {upper!r}, "
                           f"which must equal reference {reference!r} {fit.coordinate_unit}",
                           code="invalid_fit", field="coordinate_min")
    _number(fit.intercept, "intercept", "invalid_fit",
            floor=0 if fit.method == "linear" else -float_info.max)
    _number(fit.slope, "slope", "invalid_fit", floor=-float_info.max)
    if not isinstance(fit.closing_primary_volume, Fraction) or fit.closing_primary_volume < 0:
        raise WellkitError("closing_primary_volume must be a nonnegative Fraction",
                           code="invalid_fit", field="closing_primary_volume")
    balance = _rounded(fit.closing_primary_volume, "closing primary cumulative")
    if fit.domain == "cumulative" and upper > balance:
        raise WellkitError(f"coordinate_max {upper!r} {fit.coordinate_unit} exceeds "
                           f"closing_primary_volume {balance!r}",
                           code="invalid_fit", field="coordinate_max")


def project_monthly_ratios(
    fit: RatioFit, primary: _Forecast, *, gas_basis: GasStandard, extrapolate: bool = False
) -> ProjectedMonthlyRatios:
    """Build a monthly ratio schedule for the complete months after the fit history."""
    _validate_projection_fit(fit)
    basis = _gas_standard(gas_basis)
    fit_basis = _gas_standard(fit.gas_basis)
    if fit.kind != "WOR" and basis != fit_basis:
        raise WellkitError(f"gas_basis {basis.pressure_psia!r} psia, {basis.temperature_f!r} degF "
                           f"differs from the fit's {fit_basis.pressure_psia!r} psia, "
                           f"{fit_basis.temperature_f!r} degF", code="gas_basis_mismatch",
                           field="gas_basis")
    if type(extrapolate) is not bool:
        raise WellkitError(f"extrapolate must be True or False, got {type(extrapolate).__name__}",
                           code="invalid_extrapolation", field="extrapolate")
    is_gas = fit.kind in ("CGR", "WGR")
    records = primary if is_gas else _oil_months(primary)
    volumes = _phase_volumes(records, is_gas, phase="primary")
    start = next(iter(volumes))
    if 12 * (start.year - fit.through.year) + start.month - fit.through.month != 1:
        raise WellkitError(f"primary must start in the month after {fit.through}, got {start}",
                           code="forecast_boundary", field="primary")

    values = []
    for month, days, cumulative, _ in _intervals(volumes, fit.origin, fit.closing_primary_volume):
        coordinate = days if fit.domain == "time" else cumulative
        if not extrapolate and not fit.coordinate_min <= coordinate <= fit.coordinate_max:
            raise WellkitError(
                f"{month} is at {coordinate!r} {fit.coordinate_unit}, outside the fitted "
                f"{fit.coordinate_min!r} to {fit.coordinate_max!r}; pass extrapolate=True to allow it",
                code="extrapolation_required", field="extrapolate", context={"month": month})
        try:
            ratio = _predict(coordinate, fit.reference, fit.intercept, fit.slope, fit.method)
        except WellkitError as exc:
            raise WellkitError(f"{month}: {exc} (ratio in {fit.ratio_unit}, coordinate in "
                               f"{fit.coordinate_unit})", code=exc.code, field="fit",
                               context={"month": month}) from exc
        values.append(MonthlyRatio(month, ratio))
    values = tuple(values)
    required_basis = basis if fit.kind != "WOR" else None
    required_primary = tuple(volumes.items()) if fit.domain == "cumulative" else None
    return ProjectedMonthlyRatios(fit.kind, values, required_basis, required_primary)


for _operation in (fit_monthly_ratio, project_monthly_ratios):
    vars(_operation)["__stability__"] = "stable"


_warn_on_experimental_exports(__name__)
