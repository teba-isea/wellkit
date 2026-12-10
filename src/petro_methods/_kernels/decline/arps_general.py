"""Declared-parameter Arps projection (0 <= b <= 1); no parameter fitting.

Import this module explicitly; the package's exponential API is unchanged.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from datetime import date
from math import exp, expm1, isfinite, log1p

from .arps_monthly import Model as _ExponentialModel
from .arps_monthly import ForecastRow, forecast

__all__ = ["Model", "ForecastRow", "forecast"]


def _log_ratio(x: float) -> float:
    """log(1+x)/x with its continuous value at zero."""
    return 1.0 if x == 0 else log1p(x) / x


@dataclass(frozen=True)
class Model:
    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float

    def __post_init__(self):
        # Exactly the previous date/q0/D contract, without changing that module.
        _ExponentialModel(self.anchor, self.q0_bbl_day, self.decline_per_day)
        if not isfinite(self.b) or not 0 <= self.b <= 1:
            raise PetroMethodsError("b must be finite and in [0, 1]")

    def _elapsed(self, at: date) -> int:
        if type(at) is not date:
            raise PetroMethodsError("expected datetime.date (no time component)")
        if at < self.anchor:
            raise PetroMethodsError("date precedes model anchor")
        return (at - self.anchor).days

    def _scaled_time(self, days: int) -> float:
        value = self.decline_per_day * days
        if not isfinite(value):
            raise PetroMethodsError("D times elapsed days exceeds floating-point range")
        return value

    def rate(self, at: date) -> float:
        """Instantaneous bbl/d at a date's start, on/after anchor."""
        t = self._elapsed(at)
        if self.b == 0:
            return _ExponentialModel(self.anchor, self.q0_bbl_day,
                                     self.decline_per_day).rate(at)
        dt = self._scaled_time(t)
        return self.q0_bbl_day * exp(-dt * _log_ratio(self.b * dt))

    def volume(self, start: date, stop: date) -> float:
        """Analytical integral in bbl over [start, stop), in calendar days."""
        t = self._elapsed(start)
        self._elapsed(stop)
        if stop <= start:
            raise PetroMethodsError("volume interval must have positive duration")
        if self.b == 0:
            return _ExponentialModel(self.anchor, self.q0_bbl_day,
                                     self.decline_per_day).volume(start, stop)
        days = (stop - start).days
        # Integrate locally at start, avoiding subtraction of two cumulatives.
        d_local = self.decline_per_day / (1 + self.b * self._scaled_time(t))
        dh = d_local * days
        if not isfinite(dh):
            raise PetroMethodsError("local D times interval days exceeds floating-point range")
        ratio = _log_ratio(self.b * dh)
        y = (1 - self.b) * dh * ratio
        decay = 1.0 if y == 0 else -expm1(-y) / y
        result = self.rate(start) * (days * ratio * decay)
        if not isfinite(result):
            raise PetroMethodsError("volume exceeds floating-point range")
        return result
