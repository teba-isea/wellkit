"""Continuous Gompertz transition in Arps' loss ratio."""

from dataclasses import dataclass
from functools import cached_property
from math import ceil, exp, expm1, fsum, isfinite, log, log1p, ulp
from sys import float_info

from ..._errors import WellkitError, _ValueRejection
from ..._renamed import _deprecated
from ..._warnings import _caller_level
from ._age_math import _age
from .arps_general import _log_ratio
from .segmented_thm import (
    THMExponentialTerminal, THMHyperbolicTerminal, _Segment, _THMInputs, _THMTerminal,
)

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
class SmoothTHM(_THMInputs):
    """Deprecated. Smooth transient hyperbolic decline with initial nominal daily decline.

    The next minor release removes it. Use SegmentedTHM.
    """

    q0_bbl_day: float
    decline_per_day: float
    final_b: float
    telf_days: float

    initial_b: float = 2.0
    terminal: _THMTerminal | None = None

    def __post_init__(self):
        _deprecated("SmoothTHM", "SegmentedTHM", _caller_level())
        self._validate_inputs()
        if isinstance(self.terminal, THMHyperbolicTerminal) and self.terminal.at_days < self.telf_days:
            raise _ValueRejection("invalid_terminal", "terminal.at_days", self.terminal.at_days,
                                  f"at least telf_days, {self.telf_days!r}", unit="days")
        if (isinstance(self.terminal, THMExponentialTerminal)
                and self.terminal.decline_per_day > self.decline_per_day):
            raise WellkitError("terminal floor exceeds initial decline",
                               code="invalid_terminal_decline")

    @cached_property
    def _terminal_segment(self) -> _Segment | None:
        terminal = self.terminal
        if terminal is None:
            return None
        if isinstance(terminal, THMHyperbolicTerminal):
            return _Segment(terminal.at_days, self._transient_decline(terminal.at_days), terminal.b)

        floor = terminal.decline_per_day
        if floor == self.decline_per_day:
            return _Segment(0.0, floor, 0.0)
        if self.initial_b == 0:
            return None
        if self.final_b == 0:
            scale = self.decline_per_day * (self.initial_b * self._excess_days(float("inf")))
            if floor <= self.decline_per_day / (1 + scale):
                return None

        from scipy.optimize import brentq

        def residual(age):
            return self._transient_decline(age) - floor

        low, high = 0.0, self.telf_days
        while residual(high) > 0:
            if high == float_info.max:
                raise WellkitError("terminal knot exceeds floating-point range", code="numeric_range")
            low, high = high, min(float_info.max, high * 2)
        try:
            start = brentq(residual, low, high, xtol=ulp(0.0), maxiter=256)
        except (RuntimeError, ValueError) as exc:
            raise WellkitError("terminal knot could not be resolved", code="numeric_range") from exc
        if start <= 0:
            raise WellkitError("terminal knot is outside elapsed-day precision", code="numeric_range")
        return _Segment(start, floor, 0.0)

    @property
    def terminal_start_days(self) -> float | None:
        """Elapsed start of the active terminal branch, if any."""
        terminal = self._terminal_segment
        return terminal.start if terminal is not None else None

    def b(self, days: float) -> float:
        """Return the instantaneous dimensionless Arps exponent."""
        age = _age(days, "days")
        terminal = self._terminal_segment
        if terminal is not None and age >= terminal.start:
            return terminal.b
        log_z = _LOG_Z0 - _K * (age / self.telf_days)
        return self.final_b - (self.initial_b - self.final_b) * expm1(-exp(log_z))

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

    def _transient_decline(self, age: float) -> float:
        initial = self.decline_per_day
        if not age:
            return initial
        elapsed_loss = self.final_b * age
        if self.final_b < self.initial_b:
            elapsed_loss += (self.initial_b - self.final_b) * self._excess_days(age)
        # Scale by the initial decline to avoid forming its reciprocal.
        scale = initial * elapsed_loss
        if not isfinite(scale):
            raise WellkitError("smooth THM loss ratio exceeds floating-point range",
                               code="numeric_range")
        return initial / (1 + scale)

    def _decline(self, age: float) -> float:
        terminal = self._terminal_segment
        if terminal is not None and age >= terminal.start:
            return terminal.state(age - terminal.start)[1]
        return self._transient_decline(age)

    def D(self, days: float) -> float:
        """Return instantaneous nominal decline in inverse days."""
        return self._decline(_age(days, "days"))

    def beta(self, days: float) -> float:
        """Return the negative slope of log-rate against log-time, with value zero at age zero."""
        age = _age(days, "days")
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
        terminal = self._terminal_segment
        if terminal is not None and stop > terminal.start:
            left = max(start, terminal.start)
            _, decline = terminal.state(left - terminal.start)
            loss, _ = _Segment(left, decline, terminal.b).state(stop - left)
            return self._decay(start, left) + loss if start < left else loss
        d = self._transient_decline(start)
        scaled, end, points = self._panels(start, stop, d)
        if scaled < float_info.min:
            return scaled
        width = stop - start
        if self.final_b == self.initial_b:
            b = self.initial_b
            shape = b * scaled
            if not isfinite(shape):
                return (log(b) + log(scaled)) / b
            return scaled * _log_ratio(shape)

        def loss(x):
            age = start + width * (expm1(x) / scaled)
            return self._transient_decline(age) / d * exp(x)

        return _quadrature(loss, end, points)

    def rate(self, days: float) -> float:
        """Return the instantaneous surface oil rate in bbl/d."""
        age = _age(days, "days")
        decay = self._decay(0, age)
        if decay < 700:
            return self.q0_bbl_day * exp(-decay)
        return exp(log(self.q0_bbl_day) - decay)

    def cumulative(self, days: float) -> float:
        """Return surface oil in bbl integrated from age zero."""
        age = _age(days, "days")
        return self.volume(0, age) if age else 0.0

    def volume(self, start_days: float, stop_days: float) -> float:
        """Return surface oil in bbl over a positive elapsed-day interval."""
        start, stop = _age(start_days, "start_days"), _age(stop_days, "stop_days")
        if start >= stop:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        terminal = self._terminal_segment
        if terminal is not None and stop > terminal.start:
            left = max(start, terminal.start)
            segment = _Segment(terminal.start, terminal.decline_per_day, terminal.b,
                               self._decay(0, terminal.start))
            after = segment.volume(self.q0_bbl_day, left - segment.start, stop - left)
            before = self.volume(start, left) if start < left else 0.0
            total = before + after
            if not isfinite(total):
                raise WellkitError("volume exceeds floating-point range", code="numeric_range")
            return total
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
