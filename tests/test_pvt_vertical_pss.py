import json
import math
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from wellkit._kernels.pvt.pss_material_balance import MaterialBalanceError, pss_material_balance
from wellkit._kernels.pvt.vertical_pss import VerticalPSS, VerticalPSSError

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-vertical-pss.json'


class VerticalTests(unittest.TestCase):
    def make(self, **kwargs):
        options=dict(permeability_m2=1e-12,thickness_m=10,viscosity_pa_s=.001,
                     well_radius_m=1,drainage_radius_m=10,skin=1,
                     context='closed_disk_centered_single_phase_pss',permeability_unit='m2',
                     length_unit='m',viscosity_unit='Pa*s')
        return VerticalPSS(**(options|kwargs))

    def test_synthetic_geometry_and_forecast_entry_point(self):
        data=json.loads(FIXTURE.read_text())
        model=VerticalPSS(**data['geometry'])
        self.assertAlmostEqual(model.geometric_resistance,data['expected_geometric_resistance'],delta=1e-14)
        self.assertAlmostEqual(model.productivity_m3_per_pa_s/data['expected_productivity'],1,delta=1e-14)
        times=data['times_s'][:]
        rows=model.forecast(iter(times),**data['model'])
        for row,expected in zip(rows,data['expected_states']):
            self.assertAlmostEqual(row.average_pressure_pa,expected[0],delta=1e-7)
            self.assertAlmostEqual(row.rate_m3_per_s,expected[1],delta=1e-13)
            self.assertAlmostEqual(row.cumulative_m3,expected[2],delta=1e-12)
            self.assertAlmostEqual(row.cumulative_m3,1e-5*(30000000-row.average_pressure_pa),delta=1e-12)
        direct=pss_material_balance(times,productivity_m3_per_pa_s=model.productivity_m3_per_pa_s,**data['model'])
        self.assertEqual(rows,direct)
        self.assertEqual(times,data['times_s'])
        self.assertEqual(model.forecast([],**data['model']),())
        zero=model.forecast([0,100],**(data['model']|dict(initial_pressure_pa=10000000)))
        self.assertTrue(all(r.rate_m3_per_s==r.cumulative_m3==0 for r in zero))
        with self.assertRaises(FrozenInstanceError):
            model.skin=2

    def test_independent_darcy_profile_and_area_average(self):
        # Integrate the profile from local Darcy flow q(r)/q=(re^2-r^2)/(re^2-rw^2).
        # Independent composite Simpson quadrature of mean pressure, not closed-form F.
        rw,re=1,2
        delta=re*re-rw*rw
        def integrand(r):
            profile=(re*re*math.log(r/rw)-(r*r-rw*rw)/2)/delta
            return 2*r*profile/delta
        n=2000
        step=(re-rw)/n
        average=step/3*(integrand(rw)+integrand(re)+
                       sum((4 if i%2 else 2)*integrand(rw+i*step) for i in range(1,n)))
        model=self.make(drainage_radius_m=re,skin=0)
        self.assertAlmostEqual(model.geometric_resistance,average,delta=1e-12)
        q=1e-5
        c=q*model.viscosity_pa_s/(2*math.pi*model.permeability_m2*model.thickness_m)
        mean_drawdown=c*average
        self.assertAlmostEqual(model.productivity_m3_per_pa_s*mean_drawdown/q,1,delta=1e-12)
        self.assertEqual((re*re-rw*rw)/delta,1)
        self.assertEqual((re*re-re*re)/delta,0)
        self.assertLess(model.geometric_resistance,math.log(re/rw))

    def test_finite_radius_small_well_and_thin_annulus_limits(self):
        with localcontext() as ctx:
            ctx.prec=90
            for ratio in (2,10,1e6,math.nextafter(1,math.inf)):
                r=Decimal.from_float(ratio)
                a=1/(r*r)
                f=(r.ln()-Decimal(3)/4+a-a*a/4)/(1-a)**2
                actual=self.make(drainage_radius_m=ratio,skin=0).geometric_resistance
                self.assertAlmostEqual(actual/float(f),1,delta=2e-14)
        model=self.make(drainage_radius_m=1e6,skin=0)
        self.assertAlmostEqual(model.geometric_resistance-(math.log(1e6)-.75),0,delta=3e-11)
        thin=self.make(drainage_radius_m=math.nextafter(1,math.inf),skin=0)
        self.assertAlmostEqual(thin.geometric_resistance/(math.log(thin.drainage_radius_m)/3),1,delta=1e-14)
        # Common length scaling changes h and radii, not dimensionless resistance.
        scaled=replace(model,well_radius_m=2,drainage_radius_m=2e6,thickness_m=20)
        self.assertEqual(model.geometric_resistance,scaled.geometric_resistance)
        self.assertEqual(2*model.productivity_m3_per_pa_s,scaled.productivity_m3_per_pa_s)

    def test_productivity_scaling_skin_and_range(self):
        model=self.make(skin=0)
        self.assertEqual(2*model.productivity_m3_per_pa_s,replace(model,permeability_m2=2e-12).productivity_m3_per_pa_s)
        self.assertEqual(model.productivity_m3_per_pa_s/2,replace(model,viscosity_pa_s=.002).productivity_m3_per_pa_s)
        self.assertLess(self.make(skin=2).productivity_m3_per_pa_s,model.productivity_m3_per_pa_s)
        narrow=self.make(well_radius_m=.1,drainage_radius_m=1000,skin=0)
        self.assertEqual(2*narrow.productivity_m3_per_pa_s,replace(narrow,skin=-narrow.geometric_resistance/2).productivity_m3_per_pa_s)
        for skin in (-model.geometric_resistance,-100):
            with self.assertRaisesRegex(VerticalPSSError,'skin_domain'):
                replace(model,skin=skin)
        # Extreme radius ratio is handled without forming re/rw or radii squared.
        extreme=self.make(well_radius_m=1e-300,drainage_radius_m=1e300)
        self.assertTrue(math.isfinite(extreme.geometric_resistance))
        # Numerator multiplication would overflow in ordinary left-to-right arithmetic.
        rescued=self.make(permeability_m2=1e300,thickness_m=1e100,viscosity_pa_s=1e300)
        self.assertTrue(math.isfinite(rescued.productivity_m3_per_pa_s))
        for k,h,mu in ((1e300,1e300,1e-300),(1e-300,1e-300,1e300)):
            with self.assertRaisesRegex(VerticalPSSError,'productivity_range'):
                self.make(permeability_m2=k,thickness_m=h,viscosity_pa_s=mu)

    def test_context_units_singularities_and_propagated_balance_errors(self):
        for context in ('rectangle','fractured','transient','gas-real',None):
            with self.assertRaisesRegex(VerticalPSSError,'unsupported_context'):
                self.make(context=context)
        for key,value in (('permeability_unit','md'),('length_unit','ft'),('viscosity_unit','cP')):
            with self.assertRaisesRegex(VerticalPSSError,'unsupported_units'):
                self.make(**{key:value})
        for key in ('permeability_m2','thickness_m','viscosity_pa_s','well_radius_m','drainage_radius_m'):
            for value in (0,-1,None,True,'1',math.nan,math.inf,10**1000):
                with self.assertRaises(VerticalPSSError):
                    self.make(**{key:value})
        for re in (.5,1):
            with self.assertRaisesRegex(VerticalPSSError,'invalid_radii'):
                self.make(drainage_radius_m=re)
        for skin in (None,True,'1',math.nan,math.inf):
            with self.assertRaisesRegex(VerticalPSSError,'invalid_skin'):
                self.make(skin=skin)
        options=json.loads(FIXTURE.read_text())['model']
        with self.assertRaises(MaterialBalanceError) as caught:
            self.make().forecast([0],**(options|dict(storage_m3_per_pa=0)))
        self.assertEqual(caught.exception.code,'invalid_storage')
        with self.assertRaises(MaterialBalanceError) as caught:
            self.make().forecast([0],**(options|dict(volume_unit='STB')))
        self.assertEqual(caught.exception.code,'unsupported_units')


if __name__ == '__main__':
    unittest.main()
