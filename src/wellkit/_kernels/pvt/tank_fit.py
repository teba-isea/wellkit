"""Least-squares fit of the closed tank at constant pressure to one observed signal.

With H = pi-pwf and x = J*t/S the tank gives q = J*H*exp(-x), p = pwf+H*exp(-x) and
N = S*H*(1-exp(-x)). The caller has already checked the request: a supported well, finite
SI values, 0 <= pwf <= pi (equal only for rates with J fixed), bounds with 0 < low < high,
and enough selected observations of one kind, sorted by time. What is refused here is
arithmetic: numbers that leave the floating-point range.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import exp, expm1, fsum, log, sqrt

from ..._errors import WellkitError
from ..bounded_search import bounded_minimum
from .pss_material_balance import PSSState
from .tank_wells import with_productivity


@dataclass(frozen=True)
class RateObservation:
    time_s: float
    rate_m3_per_s: float | None
    selected: bool = True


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
class TankFit:
    geometry: object
    productivity_m3_per_pa_s: float
    storage_m3_per_pa: float
    modeled_states: tuple[PSSState, ...]
    residuals: tuple[float, ...]
    sse: float
    rmse: float
    active_bounds: tuple[str, ...]
    relative_sensitivity_min: float
    relative_sensitivity_max: float
    informative: bool
    status: str
    evaluations: int


@dataclass(frozen=True)
class _Tank:
    """The request, with J fixed when both of its bounds are the well's own J."""

    geometry: object
    initial: float
    bottom: float
    times: tuple[float, ...]
    values: tuple[float, ...]
    productivity: tuple[float, float]
    storage: tuple[float, float]
    joint: bool

    @property
    def head(self):
        return self.initial-self.bottom

    def well(self, j):
        return with_productivity(self.geometry, j) if self.joint else self.geometry

    def states(self, well, storage, times):
        return well.forecast(times, initial_pressure_pa=self.initial, bottomhole_pressure_pa=self.bottom,
                             storage_m3_per_pa=storage, pressure_unit="Pa", volume_unit="m3", time_unit="s")


def fit_tank(observations, *, geometry, initial_pressure_pa, bottomhole_pressure_pa,
             storage_bounds, productivity_bounds=None) -> TankFit:
    """Fit S, and J when it has bounds, to rates, average pressures or cumulative volumes.

    The least sum of squares of the original-unit residuals, by one bounded search.
    """
    joint = productivity_bounds is not None
    kind = type(observations[0])
    field, signal = _SIGNALS[kind, joint]
    fixed = geometry.productivity_m3_per_pa_s
    tank = _Tank(geometry, initial_pressure_pa, bottomhole_pressure_pa,
                 tuple(row.time_s for row in observations),
                 tuple(getattr(row, field) for row in observations),
                 productivity_bounds if joint else (fixed, fixed), storage_bounds, joint)
    model = signal(tank)
    solved = {}

    def objective(x):
        if x not in solved:
            solved[x] = model.solve(x)
        return solved[x]

    _, j, storage = bounded_minimum(objective, model.nodes, log=True).solved
    well = tank.well(j)
    # The well record is the authority on J, rounding of its inputs included.
    j = well.productivity_m3_per_pa_s
    (jl, ju), (sl, su) = tank.productivity, tank.storage
    if not jl*(1-1e-14) <= j <= ju*(1+1e-14):
        raise _outside("numerical_domain")
    states = tank.states(well, storage, tank.times)
    modeled = tuple(getattr(state, field) for state in states)
    exact = sum((Fraction(a)-Fraction(b))**2 for a, b in zip(modeled, tank.values))
    try:
        sse = float(exact)
    except OverflowError:
        raise _outside("metric_range") from None
    if exact and sse == 0:
        raise _outside("metric_range")
    low, high, informative = model.sensitivity(j, storage, states)
    limits = (("J_lower", j, jl), ("J_upper", j, ju)) if joint else ()
    active = tuple(name for name, value, bound in
                   (*limits, ("S_lower", storage, sl), ("S_upper", storage, su))
                   if abs(log(value)-log(bound)) <= 1e-8)
    status = "weak_identification" if not informative else "active_bounds" if active else "interior"
    return TankFit(well, j, storage, states, tuple(a-b for a, b in zip(modeled, tank.values)), sse,
                   sqrt(sse)/sqrt(len(states)), active, low, high, informative, status, len(solved))


def _outside(code):
    return WellkitError(code, code=code)


def _positive(value):
    try:
        result = float(value)
    except OverflowError:
        raise _outside("numerical_domain") from None
    if result <= 0:
        raise _outside("numerical_domain")
    return result


def _log_nodes(lower, upper, intervals, corners=()):
    lo, hi = log(lower), log(upper)
    inner = (*(exp(lo+(hi-lo)*i/intervals) for i in range(1, intervals)), *corners)
    return {lower, upper, *(min(upper, max(lower, x)) for x in inner)}


def _rms(values):
    return sqrt(fsum(v*v for v in values)/len(values))


class _StorageFromRate:
    """Rates with J fixed, searched in S. The only signal that admits pwf = pi."""

    def __init__(self, tank):
        lower, upper = tank.storage
        self.tank = tank
        self.nodes = _log_nodes(lower, upper, 128)
        initial_rate = tank.states(tank.geometry, lower, [0])[0].rate_m3_per_s
        tank.states(tank.geometry, upper, [0])
        self.scale = max(initial_rate, *tank.values) or 1.0

    def _rates(self, storage):
        return [state.rate_m3_per_s
                for state in self.tank.states(self.tank.geometry, storage, self.tank.times)]

    def solve(self, storage):
        cost = fsum((q/self.scale-y/self.scale)**2
                    for q, y in zip(self._rates(storage), self.tank.values))
        return cost, self.tank.geometry.productivity_m3_per_pa_s, storage

    def sensitivity(self, j, storage, states):
        slopes = []
        for state in states:
            x = Fraction(j)*Fraction(state.time_s)/Fraction(storage)
            # x*exp(-x) is zero at this scale even with the largest finite amplitude.
            slopes.append(0.0 if x > 10000 else state.rate_m3_per_s/self.scale*float(x))
        sigma = _rms(slopes)
        lower, upper = (self._rates(bound) for bound in self.tank.storage)
        response = _rms([(b-a)/self.scale for a, b in zip(lower, upper)])
        return sigma, sigma, response >= 1e-6 and sigma >= 1e-6


class _ByDecay:
    """A signal searched in decay = J/S, over every ratio that the bounds allow.

    At a fixed decay the tank is linear in its amplitude, so ``solve`` finds the other
    parameter in closed form inside the bounds that the decay leaves it.
    """

    def __init__(self, tank):
        self.tank = tank
        (jl, ju), (sl, su) = tank.productivity, tank.storage
        lower, upper = _positive(Fraction(jl)/Fraction(su)), _positive(Fraction(ju)/Fraction(sl))
        if not lower < upper:
            raise _outside("numerical_domain")
        _positive(Fraction(jl)*Fraction(tank.times[0])/Fraction(su))
        for j in {jl, ju}:
            well = tank.well(j)
            for storage in (sl, su):
                tank.states(well, storage, [0])
        # The constraint that holds the amplitude changes at the corners of the bounds.
        self.nodes = _log_nodes(lower, upper, 512, [_positive(Fraction(j)/Fraction(storage))
                                                    for j in (jl, ju) for storage in (sl, su)])

    def _normalize(self, amplitude, target):
        """Divide by one constant, which moves neither the minimum nor the weights."""
        self.scale = max(amplitude, *(abs(v) for v in target))
        self.amplitude = amplitude/self.scale
        if self.amplitude < 1e-50:
            raise _outside("numerical_domain")
        self.target = tuple(v/self.scale for v in target)

    def _cost(self, modeled):
        return fsum((a-b)**2 for a, b in zip(modeled, self.target))

    def _coefficient(self, basis, low, high):
        """The least-squares multiple of ``basis``, held between two fractions."""
        if low > high*(1+1e-14):
            raise _outside("numerical_domain")
        norm = fsum(v*v for v in basis)
        # A decay that underflows the whole basis leaves its multiple unobserved.
        free = fsum(a*b for a, b in zip(self.target, basis))/norm if norm else 0.0
        return min(high, max(low, free))

    def _singular_values(self, a, b, determinant):
        """RMS singular values of two columns, given their Gram determinant."""
        aa, bb, ab = fsum(v*v for v in a), fsum(v*v for v in b), fsum(x*y for x, y in zip(a, b))
        largest = (aa+bb+sqrt((aa-bb)**2+4*ab*ab))/2
        smallest = min(largest, determinant(aa, bb, ab)/largest) if largest else 0.0
        return sqrt(smallest/len(a)), sqrt(largest/len(a))

    def _tells_two_apart(self, low, high, decay):
        return (low >= 1e-6 and low/high >= 1e-4
                and decay*(self.tank.times[-1]-self.tank.times[0]) >= 1e-3)


class _BothFromRate(_ByDecay):
    def __init__(self, tank):
        super().__init__(tank)
        jl, ju = tank.productivity
        self._normalize(_positive(Fraction(ju)*Fraction(tank.head)), tank.values)
        if jl/ju < 1e-50:
            raise _outside("numerical_domain")

    def solve(self, decay):
        (jl, ju), (sl, su) = self.tank.productivity, self.tank.storage
        times = self.tank.times
        j = ju*self._coefficient(
            tuple(self.amplitude*v for v in (exp(-decay*t) for t in times)),
            float(max(Fraction(jl), Fraction(decay)*Fraction(sl))/Fraction(ju)),
            float(min(Fraction(ju), Fraction(decay)*Fraction(su))/Fraction(ju)))
        j = min(ju, max(jl, j))
        storage = min(su, max(sl, j/decay))
        actual = j/storage
        return self._cost((j/ju)*self.amplitude*exp(-actual*t) for t in times), j, storage

    def sensitivity(self, j, storage, states):
        decay = j/storage
        rates = [state.rate_m3_per_s/self.scale for state in states]
        exponents = [decay*t for t in self.tank.times]

        def determinant(*_):
            # The weighted variance of x: no cancellation when the columns are nearly parallel.
            weights = [q**2 for q in rates]
            total = fsum(weights)
            mean = fsum(w*x for w, x in zip(weights, exponents))/total if total else 0
            return total*fsum(w*(x-mean)**2 for w, x in zip(weights, exponents))

        low, high = self._singular_values([q*(1-x) for q, x in zip(rates, exponents)],
                                          [q*x for q, x in zip(rates, exponents)], determinant)
        return low, high, self._tells_two_apart(low, high, decay)


class _StorageFromPressure(_ByDecay):
    """Pressure depends on J/S alone, so only S can be free."""

    def __init__(self, tank):
        super().__init__(tank)
        if tank.head/tank.initial < 1e-12:
            raise _outside("numerical_domain")
        self._normalize(tank.head, tuple(v-tank.bottom for v in tank.values))

    def solve(self, decay):
        (j, _), (sl, su) = self.tank.productivity, self.tank.storage
        storage = min(su, max(sl, j/decay))
        actual = j/storage
        return self._cost(self.amplitude*exp(-actual*t) for t in self.tank.times), j, storage

    def sensitivity(self, j, storage, states):
        exponents = [(j/storage)*t for t in self.tank.times]
        sigma = _rms([self.tank.head/self.scale*x*exp(-x) for x in exponents])
        return sigma, sigma, sigma >= 1e-6


class _FromCumulative(_ByDecay):
    """Cumulative volume from the start of the tank, with J fixed or free."""

    def __init__(self, tank):
        super().__init__(tank)
        sl, su = tank.storage
        self._normalize(_positive(Fraction(su)*Fraction(tank.head)), tank.values)
        if sl/su < 1e-50:
            raise _outside("numerical_domain")

    def solve(self, decay):
        (jl, ju), (sl, su) = self.tank.productivity, self.tank.storage
        times = self.tank.times
        basis = tuple(self.amplitude*(-expm1(-decay*t)) for t in times)
        if max(basis)**2 == 0:
            raise _outside("numerical_domain")
        storage = su*self._coefficient(
            basis, float(max(Fraction(sl), Fraction(jl)/Fraction(decay))/Fraction(su)),
            float(min(Fraction(su), Fraction(ju)/Fraction(decay))/Fraction(su)))
        storage = min(su, max(sl, storage))
        j = min(ju, max(jl, _positive(Fraction(decay)*Fraction(storage))))
        storage = min(su, max(sl, j/decay))
        actual = j/storage
        return self._cost((storage/su)*self.amplitude*(-expm1(-actual*t)) for t in times), j, storage

    def sensitivity(self, j, storage, states):
        decay = j/storage
        capacity = _positive(Fraction(storage)*Fraction(self.tank.head))/self.scale
        exponents = [decay*t for t in self.tank.times]
        by_storage = [capacity*_storage_shape(x) for x in exponents]
        if not self.tank.joint:
            sigma = _rms(by_storage)
            return sigma, sigma, sigma >= 1e-6
        by_productivity = [capacity*x*exp(-x) for x in exponents]

        def determinant(aa, bb, ab):
            # The larger column times what the other keeps after projection on it.
            if aa >= bb and aa:
                return aa*fsum((y-ab/aa*x)**2 for x, y in zip(by_productivity, by_storage))
            return bb*fsum((x-ab/bb*y)**2 for x, y in zip(by_productivity, by_storage)) if bb else 0.0

        low, high = self._singular_values(by_productivity, by_storage, determinant)
        return low, high, self._tells_two_apart(low, high, decay)


def _storage_shape(x):
    """1-(1+x)*exp(-x), by its series at early time, where the closed form cancels."""
    if x >= .01:
        return -expm1(-x)-x*exp(-x)
    term = x*x/2
    terms = [term]
    for n in range(2, 21):
        term *= -x*n/((n+1)*(n-1))
        terms.append(term)
    return fsum(terms)


# Pressure cannot tell J from S, so it has no signal with both free.
_SIGNALS = {
    (RateObservation, False): ("rate_m3_per_s", _StorageFromRate),
    (RateObservation, True): ("rate_m3_per_s", _BothFromRate),
    (PressureObservation, False): ("average_pressure_pa", _StorageFromPressure),
    (CumulativeObservation, False): ("cumulative_m3", _FromCumulative),
    (CumulativeObservation, True): ("cumulative_m3", _FromCumulative),
}
