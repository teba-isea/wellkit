"""Planar pattern geometry; no projection, geodesy or SQL parity.

Public contract and analytic examples: specs/pattern-geometry.md.
"""
from ..._errors import WellkitError
from ..._validation import shown
from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, hypot, isfinite


class GeometryError(WellkitError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise GeometryError(code, message, field)


def _label(value, name):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", f"{name} = {shown(value)}. Expected a nonblank string", name)


@dataclass(frozen=True)
class ProjectedMember:
    member_id: str
    role: str
    x: float
    y: float

    def __post_init__(self):
        _label(self.member_id, "member_id")
        _label(self.role, "role")
        for name, value in (("x", self.x), ("y", self.y)):
            try:
                valid = type(value) in (int, float) and isfinite(value)
            except OverflowError:
                valid = False
            if not valid:
                _fail("invalid_coordinate", f"{name} = {shown(value)}. Expected a finite int or float", name)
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
        _fail("nonfinite_result", "geometry of these members exceeds floating point range", "members")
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


def planar_geometry(members: Iterable[ProjectedMember], *, coordinate_space: str, length_unit: str,
                    center_role: str) -> PlanarGeometry:
    """Convex contour, area and distances from the unique explicit center role.

    ``coordinate_space='projected'`` asserts caller-supplied planar coordinates
    in one common projection; ``length_unit`` is m, km or ft. No conversion is applied.
    A polygon ring is closed, counterclockwise, starting at the smallest (x,y).
    One point or a collinear segment has an unclosed contour and zero area.
    """
    if coordinate_space != "projected":
        _fail("invalid_coordinate_space",
              f"coordinate_space = {shown(coordinate_space)}. Expected 'projected'", "coordinate_space")
    if length_unit not in ("m", "km", "ft"):
        _fail("invalid_unit", f"length_unit = {shown(length_unit)}. Expected m, km or ft", "length_unit")
    _label(center_role, "center_role")
    try:
        rows = tuple(members)
    except TypeError:
        _fail("invalid_member", f"members = {shown(members)}. Expected an iterable", "members")
    if any(type(row) is not ProjectedMember for row in rows):
        _fail("invalid_member",
              "members holds another kind of item. Expected ProjectedMember records", "members")
    if len({row.member_id for row in rows}) != len(rows):
        _fail("duplicate_member", "member_id repeats in members. Expected unique values", "members")
    centers = [row for row in rows if row.role == center_role]
    if len(centers) != 1:
        _fail("ambiguous_center",
              f"center_role = {shown(center_role)} matches {len(centers)} members. Expected "
              f"exactly 1", "center_role")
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
            _fail("nonfinite_result", f"area in {length_unit}2 exceeds floating point range", "members")
    distances = tuple(MemberDistance(row.member_id,
                                    _finite(hypot(row.x - center.x, row.y - center.y)))
                      for row in sorted(rows, key=lambda row: row.member_id))
    return PlanarGeometry(contour, area, center.member_id, distances, length_unit, f"{length_unit}2")
