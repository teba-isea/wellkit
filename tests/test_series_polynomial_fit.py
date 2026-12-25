"""Public polynomial fitting API with independent small analytical oracles."""
from fractions import Fraction as F
from itertools import permutations
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.series.fit import fit_polynomial
from wellkit._kernels.series.numerics import r_squared

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-polynomial-fit.json"


class PolynomialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_fixture_exact_and_noisy_models(self):
        for c in self.data["fits"]:
            with self.subTest(c["id"]):
                result = fit_polynomial(iter(c["points"]), degree=c["degree"], missing="raise")
                self.assertEqual(result.center, F(c["center"]))
                self.assertEqual(result.scale, F(c["scale"]))
                self.assertEqual(result.coefficients, tuple(map(F, c["coefficients"])))
                self.assertEqual(result.residual_sum_squares, F(c["sse"]))
                self.assertEqual(result.predict(iter(c["queries"])), tuple(c["predictions"]))
                self.assertEqual(result.degree, c["degree"])
                self.assertEqual((result.count, result.excluded, result.omitted), (len(c["points"]), 0, 0))

    def test_independent_line_covariance_oracle(self):
        points = [(0, 1), (1, 2), (2, 2), (2, 5)]  # repeated x carries its own weight
        n = len(points)
        mx = sum(F(x) for x, _ in points)/n
        my = sum(F(y) for _, y in points)/n
        slope = sum((x-mx)*(y-my) for x, y in points)/sum((x-mx)**2 for x, _ in points)
        intercept = my-slope*mx
        model = fit_polynomial(points, degree=1, missing="raise")
        self.assertEqual(model.predict([0, 1, 2]), tuple(float(intercept+slope*x) for x in [0, 1, 2]))
        self.assertEqual(model.residual_sum_squares,
                         sum((y-intercept-slope*x)**2 for x, y in points))
        for reordered in permutations(points):
            self.assertEqual(fit_polynomial(reordered, degree=1, missing="raise"), model)

    def test_independent_quadratic_orthogonal_projection_oracle(self):
        # Symmetric x and y remove the odd component. Project onto centered x².
        xs, ys = [-2, -1, 0, 1, 2], [4, 1, 1, 1, 4]
        mean_x2, mean_y = F(sum(x*x for x in xs), 5), F(sum(ys), 5)
        v = [x*x-mean_x2 for x in xs]
        b = sum(a*(y-mean_y) for a, y in zip(v, ys))/sum(a*a for a in v)
        a = mean_y-b*mean_x2
        model = fit_polynomial(zip(xs, ys), degree=2, missing="raise")
        self.assertEqual((a, b), (F(17, 35), F(6, 7)))
        self.assertEqual(model.predict(xs), tuple(float(a+b*x*x) for x in xs))
        self.assertEqual(model.residual_sum_squares, sum((y-a-b*x*x)**2 for x, y in zip(xs, ys)))
        self.assertEqual(fit_polynomial(list(zip(xs, ys))[::-1], degree=2, missing="raise"), model)

    def test_conditional_comparison_and_missing(self):
        c = self.data["conditional"]
        result = fit_polynomial(iter(c["points"]), degree=2, missing="omit", selected=iter(c["selected"]))
        subset = [p for p, flag in zip(c["points"], c["selected"]) if flag and None not in p]
        reference = fit_polynomial(subset, degree=2, missing="raise")
        self.assertEqual(result.coefficients, reference.coefficients)
        self.assertEqual(result.coefficients, tuple(map(F, c["coefficients"])))
        self.assertEqual((result.count, result.excluded, result.omitted), (5, 2, 1))
        self.assertEqual(result.predict([-2, -1, 0, 1, 2]), reference.predict([-2, -1, 0, 1, 2]))
        self.assertNotEqual(fit_polynomial(c["points"][:6], degree=2, missing="raise").coefficients,
                            reference.coefficients)
        with self.assertRaisesRegex(ValueError, r"^incomplete_pair\b"):
            fit_polynomial(c["points"], degree=2, missing="raise", selected=c["selected"])
        self.assertEqual(fit_polynomial([(0, 0), (1, 1), (None, None)], degree=1, missing="raise",
                         selected=[True, True, False]).omitted, 0)

    def test_translation_scale_and_extreme_axes(self):
        xs, ys = [-2, -1, 0, 1, 2], [4, 1, 1, 1, 4]
        reference = fit_polynomial(zip(xs, ys), degree=2, missing="raise")
        for offset, factor in [(10**16, 1), (10**100, 10**99), (0, 1e-300), (0, -3)]:
            transformed = [offset+factor*x for x in xs]
            model = fit_polynomial(zip(transformed, ys), degree=2, missing="raise")
            self.assertEqual(model.predict(transformed), reference.predict(xs))
            self.assertEqual(model.residual_sum_squares, reference.residual_sum_squares)
        model = fit_polynomial([(-1e308, -1), (0, 0), (1e308, 1)], degree=1, missing="raise")
        self.assertEqual(model.predict([-1e308, 0, 1e308]), (-1, 0, 1))
        model = fit_polynomial([(-1e308, 1), (0, 0), (1e308, 1)], degree=2, missing="raise")
        self.assertEqual(model.coefficients, (0, 0, 1))
        self.assertEqual(model.predict([-1e308, 0, 1e308]), (1, 0, 1))
        # These adjacent floats are distinct and have exact algebraic rank.
        a, b, c = 1.0, math.nextafter(1.0, 2.0), math.nextafter(math.nextafter(1.0, 2.0), 2.0)
        model = fit_polynomial([(a, 0), (b, 1), (c, 4)], degree=2, missing="raise")
        self.assertEqual(model.predict([a, b, c]), (0, 1, 4))

    def test_extreme_y_exact_coefficients_and_prediction_overflow(self):
        model = fit_polynomial([(-1, 1e308), (0, -1e308), (1, 1e308)], degree=2, missing="raise")
        self.assertEqual(model.predict([-1, 0, 1]), (1e308, -1e308, 1e308))
        self.assertGreater(model.coefficients[2], F(1e308))
        with self.assertRaisesRegex(ValueError, r"^prediction_out_of_range\b"):
            model.predict([2])
        base = 10**16
        model = fit_polynomial([(0, base), (1, base+1), (2, base+2)], degree=1, missing="raise")
        self.assertEqual(model.coefficients, (F(base+1), F(1)))
        self.assertEqual(model.residual_sum_squares, 0)

    def test_exact_rank_repeated_x_and_constant_y(self):
        for points, degree, error in [([], 1, "insufficient_points"), ([(0, 0)], 1, "insufficient_points"),
            ([(0, 0), (0, 2)], 1, "rank_deficient"), ([(0, 1), (1, 2), (1, 3)], 2, "rank_deficient"),
            ([(0, None), (1, 1)], 1, "insufficient_points")]:
            with self.assertRaisesRegex(ValueError, "^" + error + r"\b"):
                fit_polynomial(points, degree=degree, missing="omit")
        for degree in (1, 2):
            model = fit_polynomial([(0, 0), (1, 0), (2, 0), (2, 0)], degree=degree, missing="raise")
            self.assertEqual(model.predict([0, 1, 2]), (0, 0, 0))
            self.assertEqual(model.residual_sum_squares, 0)

    def test_r2_public_api_composition(self):
        xs, ys = [0, 1, 2], [1, 2, 2]
        model = fit_polynomial(zip(xs, ys), degree=1, missing="raise")
        score = r_squared(zip(ys, model.predict(xs)), missing="raise", min_pairs=2)
        self.assertAlmostEqual(score.score, 0.75, places=15)
        # R² here describes the exported float predictions, not hidden fit state.
        model = fit_polynomial([(0, 3), (1, 3)], degree=1, missing="raise")
        self.assertEqual(r_squared(zip([3, 3], model.predict([0, 1])), missing="raise",
                         min_pairs=2).status, "constant_observed")

    def test_selection_numeric_and_option_validation(self):
        points = [(0, 0), (1, 1), (2, 4)]
        for degree in (0, 3, 12, True, 1.0, "1"):
            with self.assertRaisesRegex(ValueError, r"^unsupported_degree\b"):
                fit_polynomial(points, degree=degree, missing="raise")
        for selected in ([True], [True, True, True, True], [1, 1, 1], [True, None, False]):
            with self.assertRaisesRegex(ValueError, r"^invalid_selection\b"):
                fit_polynomial(points, degree=1, missing="omit", selected=selected)
        with self.assertRaisesRegex(ValueError, r"^invalid_missing_policy\b"):
            fit_polynomial(points, degree=1, missing="fill")
        for bad in (True, "1", math.nan, math.inf, -math.inf, 10**1000, object()):
            for pair in [(bad, None), (None, bad)]:
                with self.assertRaisesRegex(ValueError, r"^invalid_number\b"):
                    fit_polynomial([*points, pair], degree=1, missing="omit", selected=[True, True, True, False])
            with self.assertRaisesRegex(ValueError, r"^invalid_number\b"):
                fit_polynomial(points, degree=1, missing="raise").predict([bad])
        self.assertEqual(points, [(0, 0), (1, 1), (2, 4)])


if __name__ == "__main__":
    unittest.main()
