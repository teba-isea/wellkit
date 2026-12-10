"""Public API checks with portable synthetic expectations, also usable installed."""
import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.series.calendar import Period
from petro_methods._kernels.series.reductions import (
    cumulative_reduce, moving_reduce, reduce_periods, reduce_values,
)

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-reductions.json"
D = date.fromisoformat
OPTIONS = dict(min_points=1, null_policy="omit")


class ReductionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_moving_fixture(self):
        c = self.data
        for operation, expected in c["moving"].items():
            self.assertEqual(moving_reduce(iter(c["values"]), windows=iter(c["windows"]),
                                           operation=operation, **OPTIONS), tuple(expected))
        self.assertEqual(moving_reduce(c["values"], windows=c["windows"], operation="sum",
                         min_points=1, null_policy="propagate"), tuple(c["propagating_sum"]))

    def test_period_fixture_all_reductions(self):
        c = self.data
        periods = [Period(D(a), D(b)) for a, b in c["periods"]]
        rows = [(D(at), value) for at, value in c["observations"]]
        for operation, expected in c["period_results"].items():
            results = reduce_periods(iter(rows), periods=iter(periods), operation=operation, **OPTIONS)
            self.assertEqual([r.value for r in results], expected)
            self.assertEqual([r.count for r in results], [2, 0, 2])
            self.assertEqual([r.period for r in results], periods)
        self.assertEqual(rows, [(D(at), value) for at, value in c["observations"]])

    def test_cumulative_fixture_and_explicit_reset(self):
        c = self.data
        for operation in ("sum", "mean"):
            self.assertEqual(cumulative_reduce(c["values"], reset_before=c["reset_before"],
                             operation=operation, **OPTIONS), tuple(c["cumulative_" + operation]))
        self.assertEqual(cumulative_reduce([1, None, 3, 4], reset_before=[3], operation="sum",
                         min_points=1, null_policy="propagate"), (1, None, None, 4))
        self.assertEqual(cumulative_reduce([1, 2, 3], reset_before=[], operation="sum",
                         min_points=2, null_policy="omit"), (None, 3, 6))
        self.assertEqual(cumulative_reduce([1, 2], reset_before=[0, 1], operation="sum", **OPTIONS), (1, 2))

    def test_dispersion_fixture(self):
        for case in self.data["dispersion"]:
            c = dict(case)
            expected = c.pop("expected")
            values = c.pop("values")
            self.assertEqual(reduce_values(values, **c, **OPTIONS), expected)

    def test_dispersion_in_periods_and_prefixes(self):
        p = Period(D("2024-01-01"), D("2024-02-01"))
        options = dict(operation="variance", normalization="sample", center="mean", **OPTIONS)
        self.assertEqual(cumulative_reduce([0, 2, 4, 10], reset_before=[3], **options),
                         (None, 2, 4, None))
        self.assertEqual(reduce_periods([(p.start, 0), (p.start, 2)], periods=[p], **options)[0].value, 2)

    def test_missing_zero_and_minimum(self):
        for operation in ("sum", "mean", "min", "max", "first", "last"):
            for values in ([], [None], [None, None]):
                self.assertIsNone(reduce_values(values, operation=operation, **OPTIONS))
            self.assertEqual(reduce_values([None, 0, None], operation=operation, **OPTIONS), 0)
            self.assertIsNone(reduce_values([None, 0], operation=operation,
                              min_points=2, null_policy="omit"))
            self.assertIsNone(reduce_values([None, 0], operation=operation,
                              min_points=1, null_policy="propagate"))
        for operation in ("variance", "stddev"):
            for normalization, expected in (("sample", None), ("population", 0)):
                self.assertEqual(reduce_values([7], operation=operation, normalization=normalization,
                                 center="mean", **OPTIONS), expected)
        self.assertEqual(reduce_values([5, 0, 5], operation="first", **OPTIONS), 5)
        self.assertEqual(reduce_values([5, 0, 5], operation="last", **OPTIONS), 5)

    def test_large_numbers_cancellation_and_small_scales(self):
        self.assertEqual(reduce_values([1e308, 1, -1e308], operation="sum", **OPTIONS), 1)
        self.assertEqual(reduce_values([1e308, 1e308], operation="mean", **OPTIONS), 1e308)
        self.assertEqual(reduce_values([10**16, 10**16 + 1, 10**16 + 2], operation="variance",
                         normalization="sample", center="mean", **OPTIONS), 1)
        for scale in (1e308, 1e-300):
            self.assertEqual(reduce_values([-scale, scale], operation="stddev",
                             normalization="population", center="mean", **OPTIONS), scale)
        self.assertEqual(reduce_values([-1e308, 1e308], operation="absolute_deviation",
                         normalization="population", center="median", **OPTIONS), 1e308)
        for values, options in [([1e308, 1e308], dict(operation="sum")),
                                ([-1e308, 1e308], dict(operation="variance",
                                 normalization="population", center="mean"))]:
            with self.assertRaisesRegex(ValueError, "^result_out_of_range$"):
                reduce_values(values, **options, **OPTIONS)

    def test_invalid_values_and_options(self):
        for value in (True, "1", float("nan"), math.inf, -math.inf, 10**1000, object()):
            with self.subTest(value=str(value)[:20]), self.assertRaisesRegex(ValueError, "invalid_value"):
                reduce_values([None, value], operation="sum", **OPTIONS)
        for changed in (dict(operation="median"), dict(min_points=0), dict(min_points=True),
                        dict(min_points=1.5), dict(null_policy="fill"), dict(center="mean"),
                        dict(operation="variance"), dict(operation="stddev", normalization="sample"),
                        dict(operation="variance", normalization="sample", center="median"),
                        dict(operation="absolute_deviation", normalization="sample", center="mean")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                reduce_values([], **(dict(operation="sum", **OPTIONS) | changed))

    def test_invalid_windows_resets_and_empty_inputs(self):
        for windows in ([(-1, 1)], [(0, 3)], [(True, 1)], [(1, 0)], [(1, 2), (0, 2)], [(0, 2), (1, 1)]):
            with self.subTest(windows=windows), self.assertRaises(ValueError):
                moving_reduce([1, 2], windows=windows, operation="sum", **OPTIONS)
        for resets in ([-1], [2], [True], [1, 0], [1, 1], [0.0]):
            with self.subTest(resets=resets), self.assertRaisesRegex(ValueError, "invalid_reset_indices"):
                cumulative_reduce([1, 2], reset_before=resets, operation="sum", **OPTIONS)
        self.assertEqual(moving_reduce([], windows=[(0, 0)], operation="sum", **OPTIONS), (None,))
        self.assertEqual(cumulative_reduce([], reset_before=[], operation="sum", **OPTIONS), ())
        self.assertEqual(reduce_periods([], periods=[], operation="sum", **OPTIONS), ())
        with self.assertRaisesRegex(ValueError, "invalid_moving_operation"):
            moving_reduce([], windows=[], operation="min", **OPTIONS)

    def test_calendar_order_boundaries_duplicates_and_coverage(self):
        a, b, c = D("2024-01-01"), D("2024-02-01"), D("2024-03-01")
        p, q = Period(a, b), Period(b, c)
        result = reduce_periods([(a, 7), (a, 2), (b, 9)], periods=[p, q], operation="last", **OPTIONS)
        self.assertEqual([r.value for r in result], [2, 9])
        for rows, periods in [([(b, 1), (a, 2)], [p, q]), ([(c, 1)], [p, q]),
                               ([(a, 1)], []), ([], [q, p]), ([], [p, p]),
                               ([(datetime(2024, 1, 1), 1)], [p]), ([("2024-01-01", 1)], [p])]:
            with self.subTest(rows=rows, periods=periods), self.assertRaises(ValueError):
                reduce_periods(rows, periods=periods, operation="sum", **OPTIONS)


if __name__ == "__main__":
    unittest.main()
