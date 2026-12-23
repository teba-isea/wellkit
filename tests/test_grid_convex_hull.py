"""spatial.convex_hull through the public API: published, hand-worked and rejected cases."""

import json
import math
import random
from pathlib import Path

import pytest

from wellkit import WellkitError, spatial

ROOT = Path(__file__).resolve().parents[1]
FRAME = {"crs": "LOCAL", "coordinate_unit": "m"}
CASES = json.loads((ROOT / "specs/cases/grid-convex-hull.json").read_text(encoding="utf-8"))["cases"]


def _hull(points):
    return spatial.convex_hull(spatial.SampleSet(
        samples=tuple(spatial.Sample(x=x, y=y, value=0) for x, y in points), value_unit="m", **FRAME))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_specification_cases(case):
    if "error" in case["expected"]:
        with pytest.raises(WellkitError) as caught:
            _hull(case["samples"])
        assert (caught.value.code, caught.value.field) == (case["expected"]["error"], "samples")
    else:
        expected = tuple(tuple(point) for point in case["expected"]["exterior"])
        assert _hull(case["samples"]) == spatial.Polygon(exterior=expected, **FRAME)


def test_mask_matches_the_verde_convexhull_mask_example():
    """Verde, docstring of verde.convexhull_mask: region (0, 5, -10, -4), spacing 1, 42 cells."""
    printed = ("000000", "001100", "001100", "001100", "001100", "000000", "000000")
    grid = spatial.Grid(x=tuple(range(6)), y=tuple(range(-10, -3)), values=(1.0,) * 42,
                        value_unit="m", **FRAME)
    masked = spatial.mask_centers(grid, _hull(((2, -9), (3, -9), (2, -6), (3, -6))))
    assert masked.values == tuple(1.0 if cell == "1" else None for row in printed for cell in row)


def test_every_sample_is_inside_its_hull_in_any_order():
    draw = random.Random(7)
    points = [(500000 + draw.uniform(0, 900), 6e6 + draw.uniform(0, 900)) for _ in range(80)]
    hull = _hull(points)
    assert _hull(points[::-1]) == hull
    for x, y in points:
        cell = spatial.Grid(x=(x,), y=(y,), values=(1.0,), value_unit="m", **FRAME)
        assert spatial.mask_centers(cell, hull).values == (1.0,)


def test_hull_holds_as_many_vertices_as_a_polygon_ring():
    def circle(count):
        return [(math.cos(math.tau * i / count), math.sin(math.tau * i / count)) for i in range(count)]

    hull = _hull(circle(64))
    assert len(hull.exterior) == 65
    # The regular 64-gon has area 32 sin(2 pi / 64).
    assert spatial.polygon_area(hull) == pytest.approx(32 * math.sin(math.tau / 64), rel=1e-12)
    with pytest.raises(WellkitError) as caught:
        _hull(circle(65))
    assert (caught.value.code, caught.value.field) == ("output_limit", "vertices")
