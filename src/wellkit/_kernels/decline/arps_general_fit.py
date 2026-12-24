"""Monthly-volume least squares for caller-fixed Arps b in (0, 1]."""
from dataclasses import dataclass
from datetime import date
from math import fsum, isfinite, sqrt

from ..._errors import WellkitError
from .arps_general import Arps
from .arps_monthly import Prepared, _finite_number, _first_zero, _FitInputs, _next, prepare

__all__ = ["FitError", "MonthlyFit", "fit"]


class FitError(WellkitError):
    """Fit failure with a machine-readable boundary/identification/range code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class MonthlyFit:
    model: Arps
    sse_bbl2: float
    max_decline_per_day: float
    at_zero_boundary: bool
    identification: str



def from_exponential(fitted) -> MonthlyFit:
    """The exponential kernel's fit as an Arps curve with b = 0."""
    model = fitted.model
    return MonthlyFit(Arps(model.anchor, model.q0_bbl_day, model.decline_per_day, 0.0),
                      fitted.sse_bbl2, fitted.max_decline_per_day, fitted.at_zero_boundary,
                      "zero_boundary" if fitted.at_zero_boundary else "interior_bounded_profile")

def _positive_number(value, name):
    if isinstance(value, (int, float)) and _finite_number(value):
        result = float(value)
        if result > 0:
            return result
    raise WellkitError(f"{name} must be a finite positive number", code="invalid_model")


def fit(data: Prepared, *, b: float, start: date | None = None,
        stop: date | None = None, max_decline_per_day: float = 1.0,
        _on_fit_inputs: _FitInputs | None = None) -> MonthlyFit:
    """Fit q0 and nominal daily D to full-month integrals, holding b fixed.

    Search 0 <= D <= max_decline_per_day. D=0 is returned with a boundary
    flag. An upper-bound optimum or numerically flat profile raises FitError.
    No automatic family selection, b estimation or confidence interval.
    """
    b = _positive_number(b, "b")
    if b > 1:
        raise WellkitError("b must be in (0, 1]; exponential fitting has its own API",
                           code="invalid_model")
    upper = _positive_number(max_decline_per_day, "max_decline_per_day")
    if not isinstance(data, Prepared):
        raise WellkitError("data must be Prepared from arps_monthly.prepare", code="invalid_observation")
    checked = prepare(data.observations, start=data.anchor)
    if checked != data:
        raise WellkitError("Prepared must be sorted with a valid anchor", code="invalid_observation")
    data = prepare(data.observations, start=data.anchor if start is None else start, stop=stop)
    zero = _first_zero(data.observations)
    if zero is not None:
        raise FitError("measured_zero", f"measured zero inside fit window, first in {zero}")
    if len(data.observations) < 3:
        raise FitError("insufficient_data", f"at least three positive monthly observations required, got {len(data.observations)}")
    intervals = [(obs.month, _next(obs.month)) for obs in data.observations]
    scale = max(o.volume_bbl for o in data.observations)
    y = [o.volume_bbl / scale for o in data.observations]
    energy = fsum(v*v for v in y)
    if _on_fit_inputs is not None:
        _on_fit_inputs(data.observations, None)

    def profile(d):
        try:
            unit = Arps(data.anchor, 1.0, d, b)
            a = [unit.volume(begin, end) for begin, end in intervals]
            a_scale = max(a)
            if not isfinite(a_scale) or a_scale <= 0:
                raise WellkitError("zero or nonfinite unit-volume scale", code="numeric_range")
            a = [v/a_scale for v in a]
            norm = fsum(v*v for v in a)
            q = fsum(v*w for v, w in zip(a, y)) / norm
            sse = fsum((q*v-w)**2 for v, w in zip(a, y))
            return sse, q, a_scale
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            raise FitError("numeric_range", "cannot evaluate monthly-volume profile") from exc

    # Same bounded search resolution as the existing exponential fitter, but
    # using the general model's monthly integrals and scaling both A and V.
    grid = sorted({0.0, upper, *(upper*(i/256) for i in range(1, 256)),
                   *(upper*2.0**(-i) for i in range(1, 53))})
    values = [profile(d)[0] for d in grid]
    if max(values)-min(values) <= 1e-14*energy:
        raise FitError("unidentifiable", "D profile is numerically flat within search limits")
    candidates = [(values[0], 0.0), (values[-1], upper)]
    ratio = (sqrt(5)-1)/2
    for i in range(1, len(grid)-1):
        if (values[i] <= values[i-1] and values[i] <= values[i+1]
                and (values[i] < values[i-1] or values[i] < values[i+1])):
            lo, hi = grid[i-1], grid[i+1]
            x, z = hi-ratio*(hi-lo), lo+ratio*(hi-lo)
            fx, fz = profile(x)[0], profile(z)[0]
            for _ in range(100):
                if fx < fz:
                    hi, z, fz = z, x, fx
                    x = hi-ratio*(hi-lo)
                    fx = profile(x)[0]
                else:
                    lo, x, fx = x, z, fz
                    z = lo+ratio*(hi-lo)
                    fz = profile(z)[0]
            d = (lo+hi)/2
            candidates.append((profile(d)[0], d))
    sse, d = min(candidates)
    if values[0] <= 1e-28 and sse <= values[0]:
        d = 0.0
    if d >= upper*(1-1e-8):
        raise FitError("upper_boundary", "D reaches upper search limit; review or enlarge it explicitly")
    sse, q, a_scale = profile(d)
    try:
        q0 = q * (scale/a_scale)
        total = (sse*scale)*scale
        if not isfinite(q0) or q0 <= 0 or not isfinite(total):
            raise WellkitError("q0/SSE not representable", code="numeric_range")
        model = Arps(data.anchor, q0, d, b)
    except (ValueError, OverflowError) as exc:
        raise FitError("numeric_range", "finite q0/SSE cannot be identified at requested anchor") from exc
    return MonthlyFit(model, total, upper, d == 0,
                     "zero_boundary" if d == 0 else "interior_bounded_profile")
