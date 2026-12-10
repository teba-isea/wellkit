import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_general import Arps as Model, forecast
from petro_methods._kernels.decline.arps_general_fit import FitError, fit
from petro_methods._kernels.decline.arps_monthly import (
    Model as ExponentialModel, MonthlyVolume, Prepared, fit as exponential_fit, prepare,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/arps-general-fit.json'


class GeneralArpsFitTests(unittest.TestCase):
    def cases(self):
        return json.loads(FIXTURE.read_text())['cases']

    def prepared(self, case, noisy=False):
        return prepare([MonthlyVolume(date.fromisoformat(o['month']),
                        case['noisy']['volume_bbl'][i] if noisy else o['volume_bbl'])
                        for i, o in enumerate(case['observations'])])

    def close(self, actual, expected, relative=2e-7, absolute=1e-10):
        self.assertTrue(math.isclose(actual, expected, rel_tol=relative, abs_tol=absolute),
                        (actual, expected))

    def test_independent_fixtures_recovery_and_forecast_api(self):
        for case in self.cases():
            with self.subTest(case=case['name']):
                data = self.prepared(case)
                result = fit(data, b=case['b'])
                self.assertEqual(result.model.anchor, date.fromisoformat(case['anchor']))
                self.assertEqual(result.model.b, case['b'])
                self.assertIsInstance(result.model, Model)
                self.close(result.model.q0_bbl_day, case['q0_bbl_day'], 2e-12)
                self.close(result.model.decline_per_day, case['decline_per_day'], 2e-12)
                self.assertFalse(result.at_zero_boundary)
                self.assertEqual(result.identification, 'interior_bounded_profile')
                self.assertEqual(result.max_decline_per_day, 1)
                self.assertLess(result.sse_bbl2, 1e-18)
                self.assertEqual([o.month.month for o in data.observations], [2, 4, 5, 7])
                rows = forecast(result.model, as_of=date.fromisoformat(case['as_of']), months=1)
                self.assertEqual(rows[0].volume_bbl, 0)
                self.assertEqual(rows[1].month_end, date(2024, 8, 31))
                self.close(rows[1].volume_bbl, case['august_volume_bbl'], 2e-12)
                self.close(rows[1].rate_bbl_day, case['august_close_bbl_day'], 2e-12)

    def test_noise_uses_integrated_volume_sse(self):
        for case in self.cases():
            data = self.prepared(case, noisy=True)
            result = fit(data, b=case['b'])
            expected = case['noisy']
            # Independent derivative-root oracle; binary64 objective minima have
            # finite resolution, so do not assert spurious exact parameters.
            self.close(result.model.q0_bbl_day, expected['q0_bbl_day'])
            self.close(result.model.decline_per_day, expected['decline_per_day'])
            self.close(result.sse_bbl2, expected['sse_bbl2'], 1e-11)
            sse = math.fsum((result.model.volume(o.month, date(2024, o.month.month+1, 1))
                            -o.volume_bbl)**2 for o in data.observations)
            self.close(result.sse_bbl2, sse, 1e-11)
            for factor in [0.999, 1.001]:
                alternative = Model(result.model.anchor, result.model.q0_bbl_day,
                                    result.model.decline_per_day*factor, case['b'])
                other = sum((alternative.volume(o.month, date(2024, o.month.month+1, 1))
                             -o.volume_bbl)**2 for o in data.observations)
                self.assertGreater(other, sse)

    def test_exponential_limit_with_independent_exponential_observations(self):
        anchor = date(2024, 2, 1)
        model = ExponentialModel(anchor, 128, 0.02)
        data = prepare([MonthlyVolume(date(2024, m, 1),
                        model.volume(date(2024, m, 1), date(2024, m+1, 1)))
                        for m in [2, 4, 5, 7]])
        old = exponential_fit(data)
        for b in [1e-8, 1e-12, 5e-324]:
            result = fit(data, b=b)
            self.close(result.model.q0_bbl_day, old.model.q0_bbl_day, 5e-8)
            self.close(result.model.decline_per_day, old.model.decline_per_day, 5e-8)

    def test_windows_change_anchor_and_exclude_zeros(self):
        case = self.cases()[0]
        data = self.prepared(case)
        with_zeros = prepare([MonthlyVolume(date(2024, 1, 1), 0), *data.observations,
                              MonthlyVolume(date(2024, 8, 1), 0)])
        result = fit(with_zeros, b=0.5, start=date(2024, 4, 1), stop=date(2024, 8, 1))
        # Reanchoring is a fit-window convention, not a new reanchor API.
        t = (date(2024, 4, 1)-date(2024, 2, 1)).days
        self.close(result.model.q0_bbl_day, 128/(1+0.5*0.02*t)**2, 2e-12)
        self.close(result.model.decline_per_day, 0.02/(1+0.5*0.02*t), 2e-12)
        self.assertEqual(result.model.anchor, date(2024, 4, 1))
        for options in [{}, {'start': date(2024, 2, 1)}, {'stop': date(2024, 8, 1)}]:
            with self.assertRaises(FitError) as caught:
                fit(with_zeros, b=0.5, **options)
            self.assertEqual(caught.exception.code, 'measured_zero')

    def test_lower_boundary_constant_and_growing_rates(self):
        for b in [0.5, 1]:
            for rates in [[10, 10, 10], [10, 12, 15]]:
                data = prepare([MonthlyVolume(date(2024, m, 1), q*days)
                                for m, days, q in zip([2, 4, 5], [29, 30, 31], rates)])
                result = fit(data, b=b)
                self.assertEqual(result.model.decline_per_day, 0)
                self.assertTrue(result.at_zero_boundary)
                self.assertEqual(result.identification, 'zero_boundary')
                self.assertGreaterEqual(result.sse_bbl2, 0)
                if rates[0] == rates[-1]:
                    self.close(result.model.q0_bbl_day, 10)
                    self.assertLess(result.sse_bbl2, 1e-20)
                else:
                    self.assertGreater(result.sse_bbl2, 0)

    def test_upper_boundary_flat_profile_and_minimum_data(self):
        for case in self.cases():
            data = self.prepared(case)
            for upper, code in [(0.001, 'upper_boundary'),
                                (case['decline_per_day'], 'upper_boundary'),
                                (1e-20, 'unidentifiable')]:
                with self.assertRaises(FitError) as caught:
                    fit(data, b=case['b'], max_decline_per_day=upper)
                self.assertEqual(caught.exception.code, code)
            for count in [1, 2]:
                with self.assertRaises(FitError) as caught:
                    fit(prepare(data.observations[:count]), b=case['b'])
                self.assertEqual(caught.exception.code, 'insufficient_data')

    def test_invalid_options_and_prepared_contract(self):
        data = self.prepared(self.cases()[0])
        for b in [0, -0.1, 1.01, True, '0.5', None, float('inf'), float('nan')]:
            with self.subTest(b=b), self.assertRaises(ValueError):
                fit(data, b=b)
        for upper in [0, -1, True, '1', float('inf'), float('nan'), 10**400]:
            with self.assertRaises(ValueError):
                fit(data, b=0.5, max_decline_per_day=upper)
        for invalid in [data.observations, Prepared(tuple(reversed(data.observations)), data.anchor),
                        Prepared(data.observations, date(2024, 3, 1)),
                        Prepared(data.observations, datetime(2024, 2, 1))]:
            with self.assertRaises(ValueError):
                fit(invalid, b=0.5)
        for options in [{'start': date(2024, 2, 2)}, {'stop': date(2024, 2, 1)},
                        {'start': date(2024, 7, 1), 'stop': date(2024, 4, 1)}]:
            with self.assertRaises(ValueError):
                fit(data, b=0.5, **options)
        for obs in [[MonthlyVolume(date(2024, 2, 1), -1)],
                    [MonthlyVolume(date(2024, 2, 1), float('nan'))],
                    [MonthlyVolume(date(2024, 2, 1), 1, complete=False)],
                    [data.observations[0], data.observations[0]]]:
            with self.assertRaises(ValueError):
                fit(Prepared(tuple(obs), data.anchor), b=0.5)

    def test_numeric_range_is_explicit(self):
        data = self.prepared(self.cases()[0])
        with self.assertRaises(FitError) as caught:
            fit(data, b=1, max_decline_per_day=1e308)
        self.assertEqual(caught.exception.code, 'numeric_range')
        noisy = self.prepared(self.cases()[0], noisy=True)
        enormous = prepare([MonthlyVolume(o.month, o.volume_bbl*1e200)
                            for o in noisy.observations])
        with self.assertRaises(FitError) as caught:
            fit(enormous, b=0.5)
        self.assertEqual(caught.exception.code, 'numeric_range')
        far = prepare([MonthlyVolume(date(2024, m, 1), 100) for m in [2, 4, 5]],
                      start=date(1, 1, 1))
        with self.assertRaises(FitError) as caught:
            fit(far, b=1e-12)
        self.assertEqual(caught.exception.code, 'numeric_range')


if __name__ == '__main__':
    unittest.main()
