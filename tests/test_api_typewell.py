import json
import unittest
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from petro_methods import PetroMethodsError, typewell

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def load(name):
    return json.loads((CASES / f"typewell-{name}.json").read_text())


class Case(unittest.TestCase):
    @contextmanager
    def rejects(self, code):
        with self.assertRaises(PetroMethodsError) as caught:
            yield
        self.assertEqual(caught.exception.code, code)


class AlignTests(Case):
    def setUp(self):
        self.case = load("alignment")
        self.rows = [typewell.MonthlyValue(r["completion_id"], date.fromisoformat(r["month"]),
                                           r["value"]) for r in self.case["observations"]]

    def check(self, anchor, case_id):
        case = next(c for c in self.case["cases"] if c["id"] == case_id)
        rows = typewell.align(self.rows, anchor, factors=self.case["factors"])
        self.assertEqual([r.anchor.isoformat() for r in rows], case["expected_anchors"])
        self.assertEqual([r.offset_months for r in rows], case["expected_offsets"])
        self.assertEqual([r.normalized_value for r in rows],
                         self.case["expected_normalized_values"])

    def test_first_valid_counts_a_measured_zero(self):
        self.check(typewell.FirstValid(), "first-zero-is-valid")

    def test_peak_takes_the_earliest_tie(self):
        self.check(typewell.Peak(), "peak-earliest-tie")

    def test_event_month_may_precede_history(self):
        months = {"A": date(2024, 2, 1), "B": date(2023, 1, 1)}
        self.check(typewell.EventMonth(months=months), "event-in-gap-and-before-history")

    def test_unscaled_keeps_values(self):
        rows = typewell.align(self.rows, typewell.FirstValid(), factors=None)
        self.assertEqual([r.normalized_value for r in rows], self.case["expected_values"])
        self.assertEqual({r.factor for r in rows}, {1.0})

    def test_rejections(self):
        with self.rejects("event_keys"):
            typewell.align(self.rows, typewell.EventMonth(months={"A": date(2024, 2, 1)}),
                           factors=None)
        with self.rejects("invalid_mode"):
            typewell.align(self.rows, "peak", factors=None)


class PercentileTests(Case):
    def test_exceedance_percentiles_and_insufficient_coverage(self):
        case = load("statistics")["monthly"]
        rows = [typewell.OffsetValue(*r) for r in case["rows"]]
        result = typewell.monthly_percentiles(rows, min_count=case["min_count"])
        self.assertEqual([[r.offset_months, r.count, r.p10, r.p50, r.p90] for r in result],
                         case["expected"])

    def test_negative_value_is_rejected(self):
        with self.rejects("invalid_value"):
            typewell.monthly_percentiles([typewell.OffsetValue("A", 0, -1)], min_count=1)


class DistributionTests(Case):
    def setUp(self):
        self.case = load("statistics")

    def test_empirical_cdf(self):
        case = self.case["empirical"]
        cdf = typewell.empirical_cdf(case["sample"])
        self.assertEqual([cdf.cdf(x) for x in case["queries"]], case["expected"])

    def test_normal_cdf(self):
        case = self.case["normal"]
        cdf = typewell.fit_normal_cdf(case["sample"])
        self.assertEqual((cdf.count, cdf.mean, cdf.sigma), (2, case["mean"], case["sigma"]))
        for x, expected in zip(case["queries"], case["expected"]):
            self.assertAlmostEqual(cdf.cdf(x), expected, places=15)

    def test_invalid_first_arguments_raise_petro_methods_error(self):
        month = date(2024, 1, 1)
        wrong_record = typewell.Exact()
        calls = (
            (typewell.align, (typewell.FirstValid(),), dict(factors=None)),
            (typewell.monthly_percentiles, (), dict(min_count=1)),
            (typewell.empirical_cdf, (), {}),
            (typewell.fit_normal_cdf, (), {}),
            (typewell.fill_events, (typewell.Exact(),), dict(queries=(month,), completion_ids=("C",))),
            (typewell.forecast_p50, (), dict(value_unit="bbl", base_month=month, min_count=1,
                fit_start=month, fit_stop=date(2024, 2, 1), as_of=date(2024, 1, 31), months=1)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(PetroMethodsError):
                        operation(value, *args, **kwargs)

    def test_empty_and_constant_samples_are_rejected(self):
        with self.rejects("empty_sample"):
            typewell.empirical_cdf([None])
        with self.rejects("zero_variance"):
            typewell.fit_normal_cdf([5, 5])


class FillEventTests(Case):
    def setUp(self):
        self.case = load("events")
        self.events = [typewell.NumericEvent(c, datetime.fromisoformat(at), v)
                       for c, at, v in self.case["events"]]
        self.queries = [date.fromisoformat(q) for q in self.case["queries"]]

    def values(self, method):
        rows = typewell.fill_events(self.events, method, queries=self.queries,
                                    completion_ids=self.case["completion_ids"])
        return [r.value for r in rows if r.completion_id == "A"]

    def test_methods_match_the_spec_cases(self):
        methods = {"none": typewell.Exact(), "forward": typewell.Previous(),
                   "backward": typewell.Next(),
                   "next_then_previous": typewell.NextThenPrevious(),
                   "linear": typewell.Linear(fallback="none")}
        for case in self.case["cases"]:
            with self.subTest(mode=case["mode"]):
                self.assertEqual(self.values(methods[case["mode"]]), case["expected_A"])

    def test_linear_fallbacks(self):
        for case in self.case["linear_fallback_cases"]:
            with self.subTest(policy=case["policy"]):
                self.assertEqual(self.values(typewell.Linear(fallback=case["policy"])),
                                 case["expected_A"])

    def test_completion_without_events_is_null(self):
        rows = typewell.fill_events(self.events, typewell.Previous(), queries=self.queries,
                                    completion_ids=self.case["completion_ids"])
        self.assertEqual({r.value for r in rows if r.completion_id == "B"}, {None})

    def test_rejections(self):
        with self.rejects("invalid_fallback"):
            self.values(typewell.Linear(fallback="nearest"))
        with self.rejects("invalid_mode"):
            self.values("forward")


class ForecastTests(Case):
    def setUp(self):
        self.case = load("forecast")
        self.options = {k: self.case[k] for k in ("value_unit", "min_count", "months")}
        self.options |= {k: date.fromisoformat(self.case[k])
                         for k in ("base_month", "fit_start", "fit_stop", "as_of")}

    def test_fixture_forecast(self):
        rows = [typewell.OffsetValue(*r) for r in self.case["observations"]]
        result = typewell.forecast_p50(rows, **self.options)
        self.assertEqual([[r.month.isoformat(), r.offset_months, r.count, r.volume_bbl]
                          for r in result.history], self.case["expected_history"])
        model = self.case["expected_model"]
        self.assertAlmostEqual(result.fit_result.model.q0_bbl_day, model["q0_bbl_day"], places=9)
        self.assertEqual(result.fit_result.model.decline_per_day, model["decline_per_day"])
        for row, (month_end, volume, cumulative, rate) in zip(
                result.projection, self.case["expected_projection"]):
            self.assertEqual(row.month_end.isoformat(), month_end)
            self.assertAlmostEqual(row.volume_bbl, volume, places=6)
            self.assertAlmostEqual(row.cumulative_bbl, cumulative, places=6)
            self.assertAlmostEqual(row.rate_bbl_day, rate, places=9)
        self.assertEqual(asdict(result)["history"][0]["volume_bbl"], 0)

    def test_aligned_histories_feed_the_forecast(self):
        # Offsets 0..2 map to January..March 2024 (31, 29, 31 days) at 10 bbl/day.
        first_month = {"A": 1, "B": 3, "C": 2}
        scale = {"A": 0.8, "B": 1.0, "C": 1.2}
        days = [31, 29, 31]
        history = [typewell.MonthlyValue(c, date(2024, first_month[c] + k, 1),
                                         scale[c] * 10 * days[k])
                   for c in first_month for k in range(3)]
        aligned = typewell.align(history, typewell.FirstValid(), factors=None)
        rows = [typewell.OffsetValue(r.completion_id, r.offset_months, r.normalized_value)
                for r in aligned]
        result = typewell.forecast_p50(
            rows, value_unit="bbl", base_month=date(2024, 1, 1), min_count=3,
            fit_start=date(2024, 1, 1), fit_stop=date(2024, 4, 1),
            as_of=date(2024, 3, 31), months=1)
        self.assertEqual([r.volume_bbl for r in result.history], [310, 290, 310])
        self.assertAlmostEqual(result.fit_result.model.q0_bbl_day, 10, places=9)
        self.assertAlmostEqual(result.projection[1].volume_bbl, 300, places=6)

    def test_unsupported_unit_is_rejected(self):
        rows = [typewell.OffsetValue(*r) for r in self.case["observations"]]
        with self.rejects("unsupported_unit"):
            typewell.forecast_p50(rows, **(self.options | {"value_unit": "m3"}))


if __name__ == "__main__":
    unittest.main()
