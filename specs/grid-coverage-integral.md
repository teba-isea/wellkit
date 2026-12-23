# grid-coverage-integral

## Status and scope

Contract `grid-coverage-integral/v1`: valid coverage and planar integral of a
cell-constant surface, clipped to a polygon with holes, using **exact partial
intersection area**. It does not use a center mask. Core bounded to 1024 cells and
the simple-polygon-with-disjoint-holes domain of
[grid-polygon-mask-area](grid-polygon-mask-area.md), reused without modification.
Already projected Cartesian coordinates; without new dependencies, native
libraries, geodesic GIS or general overlay.

Base `9376dd8aa78f1bb20f1ec489ad07944e0fd31fd0`, descendant of
`76467e902ee5c4495c23ee160d7c6a15d96a6bf3`. It covers exclusively these exact TODO
lines, kept without editing:

Quoted from TODO.md in the original Spanish.

```text
TODO.md:45: - [ ] Área de cobertura válida de una superficie dentro de un polígono.
TODO.md:46: - [ ] Integral de una superficie en un polígono con celdas parciales y huecos.
```

Scope is a stepped surface with explicit edges and bounded valid polygon topology.
It does not include interpolation of the surface inside a cell, bilinear
integration, polygon repair/union, multipolygon input or an overlay API. Previous
modules, shared files, exports, TODO and infrastructure are kept unchanged.

## Inputs

```python
from wellkit.spatial import Grid, Polygon, coverage_integral

grid = Grid(x=(0.5, 1.5), y=(0.5,), values=(0, None),
            crs="LOCAL", coordinate_unit="m", value_unit="u")
polygon = Polygon(exterior=((0, 0), (2, 0), (2, 1), (0, 1), (0, 0)),
                  crs="LOCAL", coordinate_unit="m")
result = coverage_integral(grid, polygon, x_edges=(0, 1, 2), y_edges=(0, 1))
assert result.covered_area == 1 and result.integral == 0
```

The public entry point uses `Grid` and `Polygon`. In fixture format, `grid` uses
exactly the inherited validations of
[grid-subtract-aligned](grid-subtract-aligned.md): shape `[ny,nx]`, regular
increasing X/Y centers, CRS/unit labels and row-major values `row*nx+column`. The
whole grid is validated, including values outside the polygon. Only `None`
represents absence; zero, negative values and `-99999` are valid data. Additional
limit of 1024 cells.

`polygon` uses exactly the #36 domain: first exterior ring, following holes,
explicit closure, free orientation; 3..64 vertices per ring, up to 8 holes and 256
total vertices. All rings must be simple; holes must be strictly interior,
disjoint, without contacts or nesting. Concave polygons are valid. Silent overlap
of holes is not accepted. That module's validator and exact predicates are reused
without changing them.

Grid and polygon CRS and coordinate unit must match literally. The caller must
supply coordinates **already projected in the same Cartesian frame**, X and Y in
homogeneous units. Projections are not resolved, degrees are not interpreted as
metric length nor equivalences between labels inferred. Quantities are interpreted
as binary64 before operating exactly on those rationals; precision already lost in
input is not recovered.

The public output is an immutable `CoverageIntegral` with `covered_area`,
`uncovered_area`, `integral`, `has_coverage`, `crs`, `coordinate_unit` and `value_unit`.

## Cell edges and regularity

`x_edges` and `y_edges` are required arguments, also for singleton axes; cell size
is not deduced from an isolated center. They are sequences of `nx+1` and `ny+1`
strictly increasing finite numbers, without booleans, strings or null. A cell
occupies the exact rectangle `[x_edges[i],x_edges[i+1]] × [y_edges[j],y_edges[j+1]]`.

Each center must be strictly inside its two edges and be **exactly the rounded
binary64 of the rational midpoint of those edges**. No tolerance moves centers or
edges; incompatible data are rejected. Explicit edges are the authoritative
geometry for clipping and integration, never a step reconstructed from centers.

To admit normal rounding of regular axes, each edge list's regularity is checked
with a bounded envelope. Let `n` cells, `s=(last-first)/n`, `e_i=first+i*s`, using
exact rationals of the input binary64:

```text
t_i = min(s/4, max(s/10^12,
                  2*max(ulp(first), ulp(last), ulp(round_binary64(e_i)))))
abs(edge_i - e_i) <= t_i
```

The envelope only admits rounding deviations in a regular grid; it does not adjust
edges. Rational arithmetic avoids overflow of a spatial extent whose final area
could be finite. The previous center validator keeps its own policy and limits
intact. Small width differences admitted by rounding are integrated according to
the actually supplied edges.

Cell and polygon boundaries have zero planar area. Clipping includes limits in
comparisons, but shared edges do not duplicate area. No decision is taken by
center position: a center outside the polygon may have positive coverage, and one
inside may have partial coverage.

## Coverage and integral definition

Let `P` be the interior of the exterior minus holes; `C_i` the rectangular cell
and `a_i=area(C_i intersect P)`. The surface equals `v_i` over the whole cell.
Then:

```text
covered_area = sum(a_i for cells where v_i is not None)
integral     = sum(a_i*v_i for those same cells)
has_coverage = covered_area_exact > 0
uncovered_area = area(P) - covered_area_exact
```

A cell with observed zero contributes its whole intersection to coverage and zero
to integral. An absent cell contributes no coverage or integral, without
invalidating other observations. A line-only or vertex-only contact contributes no
area. Coverage is limited to the extent of supplied cells, not the complete
polygon. Values are not extrapolated outside the grid.

Without positive valid coverage, return `covered_area=0.0`, `integral=None`,
`has_coverage=False`; `uncovered_area` is then the whole area of `P`. An
`uncovered_area` beyond the binary64 range, as for a very large polygon over a small
grid, is rejected with `numeric_range`. With coverage, return `integral=0.0` when all values are zero
or the sum cancels exactly; `has_coverage=True`. Absence is not represented by an
indistinguishable zero integral.

## Outputs

The core stores the result in this fixture format:

```python
{
    "covered_area": 1.0,
    "uncovered_area": 0.0,
    "integral": 0.0,             # None only when coverage is absent
    "has_coverage": True,
    "crs": "SYNTHETIC:CARTESIAN",
    "area_unit": {"coordinate_unit": "m", "power": 2},
    "integral_unit": {"value_unit": "u", "coordinate_unit": "m",
                      "coordinate_power": 2},
}
```

Units are expressed structurally to keep arbitrary labels literally without
introducing conversion syntax. Coverage: coordinate unit squared. Integral: value
unit multiplied by coordinate unit squared. Physical volume is not inferred
without knowing the meaning of the value unit. CRS and labels come from the
validated grid; they are not normalized.

## Mathematical derivation and bounded exact algorithm

Each simple ring can be decomposed into triangles with disjoint interiors. It is
oriented internally positively, only collinear zero-area vertices are removed and
ears are clipped: a convex vertex forms a triangle with its neighbors provided no
other vertex lies inside or on its boundary. Removing that triangle preserves the
rest's area. Exact rational predicates avoid sign changes from cancellation. The
exact sum of triangulated areas is verified to match the ring's.

Exterior and holes are triangulated **separately**. For each cell each triangle is
clipped by the four half-planes of its rectangle. A triangle is convex; each clip
preserves convexity. For an edge crossing a limit, intersection is computed with
exact rational parameter `t=(boundary-start_axis)/(end_axis-start_axis)`. No
general overlay geometry is built.

By area additivity:

```text
area(C intersect P) = sum(area(C intersect exterior_triangle))
                     - sum(area(C intersect hole_triangle))
```

This remains valid if the concave polygon intersects a cell in **several
disconnected components**. The concave ring is not clipped as a single convex
polygon nor are components artificially connected. Triangles may share diagonals,
but those lines have zero area. `0 <= a_i <= area(C_i)` is checked exactly.

Areas, products by values and sums are computed with `Fraction`, from finite
binary64 coordinates/values. Only the two aggregate results are converted to
float. This avoids intermediate overflow (including individually huge products
that cancel), losses subtracting holes and false areas from large translations.
No cell is rounded before summing.

An aggregate exceeding finite range is rejected with `numeric_range`; an exact
non-zero aggregate that would round to zero is rejected with
`numeric_range`. A representable positive subnormal is valid. An exact
zero integral is valid, including cancellation of opposite-sign terms. Reliability
refers to mathematics over supplied binary64, not physical precision or decimals
before conversion.

## Rejections

1. Complete grid with previous validator; then 1024-cell limit.
2. Complete polygon, including inherited topology.
3. Compare CRS then coordinate unit.
4. Validate complete X edges, then Y: structure/length, types/finiteness, growth,
   regularity, centers as midpoints.
5. Triangulate rings, clip cells and accumulate row-major. Geometry is processed
   even if a cell is absent; absence does not hide invalid input.
6. Convert coverage then integral, if present. Any rejection invalidates the whole
   operation, without partial output.

| Code | Condition |
| --- | --- |
| `invalid_grid` | Previous grid rules violated. |
| `unsupported_size` | More than 1024 cells. |
| `invalid_polygon` | #36 domain and topology violated. |
| `invalid_edges` | Incompatible edges, regularity or centers. |
| `invalid_number` | Input that is not a number, including booleans, or is non-finite or outside binary64 range. |
| `crs_mismatch`, `coordinate_unit_mismatch` | First incompatible label in that order. |
| `triangulation_failed` | Decomposition or exact area identity failure; an approximate result is never returned instead. |
| `numeric_range` | Aggregate not representable as finite float or inherited non-finite geometric arithmetic. |
| `numeric_range` | Exact non-zero aggregate that would round to zero. |

Errors use existing `GridError(ValueError)` class and stable `code` attribute.
Omitting required edges is a Python call error. No global dependency is added nor
#36 changed.

## Synthetic cases and acceptance

[Synthetic fixture](cases/grid-coverage-integral.json): 16 cases with `contract`,
`operation`, `cases`, each with `id`,
`input: {grid,polygon,x_edges,y_edges}` and `expected: {result: ...}` or
`{error: ...}`. Analytic references: half rectangle (area 2, integral 6), diagonal
(2, 8), partial hole (3/4, 3/2), zero/null, no coverage, negative sum, boundary on
grid line, contact without area, concave U with two components inside one cell
(2, 10), complete U (7, 14), exact cancellation of products that would exceed
float and extreme/edge rejections.

Additional tests through the installed public entry point: diagonal clipping with
new intersection vertices, comb of three disconnected components, allowed
collinear vertices, orientation/start/hole-order inversion, additivity under
partition change for a constant surface, translations up to 2^500, extreme aspect
with spatial difference that would exceed float but finite area, subnormal
aggregate, decimal regularity and boundary by one ULP, CRS/units/non-mutation,
validation of data hidden by absence/outside polygon and size limits. Fixture
expectations and metadata are exact; explicit tolerance only in extreme references
whose analytic result is close to 2 due to binary64 representation of their
coordinates.

Build a wheel without new dependencies, install in a clean venv and run the full
suite with `Python -I` from outside the checkout, with copied tests/fixtures and
import verified from `site-packages`. Exact SHA, wheel hash and results are
recorded in the PR. Real data, supplied projections, surveys or surfaces varying
within a cell are not verified. The contract is explicitly bounded; general
overlay and geodesic GIS remain outside scope.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.coverage_integral`. Area-weighted integral of a cell-constant field, the
first-order conservative remapping of P. W. Jones, Monthly Weather Review 127, 1999,
pp. 2204-2210. The article was not opened. Case worked by hand: cells of values 10 and
missing under a polygon from x = 1 to 5 give covered area 2, uncovered area 6 and
integral 20.

`uncovered_area` is the polygon area over missing cells or outside the grid edges, in
`coordinate_unit` squared. It is subtracted exactly and rounded once, so
`covered_area + uncovered_area` equals `polygon_area` up to float rounding. The integral
is in `value_unit` times `coordinate_unit` squared.

The only approximation is the constant value per cell. Measured over a triangle that
cuts cells of a 0 to 100 m square, with values sampled at cell centers, the relative
error of the integral at 10 m and 5 m spacing is: plane 1.9e-4 and 1.1e-5, bilinear
4.7e-4 and 1.2e-5, smooth 1.4e-3 and 3.0e-4. These depend on where the edges cut.
