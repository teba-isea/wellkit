# `wellkit.spatial`

Grid arithmetic, interpolation from scattered points, center masks, contours, polygon overlay and area integrals on planar Cartesian coordinates.

```python
from wellkit import spatial
```

The module is [stable](../stability.md). Every function is also a `wellkit.call` operation (`spatial.overlay` and so on), and every record travels [as JSON](serialization.md).

## Shared rules

- Coordinates are planar and already projected. No operation reprojects, interprets longitude and latitude, or converts units.
- `crs`, `coordinate_unit` and `value_unit` are labels the caller declares. Operations compare them literally and reject a mismatch with `crs_mismatch`, `coordinate_unit_mismatch` or `value_unit_mismatch`. Labels must be non-empty strings without surrounding spaces.
- Numbers are Python `int` or `float`. `bool`, `NaN`, infinities and other numeric types are rejected, including `NaN` as a mark for a missing cell; use `None`. Computed numbers are `float`.
- Every rejection raises `wellkit.WellkitError` with a stable `code`.
- Results are frozen dataclasses. `wellkit.dumps` and `wellkit.loads` store and restore them.

## Records

| Record | Fields | Meaning |
| --- | --- | --- |
| `Grid` | `x`, `y`, `values`, `crs`, `coordinate_unit`, `value_unit` | Cell centers and values. `values` is row-major with `len(x) * len(y)` entries: row `j` follows `y[j]`, column `i` follows `x[i]`, index `j * len(x) + i`. `None` marks a missing cell. Zero and sentinels such as `-99999` are values. |
| `GridGeometry` | `x`, `y`, `crs`, `coordinate_unit` | Destination centers for `resample_bilinear` and `interpolate`. The result takes `value_unit` from the source. |
| `Sample` | `x`, `y`, `value` | One scattered observation. |
| `SampleSet` | `samples`, `crs`, `coordinate_unit`, `value_unit` | Scattered observations. Duplicate coordinates are rejected with `duplicate_sample`. |
| `Polygon` | `exterior`, `holes=()`, `crs`, `coordinate_unit` | Simple exterior ring and disjoint holes strictly inside it. Each ring is a tuple of `(x, y)` points and repeats its first point last. Orientation is free. At most 8 holes, 3 to 64 distinct vertices per ring and 256 in total. |

Grid axes in `Grid` and `GridGeometry` must increase strictly with uniform spacing, within binary64 rounding. A single center per axis is allowed. `contours` is the exception: it accepts irregular spacing but needs two centers per axis.

`ContourLine` and `CoverageIntegral`, the other result records, are described with their functions.

## `subtract(left, right) -> Grid`

Cellwise `left - right`. Shape, axes, `crs` and both unit labels must match exactly. There is no resampling or tolerance. A missing cell in either operand gives `None`.

Rejections: `invalid_grid`, `invalid_number`, `shape_mismatch`, `x_mismatch`, `y_mismatch`, the label mismatches, and `numeric_range` when a difference overflows.

```python
top = spatial.Grid(x=(100.0, 110.0, 120.0), y=(200.0, 210.0),
                   values=(1510.0, 1512.0, None, 1508.0, 1511.0, 1514.0),
                   crs="EPSG:32620", coordinate_unit="m", value_unit="m")
base = spatial.Grid(x=(100.0, 110.0, 120.0), y=(200.0, 210.0),
                    values=(1530.0, 1531.5, 1533.0, 1527.0, None, 1536.0),
                    crs="EPSG:32620", coordinate_unit="m", value_unit="m")
spatial.subtract(base, top).values
# (20.0, 19.5, None, 19.0, None, 22.0)
```

Spec: [grid-subtract-aligned](../../specs/grid-subtract-aligned.md).

## `resample_bilinear(source, destination) -> Grid`

Bilinear values of `source` at each `destination` center. A center outside the source center range is `None`, so there is no extrapolation. A center that falls exactly on a source center uses only that cell. A missing neighbor with positive weight gives `None`. `crs` and `coordinate_unit` must match.

```python
surface = spatial.Grid(x=(0.0, 2.0, 4.0), y=(0.0, 2.0, 4.0),
                       values=(5.0, 9.0, 13.0, 11.0, 15.0, 19.0, 17.0, 21.0, 25.0),
                       crs="LOCAL", coordinate_unit="m", value_unit="m")
target = spatial.GridGeometry(x=(1.0, 3.0, 5.0), y=(1.0, 3.0), crs="LOCAL", coordinate_unit="m")
spatial.resample_bilinear(surface, target).values
# (10.0, 14.0, None, 16.0, 20.0, None)
```

Spec: [grid-bilinear-resample](../../specs/grid-bilinear-resample.md).

## `interpolate(samples, destination, method) -> Grid`

Estimates values at each `destination` center from a `SampleSet`. `method` is one of the spec records below. Every method returns the observed value at a center that coincides with a sample.

**Extrapolation:** a center outside the samples' convex hull that has enough neighbors within `radius` still gets an estimate, and nothing in the result marks it. Limit it with `radius`, or [mask the cells outside the hull](#convex_hullsamples---polygon).

A center with too few samples within `radius` is `None`. Neighbors are the nearest samples, with ties ordered by `(distance, x, y)`. `radius` is inclusive, and `None` means unbounded.

| Spec | Controls and defaults | Computes |
| --- | --- | --- |
| `IDW(power, max_neighbors, radius=None, min_neighbors=1)` | `power > 0` and `max_neighbors` are required. Pass the sample count to use every sample within `radius`. `max_neighbors >= min_neighbors >= 1`. | Weighted mean with weights `distance**-power`. |
| `ThinPlate(max_neighbors, radius=None)` | `max_neighbors` is required, `3 <= max_neighbors <= 12`. Needs three neighbors and takes no `min_neighbors`. At most 256 samples. | Exact local `r² log r` spline with an affine term, solved per center. |
| `Kriging(variogram, max_neighbors, radius=None, min_neighbors=2)` | `variogram` and `max_neighbors` are required, `2 <= min_neighbors <= max_neighbors <= 12`. At most 256 samples. | Ordinary kriging estimate. [`kriging_variance`](#kriging_variancesamples-destination-method---grid) gives its variance. No variogram fitting. |
| `LinearVariogram(nugget, slope)` | Both `>= 0` and not both zero. `nugget` in `value_unit²`, `slope` in `value_unit²` per coordinate unit. | `γ(h) = nugget + slope·h` for `h > 0`. |
| `SphericalVariogram(nugget, partial_sill, correlation_range)` | All `>= 0`, `nugget + partial_sill > 0`, `correlation_range > 0` in coordinate units. | Spherical structure reaching `nugget + partial_sill` at `correlation_range`. |

All arguments are keywords. The number of neighbors, `max_neighbors`, has no default: without it `interpolate` raises `invalid_options`. It changes the estimate, so choose it for the data.

Rejections: `invalid_samples`, `duplicate_sample`, `invalid_grid`, `invalid_options`, `invalid_model`, `invalid_method` for an unknown spec, `invalid_number`, `numeric_range`, the label mismatches. Thin plate and kriging also raise `singular_system` for degenerate support such as collinear samples, and `unreliable_system` when the solve fails its condition or residual gates.

```python
wells = spatial.SampleSet(
    samples=(spatial.Sample(x=0.0, y=0.0, value=12.0),
             spatial.Sample(x=400.0, y=0.0, value=18.0),
             spatial.Sample(x=0.0, y=400.0, value=9.0),
             spatial.Sample(x=400.0, y=400.0, value=15.0)),
    crs="EPSG:32620", coordinate_unit="m", value_unit="m")
cells = spatial.GridGeometry(x=(100.0, 300.0), y=(100.0, 300.0),
                             crs="EPSG:32620", coordinate_unit="m")

spatial.interpolate(wells, cells, spatial.IDW(power=2.0, max_neighbors=4)).values
# (12.617647058823529, 16.14705882352941, 10.852941176470587, 14.382352941176471)
spatial.interpolate(wells, cells, spatial.ThinPlate(max_neighbors=4)).values
# (12.75, 15.75, 11.25, 14.249999999999996)
spatial.interpolate(wells, cells, spatial.Kriging(
    variogram=spatial.SphericalVariogram(nugget=0.5, partial_sill=9.0,
                                         correlation_range=600.0),
    max_neighbors=4)).values
# (12.733574574897158, 15.799276275308525, 11.200723724691475, 14.266425425102842)
```

Specs: [grid-idw](../../specs/grid-idw.md), [grid-thin-plate](../../specs/grid-thin-plate.md), [grid-ordinary-kriging](../../specs/grid-ordinary-kriging.md).

## `kriging_variance(samples, destination, method) -> Grid`

Ordinary kriging variance at each `destination` center: the expected squared error of `interpolate` with the same arguments, if the variogram is right. `method` must be a `Kriging`. The limits, the neighbors and the `None` cells are those of `interpolate`.

**Unit:** the result's `value_unit` is the samples' `value_unit` squared: `m²` for `m`, `(m/day)²` for `m/day`. Its square root is a standard error in `value_unit`.

```python
model = spatial.Kriging(
    variogram=spatial.SphericalVariogram(nugget=0.0, partial_sill=9.0, correlation_range=600.0),
    max_neighbors=4)
line = spatial.GridGeometry(x=(0.0, 200.0, 400.0, 600.0, 800.0), y=(0.0,),
                            crs="EPSG:32620", coordinate_unit="m")
variance = spatial.kriging_variance(wells, line, model)
variance.value_unit, variance.values
# ('m²', (0.0, 4.791412106297801, 0.0, 7.356230006812501, 11.074579775717494))
```

The variance is 0 at a sample, also with a nugget, because `interpolate` returns the observed value there. With a nugget, it jumps to at least the nugget right beside the sample.

**The variance does not measure a wrong variogram.** It depends only on the variogram you pass and on where the neighbors are. A variogram four times too small gives a variance four times too small, and nothing in the result shows it. It does not use the sample values, so it does not reveal a bad sample or a trend. It is not a confidence interval. It can exceed the sill, and with a `LinearVariogram` it grows with distance without limit.

Rejections: those of `interpolate` with `Kriging`, and `invalid_method` for any other method.

Spec: [grid-ordinary-kriging](../../specs/grid-ordinary-kriging.md#kriging-variance).

## `convex_hull(samples) -> Polygon`

Smallest convex polygon that contains every sample location. Use it with `mask_centers` to drop the cells where `interpolate` extrapolates.

```python
scattered = spatial.SampleSet(
    samples=(spatial.Sample(x=0.0, y=0.0, value=12.0),
             spatial.Sample(x=400.0, y=0.0, value=18.0),
             spatial.Sample(x=0.0, y=400.0, value=9.0),
             spatial.Sample(x=100.0, y=100.0, value=13.0)),
    crs="EPSG:32620", coordinate_unit="m", value_unit="m")
centers = spatial.GridGeometry(x=(100.0, 300.0), y=(100.0, 300.0), crs="EPSG:32620", coordinate_unit="m")
hull = spatial.convex_hull(scattered)
hull.exterior
# ((0.0, 0.0), (400.0, 0.0), (0.0, 400.0), (0.0, 0.0))
estimate = spatial.interpolate(scattered, centers, spatial.IDW(power=2.0, max_neighbors=4))
spatial.mask_centers(estimate, hull).values
# (13.0, 15.404907975460123, 10.987730061349694, None)
```

`mask_centers` keeps the cells on the boundary. To mask the variance, pass its `Grid` in the same way.

**A cell inside the hull is not necessarily good.** It can be far from every sample, or between samples that a wrong variogram joins badly. The hull only separates the cells that the samples surround from the cells they do not.

Vertices are sample coordinates, counterclockwise from the smallest `(x, y)`. Rejections: `insufficient_points` with fewer than three samples, `collinear_samples` when they are in a line within coordinate rounding, `output_limit` with more than 64 hull vertices (the limit of a `Polygon` ring), `invalid_samples`, `duplicate_sample`, `invalid_number`.

Spec: [grid-convex-hull](../../specs/grid-convex-hull.md).

## `mask_centers(grid, polygon) -> Grid`

Keeps a value when its cell center lies inside the exterior or on its boundary, and outside every hole and hole boundary. Every other cell becomes `None`. Existing `None` and zero values are kept. This is center inclusion, not fractional cell coverage. Use `coverage_integral` for partial cells.

Rejections: `invalid_grid`, `invalid_polygon`, `invalid_number`, `crs_mismatch`, `coordinate_unit_mismatch`.

```python
lease = spatial.Polygon(
    exterior=((0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0), (0.0, 0.0)),
    holes=(((1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0), (1.0, 1.0)),),
    crs="LOCAL", coordinate_unit="m")
pay = spatial.Grid(x=(0.5, 1.5, 2.5, 3.5, 4.5), y=(1.5, 3.5),
                   values=(10.0, 11.0, 12.0, 13.0, 14.0, 20.0, 21.0, 22.0, 23.0, 24.0),
                   crs="LOCAL", coordinate_unit="m", value_unit="m")
spatial.mask_centers(pay, lease).values
# (10.0, None, 12.0, 13.0, None, 20.0, 21.0, 22.0, 23.0, None)
```

Spec: [grid-polygon-mask-area](../../specs/grid-polygon-mask-area.md).

## `polygon_area(polygon) -> float`

Exterior area minus hole areas, in squared coordinate units. It uses exact rational arithmetic on the binary64 inputs. Rejections: `invalid_polygon` (self-intersecting, unclosed, zero-area, touching or nested holes, limits exceeded), `invalid_number`, `numeric_range` for overflow or a positive area rounded to zero.

```python
spatial.polygon_area(lease)
# 15.0
```

Spec: [grid-polygon-mask-area](../../specs/grid-polygon-mask-area.md).

## `coverage_integral(grid, polygon, *, x_edges, y_edges) -> CoverageIntegral`

Treats each cell as constant between explicit edges and clips it exactly against the polygon, holes included. `x_edges` has `len(x) + 1` increasing values, `y_edges` has `len(y) + 1`, and each center must be the midpoint of its edges. A zero cell adds coverage. A `None` cell adds neither area nor integral. At most 1024 cells.

| Result field | Unit | Meaning |
| --- | --- | --- |
| `covered_area` | `coordinate_unit²` | Overlap area of the polygon with non-missing cells. |
| `uncovered_area` | `coordinate_unit²` | Polygon area over missing cells or outside the grid. With `covered_area` it adds up to `polygon_area(polygon)`, up to float rounding. |
| `integral` | `value_unit · coordinate_unit²` | Sum of cell value times overlap area. `None` when `covered_area` is 0. |
| `has_coverage` | | `False` when no non-missing cell overlaps the polygon with positive area. |
| `crs`, `coordinate_unit`, `value_unit` | | Labels of the inputs. |

Rejections: `invalid_edges`, `unsupported_size`, `invalid_grid`, `invalid_polygon`, `invalid_number`, the label mismatches, `numeric_range` for overflow or a nonzero area or integral rounded to zero.

```python
region = spatial.Polygon(
    exterior=((0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (0.0, 2.0), (0.0, 0.0)),
    crs="LOCAL", coordinate_unit="m")
thickness = spatial.Grid(x=(1.0, 3.0), y=(1.0,), values=(10.0, None),
                         crs="LOCAL", coordinate_unit="m", value_unit="m")
spatial.coverage_integral(thickness, region, x_edges=(0.0, 2.0, 4.0), y_edges=(0.0, 2.0))
# CoverageIntegral(covered_area=4.0, uncovered_area=2.0, integral=40.0, has_coverage=True,
#                  crs='LOCAL', coordinate_unit='m', value_unit='m')
```

Spec: [grid-coverage-integral](../../specs/grid-coverage-integral.md).

## `overlay(left, right, *, operation) -> tuple[Polygon, ...]`

Regularized boolean overlay of two valid polygons with the same `crs` and `coordinate_unit`. `operation` is `"intersection"`, `"union"`, `"difference"` (`left` minus `right`) or `"symmetric_difference"`. The result lists polygon components in a canonical order. It is empty when nothing remains. Isolated points and edges are dropped. Components may touch at a vertex.

Some results that touch at a point are refused by design, with `unsupported_topology`: a ring that passes twice through a point or touches itself, and rings of one component (an exterior and its holes) that touch each other. Move the vertex or edge of one input that meets the other at that point, so the boundaries overlap or stay apart. Input polygons with touching rings are refused with `invalid_polygon`: move the hole strictly inside, or draw a hole that must reach the boundary as a notch of the exterior ring.

Rejections: `invalid_operation`, `invalid_polygon`, `invalid_number`, the label mismatches, `unsupported_topology` (for example a hole touching its exterior in the output), `topology_rounding` when rounding to binary64 would change the topology, `output_limit` and `numeric_range`.

```python
a = spatial.Polygon(exterior=((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0), (0.0, 0.0)),
                    crs="LOCAL", coordinate_unit="m")
b = spatial.Polygon(exterior=((1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0), (1.0, 1.0)),
                    crs="LOCAL", coordinate_unit="m")
spatial.overlay(a, b, operation="intersection")
# (Polygon(exterior=((1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0), (1.0, 1.0)),
#          holes=(), crs='LOCAL', coordinate_unit='m'),)
[spatial.polygon_area(p) for p in spatial.overlay(a, b, operation="symmetric_difference")]
# [3.0, 3.0]
```

Spec: [grid-overlay](../../specs/grid-overlay.md).

## `contours(grid, *, levels, saddle) -> tuple[ContourLine, ...]`

Marching squares between adjacent centers. A cell with a missing corner produces no segment, so lines break at missing data. Values equal to the level count as high. `saddle` is required: `"high"` connects high corners across an ambiguous cell, and `"low"` connects low corners. A ring closes only when it returns to the same grid edge, never by proximity. Axes need at least two centers and may be irregular. A missing value is `None`. `levels` are in `value_unit`. `crs`, `coordinate_unit` and `value_unit` must be non-empty labels.

`ContourLine` fields: `level`, `points` (tuple of `(x, y)` in coordinate units, with the first point repeated last when closed), `closed`, `crs`, `coordinate_unit`, `value_unit`. Lines come sorted by level, then by points.

Rejections: `invalid_grid`, `invalid_number`, `invalid_saddle`, `invalid_level`, `duplicate_level`, `coordinate_resolution` when a crossing rounds onto a center, and `topology_error`.

```python
peak = spatial.Grid(x=(0.0, 1.0, 2.0), y=(0.0, 1.0, 2.0),
                    values=(0.0, 0.0, 0.0, 0.0, 4.0, 0.0, 0.0, 0.0, 0.0),
                    crs="LOCAL", coordinate_unit="m", value_unit="m")
spatial.contours(peak, levels=(2.0,), saddle="high")
# (ContourLine(level=2.0, points=((0.5, 1.0), (1.0, 0.5), (1.5, 1.0), (1.0, 1.5), (0.5, 1.0)),
#              closed=True, crs='LOCAL', coordinate_unit='m', value_unit='m'),)
```

Spec: [grid-contours](../../specs/grid-contours.md).

## Sources and precision

| Function | Source | Check |
| --- | --- | --- |
| `subtract`, `mask_centers` | Method defined by Wellkit | Cases worked by hand |
| `resample_bilinear` | BYU CS 450 notes and NIST Dataplot manual (equation only) | Case worked by hand |
| `interpolate`, `IDW` | SOGA-R, Freie Universitaet Berlin | Printed 5.952 |
| `interpolate`, `ThinPlate` | Bookstein 1989 | Printed coefficients |
| `interpolate`, `Kriging` | Kitanidis 1997 as quoted in PyKrige; book not opened | Printed 1.6364 |
| `kriging_variance` | USGS WRIR 98-4145, eqs. 3-35 to 3-42; Kitanidis 1997 as quoted in PyKrige; book not opened | Printed 0.4201, the two-sample solution, and a 60-digit solution with up to 12 neighbors: about 1.5e-14 of the largest semivariance |
| `convex_hull` | Andrew 1979; not opened | Printed 42-cell mask of the Verde documentation, and cases worked by hand |
| `polygon_area` | Braden 1986; not opened | Case worked by hand |
| `coverage_integral` | Jones 1999; not opened | Case worked by hand |
| `overlay` | Method defined by Wellkit | 16 operations of the JTS software test data |
| `contours` | Bourke 1987, CONREC, for the edge interpolation; the saddle rule is defined by Wellkit | Case worked by hand |

`subtract`, `mask_centers`, `overlay` and `polygon_area` are exact up to float rounding. The measured errors of resampling, interpolation, contours and coverage integrals against plane, bilinear and smooth surfaces, inside and outside the data, are in each function's specification. `kriging_variance` is the only uncertainty returned, and it assumes that the variogram is right.
