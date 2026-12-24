"""Integrate surface ratios against synthetic primary curves.

The last forecast uses a PowerRatio, a gas-oil ratio that changes with age between two limits.
"""

from datetime import date

from wellkit import decline, multiphase as mp

january = date(2024, 1, 1)
february = date(2024, 2, 1)
april = date(2024, 4, 1)
basis = mp.GasStandard(14.73, 60)

oil = mp.forecast_oil_continuous(
    mp.PrimaryCurve(decline.Arps(february, 100, 0.06, 1), "STB/day"),
    start=february,
    horizon=april,
    gor=mp.ConstantRatio("GOR", 600),
    wor=mp.ConstantRatio("WOR", 0.15),
    gas_basis=basis,
    availability=0.85,
    minimum_rate_bbl_day=45,
)
gas = mp.forecast_gas_continuous(
    mp.PrimaryCurve(decline.Arps(february, 2_000_000, 0.01, 0), "scf/day"),
    start=february,
    horizon=april,
    cgr=mp.ConstantRatio("CGR", 4),
    wgr=mp.ConstantRatio("WGR", 0.75),
    gas_basis=basis,
)

row = oil.rows[-1]
print(f"Oil forecast ends at day {oil.elapsed_days:.2f} ({', '.join(oil.causes)})")
print(f"{row.month:%Y-%m} | {row.oil.volume:.1f} STB oil | {row.gas.volume:.0f} scf gas")
row = gas.rows[-1]
print(f"{row.month:%Y-%m} | {row.condensate.cumulative:.1f} bbl cumulative condensate"
      f" | {row.water.cumulative:.1f} bbl cumulative water")
growing = mp.forecast_oil_continuous(
    mp.PrimaryCurve(decline.Arps(february, 100, 0.06, 1), "STB/day"),
    start=february,
    horizon=april,
    gor=mp.PowerRatio("GOR", january, 45, 600, -0.3, 0.7, 500, 900),
    wor=mp.ConstantRatio("WOR", 0.15),
    gas_basis=basis,
)
print(f"GOR that changes with age: {growing.rows[-1].gas.cumulative:.0f} scf cumulative gas")
