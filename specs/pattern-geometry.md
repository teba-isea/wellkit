# Planar pattern geometry

## Status and scope

Exact item: «Pattern geometry: contours, areas and distances»:
**partial**. This core resolves the case of already projected planar coordinates.
It does not complete any other TODO item. It includes no sweep, center selection
by symbols, role inference, membership or unit conversion.

This contract uses already projected planar coordinates. It does not include WGS84
geodesic calculation, projection or spatial repair. Three non-collinear vertices
suffice to obtain positive triangular area, without an additional four-vertex
threshold. This specification and its fixture are autonomous and synthetic.
Geographic geometry has its own [separate contract](pattern-geodesic.md).

## Inputs

```python
from wellkit.patterns import ProjectedMember, planar_geometry

members = [ProjectedMember("I", "injector", 0, 0),
           ProjectedMember("E", "producer", 4, 0),
           ProjectedMember("N", "producer", 0, 3)]
result = planar_geometry(members, coordinate_space="projected", length_unit="m",
                          center_role="injector")
assert result.area == 6
assert result.contour == ((0, 0), (4, 0), (0, 3), (0, 0))
assert [(r.member_id, r.distance) for r in result.distances] == [
    ("E", 4), ("I", 0), ("N", 3)]
```

`ProjectedMember(member_id, role, x, y)` is an immutable record. Identity and
role are non-empty, non-whitespace-only strings, kept literally. x and y are
finite Python int or float (without bool), converted to float. It accepts no
latitude/longitude fields. Negative coordinates and coincident distinct members
are valid. Identity must be unique within the call.

`planar_geometry(members, *, coordinate_space, length_unit, center_role)` takes a
copy of the member iterable, without modifying it. The three keyword arguments
are required. `coordinate_space="projected"` declares that the caller already
projected coordinates to one Cartesian system appropriate for area.
`WGS84`, `geographic` or EPSG:4326 are not accepted. **The API cannot numerically
distinguish a longitude from a mislabeled projected coordinate**: there is no
range detection or implicit transformation. The caller guarantees projection,
provenance and a coherent unit for all members.

`length_unit` accepts exactly `m`, `km` or `ft` (international foot); it does not
admit degrees. Values are used literally: changing only the label converts
nothing. `center_role` is any explicit role and must select exactly one member.
There is no producer/injector priority or choice by identity, position, symbols or
frequency of other roles. Zero or several candidates are an error, even for two
members. Distance is computed to **all** members, including center distance zero;
no centroid is computed.

## Contour, area and distances

Duplicate coordinates are removed to build the convex hull with a monotone chain.
Pairs (x,y) are ordered lexicographically. A non-positive turn removes
intermediate vertices, including edge-collinear ones. There is no spatial tolerance
or prior rounding. Interior points do not appear in the contour.

Output `PlanarGeometry` is immutable and contains:

- `contour`: tuple of (x,y) pairs. For three or more non-collinear vertices it is a
  closed counterclockwise ring starting at the lexicographically smallest pair; the
  first vertex is repeated at the end exactly once. Input order does not matter.
- `area`: sum of triangular areas from the first hull vertex, using cross products
  of relative coordinates and `math.fsum`. It does not compute area of arbitrary
  rings, holes or supplied concave polygons.
- `center_id`: identity of the single member with the chosen role.
- `distances`: tuple of `MemberDistance(member_id, distance)`, ordered by identity;
  Euclidean distance `hypot(x-x_c, y-y_c)`.
- `length_unit` and `area_unit`: declared unit and its square (`m2`, `km2`, `ft2`).

A single distinct point produces a length-one contour and zero area. Two points or
any collinear set produce the two ordered endpoints without closure, with zero
area. Three non-collinear points produce positive triangular area.
Empty input fails because no center can be chosen.

Calculations use double-precision float; relative coordinates reduce translation
cancellation but do not recover detail lost when converting or subtracting huge
numbers. Nearly collinear points are classified by floating cross product, without
exact geometric predicates. Overflow or non-finite intermediate results are
rejected, even when a solution with higher-precision arithmetic might exist. No
invariance guarantee for translations that destroy input resolution.

## Rejections

`GeometryError(ValueError)` exposes `.code`, without partial results:

| Code | Condition |
| --- | --- |
| `invalid_identity` | Invalid identity, role or center role |
| `invalid_coordinate` | Non-numeric, bool, non-finite coordinate or outside float range |
| `invalid_coordinate_space` | Declaration other than projected |
| `invalid_unit` | Unit other than m, km or ft |
| `invalid_member` | Non-iterable input or element that is not ProjectedMember |
| `duplicate_member` | Repeated identity, even if the record coincides |
| `ambiguous_center` | Zero or more than one member with center role |
| `nonfinite_result` | Cross product, area or distance not representable |

Omitting required arguments raises Python TypeError.

Fixture: `specs/cases/pattern-geometry.json`, 4 by 3 rectangle and interior,
collinear and coincident points. Analytic area 12, diagonal 5; a triangular subset
has area 6. Tests invoke the public API and compare exact ring and order, analytic
distances, degeneracy, permutation, translation by (1e12,-1e12), scaled units and
errors. There are no recovered values or real coordinates. For floating magnitudes
absolute tolerance 1e-7 is used at these analytic scales; topology, identities and
units are compared exactly. Run `python -m unittest discover -s tests` after
installing the package. The fixture is distributed with the repository, not a
resource required by the installed package.

The full item remains pending: specifying and validating geodesic behavior and
global geometry policy in a separate work item. This core does not decide a library
for it.

## Stability and evidence

`patterns.planar_geometry` is a stable method defined by Wellkit (convex hull,
shoelace area and Euclidean distances). Hand case: a 400 m by 300 m rectangle has
an area of 120000 m2 and a diagonal of 500 m. Coordinates are taken as given;
projection distortion and position uncertainty are not estimated.
