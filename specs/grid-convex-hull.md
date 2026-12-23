# grid-convex-hull

## Status and scope

Contract `grid-convex-hull/v1`, implemented and stable: the convex hull of the
locations of a `SampleSet`, as a `Polygon` that `mask_centers`, `polygon_area` and
`coverage_integral` accept. Its purpose is to mark the cells of an interpolated map
that lie outside the data. It does not compute concave outlines, buffers or distances,
and it changes nothing in `interpolate`.

**What it does not say.** A center inside the hull can be far from every sample, or
have a bad estimate. The hull uses the locations of all the samples, while each estimate
uses only its nearest neighbors. Being inside is not evidence that a value is good.

## Inputs

`samples` is a `SampleSet`, with the validation of [grid-idw](grid-idw.md): labels,
finite numbers and distinct coordinates. Sample values are validated and not used.
Coordinates are planar and already projected, in `coordinate_unit`. There is no limit on
the number of samples.

## Rules

1. Convert the binary64 coordinates to exact rational numbers.
2. Reject fewer than three samples.
3. Reject samples in a line. Let `a` and `b` be the extreme samples along the axis with
   the larger span, `dx` and `dy` their coordinate differences, and `u` the spacing of
   binary64 numbers at the largest absolute coordinate. The samples are in a line when
   every sample `p` satisfies `abs(cross(b - a, p - a)) <= 2*u*(abs(dx) + abs(dy))`.
4. Build the lower and upper chains over the samples ordered by `(x, y)`, with exact
   orientation signs. Drop a vertex that lies on the line between its neighbors.
5. Reject a hull with more than 64 vertices.

Rule 3 is a decision of this contract. Decimal coordinates on a line, such as
(0, 0), (0.1, 0.3), (0.3, 0.9), are rounded to binary64 and are no longer exactly on it.
Each coordinate moves by at most `u/2`, and the bound covers the effect of those
movements. Without the rule, such samples would give a polygon with a width of one
rounding error. A thin hull wider than the bound is accepted.

Rule 5 follows from [grid-polygon-mask-area](grid-polygon-mask-area.md), which accepts at
most 64 distinct vertices per ring. A larger hull would be a `Polygon` that every other
function refuses. The hull is not simplified, because that would leave samples out.

## Outputs

A `Polygon` without holes, with the `crs` and `coordinate_unit` of the samples. Vertices
are sample coordinates, unrounded, counterclockwise from the smallest `(x, y)`, and the
first is repeated last. The order of the samples does not change the result. Samples on
an edge are inside the polygon, but are not vertices.

`mask_centers` keeps the centers on the boundary and tests them exactly. A center that
lies on an edge only in decimal notation can fall on either side after rounding.

## Rejections

| Code | Field | Condition |
| --- | --- | --- |
| `insufficient_points` | `samples` | Fewer than three samples. |
| `collinear_samples` | `samples` | All the samples in a line, by rule 3. |
| `output_limit` | `vertices` | More than 64 hull vertices. |
| `invalid_samples`, `invalid_number`, `duplicate_sample` | The input | The validation of the samples. |

## Cases and acceptance

[Cases worked by hand](cases/grid-convex-hull.json), compared exactly. The
[tests](../tests/test_grid_convex_hull.py) add the published example, 80 samples that
must all lie inside their hull, a regular polygon at the vertex limit whose area is known,
and the limit exceeded by one.

## Sources and decisions

- Method: A. M. Andrew, "Another efficient algorithm for convex hulls in two dimensions",
  Information Processing Letters 9(5), 1979, pp. 216-219,
  [doi:10.1016/0020-0190(79)90072-3](https://doi.org/10.1016/0020-0190%2879%2990072-3).
  The article was not opened. The convex hull is unique, so any correct algorithm gives
  the same polygon.
- Published case: the printed 42-cell mask in the docstring of
  [`verde.convexhull_mask`](https://github.com/fatiando/verde/blob/efdf359b38bb23a2b0a7d9da75c6e9650cb161fc/src/verde/mask.py)
  (BSD-3-Clause), read in its source. It is reproduced cell by cell with `convex_hull`
  and `mask_centers`. Verde was not run and no code was copied.
