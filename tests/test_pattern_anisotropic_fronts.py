from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.anisotropic_fronts import (
    AnisotropicFrontError, anisotropic_fronts, map_timed_paths,
)
from petro_methods._kernels.patterns.anisotropy import PermeabilityTensor, radial_field
from petro_methods._kernels.patterns.streamlines import RadialWell, trace_streamlines
from petro_methods._kernels.patterns.multiwell_time import MultiwellModel, MultiwellTimeError, integrate_path, time_streamline, velocity_at
from petro_methods._kernels.patterns.fronts import TimedPoint, TimedPath, FrontError, fronts_at_times

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-anisotropic-fronts.json"


class AnisotropicFrontTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.tensor = PermeabilityTensor(**self.data["tensor"])
        self.wells = tuple(RadialWell(*row) for row in self.data["wells"])

    def run_fronts(self, wells=None, tensor=None, times=None, **options):
        return anisotropic_fronts(self.wells if wells is None else wells,
                                   self.data["requested_times"] if times is None else times,
                                   tensor=self.tensor if tensor is None else tensor,
                                   **{**self.data["model"], "trace_settings": self.data["trace"],
                                      "integration_settings": self.data["integration"], **options})

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(AnisotropicFrontError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_principal_axis_fixture_high_precision_clock_and_no_extrapolation(self):
        result = self.run_fronts(times=iter(self.data["requested_times"]))
        arrival, exit_line = result.timed_lines
        self.assertEqual(arrival.physical_path.end_kind, "arrived")
        self.assertEqual(arrival.physical_path.target_id, self.data["expected"]["arrival_target"])
        self.assertEqual(exit_line.physical_path.end_kind, self.data["expected"]["other_end_kind"])
        self.assertAlmostEqual(arrival.physical_path.samples[0].x, self.data["expected"]["seed_x"], delta=1e-12)
        self.assertAlmostEqual(arrival.physical_path.samples[-1].x, self.data["expected"]["arrival_x"], delta=1e-12)
        # Independent Decimal-precision polynomial primitive for L=20/sqrt(2), k=2.
        with localcontext() as context:
            context.prec = 60
            length = Decimal(200).sqrt()
            a, b = Decimal(1), length-Decimal('.5')
            primitive = lambda x: (length*x*x/2-x*x*x/3)/(2*length)
            expected = primitive(b)-primitive(a)
            interior_positions = []
            for requested in (Decimal(1), Decimal(5)):
                low, high = a, b
                for _ in range(200):
                    mid = (low+high)/2
                    if primitive(mid)-primitive(a) < requested:
                        low = mid
                    else:
                        high = mid
                interior_positions.append(float((low+high)/2*Decimal(2).sqrt()))
        for index, expected_x in zip((1, 2), interior_positions):
            observed = result.fronts.fronts[index].positions[0]
            self.assertEqual(observed.status, "interpolated")
            self.assertAlmostEqual(observed.point[0], expected_x, delta=.003)
            self.assertEqual(observed.point[1], 0)
        self.assertAlmostEqual(arrival.metric_timing.elapsed_time, float(expected), delta=1e-11)
        self.assertEqual([s.time for s in arrival.physical_path.samples],
                         [s.time for s in arrival.metric_timing.samples])
        self.assertNotEqual(arrival.metric_timing.distance,
                            math.dist(arrival.physical_path.samples[0].point, arrival.physical_path.samples[-1].point))
        self.assertEqual([p.status for p in result.fronts.fronts[-1].positions], ["after_arrival", "after_termination"])
        self.assertTrue(all(p.point is None for p in result.fronts.fronts[-1].positions))
        self.assertEqual(result, self.run_fronts(wells=reversed(self.wells)))
        with self.assertRaises(FrozenInstanceError):
            arrival.metric_timing.elapsed_time = 0

    def test_isotropic_pipeline_exactly_matches_direct_existing_composition(self):
        iso = PermeabilityTensor(3, 0, 3, tensor_unit="relative")
        result = self.run_fronts(tensor=iso)
        trace = self.data["trace"]
        direct = trace_streamlines(self.wells, coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                                    bounds=trace["metric_bounds"], seed_count=trace["seed_count"],
                                    seed_radius=trace["metric_seed_radius"], step=trace["metric_step"],
                                    stop_radius=trace["metric_stop_radius"], max_steps=trace["max_steps"],
                                    cancellation_tolerance=trace["cancellation_tolerance"])
        model = MultiwellModel(wells=self.wells, thickness=10, porosity=.25, coordinate_space="projected",
                               length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
        paths = []
        for line, output in zip(direct.lines, result.timed_lines):
            timed = time_streamline(model, line, path_id=f"1:I:{line.seed_index}", **self.data["integration"])
            self.assertEqual(timed.timing, output.metric_timing)
            self.assertEqual(timed.path, output.physical_path)
            paths.append(timed.path)
        expected = fronts_at_times(paths, self.data["requested_times"], coordinate_space="projected", length_unit="m", time_unit="day")
        self.assertEqual(result.trace.metric_result, direct)
        self.assertEqual(result.fronts, expected)

    def test_rotated_tensor_analytic_clock_and_vector_pushforward(self):
        tensor = PermeabilityTensor(2.5, 1.5, 2.5, tensor_unit="relative")
        # Independent Cholesky column for C=K/2: A[:,0]=(sqrt(5)/2,3/(2*sqrt(5))).
        column = (math.sqrt(5)/2, 3/(2*math.sqrt(5)))
        origin = (100, -200)
        wells = (RadialWell("I", *origin, 10*math.pi),
                 RadialWell("P", origin[0]+10*column[0], origin[1]+10*column[1], -10*math.pi))
        model_options = dict(self.data["model"], origin=origin)
        result = anisotropic_fronts(wells, [0, 1, 10], tensor=tensor,
                                     **model_options, trace_settings=self.data["trace"],
                                     integration_settings=self.data["integration"])
        arrival = result.timed_lines[0]
        a, b, length = Fraction(1), Fraction(19, 2), Fraction(10)
        primitive = lambda x: (length*x*x/2-x*x*x/3)/(2*length)
        self.assertAlmostEqual(arrival.metric_timing.elapsed_time, float(primitive(b)-primitive(a)), delta=1e-11)
        for actual, expected in zip(arrival.physical_path.samples[-1].point,
                                    (origin[0]+9.5*column[0], origin[1]+9.5*column[1])):
            self.assertAlmostEqual(actual, expected, delta=1e-12)
        for metric_point in ((1, 0), (4, 2), (7, 1)):
            physical = tensor.to_physical(metric_point, origin=origin)
            raw = radial_field(wells, physical, tensor=tensor)
            physical_velocity = tuple(v/(math.tau*10*.25) for v in raw)
            metric_velocity = velocity_at(result.metric_model, metric_point)
            matrix = tensor.affine
            pushed = (matrix[0][0]*metric_velocity.vx,
                      matrix[1][0]*metric_velocity.vx+matrix[1][1]*metric_velocity.vy)
            for actual, expected in zip(physical_velocity, pushed):
                self.assertAlmostEqual(actual, expected, delta=1e-12)

    def test_curved_affine_clock_against_physical_arc_integral_and_refinement(self):
        root = math.sqrt(2)
        wells = (RadialWell("I", 0, 0, 10*math.pi), RadialWell("P", 10*root, 0, -10*math.pi))
        metric_wells = (RadialWell("I", 0, 0, 10*math.pi), RadialWell("P", 10, 0, -10*math.pi))
        model = MultiwellModel(wells=metric_wells, thickness=10, porosity=.25, coordinate_space="projected",
                               length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
        alpha = .3
        errors = []
        exact = 25*math.cos(alpha)
        for count in (8, 16, 32, 64):
            angles = [math.pi-alpha-(math.pi-2*alpha)*i/count for i in range(count+1)]
            points = [(5+5*math.cos(theta), 5*math.sin(theta)) for theta in angles]
            timing = integrate_path(model, points, **self.data["integration"])
            physical, = map_timed_paths([TimedPath("arc", timing.samples, "incomplete")], tensor=self.tensor, origin=(0, 0))
            self.assertEqual([s.time for s in physical.samples], [s.time for s in timing.samples])
            errors.append(abs(physical.samples[-1].time-exact))
        self.assertTrue(all(.24 < b/a < .26 for a, b in zip(errors, errors[1:])))
        self.assertLess(errors[-1], .005)
        # Independent physical ds/|v_physical| quadrature along the exact ellipse.
        def integrand(theta):
            point = (root*(5+5*math.cos(theta)), 5*math.sin(theta)/root)
            ds = math.hypot(5*root*math.sin(theta), 5*math.cos(theta)/root)
            velocity = radial_field(wells, point, tensor=self.tensor)
            return ds/(math.hypot(*velocity)/(math.tau*10*.25))
        n = 2048
        delta = (math.pi-2*alpha)/n
        values = [integrand(alpha+i*delta) for i in range(n+1)]
        integral = delta/3*(values[0]+values[-1]+4*math.fsum(values[1:-1:2])+2*math.fsum(values[2:-1:2]))
        self.assertAlmostEqual(integral, exact, delta=1e-10)

    def test_gap_preservation_affine_interpolation_commutes_and_termination(self):
        tensor = PermeabilityTensor(2.5, 1.5, 2.5, tensor_unit="relative")
        path = TimedPath("gapped", [TimedPoint(0, 1, 0), TimedPoint(1, None, None),
                                    TimedPoint(2, 2, 0), TimedPoint(3, 3, 1)], "terminated")
        origin = (100, -200)
        physical, = map_timed_paths([path], tensor=tensor, origin=origin)
        self.assertIsNone(physical.samples[1].point)
        self.assertEqual([s.time for s in physical.samples], [s.time for s in path.samples])
        times = [0, .5, 1, 1.5, 2, 2.5, 3, 4]
        m = fronts_at_times([path], times, coordinate_space="projected", length_unit="m", time_unit="day")
        p = fronts_at_times([physical], times, coordinate_space="projected", length_unit="m", time_unit="day")
        self.assertEqual([f.positions[0].status for f in p.fronts],
                         ["start", "missing_position", "missing_position", "missing_position", "sample",
                          "interpolated", "terminated", "after_termination"])
        for mf, pf in zip(m.fronts, p.fronts):
            a, b = mf.positions[0], pf.positions[0]
            self.assertEqual(a.status, b.status)
            if a.point is None:
                self.assertIsNone(b.point)
            else:
                for actual, expected in zip(b.point, tensor.to_physical(a.point, origin=origin)):
                    self.assertAlmostEqual(actual, expected, delta=1e-12)

        later = TimedPath("later", [TimedPoint(2, 1, 0), TimedPoint(3, 2, 0)], "arrived", "P")
        mapped = map_timed_paths([later], tensor=tensor, origin=origin)
        rows = fronts_at_times(mapped, [0, 2, 3, 4], coordinate_space="projected", length_unit="m", time_unit="day")
        self.assertEqual([f.positions[0].status for f in rows.fronts],
                         ["not_started", "start", "arrived", "after_arrival"])
        self.assertIsNone(rows.fronts[0].positions[0].point)
        self.assertIsNone(rows.fronts[-1].positions[0].point)

    def test_cancellation_has_incomplete_clock_prefix_without_extrapolation(self):
        result = self.run_fronts(times=[0, 1], cancel=lambda: True)
        self.assertTrue(result.trace.metric_result.cancelled)
        timed, = result.timed_lines
        self.assertEqual(timed.physical_path.end_kind, "incomplete")
        self.assertEqual(timed.metric_timing.elapsed_time, 0)
        self.assertEqual(result.fronts.fronts[0].positions[0].status, "last_sample")
        self.assertIsNone(result.fronts.fronts[1].positions[0].point)
        self.assertEqual(result.fronts.fronts[1].positions[0].status, "beyond_data")

    def test_nonphysical_configs_units_requests_and_settings_rejected(self):
        self.assertCode("incompatible_pipeline_units", self.run_fronts, rate_unit="bbl/day")
        self.assertCode("incompatible_pipeline_units", self.run_fronts, length_unit="ft", rate_unit="ft3/day")
        self.assertCode("invalid_tensor", self.run_fronts, tensor={})
        self.assertCode("invalid_well", self.run_fronts, wells=[None])
        self.assertCode("no_injector", self.run_fronts, wells=self.wells[1:])
        self.assertCode("invalid_settings", self.run_fronts, trace_settings={})
        self.assertCode("invalid_settings", self.run_fronts, integration_settings={})
        with self.assertRaises(MultiwellTimeError) as error:
            self.run_fronts(porosity=0)
        self.assertEqual(error.exception.code, "invalid_parameter")
        with self.assertRaises(MultiwellTimeError) as error:
            self.run_fronts(rate_basis="surface")
        self.assertEqual(error.exception.code, "invalid_rate_basis")
        with self.assertRaises(FrontError):
            self.run_fronts(times=[1, 1])
        self.assertCode("invalid_path", map_timed_paths, [None], tensor=self.tensor, origin=(0, 0))
        with self.assertRaises(TypeError):
            anisotropic_fronts(self.wells, [0], tensor=self.tensor)
