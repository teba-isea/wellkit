import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.allocation import (
    AllocationError, Membership, CompletionVolume, allocate_monthly, assign_monthly,
)

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-allocation.json"


def record(cls, raw):
    fields = dict(raw)
    for key in ("month", "start", "stop"):
        if fields.get(key) is not None:
            fields[key] = date.fromisoformat(fields[key])
    return cls(**fields)


class PatternAllocationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.memberships = [record(Membership, r) for r in self.data["memberships"]]
        self.observations = [record(CompletionVolume, r) for r in self.data["observations"]]

    def assertCode(self, code, function, *args, **kwargs):
        with self.assertRaises(AllocationError) as context:
            function(*args, **kwargs)
        self.assertEqual(context.exception.code, code)

    def test_interoperable_fixture_through_public_entry_point(self):
        rows = allocate_monthly(reversed(self.observations), reversed(self.memberships),
                                volume_unit=self.data["volume_unit"])
        self.assertEqual(len(rows), len(self.data["expected"]))
        for actual, expected in zip(rows, self.data["expected"]):
            self.assertEqual(actual.month.isoformat(), expected["month"])
            self.assertEqual(actual.completion_id, expected["completion_id"])
            self.assertEqual(actual.pattern_id, expected["pattern_id"])
            self.assertEqual(actual.volume_unit, "m3")
            for key in ("production", "injection"):
                if expected[key] is None:
                    self.assertIsNone(getattr(actual, key))
                else:
                    self.assertTrue(math.isclose(getattr(actual, key), expected[key],
                                                 rel_tol=1e-12, abs_tol=1e-12))

    def test_fixture_rejections(self):
        for case in self.data["rejections"]:
            cls = Membership if case["record"] == "membership" else CompletionVolume
            base = self.data["memberships" if cls is Membership else "observations"][0]
            with self.subTest(case=case["id"]):
                self.assertCode(case["code"], record, cls, base | case["patch"])

    def test_first_day_and_exclusive_stop_without_prorating(self):
        jan, feb, mar = [date(2024, m, 1) for m in (1, 2, 3)]
        a = Membership("C", "P", jan, feb, 1, 0)
        b = Membership("C", "P", feb, mar, 0.25, 0)
        rows = assign_monthly([mar, feb, jan], [b, a])
        self.assertEqual([(r.month, r.factor) for r in rows], [(jan, 1), (feb, .25)])
        self.assertEqual(assign_monthly([date(2023, 12, 1)], [a]), ())
        self.assertEqual(assign_monthly([], [a]), ())
        self.assertCode("duplicate_month", assign_monthly, [jan, jan], [a])
        self.assertCode("invalid_date", assign_monthly, [datetime(2024, 1, 1)], [a])

    def test_conflicts_even_outside_requested_months(self):
        a = Membership("C", "P", date(2024, 1, 1), None, .5, 0)
        b = Membership("C", "P", date(2024, 2, 15), None, .25, 0)
        for members in ([a, a], [b, a]):
            self.assertCode("overlapping_membership", assign_monthly, [], members)
        # Multiple explicit patterns are independent, with no normalization.
        c = Membership("C", "Q", a.start, None, 1, 0)
        rows = allocate_monthly([CompletionVolume(a.start, "C", 100, 100)], [a, c], volume_unit="bbl")
        self.assertEqual([r.production for r in rows], [50, 100])

    def test_missing_duplicate_and_invalid_records(self):
        obs = self.observations[0]
        self.assertCode("missing_membership", allocate_monthly, [obs], [], volume_unit="m3")
        self.assertCode("duplicate_observation", allocate_monthly, [obs, obs], self.memberships,
                        volume_unit="m3")
        self.assertCode("invalid_record", assign_monthly, [], [{}])
        self.assertCode("invalid_record", allocate_monthly, [{}], [], volume_unit="m3")
        self.assertCode("invalid_identity", allocate_monthly, [], [], volume_unit="")
        self.assertEqual(allocate_monthly([], [], volume_unit="m3"), ())

    def test_nonfinite_and_type_rejections(self):
        for value in (float("nan"), float("inf"), -float("inf"), True, "1", 10**1000):
            with self.subTest(value=str(value)[:30]):
                self.assertCode("invalid_number", CompletionVolume, date(2024, 1, 1), "C", value, 0)
                self.assertCode("invalid_number", Membership, "C", "P", date(2024, 1, 1),
                                None, .5, value)
        self.assertCode("invalid_date", Membership, "C", "P", "2024-01-01", None, 1, 0)

    def test_null_is_unknown_even_with_zero_operand(self):
        month = date(2024, 1, 1)
        for production, injection, factor, loss, expected in [
            (None, None, 0, 1, (None, None)),
            (100, 100, 0, None, (0, None)),
            (0, 0, None, 0, (None, None)),
            (100, 100, 1, 1, (100, 0)),
        ]:
            row, = allocate_monthly([CompletionVolume(month, "C", production, injection)],
                                    [Membership("C", "P", month, None, factor, loss)],
                                    volume_unit="m3")
            self.assertEqual((row.production, row.injection), expected)


if __name__ == "__main__":
    unittest.main()
