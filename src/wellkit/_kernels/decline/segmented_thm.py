"""Three Arps segments with continuous rate and nominal decline."""

from bisect import bisect_right
from dataclasses import dataclass, field
from math import e, exp, expm1, fsum, inf, isfinite, log
from sys import float_info
from typing import Self

from ..._errors import WellkitError
from .arps_general import _log_ratio
from .arps_profiles import ArpsDiagnostics
from .conventions import convert_decline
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


_YEAR_DAYS = 365.25


@dataclass(frozen=True, kw_only=True)
class THMExponentialTerminal:
    """A terminal exponential option expressed as annual tangent effective decline."""

    __stability__ = "experimental"
    __python_only__ = True

    annual_tangent: float

    def __post_init__(self):
        value = self.annual_tangent
        if not _finite_number(value) or not 0 < value < 1:
            raise WellkitError("annual tangent decline must be in (0, 1)", code="invalid_terminal")
        object.__setattr__(self, "annual_tangent", float(value))

    @property
    def decline_per_day(self) -> float:
        return convert_decline(self.annual_tangent, from_period_days=_YEAR_DAYS,
                               to_period_days=1, from_convention="tangent",
                               to_convention="nominal", b=0.0, from_unit="fraction",
                               to_unit="fraction")


@dataclass(frozen=True, kw_only=True)
class THMHyperbolicTerminal:
    """A terminal Arps option with explicit age in days and dimensionless b."""

    __stability__ = "experimental"
    __python_only__ = True

    at_days: float
    b: float

    def __post_init__(self):
        if (not _finite_number(self.at_days) or not _finite_number(self.b)
                or self.at_days <= 0 or not 0 <= self.b <= 2):
            raise WellkitError("terminal age must be positive and b in [0, 2]", code="invalid_terminal")
        object.__setattr__(self, "at_days", float(self.at_days))
        object.__setattr__(self, "b", float(self.b))


_THMTerminal = THMExponentialTerminal | THMHyperbolicTerminal


class _THMInputs:
    q0_bbl_day: float
    decline_per_day: float
    initial_b: float
    final_b: float
    telf_days: float
    terminal: _THMTerminal | None

    @classmethod
    def from_annual_secant(cls, *, q0_bbl_day: float, annual_secant: float,
                           final_b: float, telf_days: float, initial_b: float = 2.0,
                           terminal: _THMTerminal | None = None) -> Self:
        """Construct from annual secant decline on a fixed 365.25-day basis."""
        if not _finite_number(annual_secant) or not 0 < annual_secant < 1:
            raise WellkitError("annual secant decline must be in (0, 1)", code="invalid_model")
        if not _finite_number(initial_b) or not 0 <= initial_b <= 2:
            raise WellkitError("initial_b must be in [0, 2]", code="invalid_b")
        decline = convert_decline(annual_secant, from_period_days=_YEAR_DAYS, to_period_days=1,
                                  from_convention="secant", to_convention="nominal",
                                  b=initial_b, from_unit="fraction", to_unit="fraction")
        return cls(q0_bbl_day=q0_bbl_day, decline_per_day=decline, final_b=final_b,
                   telf_days=telf_days, initial_b=initial_b, terminal=terminal)

    def _validate_inputs(self):
        for name in ("q0_bbl_day", "decline_per_day", "final_b", "telf_days", "initial_b"):
            value = getattr(self, name)
            if not _finite_number(value):
                raise WellkitError(f"{name} must be finite", code="invalid_model", field=name)
            object.__setattr__(self, name, float(value))
        if not 0 <= self.initial_b <= 2:
            raise WellkitError("initial_b must be in [0, 2]", code="invalid_b", field="initial_b")
        if not 0 <= self.final_b <= self.initial_b:
            raise WellkitError("final_b must be in [0, initial_b]", code="invalid_b", field="final_b")
        for name in ("q0_bbl_day", "decline_per_day", "telf_days"):
            if getattr(self, name) <= 0:
                raise WellkitError(f"{name} must be positive", code="invalid_model", field=name)
        if isinstance(self.terminal, THMHyperbolicTerminal):
            if self.terminal.at_days < self.telf_days or self.terminal.b > self.final_b:
                raise WellkitError("terminal age must be at least telf_days and b at most final_b",
                                   code="invalid_terminal")
        elif self.terminal is not None and not isinstance(self.terminal, THMExponentialTerminal):
            raise WellkitError("terminal must be a THM terminal option", code="invalid_terminal")


@dataclass(frozen=True, kw_only=True)
class SegmentedTHM(_THMInputs):
    """Three-segment THM with nominal daily decline and fractional elapsed days."""

    __stability__ = "experimental"
    __python_only__ = True

    q0_bbl_day: float
    decline_per_day: float
    final_b: float
    telf_days: float
    initial_b: float = 2.0
    terminal: _THMTerminal | None = None
    _segments: tuple[_Segment, ...] = field(init=False, repr=False, compare=False)
    _knots: tuple[float, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        self._validate_inputs()
        second = (e - 1) * self.telf_days
        third = (e + 1) * self.telf_days
        if not (0 < second < third < inf):
            raise WellkitError("knots exceed floating-point range", code="numeric_range")
        first = _Segment(0.0, self.decline_per_day, self.initial_b)
        decay, decline = first.state(second)
        middle_b = self.initial_b - (self.initial_b - self.final_b) / e
        middle = _Segment(second, decline, middle_b, decay)
        decay, decline = middle.state(third - second)
        last = _Segment(third, decline, self.final_b, decay)
        segments = [first, middle, last]

        terminal = self.terminal
        final = None
        if isinstance(terminal, THMHyperbolicTerminal):
            start = terminal.at_days if terminal.at_days >= third else 7 * self.telf_days
            final = self._terminal_branch(last, start, terminal.b)
        elif isinstance(terminal, THMExponentialTerminal):
            floor = terminal.decline_per_day
            start = third
            if 0 < floor < decline and self.final_b:
                start += ((decline - floor) / decline) / floor / self.final_b
                if start == third:
                    raise WellkitError("terminal knot is outside elapsed-day precision", code="numeric_range")
            final = self._terminal_branch(last, start, 0.0)
        if final is not None:
            if final.start == third:
                segments[-1] = final
            else:
                segments.append(final)
        object.__setattr__(self, "_segments", tuple(segments))
        object.__setattr__(self, "_knots", tuple(segment.start for segment in segments))

    @staticmethod
    def _terminal_branch(last: _Segment, start: float, b: float) -> _Segment:
        if not isfinite(start):
            raise WellkitError("terminal knot exceeds floating-point range", code="numeric_range")
        decay, decline = last.state(start - last.start)
        return _Segment(start, decline, b, decay)

    @property
    def knots_days(self) -> tuple[float, ...]:
        """Return the elapsed start day of each active segment."""
        return self._knots

    def _segment_at(self, days: float) -> _Segment:
        return self._segments[bisect_right(self._knots, days) - 1]

    def rate(self, days: float) -> float:
        """Return the instantaneous surface oil rate in bbl/d."""
        days = _age(days)
        segment = self._segment_at(days)
        return segment.rate(self.q0_bbl_day, days - segment.start)

    def diagnostics_at_days(self, days: float) -> ArpsDiagnostics:
        """Return nominal decline, global beta and right-hand exponent."""
        days = _age(days)
        segment = self._segment_at(days)
        _, decline = segment.state(days - segment.start)
        beta = days * decline
        if not isfinite(beta):
            raise WellkitError("segmented THM beta exceeds floating-point range", code="numeric_range")
        return ArpsDiagnostics(decline, beta, segment.b)

    def D(self, days: float) -> float:
        """Return the instantaneous nominal decline in inverse days."""
        days = _age(days)
        segment = self._segment_at(days)
        return segment.state(days - segment.start)[1]

    def beta(self, days: float) -> float:
        """Return the dimensionless log-time decline slope."""
        return self.diagnostics_at_days(days).beta

    def b(self, days: float) -> float:
        """Return the right-hand dimensionless exponent."""
        return self._segment_at(_age(days)).b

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
