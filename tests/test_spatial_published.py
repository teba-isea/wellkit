"""Published and hand-worked cases for wellkit.spatial, through the public API."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from wellkit import WellkitError, call, spatial, to_dict

ROOT = Path(__file__).resolve().parents[1]
FRAME = {"crs": "LOCAL", "coordinate_unit": "m"}


def _polygon(rings):
    exterior, *holes = (tuple((float(x), float(y)) for x, y in ring) for ring in rings)
    return spatial.Polygon(exterior=exterior, holes=tuple(holes), **FRAME)


def _rectangle(x0, y0, x1, y1, *holes):
    ring = lambda a, b, c, d: [(a, b), (c, b), (c, d), (a, d), (a, b)]
    return _polygon([ring(x0, y0, x1, y1), *(ring(*hole) for hole in holes)])


def _corners(polygon):
    """Ring vertex sets without the collinear vertices that the JTS output keeps."""
    rings = []
    for ring in (polygon.exterior, *polygon.holes):
        points = ring[:-1]
        rings.append(sorted(
            p for i, p in enumerate(points)
            if (p[0] - points[i - 1][0]) * (points[(i + 1) % len(points)][1] - p[1])
            != (p[1] - points[i - 1][1]) * (points[(i + 1) % len(points)][0] - p[0])))
    return rings


JTS = json.loads((ROOT / "tests/fixtures/jts_overlay_aa.json").read_text(encoding="utf-8"))
JTS_OPERATIONS = [(case, name) for case in JTS["cases"] for name in case["results"]]


def test_jts_fixture_has_sixteen_operations():
    assert len(JTS_OPERATIONS) == 16


@pytest.mark.parametrize(("case", "operation"), JTS_OPERATIONS,
                         ids=[f"{case['desc']}-{name}" for case, name in JTS_OPERATIONS])
def test_overlay_matches_jts_test_data(case, operation):
    """JTS TestOverlayAA.xml: software test data with exact coordinates."""
    result = spatial.overlay(_polygon(case["a"]), _polygon(case["b"]), operation=operation)
    expected = [_polygon(rings) for rings in case["results"][operation]]
    assert sorted(map(_corners, result)) == sorted(map(_corners, expected))
    assert math.fsum(map(spatial.polygon_area, result)) == math.fsum(map(spatial.polygon_area, expected))


def _value(points, at, method):
    samples = spatial.SampleSet(samples=tuple(spatial.Sample(x=x, y=y, value=v) for x, y, v in points),
                                value_unit="u", **FRAME)
    target = spatial.GridGeometry(x=(at[0],), y=(at[1],), **FRAME)
    return spatial.interpolate(samples, target, method).values[0]


def test_idw_matches_the_soga_worked_example():
    """Freie Universitaet Berlin, SOGA-R, Inverse Distance Weighting (CC BY-SA 4.0): 5.952."""
    points = ((0.5, 0.9, 1), (1.5, 1.5, 3), (1, 0.5, 5), (0.5, 1.4, 7), (1.2, 1, 7))
    assert _value(points, (1, 1), spatial.IDW(power=2, max_neighbors=5)) == pytest.approx(5.952, abs=5e-4)


def test_kriging_matches_kitanidis_example_3_2():
    """Kitanidis 1997, Example 3.2, as quoted in PyKrige tests/test_core.py: 1.6364."""
    method = spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0.1, slope=0.006), max_neighbors=2)
    points = ((9.7, 47.6, 1.22), (43.8, 24.6, 2.822))
    assert _value(points, (18.8, 67.9), method) == pytest.approx(1.6364, abs=5e-5)


@pytest.mark.parametrize("at", [(0.5, 0.25), (0.3, 0.8), (-0.6, 0.6), (2.0, 1.0)])
def test_thin_plate_matches_bookstein_printed_coefficients(at):
    """Bookstein 1989, pp. 571-572: y coordinate of the four-landmark example.

    The expected value is evaluated from the printed coefficients, weights
    (-0.0902, 0.0902, -0.0902, 0.0902) and affine (0, 0, 1), with U = r^2 ln r^2.
    The tolerance is the rounding of the four-decimal weights.
    """
    landmarks = ((0, 1, 0.75), (-1, 0, 0.25), (0, -1, -1.25), (1, 0, 0.25))
    weights = (-0.0902, 0.0902, -0.0902, 0.0902)
    basis = [r2 * math.log(r2) if (r2 := (at[0] - x) ** 2 + (at[1] - y) ** 2) else 0
             for x, y, _ in landmarks]
    expected = at[1] + sum(w * u for w, u in zip(weights, basis))
    tolerance = 5e-5 * sum(map(abs, basis))
    assert _value(landmarks, at, spatial.ThinPlate(max_neighbors=4)) == pytest.approx(expected, abs=tolerance)


# Hand-worked cases for methods defined by Wellkit or by a one-line formula.

def _grid(x, y, values):
    return spatial.Grid(x=x, y=y, values=values, value_unit="m", **FRAME)


def test_subtract_by_hand():
    top = _grid((0, 1), (0,), (1510, None))
    base = _grid((0, 1), (0,), (1530, 1533))
    assert spatial.subtract(base, top).values == (20, None)


def test_mask_centers_keeps_the_exterior_boundary_and_drops_the_hole_boundary():
    # Square 0..4 with hole 1..2: centers at x = 0 (boundary), 1 (hole edge), 3 and 5.
    grid = _grid((0, 1, 2, 3, 4, 5), (1.5,), (1, 2, 3, 4, 5, 6))
    mask = spatial.mask_centers(grid, _rectangle(0, 0, 4, 4, (1, 1, 2, 2)))
    assert mask.values == (1, None, None, 4, 5, None)


def test_polygon_area_by_hand():
    # Braden 1986 surveyor's formula: shoelace sum of the triangle is 12, area 6; hole 0.5.
    assert spatial.polygon_area(_polygon([[(0, 0), (4, 0), (0, 3), (0, 0)],
                                          [(1, 1), (2, 1), (1, 2), (1, 1)]])) == 5.5


def test_resample_bilinear_by_hand():
    # v = 1 + 2x + 3y + 4xy at (0.25, 0.5): 1 + 0.5 + 1.5 + 0.5 = 3.5.
    source = _grid((0, 1), (0, 1), (1, 3, 4, 10))
    target = spatial.GridGeometry(x=(0.25, 2), y=(0.5,), **FRAME)
    assert spatial.resample_bilinear(source, target).values == (3.5, None)


def test_coverage_integral_reports_the_uncovered_area_by_hand():
    # Cells 0..2 and 2..4 of height 2; the second is empty; the polygon spans 1..5.
    result = spatial.coverage_integral(_grid((1, 3), (1,), (10, None)), _rectangle(1, 0, 5, 2),
                                       x_edges=(0, 2, 4), y_edges=(0, 2))
    assert (result.covered_area, result.uncovered_area, result.integral) == (2, 6, 20)
    assert result.covered_area + result.uncovered_area == spatial.polygon_area(_rectangle(1, 0, 5, 2))


@pytest.mark.parametrize(("polygon", "uncovered"), [
    (_rectangle(10, 0, 12, 2), 4), (_rectangle(0, 0, 4, 2, (0.5, 0.5, 1.5, 1.5)), 4)])
def test_coverage_integral_outside_and_with_a_hole(polygon, uncovered):
    result = spatial.coverage_integral(_grid((1, 3), (1,), (10, None)), polygon,
                                       x_edges=(0, 2, 4), y_edges=(0, 2))
    assert result.uncovered_area == uncovered
    assert result.covered_area + result.uncovered_area == spatial.polygon_area(polygon)


def test_contours_by_hand():
    # Plane v = x on two centers: level 0.25 is the line x = 0.25.
    line, = spatial.contours(_grid((0, 1), (0, 1), (0, 1, 0, 1)), levels=(0.25,), saddle="high")
    assert line == spatial.ContourLine(level=0.25, points=((0.25, 0), (0.25, 1)), closed=False,
                                       value_unit="m", **FRAME)


@pytest.mark.parametrize("method", [
    spatial.IDW(power=2), spatial.ThinPlate(),
    spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0, slope=1))])
def test_number_of_neighbors_is_required(method):
    with pytest.raises(WellkitError) as caught:
        _value(((0, 0, 1), (1, 0, 2), (0, 1, 3)), (1, 1), method)
    assert (caught.value.code, caught.value.field) == ("invalid_options", "max_neighbors")
    assert "max_neighbors=8" in str(caught.value)


@pytest.mark.parametrize(("left", "right", "operation"), [
    # A hole of the difference would touch its exterior at one point.
    (_rectangle(0, 0, 4, 4), _polygon([[(2, 0), (3, 1), (2, 2), (1, 1), (2, 0)]]), "difference"),
    # An L closed by a polygon that meets its foot at one point: the ring touches itself there.
    (_polygon([[(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4), (0, 0)]]),
     _polygon([[(0, 4), (1, 4), (4, 1), (4, 5), (0, 5), (0, 4)]]), "union"),
])
def test_results_touching_at_a_point_are_refused_with_a_remedy(left, right, operation):
    with pytest.raises(WellkitError) as caught:
        spatial.overlay(left, right, operation=operation)
    assert caught.value.code == "unsupported_topology"
    assert "move the vertex or edge of one input" in str(caught.value)


def test_touching_input_rings_are_refused_with_a_remedy():
    with pytest.raises(WellkitError) as caught:
        spatial.polygon_area(_polygon([[(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)],
                                       [(0, 2), (2, 1), (2, 3), (0, 2)]]))
    assert caught.value.code == "invalid_polygon"
    assert "strictly inside the exterior" in str(caught.value)


@pytest.mark.parametrize(("method", "change"), [
    (spatial.IDW(power=2, max_neighbors=3), "omit"), (spatial.IDW(power=2), "null"),
    (spatial.ThinPlate(max_neighbors=3), "omit"), (spatial.ThinPlate(), "null"),
    (spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0, slope=1)), "null"),
])
def test_call_names_a_missing_number_of_neighbors(method, change):
    request = _interpolate_request(method)
    if change == "omit":
        del request["method"]["data"]["max_neighbors"]
    error = call("spatial.interpolate", request)["error"]
    assert (error["code"], error["field"]) == ("invalid_options", "max_neighbors")


def _interpolate_request(method):
    samples = spatial.SampleSet(samples=(spatial.Sample(x=0, y=0, value=1),), value_unit="u", **FRAME)
    return {"samples": to_dict(samples), "method": to_dict(method),
            "destination": to_dict(spatial.GridGeometry(x=(1,), y=(1,), **FRAME))}


def test_an_option_a_method_does_not_use_is_refused():
    with pytest.raises(TypeError):
        spatial.ThinPlate(max_neighbors=3, min_neighbors=3)
    request = _interpolate_request(spatial.ThinPlate(max_neighbors=3))
    request["method"]["data"]["min_neighbors"] = 3
    assert call("spatial.interpolate", request)["error"]["code"] == "invalid_envelope"


@pytest.mark.parametrize(("method", "field", "text"), [
    (spatial.IDW(power=2, max_neighbors=0), "max_neighbors", "Expected an integer at least 1"),
    (spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0, slope=1), max_neighbors=13),
     "max_neighbors", "from 2 to 12"),
    (spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0, slope=1), max_neighbors=3, min_neighbors=1),
     "min_neighbors", "from 2 to 12"),
    (spatial.Kriging(variogram=spatial.LinearVariogram(nugget=-1, slope=1), max_neighbors=3),
     "variogram.nugget", "at least 0"),
    (spatial.Kriging(variogram=spatial.SphericalVariogram(nugget=0, partial_sill=1, correlation_range=0),
                     max_neighbors=3), "variogram", "'correlation_range': 0"),
])
def test_method_rejections_use_public_names(method, field, text):
    with pytest.raises(WellkitError) as caught:
        _value(((0, 0, 1), (1, 0, 2), (0, 1, 3)), (1, 1), method)
    assert caught.value.field == field
    assert text in str(caught.value)


def test_uncovered_area_beyond_float_range_is_refused():
    grid = _grid((1,), (1,), (10,))
    with pytest.raises(WellkitError) as caught:
        spatial.coverage_integral(grid, _rectangle(0, 0, 1e200, 1e200), x_edges=(0, 2), y_edges=(0, 2))
    assert (caught.value.code, caught.value.field) == ("numeric_range", "uncovered_area")


def test_contours_reports_a_bad_axis_as_an_invalid_grid():
    with pytest.raises(WellkitError) as caught:
        spatial.contours(_grid((1, 0), (0, 1), (0, 1, 0, 1)), levels=(0.5,), saddle="high")
    assert caught.value.code == "invalid_grid"


def test_precision_bounds_hold():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_spatial_precision.py")], check=True)
