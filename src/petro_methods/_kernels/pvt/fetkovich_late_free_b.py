"""Optional free-b fit of the explicitly declared empirical late BDF branch.

Fixed origin/window; public Arps refinement and LateModel, no regime/physical
inversion. Contract: specs/fetkovich-late-free-b.md.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from math import fsum, hypot, isfinite, log1p, sqrt

from .fetkovich_late import FetkovichError, LateModel
from ..decline.classic_rate_time_refinement import RefinementResult, refine_rate_time


class LateFreeBError(FetkovichError):
    """Invalid declared fit contract; inherited machine-readable .code."""


def _number(value):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            raise LateFreeBError("invalid_number")
        return float(value)
    except OverflowError:
        raise LateFreeBError("invalid_number") from None


def _bounds(values, *, positive=False):
    try:
        lo, hi = map(_number, values)
    except (TypeError, ValueError) as error:
        raise LateFreeBError("invalid_bounds") from error
    if lo < 0 or lo > hi or (positive and lo <= 0):
        raise LateFreeBError("invalid_bounds")
    return lo, hi


@dataclass(frozen=True)
class RateSensitivity:
    at: date
    d_log_rate_scale: float
    d_log_decline_scale: float
    d_b: float


@dataclass(frozen=True)
class SensitivityDiagnostic:
    rows: tuple[RateSensitivity, ...]
    column_rms: tuple[float, float, float]
    normalized_gram_determinant: float


@dataclass(frozen=True)
class LateFreeBFit:
    status: str
    identification: str
    model: LateModel | None
    refinement: RefinementResult
    bdf_until: date
    rate_sse_bbl2_day2: float | None
    sensitivity: SensitivityDiagnostic | None
    diagnostics: tuple[str, ...]


def _b_derivative(z, b):
    x = b*z
    if x < 1e-4:
        # [log(1+x)-x/(1+x)]/x², continuous through b=0.
        phi = .5+x*(-2/3+x*(3/4+x*(-4/5+x*(5/6-x*6/7))))
    else:
        phi = (log1p(x)-x/(1+x))/(x*x)
    return z*z*phi


def _sensitivities(model, rows, reference):
    sensitivities = []
    for at, _ in rows:
        z = model.decline_scale_per_day*(at-model.origin).days
        normalized_rate = model.rate(at)/reference
        values = (normalized_rate, -normalized_rate*z/(1+model.b*z),
                  normalized_rate*_b_derivative(z, model.b))
        if not all(isfinite(value) for value in values):
            raise LateFreeBError("numeric_range")
        sensitivities.append(RateSensitivity(at, *values))
    columns = tuple(tuple(getattr(row, name) for row in sensitivities)
                    for name in ("d_log_rate_scale", "d_log_decline_scale", "d_b"))
    norms = tuple(hypot(*column) for column in columns)
    if not all(isfinite(norm) for norm in norms):
        raise LateFreeBError("numeric_range")
    rms = tuple(norm/sqrt(len(rows)) for norm in norms)
    if any(norm == 0 for norm in norms):
        determinant = 0.0
    else:
        normalized = tuple(tuple(value/norm for value in column) for column, norm in zip(columns, norms))
        r01, r02, r12 = (fsum(a*b for a, b in zip(normalized[i], normalized[j]))
                         for i, j in ((0, 1), (0, 2), (1, 2)))
        determinant = max(0.0, min(1.0, 1+2*r01*r02*r12-r01*r01-r02*r02-r12*r12))
    return SensitivityDiagnostic(tuple(sensitivities), rms, determinant)


def fit_late_free_b(observations, *, origin, bdf_since, bdf_until, basis,
                    reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day,
                    b_bounds, controls, b_sensitivity_floor, sensitivity_det_floor) -> LateFreeBFit:
    """Fit q_i/D_i/b with a common rate objective and declared numerical controls.

    Only empirical_arps_bdf admits free b. Every positive instantaneous surface
    rate must lie inside the explicit inclusive calendar BDF window. No omission,
    time-origin fit, regime detection, permeability or reserve inversion.
    """
    LateModel(origin, bdf_since, 1, 1, 0, basis)  # public date/BDF/basis contract
    if basis != "empirical_arps_bdf":
        raise LateFreeBError("free_b_requires_empirical_bdf")
    if type(bdf_until) is not date:
        raise LateFreeBError("date_required")
    if bdf_until < bdf_since:
        raise LateFreeBError("invalid_bdf_window")
    reference = _number(reference_rate_bbl_day)
    if reference <= 0:
        raise LateFreeBError("positive_required")
    q_bounds = _bounds(rate_bounds_bbl_day, positive=True)
    d_bounds = _bounds(decline_bounds_per_day)
    b_bounds = _bounds(b_bounds)
    if not b_bounds[0] < b_bounds[1] <= 1:
        raise LateFreeBError("invalid_b_bounds")
    bfloor, detfloor = map(_number, (b_sensitivity_floor, sensitivity_det_floor))
    if bfloor < 0 or not 0 < detfloor < 1:
        raise LateFreeBError("invalid_identification_threshold")
    required = {"decline_steps", "b_steps", "profile_atol", "profile_rtol", "starts",
                "parameter_atol", "loss_atol", "loss_rtol", "ambiguity_distance",
                "max_iter", "max_evaluations"}
    if not isinstance(controls, Mapping) or set(controls) != required:
        raise LateFreeBError("invalid_controls")
    rows = []
    try:
        observations = tuple(observations)
    except TypeError:
        raise LateFreeBError("invalid_observation") from None
    for row in observations:
        try:
            at, rate = row
        except (TypeError, ValueError):
            raise LateFreeBError("invalid_observation") from None
        if type(at) is not date:
            raise LateFreeBError("date_required")
        if not bdf_since <= at <= bdf_until:
            raise LateFreeBError("outside_declared_bdf_window")
        rate = _number(rate)
        if rate <= 0:
            raise LateFreeBError("positive_required")
        if not isfinite(rate/reference):
            raise LateFreeBError("numeric_range")
        rows.append((at, rate))
    if len(rows) < 4:
        raise LateFreeBError("insufficient_points")
    if len({at for at, rate in rows}) != len(rows):
        raise LateFreeBError("duplicate_date")
    rows.sort()
    pairs = tuple(((at-origin).days, rate) for at, rate in rows)
    refined = refine_rate_time(pairs, anchor=0, reference_rate=reference,
                               rate_bounds=q_bounds, decline_bounds=d_bounds, b_bounds=b_bounds,
                               missing="raise", **dict(controls))
    diagnostics = ["origin_and_bdf_window_declared", "common_normalized_rate_objective",
                   "no_regime_or_physical_inversion", *refined.diagnostics]
    if bdf_since > origin:
        diagnostics.append("rate_scale_extrapolated_to_fixed_origin")
    if refined.solution is None:
        return LateFreeBFit(refined.status, "not_evaluated", None, refined, bdf_until,
                             None, None, tuple(diagnostics))
    candidate = refined.solution
    if candidate.decline == 0:
        diagnostics.append("undefined_decline_time_scale")
        return LateFreeBFit(refined.status, "undefined_time_scale", None, refined, bdf_until,
                             None, None, tuple(diagnostics))
    model = LateModel(origin, bdf_since, float(candidate.initial_rate), float(candidate.decline),
                       float(candidate.b), basis)
    try:
        sse = float(sum(((Fraction(model.rate(at))-Fraction(rate))**2 for at, rate in rows), Fraction(0)))
    except OverflowError:
        raise LateFreeBError("numeric_range") from None
    if not isfinite(sse):
        raise LateFreeBError("numeric_range")
    sensitivity = _sensitivities(model, rows, reference)
    flags = []
    if sensitivity.column_rms[2] <= bfloor:
        flags.append("weak_b_rate_sensitivity")
    if sensitivity.normalized_gram_determinant <= detfloor:
        flags.append("correlated_parameter_sensitivities")
    if "b_unresolved_at_tolerance" in refined.grid.diagnostics:
        flags.append("b_unresolved_on_declared_grid")
    if any(name in refined.diagnostics for name in
           ("ambiguous_refined_solutions", "grid_flat_b_profile", "grid_separated_b_alternatives")):
        flags.append("profile_or_refinement_ambiguity")
    diagnostics.extend(flags)
    return LateFreeBFit(refined.status, "weak" if flags else "not_flagged", model, refined,
                         bdf_until, sse, sensitivity, tuple(diagnostics))
