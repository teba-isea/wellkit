"""Exercise the public forecast boundaries shared by the integrated workflows."""

from calendar import monthrange
from datetime import date, timedelta
from math import expm1, log1p

import pytest

from wellkit import decline, multiphase, production
from wellkit.serialize import dumps, loads


JANUARY = date(2024, 1, 1)
FEBRUARY = date(2024, 2, 1)
MARCH = date(2024, 3, 1)
GAS_BASIS = multiphase.GasStandard(14.73, 60)


def test_robust_arps_fit_can_supply_a_profile_and_continuous_phase_forecast():
    # Harmonic Arps at a known nominal decline, with one gross rate outlier.
    q0, nominal = 100, .02
    points = tuple(
        decline.RatePoint(JANUARY + timedelta(days=day),
                          900 if day == 14 else q0 / (1 + nominal * day))
        for day in (0, 3, 7, 14, 20, 27)
    )
    options = decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, .2),
        method="ransac", ransac=decline.RansacControls(seed=42, threshold_bbl_day=1e-4, trials=64),
    )
    fit = decline.fit_rate_time_window(points, start=JANUARY, stop=FEBRUARY, b=1, options=options)
    assert loads(dumps(fit)) == fit
    assert fit.consensus_indices == (0, 1, 2, 4, 5)

    arps = fit.model
    loss = decline.convert_decline(arps.decline_per_day, from_period_days=1, to_period_days=29,
                                   from_convention="nominal", to_convention="secant",
                                   b=arps.b, from_unit="fraction", to_unit="fraction")
    assert loss == pytest.approx(1 - 1 / (1 + nominal * 29), rel=1e-8)
    profile = decline.ArpsProfile(arps.anchor, arps.q0_bbl_day, arps.decline_per_day, arps.b)
    phases = multiphase.forecast_oil_continuous(
        multiphase.PrimaryCurve(arps, "STB/day"), start=FEBRUARY, horizon=MARCH,
        gas_basis=GAS_BASIS, gor=multiphase.InstantaneousConstant("GOR", 450),
        wor=multiphase.InstantaneousConstant("WOR", .25),
    )
    row, = phases.rows
    # Integral of q0 / (1 + nominal * t) over the 29 days of February 2024.
    expected = q0 / nominal * log1p(nominal * 29 / (1 + nominal * 31))
    assert profile.volume_between_days(31, 60) == pytest.approx(expected, rel=1e-8)
    assert row.oil.volume == pytest.approx(expected, rel=1e-8)
    assert row.gas.volume == pytest.approx(expected * 450, rel=1e-8)
    assert row.water.volume == pytest.approx(expected * .25, rel=1e-8)


@pytest.mark.parametrize("model", [
    decline.PLE.from_loss_ratio(anchor=FEBRUARY, q0_bbl_day=100,
                                d1_per_day_n=.015, d_infinity_per_day=.005, n=1),
    decline.SEPD.from_power_coefficient(anchor=FEBRUARY, q0_bbl_day=100,
                                        coefficient_per_day_n=.02, n=1),
    decline.Duong.from_day_one(origin=date(2024, 1, 31), q1_bbl_day=100, a=.2, m=2),
])
def test_fractional_age_constructors_feed_continuous_phase_forecast(model):
    result = multiphase.forecast_oil_continuous(
        multiphase.PrimaryCurve(model, "STB/day"), start=FEBRUARY, horizon=MARCH,
        gas_basis=GAS_BASIS, gor=multiphase.InstantaneousConstant("GOR", 2),
        wor=multiphase.InstantaneousConstant("WOR", .5),
    )
    row, = result.rows
    if isinstance(model, decline.Duong):
        # Duong cumulative primitive at age t is q1/a * exp(a * (1 - 1/t)).
        expected = 100 / .2 * expm1(.2 * (1 - 1 / 30))
        interval = (1, 30)
    else:
        expected = -(100 / .02) * expm1(-.02 * 29)
        interval = (0, 29)
    assert model.volume_between_ages(*interval) == pytest.approx(expected, rel=3e-10)
    assert row.oil.volume == pytest.approx(expected, rel=3e-10)
    assert row.gas.volume == pytest.approx(expected * 2, rel=3e-10)
    assert row.water.volume == pytest.approx(expected * .5, rel=3e-10)


@pytest.mark.parametrize(("july_rate", "expected_bbl"), [
    (81, (1773.415158, 1539.847433, 1641.567266)),
    (0, (1713.534351, 1495.104082, 1601.836545)),
])
def test_recipe_p_months_can_feed_monthly_phase_forecast(july_rate, expected_bbl):
    rates = (75, 105, 105, 89, 86, 78, july_rate, 73, 68, 63, 65, 59)
    history = tuple(decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
                    for month, rate in enumerate(rates, 1))
    fit = production.forecast_monthly_modular(
        history, production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6),
        as_of=date(2024, 12, 31), months=3,
    )
    assert fit.status == "fitted"
    assert fit.zero_months == ((date(2024, 7, 1),) if july_rate == 0 else ())

    volumes = tuple(decline.MonthlyVolume(row.month_end.replace(day=1), row.volume_bbl)
                    for row in fit.forecast)
    result = multiphase.forecast_oil(
        volumes, gas_basis=GAS_BASIS, gor=multiphase.ConstantRatio("GOR", 300),
        wor=multiphase.ConstantRatio("WOR", .25),
    )
    assert tuple(row.month for row in result.rows) == tuple(date(2025, i, 1) for i in (1, 2, 3))
    # Synthetic 5Y P witnesses and their original fit tolerance.
    assert tuple(row.oil.volume for row in result.rows) == pytest.approx(expected_bbl, rel=2e-4, abs=1e-6)
    for row, volume in zip(result.rows, volumes, strict=True):
        assert row.gas.volume == pytest.approx(volume.volume_bbl * 300)
        assert row.water.volume == pytest.approx(volume.volume_bbl * .25)
