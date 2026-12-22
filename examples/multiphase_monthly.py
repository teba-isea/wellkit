"""Compose monthly surface-phase forecasts for an oil well and a gas well."""

from datetime import date

from wellkit import decline, multiphase, production


def main():
    basis = multiphase.GasStandard(pressure_psia=14.73, temperature_f=60)
    february, march = date(2024, 2, 1), date(2024, 3, 1)
    oil_history = [
        decline.MonthlyVolume(date(2023, 11, 1), 300),
        decline.MonthlyVolume(date(2023, 12, 1), 310),
        decline.MonthlyVolume(date(2024, 1, 1), 310),
    ]
    primary_oil = production.forecast_monthly(
        oil_history, decline.Exponential(), as_of=date(2024, 1, 31), months=2
    )
    oil_well = multiphase.forecast_oil(
        primary_oil,
        gas_basis=basis,
        gor=multiphase.ConstantRatio("GOR", 600),
        wor=multiphase.MonthlyRatios(
            "WOR", [multiphase.MonthlyRatio(february, 0.5), multiphase.MonthlyRatio(march, 0.6)]
        ),
    )
    # February integrates 290 STB over 29 days. With 600 scf/STB and
    # 0.5 bbl/bbl, the associated totals are 174,000 scf and 145 bbl.
    oil_february = oil_well.rows[0]
    print(f"{oil_february.month:%Y-%m} oil well | "
          f"{oil_february.oil.volume:.0f} STB oil | {oil_february.gas.volume:.0f} scf gas | "
          f"{oil_february.water.volume:.0f} bbl water")

    gas_well = multiphase.forecast_gas(
        [multiphase.GasMonthlyVolume(february, 58_000_000),
         multiphase.GasMonthlyVolume(march, 31_000_000)],
        gas_basis=basis,
        cgr=multiphase.MonthlyRatios(
            "CGR", [multiphase.MonthlyRatio(february, 4), multiphase.MonthlyRatio(march, 3)]
        ),
        wgr=multiphase.ConstantRatio("WGR", 1),
    )
    # February's 58 MMscf yields 232 bbl condensate and 58 bbl water.
    # March adds 93 bbl condensate for a cumulative 325 bbl.
    gas_february, gas_march = gas_well.rows
    print(f"{gas_february.month:%Y-%m} gas well | "
          f"{gas_february.gas.average_rate:.0f} scf/d gas | "
          f"{gas_february.condensate.volume:.0f} bbl condensate | "
          f"{gas_february.water.volume:.0f} bbl water")
    print(f"{gas_march.month:%Y-%m} gas well | "
          f"{gas_march.condensate.cumulative:.0f} bbl cumulative condensate")


if __name__ == "__main__":
    main()
