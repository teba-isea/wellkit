"""Bounded planar streamlines of a signed radial superposition.

No travel times or flow allocation; contract: specs/pattern-streamlines.md.
"""
from ..._errors import WellkitError
from ..._validation import shown
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import cos, sin, tau, hypot, fsum, isfinite, sqrt


class StreamlineError(WellkitError):
    """Invalid input or arithmetic outside float range, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise StreamlineError(code, message, field)


def _number(value, code, name):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail(code, f"{name} = {shown(value)}. Expected a finite int or float", name)
        return float(value)
    except OverflowError:
        _fail(code, f"{name} = {shown(value)}. Expected a number within float range", name)


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "streamline arithmetic exceeds float range", "wells")
    return value


@dataclass(frozen=True)
class RadialWell:
    well_id: str
    x: float
    y: float
    rate: float

    def __post_init__(self):
        if not isinstance(self.well_id, str) or not self.well_id.strip():
            _fail("invalid_identity",
                  f"well_id = {shown(self.well_id)}. Expected a nonblank string", "well_id")
        for field in ("x", "y", "rate"):
            object.__setattr__(self, field, _number(getattr(self, field), "invalid_number", field))


@dataclass(frozen=True)
class Streamline:
    source_id: str
    seed_index: int
    points: tuple[tuple[float, float], ...]
    termination: str
    target_id: str | None
    steps: int


@dataclass(frozen=True)
class StreamlineResult:
    lines: tuple[Streamline, ...]
    cancelled: bool
    length_unit: str
    rate_unit: str


def _sum(values):
    try:
        return _finite(fsum(values))
    except OverflowError:
        _fail("nonfinite_result", "sum of well contributions exceeds float range", "wells")


def _direction(point, wells, rate_scale, tolerance):
    terms_x, terms_y, weights = [], [], []
    for well in wells:
        dx, dy = point[0] - well.x, point[1] - well.y
        radius = _finite(hypot(dx, dy))
        # Caller checks capture disks before every field evaluation.
        if radius == 0:
            _fail("nonfinite_result", f"unresolved singularity at well {shown(well.well_id)}", "wells")
        weight = _finite((well.rate / rate_scale) / radius)
        terms_x.append(_finite(weight * (dx / radius)))
        terms_y.append(_finite(weight * (dy / radius)))
        weights.append(abs(weight))
    vx, vy = _sum(terms_x), _sum(terms_y)
    norm, total = _finite(hypot(vx, vy)), _sum(weights)
    if norm == 0 or norm <= tolerance * total:
        return None
    return vx / norm, vy / norm


def _inside(point, bounds):
    xmin, ymin, xmax, ymax = bounds
    return xmin <= point[0] <= xmax and ymin <= point[1] <= ymax


def _disk_hit(point, direction, step, well, radius):
    # Distance to first intersection along the normalized forward ray.
    ox, oy = point[0] - well.x, point[1] - well.y
    along = _sum((ox * direction[0], oy * direction[1]))
    perpendicular = abs(_finite(ox * direction[1] - oy * direction[0]))
    if perpendicular > radius:
        return None
    half = _finite(sqrt(_finite((radius - perpendicular) * (radius + perpendicular))))
    distance = -along - half
    return distance if 0 <= distance <= step else None


def _trace(wells, *, bounds, seed_count, seed_radius, step, stop_radius,
           max_steps, cancellation_tolerance, cancel):
    active = tuple(well for well in wells if well.rate != 0)
    sources = tuple(well for well in active if well.rate > 0)
    rate_scale = max((abs(well.rate) for well in active), default=1.0)
    lines = []
    for source in sources:
        for index in range(seed_count):
            angle = tau * index / seed_count
            point = (_finite(source.x + seed_radius * cos(angle)),
                     _finite(source.y + seed_radius * sin(angle)))
            points, steps, target = [point], 0, None
            while True:
                if cancel is not None:
                    decision = cancel()
                    if type(decision) is not bool:
                        _fail("invalid_cancel",
                              f"cancel returned {shown(decision)}. Expected a bool", "cancel")
                    if decision:
                        lines.append(Streamline(source.well_id, index, tuple(points),
                                                "cancelled", None, steps))
                        return tuple(lines), True
                if not _inside(point, bounds):
                    reason = "outside_bounds"
                    break
                touching = next((w for w in active
                                 if hypot(point[0] - w.x, point[1] - w.y) <= stop_radius), None)
                if touching is not None:
                    target = touching.well_id
                    reason = "producer_reached" if touching.rate < 0 else "source_encounter"
                    break
                if steps >= max_steps:
                    reason = "max_steps"
                    break
                direction = _direction(point, active, rate_scale, cancellation_tolerance)
                if direction is None:
                    reason = "stagnation"
                    break
                # Stop at the earliest event on this Euler segment; wells win
                # exact boundary ties, and sorted identity resolves well ties.
                events = []
                for well in active:
                    distance = _disk_hit(point, direction, step, well, stop_radius)
                    if distance is not None:
                        events.append((distance, 0, well.well_id, well))
                for axis, low, high in ((0, bounds[0], bounds[2]), (1, bounds[1], bounds[3])):
                    component = direction[axis]
                    if component != 0:
                        edge = high if component > 0 else low
                        distance = _finite((edge - point[axis]) / component)
                        if 0 <= distance <= step:
                            events.append((distance, 1, "", None))
                event = min(events, key=lambda item: item[:3]) if events else None
                distance = event[0] if event else step
                endpoint = (_finite(point[0] + distance * direction[0]),
                            _finite(point[1] + distance * direction[1]))
                if endpoint == point and event is None:
                    reason = "no_progress"
                    break
                steps += 1
                if endpoint != point:
                    points.append(endpoint)
                point = endpoint
                if event is not None:
                    well = event[3]
                    target = well.well_id if well else None
                    reason = ("producer_reached" if well.rate < 0 else "source_encounter") if well else "boundary"
                    break
            lines.append(Streamline(source.well_id, index, tuple(points), reason, target, steps))
    return tuple(lines), False


def trace_streamlines(wells: Iterable[RadialWell], *, coordinate_space: str, length_unit: str,
                      rate_unit: str, bounds: Iterable[float], seed_count: int,
                      seed_radius: float, step: float, stop_radius: float, max_steps: int,
                      cancellation_tolerance: float,
                      cancel: Callable[[], bool] | None = None) -> StreamlineResult:
    """Trace fixed-step Euler curves through a normalized signed radial field.

    Rates share one explicit unit; positive injects, negative produces, zero
    is inactive. Seeds are uniform around each positive well, starting on +x.
    This is a geometric model, without physical speed or travel time.
    """
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space",
              f"coordinate_space = {shown(coordinate_space)}. Expected 'projected'", "coordinate_space")
    if length_unit not in ("m", "km", "ft"):
        _fail("invalid_unit", f"length_unit = {shown(length_unit)}. Expected m, km or ft", "length_unit")
    if rate_unit not in ("m3/day", "bbl/day"):
        _fail("invalid_unit", f"rate_unit = {shown(rate_unit)}. Expected m3/day or bbl/day", "rate_unit")
    try:
        wells, bounds = tuple(wells), tuple(bounds)
    except TypeError:
        _fail("invalid_input", "wells or metric_bounds is not iterable. Expected iterables", "metric_bounds")
    if any(type(well) is not RadialWell for well in wells):
        _fail("invalid_well", "wells holds another kind of item. Expected RadialWell records", "wells")
    if len({well.well_id for well in wells}) != len(wells):
        _fail("duplicate_well", "well_id repeats in wells. Expected unique values", "wells")
    if len(bounds) != 4:
        _fail("invalid_bounds", f"metric_bounds = {len(bounds)} values. Expected xmin, ymin, xmax, ymax in "
              f"{length_unit}", "metric_bounds")
    bounds = tuple(_number(v, "invalid_bounds", "metric_bounds") for v in bounds)
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        _fail("invalid_bounds", f"metric_bounds = {bounds} {length_unit}. Expected positive width and height",
              "metric_bounds")
    if type(seed_count) is not int or not 1 <= seed_count <= 1024:
        _fail("invalid_limit", f"seed_count = {shown(seed_count)}. Expected an integer from 1 to 1024 seeds",
              "seed_count")
    if type(max_steps) is not int or not 1 <= max_steps <= 100000:
        _fail("invalid_limit", f"max_steps = {shown(max_steps)}. Expected an integer from 1 to 100000 steps",
              "max_steps")
    if sum(well.rate > 0 for well in wells) * seed_count * max_steps > 1000000:
        _fail("invalid_limit", "injectors x seed_count x max_steps exceeds the limit of 1000000 steps",
              "max_steps")
    seed_radius = _number(seed_radius, "invalid_setting", "metric_seed_radius")
    step = _number(step, "invalid_setting", "metric_step")
    stop_radius = _number(stop_radius, "invalid_setting", "metric_stop_radius")
    tolerance = _number(cancellation_tolerance, "invalid_setting", "cancellation_tolerance")
    if not (seed_radius > stop_radius > 0 and step > 0 and 0 <= tolerance < 1):
        _fail("invalid_setting", f"controls = {seed_radius}, {stop_radius}, {step} and {tolerance}. Expected "
              f"metric_seed_radius > metric_stop_radius > 0 {length_unit}, metric_step > 0 "
              f"{length_unit}, 0 <= cancellation_tolerance < 1", "controls")
    if cancel is not None and not callable(cancel):
        _fail("invalid_cancel", f"cancel = {shown(cancel)}. Expected callable or None", "cancel")
    lines, cancelled = _trace(tuple(sorted(wells, key=lambda well: well.well_id)),
                              bounds=bounds, seed_count=seed_count, seed_radius=seed_radius,
                              step=step, stop_radius=stop_radius, max_steps=max_steps,
                              cancellation_tolerance=tolerance, cancel=cancel)
    return StreamlineResult(lines, cancelled, length_unit, rate_unit)
