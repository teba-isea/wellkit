"""Continuous Gompertz transition in Arps' loss ratio."""

from dataclasses import dataclass
from math import ceil, exp, expm1, fsum, isfinite, log, log1p
from sys import float_info

from ..._errors import WellkitError
from .arps_general import _log_ratio
from .arps_monthly import _finite_number
from .segmented_thm import _age

_GAMMA = 0.5772156649015329
_K = exp(_GAMMA) / 1.5
_LOG_Z0 = 2.5 * _K


def _quadrature(fn, end, points):
    from scipy.integrate import quad

    result = quad(fn, 0.0, end, epsabs=0.0, epsrel=2e-10,
                  points=points, limit=len(points) + 64, full_output=True)
    if len(result) != 3:
        raise WellkitError("smooth THM quadrature did not converge", code="integration_failed")
    if not isfinite(result[0]):
        raise WellkitError("smooth THM integral exceeds floating-point range", code="numeric_range")
    return result[0]


@dataclass(frozen=True, kw_only=True)
class SmoothTHM:
    """Smooth transient hyperbolic decline with initial nominal daily decline."""

    __stability__ = "experimental"
    __python_only__ = True

    q0_bbl_day: float
    decline_per_day: float
    final_b: float
    telf_days: float

    def __post_init__(self):
        for name in ("q0_bbl_day", "decline_per_day", "final_b", "telf_days"):
            value = getattr(self, name)
            if not _finite_number(value):
                raise WellkitError(f"{name} must be finite", code="invalid_model", field=name)
            object.__setattr__(self, name, float(value))
        if not 0 <= self.final_b <= 2:
            raise WellkitError("final_b must be in [0, 2]", code="invalid_b", field="final_b")
        for name in ("q0_bbl_day", "decline_per_day", "telf_days"):
            if getattr(self, name) <= 0:
                raise WellkitError(f"{name} must be positive", code="invalid_model", field=name)

    def b(self, days: float) -> float:
        """Return the instantaneous dimensionless Arps exponent."""
        log_z = _LOG_Z0 - _K * (_age(days) / self.telf_days)
        return self.final_b - (2 - self.final_b) * expm1(-exp(log_z))

    def _excess_days(self, age: float) -> float:
        from scipy.special import exp1

        scaled_age = age / self.telf_days
        if scaled_age < 1e-4:
            # Simpson's rule near zero avoids subtracting almost equal E1 terms.
            midpoint = -expm1(-exp(_LOG_Z0 - _K * scaled_age / 2))
            mean = (-expm1(-exp(_LOG_Z0)) + 4 * midpoint
                    - expm1(-exp(_LOG_Z0 - _K * scaled_age))) / 6
            return age * mean

        log_z = _LOG_Z0 - _K * scaled_age
        z = exp(log_z)
        origin = float(exp1(exp(_LOG_Z0)))
        # In the tail, combine the linear term with ln(z) before evaluation.
        if log_z < -18:
            excess = _LOG_Z0 + _GAMMA + origin - z + z * z / 4
        else:
            excess = _K * scaled_age + origin - float(exp1(z))
        return self.telf_days * (excess / _K)

    def _decline(self, age: float) -> float:
        initial = self.decline_per_day
        if not age:
            return initial
        elapsed_loss = self.final_b * age
        if self.final_b < 2:
            elapsed_loss += (2 - self.final_b) * self._excess_days(age)
        # Scale by the initial decline to avoid forming its reciprocal.
        scale = initial * elapsed_loss
        if not isfinite(scale):
            raise WellkitError("smooth THM loss ratio exceeds floating-point range",
                               code="numeric_range")
        return initial / (1 + scale)

    def D(self, days: float) -> float:
        """Return instantaneous nominal decline in inverse days."""
        return self._decline(_age(days))

    def beta(self, days: float) -> float:
        """Return the negative slope of log-rate against log-time, with value zero at age zero."""
        age = _age(days)
        beta = age * self._decline(age)
        if not isfinite(beta):
            raise WellkitError("smooth THM beta exceeds floating-point range", code="numeric_range")
        return beta

    def _panels(self, start, stop, decline):
        scaled = (stop - start) * decline
        if not isfinite(scaled):
            raise WellkitError("scaled smooth THM interval exceeds floating-point range",
                               code="numeric_range")
        end = log1p(scaled)
        # Geometric time panels resolve long horizons and small initial decline times.
        count = max(1, ceil(end / 8))
        points = {end * i / count for i in range(1, count)}
        for age in (self.telf_days, 16 * self.telf_days):
            if start < age < stop:
                point = log1p((age - start) * decline)
                if 0 < point < end:
                    points.add(point)
        return scaled, end, sorted(points)

    def _decay(self, start, stop):
        d = self._decline(start)
        scaled, end, points = self._panels(start, stop, d)
        if scaled < float_info.min:
            return scaled
        width = stop - start
        if self.final_b == 2:
            if scaled < float_info.max / 2:
                return log1p(2 * scaled) / 2
            return (log(2) + log(scaled)) / 2

        def loss(x):
            age = start + width * (expm1(x) / scaled)
            return self._decline(age) / d * exp(x)

        return _quadrature(loss, end, points)

    def rate(self, days: float) -> float:
        """Return the instantaneous surface oil rate in bbl/d."""
        age = _age(days)
        decay = self._decay(0, age)
        if decay < 700:
            return self.q0_bbl_day * exp(-decay)
        return exp(log(self.q0_bbl_day) - decay)

    def cumulative(self, days: float) -> float:
        """Return surface oil in bbl integrated from age zero."""
        age = _age(days)
        return self.volume(0, age) if age else 0.0

    def volume(self, start_days: float, stop_days: float) -> float:
        """Return surface oil in bbl over a positive elapsed-day interval."""
        start, stop = _age(start_days), _age(stop_days)
        if start >= stop:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        width = stop - start
        scaled, end, points = self._panels(start, stop, self._decline(start))
        log_rate = log(self.q0_bbl_day) - self._decay(0, start)
        log_volume = fsum((log_rate, log(width)))
        if scaled >= float_info.min:
            # Evaluate the integral for rate relative to the left edge. The shift
            # keeps the quadrature integrand away from overflow on long intervals.
            shift = end / 2

            def rate_with_jacobian(x):
                age = start + width * (expm1(x) / scaled)
                return exp(x - shift - self._decay(start, age))

            average = _quadrature(rate_with_jacobian, end, points) / end
            log_volume = fsum((log_volume, log(average), shift, log(_log_ratio(scaled))))
        try:
            return exp(log_volume)
        except OverflowError as exc:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from exc
