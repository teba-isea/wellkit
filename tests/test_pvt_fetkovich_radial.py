from dataclasses import replace
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.fetkovich_radial import radial_rate, physical_rate
from wellkit._kernels.pvt.fetkovich_early_radial import early_radial_rate
from wellkit._kernels.pvt.fetkovich_transient import (radial_rate as later_rate,
    interval_mean, RadialScales, TransientError)


class UnifiedRadialTests(unittest.TestCase):
    def scales(self):
        return RadialScales(permeability_m2=1e-13,thickness_m=10,viscosity_pa_s=.001,porosity=.2,
                            total_compressibility_per_pa=1e-9,well_radius_m=.1,initial_pressure_pa=2e7,
                            bottomhole_pressure_pa=1e7,formation_volume_factor_m3_m3=1.2)

    def test_public_contract_against_independent_existing_oracles(self):
        root=Path(__file__).resolve().parents[1]/'specs/cases'
        early=json.loads((root/'fetkovich-early-radial.json').read_text())
        later=json.loads((root/'fetkovich-transient.json').read_text())
        for row in early['degree48_anchors']+later['rates']:
            t=float(row['t_d']);q=float(row['q_d'])
            actual=radial_rate(t)
            self.assertTrue(math.isclose(actual.rate_d,q,rel_tol=1e-8),(t,actual,q))
            self.assertEqual(actual.time_d,t)
        # Preserve the existing numerical interfaces and their exact outputs.
        for t in [.01,.1,1,10,1e6]:
            expected=early_radial_rate(t) if t<1 else later_rate(t)
            self.assertEqual(radial_rate(t),expected)
        with self.assertRaises(TransientError): later_rate(.99)
        with self.assertRaises(TransientError): early_radial_rate(1.01)

    def test_continuity_at_numeric_splice_and_float_neighbors(self):
        left=radial_rate(math.nextafter(1,0),relative_tolerance=1e-10)
        at=radial_rate(1,relative_tolerance=1e-10)
        right=radial_rate(math.nextafter(1,math.inf),relative_tolerance=1e-10)
        self.assertLess(abs(left.rate_d-at.rate_d),1e-10)
        self.assertLess(abs(right.rate_d-at.rate_d),1e-10)
        self.assertEqual(at,later_rate(1,relative_tolerance=1e-10))
        for h in [1e-3,1e-4,1e-5]:
            a,b=radial_rate(1-h).rate_d,radial_rate(1+h).rate_d
            self.assertGreater(a,b)
            self.assertLess(abs(a-b),h)  # shrinking physical difference, no jump
            l=(at.rate_d-a)/h;r=(b-at.rate_d)/h
            self.assertTrue(math.isclose(l,r,rel_tol=.003))

    def test_conservation_only_with_supported_later_mean(self):
        whole=interval_mean(1,10,relative_tolerance=1e-10).mean_rate_d*9
        split=interval_mean(1,2,relative_tolerance=1e-10).mean_rate_d+interval_mean(2,10,relative_tolerance=1e-10).mean_rate_d*8
        self.assertTrue(math.isclose(whole,split,rel_tol=1e-10))
        # Independent Simpson integration of the unified instantaneous entry point.
        n=256;step=9/n
        integral=step/3*math.fsum((1 if i in (0,n) else 4 if i%2 else 2)*
            radial_rate(1+i*step,relative_tolerance=1e-10).rate_d for i in range(n+1))
        self.assertTrue(math.isclose(integral,whole,rel_tol=1e-8),(integral,whole))
        scales=self.scales()
        volume_m3=integral*scales.time_scale_s*scales.surface_rate_scale_m3_s
        expected=whole*scales.time_scale_s*scales.surface_rate_scale_m3_s
        self.assertTrue(math.isclose(volume_m3,expected,rel_tol=1e-8))
        for a,b in [(0,1),(.01,.1),(.5,2)]:
            with self.assertRaises(TransientError): interval_mean(a,b)

    def test_physical_scale_both_bands(self):
        scales=self.scales()
        for td in [.01,.25,1,10,1e6]:
            elapsed=td*scales.time_scale_s
            actual=physical_rate(scales,elapsed)
            evaluator=early_radial_rate if actual.radial.time_d<1 else later_rate
            self.assertEqual(actual.radial,evaluator(actual.radial.time_d))
            q=radial_rate(actual.radial.time_d).rate_d
            expected=q*2*math.pi*1e-13*10*1e7/(.001*1.2)
            self.assertTrue(math.isclose(actual.surface_rate_m3_s,expected,rel_tol=1e-14))
        for td in [.1,100]:
            reference=physical_rate(scales,td*scales.time_scale_s).surface_rate_m3_s
            for other,factor in [(replace(scales,permeability_m2=2e-13),2),
                                 (replace(scales,bottomhole_pressure_pa=1.5e7),.5),
                                 (replace(scales,formation_volume_factor_m3_m3=2.4),.5),
                                 (replace(scales,well_radius_m=.2),1)]:
                actual=physical_rate(other,td*other.time_scale_s)
                self.assertTrue(math.isclose(actual.surface_rate_m3_s,factor*reference,rel_tol=1e-14))

    def test_invalid_extremes_and_forwarded_controls(self):
        for t in [0,-1,.001,math.nextafter(.01,0),math.nextafter(1e6,math.inf),1e300]:
            with self.assertRaises(TransientError) as cm: radial_rate(t)
            self.assertEqual(cm.exception.code,'invalid_domain')
        for x in [True,None,'1',float('inf'),float('nan'),10**1000]:
            with self.assertRaises(TransientError): radial_rate(x)
        for t in [.01,1,1e6]:
            for kw in [dict(relative_tolerance=1e-11),dict(relative_tolerance=True),
                       dict(max_evaluations=63),dict(max_evaluations=True)]:
                with self.assertRaises(TransientError): radial_rate(t,**kw)
            with self.assertRaises(TransientError) as cm: radial_rate(t,max_evaluations=64)
            self.assertEqual(cm.exception.code,'quadrature_not_converged')
        for x in [0,-1,True,None,1e-300,1e300,float('nan')]:
            with self.assertRaises(TransientError): physical_rate(self.scales(),x)
        with self.assertRaises(TransientError): physical_rate(None,1)


if __name__=='__main__': unittest.main()
