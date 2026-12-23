"""Printed values for the continuous phase forecasts and the monthly ratio fit.

Sources and their limits are in specs/multiphase-continuous.md and
specs/monthly-ratio-fit.md. Every tolerance follows from the printed rounding.
"""

from datetime import date
from math import exp, log

import pytest

from wellkit import decline as d, multiphase as mp, ratio_fit as rf

START = date(2001, 1, 1)
FAR = date(2101, 1, 1)
BASIS = mp.GasStandard(14.73, 60)


def limited(rate, decline_per_day, b, limit, *, gas, start=START):
    primary = mp.PrimaryCurve(d.Arps(start, rate, decline_per_day, b), "scf/day" if gas else "STB/day")
    zero = ("CGR", "WGR") if gas else ("GOR", "WOR")
    ratios = {kind.lower(): mp.ConstantRatio(kind, 1) for kind in zero}
    forecast, minimum = ((mp.forecast_gas_continuous, "minimum_rate_scf_day") if gas
                         else (mp.forecast_oil_continuous, "minimum_rate_bbl_day"))
    result = forecast(primary, start=start, horizon=FAR, gas_basis=BASIS, **ratios, **{minimum: limit})
    assert result.causes == ("rate",)
    return result.elapsed_days, sum((row.gas if gas else row.oil).volume for row in result.rows)


@pytest.mark.parametrize("gas", [False, True])
@pytest.mark.parametrize("b,million,years,years_rounding", [
    (0.0, 1.735, None, None), (0.5, 2.836, 34.7, 0.05), (1.0, 5.47, 95, 0.5),
])
def test_rfour_worked_example_3(gas, b, million, years, years_rounding):
    # The page reads its rates as bbl/d or Mscf/d; a million Mscf is 1e9 scf.
    scale = 1000 if gas else 1
    days, volume = limited(1000 * scale, 0.20 / 365.25, b, 50 * scale, gas=gas)
    rounding = 0.005 if million == 5.47 else 0.0005
    assert volume == pytest.approx(million * 1e6 * scale, abs=rounding * 1e6 * scale)
    if years is not None:
        assert days / 365.25 == pytest.approx(years, abs=years_rounding)


def test_semutang_well_5_gas():
    # Printed rates in MMscf/d, from 2.6755 to 0.03; the date is moved to the month start.
    august = date(2017, 8, 1)
    days, volume = limited(2.6755e6, 0.0134, 0, 0.03e6, gas=True, start=august)
    assert days == pytest.approx(335.13, abs=0.005)
    assert volume == pytest.approx(197.4e6, abs=0.05e6)
    days, volume = limited(2.6755e6, 0.0039, 1, 0.03e6, gas=True, start=august)
    assert days == pytest.approx(22_611, abs=0.5)
    # The formula gives 3080.73 MMscf and the paper prints 3080, so it truncated.
    assert 3080e6 <= volume < 3081e6


# Anscombe's first data set.
ANSCOMBE = ((4, 4.26), (5, 5.68), (6, 7.24), (7, 4.82), (8, 6.95), (9, 8.81),
            (10, 8.04), (11, 8.33), (12, 10.84), (13, 7.58), (14, 9.96))


def history(midpoints, ratios, opening):
    """Monthly volumes whose cumulative midpoints are exactly the given coordinates."""
    balance, volumes = opening, []
    for midpoint in midpoints:
        volumes.append(2 * (midpoint - balance))
        balance += volumes[-1]
    months = [date(2001, month, 1) for month in range(1, len(midpoints) + 1)]
    oil = [d.MonthlyVolume(month, volume) for month, volume in zip(months, volumes)]
    water = [d.MonthlyVolume(month, volume * ratio)
             for month, volume, ratio in zip(months, volumes, ratios)]
    return rf.derive_monthly_ratios("WOR", oil, water, gas_basis=BASIS, prior_primary_volume=opening)


def test_anscombe_linear_in_cumulative():
    x, y = zip(*ANSCOMBE)
    fit = rf.fit_monthly_ratio(history(x, y, 3.5), domain="cumulative", method="linear")
    assert (fit.coordinate_unit, fit.ratio_unit) == ("STB", "bbl/bbl")
    assert fit.slope / fit.reference == pytest.approx(0.500, abs=0.0005)
    assert fit.intercept - fit.slope == pytest.approx(3.00, abs=0.005)


def test_anscombe_in_logarithms_as_a_power_law():
    midpoints = [exp(x) for x, _ in ANSCOMBE]
    fit = rf.fit_monthly_ratio(history(midpoints, [exp(y) for _, y in ANSCOMBE], 2 * exp(4) / (exp(1) + 1)),
                               domain="cumulative", method="power")
    assert fit.slope == pytest.approx(0.500, abs=0.0005)
    assert fit.intercept - fit.slope * log(fit.reference) == pytest.approx(3.00, abs=0.005)


def test_hand_worked_projections():
    """The arithmetic is in specs/monthly-ratio-fit.md."""
    months = [date(2023, month, 1) for month in (1, 2, 3)]
    april = date(2023, 4, 1)
    oil = [d.MonthlyVolume(month, 200) for month in months]
    future = [d.MonthlyVolume(april, 200)]
    water = [d.MonthlyVolume(month, volume) for month, volume in zip(months, (31, 90, 149))]
    fit = rf.fit_monthly_ratio(rf.derive_monthly_ratios("WOR", oil, water, gas_basis=BASIS),
                               domain="time", method="linear")
    projected = rf.project_monthly_ratios(fit, future, gas_basis=BASIS, extrapolate=True)
    assert projected.values[0].value == pytest.approx(1.05, rel=1e-12)

    gas = [mp.GasMonthlyVolume(month, 200 * 200_000 / n) for month, n in zip(months, (100, 300, 500))]
    fit = rf.fit_monthly_ratio(rf.derive_monthly_ratios("GOR", oil, gas, gas_basis=BASIS),
                               domain="cumulative", method="power")
    assert fit.slope == pytest.approx(-1, rel=1e-12)
    projected = rf.project_monthly_ratios(fit, future, gas_basis=BASIS, extrapolate=True)
    assert projected.values[0].value == pytest.approx(200_000 / 700, rel=1e-12)
    assert projected.primary_volumes == ((april, 200),)
