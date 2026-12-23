"""Valkó and Lee (2010) stretched exponential with a time scale in days."""

from dataclasses import dataclass
from datetime import date
from math import log

from ..._errors import WellkitError
from ._age_math import _got, _number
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
            raise WellkitError(f"anchor must be datetime.date without time, got {_got(self.anchor)}",
                               code="invalid_date", field="anchor")
        for name in ("q0_bbl_day", "tau_days", "n"):
            object.__setattr__(self, name, _number(getattr(self, name), name))
        if self.n > 1:
            raise WellkitError(f"stretched exponential requires 0 < n <= 1, got n={self.n!r}",
                               code="invalid_model", field="n")

    @classmethod
    def from_power_coefficient(cls, *, anchor: date, q0_bbl_day: float,
                               coefficient_per_day_n: float, n: float) -> "SEPD":
        """Construct from q(t) = q0 exp(-C t**n), with age in days."""
        n = _number(n, "n")
        if n > 1:
            raise WellkitError(f"stretched exponential requires 0 < n <= 1, got n={n!r}",
                               code="invalid_model", field="n")
        coefficient = _number(coefficient_per_day_n, "coefficient_per_day_n")
        try:
            tau = coefficient ** (-1 / n)
        except OverflowError:
            tau = float("inf")
        if not 0 < tau < float("inf"):
            raise WellkitError(
                f"numeric_range: coefficient_per_day_n={coefficient!r} with n={n!r} has no "
                "representable tau_days", code="numeric_range", field="coefficient_per_day_n")
        return cls(anchor, q0_bbl_day, tau, n)

    def _curve(self) -> _PowerExponential:
        return _PowerExponential(0.0, 0.0, self.n, log(self.tau_days))
