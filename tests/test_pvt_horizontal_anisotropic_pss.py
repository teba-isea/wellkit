"""Synthetic public API checks for the bounded anisotropic PSS contract."""
from dataclasses import FrozenInstanceError
from decimal import Decimal as D, localcontext
from pathlib import Path
import json
import math
import unittest

from petro_methods._kernels.pvt.horizontal_anisotropic_pss import (
    CenteredAnisotropicHorizontalPSS, AnisotropicHorizontalPSSError,
)
from petro_methods._kernels.pvt.horizontal_pss import CenteredHorizontalPSS
from petro_methods._kernels.pvt.pss_material_balance import pss_material_balance, MaterialBalanceError

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-horizontal-anisotropic-pss.json'
CONTEXT='babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema'


def model(**changes):
    kw=dict(permeability_x_m2=4e-13,permeability_z_m2=1e-13,viscosity_pa_s=.001,
            box_x_m=200,box_y_m=1000,thickness_m=10,well_length_m=1000,
            well_radius_m=.01,context=CONTEXT,permeability_unit='m2',
            length_unit='m',viscosity_unit='Pa*s')
    kw.update(changes)
    return CenteredAnisotropicHorizontalPSS(**kw)


def forecast(m,times):
    return m.forecast(times,initial_pressure_pa=3e7,bottomhole_pressure_pa=1e7,
                      storage_m3_per_pa=1e-5,pressure_unit='Pa',volume_unit='m3',time_unit='s')


class AnisotropicHorizontalTests(unittest.TestCase):
    def test_synthetic_fixture_and_public_forecast(self):
        for case in json.loads(FIXTURE.read_text())['cases']:
            with self.subTest(case=case['id']):
                m=model(**case['inputs'])
                for field,value in case['expected'].items():
                    self.assertAlmostEqual(getattr(m,field),float(value),delta=abs(float(value))*3e-14)
                times=[s['time_s'] for s in case['forecast']]
                actual=forecast(m,times)
                for state,expected in zip(actual,case['forecast']):
                    self.assertAlmostEqual(state.average_pressure_pa,float(expected['average_pressure_pa']),delta=1e-7)
                    self.assertAlmostEqual(state.rate_m3_per_s,float(expected['rate_m3_per_s']),delta=1e-13)
                    self.assertAlmostEqual(state.cumulative_m3,float(expected['cumulative_m3']),delta=1e-12)
                    self.assertAlmostEqual(state.cumulative_m3,1e-5*(3e7-state.average_pressure_pa),delta=1e-12)
                self.assertEqual(times,[s['time_s'] for s in case['forecast']])
                with self.assertRaises(FrozenInstanceError):m.resistance=0

    def test_independent_unsimplified_decimal_oracle_grid(self):
        pi=D('3.1415926535897932384626433832795028841971693993751058209749445923078164')
        with localcontext() as c:
            c.prec=75
            for ratio in (1,4,16,64):
                for aspect in (5,10,20):
                    # Powers of two avoid an ambiguous requested ratio boundary.
                    kz=2**-44;kx=kz*ratio;h=8;a=h*math.sqrt(ratio)*aspect
                    m=model(permeability_x_m2=kx,permeability_z_m2=kz,
                            thickness_m=h,box_x_m=a,well_radius_m=.001)
                    x,z,ah,hh,b,rw,mu=map(lambda x:D(str(x)),(kx,kz,a,h,1000,.001,.001))
                    u=ah/hh*(z/x).sqrt()
                    ch=D('6.28')*u*(D(1)/3-D(1)/2+D(1)/4)-u.ln()/2-D('1.088')
                    resistance=((ah*hh).sqrt()/rw).ln()+ch-D('.75')
                    expected=2*pi*(x*z).sqrt()*b/(mu*resistance)
                    self.assertAlmostEqual(m.productivity_m3_per_pa_s/float(expected),1,delta=3e-14)

    def test_isotropic_reduction_preserves_accepted_api(self):
        new=model(permeability_x_m2=1e-13,permeability_z_m2=1e-13,box_x_m=100)
        old=CenteredHorizontalPSS(permeability_m2=1e-13,viscosity_pa_s=.001,
             box_x_m=100,box_y_m=1000,thickness_m=10,well_length_m=1000,well_radius_m=.01,
             context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
             permeability_unit='m2',length_unit='m',viscosity_unit='Pa*s')
        self.assertEqual(new.resistance,old.resistance)
        self.assertEqual(new.log_shape_factor,old.log_shape_factor)
        self.assertEqual(new.productivity_m3_per_pa_s,old.productivity_m3_per_pa_s)
        self.assertEqual(forecast(new,[0,100,200]),forecast(old,[0,100,200]))

    def test_algebraic_scaling_is_not_an_equivalent_radius_substitution(self):
        m=model()
        g=m.anisotropy_ratio**.25
        reduced=CenteredHorizontalPSS(permeability_m2=m.effective_permeability_m2,
             viscosity_pa_s=m.viscosity_pa_s,box_x_m=m.box_x_m/g,box_y_m=m.box_y_m,
             thickness_m=m.thickness_m*g,well_length_m=m.well_length_m,
             well_radius_m=m.well_radius_m,
             context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
             permeability_unit='m2',length_unit='m',viscosity_unit='Pa*s')
        self.assertAlmostEqual(m.resistance,reduced.resistance,delta=1e-14)
        self.assertAlmostEqual(m.productivity_m3_per_pa_s/reduced.productivity_m3_per_pa_s,1,delta=3e-15)
        # Radius remains physical rw. A capacity-radius correction gives another contract.
        capacity_rw=m.well_radius_m*(g+1/g)/2
        self.assertNotEqual(capacity_rw,m.well_radius_m)

    def test_public_balance_composition_and_half_life(self):
        m=model();times=[200,0,100,100]
        actual=forecast(m,times)
        expected=pss_material_balance(times,initial_pressure_pa=3e7,bottomhole_pressure_pa=1e7,
             storage_m3_per_pa=1e-5,productivity_m3_per_pa_s=m.productivity_m3_per_pa_s,
             pressure_unit='Pa',volume_unit='m3',time_unit='s')
        self.assertEqual(actual,expected)
        self.assertEqual(forecast(m,[]),())
        t=1e-5*math.log(2)/m.productivity_m3_per_pa_s
        half=forecast(m,[t])[0]
        self.assertAlmostEqual(half.average_pressure_pa,2e7,delta=1e-7)
        self.assertAlmostEqual(half.cumulative_m3,100,delta=1e-12)
        with self.assertRaises(MaterialBalanceError):forecast(m,[-1])

    def reject(self,code,**kw):
        with self.assertRaises(AnisotropicHorizontalPSSError) as caught:model(**kw)
        self.assertEqual(caught.exception.code,code)

    def test_numeric_scope_and_label_rejections(self):
        for field in ('permeability_x_m2','permeability_z_m2','viscosity_pa_s',
                      'box_x_m','box_y_m','thickness_m','well_length_m','well_radius_m'):
            for value in (True,'1',0,-1,math.nan,math.inf,10**1000):
                self.reject('invalid_'+field,**{field:value})
        self.reject('unsupported_context',context='uniform_pressure_equivalent_radius')
        self.reject('unsupported_units',permeability_unit='md')
        self.reject('unsupported_units',length_unit='ft')
        self.reject('unsupported_units',viscosity_unit='cP')
        self.reject('unsupported_penetration',well_length_m=999)
        self.reject('anisotropy_domain',permeability_x_m2=1e-14)
        self.reject('anisotropy_domain',permeability_x_m2=1e-9)
        self.reject('scaled_aspect_domain',box_x_m=99)
        self.reject('scaled_aspect_domain',box_x_m=401)
        self.reject('scaled_length_domain',box_y_m=100,well_length_m=100)
        self.reject('scaled_radius_domain',well_radius_m=1e-8)
        self.reject('scaled_radius_domain',well_radius_m=.1)

    def test_scaled_geometry_boundaries(self):
        # R=16 gives h'=20 exactly: independent exact boundary construction.
        kw=dict(permeability_x_m2=16*2**-44,permeability_z_m2=2**-44,
                thickness_m=10,box_x_m=200,box_y_m=200,well_length_m=200)
        for radius in (2e-5,.02):
            self.assertGreater(model(**kw,well_radius_m=radius).productivity_m3_per_pa_s,0)
        self.reject('scaled_length_domain',**{**kw,'box_y_m':199,'well_length_m':199})
        self.reject('scaled_radius_domain',**kw,well_radius_m=1.9e-5)
        self.reject('scaled_radius_domain',**kw,well_radius_m=.021)
        m=model(); dilated=model(box_x_m=400,box_y_m=2000,thickness_m=20,
                                 well_length_m=2000,well_radius_m=.02)
        self.assertEqual(m.resistance,dilated.resistance)
        self.assertEqual(dilated.productivity_m3_per_pa_s,2*m.productivity_m3_per_pa_s)

    def test_scalings_and_representability(self):
        m=model()
        twice=model(permeability_x_m2=8e-13,permeability_z_m2=2e-13)
        self.assertAlmostEqual(twice.productivity_m3_per_pa_s/m.productivity_m3_per_pa_s,2,delta=1e-14)
        length=model(box_y_m=2000,well_length_m=2000)
        self.assertEqual(length.resistance,m.resistance)
        self.assertEqual(length.productivity_m3_per_pa_s,2*m.productivity_m3_per_pa_s)
        self.reject('productivity_range',permeability_x_m2=1e308,permeability_z_m2=1e308,
                    viscosity_pa_s=1e-300,box_x_m=100)
        self.reject('productivity_range',permeability_x_m2=5e-324,permeability_z_m2=5e-324,
                    viscosity_pa_s=1e308,box_x_m=100)
        # k*b overflows by itself, but viscosity cancels it in final J.
        huge=model(permeability_x_m2=1e308,permeability_z_m2=1e308,
                   viscosity_pa_s=1e308,box_x_m=100)
        self.assertTrue(math.isfinite(huge.productivity_m3_per_pa_s))


if __name__=='__main__':unittest.main()
