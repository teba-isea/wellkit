import json
import math
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.wd_infinite_pressure import WdError, wd_infinite_pressure
from petro_methods._kernels.pvt.fetkovich_transient import interval_mean

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/wd-infinite-pressure.json'


class WdInfinitePressureTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())

    def test_synthetic_spectral_oracles_including_initial_window(self):
        for case in self.data['cases']:
            with self.subTest(t_d=case['t_d']):
                result=wd_infinite_pressure(case['t_d'])
                self.assertAlmostEqual(result.wd/case['wd'],1,delta=1e-4)
                self.assertLess(case['oracle_disagreement']/case['wd'],1e-8)
                self.assertGreater(result.wd,0)
                self.assertLessEqual(result.relative_mesh_change,1e-4)
                self.assertGreaterEqual(result.cells,128)
                self.assertEqual(result.time_steps,result.cells+1)
                self.assertGreater(result.outer_radius_ratio,1)

    def test_laplace_independent_crosscheck(self):
        for row in self.data['laplace_checks']:
            expected=next(c['wd'] for c in self.data['cases'] if c['t_d']==row['t_d'])
            self.assertAlmostEqual(expected/row['wd'],1,delta=1e-8)
            self.assertLess(row['oracle_disagreement'],1e-20)

    def test_initial_singular_rate_is_integrated_not_sampled_or_discarded(self):
        zero=wd_infinite_pressure(0)
        self.assertEqual((zero.wd,zero.cells,zero.time_steps,zero.relative_mesh_change),(0,0,0,0))
        self.assertEqual(wd_infinite_pressure(-0.0),zero)
        # Initial cumulative ~2 sqrt(t/pi), not t*q(0), t, or zero.
        tiny=wd_infinite_pressure(1e-8)
        expected=2*math.sqrt(1e-8/math.pi)
        self.assertAlmostEqual(tiny.wd/expected,1,delta=1e-4)
        self.assertGreater(tiny.wd/1e-8,10000)
        self.assertGreater(wd_infinite_pressure(.0037).wd,0)
        with self.assertRaises(FrozenInstanceError): tiny.wd=0

    def test_exact_convention_relates_accumulated_change_to_public_gradient(self):
        # VEH IV-3: derivative of accumulated Q is the radial unit-step flux.
        # Use only the supported >=1 domain of #83; its unknown initial interval
        # is supplied by this independent conservative mass solve, not omitted.
        for start,stop in [(1,10),(10,100),(100,1000)]:
            with self.subTest(start=start,stop=stop):
                q1=wd_infinite_pressure(start,relative_tolerance=2e-5)
                q2=wd_infinite_pressure(stop,relative_tolerance=2e-5)
                expected=interval_mean(start,stop).mean_q_d*(stop-start)
                self.assertAlmostEqual((q2.wd-q1.wd)/expected,1,delta=1e-4)
                # No arbitrary factor two or multiplication by pressure response.
                self.assertGreater(abs((q2.wd-q1.wd)/(2*expected)-1),.49)

    def test_refinement_monotonic_time_and_failed_budget(self):
        times=[case['t_d'] for case in self.data['cases']]
        values=[wd_infinite_pressure(t).wd for t in times]
        self.assertTrue(all(a<b for a,b in zip(values,values[1:])))
        for t in (.0037,3.7,3700):
            loose=wd_infinite_pressure(t,relative_tolerance=1e-3)
            fine=wd_infinite_pressure(t,relative_tolerance=2e-5)
            expected=next(c['wd'] for c in self.data['cases'] if c['t_d']==t)
            self.assertGreaterEqual(fine.cells,loose.cells)
            self.assertLess(abs(fine.wd/expected-1),2e-5)
        with self.assertRaisesRegex(WdError,'mesh_not_converged'):
            wd_infinite_pressure(1,relative_tolerance=2e-5,max_cells=128)

    def test_typed_domain_and_numerical_controls(self):
        for value in (None,True,'1',float('nan'),float('inf'),10**1000):
            with self.subTest(value=type(value)),self.assertRaisesRegex(WdError,'invalid_number'):
                wd_infinite_pressure(value)
        for value in (-1,1e-9,math.nextafter(1e-8,0),math.nextafter(1e6,math.inf),1e7):
            with self.subTest(value=value),self.assertRaisesRegex(WdError,'outside_time_domain'):
                wd_infinite_pressure(value)
        for value in (0,1e-8,.1):
            with self.assertRaisesRegex(WdError,'invalid_tolerance'):
                wd_infinite_pressure(0,relative_tolerance=value)
        for value in (0,64,129,4096,True,128.0):
            with self.assertRaisesRegex(WdError,'invalid_budget'):
                wd_infinite_pressure(0,max_cells=value)
        with self.assertRaisesRegex(WdError,'invalid_number'):
            wd_infinite_pressure(0,relative_tolerance=False)


if __name__=='__main__':
    unittest.main()
