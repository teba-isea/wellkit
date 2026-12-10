from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.multiwell_time import (
    MultiwellModel, MultiwellTimeError, integrate_path, seed_outcomes, time_streamline,
    velocity_at,
)
from petro_methods._kernels.patterns.streamlines import RadialWell, Streamline, trace_streamlines
from petro_methods._kernels.patterns.fronts import fronts_at_times
from petro_methods._kernels.patterns.sweep_allocation import Injector, Producer
from petro_methods._kernels.patterns.weighted_allocation import allocate_equal_seeds
from petro_methods._kernels.patterns.travel_time import RadialInjector, radial_travel_time

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-multiwell-time.json"


class MultiwellTimeTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.wells = tuple(RadialWell(*row) for row in self.data["wells"])
        self.model = MultiwellModel(wells=self.wells, **self.data["model"])
        self.settings = self.data["integration"]

    def integrate(self, points, model=None, **settings):
        return integrate_path(self.model if model is None else model, points,
                              **dict(self.settings, **settings))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(MultiwellTimeError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    @staticmethod
    def polynomial(x):
        # Independent exact rational primitive for L=10 and k=2.
        x = Fraction(x)
        return (5*x*x - x*x*x/3)/20

    def arc(self, segments):
        alpha = self.data["arc"]["angle_exclusion"]
        radius = self.data["arc"]["radius"]
        return [(radius+radius*math.cos(theta), radius*math.sin(theta))
                for theta in [math.pi-alpha-(math.pi-2*alpha)*i/segments
                              for i in range(segments+1)]]

    def test_analytic_polynomial_fixture_through_public_api(self):
        oracle = self.data["axis"]
        timing = self.integrate(iter(oracle["points"]))
        expected = float(self.polynomial(9)-self.polynomial(1))
        self.assertEqual(expected, oracle["time"])
        self.assertAlmostEqual(timing.elapsed_time, expected, delta=1e-12)
        self.assertAlmostEqual(timing.distance, oracle["distance"], delta=1e-12)
        self.assertEqual((timing.length_unit, timing.time_unit), ("m", "day"))
        self.assertEqual(len(timing.samples), timing.panels+1)
        self.assertEqual(timing.samples[0].time, 0)
        self.assertEqual(timing.samples[-1].point, (9, 0))
        for sample in timing.samples:
            x, y = sample.point
            self.assertEqual(y, 0)
            self.assertAlmostEqual(sample.time, float(self.polynomial(x)-self.polynomial(1)), delta=1e-12)
        for x, speed in ((1, oracle["endpoint_speed"]), (5, oracle["midpoint_speed"]), (9, oracle["endpoint_speed"])):
            v = velocity_at(self.model, (x, 0))
            self.assertAlmostEqual(v.vx, speed, delta=1e-12)
            self.assertEqual(v.vy, 0)
            self.assertAlmostEqual(v.speed, speed, delta=1e-12)
        self.assertTrue(all(a.time < b.time for a, b in zip(timing.samples, timing.samples[1:])))
        reordered = replace(self.model, wells=reversed(self.wells))
        self.assertEqual(timing, self.integrate(oracle["points"], reordered))

    def test_true_curved_streamline_has_independent_arc_time_oracle(self):
        errors = []
        for count in (8, 16, 32, 64):
            timing = self.integrate(self.arc(count))
            errors.append(abs(timing.elapsed_time-self.data["arc"]["time"]))
        self.assertLess(errors[-1], .005)
        self.assertTrue(all(.24 < b/a < .26 for a, b in zip(errors, errors[1:])))
        # At the top of the semicircle the velocity is horizontal, while
        # elsewhere it is tangent to the circle with the correct sign.
        for theta in (.3, 1, math.pi/2, math.pi-.3):
            point = (5+5*math.cos(theta), 5*math.sin(theta))
            v = velocity_at(self.model, point)
            self.assertAlmostEqual(v.speed, 2/(5*math.sin(theta)), delta=1e-12)
            self.assertAlmostEqual(v.vx/v.speed, math.sin(theta), delta=1e-12)
            self.assertAlmostEqual(v.vy/v.speed, -math.cos(theta), delta=1e-12)

    def test_quadrature_refinement_on_fixed_curved_polyline(self):
        points = self.arc(16)
        values = [self.integrate(points, max_panel_length=step).elapsed_time
                  for step in (.8, .4, .2, .1, .05, .025)]
        differences = [abs(a-b) for a, b in zip(values, values[1:])]
        self.assertTrue(all(b < a for a, b in zip(differences, differences[1:])))
        self.assertTrue(all(.05 < b/a < .08 for a, b in zip(differences, differences[1:])))
        self.assertLess(abs(values[-1]-values[-2]), 5e-10)
        # Quadrature convergence does not remove the polygonal path error.
        self.assertGreater(abs(values[-1]-self.data["arc"]["time"]), .07)

    def test_isolated_radial_reduction_and_interval_additivity(self):
        one = replace(self.model, wells=self.wells[:1])
        result = self.integrate([(1, 0), (3, 0)], one)
        radial = RadialInjector(reservoir_rate=self.wells[0].rate, thickness=10, porosity=.25,
                               length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
        expected = radial_travel_time(radial, start_radius=1, end_radius=3)
        self.assertAlmostEqual(result.elapsed_time, expected.elapsed_time, delta=1e-12)
        a = self.integrate([(1, 0), (5, 0)])
        b = self.integrate([(5, 0), (9, 0)])
        full = self.integrate([(1, 0), (9, 0)])
        self.assertAlmostEqual(a.elapsed_time+b.elapsed_time, full.elapsed_time, delta=1e-12)
        stationary = self.integrate([(1, 0)])
        self.assertEqual((stationary.distance, stationary.elapsed_time, stationary.panels), (0, 0, 0))
        self.assertEqual(len(stationary.samples), 1)
        with self.assertRaises(FrozenInstanceError):
            result.elapsed_time = 0

    def test_tracer_to_timing_fronts_and_allocation_with_nonarrival(self):
        traced = trace_streamlines(
            self.wells, coordinate_space="projected", length_unit="m", rate_unit="m3/day",
            bounds=(-5, -5, 20, 5), seed_count=2, seed_radius=1, step=2,
            stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12)
        converted = [time_streamline(self.model, line, path_id=f"I/{line.seed_index}", **self.settings)
                     for line in traced.lines]
        self.assertEqual([line.path.end_kind for line in converted], ["arrived", "terminated"])
        self.assertEqual(traced.lines[1].termination, "boundary")
        arrival, nonarrival = converted
        expected = float(self.polynomial(Fraction(19, 2))-self.polynomial(1))
        self.assertAlmostEqual(arrival.timing.elapsed_time, expected, delta=1e-12)
        self.assertGreater(nonarrival.timing.elapsed_time, 0)
        # The requested arrival is the exact float produced by quadrature.
        t = arrival.timing.elapsed_time
        interior_time = float(self.polynomial(Fraction(35, 8))-self.polynomial(1))
        after_both = max(t, nonarrival.timing.elapsed_time)+1
        fronts = fronts_at_times([line.path for line in converted], [0, interior_time, t, after_both],
                                 coordinate_space="projected", length_unit="m", time_unit="day")
        self.assertEqual(fronts.fronts[1].positions[0].status, "interpolated")
        self.assertAlmostEqual(fronts.fronts[1].positions[0].point[0], 4.375, delta=.001)
        self.assertEqual(fronts.fronts[2].positions[0].status, "arrived")
        self.assertEqual(fronts.fronts[2].positions[0].point, (9.5, 0))
        self.assertEqual(fronts.fronts[-1].positions[1].status, "after_termination")
        self.assertIsNone(fronts.fronts[-1].positions[1].point)
        self.assertIsNone(fronts.fronts[-1].positions[0].point)
        self.assertEqual(fronts.fronts[-1].positions[0].status, "after_arrival")
        allocation = allocate_equal_seeds([Injector("I", self.wells[0].rate, 2)],
                                          [Producer("P", self.wells[1].rate)],
                                          [line.outcome for line in converted],
                                          rate_unit="m3/day", rate_basis="reservoir")
        pair, = allocation.pairs
        balance = allocation.injectors[0].balance
        self.assertEqual((pair.arrivals, pair.flow_fraction, pair.producer_factor), (1, .5, .5))
        self.assertAlmostEqual(balance.assigned_rate+balance.unassigned_rate,
                               self.wells[0].rate, delta=1e-12)
        stopped = replace(traced.lines[0], termination="max_steps", target_id=None)
        self.assertEqual(time_streamline(self.model, stopped, path_id="partial", **self.settings).path.end_kind,
                         "incomplete")

    def test_exclusions_cover_entire_segment_and_stagnation_is_not_bridged(self):
        self.assertCode("exclusion_crossing", self.integrate, [(-1, 0), (1, 0)])
        self.assertCode("exclusion_crossing", self.integrate, [(1, 0), (9.9, 0)])
        self.assertCode("singularity", velocity_at, self.model, (0, 0))
        # Two equal sources cancel at x=5. No transit is invented there.
        two_sources = replace(self.model, wells=(self.wells[0], replace(self.wells[1], rate=self.wells[0].rate)))
        self.assertEqual(velocity_at(two_sources, (5, 0)).speed, 0)
        self.assertCode("stagnation", self.integrate, [(5, 0)], two_sources)
        self.assertCode("stagnation", self.integrate, [(4, 0), (6, 0)], two_sources, max_panel_length=2,
                        minimum_forward_cosine=0)
        # Conservative derivative bound rejects a coarse, otherwise valid panel.
        one = replace(self.model, wells=self.wells[:1])
        self.assertCode("uncertified_panel", self.integrate, [(1, 0), (3, 0)], one, max_panel_length=2)
        self.assertAlmostEqual(self.integrate([(1, 0), (3, 0)], one).elapsed_time, 2, delta=1e-12)
        self.assertCode("misaligned_path", self.integrate, [(9, 0), (1, 0)])
        self.assertCode("stagnation", self.integrate, [(1, 0), (9, 0)], minimum_speed=3)
        coincident = replace(self.model, wells=(self.wells[0], replace(self.wells[1], x=0)))
        self.assertCode("stagnation", self.integrate, [(1, 0)], coincident)
        # Zero-rate wells neither influence speed nor introduce exclusions.
        inactive = replace(self.model, wells=self.wells+(RadialWell("Z", 5, 0, 0),))
        self.assertEqual(self.integrate([(1, 0), (9, 0)]), self.integrate([(1, 0), (9, 0)], inactive))

    def test_unit_conversion_translation_and_parameter_scaling(self):
        base = self.integrate([(1, 0), (9, 0)])
        scale = 1/.3048
        for length_unit, length_scale in (("m", 1), ("ft", scale)):
            for time_unit, time_scale in (("day", 1), ("h", 24), ("s", 86400)):
                wells = tuple(RadialWell(w.well_id, w.x*length_scale, w.y*length_scale,
                                        w.rate*length_scale**3/time_scale) for w in self.wells)
                changed = replace(self.model, wells=wells, thickness=10*length_scale,
                                  length_unit=length_unit, time_unit=time_unit,
                                  rate_unit=f"{length_unit}3/{time_unit}")
                result = self.integrate([(length_scale, 0), (9*length_scale, 0)], changed,
                                        max_panel_length=.1*length_scale, exclusion_radius=.25*length_scale)
                self.assertTrue(math.isclose(result.elapsed_time, base.elapsed_time*time_scale, rel_tol=1e-12))
                self.assertTrue(math.isclose(result.distance, 8*length_scale, rel_tol=1e-12))
        moved = replace(self.model, wells=tuple(replace(w, x=w.x+100, y=w.y-200) for w in self.wells))
        self.assertAlmostEqual(self.integrate([(101, -200), (109, -200)], moved).elapsed_time,
                               base.elapsed_time, delta=1e-12)
        doubled = replace(self.model, thickness=20)
        self.assertAlmostEqual(self.integrate([(1, 0), (9, 0)], doubled).elapsed_time,
                               2*base.elapsed_time, delta=1e-12)

    def test_invalid_inputs_budget_and_adapter_metadata(self):
        for change, code in (({"rate_basis": "surface"}, "invalid_rate_basis"),
                             ({"coordinate_space": "WGS84"}, "invalid_coordinate_space"),
                             ({"length_unit": "degrees"}, "invalid_unit"),
                             ({"rate_unit": "bbl/day"}, "incompatible_units"),
                             ({"wells": []}, "empty_field"), ({"wells": [None]}, "invalid_well"),
                             ({"wells": self.wells+self.wells[:1]}, "duplicate_well")):
            self.assertCode(code, replace, self.model, **change)
        for value in (None, True, -1, 0, math.inf, math.nan):
            self.assertCode("invalid_parameter", replace, self.model, thickness=value)
        self.assertCode("invalid_parameter", replace, self.model, porosity=2)
        self.assertCode("invalid_model", integrate_path, None, [(1, 0)], **self.settings)
        for points in (None, [(1,)], [(1, math.inf)]):
            self.assertCode("invalid_point", self.integrate, points)
        self.assertCode("empty_path", self.integrate, [])
        self.assertCode("degenerate_segment", self.integrate, [(1, 0), (1, 0)])
        self.assertCode("invalid_setting", self.integrate, [(1, 0)], max_panel_length=0)
        self.assertCode("invalid_setting", self.integrate, [(1, 0)], minimum_forward_cosine=1)
        self.assertCode("invalid_limit", self.integrate, [(1, 0)], max_panels=True)
        self.assertCode("budget_exceeded", self.integrate, [(1, 0), (9, 0)], max_panels=1)
        line = Streamline("I", 0, ((1, 0), (9, 0)), "producer_reached", "P", 1)
        self.assertCode("invalid_line", time_streamline, self.model, replace(line, target_id="I"),
                        path_id="p", **self.settings)
        self.assertCode("invalid_line", time_streamline, self.model, replace(line, source_id="P"),
                        path_id="p", **self.settings)
        self.assertCode("invalid_line", time_streamline, self.model, replace(line, termination="unknown"),
                        path_id="p", **self.settings)
        self.assertCode("invalid_identity", time_streamline, self.model, line, path_id=" ", **self.settings)

    def test_seed_outcomes_map_every_tracer_termination(self):
        expected = {"producer_reached": ("arrived", "P"), "source_encounter": ("terminated", None),
                    "boundary": ("terminated", None), "outside_bounds": ("terminated", None),
                    "cancelled": ("incomplete", None), "max_steps": ("incomplete", None),
                    "stagnation": ("incomplete", None), "no_progress": ("incomplete", None)}
        lines = [Streamline("I", index, ((1, 0),), termination,
                            {"producer_reached": "P", "source_encounter": "J"}.get(termination), 0)
                 for index, termination in enumerate(expected)]
        outcomes = seed_outcomes(iter(lines))
        self.assertEqual([(row.injector_id, row.seed_index) for row in outcomes],
                         [("I", index) for index in range(len(expected))])
        self.assertEqual([(row.status, row.producer_id) for row in outcomes], list(expected.values()))
        line = lines[0]
        for changed in (replace(line, termination="unknown"), replace(line, target_id=None),
                        replace(line, termination="boundary"), replace(line, seed_index=-1)):
            self.assertCode("invalid_line", seed_outcomes, [changed])
        self.assertCode("invalid_line", seed_outcomes, [{}])
        self.assertCode("invalid_line", seed_outcomes, None)
