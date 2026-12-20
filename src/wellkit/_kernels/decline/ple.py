"""Ilk et al. (2008) power-law exponential, explicit daily coefficient convention."""
from ..._errors import WellkitError
from dataclasses import dataclass
from datetime import date
from math import exp, expm1, fsum, isfinite, log, log1p

from .arps_monthly import ForecastRow, forecast

__all__ = ["PLE", "ForecastRow", "forecast"]


def _number(value, name, *, zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError(f"{name} must be a finite number", code="invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise WellkitError(f"{name} must be finite", code="invalid_number") from None
    if not isfinite(value) or (value < 0 if zero else value <= 0):
        raise WellkitError(f"invalid {name}", code="invalid_number")
    return value


def _integrate(f, a, b):
    if a == b:
        return 0.0
    c = (a+b)/2
    fa, fc, fb = f(a), f(c), f(b)
    initial = (b-a)*(fa+4*fc+fb)/6
    tol = initial*1e-12
    if tol <= 0:
        raise WellkitError("numeric_range: PLE integral not resolved", code="numeric_range")
    stack = [(a, b, fa, fc, fb, initial, tol, 0)]
    accepted, work = [], 0
    while stack:
        a, b, fa, fc, fb, old, tol, depth = stack.pop()
        c = (a+b)/2
        fd, fe = f((a+c)/2), f((c+b)/2)
        left = (c-a)*(fa+4*fd+fc)/6
        right = (b-c)*(fc+4*fe+fb)/6
        total = left+right
        work += 1
        if abs(total-old) <= 15*tol:
            accepted.append(total+(total-old)/15)
        elif depth >= 40 or work >= 100000:
            raise WellkitError("integration_limit: PLE quadrature did not converge", code="integration_limit")
        else:
            stack.append((c, b, fc, fe, fb, right, tol/2, depth+1))
            stack.append((a, c, fa, fd, fc, left, tol/2, depth+1))
    return fsum(accepted)


@dataclass(frozen=True)
class PLE:
    anchor: date
    q0_bbl_day: float
    d_hat_per_day_n: float
    d_infinity_per_day: float
    n: float

    def __post_init__(self):
        if type(self.anchor) is not date:
            raise WellkitError("anchor must be datetime.date without time", code="invalid_date")
        for name in ("q0_bbl_day", "d_hat_per_day_n", "d_infinity_per_day", "n"):
            object.__setattr__(self, name, _number(getattr(self, name), name,
                               zero=name in ("d_hat_per_day_n", "d_infinity_per_day")))
        if self.n > 1:
            raise WellkitError("PLE requires 0 < n <= 1", code="invalid_model")

    def _days(self, at):
        if type(at) is not date or at < self.anchor:
            raise WellkitError("expected date on/after anchor", code="before_anchor")
        return (at-self.anchor).days

    def _power(self, t):
        if t == 0 or self.d_hat_per_day_n == 0:
            return 0.0
        exponent = log(self.d_hat_per_day_n)+self.n*log(t)
        return float('inf') if exponent > log(2000) else exp(exponent)

    def _exposure(self, t):
        return self.d_infinity_per_day*t+self._power(t)

    def rate(self, at: date) -> float:
        t = self._days(at)
        return self.q0_bbl_day if t == 0 else exp(log(self.q0_bbl_day)-self._exposure(t))

    def volume(self, start: date, stop: date) -> float:
        a, z = self._days(start), self._days(stop)
        if z <= a:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        h = z-a
        if self.n == 1 or self.d_hat_per_day_n == 0:
            d = self.d_infinity_per_day+self.d_hat_per_day_n
            if not isfinite(d):
                raise WellkitError("numeric_range: exponential coefficient overflows", code="numeric_range")
            x = d*h
            factor = h if x == 0 else (h*(-expm1(-x)/x) if isfinite(x) else 1/d)
            value = self.rate(start)*factor
        else:
            if self._exposure(z) > 700 or 2/self.n > 1e6:
                raise WellkitError("numeric_range: PLE volume requires exposure<=700 and n>=2e-6", code="numeric_range")
            if a == 0:
                k, linear, power = 2/self.n, self.d_infinity_per_day*h, self._power(h)
                def slope(x):
                    return k*linear*x**k+2*power*x*x
                if slope(1) <= k-1:
                    peak = 1.0
                else:
                    lo, hi = 0.0, 1.0
                    for _ in range(60):
                        mid = (lo+hi)/2
                        if slope(mid) < k-1:
                            lo = mid
                        else:
                            hi = mid
                    peak = (lo+hi)/2
                log_peak = log(peak)
                peak_power, peak_square = peak**k, peak*peak
                log_height = log(k)+(k-1)*log_peak-linear*peak_power-power*peak_square
                def scaled(x):
                    if x == 0:
                        return 0.0
                    exponent = ((k-1)*(log(x)-log_peak)-linear*(x**k-peak_power)
                                -power*(x*x-peak_square))
                    return exp(min(0.0, exponent))
                area = fsum((_integrate(scaled, 0, peak), _integrate(scaled, peak, 1)))
                try:
                    value = exp(log(self.q0_bbl_day)+log(h)+log_height+log(area))
                except OverflowError:
                    raise WellkitError("numeric_range: PLE volume overflows", code="numeric_range") from None
            else:
                base = self._power(a)
                def scaled(x):
                    change = self.d_infinity_per_day*h*x+base*expm1(self.n*log1p(h*x/a))
                    return exp(-change)
                value = self.rate(start)*(h*_integrate(scaled, 0, 1))
        if not isfinite(value):
            raise WellkitError("numeric_range: PLE volume overflows", code="numeric_range")
        return value
