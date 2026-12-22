"""Fit independent monthly phase ratios and deliver oil and gas forecasts."""

from datetime import date
from math import sqrt

from wellkit import decline, multiphase as mp, production, ratio_fit as rf


BASIS = mp.GasStandard(14.73, 60)
MONTHS = [date(2023, 11, 1), date(2023, 12, 1), date(2024, 1, 1)]


def oil_well():
    oil = [decline.MonthlyVolume(month, volume)
           for month, volume in zip(MONTHS, (300, 310, 310), strict=True)]
    # Calendar centers are 15, 45.5 and 76.5 days from November 1.
    gas = [mp.GasMonthlyVolume(row.month, row.volume_bbl * 600 * sqrt(days / 76.5))
           for row, days in zip(oil, (15, 45.5, 76.5), strict=True)]
    historical_gor = rf.derive_monthly_ratios("GOR", oil, gas, gas_basis=BASIS)
    gor_fit = rf.fit_monthly_ratio(historical_gor, domain="time", method="power")
    primary = production.forecast_monthly(
        oil, decline.Exponential(), as_of=date(2024, 1, 31), months=2
    )
    gor = rf.project_monthly_ratios(gor_fit, primary, gas_basis=BASIS, extrapolate=True)
    result = mp.forecast_oil(primary, gas_basis=BASIS, gor=gor, wor=mp.ConstantRatio("WOR", 0.5))
    print(f"Oil well GOR exponent {gor_fit.slope:.2f}")
    for row in result.rows:
        print(f"{row.month:%Y-%m} | {row.oil.volume:.2f} STB oil | "
              f"{row.gas.volume:.2f} scf gas | {row.water.volume:.2f} bbl water")


def gas_well():
    gas = [mp.GasMonthlyVolume(month, volume)
           for month, volume in zip(MONTHS, (30_000_000, 31_000_000, 31_000_000), strict=True)]
    # A prehistory balance of 10 MMscf puts the interval centers at 25, 55.5 and 86.5 MMscf.
    condensate = [
        decline.MonthlyVolume(row.month, row.volume_scf / 1_000_000 * 4 * sqrt(86.5 / balance))
        for row, balance in zip(gas, (25, 55.5, 86.5), strict=True)
    ]
    water = [decline.MonthlyVolume(row.month, row.volume_scf / 1_000_000 * (1 + days / 100))
             for row, days in zip(gas, (15, 45.5, 76.5), strict=True)]
    historical_cgr = rf.derive_monthly_ratios("CGR", gas, condensate, gas_basis=BASIS,
                                              prior_primary_volume=10_000_000)
    historical_wgr = rf.derive_monthly_ratios("WGR", gas, water, gas_basis=BASIS)
    cgr_fit = rf.fit_monthly_ratio(historical_cgr, domain="cumulative", method="power")
    wgr_fit = rf.fit_monthly_ratio(historical_wgr, domain="time", method="linear")
    primary = [mp.GasMonthlyVolume(date(2024, 2, 1), 29_000_000),
               mp.GasMonthlyVolume(date(2024, 3, 1), 31_000_000)]
    cgr = rf.project_monthly_ratios(cgr_fit, primary, gas_basis=BASIS, extrapolate=True)
    wgr = rf.project_monthly_ratios(wgr_fit, primary, gas_basis=BASIS, extrapolate=True)
    result = mp.forecast_gas(primary, gas_basis=BASIS, cgr=cgr, wgr=wgr)
    print(f"Gas well CGR exponent {cgr_fit.slope:.2f}")
    for row in result.rows:
        print(f"{row.month:%Y-%m} | {row.gas.volume:.0f} scf gas | "
              f"{row.condensate.volume:.2f} bbl condensate | {row.water.volume:.2f} bbl water")


if __name__ == "__main__":
    oil_well()
    gas_well()
