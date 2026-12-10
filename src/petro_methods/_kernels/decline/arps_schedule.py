"""Finite calendar schedule of explicit Arps segments; no fitting or rate cuts."""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from datetime import date
from math import fsum, isfinite

from .anchoring import reanchor
from .arps_general import Model
from .arps_monthly import ForecastRow, forecast

__all__ = ["Segment", "Schedule", "ForecastRow", "forecast"]


def _date(value):
    if type(value) is not date:
        raise PetroMethodsError("expected datetime.date without time")
    return value


def _number(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PetroMethodsError("expected finite numeric parameter, not missing/bool/text")
    try:
        value = float(value)
    except OverflowError:
        raise PetroMethodsError("parameter exceeds finite range") from None
    if not isfinite(value) or (value <= 0 if positive else value < 0):
        raise PetroMethodsError("invalid numeric parameter")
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
            raise PetroMethodsError("segment interval must be positive [start,stop)")
        object.__setattr__(self, "decline_per_day", _number(self.decline_per_day))
        object.__setattr__(self, "b", _number(self.b))
        if self.b > 1:
            raise PetroMethodsError("Arps b must be in [0,1]")
        if self.mode == "reset":
            object.__setattr__(self, "q0_bbl_day", _number(self.q0_bbl_day, positive=True))
        elif self.mode == "continuous":
            if self.q0_bbl_day is not None:
                raise PetroMethodsError("continuous segment cannot also declare a reset rate")
        else:
            raise PetroMethodsError("mode must be 'continuous' or 'reset'")


@dataclass(frozen=True)
class Schedule:
    segments: tuple[Segment, ...]
    _models: tuple[Model, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        try:
            segments = tuple(self.segments)
        except TypeError:
            raise PetroMethodsError("segments must be a nonempty ordered iterable") from None
        if not segments or any(type(s) is not Segment for s in segments):
            raise PetroMethodsError("segments must contain explicit Segment objects")
        if segments[0].mode != "reset":
            raise PetroMethodsError("first segment must explicitly reset to a positive rate")
        models = []
        for i, segment in enumerate(segments):
            if i and segments[i-1].stop != segment.start:
                raise PetroMethodsError("segments must be ordered and adjacent, without gaps or overlaps")
            if segment.mode == "reset":
                q = segment.q0_bbl_day
            else:
                # Use #50's public forward translation, including its range checks.
                q = reanchor(models[-1], at=segment.start).q0_bbl_day
            models.append(Model(segment.start, q, segment.decline_per_day, segment.b))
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
            raise PetroMethodsError("rate date outside schedule coverage")
        if at == self.stop:
            return self._models[-1].rate(at)
        for segment, model in zip(self.segments, self._models):
            if segment.start <= at < segment.stop:
                return model.rate(at)
        raise PetroMethodsError("rate date not covered")

    def volume(self, start: date, stop: date) -> float:
        """Sum public Arps integrals on intersections with [start,stop)."""
        _date(start)
        _date(stop)
        if stop <= start or start < self.start or stop > self.stop:
            raise PetroMethodsError("positive volume interval must lie within schedule coverage")
        pieces = []
        for segment, model in zip(self.segments, self._models):
            a, z = max(start, segment.start), min(stop, segment.stop)
            if a < z:
                pieces.append(model.volume(a, z))
        try:
            total = fsum(pieces)
        except OverflowError:
            raise PetroMethodsError("numeric_range: schedule volume overflows") from None
        if not isfinite(total) or total < 0:
            raise PetroMethodsError("numeric_range: schedule volume is not finite/nonnegative")
        return total
