# `petro_methods.spatial`

Grid arithmetic, interpolation from scattered points, center masks, contours, polygon overlay and area integrals on planar Cartesian coordinates.

```python
from petro_methods import spatial
```

## Shared rules

- Coordinates are planar and already projected. No operation reprojects, interprets longitude and latitude, or converts units.
- `crs`, `coordinate_unit` and `value_unit` are labels the caller declares. Operations compare them literally and reject a mismatch with `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH` or `VALUE_UNIT_MISMATCH`. Labels must be non-empty strings without surrounding spaces.
- Numbers are Python `int` or `float`. `bool`, `NaN`, infinities and other numeric types are rejected, except that `contours` reads `NaN` as a missing value. Results are `float`.
- Every rejection raises `petro_methods.PetroMethodsError` with a stable `code`. Contour codes are lowercase, as in their spec. All other codes are uppercase.
- Results are frozen dataclasses. `dataclasses.asdict` gives JSON-ready data.

## Records

| Record | Fields | Meaning |
| --- | --- | --- |
| `Grid` | `x`, `y`, `values`, `crs`, `coordinate_unit`, `value_unit` | Cell centers and values. `values` is row-major with `len(x) * len(y)` entries: row `j` follows `y[j]`, column `i` follows `x[i]`, index `j * len(x) + i`. `None` marks a missing cell. Zero and sentinels such as `-99999` are values. |
| `GridGeometry` | `x`, `y`, `crs`, `coordinate_unit` | Destination centers for `resample_bilinear` and `interpolate`. The result takes `value_unit` from the source. |
| `Sample` | `x`, `y`, `value` | One scattered observation. |
| `SampleSet` | `samples`, `crs`, `coordinate_unit`, `value_unit` | Scattered observations. Duplicate coordinates are rejected with `DUPLICATE_SAMPLE`. |
| `Polygon` | `exterior`, `holes=()`, `crs`, `coordinate_unit` | Simple exterior ring and disjoint holes strictly inside it. Each ring is a tuple of `(x, y)` points and repeats its first point last. Orientation is free. At most 8 holes, 3 to 64 distinct vertices per ring and 256 in total. |

Grid axes in `Grid` and `GridGeometry` must increase strictly with uniform spacing, within binary64 rounding. A single center per axis is allowed. `contours` is the exception: it accepts irregular spacing but needs two centers per axis.

## `subtract(left, right) -> Grid`

Cellwise `left - right`. Shape, axes, `crs` and both unit labels must match exactly. There is no resampling or tolerance. A missing cell in either operand gives `None`.

Rejections: `INVALID_GRID`, `NON_FINITE_INPUT`, `SHAPE_MISMATCH`, `X_MISMATCH`, `Y_MISMATCH`, the label mismatches, and `NON_FINITE_RESULT` when a difference overflows.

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

Estimates values at each `destination` center from a `SampleSet`. `method` is one of the spec records below. Every method returns the observed value at a center that coincides with a sample. A center with too few samples within `radius` is `None`. Neighbors are the nearest samples, with ties ordered by `(distance, x, y)`. `radius` is inclusive, and `None` means unbounded.

| Spec | Controls and defaults | Computes |
| --- | --- | --- |
| `IDW(power, radius=None, min_neighbors=1, max_neighbors=None)` | `power > 0` is required. `max_neighbors=None` uses every sample within `radius`. `max_neighbors >= min_neighbors >= 1`. | Weighted mean with weights `distance**-power`. |
| `ThinPlate(radius=None, max_neighbors=12)` | `3 <= max_neighbors <= 12`. Needs three neighbors. At most 256 samples. | Exact local `r² log r` spline with an affine term, solved per center. |
| `Kriging(variogram, radius=None, min_neighbors=2, max_neighbors=12)` | `variogram` is required. `2 <= min_neighbors <= max_neighbors <= 12`. At most 256 samples. | Ordinary kriging estimate. No variance, no variogram fitting. |
| `LinearVariogram(nugget, slope)` | Both `>= 0` and not both zero. `nugget` in `value_unit²`, `slope` in `value_unit²` per coordinate unit. | `γ(h) = nugget + slope·h` for `h > 0`. |
| `SphericalVariogram(nugget, partial_sill, correlation_range)` | All `>= 0`, `nugget + partial_sill > 0`, `correlation_range > 0` in coordinate units. | Spherical structure reaching `nugget + partial_sill` at `correlation_range`. |

The neighborhood defaults use the widest neighborhood each kernel supports. Set them explicitly when the search radius matters.

Rejections: `INVALID_SAMPLES`, `DUPLICATE_SAMPLE`, `INVALID_GRID`, `INVALID_OPTIONS`, `INVALID_MODEL`, `INVALID_METHOD` for an unknown spec, `NON_FINITE_INPUT`, `NON_FINITE_RESULT`, the label mismatches. Thin plate and kriging also raise `SINGULAR_SYSTEM` for degenerate support such as collinear samples, and `UNRELIABLE_SYSTEM` when the solve fails its condition or residual gates.

```python
wells = spatial.SampleSet(
    samples=(spatial.Sample(x=0.0, y=0.0, value=12.0),
             spatial.Sample(x=400.0, y=0.0, value=18.0),
             spatial.Sample(x=0.0, y=400.0, value=9.0),
             spatial.Sample(x=400.0, y=400.0, value=15.0)),
    crs="EPSG:32620", coordinate_unit="m", value_unit="m")
cells = spatial.GridGeometry(x=(100.0, 300.0), y=(100.0, 300.0),
                             crs="EPSG:32620", coordinate_unit="m")

spatial.interpolate(wells, cells, spatial.IDW(power=2.0)).values
# (12.617647058823529, 16.14705882352941, 10.852941176470587, 14.382352941176471)
spatial.interpolate(wells, cells, spatial.ThinPlate()).values
# (12.75, 15.75, 11.25, 14.249999999999996)
spatial.interpolate(wells, cells, spatial.Kriging(
    variogram=spatial.SphericalVariogram(nugget=0.5, partial_sill=9.0,
                                         correlation_range=600.0))).values
# (12.733574574897158, 15.799276275308525, 11.200723724691475, 14.266425425102842)
```

Specs: [grid-idw](../../specs/grid-idw.md), [grid-thin-plate](../../specs/grid-thin-plate.md), [grid-ordinary-kriging](../../specs/grid-ordinary-kriging.md).

## `mask_centers(grid, polygon) -> Grid`

Keeps a value when its cell center lies inside the exterior or on its boundary, and outside every hole and hole boundary. Every other cell becomes `None`. Existing `None` and zero values are kept. This is center inclusion, not fractional cell coverage. Use `coverage_integral` for partial cells.

Rejections: `INVALID_GRID`, `INVALID_POLYGON`, `NON_FINITE_INPUT`, `CRS_MISMATCH`, `COORDINATE_UNIT_MISMATCH`.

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

Exterior area minus hole areas, in squared coordinate units. It uses exact rational arithmetic on the binary64 inputs. Rejections: `INVALID_POLYGON` (self-intersecting, unclosed, zero-area, touching or nested holes, limits exceeded), `NON_FINITE_INPUT`, `NON_FINITE_RESULT`, and `UNREPRESENTABLE_AREA` when a positive area rounds to zero.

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
| `integral` | `value_unit · coordinate_unit²` | Sum of cell value times overlap area. `None` when `covered_area` is 0. |
| `has_coverage` | | `False` when no non-missing cell overlaps the polygon with positive area. |
| `crs`, `coordinate_unit`, `value_unit` | | Labels of the inputs. |

Rejections: `INVALID_EDGES`, `UNSUPPORTED_SIZE`, `INVALID_GRID`, `INVALID_POLYGON`, the label mismatches, `NON_FINITE_RESULT`, and `UNREPRESENTABLE_RESULT` when a nonzero area or integral rounds to zero.

```python
region = spatial.Polygon(
    exterior=((0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (0.0, 2.0), (0.0, 0.0)),
    crs="LOCAL", coordinate_unit="m")
thickness = spatial.Grid(x=(1.0, 3.0), y=(1.0,), values=(10.0, None),
                         crs="LOCAL", coordinate_unit="m", value_unit="m")
spatial.coverage_integral(thickness, region, x_edges=(0.0, 2.0, 4.0), y_edges=(0.0, 2.0))
# CoverageIntegral(covered_area=4.0, integral=40.0, has_coverage=True,
#                  crs='LOCAL', coordinate_unit='m', value_unit='m')
```

Spec: [grid-coverage-integral](../../specs/grid-coverage-integral.md).

## `overlay(left, right, *, operation) -> tuple[Polygon, ...]`

Regularized boolean overlay of two valid polygons with the same `crs` and `coordinate_unit`. `operation` is `"intersection"`, `"union"`, `"difference"` (`left` minus `right`) or `"symmetric_difference"`. The result lists polygon components in a canonical order. It is empty when nothing remains. Isolated points and edges are dropped. Components may touch at a vertex.

Rejections: `INVALID_OPERATION`, `INVALID_POLYGON`, the label mismatches, `UNSUPPORTED_TOPOLOGY` (for example a hole touching its exterior in the output), `TOPOLOGY_ROUNDING` when rounding to binary64 would change the topology, `OUTPUT_LIMIT` and `OUTPUT_AREA_RANGE`.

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

Marching squares between adjacent centers. A cell with a missing corner produces no segment, so lines break at missing data. Values equal to the level count as high. `saddle` is required: `"high"` connects high corners across an ambiguous cell, and `"low"` connects low corners. A ring closes only when it returns to the same grid edge, never by proximity. Axes need at least two centers and may be irregular. `crs` and units are not used.

`ContourLine` fields: `level`, `points` (tuple of `(x, y)` in coordinate units, with the first point repeated last when closed), `closed`. Lines come sorted by level, then by points.

Rejections: `invalid_saddle`, `invalid_axis`, `invalid_shape`, `invalid_value`, `invalid_level`, `duplicate_level`, `coordinate_resolution` when a crossing rounds onto a center, and `topology_error`.

```python
peak = spatial.Grid(x=(0.0, 1.0, 2.0), y=(0.0, 1.0, 2.0),
                    values=(0.0, 0.0, 0.0, 0.0, 4.0, 0.0, 0.0, 0.0, 0.0),
                    crs="LOCAL", coordinate_unit="m", value_unit="m")
spatial.contours(peak, levels=(2.0,), saddle="high")
# (ContourLine(level=2.0, points=((0.5, 1.0), (1.0, 0.5), (1.5, 1.0), (1.0, 1.5), (0.5, 1.0)),
#              closed=True),)
```

Spec: [grid-contours](../../specs/grid-contours.md).
