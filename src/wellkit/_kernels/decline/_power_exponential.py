"""Rate and local integration for the shared PLE and SEPD equation."""

from dataclasses import dataclass
from datetime import date
from math import exp, inf, isfinite, log, log1p

from ..._errors import WellkitError
from ..._warnings import _experimental_method
from ._age_math import _age, _finite_exp, _log_saturation, _softplus, _width

_LOG_EXPOSURE_CUTOFF = log(2200)


def _exposure(log_exposure: float) -> float:
    # Even max_float squared times exp(-2200) rounds to zero.
    return exp(log_exposure) if log_exposure <= _LOG_EXPOSURE_CUTOFF else inf


@dataclass(frozen=True)
class _PowerExponential:
    linear: float
    log_power: float
    n: float
    log_time_scale: float = 0.0

    def exposure(self, age: float) -> float:
        if not age:
            return 0.0
        log_power = self.log_power + self.n * (log(age) - self.log_time_scale)
        return self.linear * age + _exposure(log_power)

    def volume(self, q0: float, start: float, width: float) -> float:
        left_exposure = self.exposure(start)
        if left_exposure == inf:
            return 0.0
        log_rate = log(q0) - left_exposure
        log_width = log(width)
        log_linear = log(self.linear) if self.linear else -inf
        if self.n == 1 or self.log_power == -inf:
            high, low = sorted((log_linear, self.log_power - self.log_time_scale), reverse=True)
            if high == -inf:
                return _finite_exp(log_rate + log_width)
            log_decline = high + log1p(exp(low - high))
            log_decay = log_decline + log_width
            if log_decay < -36:
                return _finite_exp(log_rate + log_width)
            return _finite_exp(log_rate - log_decline + _log_saturation(log_decay))

        log_area = self._integrate(start, log_width, log_linear)
        return _finite_exp(log_rate + log_area)

    def _integrate(self, start: float, log_width: float, log_linear: float) -> float:
        # s = exp(x) is the displacement from start. In x the integrand is
        # log-concave. Find its peak to resolve boundary layers inside long intervals.
        from scipy.integrate import quad

        log_start = log(start) if start else -inf
        log_n = log(self.n)

        def power_at(x):
            log_age = max(log_start, x) + log1p(exp(-abs(log_start - x)))
            return self.log_power + self.n * (log_age - self.log_time_scale)

        def falling(x):
            log_power_slope = log_n + power_at(x) - _softplus(log_start - x)
            return _exposure(log_linear + x) + _exposure(log_power_slope) > 1

        def log_integrand(x):
            log_power_change = power_at(x)
            if start:
                ratio_arg = x - log_start
                log_ratio = ratio_arg if ratio_arg < -36 else log(_softplus(ratio_arg))
                log_power_change += _log_saturation(log_n + log_ratio)
            return x - _exposure(log_linear + x) - _exposure(log_power_change)

        # Below this offset even maximum rate cannot contribute one subnormal.
        min_log_offset = -1500.0
        low, high = min_log_offset, log_width
        if falling(low):
            return -inf
        peak = high
        if falling(high):
            for _ in range(55):
                mid = (low + high) / 2
                if falling(mid):
                    high = mid
                else:
                    low = mid
            peak = (low + high) / 2
        height = log_integrand(peak)

        def scaled(x):
            return exp(log_integrand(x) - height)

        # Cut where the log-concave integrand falls by at least 40 log units.
        # Each omitted tail is bounded by the secant from its cut to the peak.
        area = 0.0
        for direction, bound in ((-1, min_log_offset), (1, log_width)):
            distance = min(1.0, abs(bound - peak))
            end = peak + direction * distance
            while end != bound and log_integrand(end) > height - 40:
                distance *= 2
                end = max(bound, peak - distance) if direction < 0 else min(bound, peak + distance)
            first, last = sorted((peak, end))
            if first < last:
                result = quad(scaled, first, last, epsabs=0, epsrel=2e-12, full_output=True)
                if len(result) != 3:
                    raise WellkitError("integration_limit: power-exponential quadrature did not converge",
                                       code="integration_limit")
                area += result[0]
        if not 0 < area < inf:
            raise WellkitError("integration_limit: unresolved power-exponential volume",
                               code="integration_limit")
        return height + log(area)


class _PowerExponentialCalendar:
    anchor: date
    q0_bbl_day: float
    n: float

    def _days(self, at: date) -> int:
        if type(at) is not date or at < self.anchor:
            raise WellkitError("expected date on/after anchor", code="before_anchor")
        return (at - self.anchor).days

    def _rate(self, age: float) -> float:
        if not age:
            return self.q0_bbl_day
        return exp(log(self.q0_bbl_day) - self._curve().exposure(age))

    def rate(self, at: date) -> float:
        return self._rate(self._days(at))

    def volume(self, start: date, stop: date) -> float:
        left, right = self._days(start), self._days(stop)
        width = _width(left, right)
        curve = self._curve()
        if self.n != 1 and curve.log_power != -inf:
            if curve.exposure(right) > 700 or 2 / self.n > 1e6:
                raise WellkitError("numeric_range: date volume requires exposure <=700 and n>=2e-6",
                                   code="numeric_range")
        elif self.n == 1 and curve.linear and not isfinite(curve.linear + exp(curve.log_power)):
            raise WellkitError("numeric_range: exponential coefficient overflows", code="numeric_range")
        return curve.volume(self.q0_bbl_day, left, width)

    @_experimental_method
    def rate_at_age(self, age_days: float) -> float:
        """Return instantaneous rate in bbl/day at fractional days since anchor."""
        return self._rate(_age(age_days))

    @_experimental_method
    def cumulative_at_age(self, age_days: float) -> float:
        """Return volume in bbl integrated from the anchor."""
        age = _age(age_days)
        return self._curve().volume(self.q0_bbl_day, 0.0, age) if age else 0.0

    @_experimental_method
    def volume_between_ages(self, start_days: float, stop_days: float) -> float:
        """Return direct volume in bbl between two ages in days since anchor."""
        left, right = _age(start_days), _age(stop_days)
        return self._curve().volume(self.q0_bbl_day, left, _width(left, right))
