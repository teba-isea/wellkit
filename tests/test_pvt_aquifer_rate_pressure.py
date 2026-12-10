"""Independent Laplace oracles and finite-volume checks of radial drawdown."""
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.aquifer_rate_pressure import (
    AquiferRatePressureError, constant_rate_pressure_dimensionless,
    _bessel_square_sum, _integral,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-aquifer-rate-pressure.json'


def finite_volume_pressure(t, cells, steps):
    """Independent implicit Euler annular balance, no special functions.

    Truncate at 1+15 sqrt(t), set outer drawdown zero, prescribe unit inner
    flux. This comparison has finite-domain, spatial and time errors.
    """
    outer_radius = 1 + 15*math.sqrt(t)
    edges = [math.exp(i*math.log(outer_radius)/cells) for i in range(cells+1)]
    centers = [math.sqrt(edges[i]*edges[i+1]) for i in range(cells)]
    masses = [(edges[i+1]**2-edges[i]**2)/2 for i in range(cells)]
    conductance = [1/math.log(centers[i+1]/centers[i]) for i in range(cells-1)]
    outer = 1/math.log(outer_radius/centers[-1])
    values = [0.0]*cells
    previous = 0.0
    for j in range(steps):
        now = t*math.exp((j+1-steps)*20/steps)
        dt, previous = now-previous, now
        cs, ds = [], []
        for i in range(cells):
            left = conductance[i-1] if i else 0
            right = conductance[i] if i < cells-1 else outer
            diagonal = masses[i]/dt + left + right
            rhs = masses[i]/dt*values[i] + (1 if i == 0 else 0)
            if i:
                diagonal -= left*cs[-1]
                rhs += left*ds[-1]
            cs.append(right/diagonal)
            ds.append(rhs/diagonal)
        values[-1] = ds[-1]
        for i in range(cells-2, -1, -1):
            values[i] = ds[i] + cs[i]*values[i+1]
    return values[0] + math.log(centers[0])


class AquiferRatePressureTests(unittest.TestCase):
    def test_public_response_against_independent_laplace_oracles(self):
        cases = json.loads(FIXTURE.read_text())['cases']
        self.assertEqual(len(cases), 29)
        for case in cases:
            with self.subTest(t=case['time_dimensionless']):
                actual = constant_rate_pressure_dimensionless(case['time_dimensionless'])
                expected = case['pressure_dimensionless']
                self.assertTrue(math.isfinite(actual))
                self.assertGreater(actual, 0)
                self.assertLess(abs(actual/expected-1), 2e-9)

    def test_private_bessel_kernel_at_both_sides_of_switch(self):
        for case in json.loads(FIXTURE.read_text())['bessel_square_cases']:
            with self.subTest(x=case['x']):
                self.assertLess(abs(_bessel_square_sum(case['x'])/case['bessel_square_sum']-1), 5e-10)

    def test_quadrature_refinement_and_monotone_time_response(self):
        times = [10**(-4+i/20) for i in range(141)]
        values = [constant_rate_pressure_dimensionless(t) for t in times]
        self.assertTrue(all(a < b for a, b in zip(values, values[1:])))
        for t in (1e-4, .001, .01, .1, 1, 10, 100, 1000):
            actual = constant_rate_pressure_dimensionless(t)
            self.assertLess(abs(_integral(t, 8192)/actual-1), 2e-10)
            self.assertLess(abs(_integral(t, 16384)/actual-1), 2e-10)

    def test_finite_volume_balance_converges_toward_public_response(self):
        for t in (.01, 1, 100):
            with self.subTest(t=t):
                reference = constant_rate_pressure_dimensionless(t)
                errors = [abs(finite_volume_pressure(t, n, steps)/reference-1)
                          for n, steps in ((100, 400), (200, 800), (400, 1600))]
                self.assertLess(errors[1], .65*errors[0])
                self.assertLess(errors[2], .65*errors[1])
                self.assertLess(errors[2], .001)

    def test_sign_and_distinct_short_and_long_time_limits(self):
        self.assertEqual(constant_rate_pressure_dimensionless(0), 0)
        early = constant_rate_pressure_dimensionless(1e-4)
        planar_leading = 2*math.sqrt(1e-4/math.pi)
        self.assertLess(abs(early/planar_leading-1), .005)
        late = constant_rate_pressure_dimensionless(1000)
        log_leading = .5*(math.log(4*1000)-.5772156649015328606)
        self.assertLess(abs(late/log_leading-1), .001)
        # The late log expression is negative at early times and cannot replace
        # the positive finite-radius solution throughout the accepted window.
        self.assertLess(.5*(math.log(4e-4)-.5772156649015328606), 0)
        self.assertGreater(early, 0)

    def test_input_domain_rejects_silent_extrapolation(self):
        for value, code in [(True,'INVALID_NUMBER'), (None,'INVALID_NUMBER'), ('1','INVALID_NUMBER'),
                            (complex(1),'INVALID_NUMBER'), ([], 'INVALID_NUMBER'),
                            (float('nan'),'NON_FINITE_INPUT'), (float('inf'),'NON_FINITE_INPUT'),
                            (10**400,'NON_FINITE_INPUT'), (-1,'OUTSIDE_DOMAIN'),
                            (math.nextafter(1e-4,0),'OUTSIDE_DOMAIN'),
                            (math.nextafter(1000,math.inf),'OUTSIDE_DOMAIN')]:
            with self.subTest(value=str(value)[:20]), self.assertRaises(AquiferRatePressureError) as caught:
                constant_rate_pressure_dimensionless(value)
            self.assertEqual(caught.exception.code, code)
            self.assertEqual(caught.exception.field, 'time_dimensionless')
