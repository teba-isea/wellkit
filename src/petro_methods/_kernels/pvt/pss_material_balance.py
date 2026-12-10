"""Linear closed single-phase tank with supplied PSS productivity and storage."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from fractions import Fraction
from math import exp, expm1, isfinite, log


class MaterialBalanceError(PetroMethodsError):
    """Rejected model domain, with stable code."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _number(value, code):
    if type(value) not in (int, float):
        raise MaterialBalanceError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise MaterialBalanceError(code) from exc
    if not isfinite(value):
        raise MaterialBalanceError(code)
    return value


def _product(a, b):
    exact = Fraction(a)*Fraction(b)
    try:
        result = float(exact)
    except OverflowError as exc:
        raise MaterialBalanceError('model_range') from exc
    if not isfinite(result) or (exact != 0 and result == 0):
        raise MaterialBalanceError('model_range')
    return result


def _decay(amplitude, exponent):
    if exponent < 700:
        return amplitude*exp(-exponent)
    # A decaying factor alone can underflow while the product remains finite.
    return exp(log(amplitude)-exponent)


@dataclass(frozen=True)
class PSSState:
    time_s: float
    average_pressure_pa: float
    rate_m3_per_s: float
    cumulative_m3: float


def pss_material_balance(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                         storage_m3_per_pa, productivity_m3_per_pa_s,
                         pressure_unit, volume_unit, time_unit) -> tuple[PSSState, ...]:
    """Analytic closed-tank model: S dp/dt = -q, q=J*(p-pwf).

    S>0 and J>=0 are supplied constants. Homogeneous single phase, no inflow,
    injection, phase change, property evolution or geometric inference. Volume
    and rate use reservoir-condition m3, never stock-tank volume implicitly.
    Explicit labels must be Pa, m3, s; time is nonnegative elapsed seconds.
    """
    if (pressure_unit,volume_unit,time_unit) != ('Pa','m3','s'):
        raise MaterialBalanceError('unsupported_units')
    initial = _number(initial_pressure_pa,'invalid_pressure')
    bottom = _number(bottomhole_pressure_pa,'invalid_pressure')
    if not 0 <= bottom <= initial:
        raise MaterialBalanceError('invalid_pressure')
    storage = _number(storage_m3_per_pa,'invalid_storage')
    if storage <= 0:
        raise MaterialBalanceError('invalid_storage')
    productivity = _number(productivity_m3_per_pa_s,'invalid_productivity')
    if productivity < 0:
        raise MaterialBalanceError('invalid_productivity')
    head = initial-bottom
    initial_rate = _product(productivity,head)
    capacity = _product(storage,head)
    result = []
    for time in times_s:
        time = _number(time,'invalid_time')
        if time < 0:
            raise MaterialBalanceError('invalid_time')
        if time == 0 or head == 0 or productivity == 0:
            result.append(PSSState(time,initial,initial_rate,0.0))
            continue
        exact_exponent = Fraction(productivity)*Fraction(time)/Fraction(storage)
        try:
            exponent = float(exact_exponent)
        except OverflowError:
            exponent = float('inf')  # Finite inputs can already be at the float asymptotic limit.
        pressure = bottom+_decay(head,exponent)
        rate = _decay(initial_rate,exponent)
        if exact_exponent < Fraction(1,10**16):
            # Below binary64 relative resolution, 1-exp(-x)=x to rounding
            # accuracy. Multiply before conversion so a tiny x cannot erase
            # a representable cumulative volume from a large storage.
            cumulative = float(Fraction(capacity)*exact_exponent)
        else:
            cumulative = capacity*(-expm1(-exponent))
        result.append(PSSState(time,pressure,rate,cumulative))
    return tuple(result)
