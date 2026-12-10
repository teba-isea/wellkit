import json
import math
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.pss_material_balance import MaterialBalanceError, pss_material_balance

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-pss-material-balance.json'


class PSSTests(unittest.TestCase):
    def call(self, times=None, **kwargs):
        options = dict(initial_pressure_pa=300,bottomhole_pressure_pa=100,
                       storage_m3_per_pa=2,productivity_m3_per_pa_s=2,
                       pressure_unit='Pa',volume_unit='m3',time_unit='s')
        return pss_material_balance([0,1,2] if times is None else times,**(options|kwargs))

    def assertCode(self, code, **kwargs):
        with self.assertRaises(MaterialBalanceError) as caught:
            self.call(**kwargs)
        self.assertEqual(caught.exception.code,code)

    def test_synthetic_manual_fixture(self):
        for case in json.loads(FIXTURE.read_text())['cases']:
            options = {key:case[key] for key in ('initial_pressure_pa','bottomhole_pressure_pa',
                                                'storage_m3_per_pa','productivity_m3_per_pa_s')}
            rows = self.call(iter(case['times_s']),**options)
            for row,expected in zip(rows,case['expected']):
                for actual,target in zip((row.average_pressure_pa,row.rate_m3_per_s,row.cumulative_m3),expected):
                    self.assertAlmostEqual(actual,target,delta=1e-12)

    def test_decimal_analytic_conservation_and_integral(self):
        times = [.01,.2,1,5,20]
        rows = self.call(times)
        with localcontext() as ctx:
            ctx.prec = 70
            for row,time in zip(rows,times):
                e = (-Decimal.from_float(time)).exp()
                expected = [Decimal(100)+200*e,400*e,400*(1-e)]
                for actual,target in zip((row.average_pressure_pa,row.rate_m3_per_s,row.cumulative_m3),expected):
                    self.assertAlmostEqual(actual,float(target),delta=1e-12)
                self.assertAlmostEqual(row.cumulative_m3,2*(300-row.average_pressure_pa),delta=1e-12)
                self.assertAlmostEqual(row.rate_m3_per_s,2*(row.average_pressure_pa-100),delta=1e-12)
        self.assertTrue(all(a.average_pressure_pa >= b.average_pressure_pa and
                            a.rate_m3_per_s >= b.rate_m3_per_s and a.cumulative_m3 <= b.cumulative_m3
                            for a,b in zip(rows,rows[1:])))
        # Independent composite midpoint integration of rate over [0,2].
        n=2000
        integrated=sum(self.call([(i+.5)*2/n])[0].rate_m3_per_s*2/n for i in range(n))
        self.assertAlmostEqual(integrated,self.call([2])[0].cumulative_m3,delta=2e-5)

    def test_scaling_time_origin_order_no_mutation(self):
        times=[2,0,1,1]
        original=times[:]
        rows=self.call(times)
        slower=self.call([2*t for t in times],storage_m3_per_pa=4)
        for a,b in zip(rows,slower):
            self.assertEqual(a.average_pressure_pa,b.average_pressure_pa)
            self.assertEqual(a.rate_m3_per_s,b.rate_m3_per_s)
            self.assertEqual(2*a.cumulative_m3,b.cumulative_m3)
        self.assertEqual(rows,tuple(reversed(self.call(reversed(times)))))
        self.assertEqual(times,original)
        self.assertEqual(self.call([]),())
        with self.assertRaises(FrozenInstanceError):
            rows[0].time_s=9

    def test_units_and_invalid_models(self):
        for key,value in (('pressure_unit','psi'),('volume_unit','STB'),('volume_unit','m3_stock_tank'),
                          ('time_unit','day'),('pressure_unit',None),('time_unit','S')):
            self.assertCode('unsupported_units',**{key:value})
        for kwargs in (dict(initial_pressure_pa=-1),dict(bottomhole_pressure_pa=-1),dict(bottomhole_pressure_pa=301)):
            self.assertCode('invalid_pressure',**kwargs)
        for value in (0,-1,None,True,math.inf,math.nan,'2',10**1000):
            self.assertCode('invalid_storage',storage_m3_per_pa=value)
        for value in (-1,None,True,math.inf,math.nan,'2',10**1000):
            self.assertCode('invalid_productivity',productivity_m3_per_pa_s=value)
        for key in ('initial_pressure_pa','bottomhole_pressure_pa'):
            for value in (None,True,math.inf,math.nan,'2',10**1000):
                self.assertCode('invalid_pressure',**{key:value})
        for value in (-1,None,True,math.inf,math.nan,'2',date(2024,1,1),10**1000):
            self.assertCode('invalid_time',times=[value])
        self.assertCode('model_range',initial_pressure_pa=1e308,storage_m3_per_pa=1e308)
        self.assertCode('model_range',initial_pressure_pa=1e308,productivity_m3_per_pa_s=1e308)
        self.assertCode('model_range',initial_pressure_pa=1e-300,bottomhole_pressure_pa=0,storage_m3_per_pa=1e-300)

    def test_limits_zero_small_time_and_rescued_decay(self):
        row=self.call([1e-20])[0]
        self.assertAlmostEqual(row.cumulative_m3/4e-18,1,delta=1e-15)
        tiny=self.call([1],initial_pressure_pa=1,bottomhole_pressure_pa=0,
                       storage_m3_per_pa=1e308,productivity_m3_per_pa_s=1e-308)[0]
        self.assertEqual(tiny.cumulative_m3,1e-308)
        row=self.call([1e308])[0]
        self.assertEqual((row.average_pressure_pa,row.rate_m3_per_s,row.cumulative_m3),(100,0,400))
        row=self.call([1],initial_pressure_pa=1,bottomhole_pressure_pa=0,
                      productivity_m3_per_pa_s=1e300,storage_m3_per_pa=1.25e297)[0]
        self.assertGreater(row.rate_m3_per_s,0)
        self.assertAlmostEqual(row.rate_m3_per_s/(math.exp(math.log(1e300)-800)),1,delta=1e-11)
        row=self.call([1e-308],initial_pressure_pa=1,bottomhole_pressure_pa=0,
                      productivity_m3_per_pa_s=1e308,storage_m3_per_pa=1e-308)[0]
        self.assertEqual((row.average_pressure_pa,row.rate_m3_per_s,row.cumulative_m3),(0,0,1e-308))
        self.assertEqual(self.call([0],initial_pressure_pa=0,bottomhole_pressure_pa=0)[0].rate_m3_per_s,0)


if __name__ == '__main__':
    unittest.main()
