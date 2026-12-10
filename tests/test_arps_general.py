"""Projection API tests; run unchanged against an installed wheel as well."""
import json
import math
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_monthly import Model as ExponentialModel, forecast as exponential_forecast
from petro_methods._kernels.decline.arps_general import Arps as Model, ForecastRow, forecast
from petro_methods._kernels.decline.conventions import nominal_to_effective


class GeneralArpsTests(unittest.TestCase):
    anchor = date(2024, 2, 1)

    def close(self, actual, expected, tolerance=3e-13):
        self.assertTrue(math.isclose(actual, expected, rel_tol=tolerance, abs_tol=1e-12),
                        (actual, expected))

    def test_fixture_through_public_forecast(self):
        data = json.loads((Path(__file__).resolve().parents[1] /
                           'specs/cases/arps-general.json').read_text())
        for family in ['hyperbolic', 'harmonic']:
            expected = data[family]
            model = Model(date.fromisoformat(data['anchor']), data['q0_bbl_day'],
                          data['decline_per_day'], expected['b'])
            rows = forecast(model, as_of=date.fromisoformat(data['as_of']), months=data['months'])
            for i, row in enumerate(rows):
                self.assertIsInstance(row, ForecastRow)
                self.assertEqual(row.month_end.isoformat(), expected['month_ends'][i])
                for column in ['volume_bbl', 'cumulative_bbl', 'rate_bbl_day']:
                    self.close(getattr(row, column), expected[column][i])

    def test_analytic_decimal_oracle_and_additivity(self):
        # Independent 60-digit antiderivative, not the implementation's local integral.
        with localcontext() as context:
            context.prec = 60
            for b in [0.000001, 0.2, 0.5, 0.999999, 1.0]:
                for d in [1e-12, 0.02, 0.5]:
                    model = Model(self.anchor, 123.0, d, b)
                    dd, bb, q = Decimal(str(d)), Decimal(str(b)), Decimal(123)
                    def cumulative(t):
                        base = 1 + bb * dd * t
                        return (q/dd*base.ln() if bb == 1 else
                                q/(dd*(1-bb))*(1-base**((bb-1)/bb)))
                    a, mid, z = [self.anchor + timedelta(days=t) for t in [7, 29, 150]]
                    self.close(model.volume(a, z), float(cumulative(150)-cumulative(7)))
                    self.close(model.rate(z), float(q/(1+bb*dd*150)**(1/bb)))
                    self.close(model.volume(a, z), model.volume(a, mid)+model.volume(mid, z))
                    self.assertLessEqual(model.rate(z), model.rate(a))

    def test_zero_b_matches_existing_exponential_exactly(self):
        for d in [0, 1e-20, 0.03, 1]:
            old = ExponentialModel(self.anchor, 80, d)
            new = Model(self.anchor, 80, d, 0)
            self.assertEqual(forecast(new, as_of=date(2024, 1, 31), months=15),
                             exponential_forecast(old, as_of=date(2024, 1, 31), months=15))

    def test_continuous_limits(self):
        for boundary, near in [(0, [1e-8, 1e-12, 1e-100, 5e-324]),
                               (1, [1-1e-8, 1-1e-12, math.nextafter(1, 0)])]:
            exact = Model(self.anchor, 100, 0.03, boundary)
            stop = self.anchor + timedelta(days=60)
            for b in near:
                model = Model(self.anchor, 100, 0.03, b)
                self.close(model.rate(stop), exact.rate(stop), 3e-8)
                self.close(model.volume(self.anchor, stop), exact.volume(self.anchor, stop), 3e-8)

    def test_constant_and_tiny_decline(self):
        for b in [0, 0.2, 0.5, 1]:
            rows = forecast(Model(self.anchor, 10, 0, b), as_of=date(2024, 1, 31), months=3)
            self.assertEqual([r.volume_bbl for r in rows], [0, 290, 310, 300])
            self.assertEqual(rows[-1].cumulative_bbl, 900)
            self.assertEqual([r.rate_bbl_day for r in rows], [10]*4)
            tiny = Model(self.anchor, 10, 1e-300, b)
            self.close(tiny.volume(self.anchor, date(2024, 3, 1)), 290)
        rows = forecast(Model(self.anchor, 10, 0.02, 1), as_of=date(2024, 11, 30), months=2)
        self.assertEqual([r.month_end for r in rows],
                         [date(2024, 11, 30), date(2024, 12, 31), date(2025, 1, 31)])
        self.assertEqual(len(forecast(Model(self.anchor, 10, 0, 1),
                                     as_of=date(2024, 1, 31), months=0)), 1)

    def test_distant_short_interval_does_not_subtract_cumulatives(self):
        model = Model(date(1, 1, 1), 100, 0.1, 1)
        start, stop = date(9998, 12, 30), date(9998, 12, 31)
        t = (start-model.anchor).days
        expected = 100/0.1*math.log1p(0.1/(1+0.1*t))
        self.close(model.volume(start, stop), expected)

    def test_validation(self):
        for b in [-0.01, 1.01, float('nan'), float('inf')]:
            with self.assertRaises(ValueError):
                Model(self.anchor, 10, 0.01, b)
        for q, d in [(0, 0.1), (-1, 0), (float('inf'), 0),
                     (float('nan'), 0), (1, -0.1), (1, float('inf')),
                     (1, float('nan'))]:
            with self.assertRaises(ValueError):
                Model(self.anchor, q, d, 0.5)
        with self.assertRaises(ValueError):
            Model(datetime(2024, 2, 1), 10, 0.01, 0.5)
        model = Model(self.anchor, 10, 0.01, 0.5)
        for at in [date(2024, 1, 31), '2024-02-01', datetime(2024, 2, 1)]:
            with self.assertRaises(ValueError):
                model.rate(at)
        for start, stop in [(self.anchor, self.anchor), (date(2024, 3, 1), self.anchor),
                            (date(2024, 1, 31), self.anchor)]:
            with self.assertRaises(ValueError):
                model.volume(start, stop)
        for as_of, months in [(date(2024, 2, 15), 1), (date(2024, 1, 31), -1),
                              (date(2024, 1, 31), True), (date(2024, 1, 31), 1.5),
                              (date(2023, 12, 31), 1)]:
            with self.assertRaises(ValueError):
                forecast(model, as_of=as_of, months=months)

    def test_nominal_secant_convention_from_number_9(self):
        stop = self.anchor + timedelta(days=29)
        for b in [0, 1e-12, 0.5, 1-1e-12, 1]:
            model = Model(self.anchor, 100, 0.02, b)
            self.close(1-model.rate(stop)/100,
                       nominal_to_effective(0.02, interval=29, b=b, convention='secant'))

    def test_numerical_range(self):
        with self.assertRaisesRegex(ValueError, 'floating-point range'):
            Model(self.anchor, 10, 1e308, 1).rate(date(2024, 3, 1))
        with self.assertRaisesRegex(ValueError, 'floating-point range'):
            Model(self.anchor, 1e308, 0, 1).volume(self.anchor, date(2024, 3, 1))
        # IEEE underflow is an accepted zero rate in the exponential limit.
        self.assertEqual(Model(self.anchor, 10, 1000, 1e-10).rate(date(2024, 2, 2)), 0)


if __name__ == '__main__':
    unittest.main()
