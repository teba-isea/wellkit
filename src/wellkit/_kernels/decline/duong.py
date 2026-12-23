"""Duong (2011) with a zero additive rate and a daily age coordinate."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import exp, expm1, inf, isfinite, log, log1p

from ..._errors import WellkitError
from ..._warnings import _experimental_method
from ._age_math import _age, _finite_exp, _got, _log_saturation, _number, _width
from .arps_monthly import ForecastRow, forecast

__all__ = ["Duong", "ForecastRow", "forecast"]


def _log_ratio(start: float, stop: float) -> float:
    relative_width = (stop - start) / start
    return log1p(relative_width) if isfinite(relative_width) else log(stop) - log(start)


def _log_span_factor(k: float, ratio: float) -> float:
    # log((1 - exp(-k * ratio)) / k), retaining the limit as k * ratio -> 0.
    log_k = log(k)
    log_ratio = log(ratio)
    argument = log_k + log_ratio
    return log_ratio if argument < -36 else _log_saturation(argument) - log_k


@dataclass(frozen=True)
class Duong:
    origin: date
    anchor: date
    q_anchor_bbl_day: float
    a: float
    m: float

    def __post_init__(self):
        for name in ("origin", "anchor"):
            value = getattr(self, name)
            if type(value) is not date:
                raise WellkitError(f"{name} must be datetime.date without time, got {_got(value)}",
                                   code="invalid_date", field=name)
        if self.anchor <= self.origin:
            raise WellkitError(f"anchor must have positive age after origin {self.origin}, "
                               f"got {self.anchor}", code="invalid_model", field="anchor")
        for name in ("q_anchor_bbl_day", "a", "m"):
            object.__setattr__(self, name, _number(getattr(self, name), name))
        if self.m <= 1:
            raise WellkitError(f"Duong shale domain requires m > 1, got m={self.m!r}",
                               code="invalid_model", field="m")

    @classmethod
    def from_day_one(cls, *, origin: date, q1_bbl_day: float, a: float, m: float) -> "Duong":
        """Set the reference rate at one day after the declared origin."""
        if type(origin) is not date:
            raise WellkitError(f"origin must be datetime.date without time, got {_got(origin)}",
                               code="invalid_date", field="origin")
        if origin == date.max:
            raise WellkitError(f"origin {origin} has no representable day-one date", code="calendar_domain",
                               field="origin")
        q1_bbl_day = _number(q1_bbl_day, "q1_bbl_day")
        return cls(origin, origin + timedelta(days=1), q1_bbl_day, a, m)

    @property
    def _anchor_age(self) -> int:
        return (self.anchor - self.origin).days

    def _age(self, at: date) -> int:
        if type(at) is not date or at < self.anchor:
            raise WellkitError("expected date on/after anchor", code="before_anchor")
        return (at - self.origin).days

    def _span(self, start: float, ratio: float) -> tuple[float, float]:
        k = self.m - 1
        factor = _log_span_factor(k, ratio)
        log_growth = log(self.a) - k * log(start) + factor
        return factor, log_growth

    def _change(self, age: float) -> tuple[float, float]:
        anchor_age = self._anchor_age
        if age == anchor_age:
            return 0.0, 0.0
        low, high = sorted((age, anchor_age))
        ratio = _log_ratio(low, high)
        _, log_growth = self._span(low, ratio)
        try:
            growth = exp(log_growth)
        except OverflowError:
            growth = inf
        return (ratio, growth) if age > anchor_age else (-ratio, -growth)

    def _log_rate(self, age: float) -> float:
        ratio, change = self._change(age)
        return log(self.q_anchor_bbl_day) - self.m * ratio + change

    def _log_cumulative(self, age: float) -> float:
        _, change = self._change(age)
        return log(self.q_anchor_bbl_day) + self.m * log(self._anchor_age) - log(self.a) + change

    def _rate(self, age: float) -> float:
        if age == self._anchor_age:
            return self.q_anchor_bbl_day
        return _finite_exp(self._log_rate(age))

    def _volume(self, start: float, stop: float) -> float:
        if start == 0:
            return _finite_exp(self._log_cumulative(stop))
        ratio = _log_ratio(start, stop)
        factor, log_growth = self._span(start, ratio)
        if log_growth > 0:
            # Scale by the right primitive when the exponential multiplier grows.
            return _finite_exp(self._log_cumulative(stop) + _log_saturation(log_growth))
        # Scale by the left rate when the local growth is small.
        growth = exp(log_growth)
        log_mean = log(expm1(growth) / growth) if growth else 0.0
        return _finite_exp(self._log_rate(start) + log(start) + factor + log_mean)

    def rate(self, at: date) -> float:
        return self._rate(self._age(at))

    def volume(self, start: date, stop: date) -> float:
        left, right = self._age(start), self._age(stop)
        _width(left, right)
        return self._volume(left, right)

    @_experimental_method
    def rate_at_age(self, age_days: float) -> float:
        """Return instantaneous rate in bbl/day at a positive age since origin."""
        return self._rate_at_age(age_days)

    def _rate_at_age(self, age_days: float) -> float:
        return self._rate(_age(age_days, positive=True))

    @_experimental_method
    def cumulative_at_age(self, age_days: float) -> float:
        """Return the analytical volume in bbl integrated from the origin."""
        age = _age(age_days)
        return self._volume(0.0, age) if age else 0.0

    @_experimental_method
    def volume_between_ages(self, start_days: float, stop_days: float) -> float:
        """Return direct volume in bbl between two ages in days since origin."""
        left, right = _age(start_days), _age(stop_days)
        _width(left, right)
        return self._volume(left, right)
