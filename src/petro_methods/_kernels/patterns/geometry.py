"""Planar pattern geometry; no projection, geodesy or SQL parity.

Public contract and analytic examples: specs/pattern-geometry.md.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from math import fsum, hypot, isfinite


class GeometryError(PetroMethodsError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise GeometryError(code, message)


def _label(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "identity and role must be nonblank strings")


@dataclass(frozen=True)
class ProjectedMember:
    member_id: str
    role: str
    x: float
    y: float

    def __post_init__(self):
        _label(self.member_id)
        _label(self.role)
        for value in (self.x, self.y):
            try:
                valid = type(value) in (int, float) and isfinite(value)
            except OverflowError:
                valid = False
            if not valid:
                _fail("invalid_coordinate", "x and y must be finite Python numbers, excluding bool")
        object.__setattr__(self, "x", float(self.x))
        object.__setattr__(self, "y", float(self.y))


@dataclass(frozen=True)
class MemberDistance:
    member_id: str
    distance: float


@dataclass(frozen=True)
class PlanarGeometry:
    contour: tuple[tuple[float, float], ...]
    area: float
    center_id: str
    distances: tuple[MemberDistance, ...]
    length_unit: str
    area_unit: str


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "geometry exceeds floating point range")
    return value


def _cross(o, a, b):
    return _finite((a[0] - o[0]) * (b[1] - o[1]) -
                   (a[1] - o[1]) * (b[0] - o[0]))


def _hull(points):
    points = sorted(set(points))
    if len(points) < 2:
        return tuple(points)
    lower, upper = [], []
    for chain, ordered in ((lower, points), (upper, reversed(points))):
        for point in ordered:
            while len(chain) >= 2 and _cross(chain[-2], chain[-1], point) <= 0:
                chain.pop()
            chain.append(point)
    hull = tuple(lower[:-1] + upper[:-1])
    return hull + hull[:1] if len(hull) >= 3 else hull


def planar_geometry(members, *, coordinate_space, length_unit, center_role) -> PlanarGeometry:
    """Convex contour, area and distances from the unique explicit center role.

    ``coordinate_space='projected'`` asserts caller-supplied planar coordinates
    in one common projection; ``length_unit`` is m, km or ft. No conversion is applied.
    A polygon ring is closed, counterclockwise, starting at the smallest (x,y).
    One point or a collinear segment has an unclosed contour and zero area.
    """
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space", "supply already projected coordinates")
    if length_unit not in ("m", "km", "ft"):
        _fail("invalid_unit", "choose m, km or ft for every input coordinate")
    _label(center_role)
    try:
        rows = tuple(members)
    except TypeError:
        _fail("invalid_member", "expected iterable of ProjectedMember")
    if any(type(row) is not ProjectedMember for row in rows):
        _fail("invalid_member", "expected ProjectedMember")
    if len({row.member_id for row in rows}) != len(rows):
        _fail("duplicate_member", "member identities must be unique")
    centers = [row for row in rows if row.role == center_role]
    if len(centers) != 1:
        _fail("ambiguous_center", "center_role must match exactly one member")
    center = centers[0]
    contour = _hull((row.x, row.y) for row in rows)
    area = 0.0
    if len(contour) >= 4:
        # Triangles about the first vertex avoid subtracting large map offsets.
        origin = contour[0]
        try:
            area = _finite(fsum(_cross(origin, a, b) / 2
                                for a, b in zip(contour[1:-2], contour[2:-1])))
        except OverflowError:
            _fail("nonfinite_result", "area exceeds floating point range")
    distances = tuple(MemberDistance(row.member_id,
                                    _finite(hypot(row.x - center.x, row.y - center.y)))
                      for row in sorted(rows, key=lambda row: row.member_id))
    return PlanarGeometry(contour, area, center.member_id, distances, length_unit, f"{length_unit}2")
