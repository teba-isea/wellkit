import json
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.series.calendar import (
    Period, difference_dates, elapsed_time, group_observations, shift_date,
    volume_to_daily_rate,
)

CASES = Path(__file__).resolve().parents[1] / "specs/cases/series-calendar.json"
D = date.fromisoformat


class CalendarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_fixture_group(self):
        case = self.data["group"]
        result = group_observations(
            ((D(at), value) for at, value in case["observations"]),
            periods=(Period(D(a), D(b)) for a, b in case["periods"]))
        self.assertEqual([[[at.isoformat(), value] for at, value in g.observations]
                          for g in result], case["expected"])

    def test_fixture_shifts(self):
        for c in self.data["shifts"]:
            with self.subTest(c["id"]):
                kwargs = dict(months=c["months"], days=c["days"], month_end=c["policy"])
                if "error" in c:
                    with self.assertRaisesRegex(ValueError, "^" + c["error"] + "$"):
                        shift_date(D(c["at"]), **kwargs)
                else:
                    self.assertEqual(shift_date(D(c["at"]), **kwargs), D(c["expected"]))

    def test_fixture_elapsed(self):
        for c in self.data["elapsed"]:
            with self.subTest(c["id"]):
                result = elapsed_time(D(c["start"]), D(c["stop"]))
                self.assertEqual(result.days, c["days"])
                self.assertAlmostEqual(result.months, c["months"], places=12)

    def test_fixture_rates(self):
        for c in self.data["rates"]:
            with self.subTest(c["id"]):
                result = volume_to_daily_rate(c["volume"],
                    period=Period(D(c["start"]), D(c["stop"])), volume_unit=c["unit"])
                self.assertEqual(result.calendar_days, c["days"])
                self.assertEqual(result.rate_unit, c["unit"] + "/day")
                self.assertEqual(result.volume, c["volume"])
                self.assertAlmostEqual(result.rate, c["rate"], places=12)

    def test_difference_reconstructs_directed_dates(self):
        for a, b, expected in [
            ("2024-01-31", "2024-02-29", (1, 0)),
            ("2024-02-29", "2024-01-31", (0, -29)),
            ("2024-01-31", "2024-03-15", (1, 15)),
            ("2024-03-15", "2024-01-31", (-1, -15)),
            ("2024-02-29", "2024-02-29", (0, 0)),
        ]:
            with self.subTest(a=a, b=b):
                diff = difference_dates(D(a), D(b), month_end="clip")
                self.assertEqual((diff.months, diff.days), expected)
                self.assertEqual(shift_date(D(a), months=diff.months,
                                 days=diff.days, month_end="clip"), D(b))
        with self.assertRaisesRegex(ValueError, "day_unavailable"):
            difference_dates(D("2024-01-31"), D("2024-02-28"), month_end="raise")

    def test_group_preserves_payloads_duplicates_and_empty_periods(self):
        p = Period(D("2024-01-01"), D("2024-02-01"))
        payload = {"missing": None}
        result = group_observations([(p.start, payload), (p.start, 0)], periods=[p])
        self.assertIs(result[0].observations[0][1], payload)
        self.assertEqual(result[0].observations[1][1], 0)
        self.assertEqual(group_observations([], periods=[p])[0].observations, ())
        self.assertEqual(group_observations([], periods=[]), ())

    def test_invalid_periods_and_uncovered_observations(self):
        a, b, c = D("2024-01-01"), D("2024-02-01"), D("2024-03-01")
        for start, stop in [(a, a), (b, a), (datetime(2024, 1, 1), b), ("2024-01-01", b)]:
            with self.subTest(start=start), self.assertRaises(ValueError):
                Period(start, stop)
        for periods in [[Period(b, c), Period(a, b)],
                        [Period(a, c), Period(b, c)], [object()]]:
            with self.assertRaises(ValueError):
                group_observations([], periods=periods)
        for obs, periods in [([(b, 1)], [Period(a, b)]),
                             ([(b, 1)], []),
                             ([(b, 1)], [Period(a, b), Period(c, D("2024-04-01"))])]:
            with self.assertRaisesRegex(ValueError, "observation_outside_periods"):
                group_observations(obs, periods=periods)

    def test_invalid_offsets_and_policy(self):
        at = D("2024-01-31")
        for kwargs in [dict(months=True), dict(months=1.5), dict(days=False),
                       dict(days="1"), dict(month_end="sticky")]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                shift_date(at, **(dict(month_end="clip") | kwargs))
        for at, kwargs in [(date.min, dict(days=-1)), (date.max, dict(days=1)),
                           (date.min, dict(months=-1)), (date.max, dict(months=1)),
                           (date.min, dict(days=10**100))]:
            with self.assertRaisesRegex(ValueError, "date_out_of_range"):
                shift_date(at, month_end="clip", **kwargs)
        with self.assertRaises(TypeError):
            shift_date(D("2024-01-31"), months=1)

    def test_elapsed_boundaries_and_no_sticky_month_end(self):
        self.assertEqual(shift_date(D("2024-02-29"), months=1, month_end="clip"),
                         D("2024-03-29"))
        self.assertEqual(elapsed_time(date.min, date.max).days, 3652058)
        self.assertEqual(elapsed_time(date.max, date.max).months, 0)
        self.assertAlmostEqual(elapsed_time(D("9999-11-30"), date.max).months,
                               1 + 1/31)
        self.assertEqual(elapsed_time(D("2000-02-01"), D("2000-03-01")).days, 29)

    def test_no_datetime_or_implicit_date_parsing(self):
        for bad in [datetime(2024, 1, 1), "2024-01-01", None]:
            for call in [lambda: shift_date(bad, month_end="clip"),
                         lambda: difference_dates(date.min, bad, month_end="clip"),
                         lambda: elapsed_time(bad, date.max),
                         lambda: group_observations([(bad, 1)], periods=[])]:
                with self.assertRaisesRegex(ValueError, "date_required"):
                    call()

    def test_invalid_volume_and_units(self):
        p = Period(D("2024-01-01"), D("2024-02-01"))
        for volume in [-1, float("nan"), float("inf"), -float("inf"), True, "2", None, 10**1000]:
            with self.subTest(volume=str(volume)[:20]), self.assertRaisesRegex(ValueError, "invalid_volume"):
                volume_to_daily_rate(volume, period=p, volume_unit="bbl")
        for unit in [None, "", " ", 1]:
            with self.assertRaisesRegex(ValueError, "volume_unit_required"):
                volume_to_daily_rate(1, period=p, volume_unit=unit)
        with self.assertRaisesRegex(ValueError, "period_required"):
            volume_to_daily_rate(1, period=None, volume_unit="bbl")


if __name__ == "__main__":
    unittest.main()
