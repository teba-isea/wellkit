"""Frozen synthetic expectations through the installed Wellkit Python API."""

import json
from datetime import date
from math import inf, isclose, nan, sqrt

from pathlib import Path

from wellkit import WellkitError, decline, multiphase as mp, ratio_fit as rf


JAN, FEB, MAR, APR, MAY, JUN, JUL = (date(2024, m, 1) for m in range(1, 8))
HISTORY = (JAN, FEB, MAR, APR)
FUTURE = (MAY, JUN)
BASIS = mp.GasStandard(14.73, 60)


def liquid(months, volumes):
    return [decline.MonthlyVolume(month, volume) for month, volume in zip(months, volumes, strict=True)]


def gas(months, volumes):
    return [mp.GasMonthlyVolume(month, volume) for month, volume in zip(months, volumes, strict=True)]


def close(got, expected):
    assert isclose(got, expected, rel_tol=1e-10, abs_tol=1e-12), (got, expected)


def reject(code, operation, *args, **kwargs):
    try:
        operation(*args, **kwargs)
    except WellkitError as exc:
        assert exc.code == code, (exc.code, code, str(exc))
    else:
        raise AssertionError(f"expected {code}")


def derive(kind, primary, associated, *, prior=0):
    return rf.derive_monthly_ratios(kind, primary, associated,
                                    gas_basis=BASIS, prior_primary_volume=prior)


def project(fit, future):
    return rf.project_monthly_ratios(fit, future, gas_basis=BASIS, extrapolate=True)


def oil():
    primary = liquid(HISTORY, [100, 0, 200, 300])
    gor = derive("GOR", reversed(primary),
                 gas(HISTORY, [60_000 * sqrt(15.5 / 106), 0,
                               120_000 * sqrt(75.5 / 106), 180_000]), prior=50)
    assert [o.month for o in gor.observations] == list(HISTORY)
    assert [o.time_days for o in gor.observations] == [15.5, 45.5, 75.5, 106.0]
    assert [o.cumulative_primary for o in gor.observations] == [100, 150, 250, 500]
    assert gor.observations[1].value is None
    wor = derive("WOR", primary, liquid(HISTORY, [0, 0, 30, 120]), prior=50)
    assert wor.observations[0].value == 0
    gor_fit = rf.fit_monthly_ratio(gor, domain="time", method="power")
    wor_fit = rf.fit_monthly_ratio(wor, domain="cumulative", method="linear")
    for fit in (gor_fit, wor_fit):
        assert fit.fit_months == (JAN, MAR, APR) and fit.skipped_months == (FEB,)
        assert fit.origin == JAN and fit.through == APR and fit.rank == 2
        assert fit.condition_number >= 1
        assert max(abs(residual) for residual in fit.residuals) < 1e-10
        assert fit.rmse < 1e-10
    close(gor_fit.slope, 0.5)
    close(wor_fit.slope, 0.5)
    future = liquid(FUTURE, [200, 400])
    schedules = project(gor_fit, reversed(future)), project(wor_fit, future)
    forecast = mp.forecast_oil(future, gor=schedules[0], wor=schedules[1], gas_basis=BASIS)
    may, june = forecast.rows
    may_gas, june_gas = 120_000 * sqrt(136.5 / 106), 240_000 * sqrt(167 / 106)
    close(may.gas.volume, may_gas)
    close(june.gas.cumulative, may_gas + june_gas)
    close(june.water.cumulative, 510)
    close(may.water.volume, 130)
    close(may.oil.average_rate, 200 / 31)
    assert may.condensate is None

    changed = liquid(FUTURE, [500, 600])
    assert project(gor_fit, changed) == schedules[0]
    assert project(wor_fit, changed) != schedules[1]
    assert rf.fit_monthly_ratio(wor, domain="cumulative", method="linear") == wor_fit
    reject("extrapolation_required", rf.project_monthly_ratios, gor_fit, future, gas_basis=BASIS)
    reject("gas_basis_mismatch", rf.project_monthly_ratios, gor_fit, future,
           gas_basis=mp.GasStandard(14.7, 60), extrapolate=True)
    reject("forecast_boundary", project, gor_fit, liquid((JUN, JUL), [1, 1]))
    reject("ratio_domain", rf.fit_monthly_ratio, wor, domain="cumulative", method="power")


def gas_well():
    primary = gas(HISTORY, [10_000_000, 20_000_000, 0, 30_000_000])
    cgr = derive("CGR", primary,
                 liquid(HISTORY, [40 * sqrt(5), 80 * sqrt(2), 0, 120]), prior=5_000_000)
    wgr = derive("WGR", primary, liquid(HISTORY, [4.65, 27.3, 0, 95.4]), prior=5_000_000)
    close(cgr.observations[0].value, 4 * sqrt(5))
    close(wgr.observations[1].value, 1.365)
    cgr_fit = rf.fit_monthly_ratio(cgr, domain="cumulative", method="power")
    wgr_fit = rf.fit_monthly_ratio(wgr, domain="time", method="linear")
    close(cgr_fit.slope, -0.5)
    close(wgr_fit.slope, 3.18)
    future = gas(FUTURE, [8_000_000, 0])
    cgr_schedule, wgr_schedule = project(cgr_fit, future), project(wgr_fit, future)
    balance = mp.forecast_gas(future, cgr=cgr_schedule, wgr=wgr_schedule, gas_basis=BASIS)
    may, june = balance.rows
    close(may.condensate.volume, 32 * sqrt(50 / 69))
    close(may.water.volume, 32.76)
    assert may.oil is None and may.gas.volume_unit == "scf"
    assert june.gas.volume == june.condensate.volume == june.water.volume == 0
    scenario = mp.forecast_gas(future, cgr=cgr_schedule,
                               wgr=mp.ConstantRatio("WGR", 2), gas_basis=BASIS)
    close(scenario.rows[0].water.volume, 16)


def rejections():
    months = (JAN, FEB, MAR)
    ones = liquid(months, [1, 1, 1])
    reject("zero_primary", derive, "WOR", liquid(months, [1, 0, 1]), ones)
    reject("invalid_kind", derive, "GLR", ones, ones)
    reject("duplicate_month", derive, "WOR", [*ones, ones[0]], ones)
    reject("duplicate_month", derive, "WOR", ones, [*ones, ones[0]])
    reject("missing_month", derive, "WOR", ones[::2], ones[::2])
    reject("ratio_coverage", derive, "WOR", ones, ones[:2])
    reject("invalid_primary", derive, "WOR", liquid(months, [1, nan, 1]), ones)
    reject("invalid_associated", derive, "WOR", ones, liquid(months, [1, inf, 1]))
    reject("invalid_primary", derive, "WGR", ones, ones)
    reject("invalid_gas_basis", rf.derive_monthly_ratios, "WOR", ones, ones,
           gas_basis=mp.GasStandard(0, 60))
    reject("numeric_range", derive, "WOR", liquid(months, [1e-300, 1, 1]),
           liquid(months, [1e300, 1, 1]))
    reject("numeric_range", derive, "WOR", liquid(months, [1e308, 1e308, 1]), ones)
    short = derive("WOR", ones[:2], ones[:2])
    reject("insufficient_history", rf.fit_monthly_ratio, short, domain="time", method="linear")
    flat = derive("WOR", ones, ones, prior=1e20)
    reject("degenerate_fit", rf.fit_monthly_ratio, flat, domain="cumulative", method="linear")
    reject("invalid_method", rf.fit_monthly_ratio, flat, domain="time", method="best")
    reject("invalid_domain", rf.fit_monthly_ratio, flat, domain="volume", method="power")
    zeros = derive("WOR", ones, liquid(months, [0, 0, 0]))
    zero_fit = rf.fit_monthly_ratio(zeros, domain="time", method="linear")
    assert project(zero_fit, liquid((APR,), [1])).values[0].value == 0
    falling = derive("WOR", ones, liquid(months, [3, 2, 1]))
    falling_fit = rf.fit_monthly_ratio(falling, domain="cumulative", method="linear")
    reject("ratio_domain", project, falling_fit, liquid((APR,), [100]))
    steep = derive("WOR", ones, liquid(months, [1e-250, 1, 1e290]))
    steep_fit = rf.fit_monthly_ratio(steep, domain="cumulative", method="power")
    reject("numeric_range", project, steep_fit, liquid((APR,), [100]))



def window():
    cases = json.loads(
        (Path(__file__).resolve().parents[1] / "specs/cases/monthly-ratio-window.json").read_text()
    )
    months = tuple(date.fromisoformat(value) for value in cases["months"])
    oil = liquid(months, cases["oil_bbl"])
    for name, case in cases["fits"].items():
        water = liquid(months, case["water_bbl"])
        history = derive("WOR", oil, water)
        first = case["first_fit_index"]
        options = {"start": months[first]}
        reason = "outside_window"
        if name == "water_free":
            reject("ratio_domain", rf.fit_monthly_ratio, history, domain="time", method="power")
            options = {"exclude_zero_ratios": True}
            reason = "zero_ratio"
        fit = rf.fit_monthly_ratio(history, domain="time", method="power", **options)
        close(fit.slope, case["slope"])
        assert fit.origin == months[0] and fit.through == months[-1]
        assert fit.fit_months == months[first:]
        assert fit.skipped_months == months[:first]
        assert [(item.month, item.reason) for item in fit.exclusions] == [
            (month, reason) for month in months[:first]
        ]
        if name == "noisy_regime":
            assert fit.rmse > 0.01
        else:
            assert fit.rmse < 1e-10
        if name == "regime":
            sliced = derive("WOR", oil[first:], water[first:])
            sliced_fit = rf.fit_monthly_ratio(sliced, domain="time", method="power")
            assert round(sliced_fit.slope, 3) == case["sliced_slope_rounded"]
        if name == "water_free":
            windowed = rf.fit_monthly_ratio(history, domain="time", method="power", start=months[first])
            close(windowed.slope, case["slope"])
            assert [(item.month, item.reason) for item in windowed.exclusions] == [
                (month, "outside_window") for month in months[:first]
            ]


if __name__ == "__main__":
    oil()
    gas_well()
    rejections()
    window()
    print("Monthly ratio fit expectations passed")
