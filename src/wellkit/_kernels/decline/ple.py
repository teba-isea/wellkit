"""Ilk et al. (2008) power-law exponential, explicit daily coefficient convention."""

from dataclasses import dataclass
from datetime import date
from math import inf, isfinite, log

from ..._errors import WellkitError
from ._age_math import _got, _number
from ._power_exponential import _PowerExponential, _PowerExponentialCalendar
from .arps_monthly import ForecastRow, forecast

__all__ = ["PLE", "ForecastRow", "forecast"]


@dataclass(frozen=True)
class PLE(_PowerExponentialCalendar):
    anchor: date
    q0_bbl_day: float
    d_hat_per_day_n: float
    d_infinity_per_day: float
    n: float

    def __post_init__(self):
        if type(self.anchor) is not date:
            raise WellkitError(f"anchor must be datetime.date without time, got {_got(self.anchor)}",
                               code="invalid_date", field="anchor")
        for name in ("q0_bbl_day", "d_hat_per_day_n", "d_infinity_per_day", "n"):
            object.__setattr__(self, name, _number(getattr(self, name), name,
                               zero=name in ("d_hat_per_day_n", "d_infinity_per_day")))
        if self.n > 1:
            raise WellkitError(f"PLE requires 0 < n <= 1, got n={self.n!r}", code="invalid_model",
                               field="n")

    @classmethod
    def from_loss_ratio(cls, *, anchor: date, q0_bbl_day: float, d1_per_day_n: float,
                        d_infinity_per_day: float, n: float) -> "PLE":
        """Construct from D(t) = D_inf + D1 t**(n - 1), with age in days."""
        n = _number(n, "n")
        if n > 1:
            raise WellkitError(f"PLE requires 0 < n <= 1, got n={n!r}", code="invalid_model",
                               field="n")
        power = _number(d1_per_day_n, "d1_per_day_n", zero=True) / n
        if not isfinite(power):
            raise WellkitError("numeric_range: d1_per_day_n / n exceeds floating-point range",
                               code="numeric_range", field="d1_per_day_n")
        return cls(anchor, q0_bbl_day, power, d_infinity_per_day, n)

    def _curve(self) -> _PowerExponential:
        log_power = log(self.d_hat_per_day_n) if self.d_hat_per_day_n else -inf
        return _PowerExponential(self.d_infinity_per_day, log_power, self.n)
