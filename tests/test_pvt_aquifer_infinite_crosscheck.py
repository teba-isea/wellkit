"""VI-31 cross-check through public APIs; no primary tabulated expectations."""
import math
import unittest

from petro_methods._kernels.pvt.aquifer_rate_pressure import (
    AquiferRatePressureError, constant_rate_pressure_dimensionless as pressure,
)
from petro_methods._kernels.pvt.wd_infinite_pressure import WdError, wd_infinite_pressure


def convolution_review(t, panels=128):
    """Monotone Stieltjes sums, not a finite-difference pressure derivative.

    Only synthetic review times are accepted here, not a new runtime API.
    Bounds are mathematical for exact monotone kernels; evaluated API values
    and their mesh-change diagnostics are not rigorous numerical enclosures.
    """
    if t not in (.37, 3.7, 37) or panels != 128:
        raise ValueError('restricted reproducible review, not a general solver')
    a, b = 1e-4, t-1e-4
    nodes = [a+(b-a)*math.sin(math.pi*i/(2*panels))**2
             for i in range(panels+1)]
    nodes[0], nodes[-1] = a, b
    # Both arguments stay inside the respective public domains, including
    # the short endpoint intervals: no hidden asymptotic kernel extension.
    assert all(1e-4 <= s <= 1e3 and 1e-8 <= t-s <= 1e6 for s in nodes)
    p = [pressure(s) for s in nodes]
    q = [wd_infinite_pressure(t-s) for s in nodes]
    assert all(x < y for x, y in zip(p, p[1:]))
    assert all(x.wd > y.wd for x, y in zip(q, q[1:]))
    p_t, q_t = pressure(t), wd_infinite_pressure(t)
    # On [0,a], total pressure increment P(a) is known, even though P(s)
    # for 0<s<a is not callable. On [b,t], Q(t-b) bounds the whole tail.
    initial = (q[0].wd*p[0], q_t.wd*p[0])
    tail_upper = q[-1].wd*(p_t-p[-1])
    levels = []
    for stride in (2, 1):
        lower = initial[0]+math.fsum(
            q[i].wd*(p[i]-p[i-stride])
            for i in range(stride, panels+1, stride))
        upper = initial[1]+tail_upper+math.fsum(
            q[i-stride].wd*(p[i]-p[i-stride])
            for i in range(stride, panels+1, stride))
        levels.append(dict(panels=panels//stride, lower=lower, upper=upper,
                           relative_width=(upper-lower)/t,
                           relative_midpoint_residual=(upper+lower)/(2*t)-1))
    return dict(t_d=t, initial_lower=initial[0], initial_upper=initial[1],
                tail_upper=tail_upper,
                endpoint_uncertainty_over_t=(initial[1]-initial[0]+tail_upper)/t,
                max_q_relative_mesh_change=max(v.relative_mesh_change for v in [*q,q_t]),
                levels=levels)


class InfiniteExteriorCrosscheckTests(unittest.TestCase):
    def test_vi31_monotone_stieltjes_enclosures_and_physical_balance(self):
        # Own synthetic times, analytical target t from VI-31; no table gold.
        for t in (.37, 3.7, 37):
            with self.subTest(t_d=t):
                result = convolution_review(t)
                coarse, fine = result['levels']
                self.assertLessEqual(result['max_q_relative_mesh_change'],1e-4)
                self.assertLess(result['endpoint_uncertainty_over_t'],6.1e-6)
                self.assertLess(fine['relative_width'],.008)
                self.assertLess(fine['relative_width'],.51*coarse['relative_width'])
                self.assertLess(abs(fine['relative_midpoint_residual']),5e-4)
                for bounds in (coarse,fine):
                    self.assertLess(bounds['lower'],t)
                    self.assertGreater(bounds['upper'],t)
                self.assertGreaterEqual(fine['lower'],coarse['lower'])
                self.assertLessEqual(fine['upper'],coarse['upper'])
                # Dimensional cancellation of IV-4/IV-11: accumulated influx
                # under constant reservoir withdrawal equals q*T, not pD.
                phi, mu, c, radius, k, h = .2, .001, 1e-9, 50., 2e-13, 10.
                characteristic_time = phi*mu*c*radius**2/k  # seconds
                for rate in (.004, .012):  # reservoir m^3/s, no hidden B
                    pressure_scale = rate*mu/(2*math.pi*k*h)  # Pa
                    volume_scale = 2*math.pi*phi*c*h*radius**2*pressure_scale
                    physical_target = rate*characteristic_time*t
                    self.assertAlmostEqual(volume_scale/(rate*characteristic_time),1)
                    self.assertLess(volume_scale*fine['lower'],physical_target)
                    self.assertGreater(volume_scale*fine['upper'],physical_target)

    def test_distinct_normalizations_and_early_limits(self):
        p, q = pressure(1), wd_infinite_pressure(1).wd
        self.assertGreater(abs(q/p-1),.5)
        self.assertGreater(abs(p*q-1),.1)  # no pointwise reciprocal shortcut
        t = 1e-4  # inside both domains; not an invented t->0 evaluation
        leading = 2*math.sqrt(t/math.pi)
        self.assertLess(abs(pressure(t)/leading-1),.005)
        self.assertLess(abs(wd_infinite_pressure(t).wd/leading-1),.005)
        self.assertEqual(pressure(0),0)
        self.assertEqual(wd_infinite_pressure(0).wd,0)

    def test_separate_domain_endpoints_and_rejections(self):
        for t in (1e-4,1e3):
            self.assertGreater(pressure(t),0)
        for t in (1e-8,1e6):
            response = wd_infinite_pressure(t)  # full default budget
            self.assertGreater(response.wd,0)
            self.assertLessEqual(response.relative_mesh_change,1e-4)
        for t in (1e-5,math.nextafter(1e3,math.inf)):
            self.assertGreater(wd_infinite_pressure(t).wd,0)
            with self.assertRaisesRegex(AquiferRatePressureError,'OUTSIDE_DOMAIN'):
                pressure(t)
        for t in (-1,1e-9):
            with self.assertRaises(WdError): wd_infinite_pressure(t)
            with self.assertRaises(AquiferRatePressureError): pressure(t)
        for t in (True,'1',None,math.nan,math.inf):
            with self.assertRaises(WdError): wd_infinite_pressure(t)
            with self.assertRaises(AquiferRatePressureError): pressure(t)
        with self.assertRaisesRegex(WdError,'mesh_not_converged'):
            wd_infinite_pressure(1e-8,max_cells=128)


if __name__ == '__main__':
    unittest.main()
