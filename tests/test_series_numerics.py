"""Public entry points with analytical root and independent R² oracles."""
from decimal import Decimal
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.series.numerics import bisect_root, r_squared

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-numerics.json"
ROOT_OPTIONS = dict(x_atol=1e-12, x_rtol=1e-12, f_atol=0, max_iter=100)


class NumericsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_analytical_root_fixture(self):
        for c in self.data["root_cases"]:
            with self.subTest(c["id"]):
                def function(x):
                    return sum(a*x**i for i, a in enumerate(c["coefficients"]))
                result = bisect_root(function, lower=c["lower"], upper=c["upper"], **ROOT_OPTIONS)
                self.assertTrue(result.converged)
                self.assertLessEqual(abs(result.root - c["root"]), 4e-12)
                self.assertEqual(result.value, function(result.root))
                self.assertEqual(result.evaluations, result.iterations + 2)
                self.assertLessEqual(result.bracket[0], result.root)
                self.assertLessEqual(result.root, result.bracket[1])
                fl, fu = result.endpoint_values
                self.assertTrue(fl == 0 or fu == 0 or (fl > 0) != (fu > 0))

    def test_root_statuses_tolerances_and_counts(self):
        for lower, upper in [(2, 5), (-1, 2)]:
            result = bisect_root(lambda x: x-2, lower=lower, upper=upper, **ROOT_OPTIONS)
            self.assertEqual((result.root, result.status, result.iterations, result.evaluations), (2, "endpoint", 0, 2))
        result = bisect_root(lambda x: x-2, lower=0, upper=4, **ROOT_OPTIONS)
        self.assertEqual((result.root, result.status, result.iterations), (2, "exact", 1))
        result = bisect_root(lambda x: x-2, lower=0, upper=5,
                             **(ROOT_OPTIONS | dict(f_atol=0.5)))
        self.assertEqual((result.root, result.status), (2.5, "residual"))
        result = bisect_root(lambda x: x-2, lower=1.9, upper=4,
                             **(ROOT_OPTIONS | dict(f_atol=0.2)))
        self.assertEqual((result.root, result.status, result.iterations), (1.9, "residual", 0))
        result = bisect_root(lambda x: x*x-2, lower=1, upper=2,
                             **(ROOT_OPTIONS | dict(x_atol=0.5, x_rtol=0)))
        self.assertEqual((result.root, result.status), (1.5, "interval"))
        result = bisect_root(lambda x: x*x-2, lower=1, upper=2,
                             **(ROOT_OPTIONS | dict(x_atol=0, x_rtol=0.5)))
        self.assertEqual(result.status, "interval")

    def test_nonconvergence_is_not_a_root(self):
        result = bisect_root(lambda x: x*x-2, lower=1, upper=2,
                             **(ROOT_OPTIONS | dict(max_iter=1)))
        self.assertEqual((result.status, result.root, result.value, result.iterations, result.evaluations),
                         ("max_iterations", None, None, 1, 3))
        self.assertFalse(result.converged)
        self.assertEqual(result.bracket, (1, 1.5))
        lo, hi = 1.0, math.nextafter(1.0, 2.0)
        true_root = (Fraction(lo) + Fraction(hi)) / 2
        result = bisect_root(lambda x: float(Fraction(x)-true_root), lower=lo, upper=hi,
                             **(ROOT_OPTIONS | dict(x_atol=1e-300, x_rtol=0)))
        self.assertEqual((result.status, result.root, result.evaluations), ("stagnated", None, 2))
        result = bisect_root(lambda x: float(Fraction(x)-true_root), lower=lo, upper=hi,
                             **(ROOT_OPTIONS | dict(x_atol=1e-15, x_rtol=0)))
        self.assertEqual(result.status, "interval")

    def test_root_extreme_axis_and_function_signs(self):
        result = bisect_root(lambda x: x/1e308-0.25, lower=-1e308, upper=1e308,
                             **(ROOT_OPTIONS | dict(x_atol=0)))
        self.assertTrue(result.converged)
        self.assertAlmostEqual(result.root/1e308, 0.25, places=12)
        result = bisect_root(lambda x: x/1e308-1.3, lower=1e308, upper=1.6e308,
                             **(ROOT_OPTIONS | dict(x_atol=0)))
        self.assertAlmostEqual(result.root/1e308, 1.3, places=12)
        for scale in (1e308, 1e-300):
            result = bisect_root(lambda x: scale*x, lower=-1, upper=1, **ROOT_OPTIONS)
            self.assertEqual(result.root, 0)
        # Small absolute tolerance is explicit for a tiny-scale root.
        result = bisect_root(lambda x: x-2e-300, lower=0, upper=5e-300,
                             **(ROOT_OPTIONS | dict(x_atol=1e-312)))
        self.assertAlmostEqual(result.root/1e-300, 2, places=10)

    def test_no_bracket_and_invalid_function(self):
        # Residual tolerance cannot excuse a missing sign bracket.
        with self.assertRaisesRegex(ValueError, r"^not_bracketed\b"):
            bisect_root(lambda x: 0.1, lower=0, upper=1, **(ROOT_OPTIONS | dict(f_atol=1)))
        for bad in (None, True, "0", math.inf, math.nan, 10**1000):
            with self.assertRaisesRegex(ValueError, r"^invalid_function_value\b"):
                bisect_root(lambda x: bad, lower=0, upper=1, **ROOT_OPTIONS)
        def broken(x):
            raise RuntimeError("synthetic callback failure")
        with self.assertRaisesRegex(ValueError, r"^function_evaluation_failed\b") as caught:
            bisect_root(broken, lower=0, upper=1, **ROOT_OPTIONS)
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)
        with self.assertRaisesRegex(ValueError, "invalid_function_value"):
            bisect_root(lambda x: math.nan if x == 0.5 else x-0.5,
                        lower=0, upper=1, **ROOT_OPTIONS)
        # Both endpoints are evaluated, including the second after an exact first.
        with self.assertRaisesRegex(ValueError, "invalid_function_value"):
            bisect_root(lambda x: 0 if x == 0 else None, lower=0, upper=1, **ROOT_OPTIONS)

    def test_root_option_validation_before_callback(self):
        def should_not_run(x):
            self.fail("callback called before validating options")
        for changed in (dict(lower=1, upper=1), dict(lower=2, upper=1), dict(lower=True),
                        dict(upper=math.inf), dict(lower=10**16, upper=10**16+1),
                        dict(x_atol=-1), dict(x_rtol=-1), dict(f_atol=-1),
                        dict(x_atol=0, x_rtol=0), dict(x_rtol=math.nan),
                        dict(f_atol=True), dict(max_iter=0), dict(max_iter=True), dict(max_iter=1.5)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                bisect_root(should_not_run, **(dict(lower=0, upper=1, **ROOT_OPTIONS) | changed))
        with self.assertRaisesRegex(ValueError, "function_required"):
            bisect_root(None, lower=0, upper=1, **ROOT_OPTIONS)

    def test_r2_fixture(self):
        for c in self.data["r2_cases"]:
            result = r_squared(iter(c["pairs"]), missing="omit", min_pairs=2)
            self.assertEqual((result.score, result.status, result.count, result.omitted),
                             (c["score"], c["status"], c["count"], c["omitted"]))

    def test_r2_independent_small_decimal_oracle(self):
        for observed, predicted in [([0, 2, 5, -1], [1, 3, 4, 0]),
                                     ([1, 2, 3], [0, 0, 0]), ([-3, 0, 3], [-2, 0, 2])]:
            ys, ps = list(map(Decimal, observed)), list(map(Decimal, predicted))
            # Pairwise-distance identity for SST, independent of centered formula.
            sst = sum((a-b)**2 for a in ys for b in ys) / (2*len(ys))
            expected = float(1 - sum((a-b)**2 for a, b in zip(ys, ps)) / sst)
            result = r_squared(zip(observed, predicted), missing="raise", min_pairs=2)
            self.assertAlmostEqual(result.score, expected, places=15)
            reversed_result = r_squared(list(zip(observed, predicted))[::-1], missing="raise", min_pairs=2)
            self.assertEqual(result.score, reversed_result.score)

    def test_r2_missing_and_count_threshold(self):
        rows = [(0, 0), (None, 7), (2, 1), (8, None), (None, None)]
        result = r_squared(rows, missing="propagate", min_pairs=2)
        self.assertEqual((result.count, result.omitted, result.status, result.score), (2, 3, "missing_pairs", None))
        with self.assertRaisesRegex(ValueError, r"^incomplete_pair\b"):
            r_squared(rows, missing="raise", min_pairs=2)
        self.assertEqual(r_squared(rows, missing="omit", min_pairs=3).status, "insufficient_pairs")
        self.assertEqual(r_squared([(None, None)], missing="propagate", min_pairs=2).status, "missing_pairs")
        self.assertEqual(r_squared([(None, None)], missing="omit", min_pairs=2).status, "insufficient_pairs")
        self.assertEqual(rows, [(0, 0), (None, 7), (2, 1), (8, None), (None, None)])

    def test_r2_extreme_scales_and_large_centers(self):
        for scale in (1e308, 1e-300):
            self.assertEqual(r_squared([(-scale, 0), (scale, 0)], missing="raise", min_pairs=2).score, 0)
            self.assertEqual(r_squared([(-scale, scale), (scale, -scale)], missing="raise", min_pairs=2).score, -3)
        base = 10**16
        self.assertEqual(r_squared([(base, base+1), (base+1, base+2), (base+2, base+3)],
                         missing="raise", min_pairs=2).score, -0.5)
        with self.assertRaisesRegex(ValueError, r"^result_out_of_range\b"):
            r_squared([(1e-300, 1e308), (-1e-300, -1e308)], missing="raise", min_pairs=2)

    def test_r2_validation(self):
        for bad in (True, "1", math.inf, -math.inf, math.nan, 10**1000, object()):
            for pair in [(bad, None), (None, bad)]:
                with self.assertRaisesRegex(ValueError, r"^invalid_number\b"):
                    r_squared([pair], missing="propagate", min_pairs=2)
        for options in (dict(missing="fill"), dict(min_pairs=1), dict(min_pairs=True), dict(min_pairs=2.0)):
            with self.assertRaises(ValueError):
                r_squared([], **(dict(missing="omit", min_pairs=2) | options))


if __name__ == "__main__":
    unittest.main()
