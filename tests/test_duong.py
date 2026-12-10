import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.duong import Duong as Model, forecast


class DuongTests(unittest.TestCase):
    def close(self, a, b, rel=2e-12):
        self.assertTrue(math.isclose(a, b, rel_tol=rel, abs_tol=1e-10), (a, b))

    def test_independent_analytic_fixture_through_forecast(self):
        data = json.loads((Path(__file__).resolve().parents[1]/'specs/cases/duong.json').read_text())
        model = Model(date.fromisoformat(data['origin']), date.fromisoformat(data['anchor']),
                      data['q_anchor_bbl_day'], data['a'], data['m'])
        actual = forecast(model, as_of=date.fromisoformat(data['as_of']), months=data['months'])
        for row, expected in zip(actual, data['rows']):
            self.assertEqual(row.month_end.isoformat(), expected['month_end'])
            for key in ['volume_bbl', 'cumulative_bbl', 'rate_bbl_day']:
                self.close(getattr(row, key), expected[key])

    def test_anchor_and_additivity(self):
        model = Model(date(2023,12,1), date(2024,2,1), 100, 2, 1.4)
        self.assertEqual(model.rate(model.anchor), 100)
        middle, stop = date(2024,3,1), date(2024,4,1)
        reanchored = Model(model.origin, middle, model.rate(middle), model.a, model.m)
        self.close(model.rate(stop), reanchored.rate(stop))
        self.close(model.volume(middle, stop), reanchored.volume(middle, stop))
        self.close(model.volume(model.anchor, stop),
                   model.volume(model.anchor, middle)+model.volume(middle, stop))
        # Midpoint quadrature independent of the analytical integral.
        a,b = 62.0,122.0
        steps=10000
        def rate(t):
            return 100*(t/a)**(-1.4)*math.exp(2/(-.4)*(t**(-.4)-a**(-.4)))
        oracle=sum(rate(a+(i+.5)*(b-a)/steps) for i in range(steps))*(b-a)/steps
        self.close(model.volume(model.anchor,stop),oracle,1e-8)

    def test_near_singular_m_and_small_a_limits(self):
        origin, anchor, stop = date(2024,1,1),date(2024,2,1),date(2024,3,1)
        near=Model(origin,anchor,100,.4,1+1e-10)
        self.close(near.rate(stop),100*(60/31)**(-.6),1e-9)
        small=Model(origin,anchor,100,1e-300,2)
        self.close(small.volume(anchor,stop),100*31*31*(1/31-1/60))

    def test_calendar_domain_and_validation(self):
        origin, anchor = date(2024,1,1), date(2024,2,1)
        model=Model(origin,anchor,100,2,1.4)
        self.assertEqual(len(forecast(model,as_of=date(2024,1,31),months=0)),1)
        rows=forecast(model,as_of=date(2024,11,30),months=2)
        self.assertEqual(rows[-1].month_end,date(2025,1,31))
        for kwargs in [dict(q_anchor_bbl_day=0),dict(a=0),dict(m=1),dict(m=.5),
                       dict(a=float('inf')),dict(m=float('nan')),dict(a=True),dict(a='2'),
                       dict(anchor=origin),dict(origin=anchor),dict(anchor=datetime(2024,2,1))]:
            params=dict(origin=origin,anchor=anchor,q_anchor_bbl_day=100,a=2,m=1.4);params.update(kwargs)
            with self.assertRaises(ValueError):Model(**params)
        for at in [origin, date(2024,1,31),datetime(2024,2,1),'2024-02-01']:
            with self.assertRaises(ValueError):model.rate(at)
        for first,last in [(anchor,anchor),(date(2024,3,1),anchor),(origin,anchor)]:
            with self.assertRaises(ValueError):model.volume(first,last)
        for reference,months in [(date(2024,2,15),1),(date(2024,1,31),-1),(date(2024,1,31),True)]:
            with self.assertRaises(ValueError):forecast(model,as_of=reference,months=months)
        with self.assertRaisesRegex(ValueError,'numeric_range'):
            Model(origin,date(2024,1,2),100,1e308,2).rate(date(2024,1,3))


if __name__=='__main__':unittest.main()
