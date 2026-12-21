"""Three Arps segments with continuous rate and nominal decline."""

from bisect import bisect_right
from dataclasses import dataclass, field
from math import e, exp, expm1, fsum, inf, isfinite, log
from sys import float_info

from ..._errors import WellkitError
from .arps_general import _log_ratio
from .arps_monthly import _finite_number


def _age(days: float) -> float:
    if not _finite_number(days) or days < 0:
        raise WellkitError("elapsed days must be finite and nonnegative", code="invalid_time")
    return float(days)


@dataclass(frozen=True)
class _Segment:
    start: float
    decline_per_day: float
    b: float
    decay: float = 0.0

    def _shape(self, days: float, decline: float) -> tuple[float, float]:
        scaled = decline * days
        shape = self.b * scaled
        if not isfinite(scaled) or not isfinite(shape):
            raise WellkitError("scaled time exceeds floating-point range", code="numeric_range")
        return scaled, shape

    def state(self, days: float) -> tuple[float, float]:
        scaled, shape = self._shape(days, self.decline_per_day)
        return self.decay + scaled * _log_ratio(shape), self.decline_per_day / (1 + shape)

    def rate(self, q0: float, days: float) -> float:
        decay, _ = self.state(days)
        if decay < 700:
            return q0 * exp(-decay)
        return exp(log(q0) - decay)

    def volume(self, q0: float, days: float, width: float) -> float:
        if q0 == 0:
            return 0.0
        decay, decline = self.state(days)
        scaled, shape = self._shape(width, decline)
        ratio = _log_ratio(shape)
        exponent = (self.b - 1) * (scaled * ratio)
        # Integrate from the requested left edge using its local loss ratio.
        # This avoids cancellation for short intervals late in the forecast.
        if exponent < 700 and decay < 700:
            mean_factor = expm1(exponent) / exponent if exponent else 1.0
            rate = q0 * exp(-decay)
            effective_width = width * (ratio * mean_factor)
            if rate >= float_info.min and float_info.min <= effective_width < inf:
                area = rate * effective_width
                if float_info.min <= area < inf:
                    return area

        # Combine in log space when a factor or intermediate can overflow or
        # underflow, even when the final area can still be represented.
        if exponent > 50:
            log_mean_factor = exponent - log(exponent)
        elif exponent:
            log_mean_factor = log(expm1(exponent) / exponent)
        else:
            log_mean_factor = 0.0
        try:
            return exp(fsum((log(q0), -decay, log(width), log(ratio), log_mean_factor)))
        except OverflowError as exc:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from exc


@dataclass(frozen=True, kw_only=True)
class SegmentedTHM:
    """Three-segment THM with nominal daily decline and fractional elapsed days."""

    __stability__ = "experimental"
    __python_only__ = True

    q0_bbl_day: float
    decline_per_day: float
    final_b: float
    telf_days: float
    _segments: tuple[_Segment, ...] = field(init=False, repr=False, compare=False)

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

        second = (e - 1) * self.telf_days
        third = (e + 1) * self.telf_days
        if not (0 < second < third < inf):
            raise WellkitError("knots exceed floating-point range", code="numeric_range")
        first = _Segment(0.0, self.decline_per_day, 2.0)
        decay, decline = first.state(second)
        middle = _Segment(second, decline, 2 - (2 - self.final_b) / e, decay)
        decay, decline = middle.state(third - second)
        last = _Segment(third, decline, self.final_b, decay)
        object.__setattr__(self, "_segments", (first, middle, last))

    @property
    def knots_days(self) -> tuple[float, float, float]:
        """Return the elapsed start day of each segment."""
        first, middle, last = self._segments
        return first.start, middle.start, last.start

    def rate(self, days: float) -> float:
        """Return the instantaneous surface oil rate in bbl/d."""
        days = _age(days)
        segment = self._segments[bisect_right(self.knots_days, days) - 1]
        return segment.rate(self.q0_bbl_day, days - segment.start)

    def cumulative(self, days: float) -> float:
        """Return surface oil in bbl integrated from age zero."""
        days = _age(days)
        return self.volume(0.0, days) if days else 0.0

    def volume(self, start_days: float, stop_days: float) -> float:
        """Return surface oil in bbl over a positive elapsed-day interval."""
        start = _age(start_days)
        stop = _age(stop_days)
        if start >= stop:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        knots = self.knots_days
        edges = (start, *(t for t in knots if start < t < stop), stop)
        areas = []
        for left, right in zip(edges, edges[1:]):
            segment = self._segments[bisect_right(knots, left) - 1]
            areas.append(segment.volume(self.q0_bbl_day, left - segment.start, right - left))
        try:
            return fsum(areas)
        except OverflowError as exc:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from exc
