"""Classical Arps fitting with a cumulative-volume residual."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from math import expm1, fsum, hypot, isfinite, log1p, sqrt

from ..._errors import WellkitError
from ..._validation import _iterable, point_out, shown
from ..._removed import refuse_free_cumulative_b
from ._identification import on_bound
from ._least_squares import dependencies
from .arps_general import Arps, _unit_integral
from .classic_production import _b, _date, _decline_bounds, _finite, _number
from .rate_time_window import _got

_PROFILE_STEPS = 16
_PROFILE_TOLERANCE = 1e-11
_SENSITIVITY_STEP = 1e-4
_SENSITIVITY_FLOOR = 1e-5


@dataclass(frozen=True)
class CumulativeTimePoint:
    """Surface cumulative production at the beginning of a day."""

    at: date
    cumulative_bbl: float


@dataclass(frozen=True)
class CumulativeTimeFit:
    """Fitted Arps curve and diagnostics in observation order.

    ``status`` is always ``"converged"``: b is declared, not fitted.
    """

    model: Arps
    cumulative_origin_bbl: float
    basis: str
    fitted_incremental_bbl: tuple[float, ...]
    residuals_bbl: tuple[float, ...]
    rmse_bbl: float
    active_constraints: tuple[str, ...]
    identification: str
    status: str
    evaluations: int


def _profile_minimum(score, max_iterations):
    """Sample a unit interval and refine each sampled minimum, including edges."""
    from scipy.optimize import minimize_scalar

    grid = [i / _PROFILE_STEPS for i in range(_PROFILE_STEPS + 1)]
    values = [score(x) for x in grid]
    best = min(zip(values, grid))
    for i, value in enumerate(values):
        neighbors = values[max(0, i - 1):i] + values[i + 1:i + 2]
        if value > min(neighbors) or value == max(neighbors):
            continue
        left, right = grid[max(0, i - 1)], grid[min(_PROFILE_STEPS, i + 1)]
        result = minimize_scalar(
            score, bounds=(left, right), method="bounded",
            options={"xatol": _PROFILE_TOLERANCE, "maxiter": max_iterations},
        )
        x, loss = float(result.x), float(result.fun)
        if not result.success or not (left <= x <= right and isfinite(loss)):
            raise WellkitError("cumulative fit could not resolve a sampled minimum within "
                               f"max_iterations={max_iterations} iterations",
                               code="fit_not_converged", field="max_iterations")
        best = min(best, (loss, x))
    return best[1]


def _orthogonal(vector, basis):
    projection = fsum(x * y for x, y in zip(vector, basis))
    return tuple(x - projection * y for x, y in zip(vector, basis))


def _identification(shape, exposure, b):
    """Local dimensionless sensitivities after projecting out fitted directions."""
    unit = shape(exposure, b)
    scale = hypot(*unit)
    direction = tuple(value / scale for value in unit)

    def derivative(low, high, width):
        return tuple((right - left) / width / scale for left, right in zip(low, high))

    # Use an exposure step relative to max(1, D*T) so saturation remains visible.
    step = _SENSITIVITY_STEP * max(1.0, exposure)
    lower = max(0.0, exposure - step)
    upper = _finite(exposure + step)
    d_shape = derivative(shape(lower, b), shape(upper, b), (upper - lower) / max(1.0, exposure))
    return "weak" if hypot(*_orthogonal(d_shape, direction)) < _SENSITIVITY_FLOOR else "identified"


def fit_cumulative_time(points: Iterable[CumulativeTimePoint], *, origin: date, cumulative_origin_bbl: float,
                        basis: str, b: float, decline_bounds_per_day: tuple[float, float],
                        max_iterations: int = 128) -> CumulativeTimeFit:
    """Fit Arps q0 and D, for a declared b, by bounded least squares on cumulative surface volumes."""
    _date(origin)
    datum = _number(cumulative_origin_bbl, "cumulative_origin_bbl")
    if basis != "surface":
        raise WellkitError("basis must be 'surface'", code="invalid_basis", field="basis")
    dependencies("cumulative-time fitting")
    if b is None:
        refuse_free_cumulative_b()
    b = _b(b)
    lower, upper = _decline_bounds(decline_bounds_per_day)
    if type(max_iterations) is not int or max_iterations < 1:
        raise WellkitError("max_iterations must be an integer of 1 or more, got "
                           f"{_got(max_iterations)}", code="invalid_budget",
                           field="max_iterations")

    dates, times, increments = [], [], []
    previous = None
    previous_total = datum
    for index, point in enumerate(_iterable(points, "points", code="invalid_observations")):
        if type(point) is not CumulativeTimePoint:
            raise WellkitError(f"expected CumulativeTimePoint observations, got {shown(point)} in points[{index}]",
                               code="invalid_observations", field=f"points[{index}]")
        try:
            elapsed = (_date(point.at) - origin).days
            total = _number(point.cumulative_bbl, "cumulative_bbl")
        except WellkitError as error:
            point_out(error, f"points[{index}]")
            raise
        if elapsed < 0 or (previous is not None and elapsed <= previous):
            raise WellkitError(f"points[{index}].at must be on or after origin {origin} and after "
                               f"the previous date, got {point.at}", code="invalid_times",
                               field=f"points[{index}].at")
        if total < previous_total or (elapsed == 0 and total != datum):
            raise WellkitError(
                f"points[{index}].cumulative_bbl must not fall and must equal "
                f"cumulative_origin_bbl at origin; got {total!r} bbl, previous {previous_total!r} "
                f"bbl", code="invalid_cumulative", field=f"points[{index}].cumulative_bbl")
        dates.append(point.at)
        times.append(elapsed)
        increments.append(total - datum)
        previous, previous_total = elapsed, total
    positive = sum(t > 0 for t in times)
    if positive < 3:
        raise WellkitError("need at least 3 observations after origin, "
                           f"got {positive}",
                           code="insufficient_points", field="points")
    volume_scale = increments[-1]
    if volume_scale == 0:
        raise WellkitError("zero cumulative growth cannot identify a positive rate",
                           code="unidentifiable_fit", field="points")

    time_scale = times[-1]
    t_scaled = tuple(t / time_scale for t in times)
    y_scaled = tuple(y / volume_scale for y in increments)
    x_lower, x_upper = _finite(lower * time_scale), _finite(upper * time_scale)
    log_lower, log_upper = log1p(x_lower), log1p(x_upper)
    evaluations = 0

    def shape(exposure, exponent):
        return tuple(_unit_integral(exposure, exponent, t) for t in t_scaled)

    def candidate(exposure, exponent):
        nonlocal evaluations
        evaluations += 1
        values = shape(exposure, exponent)
        # Renormalize the basis to keep the dot products in range at large D*T.
        scale = values[-1]
        unit = tuple(val / scale for val in values)
        amplitude = fsum(g * y for g, y in zip(unit, y_scaled)) / fsum(g * g for g in unit)
        loss = fsum((y - amplitude * g) ** 2 for g, y in zip(unit, y_scaled))
        return loss, amplitude / scale

    def exposure_at(x):
        if x == 0:
            return x_lower
        if x == 1:
            return x_upper
        return expm1(log_lower + x * (log_upper - log_lower))

    def loss(x):
        return candidate(exposure_at(x), b)[0]

    x = _profile_minimum(loss, max_iterations)
    loss(x)  # ``evaluations`` has always counted the solution once more.
    exposure = exposure_at(x)
    _, amplitude = candidate(exposure, b)
    q0 = _finite(amplitude * (volume_scale / time_scale))
    decline = lower if x == 0 else upper if x == 1 else exposure / time_scale
    model = Arps(origin, q0, decline, b)
    fitted = tuple(0.0 if day == origin else model.volume(origin, day) for day in dates)
    residuals = tuple(actual - estimate for actual, estimate in zip(increments, fitted))
    rmse = volume_scale * sqrt(fsum((residual / volume_scale) ** 2 for residual in residuals) / len(times))
    active = []
    if x in (0, 1):
        active.append("decline_lower" if x == 0 else "decline_upper")
    elif bound := on_bound("decline", decline, lower, upper):
        active.append(bound)
    return CumulativeTimeFit(model, datum, basis, fitted, residuals, rmse, tuple(active),
                             _identification(shape, exposure, b), "converged", evaluations)
