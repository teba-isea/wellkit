"""Public monthly production workflow, with calendar and cutoff controls."""

import unittest
from calendar import monthrange
from dataclasses import FrozenInstanceError, replace
from datetime import date, datetime
from itertools import pairwise
from math import log

import pytest

from wellkit import WellkitError, decline, production


def test_hyperbolic_forecast_excludes_a_later_change_in_rate():
    months = [date(2024, month, 1) for month in range(1, 8)]
    # Integrate q(t) = 100 / (1 + t/1000)^2 in bbl/d, with t in days.
    days = [(month - months[0]).days for month in months]
    cumulative = [100000 * day / (1000 + day) for day in days]
    history = [
        decline.MonthlyVolume(month, end - start)
        for month, (start, end) in zip(months[:-1], pairwise(cumulative), strict=True)
    ]
    changed = [
        *history[:4],
        *(replace(row, volume_bbl=0.6 * row.volume_bbl) for row in history[4:]),
    ]
    controls = {"as_of": date(2024, 4, 30), "months": 2}
    model = decline.Hyperbolic(b=0.5)
    smooth = production.forecast_monthly(history, model, **controls)
    shifted = production.forecast_monthly(changed, model, **controls)
    assert shifted == smooth
    assert smooth.excluded_months == tuple(months[4:6])
    assert [row.volume_bbl for row in smooth.forecast[1:]] == pytest.approx(
        [row.volume_bbl for row in history[4:]], rel=1e-10
    )


def test_explicit_window_after_shutdown_preserves_calendar_rates():
    rates = (100,) * 4 + (0,) * 2 + (60,) * 6
    history = [
        decline.MonthlyVolume(
            date(2023, month, 1),
            monthrange(2023, month)[1] * rate,
        )
        for month, rate in enumerate(rates, 1)
    ]
    model = decline.Exponential()
    as_of = date(2023, 12, 31)
    with pytest.raises(WellkitError) as rejected:
        production.forecast_monthly(history, model, as_of=as_of, months=6)
    assert rejected.value.code == "measured_zero"
    result = production.forecast_monthly(
        history, model, start=date(2023, 7, 1), as_of=as_of, months=6
    )
    assert result.used_months == tuple(row.month for row in history[6:])
    assert result.fit.model.decline_per_day == 0
    assert [row.volume_bbl for row in result.forecast[1:]] == [
        1860, 1740, 1860, 1800, 1860, 1800
    ]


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


def test_forecast_wraps_projection_overflow(monkeypatch):
    overflow = OverflowError("projection exceeded the numeric range")

    def overflowing_forecast(curve, *, as_of, months):
        raise overflow

    monkeypatch.setattr(decline, "forecast", overflowing_forecast)
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly(
            ProductionTests.history,
            decline.Exponential(),
            as_of=ProductionTests.cutoff,
            months=1,
        )
    assert caught.value.code == "numeric_range"
    assert caught.value.__cause__ is overflow
