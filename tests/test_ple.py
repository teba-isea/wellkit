import json
import math
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import unittest

from wellkit._kernels.decline.ple import PLE as Model, forecast
from wellkit._kernels.decline.arps_monthly import Model as Exponential, forecast as exp_forecast
from wellkit._kernels.decline.sepd import SEPD, forecast as sepd_forecast
from wellkit.decline import PLE


class PLETests(unittest.TestCase):
    anchor=date(2024,2,1)

    def close(self,actual,expected,rel=2e-10):
        self.assertTrue(math.isclose(actual,expected,rel_tol=rel,abs_tol=1e-10),(actual,expected))

    def test_independent_high_precision_fixture_through_forecast(self):
        case=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/ple.json').read_text())
        model=Model(date.fromisoformat(case['anchor']),case['q0_bbl_day'],case['d_hat_per_day_n'],
                    case['d_infinity_per_day'],case['n'])
        rows=forecast(model,as_of=date.fromisoformat(case['as_of']),months=case['months'])
        for actual,expected in zip(rows,case['rows']):
            self.assertEqual(actual.month_end.isoformat(),expected['month_end'])
            for key in ['volume_bbl','cumulative_bbl','rate_bbl_day']:
                self.close(getattr(actual,key),expected[key])

    def test_n_one_and_zero_coefficient_against_exponential(self):
        for coefficient,terminal,n in [(.02,.003,1),(0,.023,.5),(0,0,.5),(1e-300,0,1)]:
            model=Model(self.anchor,120,coefficient,terminal,n)
            expected=exp_forecast(Exponential(self.anchor,120,coefficient+terminal),
                                  as_of=date(2024,1,31),months=14)
            for row,oracle in zip(forecast(model,as_of=date(2024,1,31),months=14),expected):
                self.close(row.volume_bbl,oracle.volume_bbl)
                self.close(row.rate_bbl_day,oracle.rate_bbl_day)
                self.close(row.cumulative_bbl,oracle.cumulative_bbl)

    def test_zero_terminal_against_sepd(self):
        for n in [.1,.25,.5,.9,1]:
            coefficient=29**(-n)
            ple=Model(self.anchor,100,coefficient,0,n)
            sepd=SEPD(self.anchor,100,29,n)
            for actual,expected in zip(forecast(ple,as_of=date(2024,1,31),months=3),
                                       sepd_forecast(sepd,as_of=date(2024,1,31),months=3)):
                self.close(actual.volume_bbl,expected.volume_bbl)
                self.close(actual.rate_bbl_day,expected.rate_bbl_day)

    def test_initial_singularity_additivity_and_decline_convention(self):
        model=Model(self.anchor,120,.13,.004,.5)
        self.assertEqual(model.rate(self.anchor),120)
        middle,stop=date(2024,3,1),date(2024,4,1)
        self.close(model.volume(self.anchor,stop),model.volume(self.anchor,middle)+model.volume(middle,stop))
        # D(t)=D_inf+n*C*t**(n-1): rate ratios verify the convention
        # independently; C itself is not an initial instantaneous decline.
        self.close(model.rate(date(2024,2,2)),120*math.exp(-.004-.13))
        for n in [.2,.6,.99]:
            near=Model(self.anchor,100,.1,.01,n)
            # Independent integrated power series at t=1, including both terms.
            # exp(-L*t-C*t^n) as a double series, integrated term by term.
            oracle=100*math.fsum((-.01)**j*(-.1)**k/
                                (math.factorial(j)*math.factorial(k)*(j+n*k+1))
                                for j in range(20) for k in range(30))
            self.close(near.volume(self.anchor,date(2024,2,2)),oracle)
        limit=Model(self.anchor,100,.1,.01,1-1e-10)
        self.close(limit.volume(self.anchor,middle),100*(-math.expm1(-.11*29))/.11,2e-9)

    def test_calendar_and_invalid_inputs(self):
        model=Model(self.anchor,100,.1,.01,.5)
        self.assertEqual(len(forecast(model,as_of=date(2024,1,31),months=0)),1)
        self.assertEqual(forecast(model,as_of=date(2024,11,30),months=2)[-1].month_end,date(2025,1,31))
        for changes in [dict(n=0),dict(n=1.1),dict(q0_bbl_day=0),dict(d_hat_per_day_n=-1),
                        dict(d_infinity_per_day=-1),dict(n=True),dict(n='.5'),dict(n=float('nan')),
                        dict(d_hat_per_day_n=float('inf')),dict(anchor=datetime(2024,2,1))]:
            params=dict(anchor=self.anchor,q0_bbl_day=100,d_hat_per_day_n=.1,d_infinity_per_day=.01,n=.5)
            params.update(changes)
            with self.assertRaises(ValueError):Model(**params)
        for at in [date(2024,1,31),datetime(2024,2,1),'2024-02-01']:
            with self.assertRaises(ValueError):model.rate(at)
        for a,z in [(self.anchor,self.anchor),(date(2024,3,1),self.anchor)]:
            with self.assertRaises(ValueError):model.volume(a,z)
        for ref,n in [(date(2024,2,15),1),(date(2024,1,31),True),(date(2024,1,31),-1)]:
            with self.assertRaises(ValueError):forecast(model,as_of=ref,months=n)

    def test_numerical_domain_and_explicit_range_errors(self):
        for coefficient,terminal,n in [(1e308,0,.5),(.1,0,1e-8),(.1,100,.5)]:
            with self.assertRaisesRegex(ValueError,'numeric_range'):
                Model(self.anchor,100,coefficient,terminal,n).volume(self.anchor,date(2024,3,1))
        with self.assertRaisesRegex(ValueError,'numeric_range'):
            Model(self.anchor,1e308,.1,.01,.5).volume(self.anchor,date(2024,3,1))
        self.assertEqual(Model(self.anchor,100,1e308,0,.5).rate(date(2024,3,1)),0)

    def test_wide_fractional_interval_can_survive_rate_underflow(self):
        model = PLE(self.anchor, 1e308, 2100, 0, 1e-20)
        left, right = 1e307, 1.1e308
        volume = model.volume_between_ages(left, right)
        self.assertEqual(model.rate_at_age(left), 0)
        # Endpoint rates bound the mean. Compute the bounds before rounding to float.
        width = Decimal(right) - Decimal(left)
        for edge in (left, right):
            rate = Decimal(model.q0_bbl_day) * (-2100 * Decimal(edge)**Decimal(model.n)).exp()
            self.assertTrue(math.isclose(volume, float(width * rate), rel_tol=3e-12))


if __name__=='__main__':unittest.main()
