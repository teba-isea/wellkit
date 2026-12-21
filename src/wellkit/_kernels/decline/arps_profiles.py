"""Scalar Arps profiles on a continuous elapsed-day clock."""

from dataclasses import dataclass
from datetime import date
from math import exp, expm1, fsum, isfinite, log, log1p
from sys import float_info

from ..._errors import WellkitError
from .arps_general import _log_ratio


def _number(value: float, name: str, code: str) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            value = float(value)
            if isfinite(value):
                return value
        except OverflowError:
            pass
    raise WellkitError(f"{name} must be finite", code=code, field=name)


def _date(value: date) -> date:
    if type(value) is not date:
        raise WellkitError("expected datetime.date", code="invalid_date")
    return value


def _age(value: float) -> float:
    value = _number(value, "elapsed_days", "invalid_time")
    if value < 0:
        raise WellkitError("elapsed days must be nonnegative", code="invalid_time")
    return value


def _exp_result(exponent: float, quantity: str) -> float:
    try:
        return exp(exponent)
    except OverflowError:
        raise WellkitError(f"{quantity} exceeds floating-point range", code="numeric_range") from None


@dataclass(frozen=True)
class ArpsDiagnostics:
    """Local nominal daily decline, global-age beta, and Arps exponent."""

    __stability__ = "experimental"
    __python_only__ = True

    decline_per_day: float
    beta: float
    b: float | None


@dataclass(frozen=True)
class _ArpsBranch:
    start: float
    rate: float
    decline: float
    b: float

    def _shape(self, age: float, decline: float) -> tuple[float, float, float]:
        exposure = decline * age
        shape = self.b * exposure
        if not isfinite(shape):
            raise WellkitError("scaled age exceeds floating-point range", code="numeric_range")
        ratio = _log_ratio(shape)
        loss = log1p(shape) / self.b if shape > 0.5 else exposure * ratio
        return loss, ratio, shape

    def state(self, age: float) -> tuple[float, float]:
        loss, _, shape = self._shape(age, self.decline)
        return loss, self.decline / (1 + shape)

    def rate_at(self, age: float) -> float:
        loss, _ = self.state(age)
        if -700 < loss < 700:
            value = self.rate * exp(-loss)
            if isfinite(value):
                return value
        return _exp_result(log(self.rate) - loss, "rate")

    def volume(self, age: float, width: float) -> float:
        loss, decline = self.state(age)
        increment, ratio, _ = self._shape(width, decline)
        power = (self.b - 1) * increment
        if not isfinite(power):
            raise WellkitError("integral exponent exceeds floating-point range", code="numeric_range")
        if abs(loss) < 700 and power < 700:
            mean = expm1(power) / power if power else 1.0
            local_rate = self.rate * exp(-loss)
            effective_width = width * (ratio * mean)
            volume = local_rate * effective_width
            if (local_rate >= float_info.min and effective_width >= float_info.min
                    and float_info.min <= volume < float("inf")):
                return volume
        # Evaluate the same integral in log space if a factor leaves normal float range.
        log_mean = (power + log(-expm1(-power)) - log(power) if power > 1
                    else log(expm1(power) / power) if power else 0.0)
        try:
            exponent = fsum((log(self.rate), -loss, log(width), log(ratio), log_mean))
        except OverflowError:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from None
        return _exp_result(exponent, "volume")

    def age_at_rate(self, rate: float) -> float:
        difference = self.rate - rate
        if abs(difference) <= self.rate * 0.5:
            loss = -log1p(-difference / self.rate)
        else:
            loss = log(self.rate) - log(rate)
        shape = self.b * loss
        if shape > 700:
            age = _exp_result(shape - log(abs(self.b)) - log(abs(self.decline)), "inverse age")
        else:
            exposure = loss * (expm1(shape) / shape if shape else 1.0)
            age = exposure / self.decline
        if not isfinite(age) or age <= 0:
            raise WellkitError("inverse age is outside floating-point range", code="numeric_range")
        return age


@dataclass(frozen=True)
class ArpsProfile:
    """Experimental Arps rate and volume with fractional elapsed days."""

    __stability__ = "experimental"
    __python_only__ = True

    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float

    def __post_init__(self):
        _date(self.anchor)
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            object.__setattr__(self, name, _number(getattr(self, name), name, "invalid_model"))
        if self.q0_bbl_day <= 0 or self.decline_per_day < 0 or self.b < 0:
            raise WellkitError("expected q0 > 0, D >= 0 and b >= 0", code="invalid_model")

    def _branch(self) -> _ArpsBranch:
        return _ArpsBranch(0.0, self.q0_bbl_day, self.decline_per_day, self.b)

    def rate_at_days(self, elapsed_days: float) -> float:
        """Instantaneous surface rate in bbl/day."""
        return self._branch().rate_at(_age(elapsed_days))

    def volume_between_days(self, start: float, stop: float) -> float:
        """Integrate surface volume in bbl over [start, stop)."""
        start, stop = _age(start), _age(stop)
        if stop < start:
            raise WellkitError("stop precedes start", code="invalid_interval")
        return self._branch().volume(start, stop - start) if stop > start else 0.0

    def cumulative_at_days(self, elapsed_days: float) -> float:
        """Cumulative surface volume in bbl from elapsed day zero."""
        return self.volume_between_days(0, elapsed_days)

    def diagnostics_at_days(self, elapsed_days: float) -> ArpsDiagnostics:
        """Evaluate D, beta and b at a fractional elapsed day."""
        days = _age(elapsed_days)
        _, decline = self._branch().state(days)
        beta = days * decline
        if not isfinite(beta):
            raise WellkitError("beta exceeds floating-point range", code="numeric_range")
        return ArpsDiagnostics(decline, beta, self.b if self.decline_per_day else None)

    def time_at_rate(self, rate_bbl_day: float) -> float:
        """Return the elapsed day of a positive rate on a strictly monotone profile."""
        rate = _number(rate_bbl_day, "rate_bbl_day", "invalid_rate")
        if rate <= 0:
            raise WellkitError("inverse rate must be positive", code="invalid_rate")
        if self.decline_per_day == 0:
            raise WellkitError("inverse requires a strictly monotone profile", code="nonmonotone_rate")
        if rate > self.q0_bbl_day:
            raise WellkitError("rate is outside the forward profile", code="unreachable_rate")
        return self._branch().age_at_rate(rate) if rate != self.q0_bbl_day else 0.0

    def _elapsed(self, at: date) -> int:
        elapsed = (_date(at) - self.anchor).days
        if elapsed < 0:
            raise WellkitError("date precedes profile anchor", code="before_anchor")
        return elapsed

    def rate(self, at: date) -> float:
        """Instantaneous rate in bbl/day at the start of a calendar date."""
        return self.rate_at_days(self._elapsed(at))

    def volume(self, start: date, stop: date) -> float:
        """Surface volume in bbl between the starts of two calendar dates."""
        return self.volume_between_days(self._elapsed(start), self._elapsed(stop))
