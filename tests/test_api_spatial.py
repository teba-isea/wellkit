"""Public spatial API: every spec fixture success case, plus coded rejections."""
import dataclasses
import json
import math
from pathlib import Path
import unittest

from wellkit import WellkitError, spatial

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def fixture(name):
    return json.loads((CASES / f"grid-{name}.json").read_text())


def successes(name):
    return [case for case in fixture(name)["cases"] if "error" not in case["expected"]]


def grid(data):
    return spatial.Grid(x=tuple(data["x"]), y=tuple(data["y"]), values=tuple(data["values"]),
                        crs=data["crs"], coordinate_unit=data["coordinate_unit"],
                        value_unit=data["value_unit"])


def geometry(data):
    return spatial.GridGeometry(x=tuple(data["x"]), y=tuple(data["y"]), crs=data["crs"],
                                coordinate_unit=data["coordinate_unit"])


def samples(data):
    return spatial.SampleSet(samples=tuple(spatial.Sample(**s) for s in data["samples"]),
                             crs=data["crs"], coordinate_unit=data["coordinate_unit"],
                             value_unit=data["value_unit"])


def polygon(rings, crs="SYNTHETIC:CARTESIAN", coordinate_unit="m"):
    exterior, *holes = (tuple(tuple(point) for point in ring) for ring in rings)
    return spatial.Polygon(exterior=exterior, holes=tuple(holes), crs=crs,
                           coordinate_unit=coordinate_unit)


def variogram(model):
    if model["kind"] == "linear":
        return spatial.LinearVariogram(nugget=model["nugget"], slope=model["slope"])
    return spatial.SphericalVariogram(nugget=model["nugget"], partial_sill=model["partial_sill"],
                                      correlation_range=model["range"])


SQUARE = polygon([[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]])
CELL = spatial.Grid(x=(1,), y=(1,), values=(3,), crs="SYNTHETIC:CARTESIAN",
                    coordinate_unit="m", value_unit="u")
POINTS = spatial.SampleSet(samples=(spatial.Sample(x=0, y=0, value=0),
                                    spatial.Sample(x=2, y=0, value=10)),
                           crs="SYNTHETIC:CARTESIAN", coordinate_unit="m", value_unit="u")
TARGET = spatial.GridGeometry(x=(0.5,), y=(0,), crs="SYNTHETIC:CARTESIAN", coordinate_unit="m")


class SpatialApiTests(unittest.TestCase):
    def test_invalid_first_arguments_raise_wellkit_error(self):
        wrong_record = spatial.Sample(x=0, y=0, value=1)
        calls = (
            (spatial.subtract, (CELL,), {}),
            (spatial.polygon_area, (), {}),
            (spatial.interpolate, (TARGET, spatial.IDW(power=2, max_neighbors=2)), {}),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)

    def assert_close(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for a, e in zip(actual, expected):
            if e is None:
                self.assertIsNone(a)
            else:
                self.assertTrue(math.isclose(a, e, rel_tol=1e-12, abs_tol=1e-12), (a, e))

    def assert_rejects(self, code, call, *args, **kwargs):
        with self.assertRaises(WellkitError) as raised:
            call(*args, **kwargs)
        self.assertEqual(raised.exception.code, code)
        self.assertRegex(raised.exception.code, r"^[a-z][a-z0-9_]*$")
        self.assertTrue(raised.exception.field)
        self.assertIn("Expected ", str(raised.exception))

    def assert_grid(self, result, expected):
        self.assertIsInstance(result, spatial.Grid)
        self.assertEqual(result.x, tuple(expected["x"]))
        self.assertEqual(result.y, tuple(expected["y"]))
        self.assertEqual((result.crs, result.coordinate_unit, result.value_unit),
                         (expected["crs"], expected["coordinate_unit"], expected["value_unit"]))
        self.assert_close(result.values, expected["values"])

    def test_subtract(self):
        for case in successes("subtract-aligned"):
            with self.subTest(case=case["id"]):
                result = spatial.subtract(grid(case["input"]["a"]), grid(case["input"]["b"]))
                self.assert_grid(result, case["expected"]["grid"])
        other = dataclasses.replace(CELL, crs="EPSG:32620")
        self.assert_rejects("crs_mismatch", spatial.subtract, CELL, other)

    def test_resample_bilinear(self):
        for case in successes("bilinear-resample"):
            with self.subTest(case=case["id"]):
                data = case["input"]
                result = spatial.resample_bilinear(grid(data["source"]), geometry(data["destination"]))
                self.assert_grid(result, case["expected"]["grid"])
        target = spatial.GridGeometry(x=(1,), y=(1,), crs="SYNTHETIC:CARTESIAN",
                                      coordinate_unit="ft")
        self.assert_rejects("coordinate_unit_mismatch", spatial.resample_bilinear, CELL, target)

    def test_interpolate_idw(self):
        for case in successes("idw"):
            with self.subTest(case=case["id"]):
                data, options = case["input"], dict(case["input"]["options"])
                if options.get("max_neighbors") is None:  # the fixtures' "all samples"
                    options["max_neighbors"] = max(len(data["source"]["samples"]), options.get("min_neighbors", 1))
                method = spatial.IDW(power=options.pop("exponent", 2.0), **options)
                result = spatial.interpolate(samples(data["source"]), geometry(data["destination"]),
                                             method)
                self.assert_grid(result, case["expected"]["grid"])
        self.assert_rejects("invalid_options", spatial.interpolate, POINTS, TARGET,
                            spatial.IDW(power=0, max_neighbors=2))

    def test_interpolate_thin_plate(self):
        for case in successes("thin-plate"):
            with self.subTest(case=case["id"]):
                data = case["input"]
                result = spatial.interpolate(samples(data["source"]), geometry(data["destination"]),
                                             spatial.ThinPlate(**{"max_neighbors": 12, **data["options"]}))
                self.assert_grid(result, case["expected"]["grid"])
        collinear = dataclasses.replace(POINTS, samples=POINTS.samples + (
            spatial.Sample(x=4, y=0, value=20),))
        target = dataclasses.replace(TARGET, y=(1,))
        self.assert_rejects("singular_system", spatial.interpolate, collinear, target,
                            spatial.ThinPlate(max_neighbors=12))

    def test_interpolate_kriging(self):
        for case in successes("ordinary-kriging"):
            with self.subTest(case=case["id"]):
                data = case["input"]
                method = spatial.Kriging(variogram=variogram(data["model"]),
                                         **{"max_neighbors": 12, **data["options"]})
                result = spatial.interpolate(samples(data["source"]), geometry(data["destination"]),
                                             method)
                self.assert_grid(result, case["expected"]["grid"])
        method = spatial.Kriging(variogram=spatial.SphericalVariogram(
            nugget=0, partial_sill=1, correlation_range=0), max_neighbors=12)
        self.assert_rejects("invalid_model", spatial.interpolate, POINTS, TARGET, method)
        self.assert_rejects("invalid_model", spatial.interpolate, POINTS, TARGET,
                            spatial.Kriging(variogram={"kind": "linear"}, max_neighbors=12))
        self.assert_rejects("invalid_method", spatial.interpolate, POINTS, TARGET, "idw")

    def test_mask_centers_and_polygon_area(self):
        for case in successes("polygon-mask-area"):
            with self.subTest(case=case["id"]):
                data = case["input"]
                shape = data["polygon"]
                region = polygon(shape["rings"], shape["crs"], shape["coordinate_unit"])
                if "area" in case["expected"]:
                    self.assertEqual(spatial.polygon_area(region), case["expected"]["area"])
                else:
                    self.assert_grid(spatial.mask_centers(grid(data["grid"]), region),
                                     case["expected"]["grid"])
        bow_tie = polygon([[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]])
        self.assert_rejects("invalid_polygon", spatial.polygon_area, bow_tie)
        feet = dataclasses.replace(CELL, coordinate_unit="ft")
        self.assert_rejects("coordinate_unit_mismatch", spatial.mask_centers, feet, SQUARE)

    def test_coverage_integral(self):
        for case in successes("coverage-integral"):
            with self.subTest(case=case["id"]):
                data, expected = case["input"], case["expected"]["result"]
                shape = data["polygon"]
                result = spatial.coverage_integral(
                    grid(data["grid"]), polygon(shape["rings"], shape["crs"],
                                                shape["coordinate_unit"]),
                    x_edges=tuple(data["x_edges"]), y_edges=tuple(data["y_edges"]))
                whole = spatial.polygon_area(polygon(shape["rings"], shape["crs"],
                                                     shape["coordinate_unit"]))
                self.assertEqual(result, spatial.CoverageIntegral(
                    covered_area=expected["covered_area"], integral=expected["integral"],
                    uncovered_area=result.uncovered_area,
                    has_coverage=expected["has_coverage"], crs=expected["crs"],
                    coordinate_unit=expected["area_unit"]["coordinate_unit"],
                    value_unit=expected["integral_unit"]["value_unit"]))
                self.assertAlmostEqual(result.covered_area + result.uncovered_area, whole, places=12)
        self.assert_rejects("invalid_edges", spatial.coverage_integral, CELL, SQUARE,
                            x_edges=(0, 3), y_edges=(0, 2))

    def test_overlay(self):
        data = fixture("overlay")
        shapes = {name: polygon(rings, data["crs"], data["coordinate_unit"])
                  for name, rings in data["polygons"].items()}
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                result = spatial.overlay(shapes[case["left"]], shapes[case["right"]],
                                         operation=case["operation"])
                expected = tuple(polygon(rings, data["crs"], data["coordinate_unit"])
                                 for rings in case["expected"])
                self.assertEqual(result, expected)
                self.assertEqual(math.fsum(map(spatial.polygon_area, result)), case["area"])
        self.assert_rejects("invalid_operation", spatial.overlay, SQUARE, SQUARE, operation="xor")

    def test_contours(self):
        for case in fixture("contours")["cases"]:
            with self.subTest(case=case["id"]):
                surface = spatial.Grid(x=tuple(case["x"]), y=tuple(case["y"]),
                                       values=tuple(v for row in case["values"] for v in row),
                                       crs="SYNTHETIC:CARTESIAN", coordinate_unit="m",
                                       value_unit="u")
                result = spatial.contours(surface, levels=tuple(case["levels"]),
                                          saddle=case["saddle"])
                self.assertEqual([{"level": line.level, "closed": line.closed,
                                   "points": [list(p) for p in line.points]} for line in result],
                                 case["expected"])
        plane = spatial.Grid(x=(0, 1), y=(0, 1), values=(0, 1, 0, 1), crs="SYNTHETIC:CARTESIAN",
                             coordinate_unit="m", value_unit="u")
        self.assert_rejects("invalid_saddle", spatial.contours, plane, levels=(0.5,),
                            saddle="center")
        self.assert_rejects("invalid_grid", spatial.contours,
                            dataclasses.replace(plane, values=(0, 1, 0)), levels=(0.5,),
                            saddle="high")

    def test_wrong_input_types_raise_library_error(self):
        self.assert_rejects("invalid_grid", spatial.subtract, {"x": [1]}, CELL)
        self.assert_rejects("invalid_grid", spatial.subtract,
                            dataclasses.replace(CELL, x=1), CELL)
        self.assert_rejects("invalid_number", spatial.subtract,
                            dataclasses.replace(CELL, values=(True,)), CELL)
        self.assert_rejects("invalid_samples", spatial.interpolate, [], TARGET,
                            spatial.IDW(power=2, max_neighbors=2))
        self.assert_rejects("invalid_polygon", spatial.polygon_area,
                            dataclasses.replace(SQUARE, exterior=None))

    def test_results_serialize_to_json(self):
        result = spatial.interpolate(POINTS, TARGET, spatial.Kriging(
            variogram=spatial.LinearVariogram(nugget=0, slope=1), max_neighbors=12))
        self.assertEqual(json.loads(json.dumps(dataclasses.asdict(result)))["values"], [2.5])
        pieces = spatial.overlay(SQUARE, SQUARE, operation="intersection")
        self.assertEqual(json.loads(json.dumps([dataclasses.asdict(p) for p in pieces]))[0]["exterior"][0],
                         [0.0, 0.0])
        line = spatial.contours(dataclasses.replace(CELL, x=(0, 1), y=(0, 1), values=(0, 1, 0, 1)),
                                levels=(0.5,), saddle="high")[0]
        self.assertEqual(dataclasses.asdict(line)["points"], ((0.5, 0), (0.5, 1)))


if __name__ == "__main__":
    unittest.main()
