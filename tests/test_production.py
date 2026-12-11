"""Public monthly production workflow, with calendar and cutoff controls."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import date, datetime
from itertools import pairwise
from math import log

from wellkit import WellkitError, decline, production


class ProductionTests(unittest.TestCase):
    history = (
        decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 2, 1), 290),
        decline.MonthlyVolume(date(2024, 3, 1), 310),
    )
    cutoff = date(2024, 3, 31)

    def test_constant_ten_barrels_per_day_over_leap_february(self):
        result = production.forecast_monthly(
            reversed(self.history), decline.Exponential(), as_of=self.cutoff, months=2
        )
        self.assertEqual(result.used_months, tuple(row.month for row in self.history))
        self.assertEqual(result.excluded_months, ())
        self.assertEqual(result.fit.model.decline_per_day, 0)
        self.assertEqual(result.fit.sse_bbl2, 0)
        self.assertEqual(result.volume_basis, "surface")
        self.assertEqual((result.volume_unit, result.rate_unit), ("bbl", "bbl/d"))
        self.assertEqual(
            result.forecast,
            (
                decline.ForecastRow(self.cutoff, 0, 0, 10),
                decline.ForecastRow(date(2024, 4, 30), 300, 300, 10),
                decline.ForecastRow(date(2024, 5, 31), 310, 610, 10),
            ),
        )
        with self.assertRaises(FrozenInstanceError):
            result.volume_unit = "m3"

    def test_future_data_and_pre_window_volumes_do_not_affect_fit(self):
        model = decline.Exponential()
        baseline = production.forecast_monthly(
            self.history, model, as_of=self.cutoff, months=1
        )
        early = date(2023, 12, 1)
        late = date(2024, 4, 1)
        result = production.forecast_monthly(
            [
                decline.MonthlyVolume(late, 1e6),
                *self.history,
                decline.MonthlyVolume(early, 0, complete=False),
            ],
            model,
            as_of=self.cutoff,
            months=1,
            start=date(2024, 1, 1),
        )
        self.assertEqual(result.excluded_months, (early, late))
        self.assertEqual(result.fit, baseline.fit)
        self.assertEqual(result.forecast, baseline.forecast)

    def test_gap_is_not_a_measured_zero(self):
        history = [*self.history[:2], decline.MonthlyVolume(date(2024, 4, 1), 300)]
        result = production.forecast_monthly(
            history, decline.Exponential(), as_of=date(2024, 4, 30), months=1
        )
        self.assertEqual(result.forecast[-1].volume_bbl, 310)
        self.assertEqual(result.used_months, tuple(row.month for row in history))
        for invalid in (
            decline.MonthlyVolume(date(2024, 3, 1), True),
            decline.MonthlyVolume(date(2024, 3, 1), 0),
            decline.MonthlyVolume(date(2024, 3, 1), 310, complete=False),
        ):
            with self.assertRaises(WellkitError):
                production.forecast_monthly(
                    [*history, invalid],
                    decline.Exponential(),
                    as_of=date(2024, 4, 30),
                    months=1,
                )

    def test_harmonic_monthly_integrals(self):
        # q(t) = 100 / (1 + 0.01 t), integrated over days since January 1.
        starts = (0, 31, 60, 91)
        history = [
            decline.MonthlyVolume(date(2024, i, 1), 10000 * log((100 + b) / (100 + a)))
            for i, (a, b) in enumerate(pairwise(starts), 1)
        ]
        result = production.forecast_monthly(
            history, decline.Hyperbolic(b=1), as_of=self.cutoff, months=1
        )
        self.assertEqual(result.fit.model.b, 1)
        self.assertAlmostEqual(
            result.forecast[-1].volume_bbl, 10000 * log(221 / 191), places=8
        )

    def test_bad_windows_and_horizons(self):
        for cutoff, months in (
            (self.cutoff, True),
            (self.cutoff, -1),
            (self.cutoff, 10**6),
            (datetime(2024, 3, 31), 1),
            (date.max, 0),
            (date(2024, 3, 30), 1),
            (date(2024, 2, 29), 1),
        ):
            with (
                self.subTest(cutoff=cutoff, months=months),
                self.assertRaises(WellkitError),
            ):
                production.forecast_monthly(
                    self.history, decline.Exponential(), as_of=cutoff, months=months
                )
