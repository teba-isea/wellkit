# Contour lines by Marching Squares on Cartesian centers

## Status and scope

Independent implementation of TODO.md line 39 at base
`c17699446405ebbd02430b5aa3658dd9c06176c5`:
`- [ ] Contour line tracing with line closure and no-data gaps.`
Standard library only and new synthetic cases. It modifies no TODO, existing
modules, polygon masks, CI or packaging configuration.

Marching Squares connects level intersections between adjacent **sample centers**
on explicit Cartesian axes. It assumes no outer edges beyond those centers,
projection, CRS, geographic units, resampling, filling or continuity through
unknown data. It does not reconstruct a unique surface from samples nor certify
that lines are simple polygons suitable for GIS operations.

## Inputs

```python
from wellkit._kernels.grid.contours import contours

lines = contours(
    [[0, 0, 0], [0, 2, 0], [0, 0, 0]],
    x=[0, 1, 2], y=[0, 1, 2], levels=[1], saddle='high',
)
assert len(lines) == 1
assert lines[0].closed
assert lines[0].points == ((0.5, 1), (1, 0.5), (1.5, 1), (1, 1.5), (0.5, 1))
```

`contours(values, *, x, y, levels, saddle="high")` receives:

- `x`, `y`: finite iterables of at least two finite Python int/float, excluding
  bool and subclasses. They are converted to float and must be strictly increasing.
  Duplicate coordinates or coordinates collapsed by float conversion are rejected.
  Uniform spacing is not required: it is a rectangular mesh with independent axes.
- `values`: iterable of rows of length len(x), with exactly len(y) rows.
  `values[j][i]` corresponds to center (x[i],y[j]); j increases toward increasing y.
  Each value is finite int/float, None or Python float NaN. Negatives and zero are
  valid values. None and NaN mean **absence**, not zero (kernel contract: the public
  function rejects NaN). Infinities, bool, strings
  and numbers outside float domain are rejected.
- `levels`: finite iterable of finite int/float levels, without duplicates after
  float conversion. They are processed in ascending order, regardless of supplied
  order. Empty returns an empty tuple after validating the mesh.
- `saddle`: high or low, explicitly chooses which class is connected diagonally in
  the ambiguous cell. No inferred center value or bilinear decider is evaluated.

Axes may be generated before calling, for example `x=(10+2*i for i in
range(3))`; the caller resolves origin and spacing. No other grid contract is
incorporated nor existing GIS modules imported. The caller supplies x and y in a
coherent Cartesian unit; output points keep those units.
levels has the unit of values. Dimensionality is neither checked nor converted.

## Cell, saddle, equality and flatness rules

Each quadrilateral between centers uses its four samples. If any is missing, the
**entire** quadrilateral is discarded, without estimating corners or crossing it.
More area may be lost than a single unknown point: it is a conservative explicit
policy. No artificial border is added nor gap bridged.

A sample v >= level is classified high and v < level low. There is no equality
epsilon or tolerance. An edge has a crossing only if its classes differ. For
a != b, the intersection uses t=(level-a)/(b-a) and coordinate
(1-t)P_a+tP_b. If a or b exactly equals level, its exact center is used.

- Zero or four high corners: no segment.
- Two crossings: one segment between both.
- Four crossings (alternating high/low corners): with saddle=high the two edges
  around **each low corner** are paired, connecting high regions diagonally. With
  saddle=low they are paired around each high corner. Both policies produce
  distinct geometries valid by contract.
- An edge with both endpoints equal to level generates no crossing of its own.
  A constant cell equal to level produces no lines. A flat area equal to level is
  classified high; its boundary with low samples may produce traces.
  Enumeration of the infinite points of a flat level region is not attempted.
- A tangency that only produces a line collapsed to a point is omitted.

They are deterministic discretization decisions, not a guarantee of exact
topology of a continuous surface between centers. Exact equality and flat areas
may produce contacts or coincident traces; no unique representation of those
degeneracies nor invariance when changing values within rounding is promised. To
evaluate a binary island, an intermediate level is recommended if degeneration
at extreme values is to be avoided, without changing it automatically for the
caller.

## Connectivity, closure and output order

Segments are connected by the **identity of their shared mesh edge**.
An equal or nearby rounded position does not merge different edges. This
preserves cell decisions even at exact vertices and avoids proximity joins that
could connect separate components. Each edge node has at most two incident
segments: one for each known adjacent cell.
Components with open ends are traversed first, then cycles.

`closed=True` is marked only on returning to the **same starting topological
node**. No segment is added to close a line ending at the boundary of the domain
between centers or of a discarded cell. A returned ring repeats its first point at
the end because the traversal already returned there. Geometric coincidence
between ends does not replace that topological test.

Consecutive duplicate points produced by exact intersections at vertices are
removed. An open line needs at least two distinct points; a cycle needs at least
three distinct points to be emitted. Other points are not simplified, no smoothing
is applied and segments are not grouped by proximity. Traces of different edges
may coincide geometrically in flat cases: no boolean union of those geometries is
performed.

The kernel returns a tuple of immutable `ContourLine(level, points, closed)`: points
is a tuple of (x,y) pairs. The public `ContourLine` also carries `crs`,
`coordinate_unit` and `value_unit`. First ascending levels, then lexicographic order by point
sequence and closed. The lexicographically smaller sequence is chosen between the
two directions; for cycles it starts at the minimum coordinate and also compares
tied rotations. It is a reproducible canonical order, **not** a guarantee of
high/left side, physical orientation or inner/outer hole classification. closed
alone does not identify a mask.
Dataclass constructors are containers; contours applies validations.
No input is modified. Valid iterables are consumed once.

## Rejections

All finite data are converted to float on entry. Crossing positions are computed
using standard-library Fraction over those exact floats: this avoids overflowing
b-a and differences between extreme coordinates. The final result is converted to
float. If a strictly interior intersection rounds to one of the center endpoints,
it is rejected with coordinate_resolution; equality or a different connection is
not invented. A true sample/level equality does admit that endpoint. Axes whose
growth is not representable are not admitted. Exact geometry below float
resolution is not certified.

| ValueError (stable message) | Condition |
| --- | --- |
| invalid_saddle | Policy other than high/low |
| invalid_number | Coordinate, sample other than None/NaN, or level that is not a finite number, including booleans |
| invalid_axis | Insufficient or non-increasing axis in float |
| invalid_shape | Row/column count incompatible with axes |
| invalid_level | Levels that are not a list or tuple |
| invalid_grid | Object that is not a grid, or coordinates or values that are not a list or tuple |
| duplicate_level | Repeated levels in float |
| coordinate_resolution | Interior crossing collapses to center due to coordinate rounding |
| topology_error | Traversal inconsistent with degree-at-most-two components |

The table gives the kernel codes. The public function reports `invalid_axis` and
`invalid_shape` as `invalid_grid`.

Policy, x/y axes, rows with values, height, levels and duplicates are validated;
then levels are traced ascending and cells by y/x. No partial results are returned.
Non-iterable arguments or broken iterators keep Python errors.

## Synthetic cases and acceptance

[cases/grid-contours.json](cases/grid-contours.json) contains new inputs and
expected geometry: plane z=x → x=level; island with center 2 surrounded by 0 →
diamond at level 1; alternating saddle with both policies; gap cutting a plane
into two open lines; exact vertices; constant flat area and isolated tangent
maximum. Positions are manual mid-edge intersections, without consulting the
tested algorithm to generate expectations.

`tests/test_grid_contours.py` consumes the fixture through the public API and
checks reflection, transposition, sign change with policy inversion, generated and
non-uniform axes, permuted levels, immutability, non-mutation, absence/NaN, cut
ring, gaps without bridges, equality and flat areas, ±1e308 extremes, subnormals
and rejection when an edge cannot admit a representable interior crossing.
For exact binary rational cases exact geometry is compared. No test needs external
libraries or vendor data/projection.

The general description of diagonal ambiguity and open lines touching excluded
regions is compared with the [public find_contours documentation](https://scikit-image.org/docs/stable/api/skimage.measure.html#skimage.measure.find_contours).
That library is not imported, its code is not copied, and equality of contracts,
orientation or degeneracies is not claimed. The preceding policies are our own.
The PR records tested SHA, wheel and suite with Python -I installed outside the
checkout. Other versions/platforms and external parity were not verified.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.contours`. Linear interpolation of the level crossing on a mesh edge, as in
P. Bourke, [CONREC](https://paulbourke.net/papers/conrec/) (1987, web page). Bourke
splits each rectangle into triangles about its center; Wellkit uses the cell itself
(marching squares), and its `saddle` rule for the ambiguous cell is a method defined by
Wellkit. Case worked by hand: v = x on two centers puts level 0.25 on x = 0.25.

The public function needs non-empty `crs`, `coordinate_unit` and `value_unit` labels
and returns them in each `ContourLine`. A missing value is `None`; `NaN` is rejected. A
grid whose value count does not match its axes is rejected with `invalid_grid`.

Measured on a 0 to 100 m square, largest difference between the surface and the level
at the vertices and at segment midpoints: plane below 1e-9 m for both; bilinear
vertices below 1e-9 m, midpoints 0.060 m (10 m spacing) and 0.023 m (5 m); smooth
vertices 0.028 and 0.0070 m, midpoints 0.080 and 0.026 m. Lines stop at the outer
centers and at missing cells: there is no extrapolation.
