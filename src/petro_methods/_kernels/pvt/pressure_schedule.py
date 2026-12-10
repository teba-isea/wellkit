"""Analytic constant-S/J closed single-phase pressure-schedule propagation."""
from ..._validation import _iterable, _pairs
from ..._errors import PetroMethodsError
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from math import isfinite

__all__ = ["ScheduleUnits", "PressureInterval", "PressureState", "ScheduleEvaluation",
           "evaluate_pressure_schedule"]


def _number(value):
    if type(value) not in (int, float):
        raise PetroMethodsError("invalid_number")
    try:
        if not isfinite(float(value)):
            raise PetroMethodsError("invalid_number")
    except OverflowError as exc:
        raise PetroMethodsError("invalid_number") from exc
    return Fraction(value)


def _decimal(value):
    if value.denominator == 1:
        return Decimal(value.numerator)
    return Decimal(value.numerator)/Decimal(value.denominator)


def _out(value):
    result = float(value)
    if not isfinite(result) or (value != 0 and result == 0):
        raise PetroMethodsError("result_out_of_range")
    return result


@dataclass(frozen=True)
class ScheduleUnits:
    volume: str
    time: str
    pressure: str

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.volume, self.time)):
            raise PetroMethodsError("unit_required")
        if self.pressure not in ("Pa", "psia"):
            raise PetroMethodsError("absolute_pressure_unit_required")
        if self.pressure == "Pa" and (self.volume, self.time) != ("m3", "s"):
            raise PetroMethodsError("si_units_required")


@dataclass(frozen=True)
class PressureInterval:
    start: int | float
    stop: int | float
    pressure_start: int | float
    pressure_stop: int | float

    def __post_init__(self):
        a, b, p, q = map(_number, (self.start, self.stop, self.pressure_start, self.pressure_stop))
        if a >= b:
            raise PetroMethodsError("invalid_interval")
        if min(p, q) < 0:
            raise PetroMethodsError("negative_absolute_pressure")


@dataclass(frozen=True)
class PressureState:
    time: float
    side: str
    flowing_pressure: float
    reservoir_pressure: float
    rate: float
    cumulative: float
    pressure_drop: float


@dataclass(frozen=True)
class ScheduleEvaluation:
    units: ScheduleUnits
    states: tuple[PressureState, ...]


def _coefficients(z):
    decay = (-z).exp()
    if z < Decimal("0.1"):
        # phi2 = 1-(1-exp(-z))/z, formed without subtracting nearly equal terms.
        term = z/2
        phi2 = term
        n = 1
        while True:
            term = -term*z/(n+2)
            updated = phi2+term
            if updated == phi2:
                break
            phi2 = updated
            n += 1
    else:
        phi2 = 1-(1-decay)/z
    phi1 = 1-phi2
    removed = z*phi1
    return decay, phi1, phi2, removed


def _advance(pressure, differential, interval, elapsed, k):
    start, stop, p0, p1 = interval
    fraction = elapsed/(stop-start)
    flowing = _decimal(p0*(1-fraction)+p1*fraction)
    change = _decimal((p1-p0)*fraction)
    z = k*_decimal(elapsed)
    if z == 0:
        return pressure, differential, Decimal(0), flowing
    decay, phi1, phi2, removed = _coefficients(z)
    final_delta = differential*decay-change*phi1
    drop = differential*removed-change*phi2
    # Nonnegative convex weights avoid cancellation for signed/injection cases.
    final_pressure = pressure*decay+_decimal(p0)*(removed-phi2)+flowing*phi2
    return final_pressure, final_delta, drop, flowing


def evaluate_pressure_schedule(*, initial_pressure, storage, productivity,
                               intervals, kind, queries, flow_mode, units):
    """Solve S*p'=-J*(p-pwf) for contiguous constant/affine absolute-pressure intervals.

    queries are (time, 'left'/'right'). No extension beyond the supplied interval
    sides. flow_mode='signed' permits injection; 'production_only' rejects any
    negative differential anywhere in the complete schedule. No clipping.
    """
    if kind not in ("step", "linear"):
        raise PetroMethodsError("invalid_schedule_kind")
    if flow_mode not in ("signed", "production_only"):
        raise PetroMethodsError("invalid_flow_mode")
    if not isinstance(units, ScheduleUnits):
        raise PetroMethodsError("units_required")
    initial, s, j = map(_number, (initial_pressure, storage, productivity))
    if initial < 0:
        raise PetroMethodsError("negative_absolute_pressure")
    if min(s, j) <= 0:
        raise PetroMethodsError("positive_storage_productivity_required")
    segments = []
    for interval in _iterable(intervals, "intervals"):
        if not isinstance(interval, PressureInterval):
            raise PetroMethodsError("pressure_interval_required")
        row = tuple(map(_number, (interval.start, interval.stop,
                                 interval.pressure_start, interval.pressure_stop)))
        if segments and segments[-1][1] != row[0]:
            raise PetroMethodsError("noncontiguous_intervals")
        if kind == "step" and row[2] != row[3]:
            raise PetroMethodsError("nonconstant_step")
        segments.append(row)
    if not segments:
        raise PetroMethodsError("empty_schedule")
    requests = []
    for time, side in _pairs(queries, "queries"):
        time = _number(time)
        if side not in ("left", "right"):
            raise PetroMethodsError("invalid_side")
        if not (segments[0][0] <= time <= segments[-1][1]):
            raise PetroMethodsError("query_outside_schedule")
        if (time == segments[0][0] and side == "left") or (time == segments[-1][1] and side == "right"):
            raise PetroMethodsError("undefined_endpoint_side")
        requests.append((time, side))
    with localcontext() as context:
        context.prec = 80
        k = _decimal(j)/_decimal(s)
        pressure = _decimal(initial)
        delta = _decimal(initial-segments[0][2])
        cumulative_drop = Decimal(0)
        cached = []
        for index, segment in enumerate(segments):
            if k*_decimal(segment[1]-segment[0]) > 10000:
                raise PetroMethodsError("scaled_duration_out_of_range")
            if index:
                delta += _decimal(segments[index-1][3]-segment[2])
            start_state = pressure, delta, cumulative_drop
            pressure, final_delta, drop, _ = _advance(pressure, delta, segment,
                                                      segment[1]-segment[0], k)
            if flow_mode == "production_only" and min(delta, final_delta) < 0:
                raise PetroMethodsError("negative_differential")
            cumulative_drop += drop
            cached.append((start_state, (pressure, final_delta, cumulative_drop)))
            delta = final_delta
        starts, stops = [x[0] for x in segments], [x[1] for x in segments]
        states = []
        for time, side in requests:
            index = bisect_left(stops, time) if side == "left" else bisect_right(starts, time)-1
            segment = segments[index]
            if time == segment[0]:
                pressure, delta, drop = cached[index][0]
                flowing = _decimal(segment[2])
            elif time == segment[1]:
                pressure, delta, drop = cached[index][1]
                flowing = _decimal(segment[3])
            else:
                p0, d0, v0 = cached[index][0]
                pressure, delta, local_drop, flowing = _advance(p0, d0, segment, time-segment[0], k)
                drop = v0+local_drop
            states.append(PressureState(float(time), side, _out(flowing), _out(pressure),
                          _out(_decimal(j)*delta), _out(_decimal(s)*drop), _out(drop)))
    return ScheduleEvaluation(units, tuple(states))
