import json
import math
from dataclasses import FrozenInstanceError
from datetime import date
from pathlib import Path
import unittest

from petro_methods._kernels.series.discount import CashFlow, discount_flows

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/series-discount.json'


class DiscountTests(unittest.TestCase):
    def call(self, flows, **kwargs):
        return discount_flows(flows, **({'effective_rate': .1, 'period_unit': 'month',
                                        'value_unit': 'synthetic-currency'} | kwargs))

    def test_portable_manual_fixture(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                result = discount_flows((CashFlow(*row) for row in case['flows']),
                                        effective_rate=case['effective_rate'], period_unit=case['period'],
                                        value_unit=data['value_unit'])
                self.assertEqual(result.period_unit, case['period'])
                self.assertEqual(result.effective_rate, case['effective_rate'])
                self.assertEqual(result.value_unit, data['value_unit'])
                self.assertEqual([r.time for r in result.flows], [r[0] for r in case['flows']])
                self.assertEqual([r.amount for r in result.flows], [r[1] for r in case['flows']])
                for row, expected in zip(result.flows, case['expected']):
                    if expected is None:
                        self.assertIsNone(row.present_value)
                    else:
                        self.assertAlmostEqual(row.present_value, expected, delta=1e-12)

    def test_invariance_order_repeated_times_and_no_mutation(self):
        flows = [CashFlow(2, 121), CashFlow(0, -20), CashFlow(2, -121), CashFlow(1, None)]
        original = flows[:]
        rows = self.call(flows).flows
        self.assertEqual(tuple(reversed(rows)), self.call(reversed(flows)).flows)
        self.assertEqual(flows, original)
        self.assertEqual(self.call([]).flows, ())
        self.assertEqual(rows[0].present_value, -rows[2].present_value)
        doubled = self.call([CashFlow(2, 242)]).flows[0].present_value
        self.assertAlmostEqual(doubled, 2*rows[0].present_value, delta=1e-12)
        # Equivalent effective rates and period counts, explicitly supplied.
        annual = self.call([CashFlow(1, 100)], effective_rate=.21, period_unit='year').flows[0]
        halfyear = self.call([CashFlow(2, 100)], effective_rate=.1, period_unit='half-year').flows[0]
        self.assertAlmostEqual(annual.present_value, halfyear.present_value, delta=1e-12)
        with self.assertRaises(FrozenInstanceError):
            rows[0].present_value = 0

    def test_rate_is_fraction_and_period_is_not_inferred(self):
        row = self.call([CashFlow(1, 110)], effective_rate=10).flows[0]
        self.assertAlmostEqual(row.present_value, 10, delta=1e-12)
        self.assertEqual(self.call([CashFlow(1, 110)], period_unit='month').flows,
                         self.call([CashFlow(1, 110)], period_unit='year').flows)
        with self.assertRaises(TypeError):
            discount_flows([CashFlow(1, 1)], effective_rate=.1, value_unit='A')

    def test_validation_domains(self):
        for invalid in (True, '1', math.nan, math.inf, -math.inf, 10**1000, -1, -2):
            with self.assertRaisesRegex(ValueError, 'invalid_rate'):
                self.call([], effective_rate=invalid)
        for invalid in (True, '1', date(2024, 1, 1), None, math.nan, math.inf, -1, 10**1000):
            with self.assertRaisesRegex(ValueError, 'invalid_time'):
                self.call([CashFlow(invalid, None)])
        for invalid in (True, '1', math.nan, math.inf, -math.inf, 10**1000):
            with self.assertRaisesRegex(ValueError, 'invalid_amount'):
                self.call([CashFlow(0, invalid)])
        for invalid in ('', ' ', None, 1):
            with self.assertRaisesRegex(ValueError, 'invalid_period_unit'):
                self.call([], period_unit=invalid)
            with self.assertRaisesRegex(ValueError, 'invalid_unit'):
                self.call([], value_unit=invalid)
        with self.assertRaisesRegex(ValueError, 'invalid_flow'):
            self.call([(1, 110)])

    def test_extremes_zero_missing_and_representable_final_product(self):
        # Factor 1e-400 underflows alone, but final product is about 1e-100.
        row = self.call([CashFlow(2, 1e300)], effective_rate=1e200).flows[0]
        self.assertAlmostEqual(row.present_value / 1e-100, 1, delta=2e-12)
        # Factor 2**1100 overflows alone, but multiplying 1e-300 remains finite.
        row = self.call([CashFlow(1100, 1e-300)], effective_rate=-.5).flows[0]
        self.assertAlmostEqual(row.present_value / math.ldexp(1e-300, 1100), 1, delta=2e-12)
        for rate in (1e308, -.5):
            rows = self.call([CashFlow(1e308, -0.0), CashFlow(1e308, None)], effective_rate=rate).flows
            self.assertEqual(rows[0].present_value, 0)
            self.assertEqual(math.copysign(1, rows[0].present_value), -1)
            self.assertIsNone(rows[1].present_value)
        tiny = math.ulp(0.0)
        self.assertEqual(self.call([CashFlow(0, tiny)]).flows[0].present_value, tiny)
        for amount, time, rate in ((1, 1e308, 1), (1, 1e308, -.5), (1e308, 10, -.5)):
            with self.assertRaisesRegex(ValueError, 'result_out_of_range'):
                self.call([CashFlow(time, amount)], effective_rate=rate)
        row = self.call([CashFlow(1e16, 1)], effective_rate=1e-16).flows[0]
        self.assertAlmostEqual(row.present_value, math.exp(-1), delta=1e-15)


if __name__ == '__main__':
    unittest.main()
