"""Bounded J/S rate fit in the explicit centered vertical PSS closure."""
from dataclasses import dataclass, replace
from fractions import Fraction
from math import exp, fsum, isfinite, log, sqrt

from .physical_typecurve_fit import PhysicalFitError, RateObservation
from .vertical_pss import VerticalPSS
from .pss_material_balance import PSSState


def _finite(value, code):
    if type(value) not in (int, float):
        raise PhysicalFitError(code)
    try:
        result = float(value)
    except OverflowError as exc:
        raise PhysicalFitError(code) from exc
    if not isfinite(result):
        raise PhysicalFitError(code)
    return result


@dataclass(frozen=True)
class JointFit:
    reference_geometry: VerticalPSS
    geometry: VerticalPSS
    initial_pressure_pa: float
    bottomhole_pressure_pa: float
    productivity_m3_per_pa_s: float
    storage_m3_per_pa: float
    decay_per_s: float
    initial_rate_m3_per_s: float
    productivity_bounds: tuple[float, float]
    storage_bounds: tuple[float, float]
    observations: tuple[RateObservation, ...]
    excluded_count: int
    modeled_states: tuple[PSSState, ...]
    residuals_m3_per_s: tuple[float, ...]
    sse_m6_per_s2: float
    rmse_m3_per_s: float
    active_bounds: tuple[str, ...]
    relative_sensitivity_min: float
    relative_sensitivity_max: float
    sensitivity_ratio: float
    decay_span: float
    decay_bounds_per_s: tuple[float, float]
    diagnostic_rate_scale_m3_per_s: float
    informative: bool
    status: str
    evaluations: int

    def forecast(self, times_s):
        """Reservoir-condition volume, elapsed SI seconds; no surface conversion."""
        return self.geometry.forecast(
            times_s, initial_pressure_pa=self.initial_pressure_pa,
            bottomhole_pressure_pa=self.bottomhole_pressure_pa,
            storage_m3_per_pa=self.storage_m3_per_pa,
            pressure_unit='Pa', volume_unit='m3', time_unit='s')


def fit_productivity_storage(observations, *, geometry, initial_pressure_pa,
                             bottomhole_pressure_pa, productivity_bounds,
                             storage_bounds, fit_start_s, fit_stop_s,
                             pressure_unit, volume_unit, time_unit, rate_unit,
                             productivity_unit, storage_unit) -> JointFit:
    """Fit positive bounded J and S from original-unit, unweighted rate residuals.

    Only VerticalPSS is accepted. All geometric dimensions, viscosity and skin
    stay fixed; J changes via k = k_reference * J/J_reference. No geometry/PVT
    inference. The profiled scalar search is deterministic, not a uniqueness or
    global optimization certificate. See the companion contract for limits.
    """
    if type(geometry) is not VerticalPSS:
        raise PhysicalFitError('unsupported_geometry')
    if (pressure_unit, volume_unit, time_unit, rate_unit, productivity_unit, storage_unit) != (
            'Pa', 'm3', 's', 'm3/s', 'm3/(Pa*s)', 'm3/Pa'):
        raise PhysicalFitError('unsupported_units')

    def bounds(values):
        if type(values) not in (list, tuple) or len(values) != 2:
            raise PhysicalFitError('invalid_bounds')
        low, high = (_finite(v, 'invalid_bounds') for v in values)
        if not 0 < low < high:
            raise PhysicalFitError('invalid_bounds')
        return low, high

    jl, ju = bounds(productivity_bounds)
    sl, su = bounds(storage_bounds)
    start, stop = (_finite(v, 'invalid_window') for v in (fit_start_s, fit_stop_s))
    if not 0 <= start < stop:
        raise PhysicalFitError('invalid_window')
    initial = _finite(initial_pressure_pa, 'invalid_pressure')
    bottom = _finite(bottomhole_pressure_pa, 'invalid_pressure')
    if not 0 <= bottom < initial:
        raise PhysicalFitError('invalid_pressure')
    head = initial-bottom
    selected, seen = [], set()
    for row in observations:
        if type(row) is not RateObservation:
            raise PhysicalFitError('invalid_observation')
        time = _finite(row.time_s, 'invalid_time')
        if time <= 0:
            raise PhysicalFitError('invalid_time')
        if time in seen:
            raise PhysicalFitError('duplicate_time')
        seen.add(time)
        if type(row.selected) is not bool:
            raise PhysicalFitError('invalid_selection')
        rate = None if row.rate_m3_per_s is None else _finite(row.rate_m3_per_s, 'invalid_rate')
        if rate is not None and rate < 0:
            raise PhysicalFitError('invalid_rate')
        if row.selected and rate is not None and start <= time < stop:
            selected.append(RateObservation(time, rate))
    selected = tuple(sorted(selected, key=lambda row: row.time_s))
    if len(selected) < 4:
        raise PhysicalFitError('insufficient_observations')
    if len(selected) > 1024:
        raise PhysicalFitError('history_limit')

    def positive(value):
        try:
            result = float(value)
        except OverflowError as exc:
            raise PhysicalFitError('numerical_domain') from exc
        if not isfinite(result) or result <= 0:
            raise PhysicalFitError('numerical_domain')
        return result

    # Exact arithmetic for range checks, including coupled corners and k transform.
    lf = Fraction(jl)/Fraction(su)
    uf = Fraction(ju)/Fraction(sl)
    lower, upper = positive(lf), positive(uf)
    if not lower < upper or uf*Fraction(selected[-1].time_s) > 100:
        raise PhysicalFitError('numerical_domain')
    positive(lf*Fraction(selected[0].time_s))
    for j in (jl, ju):
        positive(Fraction(j)*Fraction(head))
        k = positive(Fraction(geometry.permeability_m2)*Fraction(j)
                     / Fraction(geometry.productivity_m3_per_pa_s))
        candidate = replace(geometry, permeability_m2=k)
        for s in (sl, su):
            candidate.forecast([0], initial_pressure_pa=initial, bottomhole_pressure_pa=bottom,
                               storage_m3_per_pa=s, pressure_unit='Pa', volume_unit='m3', time_unit='s')
    amplitude_scale = positive(Fraction(ju)*Fraction(head))
    scale = max(amplitude_scale, *(r.rate_m3_per_s for r in selected))
    # A constant normalization protects arithmetic; it does not change weights/objective.
    y = tuple(r.rate_m3_per_s/scale for r in selected)
    reference_amplitude = amplitude_scale/scale
    if reference_amplitude < 1e-50 or jl/ju < 1e-50:
        raise PhysicalFitError('numerical_domain')
    times = tuple(r.time_s for r in selected)
    cache = {}

    def evaluate(decay):
        if decay not in cache:
            e = tuple(exp(-decay*t) for t in times)
            # In j/ju coordinates; at fixed decay J is linear in the rate model.
            b = tuple(reference_amplitude*v for v in e)
            denominator = fsum(v*v for v in b)
            if denominator == 0:
                raise PhysicalFitError('numerical_domain')
            unconstrained = fsum(a*v for a, v in zip(y, b))/denominator
            low = float(max(Fraction(jl), Fraction(decay)*Fraction(sl))/Fraction(ju))
            high = float(min(Fraction(ju), Fraction(decay)*Fraction(su))/Fraction(ju))
            if not isfinite(low+high) or low > high*(1+1e-14):
                raise PhysicalFitError('numerical_domain')
            j = ju*min(high, max(low, unconstrained))
            # Clamp last-bit corner rounding; S derived consistently from J/lambda.
            j = min(ju, max(jl, j))
            s = min(su, max(sl, j/decay))
            decay_actual = j/s
            prediction = tuple((j/ju)*reference_amplitude*exp(-decay_actual*t) for t in times)
            cost = fsum((p-v)**2 for p, v in zip(prediction, y))
            cache[decay] = (cost, j, s)
        return cache[decay]

    lo, hi = log(lower), log(upper)
    def trial(x):
        return min(upper, max(lower, exp(x)))
    # Include every J/S corner (profile constraint switches) as well as fixed grid.
    grid = sorted(set([lower, upper] + [trial(lo+(hi-lo)*i/512) for i in range(1,512)]
                      + [min(upper, max(lower, positive(Fraction(j)/Fraction(s))))
                         for j in (jl, ju) for s in (sl, su)]))
    costs = [evaluate(v)[0] for v in grid]
    candidates = list(grid)
    ratio = (sqrt(5)-1)/2
    for i in range(1, len(grid)-1):
        # Flat plateaus do not generate hundreds of redundant refinements.
        if costs[i] <= costs[i-1] and costs[i] <= costs[i+1] and (
                costs[i] < costs[i-1] or costs[i] < costs[i+1]):
            a, b = log(grid[i-1]), log(grid[i+1])
            x, z = b-ratio*(b-a), a+ratio*(b-a)
            fx, fz = evaluate(trial(x))[0], evaluate(trial(z))[0]
            for _ in range(100):
                if fx < fz:
                    b, z, fz = z, x, fx
                    x = b-ratio*(b-a)
                    fx = evaluate(trial(x))[0]
                else:
                    a, x, fx = x, z, fz
                    z = a+ratio*(b-a)
                    fz = evaluate(trial(z))[0]
            candidates.append(trial((a+b)/2))
    best = min(candidates, key=lambda v: (evaluate(v)[0], evaluate(v)[1], evaluate(v)[2]))
    _, j, storage = evaluate(best)
    k = positive(Fraction(geometry.permeability_m2)*Fraction(j)
                 / Fraction(geometry.productivity_m3_per_pa_s))
    fitted = replace(geometry, permeability_m2=k)
    # Public geometry/balance is the final authority, including float k->J rounding.
    j = fitted.productivity_m3_per_pa_s
    if not jl*(1-1e-14) <= j <= ju*(1+1e-14):
        raise PhysicalFitError('numerical_domain')
    states = fitted.forecast(times, initial_pressure_pa=initial, bottomhole_pressure_pa=bottom,
                             storage_m3_per_pa=storage, pressure_unit='Pa', volume_unit='m3', time_unit='s')
    residuals = tuple(a.rate_m3_per_s-b.rate_m3_per_s for a, b in zip(states, selected))
    exact = sum((Fraction(a.rate_m3_per_s)-Fraction(b.rate_m3_per_s))**2 for a, b in zip(states, selected))
    try:
        sse = float(exact)
    except OverflowError as exc:
        raise PhysicalFitError('metric_range') from exc
    if not isfinite(sse) or (exact and sse == 0):
        raise PhysicalFitError('metric_range')
    # Singular values of normalized rate Jacobian w.r.t. (log J, log S).
    # A Gram determinant computed as pairwise wedges avoids cancellation at rank one.
    a = tuple(state.rate_m3_per_s/scale*(1-(j/storage)*t) for t, state in zip(times, states))
    b = tuple(state.rate_m3_per_s/scale*((j/storage)*t) for t, state in zip(times, states))
    aa, bb, ab = fsum(v*v for v in a), fsum(v*v for v in b), fsum(x*y for x,y in zip(a,b))
    largest = (aa+bb+sqrt((aa-bb)**2+4*ab*ab))/2
    # O(n) equivalent wedge sum via weighted variance of x, stable at small time span.
    weights = tuple((state.rate_m3_per_s/scale)**2 for state in states)
    total_weight = fsum(weights)
    mean = fsum(w*((j/storage)*t) for w,t in zip(weights,times))/total_weight if total_weight else 0
    determinant = total_weight*fsum(w*((j/storage)*t-mean)**2 for w,t in zip(weights,times))
    smallest = min(largest, determinant/largest) if largest else 0
    sigma_min, sigma_max = sqrt(smallest/len(times)), sqrt(largest/len(times))
    sensitivity_ratio = sigma_min/sigma_max if sigma_max else 0
    span = j/storage*(times[-1]-times[0])
    informative = sigma_min >= 1e-6 and sensitivity_ratio >= 1e-4 and span >= 1e-3
    active = tuple(name for name, value, bound in (
        ('J_lower',j,jl), ('J_upper',j,ju), ('S_lower',storage,sl), ('S_upper',storage,su))
        if abs(log(value)-log(bound)) <= 1e-8)
    status = 'weak_identification' if not informative else 'active_bounds' if active else 'interior'
    return JointFit(geometry, fitted, initial, bottom, j, storage, j/storage, j*head,
                    (jl,ju), (sl,su), selected, len(seen)-len(selected), states, residuals, sse,
                    sqrt(sse)/sqrt(len(times)), active, sigma_min, sigma_max, sensitivity_ratio,
                    span, (lower,upper), scale, informative, status, len(cache))
