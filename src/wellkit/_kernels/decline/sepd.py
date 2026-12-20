"""SEPD rate and bounded adaptive integration; no fitting or external dependencies."""
from ..._errors import WellkitError
from dataclasses import dataclass
from datetime import date
from math import exp, fsum, isfinite, log, log1p, expm1, sqrt

from .arps_monthly import ForecastRow, forecast

__all__ = ["SEPD", "ForecastRow", "forecast"]


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError(f"{name} must be a finite positive number", code="invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise WellkitError(f"{name} must be finite", code="invalid_number") from None
    if not isfinite(value) or value <= 0:
        raise WellkitError(f"{name} must be a finite positive number", code="invalid_number")
    return value


def _integrate(function, left, right):
    """Adaptive Simpson, explicit work/depth limits; positive scaled integrand."""
    if left == right:
        return 0.0
    mid = (left+right)/2
    fl, fm, fr = function(left), function(mid), function(right)
    estimate = (right-left)*(fl+4*fm+fr)/6
    tolerance = 1e-12*estimate
    if estimate <= 0 or tolerance == 0:
        raise WellkitError("numeric_range: SEPD integral is not resolved", code="numeric_range")
    stack = [(left, right, fl, fm, fr, estimate, tolerance, 0)]
    accepted = []
    work = 0
    while stack:
        a, b, fa, fc, fb, old, tol, depth = stack.pop()
        c = (a+b)/2
        fd, fe = function((a+c)/2), function((c+b)/2)
        first = (c-a)*(fa+4*fd+fc)/6
        second = (b-c)*(fc+4*fe+fb)/6
        total = first+second
        work += 1
        if abs(total-old) <= 15*tol:
            accepted.append(total+(total-old)/15)
        elif depth >= 40 or work >= 100000:
            raise WellkitError("integration_limit: SEPD quadrature did not converge", code="integration_limit")
        else:
            stack.append((c, b, fc, fe, fb, second, tol/2, depth+1))
            stack.append((a, c, fa, fd, fc, first, tol/2, depth+1))
    return fsum(accepted)


@dataclass(frozen=True)
class SEPD:
    anchor: date
    q0_bbl_day: float
    tau_days: float
    n: float

    def __post_init__(self):
        if type(self.anchor) is not date:
            raise WellkitError("anchor must be datetime.date without time", code="invalid_date")
        for name in ("q0_bbl_day", "tau_days", "n"):
            object.__setattr__(self, name, _positive(getattr(self, name), name))
        if self.n > 1:
            raise WellkitError("stretched exponential requires 0 < n <= 1", code="invalid_model")

    def _days(self, at):
        if type(at) is not date or at < self.anchor:
            raise WellkitError("expected date on/after anchor", code="before_anchor")
        return (at-self.anchor).days

    def _exposure(self, t):
        if t == 0:
            return 0.0
        exponent = self.n*(log(t)-log(self.tau_days))
        if exponent > log(2000):
            return float('inf')
        return exp(exponent)

    def rate(self, at: date) -> float:
        t = self._days(at)
        return self.q0_bbl_day if t == 0 else exp(log(self.q0_bbl_day)-self._exposure(t))

    def volume(self, start: date, stop: date) -> float:
        a, z = self._days(start), self._days(stop)
        if z <= a:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        h = z-a
        if self.n == 1:
            # Exact exponential branch, without changing the old module.
            value = self.rate(start)*(self.tau_days * -expm1(-h/self.tau_days))
        else:
            if self._exposure(z) > 700 or 2/self.n > 1e6:
                raise WellkitError("numeric_range: SEPD volume requires exposure <=700 and n>=2e-6", code="numeric_range")
            if a == 0:
                # t=h*x**(2/n) removes the rate derivative singularity.
                k, c = 2/self.n, self._exposure(h)
                peak = min(1.0, sqrt((k-1)/(2*c))) if c else 1.0
                log_peak = log(peak)
                log_height = log(k)+(k-1)*log_peak-c*peak*peak
                def scaled(x):
                    if x == 0:
                        return 0.0
                    exponent = (k-1)*(log(x)-log_peak)-c*(x*x-peak*peak)
                    return exp(min(0.0, exponent))
                area = fsum((_integrate(scaled, 0, peak), _integrate(scaled, peak, 1)))
                try:
                    value = exp(log(self.q0_bbl_day)+log(h)+log_height+log(area))
                except OverflowError:
                    raise WellkitError("numeric_range: SEPD volume overflows", code="numeric_range") from None
            else:
                exposure = self._exposure(a)
                def scaled(x):
                    change = exposure*expm1(self.n*log1p(h*x/a))
                    return exp(-change)
                value = self.rate(start)*(h*_integrate(scaled, 0, 1))
        if not isfinite(value):
            raise WellkitError("numeric_range: SEPD volume overflows", code="numeric_range")
        return value
