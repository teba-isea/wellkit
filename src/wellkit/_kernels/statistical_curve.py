"""Arps capacity on a scalar age axis and the Lee–Mallick parametrization."""

from dataclasses import dataclass
from math import exp, expm1, isfinite, log, log1p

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


def _interval_factors(local, b, length, difference):
    h = finite(local * length)
    z = b * h
    ratio = _log_ratio(z)
    y = finite(difference * (h * ratio))
    decay = -expm1(-y) / y if y else 1
    return h, z, ratio, y, decay


def _log_ratio_derivative(z):
    if z < 1e-4:
        return -0.5 + z * (2 / 3 + z * (-0.75 + z * 0.8))
    return (1 / (1 + z) - _log_ratio(z)) / z


def _log_decay_derivative(y):
    if y < 1e-4:
        return -0.5 + y * (1 / 12 - y*y / 720)
    return (1 / expm1(y) if y < 50 else 0) - 1 / y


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

    def to_theta(self):
        """Convert physical parameters in the open transform domain."""
        if self.decline == 0 or not 0 < self.b < 1:
            raise WellkitError("theta requires positive decline and 0 < b < 1",
                               code="invalid_statistical_input")
        duration = -log(self.decline) - log1p(-self.b)
        return (log(self.q0) + duration, duration, log(self.b) - log1p(-self.b))

    def _log_rate(self, age):
        dt = finite(self.decline * age)
        return log(self.q0) - dt * _log_ratio(self.b * dt)

    def _log_gradient(self, age):
        dt = finite(self.decline * age)
        z = self.b * dt
        db = -dt * (dt * _log_ratio_derivative(z))
        return (1 / self.q0, -age / (1 + z), db)

    def log_rate(self, age):
        """Return the natural log of the rate at one nonnegative age."""
        return finite(self._log_rate(number(age, "age", low=0)))

    def rate(self, age):
        """Return the instantaneous active rate at one nonnegative age."""
        return _exponential(self.log_rate(age))

    def log_rate_gradient(self, age):
        """Return derivatives in q0, nominal decline and b order."""
        return tuple(map(finite, self._log_gradient(number(age, "age", low=0))))

    def rate_gradient(self, age):
        """Return instantaneous rate derivatives in physical coordinates."""
        rate = self.rate(age)
        return tuple(finite(rate * item) for item in self.log_rate_gradient(age))

    def _integral(self, start, stop, power, *, gradient):
        if type(power) is not int or power not in (1, 2):
            raise WellkitError("integral power must be 1 or 2", code="invalid_statistical_input")
        start = number(start, "start", low=0)
        dt = finite(self.decline * start)
        denom = 1 + self.b * dt
        local = self.decline / denom
        log_capacity = power * self._log_rate(start)
        difference = power - self.b
        if stop is None:
            if local == 0 or difference == 0:
                raise WellkitError("curve tail requires positive decline and power > b",
                                   code="divergent_integral")
            value = _exponential(log_capacity - log(difference) - log(local))
            if not gradient:
                return value
            dq, dd, db = self._log_gradient(start)
            return tuple(map(finite, (value * power * dq,
                                      value * (power * dd - 1 / self.decline / denom),
                                      value * (power * db + 1 / difference + dt / denom))))

        length = number(stop, "stop", low=start) - start
        if length == 0:
            return (0., 0., 0.) if gradient else 0.
        h, z, ratio, y, decay = _interval_factors(local, self.b, length, difference)
        age = h * ratio
        value = _exponential(log_capacity + log(length) + log(ratio) + log(decay))
        if not gradient:
            return value

        dq, dd, db = self._log_gradient(start)
        ratio_prime = _log_ratio_derivative(z)
        decay_slope = _log_decay_derivative(y)

        h_d = length / denom / denom
        h_b = -h * (dt / denom)
        z_d = self.b * h_d
        z_b = h + self.b * h_b
        # d(h*L(b*h)) = dh/(1+b*h) + h^2 L'(b*h) db.
        age_d = h_d / (1 + z)
        age_b = h_b / (1 + z) + h * (h * ratio_prime)
        total_d = power * dd + (ratio_prime / ratio) * z_d + decay_slope * difference * age_d
        total_b = power * db + (ratio_prime / ratio) * z_b + decay_slope * (difference * age_b - age)
        return tuple(map(finite, (value * power * dq, value * total_d, value * total_b)))

    def integral(self, start, stop=None, *, power=1):
        """Integrate the rate or squared rate over an interval or tail."""
        return self._integral(start, stop, power, gradient=False)

    def integral_gradient(self, start, stop=None, *, power=1):
        """Return integral derivatives in physical coordinates."""
        return self._integral(start, stop, power, gradient=True)

    def _log_delivery(self, start, length, active_days):
        """Log of the exact mean capacity over an age interval times active days."""
        log_rate = self._log_rate(start)
        local = self.decline / (1 + self.b * (self.decline * start))
        _, _, ratio, _, decay = _interval_factors(local, self.b, length, 1 - self.b)
        return finite(log_rate + log(active_days) + log(ratio) + log(decay))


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
