"""Homogeneous SPD anisotropy via an area-preserving affine Darcy transform.

Tracing controls are explicit metric-frame lengths, not physical circles/steps.
No anisotropic transit, fronts or allocation; see specs/pattern-anisotropy.md.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass, field
from math import fsum, hypot, isfinite, sqrt

from .streamlines import RadialWell, Streamline, StreamlineResult, trace_streamlines


class AnisotropyError(PetroMethodsError):
    """Invalid tensor, coordinates or unrepresentable field, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise AnisotropyError(code, message)


def _number(value):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail("invalid_number", "expected finite Python int or float, excluding bool")
        return float(value)
    except OverflowError:
        _fail("invalid_number", "number exceeds float range")


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "affine arithmetic exceeds float range")
    return value


def _sum(values):
    try:
        return _finite(fsum(_finite(v) for v in values))
    except OverflowError:
        _fail("nonfinite_result", "sum exceeds float range")


def _point(value):
    try:
        point = tuple(value)
    except TypeError:
        _fail("invalid_point", "expected coordinate pair")
    if len(point) != 2:
        _fail("invalid_point", "expected coordinate pair")
    return tuple(_number(v) for v in point)


@dataclass(frozen=True)
class PermeabilityTensor:
    xx: float
    xy: float
    yy: float
    tensor_unit: str = field(kw_only=True)
    _affine: tuple[float, float, float] = field(init=False, repr=False)

    def __post_init__(self):
        if self.tensor_unit != "relative":
            _fail("invalid_tensor_unit", "supply a dimensionless relative permeability tensor")
        xx, xy, yy = (_number(v) for v in (self.xx, self.xy, self.yy))
        if xx <= 0 or yy <= 0:
            _fail("not_spd", "positive diagonal and determinant required")
        scale = max(xx, abs(xy), yy)
        a, b, c = xx/scale, xy/scale, yy/scale
        if a == 0 or c == 0:
            _fail("unrepresentable_tensor", "tensor ratios underflow")
        root = sqrt(a)
        lower = b/root
        remainder = c - lower*lower
        if remainder <= 0:
            _fail("not_spd", "tensor is not positive definite at float precision")
        root_det = root*sqrt(remainder)
        if not isfinite(root_det) or root_det <= 0:
            _fail("unrepresentable_tensor", "tensor determinant is not representable")
        normalizer = sqrt(root_det)
        affine = (root/normalizer, lower/normalizer, sqrt(remainder)/normalizer)
        if not all(isfinite(v) for v in affine) or affine[0] <= 0 or affine[2] <= 0:
            _fail("unrepresentable_tensor", "normalized affine map is not representable")
        for name, value in (("xx", xx), ("xy", xy), ("yy", yy)):
            object.__setattr__(self, name, value)
        object.__setattr__(self, "_affine", affine)

    @property
    def affine(self):
        """A with A*A^T = K/sqrt(det K), lower triangular, det(A)=1."""
        a, b, c = self._affine
        return ((a, 0.0), (b, c))

    def to_metric(self, point, *, origin):
        x, y = _point(point)
        ox, oy = _point(origin)
        a, b, c = self._affine
        u = _finite((x-ox)/a)
        return u, _finite(_sum((y-oy, -b*u))/c)

    def to_physical(self, point, *, origin):
        u, v = _point(point)
        ox, oy = _point(origin)
        a, b, c = self._affine
        return _sum((ox, a*u)), _sum((oy, b*u, c*v))


def _tensor(value):
    if type(value) is not PermeabilityTensor:
        _fail("invalid_tensor", "expected PermeabilityTensor")


def _wells(values):
    try:
        values = tuple(values)
    except TypeError:
        _fail("invalid_well", "expected iterable of RadialWell")
    if any(type(value) is not RadialWell for value in values):
        _fail("invalid_well", "expected RadialWell")
    if len({w.well_id for w in values}) != len(values):
        _fail("duplicate_well", "well identities must be unique")
    return tuple(sorted(values, key=lambda w: w.well_id))


def radial_field(wells, point, *, tensor) -> tuple[float, float]:
    """Unscaled field F=sum q_i*d_i/(sqrt(det K)*d_i^T*K^-1*d_i).

    Units are rate/length; physical Darcy flux is F/(2*pi*h), requiring h
    and coherent volumetric units. This API does not return pore speed or time.
    """
    _tensor(tensor)
    x, y = _point(point)
    xs, ys = [], []
    a, b, c = tensor._affine
    for well in _wells(wells):
        if well.rate == 0:
            continue
        dx, dy = _finite(x-well.x), _finite(y-well.y)
        u, v = tensor.to_metric((dx, dy), origin=(0, 0))
        radius = _finite(hypot(u, v))
        if radius == 0:
            _fail("singularity", "active well center has no finite field")
        weight = _finite(well.rate/radius)
        fu, fv = _finite(weight*(u/radius)), _finite(weight*(v/radius))
        xs.append(_finite(a*fu))
        ys.append(_sum((b*fu, c*fv)))
    return _sum(xs), _sum(ys)


@dataclass(frozen=True)
class AnisotropicTrace:
    metric_result: StreamlineResult
    physical_lines: tuple[Streamline, ...]
    tensor: PermeabilityTensor
    origin: tuple[float, float]


def trace_anisotropic(wells, *, tensor, origin, coordinate_space, length_unit,
                      rate_unit, rate_basis, metric_bounds, seed_count,
                      metric_seed_radius, metric_step, metric_stop_radius,
                      max_steps, cancellation_tolerance, cancel=None) -> AnisotropicTrace:
    """Trace in affine metric coordinates, then map every line to physical x/y.

    Metric circles map to physical ellipses; metric rectangles map to
    parallelograms. Capture, seeds and Euler step are explicitly metric controls.
    """
    _tensor(tensor)
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space", "coordinates must already be projected")
    if rate_basis != "reservoir":
        _fail("invalid_rate_basis", "use net rates at common reservoir conditions")
    origin = _point(origin)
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
    return AnisotropicTrace(result, physical, tensor, origin)
