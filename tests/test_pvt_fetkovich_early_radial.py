from dataclasses import FrozenInstanceError, replace
from decimal import localcontext
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.fetkovich_early_radial import early_radial_rate
from wellkit._kernels.pvt.fetkovich_radial import physical_rate
from wellkit._kernels.pvt.fetkovich_transient import TransientError, RadialScales, radial_rate


class EarlyRadialTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).resolve().parents[1]/'specs/cases/fetkovich-early-radial.json').read_text())

    def scales(self):
        return RadialScales(permeability_m2=1e-13,thickness_m=10,viscosity_pa_s=.001,porosity=.2,
                            total_compressibility_per_pa=1e-9,well_radius_m=.1,initial_pressure_pa=2e7,
                            bottomhole_pressure_pa=1e7,formation_volume_factor_m3_m3=1.2)

    def test_independent_laplace_inversion_grid(self):
        previous=math.inf
        for row in self.fixture()['cases']:
            r=early_radial_rate(row['t_d'])
            self.assertTrue(math.isclose(r.rate_d,float(row['q_d']),rel_tol=1e-8),(r,row))
            self.assertLess(r.rate_d,previous);previous=r.rate_d
            self.assertGreaterEqual(r.quadrature_error_estimate,0)
            self.assertLessEqual(r.evaluations,20000)
        with self.assertRaises(FrozenInstanceError): r.rate_d=1

    def test_join_one_and_previous_rejections_preserved(self):
        at=early_radial_rate(1,relative_tolerance=1e-10)
        old=radial_rate(1,relative_tolerance=1e-10)
        self.assertTrue(math.isclose(at.rate_d,old.rate_d,rel_tol=1e-10))
        left=early_radial_rate(math.nextafter(1,0))
        right=radial_rate(math.nextafter(1,math.inf))
        self.assertTrue(math.isclose(left.rate_d,right.rate_d,rel_tol=1e-8))
        with self.assertRaises(TransientError): radial_rate(.99)
        with self.assertRaises(TransientError): early_radial_rate(math.nextafter(1,math.inf))

    def test_initial_asymptotic_is_not_finite_at_zero(self):
        # Derived from large-s K1/K0, not a small-t fitted coefficient.
        for t in [.01,.02,.04]:
            q=early_radial_rate(t).rate_d
            four=1/math.sqrt(math.pi*t)+.5-math.sqrt(t)/(4*math.sqrt(math.pi))+t/8
            self.assertTrue(math.isclose(q,four,rel_tol=3e-4))
        ratios=[early_radial_rate(t).rate_d*math.sqrt(math.pi*t) for t in [.01,.1,1]]
        self.assertLess(ratios[0],ratios[1]);self.assertLess(ratios[1],ratios[2])
        self.assertLess(abs(ratios[0]-1),.09)
        for t in [0,-1,1e-300,.001,math.nextafter(.01,0),1e300]:
            with self.assertRaises(TransientError) as cm: early_radial_rate(t)
            self.assertEqual(cm.exception.code,'invalid_domain')

    def test_refinement_and_decimal_context(self):
        for t in [.01,.17,1]:
            coarse=early_radial_rate(t,relative_tolerance=1e-6)
            fine=early_radial_rate(t,relative_tolerance=1e-10)
            self.assertTrue(math.isclose(coarse.rate_d,fine.rate_d,rel_tol=1e-8))
            self.assertLess(fine.quadrature_error_estimate,coarse.quadrature_error_estimate)
        with localcontext() as ctx:
            ctx.prec=7;ctx.Emax=4;ctx.Emin=-4
            same=early_radial_rate(.01)
        self.assertEqual(same,early_radial_rate(.01))

    def test_physical_pressure_and_scale(self):
        scales=self.scales();td=.25
        result=physical_rate(scales,td*scales.time_scale_s)
        q=early_radial_rate(td).rate_d
        expected=q*2*math.pi*1e-13*10*1e7/(.001*1.2)
        self.assertTrue(math.isclose(result.surface_rate_m3_s,expected,rel_tol=1e-14))
        # Same t_D: k multiplies rates, phi/mu/c/r_w determine elapsed time.
        for other,factor in [(replace(scales,permeability_m2=2e-13),2),
                             (replace(scales,thickness_m=20),2),
                             (replace(scales,formation_volume_factor_m3_m3=2.4),.5),
                             (replace(scales,bottomhole_pressure_pa=1.5e7),.5),
                             (replace(scales,well_radius_m=.2),1)]:
            changed=physical_rate(other,td*other.time_scale_s)
            self.assertTrue(math.isclose(changed.surface_rate_m3_s,factor*expected,rel_tol=1e-14))
        for edge in [.01,1]:
            edge_result=physical_rate(scales,edge*scales.time_scale_s)
            self.assertTrue(math.isclose(edge_result.radial.time_d,edge,rel_tol=1e-15))
        with self.assertRaises(TransientError): physical_rate(scales,1e-300)
        with self.assertRaises(TransientError): physical_rate(scales,1e300)
        with self.assertRaises(TransientError): physical_rate(None,1)

    def test_invalid_input_and_budget(self):
        for x in [True,None,'1',float('nan'),float('inf'),10**1000]:
            with self.assertRaises(TransientError): early_radial_rate(x)
        for kw in [dict(relative_tolerance=True),dict(relative_tolerance=1e-11),dict(relative_tolerance=.1),
                   dict(max_evaluations=63),dict(max_evaluations=100001),dict(max_evaluations=100.),dict(max_evaluations=True)]:
            with self.assertRaises(TransientError): early_radial_rate(.1,**kw)
        with self.assertRaises(TransientError) as cm: early_radial_rate(.01,max_evaluations=64)
        self.assertEqual(cm.exception.code,'quadrature_not_converged')
        for elapsed in [0,-1,True,float('inf')]:
            with self.assertRaises(TransientError): physical_rate(self.scales(),elapsed)


if __name__ == '__main__': unittest.main()
