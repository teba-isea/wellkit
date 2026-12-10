from dataclasses import FrozenInstanceError
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.fronts import FrontError, TimedPoint, TimedPath, fronts_at_times
from petro_methods._kernels.patterns.streamlines import RadialWell, trace_streamlines

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-fronts.json"


class PatternFrontTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.paths = [TimedPath(row["path_id"], [TimedPoint(*p) for p in row["samples"]],
                                row["end_kind"], row["target_id"]) for row in self.data["paths"]]

    def fronts(self, paths=None, times=None, **options):
        return fronts_at_times(self.paths if paths is None else paths,
                               self.data["times"] if times is None else times,
                               **dict(self.data["units"], **options))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(FrontError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_portable_fixture_through_public_api(self):
        result = self.fronts(reversed(self.paths), iter(self.data["times"]))
        self.assertEqual(result, self.fronts())
        self.assertEqual((result.length_unit, result.time_unit), ("m", "day"))
        self.assertEqual(len(result.fronts), len(self.data["times"]))
        for front, time, expected in zip(result.fronts, self.data["times"], self.data["expected"]):
            self.assertEqual(front.time, time)
            actual = [[p.path_id, list(p.point) if p.point is not None else None,
                       p.status, p.target_id] for p in front.positions]
            self.assertEqual(actual, expected)

    def test_time_interpolation_uses_bracketing_segment_not_distance(self):
        path = self.paths[0]
        result = self.fronts([path], [2, 3.5, 5, 6, 9]).fronts
        self.assertEqual([f.positions[0].point for f in result],
                         [(0, 0), (3, 0), (6, 0), (6, 2), (6, 8)])
        # A stationary segment is valid despite strictly increasing time.
        path = TimedPath("fixed", [TimedPoint(0, 7, -3), TimedPoint(4, 7, -3)], "incomplete")
        self.assertEqual(self.fronts([path], [1]).fronts[0].positions[0].point, (7, -3))

    def test_missing_samples_block_only_adjacent_segments(self):
        path = TimedPath("gap", [TimedPoint(0, None, None), TimedPoint(1, 0, 0),
                                 TimedPoint(2, 4, 0), TimedPoint(3, None, None)], "incomplete")
        rows = [f.positions[0] for f in self.fronts([path], [0, .5, 1, 1.5, 2, 2.5, 3, 4]).fronts]
        self.assertEqual([r.status for r in rows], ["missing_position", "missing_position", "sample",
                         "interpolated", "sample", "missing_position", "missing_position", "beyond_data"])
        self.assertEqual(rows[3].point, (2, 0))
        self.assertTrue(all(row.point is None for row in [rows[i] for i in (0, 1, 5, 6, 7)]))

    def test_single_sample_terminal_precedence_and_no_extrapolation(self):
        for kind, target, exact, after in (("arrived", "P", "arrived", "after_arrival"),
                                          ("terminated", None, "terminated", "after_termination"),
                                          ("incomplete", None, "last_sample", "beyond_data")):
            with self.subTest(kind=kind):
                path = TimedPath("one", [TimedPoint(2, 3, 4)], kind, target)
                before, at, beyond = [f.positions[0] for f in self.fronts([path], [1, 2, 3]).fronts]
                self.assertEqual((before.status, before.point), ("not_started", None))
                self.assertEqual((at.status, at.point), (exact, (3, 4)))
                self.assertEqual((beyond.status, beyond.point), (after, None))
                self.assertEqual(beyond.target_id, target)

    def test_units_and_time_origin_transformations(self):
        base = self.fronts([self.paths[0]])
        for unit, scale in (("km", .001), ("ft", 1/.3048)):
            samples = [TimedPoint(p.time, p.x*scale, p.y*scale) for p in self.paths[0].samples]
            changed = self.fronts([TimedPath("A", samples, "arrived", "P")], length_unit=unit)
            self.assertEqual(changed.length_unit, unit)
            for actual, expected in zip(changed.fronts, base.fronts):
                a, e = actual.positions[0], expected.positions[0]
                self.assertEqual(a.status, e.status)
                if e.point is None:
                    self.assertIsNone(a.point)
                else:
                    for value, original in zip(a.point, e.point):
                        self.assertAlmostEqual(value, original*scale, delta=1e-12)
        samples = [TimedPoint(p.time*24+48, p.x, p.y) for p in self.paths[0].samples]
        shifted = self.fronts([TimedPath("A", samples, "arrived", "P")],
                              [t*24+48 for t in self.data["times"]], time_unit="h")
        self.assertEqual([f.positions for f in shifted.fronts], [f.positions for f in base.fronts])
        # Changing a label alone leaves numeric coordinates and times untouched.
        self.assertEqual(self.fronts(time_unit="s", length_unit="ft").fronts, self.fronts().fronts)

    def test_streamline_entry_point_composes_with_explicit_caller_times(self):
        result = trace_streamlines([RadialWell("I", 0, 0, 100), RadialWell("P", 10, 0, -100)],
                                   coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                                   bounds=(-5, -5, 20, 5), seed_count=1, seed_radius=1,
                                   step=2, stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12)
        line, = result.lines
        # This table is supplied by the caller, not calculated from rate/geometry.
        supplied_times = [0, 2, 4, 6, 8, 9]
        timed = TimedPath("I/0", [TimedPoint(t, *p) for t, p in zip(supplied_times, line.points)],
                          "arrived", line.target_id)
        rows = [f.positions[0] for f in self.fronts([timed], [1, 8.5, 9, 10]).fronts]
        self.assertEqual([r.point for r in rows], [(2, 0), (9.25, 0), (9.5, 0), None])
        self.assertEqual([r.status for r in rows], ["interpolated", "interpolated", "arrived", "after_arrival"])

    def test_input_snapshots_empty_inputs_and_immutable_results(self):
        samples = [TimedPoint(0, 0, 0), TimedPoint(1, 2, 0)]
        path = TimedPath("p", samples, "incomplete")
        samples.clear()
        self.assertEqual(len(path.samples), 2)
        result = self.fronts([path], [.5])
        with self.assertRaises(FrozenInstanceError):
            result.fronts[0].positions[0].status = "changed"
        self.assertEqual(self.fronts([], [0]).fronts[0].positions, ())
        self.assertEqual(self.fronts(times=[]).fronts, ())

    def test_large_coordinates_and_time_resolution(self):
        path = TimedPath("large", [TimedPoint(0, -1e308, 1e308),
                                   TimedPoint(1e308, 1e308, 1e308)], "incomplete")
        row = self.fronts([path], [5e307]).fronts[0].positions[0]
        self.assertEqual(row.point, (0, 1e308))
        # Distinct integers that collapse to one float time cannot define a segment.
        self.assertCode("nonincreasing_time", TimedPath, "p",
                        [TimedPoint(2**54, 0, 0), TimedPoint(2**54+1, 1, 0)], "incomplete")
        self.assertCode("nonincreasing_time", self.fronts, times=[2**54, 2**54+1])

    def test_invalid_times_samples_and_terminal_metadata(self):
        for value in (None, True, "1", -1, math.nan, math.inf, 10**1000):
            self.assertCode("invalid_time", TimedPoint, value, 0, 0)
            self.assertCode("invalid_time", self.fronts, times=[value])
        for value in (True, "0", math.nan, math.inf, 10**1000):
            self.assertCode("invalid_coordinate", TimedPoint, 0, value, 0)
        self.assertCode("invalid_coordinate", TimedPoint, 0, None, 0)
        self.assertCode("invalid_sample", TimedPath, "p", [None], "incomplete")
        self.assertCode("invalid_sample", TimedPath, "p", None, "incomplete")
        for times in ([1, 1], [2, 1]):
            self.assertCode("nonincreasing_time", TimedPath, "p", [TimedPoint(t, 0, 0) for t in times], "incomplete")
            self.assertCode("nonincreasing_time", self.fronts, times=times)
        self.assertCode("invalid_identity", TimedPath, " ", [], "incomplete")
        for kind in ("arrived", "terminated", "unknown"):
            self.assertCode("invalid_termination", TimedPath, "p", [], kind)
        for kind in ("arrived", "terminated"):
            self.assertCode("invalid_termination", TimedPath, "p", [TimedPoint(0, None, None)], kind)
        self.assertCode("invalid_identity", TimedPath, "p", [TimedPoint(0, 0, 0)], "arrived")
        self.assertCode("invalid_termination", TimedPath, "p", [TimedPoint(0, 0, 0)], "terminated", "P")
        self.assertCode("invalid_path", self.fronts, [None])
        self.assertCode("duplicate_path", self.fronts, self.paths+self.paths[:1])
        self.assertCode("invalid_input", self.fronts, times=2)
        self.assertCode("invalid_unit", self.fronts, time_unit="years")
        self.assertCode("invalid_unit", self.fronts, length_unit="degrees")
        self.assertCode("invalid_coordinate_space", self.fronts, coordinate_space="WGS84")
        with self.assertRaises(TypeError):
            fronts_at_times(self.paths, [0], length_unit="m", coordinate_space="projected")
