"""Bulk volume of rock under the portion with measured thickness."""

from wellkit import spatial

grid = spatial.Grid(
    x=(0.5, 1.5),
    y=(0.5,),
    values=(8.0, None),
    crs="LOCAL",
    coordinate_unit="m",
    value_unit="m",
)
region = spatial.Polygon(
    exterior=((0.25, 0.0), (1.75, 0.0), (1.75, 1.0), (0.25, 1.0), (0.25, 0.0)),
    crs=grid.crs,
    coordinate_unit=grid.coordinate_unit,
)
area = spatial.polygon_area(region)
result = spatial.coverage_integral(
    grid, region, x_edges=(0.0, 1.0, 2.0), y_edges=(0.0, 1.0)
)
print(
    "Requested, covered and missing m²:",
    area,
    result.covered_area,
    area - result.covered_area,
)
print("Rock volume over known cells:", result.integral, "m³")
