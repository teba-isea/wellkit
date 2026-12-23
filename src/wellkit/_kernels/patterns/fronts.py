"""Positions at requested times on explicitly timed planar trajectories.

No travel-time model or extrapolation; see specs/pattern-fronts.md.
"""
from ..._errors import WellkitError
from ..._validation import shown
from collections.abc import Iterable
from bisect import bisect_left
from dataclasses import dataclass
from math import fsum, isfinite


class FrontError(WellkitError):
    """Invalid input or unrepresentable interpolation, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise FrontError(code, message, field)


def _number(value, code, name):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail(code, f"{name} must be a finite int or float, got {shown(value)}", name)
        return float(value)
    except OverflowError:
        _fail(code, f"{name} exceeds float range, got {shown(value)}", name)


def _time(value, name="time"):
    value = _number(value, "invalid_time", name)
    if value < 0:
        _fail("invalid_time", f"{name} must be at least 0 elapsed time units, got {value}", name)
    return value


def _identity(value, name):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", f"{name} must be a nonblank string, got {shown(value)}", name)


@dataclass(frozen=True)
class TimedPoint:
    time: float
    x: float | None
    y: float | None

    def __post_init__(self):
        object.__setattr__(self, "time", _time(self.time))
        if self.x is None and self.y is None:
            return
        if self.x is None or self.y is None:
            _fail("invalid_coordinate", "x and y must both be numbers or both None", "x")
        for name in ("x", "y"):
            object.__setattr__(self, name, _number(getattr(self, name), "invalid_coordinate", name))

    @property
    def point(self):
        return None if self.x is None else (self.x, self.y)


@dataclass(frozen=True)
class TimedPath:
    path_id: str
    samples: tuple[TimedPoint, ...]
    end_kind: str
    target_id: str | None = None

    def __post_init__(self):
        _identity(self.path_id, "path_id")
        try:
            samples = tuple(self.samples)
        except TypeError:
            _fail("invalid_sample", f"samples must be an iterable of TimedPoint, got {shown(self.samples)}",
                  "samples")
        if any(type(sample) is not TimedPoint for sample in samples):
            _fail("invalid_sample", "samples must hold TimedPoint records", "samples")
        if any(a.time >= b.time for a, b in zip(samples, samples[1:])):
            _fail("nonincreasing_time", "sample times must increase strictly after float conversion", "samples")
        if self.end_kind not in ("arrived", "terminated", "incomplete"):
            _fail("invalid_termination", f"end_kind must be arrived, terminated or incomplete, "
                  f"got {shown(self.end_kind)}", "end_kind")
        if self.end_kind != "incomplete" and (not samples or samples[-1].point is None):
            _fail("invalid_termination", f"end_kind {self.end_kind} needs a known final position", "samples")
        if self.end_kind == "arrived":
            _identity(self.target_id, "target_id")
        elif self.target_id is not None:
            _fail("invalid_termination", "only end_kind 'arrived' may name a target_id", "target_id")
        object.__setattr__(self, "samples", samples)


@dataclass(frozen=True)
class FrontPosition:
    path_id: str
    point: tuple[float, float] | None
    status: str
    target_id: str | None


@dataclass(frozen=True)
class Front:
    time: float
    positions: tuple[FrontPosition, ...]


@dataclass(frozen=True)
class FrontResult:
    fronts: tuple[Front, ...]
    time_unit: str
    length_unit: str


def _interpolate(a, b, fraction):
    # Convex combination avoids overflowing b-a for opposite large coordinates.
    try:
        result = tuple(fsum(((1 - fraction) * x, fraction * y)) for x, y in zip(a, b))
    except OverflowError:
        _fail("nonfinite_result", "front interpolation exceeds float range", "times")
    if not all(isfinite(value) for value in result):
        _fail("nonfinite_result", "front interpolation is not finite", "times")
    return result


def _position(path, sample_times, time):
    samples, target, point = path.samples, None, None
    if not samples:
        status = "missing_path"
    elif time < sample_times[0]:
        status = "not_started"
    elif time > sample_times[-1]:
        status = {"arrived": "after_arrival", "terminated": "after_termination",
                  "incomplete": "beyond_data"}[path.end_kind]
        if path.end_kind == "arrived":
            target = path.target_id
    else:
        index = bisect_left(sample_times, time)
        if sample_times[index] == time:
            point = samples[index].point
            if point is None:
                status = "missing_position"
            elif index == len(samples) - 1:
                status = {"arrived": "arrived", "terminated": "terminated",
                          "incomplete": "last_sample"}[path.end_kind]
                if path.end_kind == "arrived":
                    target = path.target_id
            else:
                status = "start" if index == 0 else "sample"
        else:
            a, b = samples[index - 1], samples[index]
            if a.point is None or b.point is None:
                status = "missing_position"
            else:
                fraction = (time - a.time) / (b.time - a.time)
                point = _interpolate(a.point, b.point, fraction)
                status = "interpolated"
    return FrontPosition(path.path_id, point, status, target)


def fronts_at_times(paths: Iterable[TimedPath], times: Iterable[float], *, coordinate_space: str,
                    length_unit: str, time_unit: str) -> FrontResult:
    """Interpolate each path at strictly increasing nonnegative requested times.

    All samples use the declared common units and elapsed-time origin. Missing
    coordinates block interpolation across their adjacent segments. Requests
    outside a path's observed interval never receive a fabricated position.
    """
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space", f"coordinate_space must be 'projected', "
              f"got {shown(coordinate_space)}", "coordinate_space")
    if length_unit not in ("m", "km", "ft"):
        _fail("invalid_unit", f"length_unit must be m, km or ft, got {shown(length_unit)}", "length_unit")
    if time_unit not in ("s", "h", "day"):
        _fail("invalid_unit", f"time_unit must be s, h or day, got {shown(time_unit)}", "time_unit")
    try:
        paths, times = tuple(paths), tuple(times)
    except TypeError:
        _fail("invalid_input", f"times must be an iterable of numbers, got {shown(times)}", "times")
    if any(type(path) is not TimedPath for path in paths):
        _fail("invalid_path", "paths must hold TimedPath records", "paths")
    if len({path.path_id for path in paths}) != len(paths):
        _fail("duplicate_path", "path_id values must be unique", "paths")
    times = tuple(_time(value, "times") for value in times)
    if any(a >= b for a, b in zip(times, times[1:])):
        _fail("nonincreasing_time", "times must increase strictly after float conversion", "times")
    prepared = tuple((path, tuple(sample.time for sample in path.samples))
                     for path in sorted(paths, key=lambda path: path.path_id))
    return FrontResult(tuple(Front(time, tuple(_position(path, sample_times, time)
                                              for path, sample_times in prepared))
                             for time in times), time_unit, length_unit)
