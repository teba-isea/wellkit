import json
import math
from dataclasses import FrozenInstanceError
from decimal import Decimal,localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.physical_typecurve_fit import PhysicalFitError,RateObservation,fit_storage
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS
from petro_methods._kernels.pvt.horizontal_pss import CenteredHorizontalPSS
from petro_methods._kernels.pvt.pss_material_balance import MaterialBalanceError

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-physical-typecurve-fit.json'


class PhysicalFitTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())
        self.geometry=VerticalPSS(**self.data['geometry'])
        self.rows=[RateObservation(*r) for r in self.data['observations']]
        self.options={key:self.data[key] for key in ('initial_pressure_pa','bottomhole_pressure_pa',
                      'bounds_m3_per_pa','fit_start_s','fit_stop_s')}
        self.options.update(geometry=self.geometry,**self.data['units'])

    def call(self,rows=None,**kwargs):
        return fit_storage(self.rows if rows is None else rows,**(self.options|kwargs))

    def test_exact_synthetic_selection_fit_and_forecast(self):
        result=self.call(iter(self.rows))
        self.assertAlmostEqual(result.storage_m3_per_pa/1e-6,1,delta=1e-10)
        self.assertLess(result.sse_m6_per_s2,1e-25)
        self.assertEqual(result.status,'interior')
        self.assertTrue(result.informative)
        self.assertFalse(result.at_lower_bound or result.at_upper_bound)
        self.assertEqual(result.excluded_count,4)
        self.assertEqual(len(result.observations),4)
        self.assertEqual(tuple(r.time_s for r in result.observations),tuple(r[0] for r in self.data['observations'][:4]))
        self.assertEqual(result,self.call(reversed(self.rows)))
        self.assertEqual(self.rows,[RateObservation(*r) for r in self.data['observations']])
        times=[0,100,1000]
        self.assertEqual(result.forecast(times),self.geometry.forecast(times,initial_pressure_pa=2e7,
                         bottomhole_pressure_pa=1e7,storage_m3_per_pa=result.storage_m3_per_pa,
                         pressure_unit='Pa',volume_unit='m3',time_unit='s'))
        for row in result.forecast(times):
            self.assertAlmostEqual(row.cumulative_m3,result.storage_m3_per_pa*(2e7-row.average_pressure_pa),delta=1e-11)
        with self.assertRaises(FrozenInstanceError):
            result.storage_m3_per_pa=0

    def test_noisy_fit_against_independent_decimal_stationary_point(self):
        rows=[RateObservation(*r) for r in self.data['noisy_observations']]
        result=self.call(rows)
        with localcontext() as ctx:
            ctx.prec=75
            j=Decimal.from_float(self.geometry.productivity_m3_per_pa_s)
            head=Decimal('1e7')
            def derivative(s):
                total=Decimal(0)
                for row in rows:
                    x=j*Decimal.from_float(row.time_s)/s
                    q=j*head*(-x).exp()
                    total+=(q-Decimal.from_float(row.rate_m3_per_s))*q*x
                return total
            lo,hi=Decimal('0.8e-6'),Decimal('1.2e-6')
            self.assertLess(derivative(lo),0)
            self.assertGreater(derivative(hi),0)
            for _ in range(100):
                middle=(lo+hi)/2
                if derivative(middle)<0:
                    lo=middle
                else:
                    hi=middle
            expected=(lo+hi)/2
        self.assertAlmostEqual(result.storage_m3_per_pa/float(expected),1,delta=2e-8)
        expected_sse=sum(residual**2 for residual in result.residuals_m3_per_s)
        self.assertAlmostEqual(result.sse_m6_per_s2,expected_sse,delta=1e-22)
        self.assertAlmostEqual(result.rmse_m3_per_s,math.sqrt(expected_sse/4),delta=1e-18)
        self.assertGreater(result.sse_m6_per_s2,0)
        self.assertEqual(result.status,'interior')

    def test_active_bounds_and_weak_identification_are_not_hidden(self):
        lower=self.call(bounds_m3_per_pa=(2e-6,4e-6))
        self.assertTrue(lower.at_lower_bound)
        self.assertEqual(lower.status,'lower_bound')
        upper=self.call(bounds_m3_per_pa=(2.5e-7,5e-7))
        self.assertTrue(upper.at_upper_bound)
        self.assertEqual(upper.status,'upper_bound')
        weak=[RateObservation(t,self.geometry.productivity_m3_per_pa_s*1e7) for t in (1e-20,2e-20,3e-20)]
        result=self.call(weak,fit_start_s=0,fit_stop_s=1)
        self.assertFalse(result.informative)
        self.assertEqual(result.status,'weak_identification')
        self.assertLess(result.response_span_relative,1e-6)
        zero=self.call([RateObservation(t,0) for t in (1,2,3)],initial_pressure_pa=1e7,fit_start_s=0,fit_stop_s=4)
        self.assertEqual(zero.sse_m6_per_s2,0)
        self.assertEqual(zero.status,'weak_identification')
        # Zero is selected as a measured rate, never silently discarded.
        rows=[RateObservation(r.time_s,0 if i==0 else r.rate_m3_per_s) for i,r in enumerate(self.rows[:4])]
        result=self.call(rows)
        self.assertEqual(result.observations[0].rate_m3_per_s,0)

    def test_horizontal_public_geometry_remains_explicit_and_fixed(self):
        geometry=CenteredHorizontalPSS(permeability_m2=1e-13,viscosity_pa_s=.001,
                  box_x_m=100,box_y_m=1000,thickness_m=10,well_length_m=1000,well_radius_m=.01,
                  context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
                  permeability_unit='m2',length_unit='m',viscosity_unit='Pa*s')
        true_storage=1e-5
        j=geometry.productivity_m3_per_pa_s
        times=[true_storage/j*v for v in (.5,1,2,3)]
        # Independent scalar analytic rate, not geometry.forecast as data generator.
        rows=[RateObservation(t,j*1e7*math.exp(-j*t/true_storage)) for t in times]
        result=self.call(rows,geometry=geometry,bounds_m3_per_pa=(2.5e-6,4e-5),fit_start_s=0,fit_stop_s=max(times)+1)
        self.assertAlmostEqual(result.storage_m3_per_pa/true_storage,1,delta=1e-10)
        self.assertIs(result.geometry,geometry)
        self.assertEqual(result.geometry.well_length_m,geometry.well_length_m)

    def test_window_flags_null_and_input_validation(self):
        with self.assertRaisesRegex(PhysicalFitError,'unsupported_geometry'):
            self.call(geometry=object())
        for key,value in [('rate_unit','STB/day'),('storage_unit','m3/psi'),('time_unit','day'),('volume_unit','stock-tank-m3')]:
            with self.assertRaisesRegex(PhysicalFitError,'unsupported_units'):
                self.call(**{key:value})
        for bounds in (None,[],[1],(0,1),(-1,2),(2,1),(1,1),(True,2),(1,math.inf),('1',2)):
            with self.assertRaisesRegex(PhysicalFitError,'invalid_bounds'):
                self.call(bounds_m3_per_pa=bounds)
        for kwargs in (dict(fit_start_s=-1),dict(fit_stop_s=400),dict(fit_stop_s=math.nan)):
            with self.assertRaisesRegex(PhysicalFitError,'invalid_window'):
                self.call(**kwargs)
        for time in (0,-1,True,None,'1',math.inf):
            with self.assertRaisesRegex(PhysicalFitError,'invalid_time'):
                self.call([RateObservation(time,1,False)])
        for rate in (-1,True,'1',math.nan,math.inf):
            with self.assertRaisesRegex(PhysicalFitError,'invalid_rate'):
                self.call([RateObservation(1,rate,False)])
        with self.assertRaisesRegex(PhysicalFitError,'invalid_selection'):
            self.call([RateObservation(1,1,1)])
        with self.assertRaisesRegex(PhysicalFitError,'invalid_observation'):
            self.call([None])
        with self.assertRaisesRegex(PhysicalFitError,'duplicate_time'):
            self.call(self.rows+[self.rows[0]])
        for rows in ([],self.rows[:2],[RateObservation(1000,None)]):
            with self.assertRaisesRegex(PhysicalFitError,'insufficient_observations'):
                self.call(rows)
        first,last=self.data['observations'][0][0],self.data['observations'][3][0]
        selected=self.call(fit_start_s=first,fit_stop_s=last)
        self.assertEqual(len(selected.observations),3)
        self.assertEqual(selected.observations[0].time_s,first)
        self.assertTrue(all(r.time_s<last for r in selected.observations))
        with self.assertRaisesRegex(PhysicalFitError,'metric_range'):
            self.call([RateObservation(t,1e308) for t in (1000,2000,3000)])
        with self.assertRaises(MaterialBalanceError):
            self.call(initial_pressure_pa=0)
        with self.assertRaisesRegex(PhysicalFitError,'history_limit'):
            self.call([RateObservation(i,1) for i in range(1,1026)],fit_start_s=0,fit_stop_s=2000)


if __name__=='__main__':
    unittest.main()
