"""Local WGS84 pattern hulls through an explicit, injectable geodesic backend.

No optional package is imported until GeographicLibBackend is constructed.
Contract and sources: specs/pattern-geodesic.md.
"""
from ..._errors import PetroMethodsError
from ..._validation import _pairs
from dataclasses import dataclass
from importlib import import_module
from math import atanh, isfinite, pi, radians, sin, sqrt

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
MAX_ABS_LATITUDE = 80.0
MAX_LOCAL_SPAN = 2.0
_E2 = WGS84_F * (2-WGS84_F)
_E = sqrt(_E2)
HEMISPHERE_M2 = pi*WGS84_A**2*(1+(1-_E2)*atanh(_E)/_E)


class GeodesicError(PetroMethodsError):
    """Invalid domain, backend or result, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise GeodesicError(code, message)


def _number(value, code):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail(code, "expected finite Python int or float, excluding bool")
        return float(value)
    except OverflowError:
        _fail(code, "number exceeds float range")


def _label(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "identity and role must be nonblank strings")


@dataclass(frozen=True)
class GeographicMember:
    member_id: str
    role: str
    latitude: float
    longitude: float

    def __post_init__(self):
        _label(self.member_id)
        _label(self.role)
        lat, lon = (_number(v, "invalid_coordinate") for v in (self.latitude, self.longitude))
        if not -90 <= lat <= 90 or not -180 <= lon <= 180:
            _fail("invalid_coordinate", "latitude/longitude require degrees in [-90,90]/[-180,180]")
        object.__setattr__(self, "latitude", lat)
        object.__setattr__(self, "longitude", -180.0 if lon == 180 else lon)


@dataclass(frozen=True)
class InverseGeodesic:
    distance_m: float
    initial_azimuth_deg: float


class GeographicLibBackend:
    """Lazy, optional pure-Python GeographicLib adapter on its WGS84 ellipsoid."""

    a = WGS84_A
    f = WGS84_F

    def __init__(self):
        try:
            package = import_module("geographiclib")
            geodesic = import_module("geographiclib.geodesic")
        except ModuleNotFoundError as error:
            if error.name == "geographiclib" or (error.name or "").startswith("geographiclib."):
                _fail("optional_backend_missing", "install geographiclib separately or inject a WGS84 backend")
            raise
        self._geodesic = geodesic.Geodesic.WGS84
        self.name = f"GeographicLib {package.__version__}"
        if self._geodesic.a != WGS84_A or self._geodesic.f != WGS84_F:
            _fail("invalid_backend", "adapter requires the WGS84 ellipsoid")

    def inverse(self, lat1, lon1, lat2, lon2):
        coordinates = (_number(value, "invalid_coordinate") for value in (lat1, lon1, lat2, lon2))
        result = self._geodesic.Inverse(*coordinates)
        return InverseGeodesic(result["s12"], result["azi1"])

    def polygon_area(self, vertices):
        polygon = self._geodesic.Polygon()
        for lat, lon in _pairs(vertices, "vertices"):
            polygon.AddPoint(_number(lat, "invalid_coordinate"), _number(lon, "invalid_coordinate"))
        return polygon.Compute(reverse=False, sign=True)[2]


@dataclass(frozen=True)
class GeodesicDistance:
    member_id: str
    distance_m: float


@dataclass(frozen=True)
class GeodesicGeometry:
    contour: tuple[tuple[float, float], ...]
    area_m2: float
    center_id: str
    distances: tuple[GeodesicDistance, ...]
    unwrap_start: float
    backend_name: str
    datum: str = "WGS84"
    angular_unit: str = "degree"
    length_unit: str = "m"
    area_unit: str = "m2"


def _backend(backend):
    if (getattr(backend, "a", None) != WGS84_A or getattr(backend, "f", None) != WGS84_F or
            not isinstance(getattr(backend, "name", None), str) or not backend.name.strip() or
            not callable(getattr(backend, "inverse", None)) or
            not callable(getattr(backend, "polygon_area", None))):
        _fail("invalid_backend", "backend must explicitly implement the documented WGS84 protocol")


def _inverse(backend, p, q):
    try:
        result = backend.inverse(p[1], p[0], q[1], q[0])  # chart (lon,lat) -> API (lat,lon)
    except Exception as error:
        raise GeodesicError("backend_failure", "inverse geodesic failed") from error
    if type(result) is not InverseGeodesic:
        _fail("invalid_backend_result", "inverse must return InverseGeodesic")
    distance = _number(result.distance_m, "invalid_backend_result")
    azimuth = _number(result.initial_azimuth_deg, "invalid_backend_result")
    if distance < 0 or not -180 <= azimuth <= 180:
        _fail("invalid_backend_result", "require distance >= 0 and initial azimuth in [-180,180]")
    return InverseGeodesic(distance, azimuth)


def _orientation(backend, origin, a, b):
    aa = _inverse(backend, origin, a).initial_azimuth_deg
    ab = _inverse(backend, origin, b).initial_azimuth_deg
    difference = (aa-ab+180) % 360-180
    if difference == 0 or abs(difference) == 180:
        return 0.0
    return sin(radians(difference))


def _local_points(rows):
    lons = sorted({row.longitude for row in rows})
    if len(lons) == 1:
        start = lons[0]
    else:
        gaps = [(lons[(i+1) % len(lons)] + (360 if i == len(lons)-1 else 0) - lon, i)
                for i, lon in enumerate(lons)]
        largest = max(gap for gap, _ in gaps)
        winners = [i for gap, i in gaps if gap == largest]
        if len(winners) != 1:
            _fail("ambiguous_unwrap", "no unique largest longitude gap")
        start = lons[(winners[0]+1) % len(lons)]
    points = tuple((row.longitude + (360 if row.longitude < start else 0), row.latitude) for row in rows)
    if (any(abs(p[1]) > MAX_ABS_LATITUDE for p in points) or
            max(p[0] for p in points)-min(p[0] for p in points) > MAX_LOCAL_SPAN or
            max(p[1] for p in points)-min(p[1] for p in points) > MAX_LOCAL_SPAN):
        _fail("nonlocal_pattern", "require |latitude| <= 80 and local spans <= 2 degrees")
    return points, start


def _hull(points, backend):
    points = sorted(set(points))
    if len(points) <= 1:
        return tuple(points)
    lower, upper = [], []
    for chain, ordered in ((lower, points), (upper, reversed(points))):
        for point in ordered:
            while len(chain) >= 2 and _orientation(backend, chain[-2], chain[-1], point) <= 0:
                chain.pop()
            chain.append(point)
    return tuple(lower[:-1]+upper[:-1])


def geodesic_geometry(members, *, backend, center_role, datum, angular_unit) -> GeodesicGeometry:
    """Local WGS84 geodesic hull/area and distances to a unique explicit role.

    Input and output pairs use (latitude, longitude) in degrees. Contour longitudes
    are unwrapped locally and can exceed 180. Poles/global patterns are rejected.
    """
    if datum != "WGS84" or angular_unit != "degree":
        _fail("invalid_reference", "require WGS84 and degree explicitly")
    _backend(backend)
    _label(center_role)
    try:
        rows = tuple(members)
    except TypeError:
        _fail("invalid_member", "expected iterable of GeographicMember")
    if any(type(row) is not GeographicMember for row in rows):
        _fail("invalid_member", "expected GeographicMember")
    if len({row.member_id for row in rows}) != len(rows):
        _fail("duplicate_member", "member identities must be unique")
    centers = [row for row in rows if row.role == center_role]
    if len(centers) != 1:
        _fail("ambiguous_center", "center_role must select exactly one member")
    points, start = _local_points(rows)
    hull = _hull(points, backend)
    vertices = tuple((lat, lon) for lon, lat in hull)
    area = 0.0
    if len(vertices) >= 3:
        try:
            area = backend.polygon_area(vertices)
        except Exception as error:
            raise GeodesicError("backend_failure", "polygon area failed") from error
        area = _number(area, "invalid_backend_result")
        if not 0 <= area < HEMISPHERE_M2:
            _fail("invalid_backend_result", "area must be signed CCW positive and below a hemisphere")
        contour = vertices+vertices[:1]
    else:
        contour = vertices
    center = centers[0]
    origin = (center.longitude, center.latitude)
    distances = tuple(GeodesicDistance(row.member_id, _inverse(backend, origin,
                                                               (row.longitude, row.latitude)).distance_m)
                      for row in sorted(rows, key=lambda row: row.member_id))
    return GeodesicGeometry(contour, area, center.member_id, distances, start, backend.name)
