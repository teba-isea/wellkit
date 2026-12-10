from dataclasses import FrozenInstanceError, replace
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.anisotropy import (
    AnisotropyError, PermeabilityTensor, radial_field, trace_anisotropic,
)
from petro_methods._kernels.patterns.streamlines import RadialWell, StreamlineError, trace_streamlines

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-anisotropy.json"


class PatternAnisotropyTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.tensor = PermeabilityTensor(**self.data["tensor"])
        self.wells = tuple(RadialWell(*row) for row in self.data["wells"])

    def trace(self, wells=None, tensor=None, **changes):
        return trace_anisotropic(self.wells if wells is None else wells,
                                 tensor=self.tensor if tensor is None else tensor,
                                 **dict(self.data["trace"], **changes))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(AnisotropyError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_public_fixture_axis_seed_capture_and_field_oracles(self):
        result = self.trace(iter(self.wells))
        line, = result.physical_lines
        expected = self.data["expected"]
        self.assertAlmostEqual(line.points[0][0], expected["seed_x"], delta=1e-12)
        self.assertAlmostEqual(line.points[-1][0], expected["arrival_x"], delta=1e-12)
        self.assertEqual((line.steps, line.termination, line.target_id),
                         (expected["steps"], expected["termination"], expected["target_id"]))
        self.assertTrue(all(y == 0 for x, y in line.points))
        self.assertEqual(result.origin, (0, 0))
        self.assertEqual(result, self.trace(reversed(self.wells)))
        for x, y, fx, fy in self.data["isolated_field"]:
            actual = radial_field(self.wells[:1], (x, y), tensor=self.tensor)
            self.assertAlmostEqual(actual[0], fx, delta=1e-12)
            self.assertAlmostEqual(actual[1], fy, delta=1e-12)
        # A very long metric step must still capture the mapped ellipse.
        jump = self.trace(metric_step=100).physical_lines[0]
        self.assertEqual(jump.steps, 1)
        self.assertAlmostEqual(jump.points[-1][0], expected["arrival_x"], delta=1e-12)

    def test_exact_reduction_to_existing_isotropic_tracer(self):
        iso = PermeabilityTensor(7, 0, 7, tensor_unit="relative")
        result = self.trace(tensor=iso)
        settings = self.data["trace"]
        expected = trace_streamlines(self.wells, coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                                      bounds=settings["metric_bounds"], seed_count=settings["seed_count"],
                                      seed_radius=settings["metric_seed_radius"], step=settings["metric_step"],
                                      stop_radius=settings["metric_stop_radius"], max_steps=settings["max_steps"],
                                      cancellation_tolerance=settings["cancellation_tolerance"])
        self.assertEqual(iso.affine, ((1, 0), (0, 1)))
        self.assertEqual(result.metric_result, expected)
        self.assertEqual(result.physical_lines, expected.lines)
        point = (3, 2)
        actual = radial_field(self.wells, point, tensor=iso)
        reference = tuple(math.fsum(w.rate*(point[axis]-(w.x, w.y)[axis]) /
                                    ((point[0]-w.x)**2+(point[1]-w.y)**2) for w in self.wells)
                          for axis in range(2))
        for a, b in zip(actual, reference):
            self.assertAlmostEqual(a, b, delta=1e-12)

    def test_rotated_spd_field_matches_inverse_tensor_and_darcy_gradient(self):
        tensor = PermeabilityTensor(2.5, 1.5, 2.5, tensor_unit="relative")
        points = [(2, 1), (-1, 3), (4, -2)]
        one = [RadialWell("I", 0, 0, 100)]
        for x, y in points:
            # K^-1=(1/4)*[[2.5,-1.5],[-1.5,2.5]], sqrt(det K)=2.
            rho2 = (2.5*x*x - 3*x*y + 2.5*y*y)/4
            expected = (100*x/(2*rho2), 100*y/(2*rho2))
            actual = radial_field(one, (x, y), tensor=tensor)
            for a, b in zip(actual, expected):
                self.assertAlmostEqual(a, b, delta=1e-12)
            # Gradient of log(sqrt(d^T K^-1 d)), followed by K,
            # recovers d/rho²; the flow is not along the ellipse normal.
            gx, gy = (2.5*x-1.5*y)/(4*rho2), (-1.5*x+2.5*y)/(4*rho2)
            darcy = (50*(2.5*gx+1.5*gy), 50*(1.5*gx+2.5*gy))
            for a, b in zip(actual, darcy):
                self.assertAlmostEqual(a, b, delta=1e-12)
        # Rotate coordinates/tensor by 45 degrees; rotate the vector too.
        root = math.sqrt(2)
        rotate = lambda p: ((p[0]-p[1])/root, (p[0]+p[1])/root)
        moved = tuple(RadialWell(w.well_id, *rotate((w.x, w.y)), w.rate) for w in self.wells)
        actual = radial_field(moved, rotate((3, 2)), tensor=tensor)
        expected = rotate(radial_field(self.wells, (3, 2), tensor=self.tensor))
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, delta=1e-12)

    def test_conservation_on_analytic_pressure_ellipse(self):
        # For K=diag(4,1), (2*cos(theta),sin(theta)) has constant d^T K^-1 d=1.
        # Outward normal*ds/dtheta=(cos(theta),2*sin(theta)).
        q = self.wells[0].rate
        fluxes = []
        for i in range(128):
            theta = math.tau*(i+.5)/128
            x, y = 2*math.cos(theta), math.sin(theta)
            fx, fy = radial_field(self.wells[:1], (x, y), tensor=self.tensor)
            integrand = fx*math.cos(theta)+fy*2*math.sin(theta)
            self.assertAlmostEqual(integrand, q, delta=1e-12)
            fluxes.append(integrand)
        # Darcy flux is F/(2*pi*h); integrate h*u dot n ds = q.
        self.assertAlmostEqual(math.fsum(fluxes)/128, q, delta=1e-12)

    def test_affine_circle_streamline_tangency_and_trace_refinement(self):
        # Metric pair 0/10 maps to physical pair 0/(10*sqrt(2)).
        root = math.sqrt(2)
        pair = (self.wells[0], RadialWell("P", 10*root, 0, -100))
        for theta in (.3, 1, math.pi/2, math.pi-.3):
            point = (root*(5+5*math.cos(theta)), 5*math.sin(theta)/root)
            tangent = (root*math.sin(theta), -math.cos(theta)/root)
            fx, fy = radial_field(pair, point, tensor=self.tensor)
            self.assertAlmostEqual(fx*tangent[1]-fy*tangent[0], 0, delta=1e-12)
            self.assertGreater(fx*tangent[0]+fy*tangent[1], 0)
        errors = []
        for step, count in ((.2, 10), (.1, 20), (.05, 40)):
            line = self.trace(pair, seed_count=4, metric_step=step, max_steps=count).physical_lines[1]
            self.assertEqual(line.termination, "max_steps")
            def psi(p):
                u, v = p[0]/root, p[1]*root
                return math.atan2(v, u)-math.atan2(v, u-10)
            initial = psi(line.points[0])
            errors.append(max(abs(psi(p)-initial) for p in line.points))
        self.assertTrue(.4 < errors[1]/errors[0] < .6)
        self.assertTrue(.4 < errors[2]/errors[1] < .6)
        self.assertLess(errors[-1], .006)

    def test_metric_controls_are_not_physical_steps_or_circles(self):
        result = self.trace(self.wells[:1], seed_count=4, max_steps=1, metric_step=1)
        root = math.sqrt(2)
        east, north = result.physical_lines[0], result.physical_lines[1]
        east_step = math.dist(*east.points)
        north_step = math.dist(*north.points)
        self.assertAlmostEqual(east_step, root, delta=1e-12)
        self.assertAlmostEqual(north_step, 1/root, delta=1e-12)
        self.assertNotEqual(east_step, north_step)
        # Metric-boundary hit at u=3 maps to physical x=3*sqrt(2).
        boundary = self.trace(self.wells[:1], metric_bounds=(-3, -3, 3, 3), metric_step=10).physical_lines[0]
        self.assertEqual(boundary.termination, "boundary")
        self.assertAlmostEqual(boundary.points[-1][0], 3*root, delta=1e-12)
        cancelled = self.trace(seed_count=4, cancel=lambda: True)
        self.assertTrue(cancelled.metric_result.cancelled)
        self.assertEqual(len(cancelled.physical_lines), 1)
        self.assertEqual(cancelled.physical_lines[0].termination, "cancelled")
        self.assertEqual(cancelled.physical_lines[0].steps, 0)

    def test_round_trip_tensor_scale_origin_and_immutable_snapshots(self):
        tensor = PermeabilityTensor(3, -1, 2, tensor_unit="relative")
        origin = (100, -200)
        for p in ((1, 2), (-3, .5), (1000, -1000)):
            metric = tensor.to_metric(p, origin=origin)
            restored = tensor.to_physical(metric, origin=origin)
            for a, b in zip(restored, p):
                self.assertAlmostEqual(a, b, delta=1e-12)
        scaled = PermeabilityTensor(3e200, -1e200, 2e200, tensor_unit="relative")
        for row, expected in zip(scaled.affine, tensor.affine):
            for a, b in zip(row, expected):
                self.assertAlmostEqual(a, b, delta=1e-14)
        base = self.trace(tensor=tensor)
        changed = self.trace(tensor=scaled)
        for line, reference in zip(changed.physical_lines, base.physical_lines):
            self.assertEqual(line.termination, reference.termination)
            for point, expected in zip(line.points, reference.points):
                for a, b in zip(point, expected):
                    self.assertAlmostEqual(a, b, delta=1e-12)
        translated = tuple(replace(w, x=w.x+100, y=w.y-200) for w in self.wells)
        result = self.trace(translated, origin=origin)
        for p, ref in zip(result.physical_lines[0].points, self.trace().physical_lines[0].points):
            self.assertAlmostEqual(p[0], ref[0]+100, delta=1e-12)
            self.assertAlmostEqual(p[1], ref[1]-200, delta=1e-12)
        with self.assertRaises(FrozenInstanceError):
            tensor.xx = 1

    def test_invalid_tensors_units_fields_and_tracer_settings(self):
        for values in ((0, 0, 1), (-1, 0, 1), (1, 1, 1), (1, 2, 1), (1, 0, -1)):
            self.assertCode("not_spd", PermeabilityTensor, *values, tensor_unit="relative")
        for value in (None, True, "1", math.inf, math.nan, 10**1000):
            self.assertCode("invalid_number", PermeabilityTensor, value, 0, 1, tensor_unit="relative")
        self.assertCode("invalid_tensor_unit", PermeabilityTensor, 1, 0, 1, tensor_unit="mD")
        self.assertCode("unrepresentable_tensor", PermeabilityTensor, 5e-324, 0, 1e308, tensor_unit="relative")
        self.assertCode("invalid_tensor", self.trace, tensor={})
        self.assertCode("invalid_rate_basis", self.trace, rate_basis="surface")
        self.assertCode("invalid_coordinate_space", self.trace, coordinate_space="WGS84")
        self.assertCode("invalid_point", self.trace, origin=None)
        self.assertCode("invalid_well", self.trace, wells=[None])
        self.assertCode("duplicate_well", self.trace, wells=self.wells+self.wells[:1])
        self.assertCode("singularity", radial_field, self.wells, (0, 0), tensor=self.tensor)
        self.assertCode("nonfinite_result", self.tensor.to_physical, (1e308, 0), origin=(1e308, 0))
        self.assertEqual(radial_field([], (0, 0), tensor=self.tensor), (0, 0))
        self.assertEqual(radial_field([RadialWell("Z", 0, 0, 0)], (0, 0), tensor=self.tensor), (0, 0))
        with self.assertRaises(StreamlineError) as error:
            self.trace(metric_step=0)
        self.assertEqual(error.exception.code, "invalid_setting")
        with self.assertRaises(TypeError):
            PermeabilityTensor(1, 0, 1)
