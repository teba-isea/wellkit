"""Grid arithmetic, interpolation, masks, contours, polygon overlay and area integrals.

Coordinates are planar and Cartesian. Every operation requires matching ``crs``
and ``coordinate_unit`` labels and never reprojects. Grid values are row-major:
rows follow increasing ``y``, columns increasing ``x``, and ``None`` marks a
missing cell.
"""
from dataclasses import dataclass
from typing import Literal

from ._kernels.grid.contours import _number as _contour_number
from ._kernels.grid.contours import contours as _contours
from ._kernels.grid.coverage import coverage_integral as _coverage_integral
from ._kernels.grid.convex_hull import convex_hull as _convex_hull
from ._kernels.grid.idw import interpolate_idw
from ._kernels.grid.kriging import ordinary_kriging, ordinary_kriging_variance
from ._kernels.grid.overlay import overlay_polygons
from ._kernels.grid.polygon_mask import mask_polygon
from ._kernels.grid.polygon_mask import polygon_area as _polygon_area
from ._kernels.grid.resample import resample_bilinear as _resample_bilinear
from ._kernels.grid.subtract_aligned import GridError, subtract_aligned
from ._kernels.grid.thin_plate import interpolate_thin_plate
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "ContourLine",
    "CoverageIntegral",
    "Grid",
    "GridGeometry",
    "IDW",
    "Kriging",
    "LinearVariogram",
    "Polygon",
    "Sample",
    "SampleSet",
    "SphericalVariogram",
    "ThinPlate",
    "contours",
    "convex_hull",
    "coverage_integral",
    "interpolate",
    "kriging_variance",
    "mask_centers",
    "overlay",
    "polygon_area",
    "resample_bilinear",
    "subtract",
]

Point = tuple[float, float]
Ring = tuple[Point, ...]


@dataclass(frozen=True, kw_only=True)
class GridGeometry:
    """Cell centers of a rectilinear grid, without values."""

    x: tuple[float, ...]
    y: tuple[float, ...]
    crs: str
    coordinate_unit: str


@dataclass(frozen=True, kw_only=True)
class Grid:
    """Row-major cell values at regularly spaced centers; ``None`` is missing."""

    x: tuple[float, ...]
    y: tuple[float, ...]
    values: tuple[float | None, ...]
    crs: str
    coordinate_unit: str
    value_unit: str


@dataclass(frozen=True, kw_only=True)
class Sample:
    """One scattered observation."""

    x: float
    y: float
    value: float


@dataclass(frozen=True, kw_only=True)
class SampleSet:
    """Scattered observations with distinct coordinates in one frame."""

    samples: tuple[Sample, ...]
    crs: str
    coordinate_unit: str
    value_unit: str


@dataclass(frozen=True, kw_only=True)
class Polygon:
    """Exterior ring with disjoint interior holes; every ring repeats its first point last."""

    exterior: Ring
    holes: tuple[Ring, ...] = ()
    crs: str
    coordinate_unit: str


@dataclass(frozen=True, kw_only=True)
class CoverageIntegral:
    """Covered and uncovered polygon area (coordinate_unit²) and integral (value_unit·coordinate_unit²).

    ``uncovered_area`` is the part of the polygon over missing cells or outside the grid.
    """

    covered_area: float
    uncovered_area: float
    integral: float | None
    has_coverage: bool
    crs: str
    coordinate_unit: str
    value_unit: str


@dataclass(frozen=True, kw_only=True)
class ContourLine:
    """One isoline at ``level`` (value_unit); ``points`` are in coordinate_unit."""

    level: float
    points: Ring
    closed: bool
    crs: str
    coordinate_unit: str
    value_unit: str


@dataclass(frozen=True, kw_only=True)
class IDW:
    """Inverse-distance weighting with weights ``distance**-power``.

    ``max_neighbors``, the number of nearest samples used, is required.
    """

    power: float
    max_neighbors: int | None = None
    radius: float | None = None
    min_neighbors: int = 1


@dataclass(frozen=True, kw_only=True)
class ThinPlate:
    """Exact local thin-plate spline over the nearest samples.

    ``max_neighbors``, from 3 to 12, is required.
    """

    max_neighbors: int | None = None
    radius: float | None = None


@dataclass(frozen=True, kw_only=True)
class LinearVariogram:
    """gamma(h) = nugget + slope·h for h > 0."""

    nugget: float
    slope: float


@dataclass(frozen=True, kw_only=True)
class SphericalVariogram:
    """Spherical semivariogram reaching nugget + partial_sill at correlation_range."""

    nugget: float
    partial_sill: float
    correlation_range: float


@dataclass(frozen=True, kw_only=True)
class Kriging:
    """Ordinary kriging with a caller-supplied semivariogram.

    ``max_neighbors``, from 2 to 12, is required.
    """

    variogram: LinearVariogram | SphericalVariogram
    max_neighbors: int | None = None
    radius: float | None = None
    min_neighbors: int = 2


def _list(value, code, field):
    if not isinstance(value, (list, tuple)):
        raise GridError(code, field, value, "a list or tuple")
    return list(value)


def _grid_in(grid):
    if not isinstance(grid, Grid):
        raise GridError("invalid_grid", "grid", grid, "a Grid")
    x, y = _list(grid.x, "invalid_grid", "x"), _list(grid.y, "invalid_grid", "y")
    return {"shape": [len(y), len(x)], "x": x, "y": y,
            "values": _list(grid.values, "invalid_grid", "values"), "crs": grid.crs,
            "coordinate_unit": grid.coordinate_unit, "value_unit": grid.value_unit}


def _geometry_in(geometry, value_unit):
    if not isinstance(geometry, GridGeometry):
        raise GridError("invalid_grid", "geometry", geometry, "a GridGeometry")
    x, y = _list(geometry.x, "invalid_grid", "x"), _list(geometry.y, "invalid_grid", "y")
    return {"shape": [len(y), len(x)], "x": x, "y": y, "values": [None] * (len(x) * len(y)),
            "crs": geometry.crs, "coordinate_unit": geometry.coordinate_unit,
            "value_unit": value_unit}


def _grid_out(grid):
    return Grid(x=tuple(grid["x"]), y=tuple(grid["y"]), values=tuple(grid["values"]),
                crs=grid["crs"], coordinate_unit=grid["coordinate_unit"],
                value_unit=grid["value_unit"])


def _samples_in(samples):
    if not isinstance(samples, SampleSet):
        raise GridError("invalid_samples", "samples", samples, "a SampleSet")
    points = []
    for sample in _list(samples.samples, "invalid_samples", "samples"):
        if not isinstance(sample, Sample):
            raise GridError("invalid_samples", "samples", sample, "a Sample")
        points.append({"x": sample.x, "y": sample.y, "value": sample.value})
    return {"samples": points, "crs": samples.crs,
            "coordinate_unit": samples.coordinate_unit, "value_unit": samples.value_unit}


def _polygon_in(polygon):
    if not isinstance(polygon, Polygon):
        raise GridError("invalid_polygon", "polygon", polygon, "a Polygon")
    rings = [polygon.exterior, *_list(polygon.holes, "invalid_polygon", "holes")]
    return {"rings": [[_list(point, "invalid_polygon", "point") for point in _list(ring, "invalid_polygon", "ring")]
                      for ring in rings],
            "crs": polygon.crs, "coordinate_unit": polygon.coordinate_unit}


def _polygon_out(polygon):
    exterior, *holes = (tuple(tuple(point) for point in ring) for ring in polygon["rings"])
    return Polygon(exterior=exterior, holes=tuple(holes), crs=polygon["crs"],
                   coordinate_unit=polygon["coordinate_unit"])


def _variogram_in(variogram):
    if isinstance(variogram, LinearVariogram):
        return {"kind": "linear", "nugget": variogram.nugget, "slope": variogram.slope}
    if isinstance(variogram, SphericalVariogram):
        return {"kind": "spherical", "nugget": variogram.nugget,
                "partial_sill": variogram.partial_sill, "range": variogram.correlation_range}
    raise GridError("invalid_model", "variogram", variogram,
                    "a LinearVariogram or SphericalVariogram")


def _require_neighbor_count(method):
    if method.max_neighbors is None:
        raise GridError("invalid_options", "max_neighbors", None,
                        "the number of nearest samples to use, set on the method, "
                        "for example max_neighbors=8")


def subtract(left: Grid, right: Grid) -> Grid:
    """Return ``left - right`` cell by cell on identical geometry and labels; missing propagates."""
    return _grid_out(subtract_aligned(_grid_in(left), _grid_in(right)))


def resample_bilinear(source: Grid, destination: GridGeometry) -> Grid:
    """Sample ``source`` bilinearly at destination centers; outside or missing support is ``None``."""
    grid = _grid_in(source)
    return _grid_out(_resample_bilinear(grid, _geometry_in(destination, grid["value_unit"])))


def interpolate(samples: SampleSet, destination: GridGeometry,
                method: IDW | ThinPlate | Kriging) -> Grid:
    """Estimate values at destination centers from scattered samples with ``method``.

    A center outside the samples' convex hull that has enough neighbors within
    ``radius`` is extrapolated and is not marked; use ``radius``, or
    ``mask_centers`` with ``convex_hull``, to limit it.
    """
    source = _samples_in(samples)
    target = _geometry_in(destination, samples.value_unit)
    if isinstance(method, (IDW, ThinPlate, Kriging)):
        _require_neighbor_count(method)
    if isinstance(method, IDW):
        result = interpolate_idw(source, target, exponent=method.power, radius=method.radius,
                                 min_neighbors=method.min_neighbors,
                                 max_neighbors=method.max_neighbors)
    elif isinstance(method, ThinPlate):
        result = interpolate_thin_plate(source, target, radius=method.radius,
                                        max_neighbors=method.max_neighbors)
    elif isinstance(method, Kriging):
        result = ordinary_kriging(source, target, _variogram_in(method.variogram),
                                  radius=method.radius, min_neighbors=method.min_neighbors,
                                  max_neighbors=method.max_neighbors)
    else:
        raise GridError("invalid_method", "method", method, "an IDW, ThinPlate or Kriging method")
    return _grid_out(result)


def kriging_variance(samples: SampleSet, destination: GridGeometry, method: Kriging) -> Grid:
    """Return the ordinary kriging variance at each center, in squared ``value_unit``.

    It is the expected squared error of ``interpolate`` with the same arguments
    if the variogram is right. It depends on the variogram and on where the
    neighbors are, never on their values, so it does not reveal a wrong
    variogram, a trend or a bad sample. Its square root is a standard error, not
    a confidence interval.

    It is zero at a sample, also with a nugget, because ``interpolate`` returns
    the observed value there. ``None`` cells are those of ``interpolate``.
    """
    source = _samples_in(samples)
    target = _geometry_in(destination, samples.value_unit)
    if not isinstance(method, Kriging):
        raise GridError("invalid_method", "method", method, "a Kriging method")
    _require_neighbor_count(method)
    return _grid_out(ordinary_kriging_variance(
        source, target, _variogram_in(method.variogram), radius=method.radius,
        min_neighbors=method.min_neighbors, max_neighbors=method.max_neighbors))


def convex_hull(samples: SampleSet) -> Polygon:
    """Return the smallest convex polygon that contains every sample location.

    Pass it to ``mask_centers`` to drop the cells outside, which are
    extrapolated. A cell inside can still be far from every sample or badly
    estimated: the hull says nothing about the quality of a value.

    Needs three samples that are not in a line, and at most 64 hull vertices,
    the limit of a ``Polygon`` ring.
    """
    return _polygon_out(_convex_hull(_samples_in(samples)))


def mask_centers(grid: Grid, polygon: Polygon) -> Grid:
    """Keep values whose center lies in the polygon or on its exterior boundary; others become ``None``."""
    return _grid_out(mask_polygon(_grid_in(grid), _polygon_in(polygon)))


def polygon_area(polygon: Polygon) -> float:
    """Return exterior area minus hole areas, in squared coordinate units."""
    return _polygon_area(_polygon_in(polygon))


def coverage_integral(grid: Grid, polygon: Polygon, *, x_edges: tuple[float, ...],
                      y_edges: tuple[float, ...]) -> CoverageIntegral:
    """Integrate cell-constant values over the exact cell-polygon overlap within explicit cell edges.

    ``covered_area + uncovered_area`` equals the polygon area up to float rounding.
    """
    result = _coverage_integral(_grid_in(grid), _polygon_in(polygon),
                                x_edges=_list(x_edges, "invalid_edges", "x_edges"),
                                y_edges=_list(y_edges, "invalid_edges", "y_edges"))
    return CoverageIntegral(covered_area=result["covered_area"],
                            uncovered_area=result["uncovered_area"], integral=result["integral"],
                            has_coverage=result["has_coverage"], crs=result["crs"],
                            coordinate_unit=grid.coordinate_unit, value_unit=grid.value_unit)


def overlay(left: Polygon, right: Polygon, *,
            operation: Literal["intersection", "union", "difference", "symmetric_difference"],
            ) -> tuple[Polygon, ...]:
    """Return the polygon components of a boolean overlay; ``difference`` is ``left`` minus ``right``."""
    return tuple(_polygon_out(polygon) for polygon in
                 overlay_polygons(_polygon_in(left), _polygon_in(right), operation=operation))


def contours(grid: Grid, *, levels: tuple[float, ...],
             saddle: Literal["high", "low"]) -> tuple[ContourLine, ...]:
    """Trace isolines by marching squares between centers; missing cells break lines."""
    if not isinstance(grid, Grid):
        raise GridError("invalid_grid", "grid", grid, "a Grid")
    for name in ("crs", "coordinate_unit", "value_unit"):
        label = getattr(grid, name)
        if not isinstance(label, str) or not label or label.strip() != label:
            raise GridError("invalid_grid", name, label, "nonempty text without surrounding whitespace")
    x, y = _list(grid.x, "invalid_grid", "x"), _list(grid.y, "invalid_grid", "y")
    values = _list(grid.values, "invalid_grid", "values")
    if len(values) != len(x) * len(y):
        raise GridError("invalid_grid", "values", len(values), f"exactly {len(x) * len(y)} entries")
    values = [None if value is None else _contour_number(value, "values", grid.value_unit)
              for value in values]
    rows = [values[j * len(x):(j + 1) * len(x)] for j in range(len(y))]
    try:
        lines = _contours(rows, x=x, y=y, levels=_list(levels, "invalid_level", "levels"),
                          saddle=saddle, coordinate_unit=grid.coordinate_unit, value_unit=grid.value_unit)
    except GridError as exc:
        if exc.code != "invalid_axis":
            raise
        # One code for a bad grid, as in the other functions.
        raise GridError("invalid_grid", exc.field, exc.value, exc.expected, unit=exc.unit) from None
    return tuple(ContourLine(level=line.level, points=line.points, closed=line.closed, crs=grid.crs,
                             coordinate_unit=grid.coordinate_unit, value_unit=grid.value_unit)
                 for line in lines)


_public(__name__)
