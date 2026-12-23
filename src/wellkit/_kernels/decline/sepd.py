"""Valkó and Lee (2010) stretched exponential with a time scale in days."""

from dataclasses import dataclass
from datetime import date
from math import log

from ..._errors import WellkitError
from ..._warnings import _experimental_method
from ._age_math import _number
from ._power_exponential import _PowerExponential, _PowerExponentialCalendar
from .arps_monthly import ForecastRow, forecast

__all__ = ["SEPD", "ForecastRow", "forecast"]


@dataclass(frozen=True)
class SEPD(_PowerExponentialCalendar):
    anchor: date
    q0_bbl_day: float
    tau_days: float
    n: float

    def __post_init__(self):
        if type(self.anchor) is not date:
            raise WellkitError("anchor must be datetime.date without time", code="invalid_date")
        for name in ("q0_bbl_day", "tau_days", "n"):
            object.__setattr__(self, name, _number(getattr(self, name), name))
        if self.n > 1:
            raise WellkitError("stretched exponential requires 0 < n <= 1", code="invalid_model")

    @classmethod
    @_experimental_method
    def from_power_coefficient(cls, *, anchor: date, q0_bbl_day: float,
                               coefficient_per_day_n: float, n: float) -> "SEPD":
        """Construct from q(t) = q0 exp(-C t**n), with age in days."""
        n = _number(n, "n")
        if n > 1:
            raise WellkitError("stretched exponential requires 0 < n <= 1", code="invalid_model")
        coefficient = _number(coefficient_per_day_n, "coefficient_per_day_n")
        try:
            tau = coefficient ** (-1 / n)
        except OverflowError:
            tau = float("inf")
        if not 0 < tau < float("inf"):
            raise WellkitError("numeric_range: time scale is not representable", code="numeric_range")
        return cls(anchor, q0_bbl_day, tau, n)

    def _curve(self) -> _PowerExponential:
        return _PowerExponential(0.0, 0.0, self.n, log(self.tau_days))
