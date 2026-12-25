"""Arps capacity on a scalar age axis and the Lee–Mallick parametrization."""

from dataclasses import dataclass
from math import exp, isfinite, log, log1p

from .._errors import WellkitError
from .._validation import _iterable, shown
from .decline.arps_general import _log_ratio
from .decline.arps_monthly import _finite_number
from .._validation import _each


def number(value, field, *, low=None, high=None, code="invalid_statistical_input"):
    if (not _finite_number(value) or (low is not None and value < low)
            or (high is not None and value > high)):
        limits = "".join((f" >= {low}" if low is not None else "",
                          f" <= {high}" if high is not None else ""))
        raise WellkitError(f"{field} must be a finite number{limits}, got {shown(value)}",
                           code=code, field=field)
    return float(value)


def vector(values, length, field):
    values = tuple(_iterable(values, field, code="invalid_statistical_input"))
    if len(values) != length:
        raise WellkitError(f"{field} requires {length} entries, got {len(values)}",
                           code="invalid_statistical_input", field=field)
    return _each(values, field, lambda value: number(value, field))


def finite(value):
    if not isfinite(value):
        raise WellkitError("statistical calculation outside floating-point range", code="numeric_range")
    return value


def _exponential(value):
    try:
        return exp(value)
    except OverflowError as exc:
        raise WellkitError("exponential outside floating-point range", code="numeric_range") from exc


def _log_ratio_derivative(z):
    if z < 1e-4:
        return -0.5 + z * (2 / 3 + z * (-0.75 + z * 0.8))
    return (1 / (1 + z) - _log_ratio(z)) / z


@dataclass(frozen=True)
class Curve:
    """Physical Arps parameters with decline per unit of elapsed age."""

    q0: float
    decline: float
    b: float

    def __post_init__(self):
        for name, high in (("q0", None), ("decline", None), ("b", 1)):
            object.__setattr__(self, name, number(getattr(self, name), name, low=0, high=high))
        if self.q0 == 0:
            raise WellkitError("q0 must be positive", code="invalid_statistical_input")

    @classmethod
    def from_theta(cls, theta):
        """Convert three interior coordinates to physical Arps parameters."""
        level, duration, shape = vector(theta, 3, "theta")
        if shape >= 0:
            odds_inverse = _exponential(-shape)
            b = 1 / (1 + odds_inverse)
            log_inverse_complement = shape + log1p(odds_inverse)
        else:
            odds = _exponential(shape)
            b = odds / (1 + odds)
            log_inverse_complement = log1p(odds)
        decline = _exponential(log_inverse_complement - duration)
        q0 = _exponential(level - duration)
        if not (0 < b < 1 and decline > 0 and q0 > 0):
            raise WellkitError("transformed curve outside floating-point range", code="numeric_range")
        return cls(q0, decline, b)

    def _log_rate(self, age):
        dt = finite(self.decline * age)
        return log(self.q0) - dt * _log_ratio(self.b * dt)

    def _log_gradient(self, age):
        dt = finite(self.decline * age)
        z = self.b * dt
        db = -dt * (dt * _log_ratio_derivative(z))
        return (1 / self.q0, -age / (1 + z), db)

def theta_curve(theta, ages):
    """Return log rates and their three theta derivatives at retained ages."""
    curve = Curve.from_theta(theta)
    q0, decline, b = curve.q0, curve.decline, curve.b
    result = []
    for value in ages:
        age = float(value)
        log_rate = curve._log_rate(age)
        _, dd, db = curve._log_gradient(age)
        result.append((log_rate, 1., -1 - decline * dd,
                       b * (decline * dd + (1 - b) * db)))
    return result
