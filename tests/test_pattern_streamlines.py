import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.streamlines import RadialWell, StreamlineError, trace_streamlines

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-streamlines.json"


class PatternStreamlineTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.wells = [RadialWell(*row) for row in self.data["wells"]]
        self.settings = self.data["settings"]

    def trace(self, wells=None, **changes):
        return trace_streamlines(self.wells if wells is None else wells,
                                 **dict(self.settings, **changes))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(StreamlineError) as caught:
            operation(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_analytic_horizontal_fixture_through_api(self):
        result = self.trace(iter(self.wells))
        line, = result.lines
        expected = self.data["expected"]
        self.assertEqual(line.points, tuple(map(tuple, expected["points"])))
        self.assertEqual((line.termination, line.target_id, line.steps),
                         (expected["termination"], expected["target_id"], expected["steps"]))
        self.assertEqual((line.source_id, line.seed_index), ("I", 0))
        self.assertEqual((result.length_unit, result.rate_unit, result.cancelled), ("m", "m3/day", False))
        self.assertEqual(result, self.trace(reversed(self.wells)))
        # Inside (0,10), Fx = 100/x + 100/(10-x) > 0 and Fy = 0.
        for x, y in line.points:
            self.assertGreater(100 / x + 100 / (10 - x), 0)
            self.assertEqual(y, 0)

    def test_segment_capture_cannot_jump_over_producer(self):
        line, = self.trace(step=50).lines
        self.assertEqual(line.points, ((1, 0), (9.5, 0)))
        self.assertEqual((line.steps, line.target_id, line.termination), (1, "P", "producer_reached"))
        # First of two collinear sinks wins, regardless of identity order.
        wells = self.wells + [RadialWell("A", 15, 0, -100)]
        self.assertEqual(self.trace(wells, step=50).lines[0].target_id, "P")

    def test_boundary_max_steps_and_outside_seed(self):
        line, = self.trace(self.wells[:1], bounds=[-5, -5, 5, 5], step=3).lines
        self.assertEqual(line.points, ((1, 0), (4, 0), (5, 0)))
        self.assertEqual((line.termination, line.target_id, line.steps), ("boundary", None, 2))
        line, = self.trace(max_steps=3).lines
        self.assertEqual((line.points[-1], line.termination, line.steps), ((7, 0), "max_steps", 3))
        line, = self.trace(bounds=[-0.1, -0.1, 0.1, 0.1]).lines
        self.assertEqual((line.termination, line.steps), ("outside_bounds", 0))
        self.assertEqual(line.points, ((1, 0),))
        # Well wins an exact tie with the rectangular boundary.
        line, = self.trace(bounds=[-5, -5, 9.5, 5], step=50).lines
        self.assertEqual((line.termination, line.target_id), ("producer_reached", "P"))

    def test_seeds_uniform_and_single_source_radial_lines(self):
        result = self.trace(self.wells[:1], seed_count=4, max_steps=1, step=1)
        expected = [(1, 0), (0, 1), (-1, 0), (0, -1)]
        self.assertEqual([line.seed_index for line in result.lines], list(range(4)))
        for line, (x, y) in zip(result.lines, expected):
            self.assertAlmostEqual(line.points[0][0], x, delta=1e-14)
            self.assertAlmostEqual(line.points[0][1], y, delta=1e-14)
            self.assertAlmostEqual(line.points[-1][0], 2*x, delta=1e-14)
            self.assertAlmostEqual(line.points[-1][1], 2*y, delta=1e-14)
        # The pair has four reflection-symmetric seeds; transverse paths bend.
        pair = self.trace(seed_count=4, max_steps=3, step=.1)
        upper, lower = pair.lines[1], pair.lines[3]
        self.assertGreater(upper.points[-1][0], upper.points[0][0])
        for a, b in zip(upper.points, lower.points):
            self.assertAlmostEqual(a[0], b[0], delta=1e-14)
            self.assertAlmostEqual(a[1], -b[1], delta=1e-14)

    def test_translation_rotation_length_and_rate_scaling(self):
        base = self.trace().lines[0]
        translated = [RadialWell(w.well_id, w.x + 1000, w.y - 2000, w.rate) for w in self.wells]
        line, = self.trace(translated, bounds=[995, -2005, 1020, -1995]).lines
        self.assertEqual(line.points, tuple((x + 1000, y - 2000) for x, y in base.points))
        # Rotate pair by 90 degrees; seed index 1 points along the pair's axis.
        rotated = [RadialWell(w.well_id, -w.y, w.x, w.rate) for w in self.wells]
        line = self.trace(rotated, seed_count=4, bounds=[-5, -5, 5, 20]).lines[1]
        self.assertEqual(line.termination, "producer_reached")
        for actual, (x, y) in zip(line.points, base.points):
            self.assertAlmostEqual(actual[0], -y, delta=1e-13)
            self.assertAlmostEqual(actual[1], x, delta=1e-13)
        for unit, scale in (("km", .001), ("ft", 1/.3048)):
            scaled = [RadialWell(w.well_id, w.x*scale, w.y*scale, w.rate) for w in self.wells]
            line, = self.trace(scaled, length_unit=unit, bounds=[v*scale for v in self.settings["bounds"]],
                               seed_radius=scale, step=2*scale, stop_radius=.5*scale).lines
            self.assertEqual(line.termination, base.termination)
            for actual, expected in zip(line.points, base.points):
                self.assertAlmostEqual(actual[0], expected[0]*scale, delta=1e-11)
                self.assertAlmostEqual(actual[1], expected[1]*scale, delta=1e-11)
        for scale in (1e-200, 1e200, 6.289810770432105):
            wells = [RadialWell(w.well_id, w.x, w.y, w.rate*scale) for w in self.wells]
            self.assertEqual(self.trace(wells, rate_unit="bbl/day").lines[0], base)

    def test_transverse_streamfunction_converges_with_step_refinement(self):
        # Independent first integral for the equal source/sink pair in y > 0:
        # psi = atan2(y,x) - atan2(y,x-10); grad(psi) dot F = 0.
        errors = []
        for step, limit in ((.02, 100), (.01, 200), (.005, 400)):
            line = self.trace(seed_count=4, step=step, max_steps=limit).lines[1]
            self.assertEqual(line.termination, "max_steps")
            def psi(point):
                x, y = point
                return math.atan2(y, x) - math.atan2(y, x - 10)
            initial = psi(line.points[0])
            errors.append(max(abs(psi(point) - initial) for point in line.points))
        self.assertLess(errors[-1], .0006)
        self.assertTrue(.45 < errors[1] / errors[0] < .55)
        self.assertTrue(.45 < errors[2] / errors[1] < .55)

    def test_cancellation_of_field_and_relative_tolerance(self):
        coincident = [self.wells[0], RadialWell("P", 0, 0, -100)]
        line, = self.trace(coincident).lines
        self.assertEqual((line.termination, line.steps, line.points), ("stagnation", 0, ((1, 0),)))
        opposite = [self.wells[0], RadialWell("P", 0, 0, -99)]
        self.assertEqual(self.trace(opposite, cancellation_tolerance=.01).lines[0].termination, "stagnation")
        self.assertEqual(self.trace(opposite, cancellation_tolerance=0, max_steps=1).lines[0].termination,
                         "max_steps")
        two_sources = [RadialWell("A", 0, 0, 1), RadialWell("B", 2, 0, 1)]
        self.assertEqual(self.trace(two_sources).lines[0].termination, "stagnation")

    def test_cooperative_cancellation_preserves_only_completed_prefix(self):
        decisions = iter([False, False, True])
        result = self.trace(seed_count=4, cancel=lambda: next(decisions))
        self.assertTrue(result.cancelled)
        line, = result.lines
        self.assertEqual((line.termination, line.steps, line.target_id), ("cancelled", 2, None))
        self.assertEqual(line.points, ((1, 0), (3, 0), (5, 0)))
        self.assertEqual(self.trace(cancel=lambda: True).lines[0].points, ((1, 0),))
        decisions = iter([False] * 5 + [True])
        prefix = self.trace(seed_count=4, cancel=lambda: next(decisions))
        self.assertEqual([line.termination for line in prefix.lines],
                         ["producer_reached", "cancelled"])
        self.assertEqual(prefix.lines[0], self.trace().lines[0])
        self.assertCode("invalid_cancel", self.trace, cancel=lambda: 1)
        def broken_callback():
            raise OverflowError("caller failure")
        with self.assertRaisesRegex(OverflowError, "caller failure"):
            self.trace(cancel=broken_callback)

    def test_zero_rate_inactive_no_sources_and_singular_disks(self):
        self.assertEqual(self.trace([]).lines, ())
        self.assertEqual(self.trace(self.wells[1:]).lines, ())
        self.assertEqual(self.trace([RadialWell("Z", 0, 0, 0)]).lines, ())
        self.assertEqual(self.trace(self.wells + [RadialWell("Z", 1, 0, 0)]), self.trace())
        # A seed lies inside another source's disk: stop before field evaluation.
        wells = [self.wells[0], RadialWell("J", 1, 0, 100)]
        line = self.trace(wells).lines[0]
        self.assertEqual((line.termination, line.target_id, line.steps), ("source_encounter", "J", 0))
        line = self.trace([self.wells[0], RadialWell("P", 1, 0, -100)]).lines[0]
        self.assertEqual((line.termination, line.target_id, line.steps), ("producer_reached", "P", 0))

    def test_validation_before_cancellation_and_numeric_limits(self):
        for value in (True, None, "1", math.nan, math.inf, 10**1000):
            self.assertCode("invalid_number", RadialWell, "I", value, 0, 1)
            self.assertCode("invalid_number", RadialWell, "I", 0, 0, value)
        self.assertCode("invalid_identity", RadialWell, " ", 0, 0, 1)
        self.assertCode("invalid_input", self.trace, None, bounds=None)
        self.assertCode("invalid_well", self.trace, [{}])
        self.assertCode("duplicate_well", self.trace, self.wells + self.wells[:1], cancel=lambda: True)
        for bounds in ([], [1, 0, 1, 1], [0, 1, 1, 0], [0, 0, 1, math.inf]):
            self.assertCode("invalid_bounds", self.trace, bounds=bounds)
        for name in ("step", "stop_radius", "seed_radius"):
            self.assertCode("invalid_setting", self.trace, **{name: 0})
        self.assertCode("invalid_setting", self.trace, seed_radius=.5)
        self.assertCode("invalid_setting", self.trace, cancellation_tolerance=1)
        self.assertCode("invalid_setting", self.trace, cancellation_tolerance=-1)
        for name, value in (("seed_count", True), ("seed_count", 0), ("seed_count", 1025),
                            ("max_steps", 0), ("max_steps", 100001), ("max_steps", 1.0)):
            self.assertCode("invalid_limit", self.trace, **{name: value})
        self.assertCode("invalid_limit", self.trace, seed_count=1024, max_steps=100000)
        self.assertCode("invalid_cancel", self.trace, cancel=True)
        self.assertCode("invalid_coordinate_space", self.trace, coordinate_space="WGS84")
        self.assertCode("invalid_unit", self.trace, length_unit="degrees")
        self.assertCode("invalid_unit", self.trace, rate_unit="unknown")
        huge = [RadialWell("I", 1e308, 0, 1)]
        self.assertCode("nonfinite_result", self.trace, huge, seed_radius=1e308)
        line, = self.trace([RadialWell("I", 1e20, 0, 1)], seed_radius=1e5,
                          bounds=[0, -1, 2e20, 1], step=1).lines
        self.assertEqual(line.termination, "no_progress")
