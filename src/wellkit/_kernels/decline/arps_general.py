"""Declared-parameter Arps projection (0 <= b <= 1); no parameter fitting.

Import this module explicitly; the package's exponential API is unchanged.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import exp, expm1, isfinite, log1p

from ..._errors import WellkitError
from .arps_monthly import ForecastRow, _finite_number, forecast
from .arps_monthly import Model as _ExponentialModel

__all__ = ["Arps", "ForecastRow", "forecast"]


def _log_ratio(x: float) -> float:
    """log(1+x)/x with its continuous value at zero."""
    return 1.0 if x == 0 else log1p(x) / x


def _rate_at_scaled_age(q0: float, b: float, dt: float) -> float:
    return q0 * exp(-dt * _log_ratio(b * dt))


def _state_at(rate, decline, b, days):
    """Rate and nominal decline at nonnegative elapsed days."""
    dt = decline * days
    if b != 0 and not _finite_number(dt):
        raise WellkitError("D times elapsed days exceeds floating-point range",
                           code="numeric_range")
    x = b * dt if b else 0.0
    return rate * exp(-dt * _log_ratio(x)), decline / (1 + x)


def _unit_integral(decline, b, days):
    """Integral for unit initial rate and local interval width."""
    dh = decline * days
    if not isfinite(dh):
        if b == 0:
            return 1 / decline
        raise WellkitError("local D times interval days exceeds floating-point range",
                           code="numeric_range")
    ratio = _log_ratio(b * dh)
    y = (1 - b) * dh * ratio
    decay = 1.0 if y == 0 else -expm1(-y) / y
    return days * ratio * decay


@dataclass(frozen=True)
class Arps:
    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float

    def __post_init__(self):
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            value = getattr(self, name)
            if isinstance(value, Decimal):
                if not value.is_finite() or (name == "b" and not 0 <= value <= 1):
                    raise WellkitError(f"invalid {name}", code="invalid_model")
                number = float(value)
                if (not isfinite(number) or (number == 0 and value != 0)
                        or (name == "b" and number == 1 and value != 1)):
                    raise WellkitError(f"{name} outside floating-point range", code="numeric_range")
                object.__setattr__(self, name, number)
        _ExponentialModel(self.anchor, self.q0_bbl_day, self.decline_per_day)
        if not _finite_number(self.b) or not 0 <= self.b <= 1:
            raise WellkitError("b must be finite and in [0, 1]", code="invalid_model")

    def _elapsed(self, at: date) -> int:
        if type(at) is not date:
            raise WellkitError("expected datetime.date (no time component)", code="invalid_date")
        if at < self.anchor:
            raise WellkitError("date precedes model anchor", code="before_anchor")
        return (at - self.anchor).days

    def _scaled_time(self, days: int) -> float:
        value = self.decline_per_day * days
        if not _finite_number(value):
            raise WellkitError("D times elapsed days exceeds floating-point range",
                               code="numeric_range")
        return value

    def rate(self, at: date) -> float:
        """Instantaneous bbl/d at a date's start, on/after anchor."""
        t = self._elapsed(at)
        if self.b == 0:
            return _ExponentialModel(self.anchor, self.q0_bbl_day,
                                     self.decline_per_day).rate(at)
        return _rate_at_scaled_age(self.q0_bbl_day, self.b, self._scaled_time(t))

    def _local_decline(self, days: int) -> float:
        return self.decline_per_day / (1 + self.b * self._scaled_time(days))

    def volume(self, start: date, stop: date) -> float:
        """Analytical integral in bbl over [start, stop), in calendar days."""
        t = self._elapsed(start)
        self._elapsed(stop)
        if stop <= start:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        if self.b == 0:
            return _ExponentialModel(self.anchor, self.q0_bbl_day,
                                     self.decline_per_day).volume(start, stop)
        days = (stop - start).days
        # Integrate locally at start, avoiding subtraction of two cumulatives.
        d_local = self._local_decline(t)
        result = self.rate(start) * _unit_integral(d_local, self.b, days)
        if not isfinite(result):
            raise WellkitError("volume exceeds floating-point range", code="numeric_range")
        return result
