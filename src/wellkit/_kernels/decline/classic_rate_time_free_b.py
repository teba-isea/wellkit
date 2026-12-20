"""Explicit-resolution free-b grid search using one normalized rate objective."""
from ..._errors import WellkitError
from dataclasses import dataclass
from fractions import Fraction
from math import exp, isfinite, log1p

__all__ = ["ProfilePoint", "FreeBFit", "fit_rate_time_free_b"]


def _number(value):
    if type(value) not in (int, float):
        raise WellkitError("invalid_number", code="invalid_number")
    try:
        if not isfinite(float(value)):
            raise WellkitError("invalid_number", code="invalid_number")
    except OverflowError as exc:
        raise WellkitError("invalid_number", code="invalid_number") from exc
    return Fraction(value)


def _bounds(values):
    lo, hi = map(_number, values)
    if lo < 0 or lo > hi:
        raise WellkitError("invalid_bounds", code="invalid_bounds")
    return lo, hi


def _grid(lo, hi, steps):
    return (lo,) if lo == hi else tuple(lo+(hi-lo)*i/steps for i in range(steps+1))


def _shape(decline, b, elapsed):
    dt = decline*elapsed
    if dt > 600:
        raise WellkitError("scaled_time_out_of_range", code="scaled_time_out_of_range")
    product = float(b*dt)
    ratio = 1.0 if product == 0 else log1p(product)/product
    return Fraction(exp(-float(dt)*ratio))


@dataclass(frozen=True)
class ProfilePoint:
    b: Fraction
    decline: Fraction
    initial_rate: Fraction
    loss: Fraction


@dataclass(frozen=True)
class FreeBFit:
    anchor: Fraction
    reference_rate: Fraction
    initial_rate: Fraction
    decline: Fraction
    b: Fraction
    loss: Fraction
    b_step: Fraction
    decline_step: Fraction
    profile: tuple[ProfilePoint, ...]
    near_b_bounds: tuple[Fraction, Fraction]
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]
    count: int
    omitted: int
    grid_evaluations: int

    def rates(self, times):
        """Instantaneous rates; extrapolation retains the D*(time-anchor)<=600 limit."""
        result = []
        for time in times:
            elapsed = _number(time)-self.anchor
            if elapsed < 0:
                raise WellkitError("time_before_anchor", code="time_before_anchor")
            exact = self.initial_rate*_shape(self.decline, self.b, elapsed)
            rate = float(exact)
            if not isfinite(rate) or (exact > 0 and rate == 0):
                raise WellkitError("prediction_out_of_range", code="prediction_out_of_range")
            result.append(rate)
        return tuple(result)


def fit_rate_time_free_b(pairs, *, anchor, reference_rate, rate_bounds,
                         decline_bounds, b_bounds, decline_steps, b_steps,
                         profile_atol, profile_rtol, missing):
    """Profile q0 analytically, enumerate a declared finite mesh in D and b.

    Common objective is sum(((observed-q0*g(D,b,t))/reference_rate)**2).
    The returned minimum is global on the mesh, not certified over continuous b/D.
    Profile tolerances diagnose numerical alternatives, never statistical confidence.
    """
    anchor, reference = _number(anchor), _number(reference_rate)
    if reference <= 0:
        raise WellkitError("invalid_reference_rate", code="invalid_reference_rate")
    qlo, qhi = _bounds(rate_bounds)
    dlo, dhi = _bounds(decline_bounds)
    blo, bhi = _bounds(b_bounds)
    if qhi == 0 or not blo < bhi <= 1:
        raise WellkitError("invalid_bounds", code="invalid_bounds")
    for steps in (decline_steps, b_steps):
        if type(steps) is not int or not 1 <= steps <= 500:
            raise WellkitError("invalid_grid_steps", code="invalid_grid_steps")
    if (decline_steps+1)*(b_steps+1) > 250000:
        raise WellkitError("grid_budget_exceeded", code="grid_budget_exceeded")
    atol, rtol = _number(profile_atol), _number(profile_rtol)
    if min(atol, rtol) < 0:
        raise WellkitError("invalid_profile_tolerance", code="invalid_profile_tolerance")
    if missing not in ("omit", "raise"):
        raise WellkitError("invalid_missing_policy", code="invalid_missing_policy")
    rows, omitted = [], 0
    for time, rate in pairs:
        time = None if time is None else _number(time)
        rate = None if rate is None else _number(rate)
        if time is not None and time < anchor:
            raise WellkitError("time_before_anchor", code="time_before_anchor")
        if rate is not None and rate < 0:
            raise WellkitError("negative_rate", code="negative_rate")
        if time is None or rate is None:
            if missing == "raise":
                raise WellkitError("incomplete_pair", code="incomplete_pair")
            omitted += 1
        else:
            rows.append((time-anchor, rate/reference))
    if len(rows) < 3:
        raise WellkitError("insufficient_points", code="insufficient_points")
    if len({t for t, _ in rows}) < 3:
        raise WellkitError("unidentifiable_time_axis", code="unidentifiable_time_axis")
    if dhi*max(t for t, _ in rows) > 600:
        raise WellkitError("scaled_time_out_of_range", code="scaled_time_out_of_range")
    ds, bs = _grid(dlo, dhi, decline_steps), _grid(blo, bhi, b_steps)
    amin, amax = qlo/reference, qhi/reference
    profile = []
    for b in bs:
        candidates = []
        for decline in ds:
            shapes = [_shape(decline, b, t) for t, _ in rows]
            numerator = sum(y*g for (_, y), g in zip(rows, shapes))
            denominator = sum(g*g for g in shapes)
            amplitude = max(amin, min(amax, numerator/denominator))
            loss = sum((y-amplitude*g)**2 for (_, y), g in zip(rows, shapes))
            candidates.append(ProfilePoint(b, decline, amplitude*reference, loss))
        profile.append(min(candidates, key=lambda p: (p.loss, p.decline, p.initial_rate)))
    best = min(profile, key=lambda p: (p.loss, p.b, p.decline, p.initial_rate))
    tolerance = atol+rtol*abs(best.loss)
    near = [i for i, point in enumerate(profile) if point.loss <= best.loss+tolerance]
    active = []
    for name, value, low, high in (("rate", best.initial_rate, qlo, qhi),
                                   ("decline", best.decline, dlo, dhi), ("b", best.b, blo, bhi)):
        if value == low:
            active.append(name+"_lower")
        if value == high:
            active.append(name+"_upper")
    diagnostics = ["grid_minimum_only"]
    if active:
        diagnostics.append("constraint_limited")
    if best.initial_rate == 0:
        diagnostics.append("zero_rate_unidentified")
    if best.decline == 0:
        diagnostics.append("zero_decline_b_unidentified")
    if max(point.loss for point in profile)-best.loss <= tolerance:
        diagnostics.append("flat_b_profile")
    if len(near) > 1:
        diagnostics.append("b_unresolved_at_tolerance")
    if any(right > left+1 for left, right in zip(near, near[1:])):
        diagnostics.append("separated_b_alternatives")
    return FreeBFit(anchor, reference, best.initial_rate, best.decline, best.b, best.loss,
                    (bhi-blo)/b_steps, (dhi-dlo)/decline_steps, tuple(profile),
                    (bs[near[0]], bs[near[-1]]), tuple(active), tuple(diagnostics),
                    len(rows), omitted, len(ds)*len(bs))
