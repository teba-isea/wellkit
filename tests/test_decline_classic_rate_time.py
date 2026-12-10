"""Public fitting API with independently derived noisy and constrained examples."""
from fractions import Fraction as F
from itertools import permutations
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.decline.classic_rate_time import fit_rate_time

CASES = Path(__file__).resolve().parents[1] / "specs/cases/decline-classic-rate-time.json"


def fit(pairs, **options):
    defaults = dict(anchor=0, b=1, reference_rate=12, rate_bounds=(1, 30),
                    decline_bounds=(0, 3), missing="raise")
    return fit_rate_time(pairs, **(defaults | options))


class RateTimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def assertClose(self, actual, expected):
        self.assertTrue(math.isclose(actual, expected, rel_tol=3e-13, abs_tol=2e-14), (actual, expected))

    def test_noisy_fixture_three_families(self):
        for case in self.data["noisy"]:
            with self.subTest(case["family"]):
                model = fit(iter(case["pairs"]), **{key: case[key] for key in
                            ("b", "reference_rate", "rate_bounds", "decline_bounds")})
                self.assertClose(model.initial_rate, case["initial_rate"])
                self.assertClose(model.decline, case["decline"])
                self.assertClose(float(model.transformed_sse), case["sse"])
                self.assertEqual((model.count, model.omitted, model.active_constraints), (3, 0, ()))
                self.assertEqual(model.time_scale, 3)

    def test_exact_irregular_samples_and_parametrization(self):
        for b in (0, 0.25, 0.5, 1):
            xs, q0, decline = [2, 7, 19, 51], 100, 0.03
            ys = [q0*math.exp(-decline*(t-2)) if b == 0 else
                  q0/(1+b*decline*(t-2))**(1/b) for t in xs]
            model = fit(zip(xs, ys), anchor=2, b=b, reference_rate=10,
                        rate_bounds=(1, 200), decline_bounds=(0, 0.2))
            self.assertClose(model.initial_rate, q0)
            self.assertClose(model.decline, decline)
            for actual, expected in zip(model.rates(iter(xs)), ys):
                self.assertClose(actual, expected)
            self.assertLess(float(model.transformed_sse), 1e-25)

    def test_constrained_noisy_analytic_boundary_cases(self):
        pairs = self.data["noisy"][1]["pairs"]
        for case in self.data["harmonic_boundaries"]:
            model = fit(pairs, rate_bounds=case["rate_bounds"], decline_bounds=case["decline_bounds"])
            self.assertClose(model.initial_rate, case["initial_rate"])
            self.assertClose(model.decline, case["decline"])
            self.assertClose(float(model.transformed_sse), case["sse"])
            self.assertEqual(model.active_constraints, tuple(case["active"]))
        # D<=1 implies y=A*(1+t); independent scalar projection gives A=25/21.
        model = fit(pairs, decline_bounds=(0, 1))
        self.assertClose(float(model.intercept), float(F(25, 21)))
        # Clipping an unconstrained D while holding q0=14 would be suboptimal.
        naive_sse = sum((F(y)-F(6, 7)*(1+t))**2 for t, y in [(0, 1), (1, 2), (3, 5)])
        self.assertLess(model.transformed_sse, naive_sse)

    def test_initial_rate_bound_refits_slope(self):
        model = fit(self.data["noisy"][1]["pairs"], rate_bounds=(1, 10))
        self.assertClose(model.initial_rate, 10)
        self.assertClose(model.decline, 61/60)
        self.assertClose(float(model.transformed_sse), 59/250)
        self.assertEqual(model.active_constraints, ("rate_upper",))
        model = fit([(0, 12), (1, 12), (3, 12)])
        self.assertClose(model.initial_rate, 12)
        self.assertEqual(model.decline, 0)

    def test_independent_raw_moment_oracle_and_grid_bound(self):
        # Unconstrained harmonic transform z=[1,2,5] with t=[0,1,3].
        ts, ys = [F(0), F(1), F(3)], [F(1), F(2), F(5)]
        slope = (3*sum(t*y for t, y in zip(ts, ys))-sum(ts)*sum(ys))/(3*sum(t*t for t in ts)-sum(ts)**2)
        intercept = (sum(ys)-slope*sum(ts))/3
        self.assertEqual((intercept, slope), (F(6, 7), F(19, 14)))
        model = fit(self.data["noisy"][1]["pairs"])
        self.assertClose(float(model.intercept), float(intercept))
        self.assertClose(float(model.slope/model.time_scale), float(slope))
        # Independent dense feasible grid is a bound on the analytic minimum.
        model = fit(self.data["noisy"][1]["pairs"], decline_bounds=(0, 1))
        for a in [F(i, 20) for i in range(8, 41)]:
            for decline in [F(i, 20) for i in range(21)]:
                error = sum((y-a*(1+decline*t))**2 for t, y in zip(ts, ys))
                self.assertLessEqual(float(model.transformed_sse), float(error)+1e-13)

    def test_exponential_decline_boundary_and_increasing_data(self):
        pairs = self.data["noisy"][0]["pairs"]
        model = fit(pairs, b=0, reference_rate=1, rate_bounds=(0.01, 100), decline_bounds=(0, 1))
        self.assertClose(model.initial_rate, math.exp(8/3))
        self.assertClose(model.decline, 1)
        self.assertClose(float(model.transformed_sse), 2/3)
        self.assertEqual(model.active_constraints, ("decline_upper",))
        model = fit([(0, 1), (1, 2), (2, 4)], b=0, reference_rate=1, rate_bounds=(0.1, 10))
        self.assertClose(model.initial_rate, 2)
        self.assertEqual(model.decline, 0)
        self.assertIn("decline_lower", model.active_constraints)

    def test_time_rate_unit_changes_and_reordering(self):
        pairs = self.data["noisy"][1]["pairs"]
        reference = fit(pairs)
        for reordered in permutations(pairs):
            self.assertEqual(fit(reordered), reference)
        moved = fit([(10**16+100*t, q) for t, q in pairs], anchor=10**16,
                    decline_bounds=(0, 0.03))
        self.assertClose(moved.initial_rate, reference.initial_rate)
        self.assertClose(moved.decline*100, reference.decline)
        scaled = fit([(t, q*1000) for t, q in pairs], reference_rate=12000,
                     rate_bounds=(1000, 30000))
        self.assertClose(scaled.initial_rate/1000, reference.initial_rate)
        self.assertClose(scaled.decline, reference.decline)
        # Repeated times are repeated measured rows, not automatically merged.
        repeated = fit([*pairs, pairs[0]])
        self.assertEqual(repeated.count, 4)
        self.assertNotEqual(repeated.intercept, reference.intercept)

    def test_missing_zero_and_identifiability(self):
        pairs = [(0, 12), (None, 7), (1, 6), (3, None)]
        model = fit(pairs, missing="omit")
        self.assertEqual((model.count, model.omitted), (2, 2))
        with self.assertRaisesRegex(ValueError, "incomplete_pair"):
            fit(pairs)
        for bad in (0, -1):
            with self.assertRaisesRegex(ValueError, "nonpositive_rate"):
                fit([(0, 12), (1, bad)], missing="omit")
        for rows, error in [([], "insufficient_points"), ([(0, 1)], "insufficient_points"),
                             ([(1, 1), (1, 2)], "unidentifiable_time_axis")]:
            with self.assertRaisesRegex(ValueError, error):
                fit(rows)
        with self.assertRaisesRegex(ValueError, "time_before_anchor"):
            fit([(-1, None), (0, 1), (1, 1)], missing="omit")

    def test_extreme_ranges_and_prediction_rejection(self):
        model = fit([(0, 1e300), (1e300, 1e300*math.exp(-1))], b=0,
                    reference_rate=1e300, rate_bounds=(1e299, 1e301), decline_bounds=(0, 2e-300))
        self.assertClose(model.decline/1e-300, 1)
        self.assertClose(model.rates([1e300])[0]/1e300, math.exp(-1))
        with self.assertRaisesRegex(ValueError, "transform_out_of_range"):
            fit([(0, 1e-300), (1, 1e-300)], reference_rate=1e300)
        model = fit([(0, 12), (1, 6)], b=0, rate_bounds=(1, 30))
        with self.assertRaisesRegex(ValueError, "prediction_out_of_range"):
            model.rates([1e308])
        with self.assertRaisesRegex(ValueError, "time_before_anchor"):
            model.rates([-1])
        self.assertEqual(model.rates([]), ())

    def test_validation(self):
        rows = [(0, 12), (1, 6)]
        for options in (dict(b=-1), dict(b=2), dict(b=1e-8), dict(b=True),
                        dict(reference_rate=0), dict(rate_bounds=(0, 1)), dict(rate_bounds=(2, 1)),
                        dict(decline_bounds=(-1, 1)), dict(decline_bounds=(2, 1)), dict(missing="fill")):
            with self.assertRaises(ValueError):
                fit(rows, **options)
        for bad in (True, "1", math.nan, math.inf, -math.inf, 10**1000):
            for row in [(bad, None), (None, bad)]:
                with self.assertRaisesRegex(ValueError, "invalid_number"):
                    fit([*rows, row], missing="omit")


if __name__ == "__main__":
    unittest.main()
