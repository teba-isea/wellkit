import json
import math
from dataclasses import FrozenInstanceError
from datetime import date
from pathlib import Path
import unittest

from petro_methods._kernels.typewell.alignment import MonthlyValue, align
from petro_methods._kernels.typewell.statistics import (
    OffsetValue, StatisticsError, empirical_cdf, fit_normal_cdf,
    monthly_percentiles,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/typewell-statistics.json'


class StatisticsTests(unittest.TestCase):
    def assertCode(self, code, function, *args, **kwargs):
        with self.assertRaises(StatisticsError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_synthetic_fixture(self):
        fixture = json.loads(FIXTURE.read_text())
        case = fixture['monthly']
        rows = [OffsetValue(*r) for r in case['rows']]
        result = monthly_percentiles(rows, min_count=case['min_count'])
        self.assertEqual([[r.offset_months, r.count, r.p10, r.p50, r.p90] for r in result], case['expected'])
        self.assertEqual(result, monthly_percentiles(reversed(rows), min_count=3))
        self.assertEqual(rows, [OffsetValue(*r) for r in case['rows']])
        case = fixture['empirical']
        model = empirical_cdf(iter(case['sample']))
        self.assertEqual([model.cdf(x) for x in case['queries']], case['expected'])
        case = fixture['normal']
        model = fit_normal_cdf(iter(case['sample']))
        self.assertEqual((model.count, model.mean, model.sigma), (2, case['mean'], case['sigma']))
        for x, expected in zip(case['queries'], case['expected']):
            self.assertAlmostEqual(model.cdf(x), expected, delta=2e-15)

    def test_public_alignment_integration(self):
        aligned = align([MonthlyValue('A', date(2024, 1, 1), 20),
                         MonthlyValue('B', date(2024, 3, 1), 40),
                         MonthlyValue('C', date(2024, 2, 1), 60)],
                        factors={'A': 2, 'B': 2, 'C': 2})
        rows = [OffsetValue(r.completion_id, r.offset_months, r.normalized_value)
                for r in aligned]
        result, = monthly_percentiles(rows, min_count=3)
        self.assertEqual((result.offset_months, result.count, result.p10, result.p50, result.p90),
                         (0, 3, 28, 20, 12))

    def test_coverage_excludes_nonfinite_and_includes_zero(self):
        rows = [OffsetValue(str(i), -1, value) for i, value in
                enumerate([0, 10, None, math.nan, math.inf, -math.inf])]
        result, = monthly_percentiles(rows, min_count=2)
        self.assertEqual((result.count, result.p10, result.p50, result.p90), (2, 9, 5, 1))
        result, = monthly_percentiles(rows, min_count=3)
        self.assertEqual((result.count, result.p10, result.p50, result.p90), (2, None, None, None))
        for value in (0, 12):
            row, = monthly_percentiles([OffsetValue('A', 0, value)], min_count=1)
            self.assertEqual((row.p10, row.p50, row.p90), (value,) * 3)

    def test_monthly_errors(self):
        row = OffsetValue('A', 0, None)
        for minimum in (0, -1, True, 1.5, None):
            self.assertCode('invalid_min_count', monthly_percentiles, [row], min_count=minimum)
        self.assertCode('empty_input', monthly_percentiles, [], min_count=1)
        self.assertCode('invalid_observation', monthly_percentiles, [None], min_count=1)
        for identity in ('', ' ', None, 1):
            self.assertCode('invalid_completion', monthly_percentiles, [OffsetValue(identity, 0, 1)], min_count=1)
        for month in (True, None, '0', 1.0, date(2024, 1, 1)):
            self.assertCode('invalid_month', monthly_percentiles, [OffsetValue('A', month, 1)], min_count=1)
        self.assertCode('duplicate_month', monthly_percentiles, [row, row], min_count=1)
        self.assertCode('duplicate_month', monthly_percentiles, [row, OffsetValue('A', 0, 2)], min_count=1)
        self.assertCode('invalid_value', monthly_percentiles, [OffsetValue('A', 0, -1)], min_count=1)

    def test_sample_and_type_domains(self):
        for function in (empirical_cdf, fit_normal_cdf):
            for values in ([], [None, math.nan, math.inf, -math.inf]):
                self.assertCode('empty_sample', function, values)
            for value in (True, '2', object(), 10**1000):
                self.assertCode('invalid_value', function, [value])
            model = function([-1, 1, None, math.nan, math.inf])
            self.assertEqual(model.cdf(-math.inf), 0)
            self.assertEqual(model.cdf(math.inf), 1)
            for query in (True, None, '0', math.nan, 10**1000):
                self.assertCode('invalid_query', model.cdf, query)
        for value in (True, '2', 10**1000):
            self.assertCode('invalid_value', monthly_percentiles, [OffsetValue('A', 0, value)], min_count=1)

    def test_empirical_ties_right_continuity(self):
        model = empirical_cdf([2, 2, 2])
        self.assertEqual(model.sample, (2, 2, 2))
        self.assertEqual(model.cdf(math.nextafter(2, -math.inf)), 0)
        self.assertEqual(model.cdf(2), 1)
        self.assertEqual(model.cdf(math.nextafter(2, math.inf)), 1)
        self.assertEqual(empirical_cdf([0]).cdf(0), 1)

    def test_normal_mle_and_zero_variance(self):
        model = fit_normal_cdf([10, 14])
        self.assertEqual((model.mean, model.sigma, model.cdf(12)), (12, 2, 0.5))
        for values in ([2], [2, 2], [0, None, 0]):
            self.assertCode('zero_variance', fit_normal_cdf, values)
        self.assertNotEqual(model.cdf(10), empirical_cdf([10, 14]).cdf(10))

    def test_float_extremes_and_immutability(self):
        # Same standardized normal at extreme scale, no intermediate overflow.
        for scale in (1e308, 1e-300):
            model = fit_normal_cdf([-scale, scale])
            self.assertAlmostEqual(model.cdf(scale), 0.8413447460685429, delta=2e-15)
        model = fit_normal_cdf([-1e308, 0])
        self.assertAlmostEqual(model.cdf(1e308), 0.9986501019683699, delta=2e-15)
        result, = monthly_percentiles([OffsetValue('A', 0, 1e308), OffsetValue('B', 0, 1e308)], min_count=1)
        self.assertTrue(math.isfinite(result.p10))
        with self.assertRaises(FrozenInstanceError):
            result.count = 99
        with self.assertRaises(FrozenInstanceError):
            empirical_cdf([1]).sample = ()


if __name__ == '__main__':
    unittest.main()
