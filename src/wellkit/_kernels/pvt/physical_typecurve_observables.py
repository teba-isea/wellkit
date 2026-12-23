"""Single-signal pressure or cumulative-volume fits of explicit vertical PSS."""
from dataclasses import dataclass, replace
from fractions import Fraction
from math import exp, expm1, fsum, isfinite, log, sqrt

from .physical_typecurve_fit import PhysicalFitError
from .pss_material_balance import PSSState
from .tank_wells import TANK_WELLS, with_productivity
from .vertical_pss import VerticalPSS


@dataclass(frozen=True)
class PressureObservation:
    time_s: float
    average_pressure_pa: float | None
    selected: bool = True


@dataclass(frozen=True)
class CumulativeObservation:
    time_s: float
    cumulative_m3: float | None
    selected: bool = True


@dataclass(frozen=True)
class ObservableFit:
    observable: str
    fitted_parameters: tuple[str, ...]
    reference_geometry: VerticalPSS
    geometry: VerticalPSS
    initial_pressure_pa: float
    bottomhole_pressure_pa: float
    productivity_m3_per_pa_s: float
    storage_m3_per_pa: float
    decay_per_s: float
    productivity_bounds: tuple[float, float] | None
    storage_bounds: tuple[float, float]
    observations: tuple[PressureObservation | CumulativeObservation, ...]
    excluded_count: int
    modeled_states: tuple[PSSState, ...]
    residuals: tuple[float, ...]
    residual_unit: str
    sse: float
    sse_unit: str
    rmse: float
    active_bounds: tuple[str, ...]
    relative_sensitivity_min: float
    relative_sensitivity_max: float
    sensitivity_ratio: float
    diagnostic_scale: float
    decay_span: float
    informative: bool
    status: str
    evaluations: int

    def forecast(self, times_s):
        """Return pressure, rate and reservoir cumulative volume via public APIs."""
        return self.geometry.forecast(
            times_s, initial_pressure_pa=self.initial_pressure_pa,
            bottomhole_pressure_pa=self.bottomhole_pressure_pa,
            storage_m3_per_pa=self.storage_m3_per_pa,
            pressure_unit='Pa', volume_unit='m3', time_unit='s')


def fit_pressure_storage(observations, *, geometry, initial_pressure_pa,
                         bottomhole_pressure_pa, storage_bounds, fit_start_s,
                         fit_stop_s, pressure_unit, volume_unit, time_unit,
                         storage_unit, pressure_basis) -> ObservableFit:
    """Fit S only: J is fixed by supplied VerticalPSS; pressure observes J/S.

    Unweighted original-Pa residuals of average absolute reservoir pressure.
    No second free parameter, mixed signal, time offset or geometry inference.
    """
    if pressure_basis != 'absolute_reservoir_average':
        raise PhysicalFitError('unsupported_basis')
    return _fit(observations, geometry=geometry, initial_pressure_pa=initial_pressure_pa,
                bottomhole_pressure_pa=bottomhole_pressure_pa, storage_bounds=storage_bounds,
                productivity_bounds=None, fit_start_s=fit_start_s, fit_stop_s=fit_stop_s,
                pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
                storage_unit=storage_unit, cumulative=False)


def fit_cumulative_productivity_storage(observations, *, geometry, initial_pressure_pa,
                                       bottomhole_pressure_pa, productivity_bounds,
                                       storage_bounds, fit_start_s, fit_stop_s,
                                       pressure_unit, volume_unit, time_unit,
                                       productivity_unit, storage_unit, volume_basis,
                                       cumulative_origin) -> ObservableFit:
    """Fit bounded J/S from cumulative reservoir volume since model time zero.

    Original-m3 residuals, never interval volumes; all other physics stays fixed.
    J is converted to k with the declared vertical geometry's public linear map.
    """
    if (volume_basis, cumulative_origin) != ('reservoir_reference', 'model_time_zero'):
        raise PhysicalFitError('unsupported_basis')
    if productivity_unit != 'm3/(Pa*s)':
        raise PhysicalFitError('unsupported_units')
    return _fit(observations, geometry=geometry, initial_pressure_pa=initial_pressure_pa,
                bottomhole_pressure_pa=bottomhole_pressure_pa, storage_bounds=storage_bounds,
                productivity_bounds=productivity_bounds, fit_start_s=fit_start_s, fit_stop_s=fit_stop_s,
                pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
                storage_unit=storage_unit, cumulative=True)


def fit_cumulative_storage(observations, *, geometry, initial_pressure_pa,
                           bottomhole_pressure_pa, storage_bounds, fit_start_s, fit_stop_s,
                           pressure_unit, volume_unit, time_unit, storage_unit,
                           volume_basis, cumulative_origin) -> ObservableFit:
    """Fit S only from cumulative reservoir volume, with J fixed by the well."""
    if (volume_basis, cumulative_origin) != ('reservoir_reference', 'model_time_zero'):
        raise PhysicalFitError('unsupported_basis')
    return _fit(observations, geometry=geometry, initial_pressure_pa=initial_pressure_pa,
                bottomhole_pressure_pa=bottomhole_pressure_pa, storage_bounds=storage_bounds,
                productivity_bounds=None, fit_start_s=fit_start_s, fit_stop_s=fit_stop_s,
                pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit,
                storage_unit=storage_unit, cumulative=True)


def _number(value, code):
    if type(value) not in (int, float):
        raise PhysicalFitError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise PhysicalFitError(code) from exc
    if not isfinite(value):
        raise PhysicalFitError(code)
    return value


def _positive(value):
    try:
        result = float(value)
    except OverflowError as exc:
        raise PhysicalFitError('numerical_domain') from exc
    if not isfinite(result) or result <= 0:
        raise PhysicalFitError('numerical_domain')
    return result


def _bounds(values):
    if type(values) not in (tuple, list) or len(values) != 2:
        raise PhysicalFitError('invalid_bounds')
    low, high = (_number(v, 'invalid_bounds') for v in values)
    if not 0 < low < high:
        raise PhysicalFitError('invalid_bounds')
    return low, high


def _search(lower, upper, corners, evaluate):
    lo, hi = log(lower), log(upper)
    def trial(x):
        return min(upper, max(lower, exp(x)))
    raw = sorted(set([lower, upper]+[trial(lo+(hi-lo)*i/512) for i in range(1,512)]+list(corners)))
    # A corner and a log-grid node can differ by one ulp. They must not form a
    # spurious tiny refinement bracket that hides a minimum in the next interval.
    grid = [raw[0]]
    for value in raw[1:]:
        if value > grid[-1]*(1+1e-12):
            grid.append(value)
        elif value == upper:
            grid[-1] = upper
    if len(grid) == 1:
        grid = [lower, upper]
    costs = [evaluate(v)[0] for v in grid]
    candidates = list(grid)
    ratio = (sqrt(5)-1)/2
    for i in range(1,len(grid)-1):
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
    return min(candidates, key=lambda v: evaluate(v))


def _storage_shape(x):
    # 1-(1+x)exp(-x); avoid cancellation in early-time S sensitivity.
    if x < .01:
        term = x*x/2
        terms = [term]
        for n in range(2,21):
            term *= -x*n/((n+1)*(n-1))
            terms.append(term)
        return fsum(terms)
    return -expm1(-x)-x*exp(-x)


def _fit(rows, *, geometry, initial_pressure_pa, bottomhole_pressure_pa,
         storage_bounds, productivity_bounds, fit_start_s, fit_stop_s,
         pressure_unit, volume_unit, time_unit, storage_unit, cumulative):
    if type(geometry) not in TANK_WELLS:
        raise PhysicalFitError('unsupported_geometry')
    if (pressure_unit, volume_unit, time_unit, storage_unit) != ('Pa','m3','s','m3/Pa'):
        raise PhysicalFitError('unsupported_units')
    sl, su = _bounds(storage_bounds)
    fixed_j = geometry.productivity_m3_per_pa_s
    fit_j = productivity_bounds is not None
    jl, ju = _bounds(productivity_bounds) if fit_j else (fixed_j, fixed_j)
    initial = _number(initial_pressure_pa,'invalid_pressure')
    bottom = _number(bottomhole_pressure_pa,'invalid_pressure')
    if not 0 <= bottom < initial:
        raise PhysicalFitError('invalid_pressure')
    head = initial-bottom
    if not cumulative and head/initial < 1e-12:
        raise PhysicalFitError('numerical_domain')
    start, stop = (_number(v,'invalid_window') for v in (fit_start_s,fit_stop_s))
    if not 0 <= start < stop:
        raise PhysicalFitError('invalid_window')
    row_type = CumulativeObservation if cumulative else PressureObservation
    field = 'cumulative_m3' if cumulative else 'average_pressure_pa'
    selected, seen = [], set()
    for row in rows:
        if type(row) is not row_type:
            raise PhysicalFitError('invalid_observation')
        time = _number(row.time_s,'invalid_time')
        if time <= 0:
            raise PhysicalFitError('invalid_time')
        if time in seen:
            raise PhysicalFitError('duplicate_time')
        seen.add(time)
        if type(row.selected) is not bool:
            raise PhysicalFitError('invalid_selection')
        value = getattr(row,field)
        value = None if value is None else _number(value,'invalid_value')
        if value is not None and value < 0:
            raise PhysicalFitError('invalid_value')
        if row.selected and value is not None and start <= time < stop:
            selected.append(row_type(time,value))
    selected = tuple(sorted(selected,key=lambda r:r.time_s))
    if len(selected) < (4 if fit_j and cumulative else 3):
        raise PhysicalFitError('insufficient_observations')
    if len(selected) > 1024:
        raise PhysicalFitError('history_limit')
    times = tuple(row.time_s for row in selected)
    lower = _positive(Fraction(jl)/Fraction(su))
    upper = _positive(Fraction(ju)/Fraction(sl))
    if not lower < upper or Fraction(ju)*Fraction(times[-1])/Fraction(sl) > 10**6:
        raise PhysicalFitError('numerical_domain')
    _positive(Fraction(jl)*Fraction(times[0])/Fraction(su))
    for j in set((jl,ju)):
        model = with_productivity(geometry,j) if fit_j else geometry
        for s in (sl,su):
            model.forecast([0],initial_pressure_pa=initial,bottomhole_pressure_pa=bottom,
                           storage_m3_per_pa=s,pressure_unit='Pa',volume_unit='m3',time_unit='s')
    amplitude = _positive(Fraction(su)*Fraction(head)) if cumulative else head
    values = tuple(getattr(row,field) for row in selected)
    target = values if cumulative else tuple(v-bottom for v in values)
    scale = max(amplitude,*(abs(v) for v in target))
    normalized_amplitude = amplitude/scale
    if normalized_amplitude < 1e-50 or (cumulative and sl/su < 1e-50):
        raise PhysicalFitError('numerical_domain')
    y = tuple(v/scale for v in target)
    cache = {}
    def evaluate(decay):
        if decay not in cache:
            if cumulative:
                g = tuple(-expm1(-decay*t) for t in times)
                b = tuple(normalized_amplitude*v for v in g)
                denominator = fsum(v*v for v in b)
                if denominator == 0:
                    raise PhysicalFitError('numerical_domain')
                unconstrained = fsum(a*v for a,v in zip(y,b))/denominator
                low = float(max(Fraction(sl),Fraction(jl)/Fraction(decay))/Fraction(su))
                high = float(min(Fraction(su),Fraction(ju)/Fraction(decay))/Fraction(su))
                if low > high*(1+1e-14):
                    raise PhysicalFitError('numerical_domain')
                s = min(su,max(sl,su*min(high,max(low,unconstrained))))
                j = min(ju,max(jl,_positive(Fraction(decay)*Fraction(s))))
                s = min(su,max(sl,j/decay))
                prediction = tuple((s/su)*normalized_amplitude*(-expm1(-(j/s)*t)) for t in times)
            else:
                j = fixed_j
                s = min(su,max(sl,j/decay))
                prediction = tuple(normalized_amplitude*exp(-(j/s)*t) for t in times)
            cache[decay] = (fsum((a-b)**2 for a,b in zip(prediction,y)),j,s)
        return cache[decay]
    corners = [_positive(Fraction(j)/Fraction(s)) for j in (jl,ju) for s in (sl,su)]
    corners = [min(upper,max(lower,v)) for v in corners]
    best = _search(lower,upper,corners,evaluate)
    _,j,storage = evaluate(best)
    fitted = with_productivity(geometry,j) if fit_j else geometry
    j = fitted.productivity_m3_per_pa_s
    if not jl*(1-1e-14) <= j <= ju*(1+1e-14):
        raise PhysicalFitError('numerical_domain')
    states = fitted.forecast(times,initial_pressure_pa=initial,bottomhole_pressure_pa=bottom,
                             storage_m3_per_pa=storage,pressure_unit='Pa',volume_unit='m3',time_unit='s')
    modeled = tuple(getattr(state,field) for state in states)
    residuals = tuple(a-b for a,b in zip(modeled,values))
    exact_sse = sum((Fraction(a)-Fraction(b))**2 for a,b in zip(modeled,values))
    try:
        sse = float(exact_sse)
    except OverflowError as exc:
        raise PhysicalFitError('metric_range') from exc
    if not isfinite(sse) or (exact_sse and sse == 0):
        raise PhysicalFitError('metric_range')
    if cumulative:
        capacity = _positive(Fraction(storage)*Fraction(head))/scale
        a = tuple(capacity*((j/storage)*t)*exp(-(j/storage)*t) for t in times)
        b = tuple(capacity*_storage_shape((j/storage)*t) for t in times)
        aa,bb,ab = fsum(v*v for v in a),fsum(v*v for v in b),fsum(x*y for x,y in zip(a,b))
        largest = (aa+bb+sqrt((aa-bb)**2+4*ab*ab))/2
        # Gram determinant via orthogonal residuals, avoiding subtractive cancellation.
        if aa >= bb and aa:
            determinant = aa*fsum((y-ab/aa*x)**2 for x,y in zip(a,b))
        elif bb:
            determinant = bb*fsum((x-ab/bb*y)**2 for x,y in zip(a,b))
        else:
            determinant = 0.0
        smallest = min(largest,determinant/largest) if largest else 0.0
        sigma_min,sigma_max = sqrt(smallest/len(times)),sqrt(largest/len(times))
        if not fit_j:
            sigma_min = sigma_max = sqrt(bb/len(times))
    else:
        derivatives = tuple(head/scale*((j/storage)*t)*exp(-(j/storage)*t) for t in times)
        sigma_min = sigma_max = sqrt(fsum(v*v for v in derivatives)/len(times))
    ratio = sigma_min/sigma_max if sigma_max else 0.0
    span = (j/storage)*(times[-1]-times[0])
    informative = sigma_min >= 1e-6 and (not (cumulative and fit_j) or (ratio >= 1e-4 and span >= 1e-3))
    bounds_to_check = [('S_lower',storage,sl),('S_upper',storage,su)]
    if fit_j:
        bounds_to_check = [('J_lower',j,jl),('J_upper',j,ju)]+bounds_to_check
    active = tuple(name for name,value,bound in bounds_to_check if abs(log(value)-log(bound)) <= 1e-8)
    status = 'weak_identification' if not informative else 'active_bounds' if active else 'interior'
    return ObservableFit('cumulative_m3' if cumulative else 'average_pressure_pa',
                         ('J','S') if fit_j else ('S',),geometry,fitted,initial,bottom,j,storage,j/storage,
                         (jl,ju) if fit_j else None,(sl,su),selected,len(seen)-len(selected),states,
                         residuals,'m3' if cumulative else 'Pa',sse,'m6' if cumulative else 'Pa2',
                         sqrt(sse)/sqrt(len(times)),active,sigma_min,sigma_max,ratio,scale,span,
                         informative,status,len(cache))
