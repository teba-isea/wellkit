import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from wellkit._kernels.patterns.aggregation import (
    AggregationError, PatternKey, Selection, MonthlyContribution,
    monthly_sum, monthly_average,
)
from wellkit._kernels.patterns.allocation import Membership, CompletionVolume, allocate_monthly

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-aggregation.json"
JAN = date(2024, 1, 1)
A = PatternKey("S", "A")
select_pattern, union = Selection.of_pattern, Selection.union
intersect, filter_completions = Selection.intersect, Selection.restrict


class PatternAggregationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.rows = [MonthlyContribution(date.fromisoformat(m), PatternKey(s, p), c, r, v)
                     for m, s, p, c, r, v in self.data["contributions"]]
        self.selections = [select_pattern(PatternKey(s, p), ids)
                           for s, p, ids in self.data["patterns"]]
        self.selection = union(union(*self.selections[:2]), self.selections[2])

    def assertCode(self, code, function, *args, **kwargs):
        with self.assertRaises(AggregationError) as context:
            function(*args, **kwargs)
        self.assertEqual(context.exception.code, code)

    def test_fixture_through_public_entry_points(self):
        operations = [(monthly_sum, {}, 3),
                      (monthly_average, {"zero_policy": "include"}, 4),
                      (monthly_average, {"zero_policy": "exclude"}, 5)]
        for operation, kwargs, column in operations:
            rows = operation(reversed(self.rows), self.selection, unit=self.data["unit"], **kwargs)
            self.assertEqual(len(rows), len(self.data["expected"]))
            for row, expected in zip(rows, self.data["expected"]):
                self.assertEqual((row.month.isoformat(), row.pattern.set_id, row.pattern.pattern_id),
                                 tuple(expected[:3]))
                self.assertEqual(row.unit, "m3")
                value = expected[column]
                if value is None:
                    self.assertIsNone(row.value)
                else:
                    self.assertTrue(math.isclose(row.value, value, rel_tol=1e-12, abs_tol=1e-12))
                known, missing, zeros = expected[6:]
                self.assertEqual(row.valid_contributions, known - (zeros if column == 5 else 0))
                self.assertEqual((row.missing_contributions, row.zero_contributions), (missing, zeros))
            self.assertEqual(rows, operation(self.rows, self.selection, unit="m3", **kwargs))

    def test_set_laws_and_explicit_precedence(self):
        a, b, c = self.selections
        self.assertEqual(union(union(a, b), c), union(a, union(b, c)))
        self.assertEqual(union(a, a), a)
        self.assertEqual(intersect(a, a), a)
        self.assertEqual(intersect(a, b), Selection(()))
        # Different trees express different operations without implicit precedence.
        self.assertNotEqual(intersect(union(a, b), b), union(a, intersect(b, b)))
        filtered = filter_completions(union(a, b), ["C2"])
        self.assertEqual(filtered, select_pattern(A, ["C2"]))
        self.assertEqual(filter_completions(a, ["C1", "C2"]), a)
        self.assertEqual(monthly_sum(self.rows, filter_completions(a, []), unit="m3"), ())
        # No resurrection of C1 in A from C1 selected in B.
        selection = union(filter_completions(a, ["C2"]), b)
        rows = monthly_sum(self.rows[:5], selection, unit="m3")
        self.assertEqual([r.value for r in rows], [-4, 3])

    def test_no_double_count_and_fully_qualified_identity(self):
        overlap = union(self.selection, self.selection)
        self.assertEqual(monthly_sum(self.rows, overlap, unit="m3"),
                         monthly_sum(self.rows, self.selection, unit="m3"))
        self.assertCode("duplicate_contribution", monthly_sum, self.rows + self.rows[:1],
                        overlap, unit="m3")
        # Duplicates rejected globally, even if no selected completion matches.
        self.assertCode("duplicate_contribution", monthly_sum, self.rows[:1] * 2,
                        Selection(()), unit="m3")
        # Same record ID may occur in separate patterns, sets, months or completions.
        self.assertEqual(len(monthly_sum(self.rows, overlap, unit="m3")), 6)

    def test_allocation_entry_point_integration(self):
        allocated = allocate_monthly([CompletionVolume(JAN, "C1", 100, 200)],
                                     [Membership("C1", "A", JAN, None, .25, .2)], volume_unit="m3")
        for variable, expected in [("production", 25), ("injection", 40)]:
            contributions = [MonthlyContribution(r.month, A, r.completion_id, "monthly",
                                                  getattr(r, variable)) for r in allocated]
            row, = monthly_sum(contributions, self.selections[0], unit="m3")
            self.assertEqual(row.value, expected)

    def test_invalid_inputs_and_scope(self):
        for value in (True, "1", float("nan"), float("inf"), 10**1000):
            self.assertCode("invalid_number", MonthlyContribution, JAN, A, "C", "r", value)
        for month in ("2024-01-01", datetime(2024, 1, 1), date(2024, 1, 2)):
            self.assertCode("invalid_month", MonthlyContribution, month, A, "C", "r", 1)
        for value in ("", " ", None):
            self.assertCode("invalid_identity", PatternKey, value, "A")
        self.assertCode("invalid_selection", select_pattern, A, "C1")
        self.assertCode("invalid_selection", monthly_sum, [], {}, unit="m3")
        self.assertCode("invalid_record", monthly_sum, [{}], self.selection, unit="m3")
        self.assertCode("invalid_identity", monthly_sum, [], self.selection, unit="")
        self.assertCode("invalid_zero_policy", monthly_average, [], self.selection,
                        unit="m3", zero_policy="skip")
        self.assertCode("selection_scope", Selection,
                        tuple((PatternKey("S", str(i)), {"C"}) for i in range(6)))
        self.assertEqual(monthly_average([], self.selection, unit="m3", zero_policy="exclude"), ())

    def test_five_patterns_and_immutable_snapshot(self):
        completions = ["C1"]
        selections = [select_pattern(PatternKey(str(i), "A"), completions) for i in range(5)]
        completions.append("C2")
        selection = Selection(())
        for item in selections:
            selection = union(selection, item)
        rows = [MonthlyContribution(JAN, PatternKey(str(i), "A"), "C1", "r", i)
                for i in range(5)]
        self.assertEqual([r.value for r in monthly_sum(rows, selection, unit="bbl")],
                         list(range(5)))
        self.assertTrue(all(ids == ("C1",) for _, ids in selection.members))

    def test_overflow_and_finite_large_average(self):
        rows = [MonthlyContribution(JAN, A, "C1", str(i), 1e308) for i in range(2)]
        self.assertCode("nonfinite_result", monthly_sum, rows, self.selection, unit="m3")
        row, = monthly_average(rows, self.selection, unit="m3", zero_policy="include")
        self.assertEqual(row.value, 1e308)
        tiny = [MonthlyContribution(JAN, A, "C1", str(i), 5e-324) for i in range(2)]
        row, = monthly_average(tiny, self.selection, unit="m3", zero_policy="include")
        self.assertEqual(row.value, 5e-324)


if __name__ == "__main__":
    unittest.main()
