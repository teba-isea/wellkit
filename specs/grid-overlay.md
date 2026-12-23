# Regularized polygon overlay with rational boundaries

## Status and scope

New core with standard library, synthetic geometries and bounded domain.
Base `ebb4a195961fe982dd4c99cdf2c2125e4f2d8738`. The four capabilities are
**verified and closable within the documented acceptance scope**, without editing
TODO.md. The table does not claim universal GIS overlay:

| TODO line | Exact text | Status of this contract |
| --- | --- | --- |
| 40 | `- [ ] Polygon intersection.` | Closable: documented cases of two simple exteriors and disjoint interior holes |
| 41 | `- [ ] Polygon union.` | Closable: components, contacts and holes within documented scope |
| 42 | `- [ ] Polygon difference.` | Closable: empty result, hole creation and division into two regions verified |
| 43 | `- [ ] Symmetric polygon difference.` | Closable: several parts and holes within the same bounded domain |

The own acceptance matrix crosses the four operations with overlap, separation,
shared edge, holes in both operands, equality/empty, containment, division into
two regions, oblique edges and composition with absent cells. All 36
combinations pass with analytic areas, number of parts and holes. Therefore no
failed case of that documented scope remains. General output and precision
restrictions remain explicit; they are not presented as validation of GIS repair,
arbitrary topology or collections.
TODO is kept unedited so its acceptance is done separately. No parity with
vendor, formats, UI or external projections is claimed. It does not modify the
#36 mask/area implementation or other modules, infrastructure or catalog.

## Inputs

```python
from wellkit.spatial import Polygon, overlay, polygon_area

left = Polygon(exterior=((0, 0), (2, 0), (2, 2), (0, 2), (0, 0)),
               crs="synthetic-cartesian", coordinate_unit="m")
right = Polygon(exterior=((1, 1), (3, 1), (3, 3), (1, 3), (1, 1)),
                crs="synthetic-cartesian", coordinate_unit="m")
parts = overlay(left, right, operation="intersection")
assert len(parts) == 1
assert parts[0].exterior == ((1, 1), (2, 1), (2, 2), (1, 2), (1, 1))
assert polygon_area(parts[0]) == 1
```

`overlay(left, right, *, operation)` returns a tuple of `Polygon`.
The `overlay_polygons` core admits exactly two individual polygons in the core
format of [polygon_mask.polygon_area](grid-polygon-mask-area.md): dict with exactly
rings, crs, coordinate_unit. The first ring is exterior and the following are
strictly interior holes, mutually disjoint, neither touching nor nested. Explicit
closure, finite int/float vertices, without booleans, simple validity. The
**public** polygon_area validator is called for each input, without importing
private functions or duplicating its responsibility. Its limits are inherited:
64 vertices per ring without closure, 8 holes and 256 total vertices per polygon,
as well as positive area representable in float. Input orientations may be reversed.

Both crs and coordinate_unit labels must match exactly. There is no reprojection
or check that the label really describes planar coordinates. The caller resolves a
Cartesian plane and shared homogeneous unit before calling.
Output keeps coordinate labels and units; area checked by polygon_area is expressed
in squared units. It is not computed on geodesics, angular longitude/latitude,
arcs or spherical surfaces.

Operations: intersection (A ∩ B), union (A ∪ B), difference (A minus B, order
significant) and symmetric_difference ((A minus B) ∪ (B minus A)). There is no
unbounded complement, CRS registry, MultiPolygon input or arbitrary collections.
The output tuple allows consuming n parts individually, without promising a
general collection algebra as input.

## Regularization, degeneracies and components

Output represents the closure of the interior of the operation over filled
regions. An intersection containing only a point or edge returns an **empty
tuple**. It does not return mixed linear/point geometries nor invent an
epsilon-area polygon. A union of squares sharing an edge removes that internal
boundary; if they only touch at a vertex, two simple parts with that shared vertex
may be returned. Difference and xor are regularized similarly: they do not
distinguish isolated membership of a zero-area boundary.

Concavities and holes are admitted: a contained difference may create a hole; an
intersection cutting a hole may open it as a notch in the exterior; a union may
return an extra island inside a hole of another part.
Each individual part must be validatable in #36. A result with non-simple
exterior, a ring repeating at a point, or a hole touching its exterior or other
holes in the same part is explicitly rejected. That topology is not repaired or
triangulated nor separated by an arbitrary tolerance. Contact between different
parts at a vertex is allowed; their interiors are disjoint.
The result is not used as a raster mask nor are its holes filled.

## Exact construction and traversal

Input numbers are first converted to float per #36; then to exact Fraction of
those floats. Preserving integers/decimals that already lost precision in binary64
conversion is not promised. Everything below is done with rationals, without
epsilon:

1. Normalize exterior to counterclockwise and holes to clockwise. The filled
   region stays left of each oriented edge.
2. Compare every pair of edges from different operands. Proper intersections are
   obtained by cross products and rational parameters; on collinear overlap shared
   endpoints are incorporated. Edges are split into atomic pieces at all those
   points. Coincident pieces are considered one geometric edge, regardless of
   original orientation.
3. Classify both sides of each piece for A and B. If its midpoint is on a
   boundary, normalized orientation determines the filled side; otherwise an
   exact ray test against exterior/holes determines interior.
   A point is not shifted by a small scale-sensitive distance.
4. Apply the boolean operation table to both sides. Keep a piece only if the
   result differs, oriented with interior on the left. This cancels internal
   boundaries and contacts without interior.
5. Traverse those oriented edges. At a contact vertex, take the exit immediately
   preceding the return direction in counterclockwise angular order, compared by
   half-planes and exact cross products. A bijective next-edge correspondence is
   required before traversing cycles. No atan2, proximity join or link closing
   holes is used.
6. Remove collinear vertices, validate cycle simplicity, distinguish exteriors by
   positive signed area and assign each hole to the smallest containing exterior.
   Reject topology outside the domain.

This boundary-partition algorithm is deliberately bounded and is not a universal
GIS engine. Pairwise comparisons may be quadratic, with variable-cost rational
arithmetic. No external library is used nor code or data from another product
incorporated. The general notion of regularized operation and lower-dimensional
result distinction are compared with the
[public CGAL regularized boolean operations manual](https://doc.cgal.org/latest/Boolean_set_operations_2/index.html).
CGAL is not imported, its implementation is not copied; its general scope is not
claimed either.

## Outputs

The core returns `tuple[dict, ...]` of real polygons in #36 format. Empty is ().
Each exterior is counterclockwise and each hole clockwise, with the first vertex
repeated at the end. Rings start at their lexicographically minimal rational
point; exteriors and holes are ordered by that sequence before rounding to float.
Orientation/closure are part of the contract. Redundant collinear points are
removed, without simplifying curves by tolerance. Each output is revalidated
through polygon_area. Output is new and editable by the caller; it does not share
input lists. Inputs are not mutated.

Additional limits: 2048 atomic pieces before classifying, 512 output boundary
vertices in total and the individual #36 limits per part (64 per ring, 8 holes,
256 per part, without counting closures). If the result exceeds them it fails with
output_limit, even though both inputs are valid. A more complex geometry is not
returned truncated. Individual output area must be positive and representable in
float; there is no total area limiting the complete tuple.

Rational intersection vertices are rounded to float only at the end.
Distinct vertices must not collapse, area signs must be preserved, the contact
type of every segment pair (none/point/piece) must not change, and the
exterior/boundary/interior classification of all vertices with respect to all
other rings must be preserved. The public validator is also applied to each part.
If these checks detect topological change, topology_rounding is returned, without
adjusting epsilon or snapping vertices to a grid.

Rational coordinates not exactly representable, such as 2/3, may be rounded when
they preserve the verified topological relations. Equal rational area before/after
or a universal metric error bound is not promised. Approximate float geometry is
kept, not the rationals as output API. For general topology with tangent/non-simple
rings or arbitrary collections, designing a representation and evaluating a
specialized geometry backend remains pending; this implementation stops at
explicit rejection and adds no dependency for that scope.

## Rejections

Input errors from polygon_area propagate as the public GridError of #36.
`GridError` exposes stable .code for the new adapter:

| Code | Condition |
| --- | --- |
| invalid_operation | Operation is not one of the four exact strings |
| crs_mismatch | CRS does not match exactly |
| coordinate_unit_mismatch | Different coordinate unit |
| output_limit | Exceeds piece/vertex/ring/part limits |
| unsupported_topology | Cycles or holes not representable as valid simple parts |
| topology_rounding | Rounding changes topological relations or invalidates the part |
| numeric_range | Positive output area overflows or rounds to zero |

Operation is validated first, then A, B and labels; then construction, limit/
topology checks, rounding and output validation. It returns no partial results.
Invalid inputs are not repaired nor labels changed.

## Synthetic cases and acceptance

[cases/grid-overlay.json](cases/grid-overlay.json) fixes new inputs and expected
rings computed by hand. Squares of area 4 overlapping by area 1 give intersection
1, union 7, difference 3 and xor 6 in two parts. Cutting an L combines two
2×0.5 arms minus the 0.5² overlap, area 1.75. The donut of area 12 intersected by
a strip produces area 6 and an explicit notch; the union has area 18 and one
smaller hole. The convex triangular case produces a triangle with sides 2 and
area 2. Results are not generated with the tested algorithm.

`tests/test_grid_overlay.py` compares rings, orientation, closure and area through
the public API. It checks set area identities and inequalities, commutativity of
intersection/union/xor, containment, disjoint, equal, hole creation, island inside
hole, edge/vertex contact, rejection of tangent hole, ring orientation/start
change, non-mutation and output list ownership. It tests intersections with 2/3
and area 8/3 (1e-15 absolute), precision collapse to coordinate 2**52, one-ULP
hole without snapping, 2**±500 scales, output limit and area overflow. Exact
binary oracles compare equality, without external geometry libraries.

## Per-part composition with public coverage and integral

The installed test reuses exclusively `wellkit.spatial.coverage_integral` from
[grid-coverage-integral](grid-coverage-integral.md), without modifying #44. Since
overlay parts have disjoint interiors, their covered areas and integrals add
without duplicating area. has_coverage is kept by logical OR; if no part has
coverage, the aggregate integral is None, not zero. For an empty result the same
identity (0,None,False) is used, without inventing an empty polygon incompatible
with #36.

The fixture contains a new synthetic grid of 3×2 unit cells, centers
(0.5,1.5,2.5)×(0.5,1.5), explicit integer edges and row-major values
`[0,None,2,4,6,None]`. A occupies left/middle columns and B middle/right.
The surface is constant per cell, unit synthetic-u, coordinates m.

| Operation | Geometric area m² | Valid coverage m² | Integral synthetic-u × m² |
| --- | --- | --- | --- |
| intersection | 2 | 1 | 6 |
| union | 6 | 4 | 12 |
| difference | 2 | 2 | 4 |
| symmetric_difference | 4 | 3 | 6 |

These numbers come from manual column selection and summation of value×area for unit-area cells,
not from the algorithm. Additionally valid areas per cell are compared with public
single-cell calls and across all parts. The zero in the lower-left cell contributes
area, while both null cells contribute none. Changing all known values to zero
keeps coverage and gives measured integral 0; changing the whole grid to null
gives coverage 0, integral None and has_coverage=False.
Structured labels and units and grid non-mutation are checked.

Additional tests compare manual rings for division into two regions and holes in
both operands, and exercise the four operations in every matrix combination. Data
are our own; the package and PR only reference the new contracts. No validation of
formats, UI or topology repair outside those contracts is claimed.

The PR records tested SHA, wheel SHA256 and full suite through installed API in a
clean venv with Python -I outside the checkout. Other Python versions/platforms,
external parity or topology outside the described domain are not verified.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.overlay`. Method defined by Wellkit: regularized boolean overlay built with
exact rational arithmetic. Checked against 16 operations of the JTS Topology Suite test
data,
[TestOverlayAA.xml](https://raw.githubusercontent.com/locationtech/jts/master/modules/tests/src/test/resources/testxml/general/TestOverlayAA.xml)
(dual licensed EPL 2.0 and EDL 1.0; the copied rows are used under EDL 1.0, with its
notice in `tests/fixtures/jts_overlay_aa.json`). These are software test data with
exact coordinates, not a published worked example. Areas and corner vertices agree
exactly.

Separate result components may touch at a vertex. Refused by design, with
`unsupported_topology`: a result ring that passes twice through a point or touches
itself, and rings of one component that touch each other. Three operations of the same
JTS file are of this kind. Move the vertex or edge of one input that meets the other at
that point, so the boundaries overlap or stay apart. Input rings that touch are refused
with `invalid_polygon`; eight operations of the file have such inputs.
