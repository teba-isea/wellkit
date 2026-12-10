"""Declared-parameter Duong (2011), zero additive rate; elapsed calendar days."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from datetime import date
from math import exp, expm1, isfinite, log1p

from .arps_monthly import ForecastRow, forecast

__all__ = ["Model", "ForecastRow", "forecast"]


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PetroMethodsError(f"{name} must be a finite positive number")
    try:
        value = float(value)
    except OverflowError:
        raise PetroMethodsError(f"{name} must be finite") from None
    if not isfinite(value) or value <= 0:
        raise PetroMethodsError(f"{name} must be a finite positive number")
    return value


def _exprel(x):
    return 1.0 if x == 0 else expm1(x)/x


@dataclass(frozen=True)
class Model:
    origin: date
    anchor: date
    q_anchor_bbl_day: float
    a: float
    m: float

    def __post_init__(self):
        if type(self.origin) is not date or type(self.anchor) is not date:
            raise PetroMethodsError("origin and anchor must be datetime.date without time")
        if self.anchor <= self.origin:
            raise PetroMethodsError("anchor must have positive age after origin")
        for name in ("q_anchor_bbl_day", "a", "m"):
            object.__setattr__(self, name, _number(getattr(self, name), name))
        if self.m <= 1:
            raise PetroMethodsError("Duong shale domain requires m > 1")

    def _age(self, at):
        if type(at) is not date or at < self.anchor:
            raise PetroMethodsError("expected date on/after anchor")
        return (at-self.origin).days

    def _change(self, age, days):
        ratio = log1p(days/age)
        shape = _exprel((1-self.m)*ratio)
        change = self.a * age**(1-self.m) * ratio * shape
        if not isfinite(change):
            raise PetroMethodsError("numeric_range: Duong exponent not representable")
        return ratio, shape, change

    def rate(self, at: date) -> float:
        age = self._age(at)
        t0 = (self.anchor-self.origin).days
        if age == t0:
            return self.q_anchor_bbl_day
        ratio, _, change = self._change(t0, age-t0)
        try:
            value = self.q_anchor_bbl_day * exp(-self.m*ratio+change)
        except OverflowError:
            raise PetroMethodsError("numeric_range: Duong rate overflows") from None
        if not isfinite(value):
            raise PetroMethodsError("numeric_range: Duong rate overflows")
        return value

    def volume(self, start: date, stop: date) -> float:
        age = self._age(start)
        self._age(stop)
        if stop <= start:
            raise PetroMethodsError("volume interval must have positive duration")
        ratio, shape, change = self._change(age, (stop-start).days)
        try:
            # Local analytical integral; no subtraction of two cumulatives.
            value = self.rate(start) * (age*ratio*shape*_exprel(change))
        except OverflowError:
            raise PetroMethodsError("numeric_range: Duong volume overflows") from None
        if not isfinite(value):
            raise PetroMethodsError("numeric_range: Duong volume overflows")
        return value
