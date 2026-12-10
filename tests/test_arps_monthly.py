import json
import math
from datetime import date
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_monthly import FitError, Model, MonthlyVolume, fit, forecast, prepare

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def case(name):
    return json.loads((CASES / f"arps-monthly-{name}.json").read_text())


def observations(data):
    return [MonthlyVolume(date.fromisoformat(o["month"]), o["volume_bbl"])
            for o in data["observations"]]


class MonthlyArpsTests(unittest.TestCase):
    def test_fit_missing_march_and_leap_february(self):
        data = case("fit")
        prepared = prepare(reversed(observations(data)))
        self.assertEqual([o.month.month for o in prepared.observations], [2, 4, 5])
        result = fit(prepared)
        self.assertAlmostEqual(result.model.q0_bbl_day, 128, places=8)
        self.assertAlmostEqual(result.model.decline_per_day, math.log(2)/29, places=12)
        self.assertLess(result.sse_bbl2, 1e-16)
        rows = forecast(result.model, as_of=date(2024, 5, 31), months=1)
        self.assertAlmostEqual(rows[0].rate_bbl_day, data["may_close_bbl_day"], places=9)
        self.assertEqual(rows[0].volume_bbl, 0)
        self.assertEqual(rows[0].cumulative_bbl, 0)
        self.assertEqual(rows[1].month_end, date(2024, 6, 30))
        self.assertAlmostEqual(rows[1].volume_bbl, data["june_volume_bbl"], places=8)
        self.assertAlmostEqual(rows[1].rate_bbl_day, data["june_close_bbl_day"], places=9)

    def test_february_forecast(self):
        data = case("forecast")
        model = Model(date.fromisoformat(data["anchor"]), 80, math.log(2)/28)
        rows = forecast(model, as_of=date.fromisoformat(data["as_of"]), months=1)
        self.assertEqual(rows[0].rate_bbl_day, 80)
        self.assertEqual(rows[1].month_end, date(2025, 2, 28))
        self.assertAlmostEqual(rows[1].volume_bbl, data["february_volume_bbl"], places=9)
        self.assertAlmostEqual(rows[1].rate_bbl_day, 40, places=12)

    def test_constant(self):
        result = fit(prepare(observations(case("constant"))))
        self.assertEqual(result.model.decline_per_day, 0)
        self.assertTrue(result.at_zero_boundary)
        self.assertAlmostEqual(result.model.q0_bbl_day, 10)
        rows = forecast(result.model, as_of=date(2024, 11, 30), months=2)
        self.assertEqual([r.volume_bbl for r in rows], [0, 310, 310])
        self.assertEqual(rows[-1].cumulative_bbl, 620)
        self.assertEqual(rows[-1].month_end, date(2025, 1, 31))

    def test_measured_zero(self):
        data = case("measured-zero")
        prepared = prepare(observations(data))
        self.assertEqual(len(prepared.observations), 4)
        self.assertEqual(prepared.observations[1].volume_bbl, 0)
        with self.assertRaisesRegex(FitError, data["expected_error"]):
            fit(prepared)

    def test_invalid_observations(self):
        valid = observations(case("constant"))
        for extra in [valid[0], MonthlyVolume(date(2024, 3, 1), -1),
                      MonthlyVolume(date(2024, 3, 1), float("nan")),
                      MonthlyVolume(date(2024, 3, 1), float("inf")),
                      MonthlyVolume(date(2024, 3, 1), 10, complete=False),
                      MonthlyVolume(date(2024, 3, 15), 10)]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                prepare(valid + [extra])
        prepared = prepare(valid[:2])
        self.assertEqual(len(prepared.observations), 2)
        with self.assertRaisesRegex(FitError, "three positive"):
            fit(prepared)

    def test_window_excludes_measured_zero(self):
        valid = observations(case("constant"))
        prepared = prepare(valid + [MonthlyVolume(date(2024, 1, 1), 0)],
                           start=date(2024, 2, 1), stop=date(2024, 6, 1))
        self.assertEqual(len(prepared.observations), 3)
        fit(prepared)
        all_months = prepare(valid + [MonthlyVolume(date(2024, 1, 1), 0),
                                     MonthlyVolume(date(2024, 6, 1), 0)])
        result = fit(all_months, start=date(2024, 2, 1), stop=date(2024, 6, 1))
        self.assertAlmostEqual(result.model.q0_bbl_day, 10)
        with self.assertRaisesRegex(FitError, "measured zero"):
            fit(all_months, start=date(2024, 2, 1))
        with self.assertRaisesRegex(FitError, "measured zero"):
            fit(all_months, stop=date(2024, 6, 1))
        with self.assertRaisesRegex(FitError, "three positive"):
            fit(prepare(valid), stop=date(2024, 5, 1))

    def test_identification_limits(self):
        valid = prepare(observations(case("fit")))
        with self.assertRaisesRegex(FitError, "upper search limit"):
            fit(valid, max_decline_per_day=0.001)
        with self.assertRaisesRegex(FitError, "unidentifiable"):
            fit(valid, max_decline_per_day=1e-20)
        with self.assertRaises(ValueError):
            fit(valid, max_decline_per_day=-1)

    def test_forecast_validation(self):
        model = Model(date(2025, 2, 1), 80, 0)
        for at, count in [(date(2025, 2, 15), 1), (date(2025, 1, 31), -1),
                          (date(2025, 1, 31), 1.5), (date(2024, 12, 31), 1)]:
            with self.subTest(at=at, count=count), self.assertRaises(ValueError):
                forecast(model, as_of=at, months=count)
        self.assertEqual(len(forecast(model, as_of=date(2025, 1, 31), months=0)), 1)
        with self.assertRaises(ValueError):
            Model(date(2025, 2, 1), 80, -1)

    def test_noisy_fit_uses_unweighted_volume_residuals(self):
        obs = observations(case("fit"))
        obs[1] = MonthlyVolume(obs[1].month, obs[1].volume_bbl + 50)
        data = prepare(obs)
        result = fit(data)
        def sse(model):
            return sum((model.volume(o.month, date(o.month.year + (o.month.month == 12),
                       o.month.month % 12 + 1, 1))-o.volume_bbl)**2 for o in obs)
        self.assertAlmostEqual(result.sse_bbl2, sse(result.model), places=7)
        for factor in [0.99, 1.01]:
            self.assertGreater(sse(Model(data.anchor, result.model.q0_bbl_day,
                               result.model.decline_per_day*factor)), result.sse_bbl2)


if __name__ == "__main__":
    unittest.main()
