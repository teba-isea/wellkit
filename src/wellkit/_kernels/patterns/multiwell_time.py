"""Pore transit on supplied polylines in an explicit isotropic radial field.

Composite Simpson panels, exclusion checks and conservative speed bounds.
See specs/pattern-multiwell-time.md; no field calibration or anisotropy.
"""
from ..._errors import WellkitError
from ..._validation import shown
from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil, fsum, hypot, isfinite, tau

from .streamlines import RadialWell, Streamline
from .fronts import TimedPoint, TimedPath
from .sweep_allocation import SeedTermination
from ..._validation import _each


class MultiwellTimeError(WellkitError):
    """Invalid input, unsafe panel or unrepresentable result, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise MultiwellTimeError(code, message, field)


def _number(value, code, name):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail(code, f"{name} = {shown(value)}. Expected a finite int or float", name)
        return float(value)
    except OverflowError:
        _fail(code, f"{name} = {shown(value)}. Expected a number within float range", name)


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "pore transit arithmetic exceeds float range", "wells")
    return value


def _sum(values):
    try:
        return _finite(fsum(values))
    except OverflowError:
        _fail("nonfinite_result", "pore transit sum exceeds float range", "wells")


def _point(value):
    try:
        values = tuple(value)
    except TypeError:
        _fail("invalid_point", f"point = {shown(value)}. Expected an (x, y) pair", "point")
    if len(values) != 2:
        _fail("invalid_point", f"point = {len(values)} values. Expected an (x, y) pair", "point")
    return tuple(_number(v, "invalid_point", "point") for v in values)


@dataclass(frozen=True, kw_only=True)
class MultiwellModel:
    wells: tuple[RadialWell, ...]
    thickness: float
    porosity: float
    coordinate_space: str
    length_unit: str
    time_unit: str
    rate_unit: str
    rate_basis: str

    def __post_init__(self):
        if self.coordinate_space != "projected":
            _fail("invalid_coordinate_space",
                  f"coordinate_space = {shown(self.coordinate_space)}. Expected 'projected'",
                  "coordinate_space")
        if self.rate_basis != "reservoir":
            _fail("invalid_rate_basis", f"rate_basis = {shown(self.rate_basis)}. Expected 'reservoir'",
                  "rate_basis")
        if self.length_unit not in ("m", "ft"):
            _fail("invalid_unit", f"length_unit = {shown(self.length_unit)}. Expected m or ft",
                  "length_unit")
        if self.time_unit not in ("s", "h", "day"):
            _fail("invalid_unit", f"time_unit = {shown(self.time_unit)}. Expected s, h or day", "time_unit")
        if self.rate_unit != f"{self.length_unit}3/{self.time_unit}":
            _fail("incompatible_units", f"rate_unit = {shown(self.rate_unit)}. Expected {self.length_unit}3/"
                  f"{self.time_unit}", "rate_unit")
        h = _number(self.thickness, "invalid_parameter", "thickness")
        phi = _number(self.porosity, "invalid_parameter", "porosity")
        if h <= 0:
            _fail("invalid_parameter", f"thickness = {h}. Expected above 0 {self.length_unit}", "thickness")
        if not 0 < phi <= 1:
            _fail("invalid_parameter", f"porosity = {phi}. Expected a fraction above 0 and at most 1",
                  "porosity")
        object.__setattr__(self, "thickness", h)
        object.__setattr__(self, "porosity", phi)
        try:
            wells = tuple(self.wells)
        except TypeError:
            _fail("invalid_well", f"wells = {shown(self.wells)}. Expected an iterable of RadialWell", "wells")
        if any(type(well) is not RadialWell for well in wells):
            _fail("invalid_well", "wells holds another kind of item. Expected RadialWell records", "wells")
        if len({w.well_id for w in wells}) != len(wells):
            _fail("duplicate_well", "well_id repeats in wells. Expected unique values", "wells")
        if not any(w.rate != 0 for w in wells):
            _fail("empty_field", "wells holds only zero rates. Expected at least one nonzero rate", "wells")
        object.__setattr__(self, "wells", tuple(sorted(wells, key=lambda w: w.well_id)))


@dataclass(frozen=True)
class PoreVelocity:
    vx: float
    vy: float
    speed: float
    length_unit: str
    time_unit: str


@dataclass(frozen=True)
class PathTiming:
    samples: tuple[TimedPoint, ...]
    distance: float
    elapsed_time: float
    panels: int
    length_unit: str
    time_unit: str


@dataclass(frozen=True)
class TimedSweepLine:
    path: TimedPath
    outcome: SeedTermination
    timing: PathTiming


def _prepare(model):
    if type(model) is not MultiwellModel:
        _fail("invalid_model", f"model = {shown(model)}. Expected a MultiwellModel", "model")
    scale = _finite(tau * model.thickness * model.porosity)
    if scale <= 0:
        _fail("nonfinite_result", "2 pi x thickness x porosity underflows", "thickness")
    return tuple(w for w in model.wells if w.rate != 0), scale


def _velocity(point, wells, scale):
    xs, ys, magnitudes = [], [], []
    for well in wells:
        dx, dy = point[0] - well.x, point[1] - well.y
        r = _finite(hypot(dx, dy))
        if r == 0:
            _fail("singularity",
                  f"point is at the center of well {shown(well.well_id)}. Expected a point away "
                  f"from every well", "point")
        magnitude = _finite((well.rate / r) / scale)
        xs.append(_finite(magnitude * (dx / r)))
        ys.append(_finite(magnitude * (dy / r)))
        magnitudes.append(abs(magnitude))
    vx, vy = _sum(xs), _sum(ys)
    return vx, vy, _finite(hypot(vx, vy)), _sum(magnitudes)


def velocity_at(model, point) -> PoreVelocity:
    """Physical vector sum q_i*(p-p_i)/(2*pi*h*phi*|p-p_i|**2)."""
    wells, scale = _prepare(model)
    vx, vy, speed, _ = _velocity(_point(point), wells, scale)
    return PoreVelocity(vx, vy, speed, model.length_unit, model.time_unit)


def _distance_to_segment(well, a, direction, length):
    dx, dy = well.x - a[0], well.y - a[1]
    along = _sum((dx * direction[0], dy * direction[1]))
    if along <= 0:
        return _finite(hypot(dx, dy))
    if along >= length:
        return _finite(hypot(dx - length * direction[0], dy - length * direction[1]))
    return abs(_finite(dx * direction[1] - dy * direction[0]))


def _segment(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = _finite(hypot(dx, dy))
    if length == 0:
        _fail("degenerate_segment",
              "points repeat. Expected consecutive points that differ after float conversion", "points")
    return length, (dx / length, dy / length)


def integrate_path(model, points, *, max_panel_length, max_panels,
                   exclusion_radius, minimum_speed, stagnation_tolerance,
                   minimum_forward_cosine) -> PathTiming:
    """Integrate ds/|v| along each supplied straight segment using Simpson panels.

    Positive exclusion disks are checked over complete segments. Each panel
    must certify a positive speed lower bound and follow the field to the
    caller's explicit angular tolerance. Refine externally if a panel fails.
    """
    wells, scale = _prepare(model)
    panel_size, exclusion, floor, tolerance, cosine = (
        _number(v, "invalid_setting", name) for name, v in (
            ("max_panel_length", max_panel_length), ("exclusion_radius", exclusion_radius),
            ("minimum_speed", minimum_speed), ("stagnation_tolerance", stagnation_tolerance),
            ("minimum_forward_cosine", minimum_forward_cosine)))
    if not (panel_size > 0 and exclusion > 0 and floor >= 0 and
            0 <= tolerance < 1 and 0 <= cosine < 1):
        _fail("invalid_setting",
              f"timing_controls = {panel_size}, {exclusion}, {floor}, {tolerance}, {cosine}. "
              f"Expected max_panel_length and exclusion_radius > 0 {model.length_unit}, "
              f"minimum_speed >= 0 {model.length_unit}/{model.time_unit}, stagnation_tolerance "
              f"and minimum_forward_cosine in [0, 1)", "timing_controls")
    if type(max_panels) is not int or not 1 <= max_panels <= 1000000:
        _fail("invalid_limit",
              f"max_panels = {shown(max_panels)}. Expected an integer from 1 to 1000000 panels", "max_panels")
    try:
        points = tuple(_point(point) for point in points)
    except TypeError:
        _fail("invalid_point", f"points = {shown(points)}. Expected an iterable of (x, y) pairs", "points")
    if not points:
        _fail("empty_path", "points is empty. Expected at least 1 point", "points")
    prepared, planned = [], 0
    for a, b in zip(points, points[1:]):
        length, direction = _segment(a, b)
        for well in wells:
            if _distance_to_segment(well, a, direction, length) < exclusion:
                _fail("exclusion_crossing", f"a traced segment enters the exclusion_radius {exclusion} "
                      f"{model.length_unit} disk of well {shown(well.well_id)}", "exclusion_radius")
        ratio = length / panel_size
        if ratio > max_panels - planned:
            _fail("budget_exceeded", f"a line needs more than max_panels {max_panels} panels of "
                  f"{panel_size} {model.length_unit}", "max_panels")
        count = max(1, ceil(ratio))
        planned += count
        prepared.append((a, b, count))

    def checked_velocity(point, direction=None):
        if any(hypot(point[0] - w.x, point[1] - w.y) < exclusion for w in wells):
            _fail("exclusion_crossing", f"a traced point is within exclusion_radius {exclusion} "
                  f"{model.length_unit} of a well", "exclusion_radius")
        vx, vy, speed, total = _velocity(point, wells, scale)
        if speed <= floor or speed <= tolerance * total:
            _fail("stagnation", f"pore speed {speed:g} {model.length_unit}/{model.time_unit} is not above "
                  f"minimum_speed {floor:g} or is cancelled within stagnation_tolerance", "minimum_speed")
        if direction is not None:
            forward = _sum(((vx / speed) * direction[0], (vy / speed) * direction[1]))
            if forward < cosine:
                _fail("misaligned_path", f"segment cosine {forward:g} with the field is below "
                      f"minimum_forward_cosine {cosine:g}; reduce metric_step", "minimum_forward_cosine")
        return speed

    checked_velocity(points[0])
    samples, lengths, elapsed, panels = [TimedPoint(0, *points[0])], [], 0.0, 0
    for a, b, count in prepared:
        left = a
        for index in range(1, count + 1):
            fraction = index / count
            right = b if index == count else tuple(_sum(((1-fraction)*x, fraction*y)) for x, y in zip(a, b))
            length, direction = _segment(left, right)
            middle = tuple(_sum((x/2, y/2)) for x, y in zip(left, right))
            speeds = [checked_velocity(p, direction) for p in (left, middle, right)]
            # ||Dv|| <= sum |q_i|/(2*pi*h*phi*d_i**2). For any point
            # on the panel, |v| >= |v(mid)| - Lipschitz*panel_length/2.
            bounds = []
            for well in wells:
                d = _distance_to_segment(well, left, direction, length)
                if d < exclusion:
                    _fail("exclusion_crossing", f"a panel enters the exclusion_radius {exclusion} "
                          f"{model.length_unit} disk of well {shown(well.well_id)}", "exclusion_radius")
                bounds.append(_finite(((abs(well.rate) / d) / scale) / d))
            lower = speeds[1] - _finite(_sum(bounds) * length / 2)
            if lower <= floor:
                _fail("uncertified_panel",
                      f"cannot certify speed above minimum_speed {floor:g} along a panel; "
                      f"reduce max_panel_length below {panel_size:g} {model.length_unit}", "max_panel_length")
            dt = _finite((length / 6) * _sum((1/speeds[0], 4/speeds[1], 1/speeds[2])))
            next_time = _sum((elapsed, dt))
            if dt <= 0 or next_time <= elapsed:
                _fail("nonincreasing_time",
                      f"a positive panel time in {model.time_unit} is not representable",
                      "max_panel_length")
            elapsed = next_time
            samples.append(TimedPoint(elapsed, *right))
            lengths.append(length)
            panels += 1
            left = right
    return PathTiming(tuple(samples), _sum(lengths), elapsed, panels, model.length_unit, model.time_unit)


_OUTCOMES = {"producer_reached": "arrived", "cancelled": "incomplete", "max_steps": "incomplete",
             "stagnation": "incomplete", "no_progress": "incomplete", "boundary": "terminated",
             "outside_bounds": "terminated", "source_encounter": "terminated"}


def _outcome(line):
    if type(line) is not Streamline:
        _fail("invalid_line", f"outcomes holds {shown(line)}. Expected a Streamline", "outcomes")
    if type(line.seed_index) is not int or line.seed_index < 0:
        _fail("invalid_line", f"seed_index = {shown(line.seed_index)}. Expected an integer of at least 0",
              "seed_index")
    if type(line.termination) is not str or line.termination not in _OUTCOMES:
        _fail("invalid_line",
              f"termination = {shown(line.termination)}. Expected one of {', '.join(_OUTCOMES)}",
              "termination")
    if line.termination not in ("producer_reached", "source_encounter") and line.target_id is not None:
        _fail("invalid_line", f"target_id = {shown(line.target_id)}. Expected None for termination "
              f"{line.termination}", "target_id")
    if line.termination in ("producer_reached", "source_encounter") and (
            not isinstance(line.target_id, str) or not line.target_id.strip()):
        _fail("invalid_line",
              f"target_id = {shown(line.target_id)}. Expected the reached well for termination "
              f"{line.termination}", "target_id")
    status = _OUTCOMES[line.termination]
    return SeedTermination(line.source_id, line.seed_index, status,
                           line.target_id if status == "arrived" else None)


def seed_outcomes(lines: Iterable[Streamline]) -> tuple[SeedTermination, ...]:
    """Map tracer terminations to allocation outcomes, one per traced seed.

    producer_reached -> arrived; cancelled/max_steps/stagnation/no_progress ->
    incomplete; boundary/outside_bounds/source_encounter -> terminated.
    """
    try:
        lines = tuple(lines)
    except TypeError:
        _fail("invalid_line", f"lines = {shown(lines)}. Expected an iterable of Streamline", "lines")
    return _each(lines, "outcomes", _outcome)


def time_streamline(model, line, *, path_id, **integration_settings) -> TimedSweepLine:
    """Explicit adapter from a tracer line to front samples and seed outcome.

    Outcomes follow seed_outcomes; arrival and encounter targets must match
    declared well signs in the model.
    """
    _prepare(model)
    outcome = _outcome(line)
    if not isinstance(path_id, str) or not path_id.strip():
        _fail("invalid_identity", f"path_id = {shown(path_id)}. Expected a nonblank string", "path_id")
    by_id = {well.well_id: well for well in model.wells}
    if line.source_id not in by_id or by_id[line.source_id].rate <= 0:
        _fail("invalid_line", f"source_id = {shown(line.source_id)}. Expected a declared positive-rate well",
              "source_id")
    if line.termination == "producer_reached" and (
            line.target_id not in by_id or by_id[line.target_id].rate >= 0):
        _fail("invalid_line", f"target_id = {shown(line.target_id)}. Expected a declared negative-rate well",
              "target_id")
    if line.termination == "source_encounter" and (
            line.target_id not in by_id or by_id[line.target_id].rate <= 0):
        _fail("invalid_line", f"target_id = {shown(line.target_id)}. Expected a well with a positive rate",
              "target_id")
    timing = integrate_path(model, line.points, **integration_settings)
    path = TimedPath(path_id, timing.samples, outcome.status, outcome.producer_id)
    return TimedSweepLine(path, outcome, timing)
