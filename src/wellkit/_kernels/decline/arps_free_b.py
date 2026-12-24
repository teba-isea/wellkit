"""Bounded free-b fit of calendar-month volumes; no family selector."""
from dataclasses import dataclass
from math import expm1, fsum, isfinite, log1p, sqrt

from ..._errors import WellkitError
from ._identification import (LEVEL, LOSS_FLOOR, FreeBEvidence, b_identified, on_bound,
                              profile_interval)
from .arps_general import Arps
from .arps_monthly import Prepared, _finite_number, _first_zero, _next, prepare
from .rate_time_window import _got

__all__ = ["FitError", "FreeBMonthlyFit", "fit"]


class FitError(WellkitError):
    """No accepted free-b fit; code and context describe why."""

    def __init__(self, code, message, **context):
        self.code = code
        self.context = context
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class FreeBMonthlyFit:
    """An accepted free-b fit of monthly volumes. ``free_b`` holds the interval of b."""

    model: Arps
    sse_bbl2: float
    b_bounds: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    observations: int
    volume_scale_bbl: float
    normalized_sse: float
    free_b: FreeBEvidence


def _bounds(value, name, *, b=False):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise WellkitError(f"{name} must contain two finite numbers, got {_got(value)}",
                           code="invalid_model", field=name)
    result = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise WellkitError(f"{name} must contain two finite numbers, got {_got(v)}",
                               code="invalid_model", field=name)
        if not _finite_number(v):
            raise WellkitError(f"{name} must be finite, got {_got(v)}", code="invalid_model",
                               field=name)
        result.append(float(v))
    lo, hi = result
    if not 0 <= lo < hi or (b and not 0 < lo < hi < 1):
        limit = "0 < low < high < 1" if b else "0 <= low < high, in 1/day"
        raise WellkitError(f"{name} must satisfy {limit}, got ({lo:g}, {hi:g})",
                           code="invalid_model", field=name)
    return lo, hi


def _minima(grid, objective):
    """Include endpoints and refine every sampled local minimum."""
    values = [objective(x)[0] for x in grid]
    candidates = [(values[0], grid[0]), (values[-1], grid[-1])]
    ratio = (sqrt(5)-1)/2
    for i in range(1, len(grid)-1):
        if (values[i] <= values[i-1] and values[i] <= values[i+1]
                and (values[i] < values[i-1] or values[i] < values[i+1])):
            lo, hi = grid[i-1], grid[i+1]
            x, z = hi-ratio*(hi-lo), lo+ratio*(hi-lo)
            fx, fz = objective(x)[0], objective(z)[0]
            for _ in range(70):
                if fx < fz:
                    hi, z, fz = z, x, fx
                    x = hi-ratio*(hi-lo)
                    fx = objective(x)[0]
                else:
                    lo, x, fx = x, z, fz
                    z = lo+ratio*(hi-lo)
                    fz = objective(z)[0]
            at = (lo+hi)/2
            candidates.append((objective(at)[0], at))
    return sorted(candidates), values


def fit(data: Prepared, *, b_bounds, decline_bounds_per_day) -> FreeBMonthlyFit:
    """Fit positive q0, D and b to unweighted integrated-volume SSE.

    Both parameter bounds are required. The fit is returned only when b and D
    are off their bounds and the 95 % profile interval of b (F test, see
    ``_identification``) reaches neither b bound. Otherwise FitError carries the
    candidate and the interval in its context. Use arps_monthly.prepare for
    sorting, window selection and the anchor.
    """
    blo, bhi = _bounds(b_bounds, "b_bounds", b=True)
    dlo, dhi = _bounds(decline_bounds_per_day, "decline_bounds_per_day")
    if not isinstance(data, Prepared):
        raise WellkitError("data must be Prepared from arps_monthly.prepare", code="invalid_observation")
    if prepare(data.observations, start=data.anchor) != data:
        raise WellkitError("Prepared must be sorted with a valid anchor", code="invalid_observation")
    zero = _first_zero(data.observations)
    if zero is not None:
        raise FitError("measured_zero", f"zero measured volume in fit window, first in {zero}")
    n = len(data.observations)
    if n < 4:
        raise FitError("insufficient_data", f"at least four positive monthly observations required, got {n}", observations=n)
    intervals = [(o.month, _next(o.month)) for o in data.observations]
    scale = max(o.volume_bbl for o in data.observations)
    y = [o.volume_bbl/scale for o in data.observations]
    energy = fsum(v*v for v in y)

    def objective(d, b):
        try:
            unit = Arps(data.anchor, 1, d, b)
            a = [unit.volume(start, stop) for start, stop in intervals]
            a_scale = max(a)
            if not isfinite(a_scale) or a_scale <= 0:
                raise WellkitError("unit volumes vanished", code="numeric_range")
            a = [v/a_scale for v in a]
            q = fsum(v*w for v, w in zip(a, y))/fsum(v*v for v in a)
            sse = fsum((q*v-w)**2 for v, w in zip(a, y))
            return sse, q, a_scale
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            raise FitError("numeric_range", "unit-volume objective not evaluable", D=d, b=b) from exc

    span_days = (intervals[-1][1]-data.anchor).days
    # Uniform D and log(1+D*T) coordinates, plus small-D resolution near zero.
    try:
        loglo, loghi = log1p(dlo*span_days), log1p(dhi*span_days)
        if not isfinite(loghi):
            raise WellkitError("D times elapsed days overflows", code="numeric_range")
        dgrid = sorted({dlo, dhi,
                        *(dlo+(dhi-dlo)*(i/64) for i in range(1, 64)),
                        *(expm1(loglo+(loghi-loglo)*(i/64))/span_days for i in range(1, 64)),
                        *(dlo+(dhi-dlo)*2.0**(-i) for i in range(1, 41))})
    except (ValueError, OverflowError) as exc:
        raise FitError("numeric_range", "decline search grid not representable") from exc
    cache = {}

    def profile(b):
        if b not in cache:
            candidates, _ = _minima(dgrid, lambda d: objective(d, b))
            sse, d = candidates[0]
            cache[b] = (sse, d)
        return cache[b]

    bgrid = [blo, *(blo+(bhi-blo)*i/32 for i in range(1, 32)), bhi]
    candidates, values = _minima(bgrid, profile)
    sse, b = candidates[0]
    _, d = profile(b)
    diagnostic = {
        "b": b, "decline_per_day": d, "normalized_sse": sse,
        "b_bounds": (blo, bhi), "decline_bounds_per_day": (dlo, dhi),
    }
    floor = LOSS_FLOOR*energy
    if max(values)-min(values) <= floor:
        raise FitError("weak_curvature", "b profile is numerically flat", **diagnostic)
    final_sse, q, a_scale = objective(d, b)
    q0 = q*(scale/a_scale)
    total = (final_sse*scale)*scale
    if not all(isfinite(v) for v in (q0, total)) or q0 <= 0:
        raise FitError("numeric_range", "final fit not representable")
    interval, degrees, problem = profile_interval(
        lambda at: profile(at)[0], b, (blo, bhi), sse, n, 3, floor)
    diagnostic.update(q0_bbl_day=q0, b_interval=interval,
                      level=None if interval is None else LEVEL,
                      degrees_of_freedom=degrees, interval_problem=problem)
    if on_bound("b", b, blo, bhi):
        raise FitError("boundary", "best b reaches an imposed boundary", **diagnostic)
    if on_bound("decline", d, dlo, dhi):
        raise FitError("boundary", "best D reaches an imposed boundary", **diagnostic)
    if problem == "profile_found_lower_objective":
        raise FitError("fit_failed", "the b profile found a lower objective than the fit", **diagnostic)
    if not b_identified(interval, (blo, bhi)):
        raise FitError("weak_curvature", "the interval of b reaches a bound or was not computed",
                       **diagnostic)
    try:
        model = Arps(data.anchor, q0, d, b)
    except (ValueError, OverflowError) as exc:
        raise FitError("numeric_range", "final fit not representable") from exc
    return FreeBMonthlyFit(model, total, (blo, bhi), (dlo, dhi), n, scale, final_sse,
                           FreeBEvidence(q0, d, b, interval, LEVEL, degrees))
