"""Positions at requested times on mapped paths. A copy of Wellkit's, which returns its records."""

from bisect import bisect_left
from collections.abc import Iterable
from math import fsum, isfinite

from wellkit import WellkitError
from wellkit.sweep import Front, FrontPosition, FrontResult, TimedPath

from .._validation import _each, shown


class FrontError(WellkitError):
    """Invalid input or unrepresentable interpolation, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise FrontError(code, message, field)


def _number(value, code, name):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail(code, f"{name} = {shown(value)}. Expected a finite int or float", name)
        return float(value)
    except OverflowError:
        _fail(code, f"{name} = {shown(value)}. Expected a number within float range", name)


def _time(value, name="time"):
    value = _number(value, "invalid_time", name)
    if value < 0:
        _fail("invalid_time", f"{name} = {value}. Expected at least 0 elapsed time units", name)
    return value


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
        _fail("invalid_coordinate_space",
              f"coordinate_space = {shown(coordinate_space)}. Expected 'projected'", "coordinate_space")
    if length_unit not in ("m", "km", "ft"):
        _fail("invalid_unit", f"length_unit = {shown(length_unit)}. Expected m, km or ft", "length_unit")
    if time_unit not in ("s", "h", "day"):
        _fail("invalid_unit", f"time_unit = {shown(time_unit)}. Expected s, h or day", "time_unit")
    try:
        paths, times = tuple(paths), tuple(times)
    except TypeError:
        _fail("invalid_input", f"times = {shown(times)}. Expected an iterable of numbers", "times")
    if any(type(path) is not TimedPath for path in paths):
        _fail("invalid_path", "paths holds another kind of item. Expected TimedPath records", "paths")
    if len({path.path_id for path in paths}) != len(paths):
        _fail("duplicate_path", "path_id repeats in paths. Expected unique values", "paths")
    times = _each(times, "times", lambda value: _time(value, "times"))
    if any(a >= b for a, b in zip(times, times[1:])):
        _fail("nonincreasing_time",
              "times do not increase. Expected strictly increasing times after float conversion", "times")
    prepared = tuple((path, tuple(sample.time for sample in path.samples))
                     for path in sorted(paths, key=lambda path: path.path_id))
    return FrontResult(tuple(Front(time, tuple(_position(path, sample_times, time)
                                              for path, sample_times in prepared))
                             for time in times), time_unit, length_unit)
