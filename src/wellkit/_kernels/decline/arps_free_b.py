"""Experimental bounded free-b fit of calendar-month volumes; no family selector."""
from dataclasses import dataclass
from math import expm1, fsum, isfinite, log1p, sqrt

from ..._errors import WellkitError
from .arps_general import Arps
from .arps_monthly import Prepared, _finite_number, _next, prepare

__all__ = ["FitError", "FreeBMonthlyFit", "fit"]


class FitError(WellkitError):
    """No accepted free-b fit; code and context describe why."""

    def __init__(self, code, message, **context):
        self.code = code
        self.context = context
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class FreeBMonthlyFit:
    __stability__ = "experimental"

    model: Arps
    sse_bbl2: float
    b_bounds: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    observations: int
    volume_scale_bbl: float
    normalized_sse: float
    profile_interval_b: tuple[float, float]
    profile_delta_bbl2: float
    quality: str
    context: str


def _bounds(value, name, *, b=False):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise WellkitError(f"{name} must contain two finite numbers", code="invalid_model")
    result = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise WellkitError(f"{name} must contain two finite numbers", code="invalid_model")
        if not _finite_number(v):
            raise WellkitError(f"{name} must be finite", code="invalid_model")
        result.append(float(v))
    lo, hi = result
    if not 0 <= lo < hi or (b and not 0 < lo < hi < 1):
        raise WellkitError(f"invalid {name}", code="invalid_model")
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

    Both parameter bounds are required. Reject boundaries, weak curvature and
    separated competitive profile minima. The quality screen is a numerical
    resolution/noise heuristic, not a confidence interval or physical verdict.
    Use arps_monthly.prepare for sorting, window selection and the anchor.
    """
    blo, bhi = _bounds(b_bounds, "b_bounds", b=True)
    dlo, dhi = _bounds(decline_bounds_per_day, "decline_bounds_per_day")
    if not isinstance(data, Prepared):
        raise WellkitError("data must be Prepared from arps_monthly.prepare", code="invalid_observation")
    if prepare(data.observations, start=data.anchor) != data:
        raise WellkitError("Prepared must be sorted with a valid anchor", code="invalid_observation")
    if any(o.volume_bbl == 0 for o in data.observations):
        raise FitError("measured_zero", "zero measured volume in fit window")
    n = len(data.observations)
    if n < 5:
        raise FitError("insufficient_data", "at least five positive monthly observations required", observations=n)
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
    floor = 1e-12*energy
    if max(values)-min(values) <= floor:
        raise FitError("weak_curvature", "b profile is numerically flat", **diagnostic)
    if min(b-blo, bhi-b) <= 1e-6*(bhi-blo):
        raise FitError("boundary", "best b reaches an imposed boundary", **diagnostic)
    if min(d-dlo, dhi-d) <= 1e-8*(dhi-dlo):
        raise FitError("boundary", "best D reaches an imposed boundary", **diagnostic)
    delta = max(floor, 4*sse/(n-3))
    target = sse+delta
    d_candidates, _ = _minima(dgrid, lambda at: objective(at, b))
    if objective(dlo, b)[0] <= target or objective(dhi, b)[0] <= target:
        raise FitError("weak_curvature", "competitive D profile reaches a bound", **diagnostic)
    if any(value <= target and abs(at-d) > (dhi-dlo)/64
           for value, at in d_candidates):
        raise FitError("ambiguous", "separated competitive D profile candidates", **diagnostic)
    # A separated competitive basin must not be presented as identification.
    competitive = [at for value, at in candidates if value <= target]
    if any(abs(at-b) > (bhi-blo)/32 for at in competitive):
        # Bound endpoints within the band indicate inadequate curvature, not
        # a second interior minimum; both conditions reject the fit.
        code = "weak_curvature" if any(at in (blo, bhi) for at in competitive) else "ambiguous"
        raise FitError(code, "separated competitive b profile candidates", **diagnostic)
    nodes = sorted({*bgrid, b, *(at for _, at in candidates)})
    inside = [profile(at)[0] <= target for at in nodes]
    components = sum(flag and (i == 0 or not inside[i-1]) for i, flag in enumerate(inside))
    if components != 1:
        raise FitError("ambiguous", "disconnected competitive profile regions", **diagnostic)
    if inside[0] or inside[-1]:
        raise FitError("weak_curvature", "competitive profile reaches a b bound", **diagnostic)
    first, last = inside.index(True), len(inside)-1-inside[::-1].index(True)

    def crossing(outside, within):
        for _ in range(35):
            mid = (outside+within)/2
            if profile(mid)[0] <= target:
                within = mid
            else:
                outside = mid
        return (outside+within)/2

    left = crossing(nodes[first-1], nodes[first])
    right = crossing(nodes[last+1], nodes[last])
    if right-left > 0.5*(bhi-blo):
        raise FitError("weak_curvature", "competitive profile wider than half the b domain", **diagnostic)
    try:
        final_sse, q, a_scale = objective(d, b)
        q0 = q*(scale/a_scale)
        total, increase = (final_sse*scale)*scale, (delta*scale)*scale
        if not all(isfinite(v) for v in (q0, total, increase)) or q0 <= 0:
            raise WellkitError("nonfinite q0/SSE/quality delta", code="numeric_range")
        model = Arps(data.anchor, q0, d, b)
    except (ValueError, OverflowError) as exc:
        raise FitError("numeric_range", "final fit/quality not representable") from exc
    return FreeBMonthlyFit(model, total, (blo, bhi), (dlo, dhi), n, scale, final_sse, (left, right), increase,
                     "resolved_interior_profile",
                     "bounded nested profile; heuristic competitive interval, not confidence; no global guarantee")
