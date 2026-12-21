from datetime import date
from math import exp

import pytest

from wellkit import WellkitError, decline, multiphase as mp
from wellkit.production_clock import (
    ForecastClock, Interruption, MonthlyAvailability, MonthlyReport, prepare_monthly_history,
)

JAN, FEB, MAR, APR, MAY = (date(2024, month, 1) for month in range(1, 6))


def test_history_keeps_partial_support_distinct_from_calendar_window():
    early = date(2024, 1, 11)
    rows = prepare_monthly_history([
        MonthlyReport(FEB, MAR, MAR, None, 20),
        MonthlyReport(JAN, early, early, 100, 5),
        MonthlyReport(MAR, APR, APR, 60, 30),
        MonthlyReport(JAN, FEB, MAY, 620, 31),
    ], start=JAN, cutoff=APR)
    assert rows[0].calendar_days == 31
    assert rows[0].calendar_rate == 10
    assert rows[0].active_rate == 20
    assert rows[0].incomplete_coverage
    assert rows[1].missing_volume and not rows[1].missing_exposure
    assert rows[2].active_days == 30
    assert [row.cumulative_active_days for row in rows] == [None, None, None]


def test_history_uses_latest_available_release_and_known_exposure_without_volume():
    rows = prepare_monthly_history([
        MonthlyReport(JAN, FEB, MAR, 620, 31),
        MonthlyReport(JAN, FEB, FEB, 100, 5),
        MonthlyReport(FEB, MAR, MAR, None, 10),
    ], start=JAN, cutoff=MAR)
    assert rows[0].calendar_rate == rows[0].active_rate == 20
    assert rows[0].available_on == MAR
    assert rows[1].calendar_rate is None
    assert rows[1].availability == pytest.approx(10 / 29)
    assert rows[1].cumulative_active_days == 41


def oil(clock, *, primary=None, gor=None, threshold=None, horizon=APR):
    curve = primary if primary is not None else decline.Arps(FEB, 100, 0.04, 0)
    return mp.forecast_oil_continuous(
        mp.PrimaryCurve(curve, "STB/day"), start=FEB, horizon=horizon, clock=clock,
        gor=gor if gor is not None else mp.InstantaneousConstant("GOR", 3),
        wor=mp.InstantaneousConstant("WOR", 0.25), gas_basis=mp.GasStandard(14.7, 60),
        minimum_primary_rate=threshold,
    )


@pytest.mark.parametrize("decline_rate", [0.04, 0.0001, 0.000001])
def test_productive_threshold_at_outage_knot_keeps_earliest_calendar_time(decline_rate):
    # The same active age is reached at the end of February and throughout March.
    curve = decline.Arps(FEB, 100, decline_rate, 0)
    result = oil(ForecastClock("productive", primary_active_days=0,
                               interruptions=(Interruption(MAR, APR),)),
                 primary=curve, threshold=curve.rate(MAR), horizon=MAY)
    assert result.causes == ("rate",)
    assert result.elapsed_days == 29
    assert [row.month for row in result.rows] == [FEB]


def test_productive_threshold_at_horizon_counts_both_causes():
    result = oil(ForecastClock("productive", primary_active_days=0,
                               monthly=(MonthlyAvailability(FEB, 0.5),)),
                 threshold=100 * exp(-0.04 * 14.5), horizon=MAR)
    assert result.causes == ("rate", "horizon")
    assert result.elapsed_days == 29


def test_zero_availability_is_distinct_from_initial_capacity_stop():
    clock = ForecastClock("productive", primary_active_days=0,
                          interruptions=(Interruption(FEB, APR),))
    result = oil(clock, threshold=99)
    assert result.causes == ("horizon",)
    assert [row.oil.volume for row in result.rows] == [0, 0]
    stopped = oil(clock, threshold=100)
    assert stopped.causes == ("rate",)
    assert stopped.elapsed_days == 0
    assert stopped.rows == ()


def test_productive_prior_age_and_ratio_knot_after_interruption():
    curve = decline.Arps(JAN, 100, 0, 0)
    gor = mp.PowerRatio("GOR", JAN, 10, 6, 1, 0)
    clock = ForecastClock("productive", primary_active_days=10, hydrocarbon_active_days=5,
                          interruptions=(Interruption(date(2024, 2, 6), date(2024, 2, 14)),))
    result = oil(clock, primary=curve, gor=gor, horizon=MAR)
    # First five active days integrate the line from 3 to 6, then 16 days at 6.
    assert result.rows[0].gas.volume == pytest.approx(100 * (5 * 4.5 + 16 * 6))


def test_productive_schedule_coverage_uses_reached_age():
    curve = decline.Schedule((decline.Segment(FEB, MAR, 0, 0, "reset", 100),))
    options = (MonthlyAvailability(FEB, 1), MonthlyAvailability(MAR, 0))
    result = oil(ForecastClock("productive", primary_active_days=0, monthly=options), primary=curve)
    assert [row.oil.volume for row in result.rows] == pytest.approx([2900, 0])
    with pytest.raises(WellkitError) as error:
        oil(ForecastClock("calendar", monthly=options), primary=curve)
    assert error.value.code == "outside_schedule"
