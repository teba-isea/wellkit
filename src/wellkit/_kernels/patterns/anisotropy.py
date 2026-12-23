"""Homogeneous SPD anisotropy via an area-preserving affine Darcy transform.

Tracing controls are explicit metric-frame lengths, not physical circles/steps.
No anisotropic transit, fronts or allocation; see specs/pattern-anisotropy.md.
"""
from ..._errors import WellkitError
from ..._validation import shown
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from math import fsum, hypot, isfinite, sqrt

from .streamlines import RadialWell, Streamline, StreamlineResult, trace_streamlines


class AnisotropyError(WellkitError):
    """Invalid tensor, coordinates or unrepresentable field, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise AnisotropyError(code, message, field)


def _number(value, name):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail("invalid_number", f"{name} = {shown(value)}. Expected a finite int or float", name)
        return float(value)
    except OverflowError:
        _fail("invalid_number", f"{name} = {shown(value)}. Expected a number within float range", name)


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "affine arithmetic exceeds float range", "tensor")
    return value


def _sum(values):
    try:
        return _finite(fsum(_finite(v) for v in values))
    except OverflowError:
        _fail("nonfinite_result", "affine sum exceeds float range", "tensor")


def _point(value, name):
    try:
        point = tuple(value)
    except TypeError:
        _fail("invalid_point", f"{name} = {shown(value)}. Expected an (x, y) pair", name)
    if len(point) != 2:
        _fail("invalid_point", f"{name} = {len(point)} values. Expected an (x, y) pair", name)
    return tuple(_number(v, name) for v in point)


@dataclass(frozen=True)
class PermeabilityTensor:
    xx: float
    xy: float
    yy: float
    tensor_unit: str = field(kw_only=True)
    _affine: tuple[float, float, float] = field(init=False, repr=False)

    def __post_init__(self):
        if self.tensor_unit != "relative":
            _fail("invalid_tensor_unit",
                  f"tensor_unit = {shown(self.tensor_unit)}. Expected 'relative' (dimensionless)",
                  "tensor_unit")
        xx, xy, yy = (_number(getattr(self, name), name) for name in ("xx", "xy", "yy"))
        if xx <= 0 or yy <= 0:
            _fail("not_spd", f"xx and yy = {xx} and {yy}. Expected above 0", "tensor")
        scale = max(xx, abs(xy), yy)
        a, b, c = xx/scale, xy/scale, yy/scale
        if a == 0 or c == 0:
            _fail("unrepresentable_tensor",
                  f"tensor ratios underflow for xx={xx}, xy={xy}, yy={yy}", "tensor")
        root = sqrt(a)
        lower = b/root
        remainder = c - lower*lower
        if remainder <= 0:
            _fail("not_spd", f"tensor = xx {xx}, xy {xy}, yy {yy}. Expected a determinant above 0 at float "
                  f"precision",
                  "tensor")
        root_det = root*sqrt(remainder)
        if not isfinite(root_det) or root_det <= 0:
            _fail("unrepresentable_tensor", f"determinant of xx={xx}, xy={xy}, yy={yy} is not representable",
                  "tensor")
        normalizer = sqrt(root_det)
        affine = (root/normalizer, lower/normalizer, sqrt(remainder)/normalizer)
        if not all(isfinite(v) for v in affine) or affine[0] <= 0 or affine[2] <= 0:
            _fail("unrepresentable_tensor", f"affine map of xx={xx}, xy={xy}, yy={yy} is not representable",
                  "tensor")
        for name, value in (("xx", xx), ("xy", xy), ("yy", yy)):
            object.__setattr__(self, name, value)
        object.__setattr__(self, "_affine", affine)

    @property
    def affine(self):
        """A with A*A^T = K/sqrt(det K), lower triangular, det(A)=1."""
        a, b, c = self._affine
        return ((a, 0.0), (b, c))

    def to_metric(self, point: Iterable[float], *, origin: Iterable[float]) -> tuple[float, float]:
        x, y = _point(point, "point")
        ox, oy = _point(origin, "origin")
        a, b, c = self._affine
        u = _finite((x-ox)/a)
        return u, _finite(_sum((y-oy, -b*u))/c)

    def to_physical(self, point: Iterable[float], *, origin: Iterable[float]) -> tuple[float, float]:
        u, v = _point(point, "point")
        ox, oy = _point(origin, "origin")
        a, b, c = self._affine
        return _sum((ox, a*u)), _sum((oy, b*u, c*v))


def _tensor(value):
    if type(value) is not PermeabilityTensor:
        _fail("invalid_tensor", f"tensor = {shown(value)}. Expected a PermeabilityTensor", "tensor")


def _wells(values):
    try:
        values = tuple(values)
    except TypeError:
        _fail("invalid_well", f"wells = {shown(values)}. Expected an iterable of RadialWell", "wells")
    if any(type(value) is not RadialWell for value in values):
        _fail("invalid_well", "wells holds another kind of item. Expected RadialWell records", "wells")
    if len({w.well_id for w in values}) != len(values):
        _fail("duplicate_well", "well_id repeats in wells. Expected unique values", "wells")
    return tuple(sorted(values, key=lambda w: w.well_id))


def radial_field(wells, point, *, tensor) -> tuple[float, float]:
    """Unscaled field F=sum q_i*d_i/(sqrt(det K)*d_i^T*K^-1*d_i).

    Units are rate/length; physical Darcy flux is F/(2*pi*h), requiring h
    and coherent volumetric units. This API does not return pore speed or time.
    """
    _tensor(tensor)
    x, y = _point(point, "point")
    xs, ys = [], []
    a, b, c = tensor._affine
    for well in _wells(wells):
        if well.rate == 0:
            continue
        dx, dy = _finite(x-well.x), _finite(y-well.y)
        u, v = tensor.to_metric((dx, dy), origin=(0, 0))
        radius = _finite(hypot(u, v))
        if radius == 0:
            _fail("singularity",
                  f"point is at the center of well {shown(well.well_id)}. Expected a point away "
                  f"from every well", "point")
        weight = _finite(well.rate/radius)
        fu, fv = _finite(weight*(u/radius)), _finite(weight*(v/radius))
        xs.append(_finite(a*fu))
        ys.append(_sum((b*fu, c*fv)))
    return _sum(xs), _sum(ys)


@dataclass(frozen=True)
class StreamlineTrace:
    metric_result: StreamlineResult
    physical_lines: tuple[Streamline, ...]
    tensor: PermeabilityTensor
    origin: tuple[float, float]


def trace_anisotropic(wells: Iterable[RadialWell], *, tensor: PermeabilityTensor,
                      origin: Iterable[float], coordinate_space: str, length_unit: str,
                      rate_unit: str, rate_basis: str, metric_bounds: Iterable[float],
                      seed_count: int, metric_seed_radius: float, metric_step: float,
                      metric_stop_radius: float, max_steps: int, cancellation_tolerance: float,
                      cancel: Callable[[], bool] | None = None) -> StreamlineTrace:
    """Trace in affine metric coordinates, then map every line to physical x/y.

    Metric circles map to physical ellipses; metric rectangles map to
    parallelograms. Capture, seeds and Euler step are explicitly metric controls.
    """
    _tensor(tensor)
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space",
              f"coordinate_space = {shown(coordinate_space)}. Expected 'projected'", "coordinate_space")
    if rate_basis != "reservoir":
        _fail("invalid_rate_basis", f"rate_basis = {shown(rate_basis)}. Expected 'reservoir'", "rate_basis")
    origin = _point(origin, "origin")
    wells = _wells(wells)
    transformed = tuple(RadialWell(w.well_id, *tensor.to_metric((w.x, w.y), origin=origin), w.rate)
                        for w in wells)
    result = trace_streamlines(transformed, coordinate_space="projected", length_unit=length_unit,
                               rate_unit=rate_unit, bounds=metric_bounds, seed_count=seed_count,
                               seed_radius=metric_seed_radius, step=metric_step,
                               stop_radius=metric_stop_radius, max_steps=max_steps,
                               cancellation_tolerance=cancellation_tolerance, cancel=cancel)
    physical = tuple(Streamline(line.source_id, line.seed_index,
                                tuple(tensor.to_physical(p, origin=origin) for p in line.points),
                                line.termination, line.target_id, line.steps) for line in result.lines)
    return StreamlineTrace(result, physical, tensor, origin)
