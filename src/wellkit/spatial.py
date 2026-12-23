"""Grid arithmetic, interpolation, masks, contours, polygon overlay and area integrals.

Coordinates are planar and Cartesian. Every operation requires matching ``crs``
and ``coordinate_unit`` labels and never reprojects. Grid values are row-major:
rows follow increasing ``y``, columns increasing ``x``, and ``None`` marks a
missing cell.
"""
from dataclasses import dataclass
from typing import Literal

from ._kernels.grid.contours import ContourLine
from ._kernels.grid.contours import contours as _contours
from ._kernels.grid.coverage import coverage_integral as _coverage_integral
from ._kernels.grid.idw import interpolate_idw
from ._kernels.grid.kriging import ordinary_kriging
from ._kernels.grid.overlay import overlay_polygons
from ._kernels.grid.polygon_mask import mask_polygon
from ._kernels.grid.polygon_mask import polygon_area as _polygon_area
from ._kernels.grid.resample import resample_bilinear as _resample_bilinear
from ._kernels.grid.subtract_aligned import GridError, subtract_aligned
from ._kernels.grid.thin_plate import interpolate_thin_plate

from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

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
    "coverage_integral",
    "interpolate",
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
    """Valid covered area (coordinate_unit²) and integral (value_unit·coordinate_unit²)."""

    covered_area: float
    integral: float | None
    has_coverage: bool
    crs: str
    coordinate_unit: str
    value_unit: str


@dataclass(frozen=True, kw_only=True)
class IDW:
    """Inverse-distance weighting with weights ``distance**-power``."""

    power: float
    radius: float | None = None
    min_neighbors: int = 1
    max_neighbors: int | None = None


@dataclass(frozen=True, kw_only=True)
class ThinPlate:
    """Exact local thin-plate spline over the nearest 3 to 12 samples."""

    radius: float | None = None
    max_neighbors: int = 12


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
    """Ordinary kriging with a caller-supplied semivariogram."""

    variogram: LinearVariogram | SphericalVariogram
    radius: float | None = None
    min_neighbors: int = 2
    max_neighbors: int = 12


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


def subtract(left: Grid, right: Grid) -> Grid:
    """Return ``left - right`` cell by cell on identical geometry and labels; missing propagates."""
    return _grid_out(subtract_aligned(_grid_in(left), _grid_in(right)))


def resample_bilinear(source: Grid, destination: GridGeometry) -> Grid:
    """Sample ``source`` bilinearly at destination centers; outside or missing support is ``None``."""
    grid = _grid_in(source)
    return _grid_out(_resample_bilinear(grid, _geometry_in(destination, grid["value_unit"])))


def interpolate(samples: SampleSet, destination: GridGeometry,
                method: IDW | ThinPlate | Kriging) -> Grid:
    """Estimate values at destination centers from scattered samples with ``method``."""
    source = _samples_in(samples)
    target = _geometry_in(destination, samples.value_unit)
    if isinstance(method, IDW):
        result = interpolate_idw(source, target, exponent=method.power, radius=method.radius,
                                 min_neighbors=method.min_neighbors,
                                 max_neighbors=method.max_neighbors)
    elif isinstance(method, ThinPlate):
        result = interpolate_thin_plate(source, target, radius=method.radius,
                                        max_neighbors=method.max_neighbors)
    elif isinstance(method, Kriging):
        variogram = method.variogram
        if isinstance(variogram, LinearVariogram):
            model = {"kind": "linear", "nugget": variogram.nugget, "slope": variogram.slope}
        elif isinstance(variogram, SphericalVariogram):
            model = {"kind": "spherical", "nugget": variogram.nugget,
                     "partial_sill": variogram.partial_sill,
                     "range": variogram.correlation_range}
        else:
            raise GridError(
                "invalid_model", "variogram", variogram,
                "a LinearVariogram or SphericalVariogram",
            )
        result = ordinary_kriging(source, target, model, radius=method.radius,
                                  min_neighbors=method.min_neighbors,
                                  max_neighbors=method.max_neighbors)
    else:
        raise GridError("invalid_method", "method", method, "an IDW, ThinPlate or Kriging method")
    return _grid_out(result)


def mask_centers(grid: Grid, polygon: Polygon) -> Grid:
    """Keep values whose center lies in the polygon or on its exterior boundary; others become ``None``."""
    return _grid_out(mask_polygon(_grid_in(grid), _polygon_in(polygon)))


def polygon_area(polygon: Polygon) -> float:
    """Return exterior area minus hole areas, in squared coordinate units."""
    return _polygon_area(_polygon_in(polygon))


def coverage_integral(grid: Grid, polygon: Polygon, *, x_edges: tuple[float, ...],
                      y_edges: tuple[float, ...]) -> CoverageIntegral:
    """Integrate cell-constant values over the exact cell-polygon overlap within explicit cell edges."""
    result = _coverage_integral(_grid_in(grid), _polygon_in(polygon),
                                x_edges=_list(x_edges, "invalid_edges", "x_edges"),
                                y_edges=_list(y_edges, "invalid_edges", "y_edges"))
    return CoverageIntegral(covered_area=result["covered_area"], integral=result["integral"],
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
        raise GridError("invalid_shape", "grid", grid, "a Grid")
    x, y = _list(grid.x, "invalid_axis", "x"), _list(grid.y, "invalid_axis", "y")
    values = _list(grid.values, "invalid_shape", "values")
    if len(values) != len(x) * len(y):
        raise GridError("invalid_shape", "values", len(values), f"exactly {len(x) * len(y)} values")
    rows = [values[j * len(x):(j + 1) * len(x)] for j in range(len(y))]
    return _contours(rows, x=x, y=y, levels=_list(levels, "invalid_level", "levels"),
                     saddle=saddle, coordinate_unit=grid.coordinate_unit, value_unit=grid.value_unit)


_warn_on_experimental_exports(__name__)
