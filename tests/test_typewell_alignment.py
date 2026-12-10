import json
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.typewell.alignment import AlignmentError, MonthlyValue, align

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/typewell-alignment.json"


def observations(rows):
    return [MonthlyValue(r["completion_id"], date.fromisoformat(r["month"]), r["value"])
            for r in rows]


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.rows = [MonthlyValue("A", date(2024, 2, 1), 8)]

    def assertCode(self, code, rows=None, **kwargs):
        with self.assertRaises(AlignmentError) as caught:
            align(self.rows if rows is None else rows, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_interoperable_fixture(self):
        data = json.loads(FIXTURE.read_text())
        obs = observations(data["observations"])
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                events = ({k: date.fromisoformat(v) for k, v in case["events"].items()}
                          if "events" in case else None)
                rows = align(obs, mode=case["mode"], events=events, factors=data["factors"])
                self.assertEqual([[r.completion_id, r.month.isoformat()] for r in rows], data["expected_order"])
                self.assertEqual([r.anchor.isoformat() for r in rows], case["expected_anchors"])
                self.assertEqual([r.offset_months for r in rows], case["expected_offsets"])
                self.assertEqual([r.value for r in rows], data["expected_values"])
                self.assertEqual([r.normalized_value for r in rows], data["expected_normalized_values"])
                self.assertEqual([r.factor for r in rows], [2, 2, 2, 2, 4, 4])
                self.assertEqual(rows, align(reversed(obs), mode=case["mode"], events=events, factors=data["factors"]))
        for case in data["rejections"]:
            with self.subTest(case=case["id"]):
                self.assertCode(case["expected_error"], observations(case["observations"]))

    def test_all_null_and_zero(self):
        null = [MonthlyValue("A", date(2024, 2, 1), None)]
        for mode in ("first_valid", "peak"):
            self.assertCode("no_valid_observation", null, mode=mode)
        rows = align(null, mode="event", events={"A": date(2024, 3, 1)})
        self.assertIsNone(rows[0].normalized_value)
        self.assertEqual(rows[0].offset_months, -1)
        zero = [MonthlyValue("A", date(2024, 2, 1), 0)]
        self.assertEqual(align(zero, mode="peak")[0].normalized_value, 0)

    def test_default_factor_and_no_mutation(self):
        copy = self.rows[:]
        rows = align(iter(self.rows))
        self.assertEqual(rows[0].normalized_value, 8)
        self.assertEqual(rows[0].factor, 1)
        self.assertEqual(copy, self.rows)

    def test_value_rejections(self):
        for value in (-1, float("nan"), float("inf"), -float("inf"), True, "2", 10**1000):
            with self.subTest(value_type=type(value)):
                self.assertCode("invalid_value", [MonthlyValue("A", date(2024, 1, 1), value)])

    def test_factor_rejections(self):
        for factor in (0, -1, None, True, "2", float("nan"), float("inf"), 10**1000):
            with self.subTest(factor=factor):
                self.assertCode("invalid_factor", factors={"A": factor})
        for factors in ({}, {"A": 2, "B": 3}, [], 2):
            self.assertCode("factor_keys", factors=factors)
        self.assertCode("normalization_overflow", [MonthlyValue("A", date(2024, 1, 1), 1e308)], factors={"A": 1e-308})

    def test_event_rejections(self):
        for events in (None, {}, {"B": date(2024, 1, 1)}, {"A": date(2024, 1, 1), "B": date(2024, 1, 1)}):
            self.assertCode("event_keys", mode="event", events=events)
        self.assertCode("unexpected_events", events={})
        self.assertCode("invalid_month", mode="event", events={"A": date(2024, 1, 2)})
        self.assertCode("invalid_mode", mode="unknown")

    def test_invalid_observations(self):
        for month in (None, "2024-01-01", datetime(2024, 1, 1), date(2024, 2, 29)):
            self.assertCode("invalid_month", [MonthlyValue("A", month, 1)])
        for completion_id in (None, "", " ", 1):
            self.assertCode("invalid_completion", [MonthlyValue(completion_id, date(2024, 1, 1), 1)])
        self.assertCode("invalid_observation", [None])
        self.assertCode("duplicate_month", self.rows + self.rows)

    def test_calendar_span_boundaries(self):
        obs = [MonthlyValue("A", date(9999, 12, 1), 1), MonthlyValue("A", date(1, 1, 1), 0)]
        rows = align(obs)
        self.assertEqual([r.offset_months for r in rows], [0, 119987])
        # February 2024 is a full leap-year month, without a day-count conversion.
        self.assertEqual(align(self.rows)[0].value, 8)

    def test_binary_float_scaling(self):
        row = align(self.rows, factors={"A": 3})[0]
        self.assertAlmostEqual(row.normalized_value, 8 / 3, places=14)


if __name__ == "__main__":
    unittest.main()
