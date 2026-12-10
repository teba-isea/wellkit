"""Public API verification with independent small-case arithmetic oracles."""
from datetime import date, datetime
from fractions import Fraction
from itertools import permutations
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.series.comparison import combine_columns, observation_change, pearson
from petro_methods._kernels.series.selection import select_dates, select_positions

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-comparison.json"
D = date.fromisoformat


def oracle_pearson(xs, ys):
    # Raw-moment identity, unlike implementation's centered cross-products.
    n = len(xs)
    numerator = n * sum(x*y for x, y in zip(xs, ys)) - sum(xs)*sum(ys)
    denominator = math.sqrt((n*sum(x*x for x in xs)-sum(xs)**2) *
                            (n*sum(y*y for y in ys)-sum(ys)**2))
    return numerator / denominator


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_pearson_fixture(self):
        for c in self.data["pearson"]:
            result = pearson(iter(c["left"]), iter(c["right"]), min_pairs=2)
            self.assertEqual(result.keys, tuple(c["keys"]))
            self.assertEqual(result.count, len(c["keys"]))
            self.assertEqual(result.coefficient, c["coefficient"])
            self.assertEqual(result.status, c["status"])

    def test_small_oracle_and_key_alignment(self):
        xs, ys = [0, 2, 5, -1], [1, 7, 3, -2]
        left, right = list(zip("abcd", xs)), list(zip("abcd", ys))
        expected = oracle_pearson(xs, ys)
        for shuffled in permutations(right):
            result = pearson(left, shuffled, min_pairs=4)
            self.assertAlmostEqual(result.coefficient, expected, places=15)
            self.assertEqual(result.keys, tuple("abcd"))
        reverse = pearson(right, left, min_pairs=4)
        self.assertAlmostEqual(reverse.coefficient, expected, places=15)
        self.assertEqual(pearson([(1, 0), (2, 1)], [("1", 0), ("2", 1)], min_pairs=2).count, 0)
        at = D("2024-01-01")
        self.assertEqual(pearson([(at, 0)], [(at, 0)], min_pairs=2).count, 1)

    def test_nonidentifiable_and_incomplete_pairs(self):
        for left, right, status in [([0, 1], [0, 0], "constant_right"),
                                     ([0, 0], [2, 2], "constant_both")]:
            result = pearson(list(enumerate(left)), list(enumerate(right)), min_pairs=2)
            self.assertEqual(result.status, status)
            self.assertIsNone(result.coefficient)
        result = pearson([("a", 0), ("b", None), ("c", 4), ("d", 7)],
                         [("a", 0), ("b", 2), ("c", None)], min_pairs=2)
        self.assertEqual(result.keys, ("a",))
        self.assertEqual(result.status, "insufficient_pairs")
        self.assertEqual(pearson([], [], min_pairs=2).keys, ())
        self.assertEqual(pearson([(1, 0), (2, 1)], [(1, 0), (2, 1)], min_pairs=3).status,
                         "insufficient_pairs")

    def test_column_fixture_and_oracle(self):
        c = self.data
        for operation in ("sum", "mean"):
            result = combine_columns(iter(c["rows"]), columns=iter(c["columns"]),
                       operation=operation, null_policy="omit", min_points=1)
            self.assertEqual(result, tuple(c[operation]))
            for row, actual in zip(c["rows"], result):
                values = [Fraction(row[k]) for k in c["columns"] if row[k] is not None]
                expected = None if not values else float(sum(values) / (len(values) if operation == "mean" else 1))
                self.assertEqual(actual, expected)
        self.assertEqual(combine_columns(c["rows"], columns=c["columns"], operation="sum",
                         null_policy="propagate", min_points=1), tuple(c["propagate_sum"]))
        self.assertEqual(combine_columns(c["rows"], columns=["water", "oil"], operation="sum",
                         null_policy="omit", min_points=2), (6, None, None, -2))
        self.assertEqual(combine_columns([], columns=["x"], operation="sum",
                         null_policy="omit", min_points=1), ())
        self.assertEqual(combine_columns([{"x": 0, "extra": object()}], columns=["x"],
                         operation="sum", null_policy="omit", min_points=1), (0,))

    def test_change_fixture_and_independent_decimal_oracle(self):
        from decimal import Decimal
        for c in self.data["changes"]:
            result = observation_change(base=c["base"], current=c["current"])
            self.assertEqual((result.absolute, result.percentage, result.status),
                             (c["absolute"], c["percentage"], c["status"]))
        for base, current in [(3, 7), (-3, -7), (2.5, 3.75), (-2.5, 0)]:
            result = observation_change(base=base, current=current)
            difference = Decimal(str(current)) - Decimal(str(base))
            self.assertEqual(result.absolute, float(difference))
            self.assertEqual(result.percentage, float(difference / Decimal(str(base)) * 100))
        self.assertEqual(observation_change(base=5, current=None).status, "missing")

    def test_extreme_magnitudes_and_exact_integers(self):
        for scale in (1e308, 1e-300):
            result = pearson([(0, -scale), (1, 0), (2, scale)],
                             [(2, -scale), (0, scale), (1, 0)], min_pairs=3)
            self.assertEqual(result.coefficient, -1)
        huge = 10**16
        self.assertEqual(pearson(list(enumerate([huge, huge+1, huge+2])),
                         list(enumerate([0, 1, 2])), min_pairs=3).coefficient, 1)
        self.assertEqual(combine_columns([dict(a=1e308, b=1, c=-1e308)], columns=["a", "b", "c"],
                         operation="sum", null_policy="omit", min_points=1), (1,))
        self.assertEqual(combine_columns([dict(a=1e308, b=1e308)], columns=["a", "b"],
                         operation="mean", null_policy="omit", min_points=1), (1e308,))
        self.assertEqual(observation_change(base=huge, current=huge+1).absolute, 1)
        self.assertEqual(observation_change(base=1e308, current=0).percentage, -100)
        for call in [lambda: observation_change(base=-1e308, current=1e308),
                     lambda: observation_change(base=1e-300, current=1e308),
                     lambda: combine_columns([dict(a=1e308, b=1e308)], columns=["a", "b"],
                              operation="sum", null_policy="omit", min_points=1)]:
            with self.assertRaisesRegex(ValueError, "^result_out_of_range$"):
                call()

    def test_pearson_validation(self):
        for rows in [[(True, 1)], [(None, 1)], [(datetime(2024, 1, 1), 1)], [(" ", 1)],
                     [("a", None), ("a", 2)]]:
            for left, right in [(rows, []), ([], rows)]:
                with self.assertRaises(ValueError):
                    pearson(left, right, min_pairs=2)
        for minimum in (0, 1, True, 2.0):
            with self.assertRaisesRegex(ValueError, "invalid_min_pairs"):
                pearson([], [], min_pairs=minimum)

    def test_numeric_validation_including_unmatched_rows(self):
        for bad in (True, "1", math.nan, math.inf, -math.inf, 10**1000, object()):
            for call in [lambda: pearson([("unmatched", bad)], [], min_pairs=2),
                         lambda: combine_columns([{"a": bad}], columns=["a"], operation="sum",
                                  null_policy="omit", min_points=2),
                         lambda: observation_change(base=None, current=bad),
                         lambda: observation_change(base=bad, current=None),
                         lambda: select_positions([(date.min, bad)], positions=[], missing="null")]:
                with self.assertRaisesRegex(ValueError, "^invalid_value$"):
                    call()

    def test_column_validation(self):
        options = dict(columns=["a"], operation="sum", null_policy="omit", min_points=1)
        for changed in (dict(columns=[]), dict(columns="ab"), dict(columns=["a", "a"]), dict(columns=[True]),
                        dict(columns=[""]), dict(operation="median"), dict(null_policy="zero"),
                        dict(min_points=0), dict(min_points=True)):
            with self.assertRaises(ValueError):
                combine_columns([], **(options | changed))
        for rows, error in [([{}], "missing_column"), ([[1]], "mapping_required")]:
            with self.assertRaisesRegex(ValueError, error):
                combine_columns(rows, **options)


class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())
        cls.rows = [(D(at), value) for at, value in cls.data["observations"]]

    def test_fixture_positions_and_dates(self):
        c = self.data
        expected = tuple(None if r is None else (D(r[0]), r[1]) for r in c["selected_positions"])
        self.assertEqual(select_positions(iter(self.rows), positions=iter(c["positions"]), missing="null"), expected)
        expected = tuple(tuple((D(at), v) for at, v in group) for group in c["selected_dates"])
        self.assertEqual(select_dates(iter(self.rows), dates=map(D, c["dates"]),
                         duplicates="all", missing="empty"), expected)

    def test_duplicate_policies_and_missing(self):
        at = D("2024-01-03")
        for policy, expected in [("first", ((at, None),)), ("last", ((at, 4),))]:
            self.assertEqual(select_dates(self.rows, dates=[at], duplicates=policy, missing="raise"), (expected,))
        with self.assertRaisesRegex(ValueError, "duplicate_date"):
            select_dates(self.rows, dates=[at], duplicates="raise", missing="raise")
        # An unqueried duplicate date does not reject an unambiguous query.
        self.assertEqual(select_dates(self.rows, dates=[self.rows[0][0]], duplicates="raise",
                         missing="raise"), ((self.rows[0],),))
        for call, error in [(lambda: select_positions(self.rows, positions=[4], missing="raise"), "position_absent"),
                            (lambda: select_dates(self.rows, dates=[date.min], duplicates="all", missing="raise"), "date_absent")]:
            with self.assertRaisesRegex(ValueError, error):
                call()
        self.assertEqual(select_positions(self.rows, positions=[1, 4], missing="null"), (self.rows[1], None))
        self.assertEqual(select_positions([], positions=[], missing="raise"), ())
        self.assertEqual(select_dates([], dates=[date.min], duplicates="all", missing="empty"), ((),))

    def test_selection_to_change_public_entry_points(self):
        base, current = select_positions(self.rows, positions=[0, 3], missing="raise")
        result = observation_change(base=base[1], current=current[1])
        self.assertEqual((result.absolute, result.percentage, result.status), (-2, None, "zero_base"))
        selected, = select_dates(self.rows, dates=[D("2024-01-03")],
                                 duplicates="last", missing="raise")
        result = observation_change(base=selected[0][1], current=current[1])
        self.assertEqual((result.absolute, result.percentage), (-6, -150))

    def test_selection_validation_and_immutability(self):
        for position in (-1, True, 0.0, "0"):
            with self.assertRaisesRegex(ValueError, "invalid_position"):
                select_positions(self.rows, positions=[position], missing="null")
        for at in ("2024-01-01", datetime(2024, 1, 1), None):
            with self.assertRaisesRegex(ValueError, "date_required"):
                select_dates(self.rows, dates=[at], duplicates="all", missing="empty")
            with self.assertRaisesRegex(ValueError, "date_required"):
                select_positions([(at, 1)], positions=[], missing="null")
        for call in [lambda: select_positions(self.rows, positions=[], missing="fill"),
                     lambda: select_dates(self.rows, dates=[], duplicates="any", missing="empty"),
                     lambda: select_dates(self.rows, dates=[], duplicates="all", missing="fill"),
                     lambda: select_positions(list(reversed(self.rows)), positions=[], missing="null")]:
            with self.assertRaises(ValueError):
                call()
        self.assertEqual(self.rows, [(D(at), v) for at, v in self.data["observations"]])


if __name__ == "__main__":
    unittest.main()
