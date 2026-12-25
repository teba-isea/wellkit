"""Public API checks and independent polynomial/rectangle area oracles."""
from decimal import Decimal
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.series.interpolation import evaluate, integrate

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-interpolation.json"
METHODS = ("linear", "previous", "next")


class InterpolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_fixture_evaluation_and_query_order(self):
        c = self.data
        for method in METHODS:
            self.assertEqual(evaluate(iter(c["points"]), queries=iter(c["queries"]),
                             method=method, outside="null", missing="null"),
                             tuple(c["evaluations"][method]))

    def test_fixture_area_methods_and_clipped_segments(self):
        for case in self.data["areas"]:
            c = dict(case)
            expected = c.pop("area")
            result = integrate(self.data["points"], **c, missing="raise")
            self.assertEqual(result.area, expected)
            self.assertTrue(result.complete)
            self.assertEqual(result.supported_segments, (0, 1))
            self.assertEqual(result.missing_segments, ())

    def test_linear_independent_antiderivative_oracle(self):
        # Known y=m*x+b, evaluated/integrated via Decimal polynomial, not trapezoids.
        for slope, intercept in [(2, -3), (-4, 5), (0, 0), (0, -2)]:
            xs = [-3, -1, 2, 6]
            points = [(x, slope*x + intercept) for x in xs]
            queries = [-3, -2, -0.5, 0, 1.5, 2, 4, 6]
            actual = evaluate(points, queries=queries, method="linear", outside="raise", missing="raise")
            expected = tuple(float(Decimal(slope)*Decimal(str(q)) + Decimal(intercept)) for q in queries)
            self.assertEqual(actual, expected)
            for lo, hi in [(-3, 6), (-2.5, 1.5), (-1, 2), (2, 2)]:
                a, b = Decimal(str(lo)), Decimal(str(hi))
                expected = float(Decimal(slope)*(b*b-a*a)/2 + Decimal(intercept)*(b-a))
                self.assertEqual(integrate(points, start=lo, stop=hi, method="linear", missing="raise").area,
                                 expected)

    def test_rectangle_oracle_and_step_direction(self):
        points = [(0, -2), (1, 5), (4, 0)]
        self.assertEqual(evaluate(points, queries=[0, 0.5, 1, 2, 4], method="previous",
                         outside="raise", missing="raise"), (-2, -2, 5, 5, 0))
        self.assertEqual(evaluate(points, queries=[0, 0.5, 1, 2, 4], method="next",
                         outside="raise", missing="raise"), (-2, 5, 5, 0, 0))
        self.assertEqual(integrate(points, start=0, stop=4, method="previous", missing="raise").area,
                         -2*1 + 5*3)
        self.assertEqual(integrate(points, start=0, stop=4, method="next", missing="raise").area,
                         5*1 + 0*3)
        # Null at a single boundary has zero measure for the step's other side.
        self.assertEqual(integrate([(0, 2), (1, None)], start=0, stop=1,
                         method="previous", missing="raise").area, 2)
        self.assertEqual(integrate([(0, None), (1, 2)], start=0, stop=1,
                         method="next", missing="raise").area, 2)

    def test_missing_evaluation_and_exact_null_knots(self):
        c = self.data
        for method in METHODS:
            self.assertEqual(evaluate(c["missing_points"], queries=c["missing_queries"], method=method,
                             outside="raise", missing="null"), tuple(c["missing_evaluations"][method]))
            with self.assertRaisesRegex(ValueError, r"^missing_support\b"):
                evaluate(c["missing_points"], queries=[2], method=method, outside="raise", missing="raise")
        self.assertEqual(evaluate([(0, 0), (1, None), (2, 4)], queries=[0, 2], method="linear",
                         outside="raise", missing="raise"), (0, 4))
        self.assertEqual(evaluate([(0, 0), (1, None), (2, 4)], queries=[0.5, 1.5], method="linear",
                         outside="raise", missing="null"), (None, None))

    def test_missing_area_explicit_support_and_no_bridge(self):
        c = self.data
        for case in c["partial_areas"]:
            options = dict(start=0, stop=4, method=case["method"])
            result = integrate(c["missing_points"], **options, missing="omit")
            self.assertEqual(result.area, case["area"])
            self.assertFalse(result.complete)
            self.assertEqual(result.supported_segments, tuple(case["supported"]))
            self.assertEqual(result.missing_segments, tuple(case["missing"]))
            propagated = integrate(c["missing_points"], **options, missing="propagate")
            self.assertIsNone(propagated.area)
            self.assertFalse(propagated.complete)
            self.assertEqual(propagated.supported_segments, result.supported_segments)
            self.assertEqual(propagated.missing_segments, result.missing_segments)
            with self.assertRaisesRegex(ValueError, r"^missing_support\b"):
                integrate(c["missing_points"], **options, missing="raise")
        for method in METHODS:
            result = integrate([(0, None), (1, None)], start=0, stop=1, method=method, missing="omit")
            self.assertIsNone(result.area)
            self.assertEqual(result.supported_segments, ())
        # Missing support outside the integration interval is irrelevant.
        result = integrate(c["missing_points"], start=3, stop=4, method="linear", missing="raise")
        self.assertEqual(result.area, 2)
        self.assertEqual(result.supported_segments, (3,))
        # A measured zero contributes a supported zero area.
        result = integrate([(0, 0), (1, 0)], start=0, stop=1, method="linear", missing="omit")
        self.assertEqual((result.area, result.complete, result.supported_segments), (0, True, (0,)))

    def test_singleton_and_zero_width_interval(self):
        for method in METHODS:
            self.assertEqual(evaluate([(2, 0)], queries=[2, 3], method=method,
                             outside="null", missing="raise"), (0, None))
            result = integrate([(2, None)], start=2, stop=2, method=method, missing="raise")
            self.assertEqual((result.area, result.complete, result.supported_segments, result.missing_segments),
                             (0, True, (), ()))
            self.assertEqual(evaluate([(0, None)], queries=[], method=method,
                             outside="raise", missing="raise"), ())

    def test_extreme_axes_cancellation_and_exact_integer_queries(self):
        points = [(-1e308, -1), (1e308, 1)]
        self.assertEqual(evaluate(points, queries=[0], method="linear", outside="raise", missing="raise"), (0,))
        self.assertEqual(integrate(points, start=-1e308, stop=1e308, method="linear", missing="raise").area, 0)
        self.assertEqual(integrate([(-1e308, 1e-308), (1e308, 1e-308)], start=-1e308, stop=1e308,
                         method="linear", missing="raise").area, 1.9999999999999998)
        self.assertEqual(evaluate([(0, -1e308), (1, 1e308)], queries=[0.5], method="linear",
                         outside="raise", missing="raise"), (0,))
        self.assertEqual(integrate([(0, 1e308), (2, -1e308), (4, 0)], start=0, stop=4,
                         method="previous", missing="raise").area, 0)
        big = 10**16
        self.assertEqual(evaluate([(big, 0), (big+1, 2), (big+2, 4)], queries=[big+1],
                         method="linear", outside="raise", missing="raise"), (2,))
        self.assertEqual(integrate([(big, 0), (big+1, 2)], start=big, stop=big+1,
                         method="linear", missing="raise").area, 1)
        for method in METHODS:
            with self.assertRaisesRegex(ValueError, r"^result_out_of_range\b"):
                integrate([(0, 1e308), (2, 1e308)], start=0, stop=2, method=method, missing="raise")

    def test_axis_and_number_validation(self):
        for points in ([], [(1, 1), (0, 0)], [(0, 1), (0, 2)], [(0, 1), (0.0, None)]):
            for call in [lambda: evaluate(points, queries=[], method="linear", outside="null", missing="null"),
                         lambda: integrate(points, start=0, stop=0, method="linear", missing="omit")]:
                with self.assertRaises(ValueError):
                    call()
        for bad in (True, "1", math.nan, math.inf, -math.inf, 10**1000, object()):
            for call in [lambda: evaluate([(bad, 1)], queries=[], method="linear", outside="null", missing="null"),
                         lambda: evaluate([(0, bad)], queries=[], method="linear", outside="null", missing="null"),
                         lambda: evaluate([(0, 1)], queries=[bad], method="linear", outside="null", missing="null"),
                         lambda: integrate([(0, 1), (1, 2)], start=bad, stop=1, method="linear", missing="omit")]:
                with self.assertRaisesRegex(ValueError, r"^invalid_number\b"):
                    call()
        for call in [lambda: evaluate([(None, 0)], queries=[], method="linear", outside="null", missing="null"),
                     lambda: evaluate([(0, 1)], queries=[None], method="linear", outside="null", missing="null")]:
            with self.assertRaisesRegex(ValueError, r"^invalid_number\b"):
                call()

    def test_domain_options_and_immutability(self):
        points = [(0, 0), (1, 1)]
        for query in (-1, 2):
            with self.assertRaisesRegex(ValueError, r"^query_outside_domain\b"):
                evaluate(points, queries=[query], method="previous", outside="raise", missing="null")
        for start, stop, error in [(-1, 0, "interval_outside_domain"), (0, 2, "interval_outside_domain"),
                                   (2, 2, "interval_outside_domain"), (1, 0, "reversed_interval")]:
            with self.assertRaisesRegex(ValueError, "^" + error + r"\b"):
                integrate(points, start=start, stop=stop, method="linear", missing="omit")
        for change in (dict(method="cubic"), dict(outside="extrapolate"), dict(missing="bridge")):
            with self.assertRaises(ValueError):
                evaluate(points, queries=[], **(dict(method="linear", outside="null", missing="null") | change))
        for change in (dict(method="cubic"), dict(missing="zero")):
            with self.assertRaises(ValueError):
                integrate(points, start=0, stop=1, **(dict(method="linear", missing="raise") | change))
        self.assertEqual(points, [(0, 0), (1, 1)])


if __name__ == "__main__":
    unittest.main()
