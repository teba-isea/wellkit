"""Bounded one-parameter rate-history fit for explicit verified PSS geometries."""
from ..._errors import WellkitError
from dataclasses import dataclass
from fractions import Fraction
from math import exp, fsum, isfinite, log, sqrt

from .horizontal_pss import CenteredHorizontalPSS
from .tank_wells import TANK_WELLS
from .vertical_pss import VerticalPSS


class PhysicalFitError(WellkitError):
    """Rejected fit input/numerical metric; .code is stable."""
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def _number(value,code):
    if type(value) not in (int,float):
        raise PhysicalFitError(code)
    try:
        value=float(value)
    except OverflowError as exc:
        raise PhysicalFitError(code) from exc
    if not isfinite(value):
        raise PhysicalFitError(code)
    return value


@dataclass(frozen=True)
class RateObservation:
    time_s: float
    rate_m3_per_s: float | None
    selected: bool = True


@dataclass(frozen=True)
class StorageFit:
    geometry: VerticalPSS | CenteredHorizontalPSS
    initial_pressure_pa: float
    bottomhole_pressure_pa: float
    storage_m3_per_pa: float
    bounds_m3_per_pa: tuple[float,float]
    observations: tuple[RateObservation,...]
    excluded_count: int
    modeled_states: tuple
    residuals_m3_per_s: tuple[float,...]
    sse_m6_per_s2: float
    rmse_m3_per_s: float
    at_lower_bound: bool
    at_upper_bound: bool
    response_span_relative: float
    rms_log_storage_sensitivity: float
    informative: bool
    status: str
    evaluations: int

    def forecast(self,times_s):
        """Evaluate fitted physical closure; diagnostics do not certify identification."""
        return self.geometry.forecast(
            times_s,initial_pressure_pa=self.initial_pressure_pa,
            bottomhole_pressure_pa=self.bottomhole_pressure_pa,
            storage_m3_per_pa=self.storage_m3_per_pa,
            pressure_unit='Pa',volume_unit='m3',time_unit='s',
        )


def fit_storage(observations,*,geometry,initial_pressure_pa,bottomhole_pressure_pa,
                bounds_m3_per_pa,fit_start_s,fit_stop_s,
                pressure_unit,volume_unit,time_unit,rate_unit,storage_unit) -> StorageFit:
    """Fit only positive S with fixed typed geometry/J and fixed pressures.

    Minimize unweighted original-rate SSE on selected non-null observations in
    [start,stop). All times must be positive and unique; at least three selected
    finite nonnegative rates are required. No geometry inference or log-rate fit.
    """
    if type(geometry) not in TANK_WELLS:
        raise PhysicalFitError('unsupported_geometry')
    if (pressure_unit,volume_unit,time_unit,rate_unit,storage_unit) != ('Pa','m3','s','m3/s','m3/Pa'):
        raise PhysicalFitError('unsupported_units')
    if type(bounds_m3_per_pa) not in (tuple,list) or len(bounds_m3_per_pa)!=2:
        raise PhysicalFitError('invalid_bounds')
    lower,upper=(_number(v,'invalid_bounds') for v in bounds_m3_per_pa)
    if not 0 < lower < upper:
        raise PhysicalFitError('invalid_bounds')
    start,stop=(_number(v,'invalid_window') for v in (fit_start_s,fit_stop_s))
    if not 0 <= start < stop:
        raise PhysicalFitError('invalid_window')
    initial=_number(initial_pressure_pa,'invalid_pressure')
    bottom=_number(bottomhole_pressure_pa,'invalid_pressure')
    # Public model validates pressure domain and representability at both bounds.
    def predict(storage,times):
        return geometry.forecast(times,initial_pressure_pa=initial,bottomhole_pressure_pa=bottom,
                                 storage_m3_per_pa=storage,pressure_unit='Pa',volume_unit='m3',time_unit='s')
    initial_rate=predict(lower,[0])[0].rate_m3_per_s
    predict(upper,[0])
    selected,seen=[],set()
    for row in observations:
        if not isinstance(row,RateObservation):
            raise PhysicalFitError('invalid_observation')
        time=_number(row.time_s,'invalid_time')
        if time <= 0:
            raise PhysicalFitError('invalid_time')
        if time in seen:
            raise PhysicalFitError('duplicate_time')
        seen.add(time)
        if type(row.selected) is not bool:
            raise PhysicalFitError('invalid_selection')
        rate=None if row.rate_m3_per_s is None else _number(row.rate_m3_per_s,'invalid_rate')
        if rate is not None and rate < 0:
            raise PhysicalFitError('invalid_rate')
        if row.selected and rate is not None and start <= time < stop:
            selected.append(RateObservation(time,rate,True))
    selected=tuple(sorted(selected,key=lambda row:row.time_s))
    if len(selected)<3:
        raise PhysicalFitError('insufficient_observations')
    if len(selected)>1024:
        raise PhysicalFitError('history_limit')
    times=tuple(row.time_s for row in selected)
    scale=max(initial_rate,*(row.rate_m3_per_s for row in selected)) or 1.0
    cache={}
    def evaluate(storage):
        if storage not in cache:
            states=predict(storage,times)
            cost=fsum((state.rate_m3_per_s/scale-row.rate_m3_per_s/scale)**2
                      for state,row in zip(states,selected))
            cache[storage]=cost
        return cache[storage]
    lo,hi=log(lower),log(upper)
    # Fixed log grid, refine every sampled local minimum, include both endpoints.
    def trial(log_storage):
        return min(upper,max(lower,exp(log_storage)))
    grid=[lower]+[trial(lo+(hi-lo)*i/128) for i in range(1,128)]+[upper]
    costs=[evaluate(storage) for storage in grid]
    first,last=predict(lower,times),predict(upper,times)
    span=sqrt(fsum(((b.rate_m3_per_s-a.rate_m3_per_s)/scale)**2 for a,b in zip(first,last))/len(times))
    # The span threshold below only labels the fit; it does not change the search.
    candidates=list(grid)
    ratio=(sqrt(5)-1)/2
    for i in range(1,128):
        if costs[i] <= costs[i-1] and costs[i] <= costs[i+1] and (
                costs[i] < costs[i-1] or costs[i] < costs[i+1]):
            a,b=log(grid[i-1]),log(grid[i+1])
            x,z=b-ratio*(b-a),a+ratio*(b-a)
            fx,fz=evaluate(trial(x)),evaluate(trial(z))
            for _ in range(100):
                if fx < fz:
                    b,z,fz=z,x,fx
                    x=b-ratio*(b-a)
                    fx=evaluate(trial(x))
                else:
                    a,x,fx=x,z,fz
                    z=a+ratio*(b-a)
                    fz=evaluate(trial(z))
            candidates.append(trial((a+b)/2))
    best=min(candidates,key=lambda storage:(evaluate(storage),storage))
    states=predict(best,times)
    residuals=tuple(state.rate_m3_per_s-row.rate_m3_per_s for state,row in zip(states,selected))
    exact_sse=sum((Fraction(a.rate_m3_per_s)-Fraction(b.rate_m3_per_s))**2 for a,b in zip(states,selected))
    try:
        sse=float(exact_sse)
    except OverflowError as exc:
        raise PhysicalFitError('metric_range') from exc
    if not isfinite(sse) or (exact_sse and sse==0):
        raise PhysicalFitError('metric_range')
    derivatives=[]
    for time,state in zip(times,states):
        exponent=Fraction(geometry.productivity_m3_per_pa_s)*Fraction(time)/Fraction(best)
        # x*exp(-x) is numerically zero at this scale even with max finite amplitude.
        derivatives.append(0.0 if exponent > 10000 else state.rate_m3_per_s/scale*float(exponent))
    sensitivity=sqrt(fsum(v*v for v in derivatives)/len(times))
    informative=span>=1e-6 and sensitivity>=1e-6
    at_lower=abs(log(best)-lo)<=1e-8
    at_upper=abs(log(best)-hi)<=1e-8
    status=('weak_identification' if not informative else
            'lower_bound' if at_lower else 'upper_bound' if at_upper else 'interior')
    return StorageFit(geometry,initial,bottom,best,(lower,upper),selected,len(seen)-len(selected),states,residuals,sse,
                      sqrt(sse)/sqrt(len(times)),at_lower,at_upper,span,sensitivity,informative,status,len(cache))
