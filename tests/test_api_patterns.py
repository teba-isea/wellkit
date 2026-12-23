from dataclasses import FrozenInstanceError, asdict
from datetime import date
from importlib.util import find_spec
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

from wellkit import WellkitError, patterns

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def case(name):
    return json.loads((CASES / f"pattern-{name}.json").read_text())


def day(value):
    return None if value is None else date.fromisoformat(value)


class PatternsApiTests(unittest.TestCase):
    def assertRejected(self, code, operation, *args, **kwargs):
        with self.assertRaises(WellkitError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_invalid_first_arguments_raise_wellkit_error(self):
        wrong_record = patterns.PatternKey("S", "A")
        selection = patterns.Selection.of_pattern(wrong_record, ("C",))
        calls = (
            (patterns.assign_monthly, ((),), {}),
            (patterns.allocate_monthly, ((),), dict(volume_unit="bbl")),
            (patterns.aggregate_monthly, (selection, patterns.Sum()), dict(unit="bbl")),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)
        if find_spec("geographiclib") is not None:
            backend = patterns.GeographicLibBackend()
            for value in (None, wrong_record, [wrong_record]):
                for operation, args in ((backend.inverse, (0, 1, 1)), (backend.polygon_area, ())):
                    with self.subTest(operation=operation.__name__, value=value):
                        with self.assertRaises(WellkitError):
                            operation(value, *args)

    def test_public_names(self):
        for name in patterns.__all__:
            self.assertTrue(hasattr(patterns, name), name)
        for retired in ("monthly_sum", "monthly_average", "MonthlyVolume", "union", "intersect",
                        "filter_completions", "select_pattern"):
            self.assertNotIn(retired, patterns.__all__)

    def allocation_inputs(self):
        data = case("allocation")
        memberships = [patterns.Membership(**dict(row, start=day(row["start"]), stop=day(row["stop"])))
                       for row in data["memberships"]]
        volumes = [patterns.CompletionVolume(**dict(row, month=day(row["month"])))
                   for row in data["observations"]]
        return data, memberships, volumes

    def test_assign_monthly_returns_active_memberships(self):
        _, memberships, _ = self.allocation_inputs()
        rows = patterns.assign_monthly([date(2024, 2, 1), date(2024, 3, 1)], memberships)
        self.assertEqual([(r.month, r.completion_id, r.pattern_id, r.factor) for r in rows[:3]],
                         [(date(2024, 2, 1), "C1", "A", .6), (date(2024, 2, 1), "C1", "B", .4),
                          (date(2024, 2, 1), "C2", "A", 0)])
        self.assertEqual([(r.completion_id, r.pattern_id, r.factor) for r in rows if r.month.month == 3],
                         [("C1", "A", .2), ("C1", "B", .4), ("C3", "A", None), ("C4", "A", 1)])
        self.assertRejected("duplicate_month", patterns.assign_monthly,
                            [date(2024, 2, 1), date(2024, 2, 1)], memberships)

    def test_allocate_monthly_matches_spec_case(self):
        data, memberships, volumes = self.allocation_inputs()
        rows = patterns.allocate_monthly(volumes, memberships, volume_unit=data["volume_unit"])
        self.assertEqual(len(rows), len(data["expected"]))
        for row, expected in zip(rows, data["expected"]):
            self.assertEqual((row.month.isoformat(), row.completion_id, row.pattern_id, row.volume_unit),
                             (expected["month"], expected["completion_id"], expected["pattern_id"], "m3"))
            for name in ("production", "injection"):
                if expected[name] is None:
                    self.assertIsNone(getattr(row, name))
                else:
                    self.assertTrue(math.isclose(getattr(row, name), expected[name], abs_tol=1e-12))
        self.assertRejected("missing_membership", patterns.allocate_monthly,
                            [patterns.CompletionVolume(date(2023, 1, 1), "C1", 1, 1)], memberships,
                            volume_unit="m3")
        self.assertRejected("invalid_date", patterns.CompletionVolume, date(2024, 2, 2), "C1", 1, 1)

    def selection(self, data):
        picks = [patterns.Selection.of_pattern(patterns.PatternKey(s, p), ids) for s, p, ids in data["patterns"]]
        return picks[0].union(picks[1]).union(picks[2])

    def test_selection_algebra(self):
        a, b = patterns.PatternKey("S", "A"), patterns.PatternKey("S", "B")
        left = patterns.Selection.of_pattern(a, ["C1", "C2"])
        right = patterns.Selection.of_pattern(a, ["C2", "C3"]).union(
            patterns.Selection.of_pattern(b, ["C1"]))
        self.assertEqual(left.union(right).members,
                         ((a, ("C1", "C2", "C3")), (b, ("C1",))))
        self.assertEqual(left.intersect(right).members, ((a, ("C2",)),))
        self.assertEqual(right.restrict(["C1"]).members, ((b, ("C1",)),))
        many = [patterns.Selection.of_pattern(patterns.PatternKey("S", str(n)), ["C"]) for n in range(6)]
        result = many[0]
        for other in many[1:5]:
            result = result.union(other)
        self.assertRejected("selection_scope", result.union, many[5])

    def test_selection_json_preserves_canonical_members(self):
        key = patterns.PatternKey("S", "A")
        selection = patterns.Selection.of_pattern(key, ["C2", "C1", "C1"])
        decoded = json.loads(json.dumps(asdict(selection)))
        self.assertEqual(decoded, {"members": [[{"set_id": "S", "pattern_id": "A"}, ["C1", "C2"]]]})

    def test_aggregate_monthly_sum_and_mean_match_spec_case(self):
        data = case("aggregation")
        rows = [patterns.MonthlyContribution(day(m), patterns.PatternKey(s, p), c, r, v)
                for m, s, p, c, r, v in data["contributions"]]
        selection = self.selection(data)
        reducers = ((patterns.Sum(), 3), (patterns.Mean(zero_policy="include"), 4),
                    (patterns.Mean(zero_policy="exclude"), 5))
        for reducer, column in reducers:
            with self.subTest(reducer=reducer):
                result = patterns.aggregate_monthly(rows, selection, reducer, unit=data["unit"])
                self.assertEqual(len(result), len(data["expected"]))
                for row, expected in zip(result, data["expected"]):
                    self.assertEqual((row.month.isoformat(), row.pattern.set_id, row.pattern.pattern_id),
                                     tuple(expected[:3]))
                    if expected[column] is None:
                        self.assertIsNone(row.value)
                    else:
                        self.assertTrue(math.isclose(row.value, expected[column], abs_tol=1e-12))
                    self.assertEqual((row.missing_contributions, row.zero_contributions),
                                     tuple(expected[7:]))
        self.assertEqual(asdict(patterns.Mean(zero_policy="exclude")), {"zero_policy": "exclude"})
        with self.assertRaises(FrozenInstanceError):
            patterns.Mean(zero_policy="include").zero_policy = "exclude"
        self.assertRejected("invalid_zero_policy", patterns.Mean, zero_policy="ignore")
        self.assertRejected("invalid_reducer", patterns.aggregate_monthly, rows, selection, "sum", unit="m3")
        with self.assertRaises(TypeError):
            patterns.Mean()

    def test_planar_geometry_matches_spec_case(self):
        data = case("geometry")
        members = [patterns.ProjectedMember(*row) for row in data["members"]]
        result = patterns.planar_geometry(members, coordinate_space="projected", length_unit="m",
                                          center_role="injector")
        self.assertIsInstance(result, patterns.PlanarGeometry)
        self.assertEqual(result.contour, tuple(map(tuple, data["expected_contour"])))
        self.assertEqual((result.area, result.length_unit, result.area_unit), (12, "m", "m2"))
        self.assertEqual(len(result.distances), len(data["expected_distances"]))
        for row in result.distances:
            self.assertAlmostEqual(row.distance, data["expected_distances"][row.member_id], delta=1e-12)
        self.assertRejected("ambiguous_center", patterns.planar_geometry, members,
                            coordinate_space="projected", length_unit="m", center_role="producer")
        self.assertRejected("invalid_unit", patterns.planar_geometry, members,
                            coordinate_space="projected", length_unit="mi", center_role="injector")

    def test_geodesic_geometry_with_injected_backend(self):
        data = case("geodesic")

        class Flat:
            a, f, name = 6378137.0, 1 / 298.257223563, "flat test chart"

            def inverse(self, lat1, lon1, lat2, lon2):
                distance = math.hypot(lat2 - lat1, lon2 - lon1) * 100
                azimuth = math.degrees(math.atan2(lon2 - lon1, lat2 - lat1)) if distance else 0.0
                return patterns.InverseGeodesic(distance, azimuth)

            def polygon_area(self, vertices):
                return 1e4

        members = [patterns.GeographicMember(*row) for row in data["members"]]
        result = patterns.geodesic_geometry(members, backend=Flat(), center_role="injector",
                                            datum="WGS84", angular_unit="degree")
        self.assertIsInstance(result, patterns.GeodesicGeometry)
        self.assertEqual(result.contour, tuple(map(tuple, data["contour"])))
        self.assertEqual((result.area_m2, result.backend_name, result.datum), (1e4, "flat test chart", "WGS84"))
        self.assertEqual([d.distance_m for d in result.distances], [0, 100, 100, 100 * math.sqrt(2)])
        self.assertRejected("invalid_reference", patterns.geodesic_geometry, members, backend=Flat(),
                            center_role="injector", datum="NAD27", angular_unit="degree")
        far = members + [patterns.GeographicMember("X", "producer", 5, 5)]
        self.assertRejected("nonlocal_pattern", patterns.geodesic_geometry, far, backend=Flat(),
                            center_role="injector", datum="WGS84", angular_unit="degree")

    @unittest.skipUnless(find_spec("geographiclib") is not None, "optional GeographicLib not installed")
    def test_geodesic_geometry_with_geographiclib(self):
        data = case("geodesic")
        members = [patterns.GeographicMember(*row) for row in data["members"]]
        result = patterns.geodesic_geometry(members, backend=patterns.GeographicLibBackend(),
                                            center_role="injector", datum="WGS84", angular_unit="degree")
        self.assertTrue(math.isclose(result.area_m2, data["area_m2_reference"], rel_tol=1e-9))
        east = next(d for d in result.distances if d.member_id == "E")
        self.assertTrue(math.isclose(east.distance_m, data["equator_distance_m"], rel_tol=1e-12))

    def test_import_stays_free_of_geographiclib_and_missing_backend_is_explicit(self):
        script = '''
import importlib.abc, sys
class Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "geographiclib" or fullname.startswith("geographiclib."):
            raise ModuleNotFoundError("optional library deliberately unavailable", name=fullname)
sys.meta_path.insert(0, Blocker())
from wellkit import WellkitError, patterns
assert not any(k == "geographiclib" or k.startswith("geographiclib.") for k in sys.modules)
try:
    patterns.GeographicLibBackend()
except WellkitError as error:
    assert error.code == "optional_backend_missing", error.code
else:
    raise AssertionError("backend construction must require the optional dependency")
'''
        subprocess.run([sys.executable, "-I", "-c", script], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
