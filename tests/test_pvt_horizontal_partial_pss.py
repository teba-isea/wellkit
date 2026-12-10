"""Synthetic public API checks; original Case-1 formulas evaluated independently."""
from dataclasses import FrozenInstanceError
from decimal import Decimal as D, localcontext
from pathlib import Path
import json
import math
import unittest

from petro_methods._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS, PartialHorizontalPSSError
from petro_methods._kernels.pvt.horizontal_pss import CenteredHorizontalPSS
from petro_methods._kernels.pvt.pss_material_balance import pss_material_balance, MaterialBalanceError

CONTEXT='babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint'
FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-horizontal-partial-pss.json'


def model(**changes):
    kw=dict(permeability_m2=1e-13,viscosity_pa_s=.001,box_x_m=100,box_y_m=100,
            thickness_m=10,well_length_m=50,well_radius_m=.01,context=CONTEXT,
            permeability_unit='m2',length_unit='m',viscosity_unit='Pa*s')
    kw.update(changes)
    return CenteredPartialHorizontalPSS(**kw)


def oracle(kw):
    with localcontext() as c:
        c.prec=85
        def dec(n):
            x=kw[n]
            return D.from_float(x) if type(x) is float else D(x)
        a,b,h,length,rw,k,mu=map(dec,('box_x_m','box_y_m','thickness_m','well_length_m',
                                      'well_radius_m','permeability_m2','viscosity_pa_s'))
        p=length/b
        def f(x):
            if x<=1:return -x*(D('.145')+x.ln()-D('.137')*x*x)
            y=2-x
            return y*(D('.145')+y.ln()-D('.137')*y*y)
        # Unsimplified Eqs.5–9 with ymid=b/2 and x/z center, not production log1p.
        pxyz=(b/length-1)*((h/rw).ln()-D('1.84'))
        pxy=2*b*b/(length*h)*(f(length/(2*b))+(f((2*b+length)/(2*b))-f((2*b-length)/(2*b)))/2)
        skin=pxyz+pxy
        ch=D('6.28')*(a/h)/12-(a/h).ln()/2-D('1.088')
        resistance=((a*h).sqrt()/rw).ln()+ch-D('.75')+skin
        pi=D('3.141592653589793238462643383279502884197169399375105820974944592307816406286')
        j=2*pi*k*b/(mu*resistance)
        return dict(restricted_entry_skin=skin,resistance=resistance,productivity_m3_per_pa_s=j)


def forecast(m,times):
    return m.forecast(times,initial_pressure_pa=3e7,bottomhole_pressure_pa=1e7,
                      storage_m3_per_pa=1e-5,pressure_unit='Pa',volume_unit='m3',time_unit='s')


class PartialHorizontalTests(unittest.TestCase):
    def test_synthetic_fixture_and_forecast(self):
        for case in json.loads(FIXTURE.read_text())['cases']:
            with self.subTest(case=case['id']):
                m=model(**case['inputs'])
                for field,expected in case['expected'].items():
                    self.assertAlmostEqual(getattr(m,field),float(expected),delta=max(1e-28,abs(float(expected))*3e-14))
                states=forecast(m,[s['time_s'] for s in case['forecast']])
                for s,e in zip(states,case['forecast']):
                    self.assertAlmostEqual(s.average_pressure_pa,float(e['average_pressure_pa']),delta=1e-7)
                    self.assertAlmostEqual(s.rate_m3_per_s,float(e['rate_m3_per_s']),delta=1e-13)
                    self.assertAlmostEqual(s.cumulative_m3,float(e['cumulative_m3']),delta=1e-12)
                    self.assertAlmostEqual(s.cumulative_m3,1e-5*(3e7-s.average_pressure_pa),delta=1e-12)
                with self.assertRaises(FrozenInstanceError):m.restricted_entry_skin=0

    def test_unsimplified_decimal_grid_and_near_full_limit(self):
        for a,b in ((100,100),(120,160),(200,100)):
            for p in (.5,.625,.75,.875,1):
                m=model(box_x_m=a,box_y_m=b,well_length_m=b*p)
                actual={n:getattr(m,n) for n in ('box_x_m','box_y_m','thickness_m',
                    'well_length_m','well_radius_m','permeability_m2','viscosity_pa_s')}
                expected=oracle(actual)
                self.assertAlmostEqual(m.productivity_m3_per_pa_s/float(expected['productivity_m3_per_pa_s']),1,delta=3e-14)
                self.assertAlmostEqual(m.restricted_entry_skin,float(expected['restricted_entry_skin']),delta=2e-14)
        near=model(well_length_m=math.nextafter(100,0))
        expected=oracle({n:getattr(near,n) for n in ('box_x_m','box_y_m','thickness_m',
            'well_length_m','well_radius_m','permeability_m2','viscosity_pa_s')})
        self.assertGreater(near.restricted_entry_skin,0)
        self.assertAlmostEqual(near.restricted_entry_skin/float(expected['restricted_entry_skin']),1,delta=5e-14)

    def test_exact_reduction_and_public_balance(self):
        full=model(well_length_m=100)
        old=CenteredHorizontalPSS(permeability_m2=1e-13,viscosity_pa_s=.001,
            box_x_m=100,box_y_m=100,thickness_m=10,well_length_m=100,well_radius_m=.01,
            context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
            permeability_unit='m2',length_unit='m',viscosity_unit='Pa*s')
        self.assertEqual(full.restricted_entry_skin,0)
        self.assertEqual(full.resistance,old.resistance)
        self.assertEqual(full.productivity_m3_per_pa_s,old.productivity_m3_per_pa_s)
        self.assertEqual(forecast(full,[0,1000,2000]),forecast(old,[0,1000,2000]))
        partial=model(); times=[2000,0,1000,1000]
        expected=pss_material_balance(times,initial_pressure_pa=3e7,bottomhole_pressure_pa=1e7,
            storage_m3_per_pa=1e-5,productivity_m3_per_pa_s=partial.productivity_m3_per_pa_s,
            pressure_unit='Pa',volume_unit='m3',time_unit='s')
        self.assertEqual(forecast(partial,times),expected)
        self.assertEqual(times,[2000,0,1000,1000])
        self.assertEqual(forecast(partial,[]),())
        with self.assertRaises(MaterialBalanceError):forecast(partial,[-1])

    def test_length_effect_and_normalization(self):
        models=[model(well_length_m=x) for x in (50,60,75,90,100)]
        self.assertTrue(all(a.productivity_m3_per_pa_s<b.productivity_m3_per_pa_s for a,b in zip(models,models[1:])))
        m=models[0]
        # Numerator is full box width b, not perforated length L.
        expected=2*math.pi*m.permeability_m2*m.box_y_m/(m.viscosity_pa_s*m.resistance)
        self.assertAlmostEqual(m.productivity_m3_per_pa_s/expected,1,delta=2e-15)
        doubled=model(permeability_m2=2e-13)
        self.assertEqual(m.restricted_entry_skin,doubled.restricted_entry_skin)
        self.assertEqual(doubled.productivity_m3_per_pa_s,2*m.productivity_m3_per_pa_s)
        dilated=model(box_x_m=200,box_y_m=200,thickness_m=20,well_length_m=100,well_radius_m=.02)
        self.assertEqual(m.restricted_entry_skin,dilated.restricted_entry_skin)
        self.assertEqual(dilated.productivity_m3_per_pa_s,2*m.productivity_m3_per_pa_s)

    def reject(self,code,**kw):
        with self.assertRaises(PartialHorizontalPSSError) as caught:model(**kw)
        self.assertEqual(caught.exception.code,code)

    def test_scope_boundaries_and_rejections(self):
        self.assertGreater(model(box_x_m=75,box_y_m=100).restricted_entry_skin,0)
        self.reject('case1_domain',box_x_m=74)
        self.reject('case1_domain',box_y_m=1000,well_length_m=500)
        self.reject('penetration_domain',well_length_m=49)
        self.reject('penetration_domain',well_length_m=math.nextafter(100,math.inf))
        self.reject('unsupported_context',context='vertical_partial_penetration')
        self.reject('unsupported_units',permeability_unit='md')
        self.reject('unsupported_units',length_unit='ft')
        self.reject('unsupported_units',viscosity_unit='cP')
        for field in ('permeability_m2','viscosity_pa_s','box_x_m','box_y_m',
                      'thickness_m','well_radius_m','well_length_m'):
            for val in (True,'1',0,-1,math.nan,math.inf,10**1000):
                self.reject('invalid_'+field,**{field:val})
        self.reject('aspect_domain',box_x_m=201)
        self.reject('length_domain',box_y_m=99,well_length_m=50)
        self.reject('radius_domain',well_radius_m=.1)


if __name__=='__main__':unittest.main()
