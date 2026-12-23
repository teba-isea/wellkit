import json
import math
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from wellkit._kernels.pvt.horizontal_pss import CenteredHorizontalPSS, HorizontalPSSError
from wellkit._kernels.pvt.pss_material_balance import MaterialBalanceError, pss_material_balance

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-horizontal-pss.json'


class HorizontalTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())

    def make(self,**kwargs):
        return CenteredHorizontalPSS(**(self.data['model']|kwargs))

    def test_public_shape_table_and_productivity_oracle(self):
        for row in self.data['public_table_1']:
            model=self.make(box_x_m=row['aspect']*10)
            self.assertAlmostEqual(model.log_shape_factor,row['approximate_log_shape'],delta=3e-4)
            # Independent use of the original exact shape column, not the fitted shape expression.
            denominator=math.log(math.sqrt(model.box_x_m*model.thickness_m)/model.well_radius_m)+row['exact_log_shape']-.75
            reference=2*math.pi*model.permeability_m2*model.box_y_m/(model.viscosity_pa_s*denominator)
            self.assertAlmostEqual(model.productivity_m3_per_pa_s/reference,1,delta=5e-4)
            self.assertGreater(model.total_resistance,0)

    def test_decimal_formula_and_forecast_entry_point(self):
        model=self.make()
        self.assertAlmostEqual(model.log_shape_factor,self.data['expected_log_shape'],delta=1e-14)
        self.assertAlmostEqual(model.total_resistance,self.data['expected_resistance'],delta=1e-14)
        self.assertAlmostEqual(model.productivity_m3_per_pa_s/self.data['expected_productivity'],1,delta=1e-14)
        times=self.data['times_s'][:]
        rows=model.forecast(iter(times),**self.data['forecast'])
        for row,expected in zip(rows,self.data['expected_states']):
            self.assertAlmostEqual(row.average_pressure_pa,expected[0],delta=1e-7)
            self.assertAlmostEqual(row.rate_m3_per_s,expected[1],delta=1e-13)
            self.assertAlmostEqual(row.cumulative_m3,expected[2],delta=1e-12)
            self.assertAlmostEqual(row.cumulative_m3,1e-5*(3e7-row.average_pressure_pa),delta=1e-12)
        self.assertEqual(rows,pss_material_balance(times,productivity_m3_per_pa_s=model.productivity_m3_per_pa_s,
                                                **self.data['forecast']))
        self.assertEqual(times,self.data['times_s'])
        self.assertEqual(model.forecast([],**self.data['forecast']),())
        zero=model.forecast([0,100],**(self.data['forecast']|dict(initial_pressure_pa=1e7)))
        self.assertTrue(all(r.rate_m3_per_s==r.cumulative_m3==0 for r in zero))
        with self.assertRaises(FrozenInstanceError):
            model.box_x_m=20

    def test_independent_reduction_and_scaling(self):
        model=self.make()
        # Unsimplified Eq.3 with separately evaluated centered Eq.4, at 70 digits.
        with localcontext() as ctx:
            ctx.prec=70
            a,h,rw=map(Decimal,('100','10','.01'))
            shape=Decimal('6.28')*(a/h)*(Decimal(1)/3-Decimal(1)/2+Decimal(1)/4)-(a/h).ln()/2-Decimal('1.088')
            denominator=(a*h).sqrt().__truediv__(rw).ln()+shape-Decimal('.75')
            self.assertAlmostEqual(model.total_resistance,float(denominator),delta=1e-14)
        self.assertEqual(2*model.productivity_m3_per_pa_s,replace(model,permeability_m2=2e-13).productivity_m3_per_pa_s)
        self.assertEqual(model.productivity_m3_per_pa_s/2,replace(model,viscosity_pa_s=.002).productivity_m3_per_pa_s)
        longer=replace(model,well_length_m=2000,box_y_m=2000)
        self.assertEqual(longer.total_resistance,model.total_resistance)
        self.assertEqual(longer.productivity_m3_per_pa_s,2*model.productivity_m3_per_pa_s)
        # Uniform spatial dilation preserves the dimensionless geometry; J grows with length b.
        enlarged=replace(model,box_x_m=200,box_y_m=2000,thickness_m=20,well_length_m=2000,well_radius_m=.02)
        self.assertEqual(enlarged.total_resistance,model.total_resistance)
        self.assertEqual(enlarged.productivity_m3_per_pa_s,2*model.productivity_m3_per_pa_s)
        self.assertLess(replace(model,box_x_m=200).productivity_m3_per_pa_s,model.productivity_m3_per_pa_s)

    def test_context_penetration_units_and_model_domain(self):
        for context in ('joshi-steady','off-center','anisotropic','fracture',None):
            with self.assertRaisesRegex(HorizontalPSSError,'unsupported_context'):
                self.make(context=context)
        for key,value in (('permeability_unit','md'),('length_unit','ft'),('viscosity_unit','cP')):
            with self.assertRaisesRegex(HorizontalPSSError,'unsupported_units'):
                self.make(**{key:value})
        for key in ('permeability_m2','viscosity_pa_s','box_x_m','box_y_m','thickness_m','well_length_m','well_radius_m'):
            for value in (None,0,-1,True,'1',math.inf,math.nan,10**1000):
                with self.assertRaises(HorizontalPSSError):
                    self.make(**{key:value})
        for length in (500,1001):
            with self.assertRaisesRegex(HorizontalPSSError,'unsupported_penetration'):
                self.make(well_length_m=length)
        for x in (49,201):
            with self.assertRaisesRegex(HorizontalPSSError,'aspect_domain'):
                self.make(box_x_m=x)
        with self.assertRaisesRegex(HorizontalPSSError,'length_domain'):
            self.make(box_y_m=99,well_length_m=99)
        for radius in (1e-7,.011):
            with self.assertRaisesRegex(HorizontalPSSError,'radius_domain'):
                self.make(well_radius_m=radius)
        for field,value,code in [('volume_unit','STB','unsupported_units'),('storage_m3_per_pa',0,'invalid_storage'),
                                 ('bottomhole_pressure_pa',4e7,'invalid_pressure')]:
            with self.assertRaises(MaterialBalanceError) as caught:
                self.make().forecast([0],**(self.data['forecast']|{field:value}))
            self.assertEqual(caught.exception.code,code)

    def test_numeric_range_and_boundary_values(self):
        for aspect in (5,20):
            for ratio in (1e-6,1e-3):
                model=self.make(box_x_m=aspect*10,well_radius_m=ratio*10)
                self.assertTrue(math.isfinite(model.productivity_m3_per_pa_s))
        extreme=self.make(permeability_m2=1e300,viscosity_pa_s=1e300,box_y_m=1e100,well_length_m=1e100)
        self.assertTrue(math.isfinite(extreme.productivity_m3_per_pa_s))
        for k,mu in ((1e308,1e-308),(1e-308,1e308)):
            with self.assertRaisesRegex(HorizontalPSSError,'productivity_range'):
                self.make(permeability_m2=k,viscosity_pa_s=mu)


if __name__=='__main__':
    unittest.main()
