import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.sepd import SEPD as Model, forecast
from petro_methods._kernels.decline.arps_monthly import Model as Exponential, forecast as exponential_forecast


class SEPDTests(unittest.TestCase):
    def close(self,a,b,rel=2e-10):
        self.assertTrue(math.isclose(a,b,rel_tol=rel,abs_tol=1e-10),(a,b))

    def test_analytic_nonexponential_and_exponential_fixtures(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/sepd.json').read_text())
        for case in data['cases']:
            model=Model(date.fromisoformat(case['anchor']),case['q0_bbl_day'],case['tau_days'],case['n'])
            rows=forecast(model,as_of=date.fromisoformat(case['as_of']),months=case['months'])
            for actual,expected in zip(rows,case['rows']):
                self.assertEqual(actual.month_end.isoformat(),expected['month_end'])
                for key in ['volume_bbl','cumulative_bbl','rate_bbl_day']:
                    self.close(getattr(actual,key),expected[key])

    def test_n_one_against_existing_exponential(self):
        anchor=date(2024,2,1)
        for tau in [1,29,10000,1e300]:
            rows=forecast(Model(anchor,80,tau,1),as_of=date(2024,1,31),months=14)
            expected=exponential_forecast(Exponential(anchor,80,1/tau),as_of=date(2024,1,31),months=14)
            for actual,oracle in zip(rows,expected):
                self.close(actual.volume_bbl,oracle.volume_bbl)
                self.close(actual.rate_bbl_day,oracle.rate_bbl_day)
                self.close(actual.cumulative_bbl,oracle.cumulative_bbl)

    def test_other_n_against_independent_series_and_additivity(self):
        # Integral at t=tau: sum (-1)^k / [k! (n*k+1)].
        anchor, middle, stop=date(2024,2,1),date(2024,2,10),date(2024,3,1)
        for n in [.1,.25,.6,.9,.99]:
            model=Model(anchor,100,29,n)
            expected=2900*math.fsum((-1)**k/(math.factorial(k)*(n*k+1)) for k in range(40))
            self.close(model.volume(anchor,stop),expected)
            self.close(model.volume(anchor,stop),model.volume(anchor,middle)+model.volume(middle,stop))
            self.assertEqual(model.rate(anchor),100)
            self.close(model.rate(stop),100/math.e)
        almost=Model(anchor,100,29,1-1e-10)
        self.close(almost.volume(anchor,stop),2900*(1-1/math.e),1e-9)

    def test_validation_and_numeric_limits(self):
        anchor=date(2024,2,1)
        for kwargs in [dict(q0_bbl_day=0),dict(tau_days=0),dict(n=0),dict(n=1.1),dict(n=True),
                       dict(n='0.5'),dict(tau_days=float('inf')),dict(n=float('nan')),
                       dict(anchor=datetime(2024,2,1))]:
            params=dict(anchor=anchor,q0_bbl_day=100,tau_days=29,n=.5);params.update(kwargs)
            with self.assertRaises(ValueError):Model(**params)
        model=Model(anchor,100,29,.5)
        for at in [date(2024,1,31),datetime(2024,2,1),'2024-02-01']:
            with self.assertRaises(ValueError):model.rate(at)
        for start,stop in [(anchor,anchor),(date(2024,3,1),anchor)]:
            with self.assertRaises(ValueError):model.volume(start,stop)
        for reference,months in [(date(2024,2,15),1),(date(2024,1,31),True),(date(2024,1,31),-1)]:
            with self.assertRaises(ValueError):forecast(model,as_of=reference,months=months)
        self.assertEqual(len(forecast(model,as_of=date(2024,1,31),months=0)),1)
        for n,tau in [(1e-8,29),(.5,1e-10)]:
            with self.assertRaisesRegex(ValueError,'numeric_range'):
                Model(anchor,100,tau,n).volume(anchor,date(2024,3,1))
        with self.assertRaisesRegex(ValueError,'numeric_range'):
            Model(anchor,1e308,29,.5).volume(anchor,date(2024,3,1))


if __name__=='__main__':unittest.main()
