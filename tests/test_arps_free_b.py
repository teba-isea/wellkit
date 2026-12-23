import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest
from unittest.mock import patch

from wellkit._kernels.decline.arps_free_b import FitError, fit
from wellkit._kernels.decline.arps_general import Arps as Model, forecast
from wellkit._kernels.decline.arps_monthly import MonthlyVolume, Prepared, prepare

CASES = Path(__file__).resolve().parents[1] / 'specs/cases/arps-free-b.json'


class FreeBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(CASES.read_text())['cases']
        cls.results = {}
        for case in cls.cases:
            for noisy in [False, True]:
                data = cls.data(case, noisy)
                cls.results[case['name'], noisy] = fit(
                    data, b_bounds=case['b_bounds'],
                    decline_bounds_per_day=case['decline_bounds_per_day'])

    @staticmethod
    def data(case, noisy=False):
        return prepare([MonthlyVolume(date.fromisoformat(o['month']),
                        case['noisy']['volume_bbl'][i] if noisy else o['volume_bbl'])
                        for i, o in enumerate(case['observations'])])

    def close(self, actual, expected, rel=2e-7, absolute=1e-10):
        self.assertTrue(math.isclose(actual, expected, rel_tol=rel, abs_tol=absolute),
                        (actual, expected))

    def test_independent_parameter_recovery_missing_months_and_forecast(self):
        for case in self.cases:
            result = self.results[case['name'], False]
            for field in ['q0_bbl_day', 'decline_per_day', 'b']:
                self.close(getattr(result.model, field), case[field], 2e-10)
            self.assertEqual(result.model.anchor, date.fromisoformat(case['anchor']))
            self.assertLess(result.sse_bbl2, 1e-16)
            self.assertEqual(result.b_bounds, tuple(case['b_bounds']))
            self.assertEqual(result.decline_bounds_per_day, tuple(case['decline_bounds_per_day']))
            self.assertEqual(result.observations, 8)
            self.assertEqual(result.volume_scale_bbl, max(o['volume_bbl'] for o in case['observations']))
            low, high = result.free_b.b_interval
            self.assertLessEqual(low, result.model.b)
            self.assertGreaterEqual(high, result.model.b)
            self.assertEqual((result.free_b.level, result.free_b.degrees_of_freedom), (0.95, 5))
            self.assertEqual(result.free_b.candidate_b, result.model.b)
            rows = forecast(result.model, as_of=date(2025, 9, 30), months=2)
            declared = Model(result.model.anchor, case['q0_bbl_day'], case['decline_per_day'], case['b'])
            expected = forecast(declared, as_of=date(2025, 9, 30), months=2)
            for actual, oracle in zip(rows, expected):
                self.close(actual.volume_bbl, oracle.volume_bbl, 2e-10)
                self.close(actual.rate_bbl_day, oracle.rate_bbl_day, 2e-10)

    def test_noise_against_independent_decimal_newton_reference(self):
        for case in self.cases:
            result = self.results[case['name'], True]
            for field in ['q0_bbl_day', 'decline_per_day', 'b']:
                self.close(getattr(result.model, field), case['noisy'][field])
            self.close(result.sse_bbl2, case['noisy']['sse_bbl2'], 2e-10)
            low, high = result.free_b.b_interval
            exact = self.results[case['name'], False].free_b.b_interval
            self.assertGreater(high - low, exact[1] - exact[0])

    def test_interval_ends_sit_on_the_f_threshold(self):
        from scipy.stats import f
        for case in self.cases:
            data = self.data(case, True)
            result = self.results[case['name'], True]
            intervals = [(o.month, date(o.month.year, o.month.month + 1, 1)) for o in data.observations]

            def sse(d, b):
                unit = Model(data.anchor, 1, d, b)
                a = [unit.volume(*ends) for ends in intervals]
                q = (math.fsum(v*o.volume_bbl for v, o in zip(a, data.observations))
                     / math.fsum(v*v for v in a))
                return math.fsum((q*v-o.volume_bbl)**2 for v, o in zip(a, data.observations))

            from scipy.optimize import minimize_scalar
            target = result.sse_bbl2 * (1 + f.ppf(0.95, 1, 5) / 5)
            for end in result.free_b.b_interval:
                best = minimize_scalar(lambda d: sse(d, end), bounds=(0, 0.1), method='bounded',
                                       options={'xatol': 1e-13})
                self.close(best.fun, target, 1e-4)

    def test_objective_over_bounded_domain_is_unweighted_volume_sse(self):
        for case in self.cases:
            data = self.data(case, True)
            result = self.results[case['name'], True]
            def profiled_sse(d, b):
                unit = Model(data.anchor, 1, d, b)
                a = [unit.volume(o.month, date(o.month.year, o.month.month+1, 1))
                     for o in data.observations]
                q = math.fsum(v*o.volume_bbl for v, o in zip(a, data.observations))/math.fsum(v*v for v in a)
                return math.fsum((q*v-o.volume_bbl)**2 for v, o in zip(a, data.observations))
            self.close(result.sse_bbl2, profiled_sse(result.model.decline_per_day, result.model.b), 2e-10)
            self.close(result.normalized_sse, result.sse_bbl2/result.volume_scale_bbl**2)
            # Check the bounded domain, including all edges, with an independent
            # sample grid; the Decimal reference checks the optimum more tightly.
            for b in [.05, .2, .4, .6, .8, .95]:
                for d in [0, .001, .005, .01, .02, .05, .1]:
                    self.assertGreaterEqual(profiled_sse(d, b)+1e-9, result.sse_bbl2)

    def test_ordering_is_owned_by_prepare_and_fit_is_deterministic(self):
        case = self.cases[0]
        original = self.data(case, True)
        reverse = prepare(reversed(original.observations))
        self.assertEqual(original, reverse)
        reordered = fit(reverse, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
        self.assertEqual(reordered, self.results[case['name'], True])
        with self.assertRaises(ValueError):
            fit(Prepared(tuple(reversed(original.observations)), original.anchor),
                b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))

    def test_volume_scaling_preserves_solution_and_resolution(self):
        case = self.cases[0]
        data = self.data(case, True)
        scaled = prepare([MonthlyVolume(o.month, o.volume_bbl*1e-6) for o in data.observations])
        result = fit(scaled, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
        original = self.results[case['name'], True]
        self.close(result.model.q0_bbl_day, original.model.q0_bbl_day*1e-6)
        self.close(result.model.decline_per_day, original.model.decline_per_day)
        self.close(result.model.b, original.model.b)
        self.close(result.sse_bbl2, original.sse_bbl2*1e-12, 2e-7, 1e-20)
        for actual, expected in zip(result.free_b.b_interval, original.free_b.b_interval):
            self.close(actual, expected)

    def test_rejects_absent_curvature_constant_and_nearly_constant(self):
        for d in [0, 1e-6]:
            model = Model(date(2024, 2, 1), 100, d, .5)
            data = prepare([MonthlyVolume(date(2024, m, 1),
                            model.volume(date(2024, m, 1), date(2024, m+1, 1)))
                            for m in [2, 3, 4, 5, 6]])
            with self.assertRaises(FitError) as caught:
                fit(data, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
            self.assertEqual(caught.exception.code, 'weak_curvature')
            self.assertIn('normalized_sse', caught.exception.context)

    def test_rejects_b_and_D_boundaries(self):
        case = self.cases[0]
        data = self.data(case)
        for b_bounds, d_bounds in [((.05, .3), (0, .1)), ((.42, .95), (0, .1)), ((.6, .95), (0, .1)),
                                   ((.05, .95), (0, .005)), ((.05, .95), (.04, .1))]:
            with self.subTest(b_bounds=b_bounds, d_bounds=d_bounds), self.assertRaises(FitError) as caught:
                fit(data, b_bounds=b_bounds, decline_bounds_per_day=d_bounds)
            self.assertIn(caught.exception.code, ['boundary', 'weak_curvature'])

    def test_no_automatic_exponential_or_harmonic_selection(self):
        for b in [0, 1]:
            model = Model(date(2024, 2, 1), 100, .02, b)
            data = prepare([MonthlyVolume(date(2024, m, 1),
                            model.volume(date(2024, m, 1), date(2024, m+1, 1)))
                            for m in [2, 3, 4, 5, 6]])
            with self.assertRaises(FitError) as caught:
                fit(data, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
            self.assertEqual(caught.exception.code, 'boundary')

    def test_numeric_range_and_inadequate_data(self):
        data = self.data(self.cases[0])
        for n in [1, 3]:
            with self.assertRaises(FitError) as caught:
                fit(prepare(data.observations[:n]), b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
            self.assertEqual(caught.exception.code, 'insufficient_data')
        with self.assertRaises(FitError) as caught:
            fit(prepare([*data.observations, MonthlyVolume(date(2025, 10, 1), 0)]),
                b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
        self.assertEqual(caught.exception.code, 'measured_zero')
        with self.assertRaises(FitError) as caught:
            fit(data, b_bounds=(.05, .95), decline_bounds_per_day=(0, 1e308))
        self.assertEqual(caught.exception.code, 'numeric_range')

    def test_refusal_reports_the_candidate_and_the_interval(self):
        data = self.data(self.cases[0])
        noisy = prepare([MonthlyVolume(o.month, o.volume_bbl * (1.5 if i % 2 else 0.6))
                         for i, o in enumerate(data.observations)])
        with self.assertRaises(FitError) as caught:
            fit(noisy, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))
        self.assertIn(caught.exception.code, ['boundary', 'weak_curvature'])
        context = caught.exception.to_dict()['context']
        self.assertEqual(context['level'], 0.95)
        self.assertEqual(context['degrees_of_freedom'], 5)
        self.assertIn('b_interval', context)

    def test_invalid_bounds_and_data(self):
        data = self.data(self.cases[0])
        for bounds in [(0, 1), (.2, 1), (0, .8), (.5, .5), (.9, .1), (True, .9),
                       ('0.1', .9), (.1, float('nan')), (.1, float('inf')), [1], None]:
            with self.assertRaises(ValueError):
                fit(data, b_bounds=bounds, decline_bounds_per_day=(0, .1))
        for bounds in [(0, 0), (-1, 1), (1, .1), (0, True), (0, float('inf'))]:
            with self.assertRaises(ValueError):
                fit(data, b_bounds=(.05, .95), decline_bounds_per_day=bounds)
        for invalid in [data.observations, Prepared(data.observations, datetime(2024, 2, 1)),
                        Prepared(data.observations, date(2024, 4, 1)),
                        Prepared(tuple([*data.observations, data.observations[0]]), data.anchor)]:
            with self.assertRaises(ValueError):
                fit(invalid, b_bounds=(.05, .95), decline_bounds_per_day=(0, .1))


if __name__ == '__main__':
    unittest.main()
