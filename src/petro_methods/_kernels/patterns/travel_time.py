"""Analytic transit for one isolated, homogeneous radial injector.

Reservoir-volume rates only; no multiwell integration or front interpolation.
See specs/pattern-travel-time.md for derivation and domain.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from math import frexp, isfinite, ldexp, pi, tau


class TravelTimeError(PetroMethodsError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise TravelTimeError(code, message)


def _positive(value, code):
    try:
        if type(value) not in (int, float) or not isfinite(value) or value <= 0:
            _fail(code, "expected a positive finite Python number, excluding bool")
        return float(value)
    except OverflowError:
        _fail(code, "number exceeds float range")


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
            _fail("invalid_rate_basis", "rate must be a volume rate at reservoir conditions")
        if self.length_unit not in ("m", "ft") or self.time_unit not in ("s", "h", "day"):
            _fail("invalid_unit", "use m/ft and s/h/day")
        if self.rate_unit != f"{self.length_unit}3/{self.time_unit}":
            _fail("incompatible_units", "rate volume must be length_unit cubed per time_unit")
        for name in ("reservoir_rate", "thickness", "porosity"):
            object.__setattr__(self, name, _positive(getattr(self, name), "invalid_parameter"))
        if self.porosity > 1:
            _fail("invalid_parameter", "porosity must be a fraction in (0,1]")


@dataclass(frozen=True)
class RadialVelocity:
    radius: float
    pore_speed: float
    length_unit: str
    time_unit: str

    @property
    def velocity_unit(self):
        return f"{self.length_unit}/{self.time_unit}"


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
        _fail("invalid_model", "expected RadialInjector")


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
        _fail("unrepresentable_result", "result exceeds float range")
    if not isfinite(result) or result <= 0:
        _fail("unrepresentable_result", "positive result underflows or exceeds float range")
    return result


def _speed(model, radius):
    return _ratio((model.reservoir_rate,), (tau, radius, model.thickness, model.porosity))


def pore_velocity(model, radius) -> RadialVelocity:
    """Positive outward pore speed q/(2*pi*r*h*phi), not Darcy flux."""
    _model(model)
    radius = _positive(radius, "invalid_radius")
    return RadialVelocity(radius, _speed(model, radius), model.length_unit, model.time_unit)


def radial_travel_time(model, *, start_radius, end_radius) -> RadialTravel:
    """Exact radial-model transit between positive outward-ordered radii.

    Equal radii give zero distance and elapsed time. Radius zero, inward motion,
    and signed or surface rates are outside this isolated-injector contract.
    """
    _model(model)
    start = _positive(start_radius, "invalid_radius")
    end = _positive(end_radius, "invalid_radius")
    if end < start:
        _fail("inward_interval", "end_radius must be at least start_radius")
    distance = end - start
    # (end**2 - start**2) = (end-start)*end*(1+start/end),
    # avoiding subtraction of squares and an overflowing end+start.
    elapsed = (_ratio((pi, model.thickness, model.porosity, distance, end, 1 + start/end),
                      (model.reservoir_rate,)) if distance else 0.0)
    return RadialTravel(start, end, distance, elapsed, _speed(model, start),
                        _speed(model, end), model.length_unit, model.time_unit)
