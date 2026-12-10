import json
import math
from dataclasses import FrozenInstanceError
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_monthly import FitError
from petro_methods._kernels.typewell.forecast import ForecastError, forecast_p50
from petro_methods._kernels.typewell.statistics import MonthlyObservation, StatisticsError

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/typewell-forecast.json'


class P50ForecastTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads(FIXTURE.read_text())
        self.rows = [MonthlyObservation(*row) for row in self.case['observations']]
        self.options = {k: self.case[k] for k in ('value_unit', 'min_count', 'months')}
        self.options.update({k: date.fromisoformat(self.case[k]) for k in
                            ('base_month', 'fit_start', 'fit_stop', 'as_of')})

    def runForecast(self, rows=None, **options):
        return forecast_p50(self.rows if rows is None else rows, **(self.options | options))

    def assertCode(self, code, **options):
        with self.assertRaises(ForecastError) as caught:
            self.runForecast(**options)
        self.assertEqual(caught.exception.code, code)

    def test_fixture_end_to_end_analytic_constant(self):
        result = self.runForecast(iter(self.rows))
        self.assertEqual([[r.month.isoformat(), r.offset_months, r.count, r.volume_bbl]
                          for r in result.history], self.case['expected_history'])
        self.assertEqual([r.month.isoformat() for r in result.fit_data.observations],
                         self.case['expected_fit_months'])
        model = result.fit_result.model
        expected = self.case['expected_model']
        self.assertEqual(model.anchor.isoformat(), expected['anchor'])
        self.assertAlmostEqual(model.q0_bbl_day, expected['q0_bbl_day'], delta=1e-12)
        self.assertEqual(model.decline_per_day, expected['decline_per_day'])
        self.assertTrue(result.fit_result.at_zero_boundary)
        self.assertLess(result.fit_result.sse_bbl2, 1e-20)
        for row, expected in zip(result.projection, self.case['expected_projection']):
            self.assertEqual(row.month_end.isoformat(), expected[0])
            for value, target in zip((row.volume_bbl, row.cumulative_bbl, row.rate_bbl_day), expected[1:]):
                self.assertAlmostEqual(value, target, delta=1e-10)
        self.assertEqual(len(result.projection), 2)
        self.assertEqual(result, self.runForecast(reversed(self.rows)))
        self.assertEqual(self.rows, [MonthlyObservation(*row) for row in self.case['observations']])
        with self.assertRaises(FrozenInstanceError):
            result.history = ()

    def test_positive_decline_analytic_integrals(self):
        # Independent closed form: q0=128, half-life=29 days; no engine used as oracle.
        d = math.log(2) / 29
        anchor = date(2024, 2, 1)
        rows = []
        for offset, start, stop in [(1, date(2024, 2, 1), date(2024, 3, 1)),
                                    (3, date(2024, 4, 1), date(2024, 5, 1)),
                                    (4, date(2024, 5, 1), date(2024, 6, 1))]:
            volume = 128 / d * (2 ** (-(start-anchor).days / 29) -
                               2 ** (-(stop-anchor).days / 29))
            rows.extend(MonthlyObservation(c, offset, factor * volume)
                        for c, factor in [('A', .75), ('B', 1), ('C', 1.25)])
        result = self.runForecast(rows)
        self.assertAlmostEqual(result.fit_result.model.q0_bbl_day, 128, delta=1e-6)
        self.assertAlmostEqual(result.fit_result.model.decline_per_day, d, delta=1e-9)
        self.assertAlmostEqual(result.projection[-1].volume_bbl, 152.00883237283335, delta=1e-6)
        self.assertAlmostEqual(result.projection[-1].rate_bbl_day, 3.4655959168331627, delta=1e-7)

    def test_undercoverage_is_a_gap_and_zero_is_preserved(self):
        # Within the fit window: one finite value, null and nonfinite do not count.
        extra = [MonthlyObservation('A', 2, 999), MonthlyObservation('B', 2, None),
                 MonthlyObservation('C', 2, math.inf), MonthlyObservation('D', 2, math.nan)]
        result = self.runForecast(self.rows + extra)
        gap = next(r for r in result.history if r.offset_months == 2)
        self.assertEqual((gap.count, gap.volume_bbl), (1, None))
        self.assertEqual(len(result.fit_data.observations), 3)
        self.assertEqual(result.history[0].volume_bbl, 0)
        self.assertAlmostEqual(result.projection[-1].volume_bbl, 300, delta=1e-10)
        # Zero in selected window must reach the engine; it cannot be dropped.
        with self.assertRaisesRegex(FitError, 'measured zero'):
            self.runForecast(fit_start=date(2023, 12, 1))
        zeros = [MonthlyObservation(c, 2, 0) for c in 'ABC']
        with self.assertRaisesRegex(FitError, 'measured zero'):
            self.runForecast(self.rows + zeros)

    def test_coverage_threshold_and_window_are_not_relaxed(self):
        with self.assertRaisesRegex(ValueError, 'no monthly observations'):
            self.runForecast(min_count=4)
        with self.assertRaisesRegex(FitError, 'at least three'):
            self.runForecast(fit_start=date(2024, 4, 1))
        # Stop is exclusive: a zero at June is retained but not selected.
        rows = self.rows + [MonthlyObservation(c, 5, 0) for c in 'ABC']
        result = self.runForecast(rows, as_of=date(2024, 6, 30))
        self.assertEqual(result.history[-1].volume_bbl, 0)
        self.assertEqual(len(result.fit_data.observations), 3)
        self.assertEqual(result.projection[-1].month_end, date(2024, 7, 31))
        self.assertAlmostEqual(result.projection[-1].volume_bbl, 310, delta=1e-10)
        with self.assertRaises(FitError):
            self.runForecast(max_decline_per_day=1e-20)

    def test_units_must_be_explicit_volume_bbl(self):
        for unit in ('bbl/day', 'bbl/month', 'm3', '', None, 1):
            self.assertCode('unsupported_unit', value_unit=unit)
        options = self.options.copy()
        del options['value_unit']
        with self.assertRaises(TypeError):
            forecast_p50(self.rows, **options)
        del options['base_month']
        with self.assertRaises(TypeError):
            forecast_p50(self.rows, **options)

    def test_calendar_and_projection_validation(self):
        for field in ('base_month', 'fit_start', 'fit_stop'):
            for invalid in (None, '2024-01-01', date(2024, 1, 2), datetime(2024, 1, 1)):
                self.assertCode('invalid_month', **{field: invalid})
        self.assertCode('invalid_window', fit_start=self.options['fit_stop'])
        self.assertCode('invalid_window', fit_stop=date(2024, 1, 1))
        for invalid in (None, '2024-05-31', date(2024, 5, 30), datetime(2024, 5, 31)):
            self.assertCode('invalid_as_of', as_of=invalid)
        for invalid in (-1, True, 1.0, None):
            self.assertCode('invalid_months', months=invalid)
        self.assertCode('projection_overlap', as_of=date(2024, 4, 30))
        self.assertCode('projection_overlap', fit_stop=date(2024, 7, 1))
        extra = self.rows + [MonthlyObservation('A', 5, None)]
        with self.assertRaisesRegex(ForecastError, 'historical month'):
            self.runForecast(extra)
        self.assertCode('calendar_domain', months=120000)
        self.assertCode('calendar_domain', as_of=date(9999, 12, 31), months=0)
        self.assertCode('calendar_domain', base_month=date(1, 1, 1))
        self.assertCode('calendar_domain', base_month=date(9999, 11, 1))

    def test_zero_horizon_and_reference_after_history(self):
        result = self.runForecast(months=0)
        self.assertEqual(len(result.projection), 1)
        self.assertEqual(result.projection[0].volume_bbl, 0)
        result = self.runForecast(as_of=date(2024, 12, 31), months=2)
        self.assertEqual([r.month_end for r in result.projection],
                         [date(2024, 12, 31), date(2025, 1, 31), date(2025, 2, 28)])
        self.assertAlmostEqual(result.projection[-1].cumulative_bbl, 590, delta=1e-10)

    def test_public_statistics_and_limit_errors_propagate(self):
        for limit in (True, None, '1', 0, -1, math.nan, math.inf, 10**1000):
            self.assertCode('invalid_decline_limit', max_decline_per_day=limit)
        with self.assertRaises(StatisticsError) as caught:
            self.runForecast(self.rows + [self.rows[0]])
        self.assertEqual(caught.exception.code, 'duplicate_month')
        with self.assertRaises(StatisticsError) as caught:
            self.runForecast(min_count=True)
        self.assertEqual(caught.exception.code, 'invalid_min_count')


if __name__ == '__main__':
    unittest.main()
