"""Bounded transformed least squares on explicit instantaneous rate/time pairs."""
from ..._errors import WellkitError
from dataclasses import dataclass
from fractions import Fraction
from math import exp, isfinite, log, log1p

__all__ = ["RateTimeFit", "fit_rate_time"]


def _number(value):
    if type(value) not in (int, float):
        raise WellkitError("invalid_number", code="invalid_number")
    try:
        if not isfinite(float(value)):
            raise WellkitError("invalid_number", code="invalid_number")
    except OverflowError as exc:
        raise WellkitError("invalid_number", code="invalid_number") from exc
    return Fraction(value)


def _float(value, code="parameter_out_of_range"):
    try:
        result = float(value)
    except OverflowError as exc:
        raise WellkitError(code, code=code) from exc
    if not isfinite(result):
        raise WellkitError(code, code=code)
    return result


def _logratio(q, reference):
    relative = (q-reference)/reference
    if abs(relative) <= Fraction(1, 2):
        return log1p(float(relative))
    return log(float(q))-log(float(reference))


def _logfraction(value):
    relative = value-1
    if abs(relative) <= Fraction(1, 2):
        return log1p(float(relative))
    return log(value.numerator)-log(value.denominator)


def _transform(q, reference, b):
    value = _logratio(q, reference)
    if b:
        try:
            value = exp(-b*value)
        except OverflowError as exc:
            raise WellkitError("transform_out_of_range", code="transform_out_of_range") from exc
        if value == 0:
            raise WellkitError("transform_out_of_range", code="transform_out_of_range")
    return Fraction(value)


def _bounds(bounds, *, positive):
    lo, hi = map(_number, bounds)
    if lo > hi or lo < 0 or (positive and lo == 0):
        raise WellkitError("invalid_bounds", code="invalid_bounds")
    return lo, hi


@dataclass(frozen=True)
class RateTimeFit:
    anchor: Fraction
    time_scale: Fraction
    reference_rate: Fraction
    b: float
    intercept: Fraction
    slope: Fraction
    initial_rate: float
    decline: float
    transformed_sse: Fraction
    active_constraints: tuple[str, ...]
    count: int
    omitted: int

    def rates(self, times):
        """Instantaneous rates at times >= anchor, including extrapolation."""
        result = []
        for time in times:
            time = _number(time)
            if time < self.anchor:
                raise WellkitError("time_before_anchor", code="time_before_anchor")
            value = self.intercept + self.slope*(time-self.anchor)/self.time_scale
            if self.b:
                if value <= 0:
                    raise WellkitError("invalid_model_domain", code="invalid_model_domain")
                # log of a rational can be evaluated even when it exceeds float.
                exponent = _logfraction(value)
                exponent = log(float(self.reference_rate))-exponent/self.b
            else:
                exponent = _float(value, "prediction_out_of_range") + log(float(self.reference_rate))
            try:
                rate = exp(exponent)
            except OverflowError as exc:
                raise WellkitError("prediction_out_of_range", code="prediction_out_of_range") from exc
            if not isfinite(rate) or rate == 0:
                raise WellkitError("prediction_out_of_range", code="prediction_out_of_range")
            result.append(rate)
        return tuple(result)


def fit_rate_time(pairs, *, anchor, b, reference_rate, rate_bounds, decline_bounds, missing):
    """Global constrained LS in log(q/qref) or (q/qref)**(-b), fixed b.

    b=0 exponential, b=1 harmonic, 1e-6<=b<1 fixed hyperbolic. Finite positive
    rate bounds and nonnegative finite nominal decline bounds are mandatory.
    Enumerates the stationary point and exact minima on four polygon edges.
    No raw-rate nonlinear optimization, automatic b, clipping or monthly volumes.
    """
    anchor, reference = _number(anchor), _number(reference_rate)
    b = _float(_number(b))
    if b != 0 and not 1e-6 <= b <= 1:
        raise WellkitError("unsupported_b", code="unsupported_b")
    if reference <= 0:
        raise WellkitError("invalid_reference_rate", code="invalid_reference_rate")
    if missing not in ("omit", "raise"):
        raise WellkitError("invalid_missing_policy", code="invalid_missing_policy")
    qlo, qhi = _bounds(rate_bounds, positive=True)
    dlo, dhi = _bounds(decline_bounds, positive=False)
    complete, omitted = [], 0
    for time, rate in pairs:
        time = None if time is None else _number(time)
        rate = None if rate is None else _number(rate)
        if time is not None and time < anchor:
            raise WellkitError("time_before_anchor", code="time_before_anchor")
        if rate is not None and rate <= 0:
            raise WellkitError("nonpositive_rate", code="nonpositive_rate")
        if time is None or rate is None:
            if missing == "raise":
                raise WellkitError("incomplete_pair", code="incomplete_pair")
            omitted += 1
        else:
            complete.append((time, rate))
    if len(complete) < 2:
        raise WellkitError("insufficient_points", code="insufficient_points")
    if len({t for t, _ in complete}) < 2:
        raise WellkitError("unidentifiable_time_axis", code="unidentifiable_time_axis")
    scale = max(t-anchor for t, _ in complete)
    rows = [((t-anchor)/scale, _transform(q, reference, b)) for t, q in complete]
    n = len(rows)
    sx, sy = sum(x for x, _ in rows), sum(y for _, y in rows)
    sxx, sxy = sum(x*x for x, _ in rows), sum(x*y for x, y in rows)
    denominator = n*sxx-sx*sx
    unconstrained_slope = (n*sxy-sx*sy)/denominator
    unconstrained = ((sy-unconstrained_slope*sx)/n, unconstrained_slope)
    if b == 0:
        low, high = _transform(qlo, reference, b), _transform(qhi, reference, b)
        klow, khigh = -dhi*scale, -dlo*scale
        vertices = [(low, klow), (high, klow), (high, khigh), (low, khigh)]
        feasible = lambda a, c: low <= a <= high and klow <= c <= khigh
    else:
        low, high = _transform(qhi, reference, b), _transform(qlo, reference, b)
        klow, khigh = Fraction(b)*dlo*scale, Fraction(b)*dhi*scale
        vertices = [(low, klow*low), (high, klow*high), (high, khigh*high), (low, khigh*low)]
        feasible = lambda a, c: low <= a <= high and klow*a <= c <= khigh*a
    if qlo != qhi and low == high:
        raise WellkitError("collapsed_rate_bounds", code="collapsed_rate_bounds")

    def loss(candidate):
        a, c = candidate
        return sum((y-a-c*x)**2 for x, y in rows)

    candidates = [unconstrained] if feasible(*unconstrained) else []
    for start, stop in zip(vertices, vertices[1:]+vertices[:1]):
        da, dc = stop[0]-start[0], stop[1]-start[1]
        direction = [da+dc*x for x, _ in rows]
        norm = sum(v*v for v in direction)
        weight = (sum((y-start[0]-start[1]*x)*v for (x, y), v in zip(rows, direction))/norm
                  if norm else Fraction(0))
        weight = max(Fraction(0), min(Fraction(1), weight))
        candidates.append((start[0]+weight*da, start[1]+weight*dc))
    a, c = min(candidates, key=lambda p: (loss(p), p))
    active = []
    if a == (high if b else low):
        active.append("rate_lower")
    if a == (low if b else high):
        active.append("rate_upper")
    nominal = c/(Fraction(b)*a*scale) if b else -c/scale
    if nominal == dlo:
        active.append("decline_lower")
    if nominal == dhi:
        active.append("decline_upper")
    exponent = log(float(reference)) + (float(a) if b == 0 else -_logfraction(a)/b)
    try:
        initial = exp(exponent)
    except OverflowError as exc:
        raise WellkitError("parameter_out_of_range", code="parameter_out_of_range") from exc
    if not isfinite(initial) or initial <= 0:
        raise WellkitError("parameter_out_of_range", code="parameter_out_of_range")
    decline = _float(nominal)
    if nominal > 0 and decline == 0:
        raise WellkitError("parameter_out_of_range", code="parameter_out_of_range")
    return RateTimeFit(anchor, scale, reference, b, a, c, initial, decline,
                       loss((a, c)), tuple(active), n, omitted)
