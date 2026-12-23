# grid-polygon-mask-area

## Status and scope

Contract `grid-polygon-mask-area/v1`: geometric area of a simple planar polygon
with holes and mask by grid **centers**. Already projected Cartesian coordinates,
without new dependencies or native library. Exact geometric predicates and area
over input coordinates once interpreted as binary64. Fully synthetic data and
cases; own mathematical derivation, without reusing external implementations or
data.

Base `48d9e2b162d4d185ead5517c4b06cb0538543cbd`. It covers exclusively these exact
lines, kept without editing:

Quoted from TODO.md in the original Spanish.

```text
TODO.md:38: - [ ] Máscara poligonal con huecos aplicada a una grilla.
TODO.md:44: - [ ] Área geométrica de un polígono.
```

It does not compute cell coverage fractions, valid coverage area of a surface or
raster integral. It does not resolve overlays, unions, repairs, multipolygons or
islands inside holes. Previous modules and shared files remain unchanged.

## Inputs

```python
from wellkit._kernels.grid.polygon_mask import GridError, mask_polygon, polygon_area

area = polygon_area(polygon)      # float, squared coordinate units
masked = mask_polygon(grid, polygon)
```

`polygon` is a dictionary with exactly:

| Field | Rule |
| --- | --- |
| `crs` | Explicit non-empty string, without outer spaces. |
| `coordinate_unit` | Explicit non-empty string, without outer spaces. |
| `rings` | List of 1 to 9 rings: first exterior, then up to 8 holes. |

Each ring is a list of 4 to 65 `[x,y]` pairs, **explicitly closed** by repeating
its first point at the end. There are 3..64 unique vertices without counting the
closing point; joint limit 256 vertices. Pairs and rings must be lists, not tuples.
Finite Python `int` or `float` coordinates interpreted as binary64; booleans,
numeric strings and `None` are rejected. Coincident points are compared after
binary64 conversion, with `0` and `-0.0` equivalent.

The first ring always defines the exterior, regardless of orientation. The
following ones are holes, also with free orientation; they may be ordered among
themselves in any way. Changing a ring's starting point does not change the
result. A ring's role is not deduced from its signed area.

The caller must supply coordinates **already projected in a flat Cartesian
frame**, with X and Y in homogeneous units. CRS identifiers are not interpreted
nor coordinates transformed; degrees are not used as metric length. Area is
returned in **the declared unit squared**: with coordinates in meters, the result
represents square meters. The API returns a scalar, does not convert units and
does not claim geodesic area.

`grid` follows exactly the format and validations of
[grid-subtract-aligned/v1](grid-subtract-aligned.md), reused without changing the
previous module. Its `crs` and `coordinate_unit` labels must match the polygon
literally. No semantic equivalence or physical precision is inferred. `value_unit`
belongs to the grid and is kept. Geometry, shape and metadata are kept exactly
after the inherited binary64 conversion, with new lists. There is no input mutation.

## Valid domain and topology

Rings must be simple and have positive absolute area. Repeated vertices except
closure, zero-length edges, reversals of adjacent edges, crossings or contacts
between non-adjacent edges, self-intersections and collinear degeneration are
rejected. Consecutive collinear vertices advancing on the same edge without
reversing are allowed.

Each hole must be **strictly inside** the exterior; no edge or vertex may touch or
cross it. Holes must have disjoint interiors and boundaries: overlaps, contacts,
shared edges, duplication or nesting are not allowed. Overlapping holes are not
silently summed nor converted to a union. All topology is validated before
computing area or applying the mask.

Exact validation: check all non-adjacent edge pairs of each ring; then all edge
pairs between rings. Once crossings/contacts are detected, check a representative
of each hole inside the exterior and outside every other hole, in both directions
to prevent nesting. In simple rings without crossings between them this determines
the relation of their interiors. Vertex limits bound quadratic cost; general
geometry library or large raster performance is not promised.

## Center and boundary policy

The mask uses the exact coordinate of each cell center, without extending to cell
edges or applying tolerances:

- Interior of exterior and **exterior boundary**, including its vertices: keep value.
- Interior or **boundary of any hole**, including its vertices: exclude.
- Outside exterior: exclude.

An excluded center receives `None`; a kept center keeps its original value
interpreted as binary64. Existing zero, `-99999` and `None` are not reinterpreted.
All input values are validated, even those later excluded. Output follows the
previous contract's row-major order `row*nx+column`. Rejection returns no partial
output.

Boundary inclusion/exclusion is a reproducible decision of this contract; it does
not affect the continuous area of a polygon, since its segments have zero planar
area. The mask cannot deduce an area by counting cells: it is not fractional
coverage.

## Arithmetic and independent derivation

Each coordinate is first converted to finite float and then to
`fractions.Fraction.from_float`, using only the standard library. It preserves
exactly the rational of that binary64; decimals or information already lost when
rounding the input are not recovered. No tolerance is used to move vertices or
centers.

For three points, the determinant:

```text
orient(a,b,c) = (bx-ax)*(cy-ay) - (by-ay)*(cx-ax)
```

determines side, collinearity and contacts with segments through exact comparisons.
Segment crossings are determined by opposite signs in both orientation pairs, plus
collinear contacts on their endpoint boxes. Center location first checks the
boundary and then counts crossings of a horizontal half-line with half-open Y
intervals, avoiding counting a vertex twice. It does not need to divide by slopes.

Signed area is derived by summing oriented triangle areas with a common origin or,
equivalently, applying the shoelace formula. For a ring:

```text
ring_area = abs(sum(orient(origin, a_i, a_(i+1)))) / 2
polygon_area_exact = outer_area - sum(hole_areas)
```

Triangle orientations are summed **before** absolute value, so concave polygons
are covered without summing artificial exterior areas. Subtractions and products
are exact rationals; exterior and hole areas are not rounded separately either.
This avoids cancellation from large translations, coordinate differences that
would exceed float range, and extreme products whose final area is representable.

Only on return is the final rational rounded to binary64. If it overflows,
`numeric_range` for overflow or a positive area rounded to zero.
A representable positive subnormal area is valid. The mask can operate on a polygon
whose area does not fit in a float, because it only needs exact predicates and
does not request area conversion. Non-finite coordinates remain invalid in both
operations.

## Rejections

`polygon_area`: validate fields/labels; ring count; per ring, length, pair shape
and all X/Y numbers; total limit; closure and simplicity of each ring; intersections
between rings; hole interiority and separation; area and final conversion. All
numbers of all rings are converted before evaluating topology.

`mask_polygon`: fully validate the grid with the previous validator, then the
whole polygon; compare `crs`, then `coordinate_unit`; evaluate centers. Invalid
data are not hidden behind `null` or spatial exclusion.

| Code | Condition |
| --- | --- |
| `invalid_polygon` | Structure, labels, limits or topology outside admitted domain. |
| `invalid_grid` | Inherited grid rules violated. |
| `invalid_number` | Coordinate or value that is not a number, including booleans, or is non-finite or outside binary64 range. |
| `crs_mismatch` | Different CRS labels between grid and polygon. |
| `coordinate_unit_mismatch` | Different coordinate-unit labels. |
| `numeric_range` | Area not representable as finite float, or inherited non-finite grid geometric arithmetic. |
| `numeric_range` | Exact positive area that would round to zero. |

The existing `GridError(ValueError)` class with stable `code` attribute is used.
There is no silent repair or label normalization. Public entry points are
`wellkit.spatial.mask_centers` and `wellkit.spatial.polygon_area`. The above
example uses the dictionaries received by the core.

## Synthetic cases and acceptance

[Synthetic fixture](cases/grid-polygon-mask-area.json): `contract`, `cases`, each
with `id`, `operation: "area"|"mask"`, `input` and `expected: {area: ...}`,
`{grid: ...}` or `{error: ...}`. Its 17 cases include rectangle (16), triangle
(6), concave (5), hole (12), two holes (95), reversed orientation, centers on
exterior/hole/boundaries/vertices, preservation of zero/null, self-intersections
with and without zero signed area, overlapping/nested/touching/outside holes and
area extremes.

Additional public-API tests: orientation independence of exterior/holes, start
rotation and hole permutation, boundary by one ULP, concave vertex, translations
up to 2^500, coordinates with differences that would exceed float but finite area,
subnormal area 5e-324, hole subtraction nearly equal to exterior, mask on
non-representable area, non-mutation, metadata, reversals and self-touches,
fields/types/limits/non-finite values and precedence. All fixture expectations are
compared exactly; references are independent analytic constants, not results
recomputed by the implementation.

Verify installed wheel in a clean venv, import with `Python -I` from outside the
checkout and full suite with copied tests/fixtures. Record exact SHA, wheel hash
and results in the PR. Outside verified scope: real geometries, survey or supplied
CRS precision, geodesic area, overlay and fractional raster coverage. No parity
with other tools is claimed.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.mask_centers` is a method defined by Wellkit: a cell is kept when its center
is inside the exterior or on it, and outside every hole and hole boundary. Case worked
by hand in `tests/test_spatial_published.py`.

`spatial.polygon_area` uses the surveyor's area formula: B. Braden, "The surveyor's
area formula", College Mathematics Journal 17(4), 1986, pp. 326-337,
[doi:10.2307/2686282](https://doi.org/10.2307/2686282). The article was not opened.
Case worked by hand: a triangle of area 6 with a hole of 0.5 gives 5.5 in squared
coordinate units. The area is exact for the binary64 vertices and then rounded once.

Rings that touch each other, even at one point, are refused with `invalid_polygon`.
Move a hole strictly inside the exterior and apart from other holes; a hole that must
reach the boundary belongs in the exterior ring as a notch.
