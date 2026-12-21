"""Ratio fit integration and numerical boundary tests."""

import subprocess
import sys
from datetime import date

import pytest

from wellkit import WellkitError, decline, multiphase as mp, production, ratio_fit as rf


BASIS = mp.GasStandard(14.73, 60)


def test_cumulative_ratio_uses_realized_oil_scenario_once():
    months = [date(2023, 11, 1), date(2023, 12, 1), date(2024, 1, 1)]
    oil = [decline.MonthlyVolume(month, volume)
           for month, volume in zip(months, (150, 155, 155), strict=True)]
    water = [decline.MonthlyVolume(row.month, row.volume_bbl * ratio)
             for row, ratio in zip(oil, (0.175, 0.3275, 0.4825), strict=True)]
    history = rf.derive_monthly_ratios("WOR", oil, water, gas_basis=BASIS)
    fit = rf.fit_monthly_ratio(history, domain="cumulative", method="linear")
    primary = production.forecast_monthly_with_availability(
        [production.AvailabilityVolume(row, hours)
         for row, hours in zip(oil, (360, 372, 372), strict=True)],
        as_of=date(2024, 1, 31), months=1, future_fraction=0.25,
    )
    schedule = rf.project_monthly_ratios(fit, primary, gas_basis=BASIS, extrapolate=True)
    row, = mp.forecast_oil(primary, gas_basis=BASIS, gor=mp.ConstantRatio("GOR", 600),
                           wor=schedule).rows
    assert (row.days, row.oil.volume, row.gas.volume) == (29, 72.5, 43_500)
    assert row.water.volume == pytest.approx(72.5 * (0.1 + 0.001 * (460 + 72.5 / 2)))


def test_trailing_shut_in_sets_boundary_and_preserves_time_origin():
    dated_volumes = [(date(2024, m, 1), volume)
                     for m, volume in enumerate((100, 100, 100, 0), start=1)]
    oil = [decline.MonthlyVolume(month, volume) for month, volume in dated_volumes]
    gas = [mp.GasMonthlyVolume(month, volume * ratio)
           for (month, volume), ratio in zip(dated_volumes, (15.5, 45.5, 75.5, 0), strict=True)]
    history = rf.derive_monthly_ratios("GOR", oil, gas, gas_basis=BASIS)
    fit = rf.fit_monthly_ratio(history, domain="time", method="linear")
    assert fit.skipped_months == (date(2024, 4, 1),)
    stable = production.forecast_monthly(
        oil[:3], decline.Exponential(), as_of=date(2024, 4, 30), months=1
    )
    schedule = rf.project_monthly_ratios(fit, stable, gas_basis=BASIS, extrapolate=True)
    row, = mp.forecast_oil(stable, gas_basis=BASIS, gor=schedule,
                           wor=mp.ConstantRatio("WOR", 0)).rows
    assert row.month == date(2024, 5, 1)
    assert row.gas.volume == pytest.approx(row.oil.volume * 136.5)


def test_large_gas_quotient_scales_after_division():
    month = date(2024, 1, 1)
    history = rf.derive_monthly_ratios("CGR", [mp.GasMonthlyVolume(month, 1e308)],
                                      [decline.MonthlyVolume(month, 1e308)], gas_basis=BASIS)
    assert history.observations[0].value == 1e6


def test_finite_linear_extrapolation_with_unrepresentable_coordinate_ratio():
    months = [date(2024, m, 1) for m in (1, 2, 3)]
    oil = [decline.MonthlyVolume(month, 1e-300) for month in months]
    history = rf.derive_monthly_ratios("WOR", oil, oil, gas_basis=BASIS)
    fit = rf.fit_monthly_ratio(history, domain="cumulative", method="linear")
    values = rf.project_monthly_ratios(fit, [decline.MonthlyVolume(date(2024, 4, 1), 1e100)],
                                      gas_basis=BASIS, extrapolate=True).values
    assert values[0].value == 1


def test_close_coordinates_are_rejected_before_extrapolation():
    oil = [decline.MonthlyVolume(date(2024, m, 1), 1) for m in (1, 2, 3)]
    history = rf.derive_monthly_ratios("WOR", oil, oil, gas_basis=BASIS, prior_primary_volume=1e13)
    with pytest.raises(WellkitError) as error:
        rf.fit_monthly_ratio(history, domain="cumulative", method="power")
    assert error.value.code == "degenerate_fit"


def test_power_projection_does_not_silently_underflow():
    months = [date(2024, m, 1) for m in (1, 2, 3)]
    oil = [decline.MonthlyVolume(month, 1) for month in months]
    water = [decline.MonthlyVolume(month, volume)
             for month, volume in zip(months, (1e250, 1, 1e-290), strict=True)]
    history = rf.derive_monthly_ratios("WOR", oil, water, gas_basis=BASIS)
    fit = rf.fit_monthly_ratio(history, domain="cumulative", method="power")
    with pytest.raises(WellkitError) as error:
        rf.project_monthly_ratios(fit, [decline.MonthlyVolume(date(2024, 4, 1), 100)],
                                  gas_basis=BASIS, extrapolate=True)
    assert error.value.code == "numeric_range"


def test_numerical_dependencies_load_only_when_fitting():
    code = """
import sys
from datetime import date
from wellkit import decline, multiphase as mp, ratio_fit as rf

oil = [decline.MonthlyVolume(date(2024, m, 1), 1) for m in (1, 2, 3)]
history = rf.derive_monthly_ratios("WOR", oil, oil, gas_basis=mp.GasStandard(14.73, 60))
assert {"numpy", "scipy"}.isdisjoint(sys.modules)
rf.fit_monthly_ratio(history, domain="time", method="linear")
assert {"numpy", "scipy"} <= sys.modules.keys()
"""
    result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
