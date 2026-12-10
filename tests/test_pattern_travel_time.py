from dataclasses import FrozenInstanceError
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.travel_time import (
    RadialInjector, TravelTimeError, radial_travel_time,
)
from petro_methods._kernels.patterns.fronts import TimedPath, TimedPoint, fronts_at_times

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-travel-time.json"


def pore_speed(model, radius):
    return radial_travel_time(model, start_radius=radius, end_radius=radius).start_pore_speed


class RadialTravelTimeTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.model = RadialInjector(**self.data["model"])

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(TravelTimeError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_portable_fixture_public_api_and_continuity(self):
        result = radial_travel_time(self.model, start_radius=self.data["start_radius"],
                                    end_radius=self.data["end_radius"])
        for name, expected in self.data["expected"].items():
            self.assertAlmostEqual(getattr(result, name), expected, delta=1e-12)
        self.assertEqual((result.length_unit, result.time_unit, result.velocity_unit), ("m", "day", "m/day"))
        for radius, time in self.data["timeline"]:
            speed = pore_speed(self.model, radius)
            self.assertAlmostEqual(speed, 2/radius, delta=1e-12)
            self.assertAlmostEqual(2*math.pi*radius*10*.25*speed,
                                   self.model.reservoir_rate, delta=1e-12)
            transit = radial_travel_time(self.model, start_radius=1, end_radius=radius)
            self.assertAlmostEqual(transit.elapsed_time, time, delta=1e-12)
        # Independent storage-volume oracle: injected volume fills the annulus.
        self.assertAlmostEqual(result.elapsed_time*self.model.reservoir_rate,
                               math.pi*(3**2-1**2)*10*.25, delta=1e-12)
        for time, radius in self.data["inverse_radius_oracle"]:
            computed = radial_travel_time(self.model, start_radius=1, end_radius=radius)
            self.assertAlmostEqual(computed.elapsed_time, time, delta=1e-12)
            self.assertAlmostEqual(math.sqrt(1+4*time), radius, delta=1e-12)

    def test_interval_additivity_equal_radii_and_velocity_distinction(self):
        a = radial_travel_time(self.model, start_radius=1, end_radius=2)
        b = radial_travel_time(self.model, start_radius=2, end_radius=3)
        full = radial_travel_time(self.model, start_radius=1, end_radius=3)
        self.assertAlmostEqual(a.elapsed_time+b.elapsed_time, full.elapsed_time, delta=1e-12)
        self.assertEqual(a.distance+b.distance, full.distance)
        same = radial_travel_time(self.model, start_radius=2, end_radius=2)
        self.assertEqual((same.distance, same.elapsed_time), (0, 0))
        self.assertEqual(same.start_pore_speed, same.end_pore_speed)
        # Darcy flux differs by phi; average transit speed differs from endpoints.
        darcy_flux = self.model.reservoir_rate/(2*math.pi*2*self.model.thickness)
        self.assertAlmostEqual(pore_speed(self.model, 2), darcy_flux/.25, delta=1e-12)
        self.assertNotEqual(full.distance/full.elapsed_time, full.start_pore_speed)
        with self.assertRaises(FrozenInstanceError):
            full.elapsed_time = 0

    def test_dimensional_conversion_and_parameter_scaling(self):
        base = radial_travel_time(self.model, start_radius=1, end_radius=3)
        scale = 1/.3048
        feet = RadialInjector(reservoir_rate=self.model.reservoir_rate*scale**3,
                             thickness=10*scale, porosity=.25, length_unit="ft", time_unit="day",
                             rate_unit="ft3/day", rate_basis="reservoir")
        converted = radial_travel_time(feet, start_radius=scale, end_radius=3*scale)
        self.assertAlmostEqual(converted.elapsed_time, base.elapsed_time, delta=1e-12)
        self.assertAlmostEqual(converted.distance, base.distance*scale, delta=1e-12)
        self.assertAlmostEqual(converted.start_pore_speed, base.start_pore_speed*scale, delta=1e-12)
        seconds = RadialInjector(**dict(self.data["model"], reservoir_rate=self.model.reservoir_rate/86400,
                                       rate_unit="m3/s", time_unit="s"))
        result = radial_travel_time(seconds, start_radius=1, end_radius=3)
        self.assertAlmostEqual(result.elapsed_time, base.elapsed_time*86400, delta=1e-8)
        self.assertAlmostEqual(result.end_pore_speed, base.end_pore_speed/86400, delta=1e-15)
        for length_unit, length_scale in (("m", 1), ("ft", 1/.3048)):
            for time_unit, time_scale in (("day", 1), ("h", 24), ("s", 86400)):
                coherent = RadialInjector(reservoir_rate=self.model.reservoir_rate*length_scale**3/time_scale,
                                          thickness=10*length_scale, porosity=.25, length_unit=length_unit,
                                          time_unit=time_unit, rate_unit=f"{length_unit}3/{time_unit}",
                                          rate_basis="reservoir")
                transit = radial_travel_time(coherent, start_radius=length_scale, end_radius=3*length_scale)
                self.assertTrue(math.isclose(transit.elapsed_time, 2*time_scale, rel_tol=1e-14))
                self.assertTrue(math.isclose(transit.end_pore_speed, (2/3)*length_scale/time_scale, rel_tol=1e-14))
        for parameter, multiplier in (("reservoir_rate", 2), ("thickness", 2), ("porosity", 2)):
            settings = dict(self.data["model"])
            settings[parameter] *= multiplier
            changed = radial_travel_time(RadialInjector(**settings), start_radius=1, end_radius=3)
            expected = .5 if parameter == "reservoir_rate" else 2
            self.assertAlmostEqual(changed.elapsed_time/base.elapsed_time, expected, delta=1e-12)
            self.assertAlmostEqual(changed.start_pore_speed/base.start_pore_speed, 1/expected, delta=1e-12)

    def test_explicit_composition_with_fronts_and_refinement(self):
        errors = []
        for segments in (2, 4, 8):
            radii = [1+2*n/segments for n in range(segments+1)]
            samples = [TimedPoint(radial_travel_time(self.model, start_radius=1, end_radius=r).elapsed_time,
                                  r, 0) for r in radii]
            path = TimedPath("radial", samples, "incomplete")
            # Independent inverse r(t)=sqrt(1+4*t), tested inside each segment.
            times = [(a.time+b.time)/2 for a, b in zip(samples, samples[1:])]
            fronts = fronts_at_times([path], times, coordinate_space="projected", length_unit="m", time_unit="day")
            errors.append(max(abs(f.positions[0].point[0]-math.sqrt(1+4*f.time)) for f in fronts.fronts))
            for f in fronts.fronts:
                self.assertEqual(f.positions[0].status, "interpolated")
                self.assertEqual(f.positions[0].point[1], 0)
        self.assertGreater(errors[0], errors[1])
        self.assertGreater(errors[1], errors[2])
        self.assertLess(errors[-1], .007)
        # Ending the radial sample set is not a confirmed producer arrival.
        exact = fronts_at_times([path], [samples[-1].time, 3], coordinate_space="projected", length_unit="m", time_unit="day")
        self.assertEqual(exact.fronts[0].positions[0].status, "last_sample")
        self.assertIsNone(exact.fronts[1].positions[0].point)

    def test_dynamic_relation_dr_dt_and_independent_quadrature(self):
        for radius in (1, 2, 3):
            delta = 1e-5
            before = radial_travel_time(self.model, start_radius=1, end_radius=radius).elapsed_time
            after = radial_travel_time(self.model, start_radius=1, end_radius=radius+delta).elapsed_time
            self.assertAlmostEqual(delta/(after-before), pore_speed(self.model, radius+delta/2),
                                   delta=1e-10)
        # Integral of inverse pore speed is linear in r here; trapezoidal
        # quadrature is independently exact (up to floating-point rounding).
        for count in (1, 8, 64):
            dr = 2/count
            inverse = [1/pore_speed(self.model, 1+i*dr) for i in range(count+1)]
            integral = dr*(.5*inverse[0]+math.fsum(inverse[1:-1])+.5*inverse[-1])
            self.assertAlmostEqual(integral, 2, delta=1e-12)

    def test_numeric_range_without_intermediate_squaring_and_limits(self):
        settings = dict(self.data["model"], reservoir_rate=1e308, thickness=.01)
        extreme = radial_travel_time(RadialInjector(**settings), start_radius=1e200, end_radius=2e200)
        self.assertTrue(math.isclose(extreme.elapsed_time, .0075*math.pi*1e92, rel_tol=1e-14))
        self.assertTrue(math.isfinite(extreme.start_pore_speed))
        near = radial_travel_time(self.model, start_radius=1e100, end_radius=math.nextafter(1e100, math.inf))
        self.assertGreater(near.elapsed_time, 0)
        settings = dict(self.data["model"], reservoir_rate=5e-324)
        self.assertCode("unrepresentable_result", radial_travel_time, RadialInjector(**settings),
                        start_radius=1, end_radius=3)
        settings = dict(self.data["model"], reservoir_rate=1e308, thickness=5e-324, porosity=5e-324)
        self.assertCode("unrepresentable_result", pore_speed, RadialInjector(**settings), 1)
        settings = dict(self.data["model"], reservoir_rate=5e-324, thickness=1e308)
        self.assertCode("unrepresentable_result", pore_speed, RadialInjector(**settings), 1e308)

    def test_invalid_parameters_radii_basis_and_unit_compatibility(self):
        for name in ("reservoir_rate", "thickness", "porosity"):
            for value in (True, None, "1", 0, -1, math.nan, math.inf, 10**1000):
                settings = dict(self.data["model"], **{name: value})
                self.assertCode("invalid_parameter", RadialInjector, **settings)
        self.assertCode("invalid_parameter", RadialInjector, **dict(self.data["model"], porosity=1.01))
        for basis in (None, "surface", "stock_tank"):
            self.assertCode("invalid_rate_basis", RadialInjector, **dict(self.data["model"], rate_basis=basis))
        for changes in ({"length_unit": "degrees"}, {"time_unit": "year"}):
            self.assertCode("invalid_unit", RadialInjector, **dict(self.data["model"], **changes))
        for rate_unit in ("bbl/day", "m3/s", "ft3/day", None):
            self.assertCode("incompatible_units", RadialInjector, **dict(self.data["model"], rate_unit=rate_unit))
        for radius in (True, None, "1", 0, -1, math.nan, math.inf, 10**1000):
            self.assertCode("invalid_radius", pore_speed, self.model, radius)
            self.assertCode("invalid_radius", radial_travel_time, self.model, start_radius=1, end_radius=radius)
        self.assertCode("inward_interval", radial_travel_time, self.model, start_radius=3, end_radius=1)
        self.assertCode("invalid_model", pore_speed, {}, 1)
        with self.assertRaises(TypeError):
            RadialInjector(reservoir_rate=1, thickness=1, porosity=.2)
