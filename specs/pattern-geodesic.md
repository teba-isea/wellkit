# Local WGS84 geometry with an optional backend

## Status and scope

«Pattern geometry: contours, areas and distances» is **complete within the
declared local domain**, as a geodesic alternative to the planar core.
WGS84, explicit latitude/longitude order, degrees and a single center per role
are required. The planar core and other APIs are not changed. No SQL parity,
general reprojection, field data precision or global behavior is attributed.

Primary sources consulted:

- [Karney, Algorithms for geodesics, arXiv:1109.4448v2](https://arxiv.org/abs/1109.4448v2):
  basis of the direct/inverse ellipsoidal engine and its integral magnitudes.
- [Geodesics on an ellipsoid, GeographicLib](https://geographiclib.sourceforge.io/html/python/geodesics.html):
  geodesic problems, near-antipodal azimuth ambiguity and geodesic area.
- [Official Python API](https://geographiclib.sourceforge.io/html/python/code.html):
  WGS84, Inverse and Polygon/AddPoint/Compute; parameters a=6378137 m and
  f=1/298.257223563; output distance in m and area in m².

Karney algorithms are not reimplemented. The backend is injectable; by default it is GeographicLib.
The optional adapter uses GeographicLib pure Python, tested with version **2.1**;
it is the `geodesy` extra, not a required dependency, and no library code is copied. Its absence does not
prevent importing or using the base package.

## Local domain and antimeridian

Coordinates of **all members** must satisfy:

- |latitude| <=80 degrees. Poles and proximity above the limit are rejected.
- Latitude range <=2 degrees and unwrapped longitude range <=2 degrees.
- A single longitude cut through the largest circular gap between distinct values.

They are conservative contract limits, not parameters to widen silently.
Public constants MAX_ABS_LATITUDE=80 and MAX_LOCAL_SPAN=2. A local pattern near
the antimeridian is valid; a nearly antipodal, global, polar pattern or one that
might enclose a hemisphere is not accepted. Limits are checked before contour and
area. No global interior or orientation for the rest of Earth is decided.
Geodesic edges may curve outside the vertex rectangle, but the small domain far
from the poles avoids global ambiguity.

Input longitudes in [-180,180]; +180 is canonicalized to -180. Unique values are
sorted and all circular gaps computed, including the closing one. The cut is after
the largest gap; if there is a tie, it is rejected with ambiguous_unwrap. Values
below the interval start receive +360. Thus 179.5/-179.5 are represented as
179.5/180.5, without turning a short segment into a 359-degree one.
Interval start remains in [-180,180) and is independent of input order.

## Inputs

```python
from wellkit.patterns import (
    GeographicMember, GeographicLibBackend, geodesic_geometry,
)

backend = GeographicLibBackend()  # requires the optional "geodesy" extra
members = [GeographicMember("I", "injector", 0, 179.5),
           GeographicMember("E", "producer", 0, -179.5),
           GeographicMember("N", "producer", 1, 179.5)]
result = geodesic_geometry(members, backend=backend, center_role="injector",
                           datum="WGS84", angular_unit="degree")
assert result.area_m2 > 0
assert result.length_unit == "m"
```

GeographicMember(member_id,role,latitude,longitude) is immutable.
Identity/role are non-empty, non-whitespace-only strings, kept literally.
Finite Python int/float coordinates without bool; numeric strings, NaN, infinities
or coordinates outside [-90,90]/[-180,180] are not accepted. They are converted
to float. There is no x/y or conversion from meters, radians or a projection.
Order of all public pairs, including vertices, is **(latitude,longitude)**.

geodesic_geometry requires named center_role, datum and angular_unit (backend is
optional: None builds GeographicLibBackend),
without defaults. datum must be WGS84 and angular_unit degree. It copies the
member iterable, requires unique identities and exactly one member with the center
role. Empty input or absent/multiple role fails. It does not infer center by
symbols, frequency, name or centroid. It computes distances from center to all
members, including itself; coincidences of distinct identities are valid.

## Contour and geodesic degeneration

Distinct coordinates are sorted by (unwrapped longitude,latitude) to build
lower/upper chains. Instead of a degree cross product, ellipsoidal orientation is
used: for origin o and points a/b, the backend solves initial azimuths aa/ab of
short geodesics o->a and o->b. The sign of sin(aa-ab) defines left/right turn.
Exact 0 and 180 degree differences are treated as collinear. Non-positive turns
are removed from each chain.

In this local domain short geodesics and longitudinal order give a deterministic
local hull. It is not a hull of a planar lat/lon drawing: three points at equal
latitude away from the equator are generally **not** geodesically collinear, due
to edge curvature; the test keeps their triangle. It is not a solution for global
hulls, spherical polar geometry, unions, holes or user-supplied self-intersecting
rings.

A distinct point gives a length-one contour and zero area. Two endpoints or a
geodesically collinear set give an unclosed segment and zero area; exact checked
examples: equator and meridian. Three or more vertices give a closed ring with the
first repeated once, counterclockwise orientation and start at the smallest
(unwrapped longitude,latitude) pair. Edges are shortest WGS84 geodesics, not
parallel arcs or straight map segments.

The backend computes CCW signed area of vertices without repeating closure.
A finite non-negative result strictly less than the area of a WGS84 hemisphere is
required. No abs is applied to a wrong orientation nor is the complementary
surface used. The hemispheric limit is computed by the analytic ellipsoid area
formula and compared with engine area0; it does not replace previous local limits.
Distances are direct inverse geodesics center–member, not four lat/lon segments or
Euclidean distances.

GeodesicGeometry delivers contour, area_m2, center_id, distances ordered by
member_id (GeodesicDistance with distance_m), unwrap_start, backend_name and
explicit units. Contour keeps **unwrapped** longitudes, which may exceed 180.
They must not be normalized separately when drawing without respecting the cut.
There is no persistent state or input modification.

## Backend protocol and optional adapter

An injected backend declares a=WGS84_A, f=WGS84_F and non-empty name, and implements:

- inverse(lat1,lon1,lat2,lon2) -> InverseGeodesic(distance_m,initial_azimuth_deg).
  Finite non-negative distance; finite initial azimuth in [-180,180] degrees, with
  geodesic convention from north clockwise. It must admit unwrapped longitudes.
- polygon_area(vertices_lat_lon) -> CCW signed area in m² of geodesic edges.
  The iterable does not repeat the first vertex. The backend closes the polygon.

Metadata, methods and results are validated, but it cannot be audited from them
whether an external backend really implements WGS84 or honestly declares units.
It is an explicit caller trust boundary. The base test stub only validates the
protocol; it is not used as geodesic evidence.

GeographicLibBackend imports geographiclib and geographiclib.geodesic only when
constructed. It uses Geodesic.WGS84.Inverse and Polygon with AddPoint and
Compute(reverse=False,sign=True). Version/name remain visible in backend_name.
If not installed, it raises GeodesicError with optional_backend_missing and a clear
instruction, `pip install "wellkit[geodesy]"`, or to pass another backend. There is no
automatic installation, spherical fallback or package dependency change.
A broken installation missing another module is not hidden as optional absence.

The adapter inverse API can solve a global engine pair, and is compared with the
official near-antipodal example (-41.32,174.81)/(40.96,-5.50), distance
19959679.26735382 m. That verifies the adapter; it does **not** widen the domain of
geodesic_geometry, which rejects that same pair as a non-local pattern.

## Synthetic cases and acceptance

Synthetic fixture specs/cases/pattern-geodesic.json: one-degree square from
(0,0) to (1,1). Analytic equatorial distance a*pi/180=111319.49079327357 m.
Reference area 12308778361.469452 m², computed with GeographicLib 2.1; it is
labeled backend reference, **not** independent oracle.

There is an additional area comparison: over each geodesic edge sampled by the
engine, an analytic surface density independent of the Polygon accumulator is
integrated. With e²=f(2-f), u=sin(phi), the latitude antiderivative is:

```
S(phi)=a²*(1-e²)/2 * (u/(1-e²*u²) + atanh(e*u)/e)
Area_CCW = -integral_boundary S(phi) dlongitude
```

The form comes from the ellipsoidal surface element
`a²*(1-e²)*cos(phi)/(1-e²*sin²(phi))² dphi dlongitude`.
Trapezoids with 256/512/1024 subdivisions of each edge converge and give final
error less than 1 m². Edges depend on the same backend's inverse, but area
calculation is independent of the Polygon algorithm; that shared part of the
comparison is not hidden.

Base tests: injected backend, axis/ring order, role, degeneration, local domain,
poles/opposites, results larger than hemisphere, non-finite values and errors.
A Python -I subprocess explicitly blocks geographiclib and checks import without
it and deferred error when constructing the adapter. Real optional tests: fixture,
equator, antimeridian, nearly coincident points on both sides of the cut, +180/-180
alias, order invariance, geodesic collinearity, official near-antipodal example
and area integral.

Tolerances: 1e-8 m on equator/official inverse example, 1e-7 m for longitude
difference of nearly coincident points near 180, .01 m² for area reference/
invariance and 1 m² for auxiliary surface quadrature. Real data precision and a
global contour tolerance near degeneration are not promised. Azimuths and turns
use float, without exact predicates: nearly collinear sets may lose resolution,
change topology or be rejected by backend orientation/area.

GeodesicError(ValueError) exposes codes invalid_identity, invalid_coordinate,
invalid_reference, invalid_member, duplicate_member, ambiguous_center,
invalid_backend, invalid_backend_result, backend_failure, ambiguous_unwrap,
nonlocal_pattern and optional_backend_missing. Backend errors are chained as cause,
without partial output. Omitted required arguments raise TypeError.

Distribution is validated in two venvs: base wheel without GeographicLib, with
its suite and five optional integrations explicitly skipped; and the same wheel
with GeographicLib 2.1 installed separately, also running those five tests.
Suite/fixtures are copied outside the checkout and Python -I is used. CI,
pyproject and the base environment are not modified to incorporate a dependency.

## Stability and evidence

`patterns.geodesic_geometry` is stable. Evidence:
[GeographicLib Planimeter(1)](https://geographiclib.sourceforge.io/C++/doc/Planimeter.1.html),
second example: the 100 km square at UTM 18N 500000 to 600000 m east and 4400000
to 4500000 m north has an area of 10007388597.2 m2. The corners were converted to
latitude and longitude with a separate Krueger-series inverse. The example comes
from the same library that computes the area, so it proves Wellkit's ordering,
closing and hull, not an independent geodesic. The perimeter is not returned.
