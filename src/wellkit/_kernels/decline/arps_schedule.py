"""Finite calendar schedule of explicit Arps segments; no fitting or rate cuts."""
from ..._errors import WellkitError
from dataclasses import dataclass, field
from datetime import date
from math import fsum, isfinite

from .anchoring import reanchor
from .arps_general import Arps
from .arps_monthly import ForecastRow, forecast

__all__ = ["Segment", "Schedule", "ForecastRow", "forecast"]


def _date(value):
    if type(value) is not date:
        raise WellkitError("expected datetime.date without time", code="invalid_date")
    return value


def _number(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError("expected finite numeric parameter, not missing/bool/text", code="invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise WellkitError("parameter exceeds finite range", code="invalid_number") from None
    if not isfinite(value) or (value <= 0 if positive else value < 0):
        raise WellkitError("invalid numeric parameter", code="invalid_number")
    return value


@dataclass(frozen=True)
class Segment:
    start: date
    stop: date
    decline_per_day: float
    b: float
    mode: str
    q0_bbl_day: float | None = None

    def __post_init__(self):
        _date(self.start)
        _date(self.stop)
        if self.stop <= self.start:
            raise WellkitError("segment interval must be positive [start,stop)", code="invalid_interval")
        object.__setattr__(self, "decline_per_day", _number(self.decline_per_day))
        object.__setattr__(self, "b", _number(self.b))
        if self.b > 1:
            raise WellkitError("Arps b must be in [0,1]", code="invalid_b")
        if self.mode == "reset":
            object.__setattr__(self, "q0_bbl_day", _number(self.q0_bbl_day, positive=True))
        elif self.mode == "continuous":
            if self.q0_bbl_day is not None:
                raise WellkitError("continuous segment cannot also declare a reset rate", code="invalid_segment")
        else:
            raise WellkitError("mode must be 'continuous' or 'reset'", code="invalid_segment")


@dataclass(frozen=True)
class Schedule:
    segments: tuple[Segment, ...]
    _models: tuple[Arps, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        try:
            segments = tuple(self.segments)
        except TypeError:
            raise WellkitError("segments must be a nonempty ordered iterable", code="invalid_schedule") from None
        if not segments or any(type(s) is not Segment for s in segments):
            raise WellkitError("segments must contain explicit Segment objects", code="invalid_schedule")
        if segments[0].mode != "reset":
            raise WellkitError("first segment must explicitly reset to a positive rate", code="invalid_schedule")
        models = []
        for i, segment in enumerate(segments):
            if i and segments[i-1].stop != segment.start:
                raise WellkitError("segments must be ordered and adjacent, without gaps or overlaps", code="invalid_schedule")
            if segment.mode == "reset":
                q = segment.q0_bbl_day
            else:
                # Use #50's public forward translation, including its range checks.
                q = reanchor(models[-1], at=segment.start).q0_bbl_day
            models.append(Arps(segment.start, q, segment.decline_per_day, segment.b))
        object.__setattr__(self, "segments", segments)
        object.__setattr__(self, "_models", tuple(models))

    @property
    def start(self):
        return self.segments[0].start

    @property
    def stop(self):
        return self.segments[-1].stop

    def rate(self, at: date) -> float:
        """Right-continuous at internal boundaries; left terminal value at stop."""
        _date(at)
        if at < self.start or at > self.stop:
            raise WellkitError("rate date outside schedule coverage", code="outside_schedule")
        if at == self.stop:
            return self._models[-1].rate(at)
        for segment, model in zip(self.segments, self._models):
            if segment.start <= at < segment.stop:
                return model.rate(at)
        raise WellkitError("rate date not covered", code="outside_schedule")

    def volume(self, start: date, stop: date) -> float:
        """Sum public Arps integrals on intersections with [start,stop)."""
        _date(start)
        _date(stop)
        if stop <= start or start < self.start or stop > self.stop:
            raise WellkitError("positive volume interval must lie within schedule coverage", code="outside_schedule")
        pieces = []
        for segment, model in zip(self.segments, self._models):
            a, z = max(start, segment.start), min(stop, segment.stop)
            if a < z:
                pieces.append(model.volume(a, z))
        try:
            total = fsum(pieces)
        except OverflowError:
            raise WellkitError("numeric_range: schedule volume overflows", code="numeric_range") from None
        if not isfinite(total) or total < 0:
            raise WellkitError("numeric_range: schedule volume is not finite/nonnegative", code="numeric_range")
        return total
