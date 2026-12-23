"""Analytic transit for one isolated, homogeneous radial injector.

Reservoir-volume rates only; no multiwell integration or front interpolation.
See specs/pattern-travel-time.md for derivation and domain.
"""
from ..._errors import WellkitError
from ..._validation import shown
from dataclasses import dataclass
from math import frexp, isfinite, ldexp, pi, tau


class TravelTimeError(WellkitError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise TravelTimeError(code, message, field)


def _positive(value, code, name, unit):
    try:
        if type(value) not in (int, float) or not isfinite(value) or value <= 0:
            _fail(code, f"{name} = {shown(value)}. Expected a finite number above 0 {unit}", name)
        return float(value)
    except OverflowError:
        _fail(code, f"{name} = {shown(value)}. Expected a number within float range", name)


@dataclass(frozen=True, kw_only=True)
class RadialInjector:
    reservoir_rate: float
    thickness: float
    porosity: float
    length_unit: str
    time_unit: str
    rate_unit: str
    rate_basis: str

    def __post_init__(self):
        if self.rate_basis != "reservoir":
            _fail("invalid_rate_basis", f"rate_basis = {shown(self.rate_basis)}. Expected 'reservoir'",
                  "rate_basis")
        if self.length_unit not in ("m", "ft"):
            _fail("invalid_unit", f"length_unit = {shown(self.length_unit)}. Expected m or ft",
                  "length_unit")
        if self.time_unit not in ("s", "h", "day"):
            _fail("invalid_unit", f"time_unit = {shown(self.time_unit)}. Expected s, h or day",
                  "time_unit")
        if self.rate_unit != f"{self.length_unit}3/{self.time_unit}":
            _fail("incompatible_units", f"rate_unit = {shown(self.rate_unit)}. Expected {self.length_unit}3/"
                  f"{self.time_unit}", "rate_unit")
        for name, unit in (("reservoir_rate", self.rate_unit), ("thickness", self.length_unit),
                           ("porosity", "(fraction)")):
            object.__setattr__(self, name, _positive(getattr(self, name), "invalid_parameter", name, unit))
        if self.porosity > 1:
            _fail("invalid_parameter",
                  f"porosity = {self.porosity}. Expected a fraction above 0 and at most 1", "porosity")


@dataclass(frozen=True)
class RadialTravel:
    start_radius: float
    end_radius: float
    distance: float
    elapsed_time: float
    start_pore_speed: float
    end_pore_speed: float
    length_unit: str
    time_unit: str

    @property
    def velocity_unit(self):
        return f"{self.length_unit}/{self.time_unit}"


def _model(value):
    if type(value) is not RadialInjector:
        _fail("invalid_model", f"model = {shown(value)}. Expected a RadialInjector", "model")


def _ratio(numerators, denominators):
    # All factors are positive. Keep powers of two separate so radius squared
    # or q/(h*phi) need not be individually representable as intermediate floats.
    mantissa, exponent = 1.0, 0
    for values, divide in ((numerators, False), (denominators, True)):
        for value in values:
            part, power = frexp(value)
            if divide:
                mantissa /= part
                exponent -= power
            else:
                mantissa *= part
                exponent += power
    try:
        result = ldexp(mantissa, exponent)
    except OverflowError:
        _fail("unrepresentable_result", "travel time or pore speed exceeds float range", "model")
    if not isfinite(result) or result <= 0:
        _fail("unrepresentable_result",
              "positive travel time or pore speed underflows or exceeds float range",
              "model")
    return result


def _speed(model, radius):
    return _ratio((model.reservoir_rate,), (tau, radius, model.thickness, model.porosity))


def radial_travel_time(model: RadialInjector, *, start_radius: float,
                       end_radius: float) -> RadialTravel:
    """Exact radial-model transit between positive outward-ordered radii.

    Equal radii give zero distance and elapsed time. Radius zero, inward motion,
    and signed or surface rates are outside this isolated-injector contract.
    """
    _model(model)
    start = _positive(start_radius, "invalid_radius", "start_radius", model.length_unit)
    end = _positive(end_radius, "invalid_radius", "end_radius", model.length_unit)
    if end < start:
        _fail("inward_interval",
              f"end_radius = {end} {model.length_unit}. Expected at least start_radius {start} "
              f"{model.length_unit}", "end_radius")
    distance = end - start
    # (end**2 - start**2) = (end-start)*end*(1+start/end),
    # avoiding subtraction of squares and an overflowing end+start.
    elapsed = (_ratio((pi, model.thickness, model.porosity, distance, end, 1 + start/end),
                      (model.reservoir_rate,)) if distance else 0.0)
    return RadialTravel(start, end, distance, elapsed, _speed(model, start),
                        _speed(model, end), model.length_unit, model.time_unit)
