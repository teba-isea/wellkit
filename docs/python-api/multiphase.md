# `wellkit.multiphase`

Forecast associated surface phases using two independently selected ratios
and a primary curve or monthly volumes. The module is stable and available through
[`wellkit.call`](serialization.md#call-with-json-values).

## Effective monthly ratios

| Function | Required ratios | Returned phases |
| --- | --- | --- |
| `forecast_oil(primary, *, gor, wor, gas_basis)` | GOR in scf/STB and WOR in bbl/bbl | Oil (STB), gas (scf), water (bbl) |
| `forecast_gas(primary, *, cgr, wgr, gas_basis)` | CGR and WGR in bbl/MMscf | Gas (scf), condensate (bbl), water (bbl) |

Supply complete consecutive months with first-of-month labels. For oil, pass
`decline.MonthlyVolume` records, a `production.MonthlyForecast`, a
`production.AvailabilityForecast` or the result of
`production.forecast_monthly_with_fallback`. A monthly forecast contributes only future
intervals. An availability forecast contributes its scenario volumes directly,
so availability is counted once. To use the output of `decline.forecast`,
take `rows[1:]` and convert each row to
`decline.MonthlyVolume(row.month_end.replace(day=1), row.volume_bbl)`.
For gas, supply `GasMonthlyVolume` records in scf.
Both monthly forecasts return `PhaseForecast`, which holds the gas reporting
basis and a tuple of `PhaseForecastRow` records. Use a tuple or list of
`MonthlyRatio` records for a monthly ratio schedule.

```python
from datetime import date
from wellkit import multiphase as mp

february = date(2024, 2, 1)
result = mp.forecast_gas(
    [mp.GasMonthlyVolume(february, 58_000_000)],
    gas_basis=mp.GasStandard(pressure_psia=14.73, temperature_f=60),
    cgr=mp.ConstantRatio("CGR", 4),
    wgr=mp.MonthlyRatios("WGR", [mp.MonthlyRatio(february, 1)]),
)
row = result.rows[0]
assert row.days == 29
assert row.gas.average_rate == 2_000_000
assert row.condensate.volume == 232
assert row.water.cumulative == 58
```

Each present phase carries interval `volume`, `average_rate` per calendar
day, forecast `cumulative` and `volume_unit`. A monthly ratio is effective
over the interval and must be supplied even in a month with zero primary
production. The caller uses the declared gas pressure and temperature basis
for the primary volume and all gas-related ratios. One MMscf is one million
scf. Condensate and oil occupy distinct result fields.

See the [full example](../../examples/multiphase_monthly.py) for both paths and
the [technical contract](../../specs/multiphase-monthly.md) for the formulas,
assumptions and `WellkitError` codes.

To derive historical ratios and project a fitted schedule, use the
[monthly ratio fit API](ratio-fit.md). Delivery checks the basis carried by
projected gas-related ratios and the monthly primary volumes carried by
projected cumulative-axis ratios. See the [delivery checks](ratio-fit.md#delivery-checks)
for when a projected schedule can be reused.

## Water cut

Call `water_cut(oil_bbl=100, water_bbl=300)` to get a water fraction of
`0.75`. Supply oil and water volumes in barrels for the same interval and
surface basis. A water-only interval gives `1.0`. An interval with zero total
liquid gives `None`. Use the volumes in a forecast row's `oil` and `water`
fields to compute that row's water cut.

## Instantaneous ratios

Use `forecast_oil_continuous` or `forecast_gas_continuous` to integrate a
decline curve with two instantaneous ratios. They name their arguments and
return rows like the monthly forecasts. Wrap the curve in
`PrimaryCurve(curve, "STB/day")` for oil or `PrimaryCurve(curve, "scf/day")`
for gas: the curve's numbers are read in that unit. Arps, Schedule, SEPD, PLE,
Duong, LateBDF, ArpsProfile and ProductionCurve are accepted. Supply the first
month, the exclusive first-of-month horizon and the gas reporting conditions.

```python
from datetime import date
from wellkit import decline, multiphase as mp

result = mp.forecast_oil_continuous(
    mp.PrimaryCurve(decline.ArpsProfile(date(2024, 2, 1), 100, 0.01, 0.5), "STB/day"),
    start=date(2024, 2, 1), horizon=date(2024, 4, 1),
    gor=mp.ConstantRatio("GOR", 600), wor=mp.ConstantRatio("WOR", 0.2),
    gas_basis=mp.GasStandard(pressure_psia=14.73, temperature_f=60),
)
```

For each associated phase, pass `ConstantRatio(kind, value)`, in the units of
the monthly interface, or a `PowerRatio` for a ratio that changes with age:

```python
gor = mp.PowerRatio(
    "GOR", origin=date(2024, 1, 1), anchor_days=45, value=600,
    early_slope=-0.3, late_slope=0.7, minimum=500, maximum=900,
)
```

The ratio is `value * (age / anchor_days) ** slope`, kept between `minimum` and `maximum`. The age
is in days since `origin`, which must be before `start`. `early_slope` applies before the anchor
and `late_slope` after it. A slope of 0 keeps the ratio constant, and a slope of 1 makes it
proportional to age. You give the slopes: `PowerRatio` does not fit them or say that the ratio will
keep its trend. Without a `maximum`, a rising ratio has no limit. The forecast does not say
when a limit acts.

`SegmentedTHM`, with or without a terminal, carries no date, so it needs `PrimaryCurve(..., anchor=date)`,
the date of its day 0.

Set `availability` to scale delivered volumes once. Set
`minimum_rate_bbl_day` (oil, in STB/day) or `minimum_rate_scf_day` (gas) to end production
on the first capacity rate at or below the limit. `elapsed_days` locates the stop from forecast start and
`causes` gives the reason. A mid-month stop keeps the delivered volumes
through the cutoff and divides those volumes by the full month's day count
for the row's average rates.

[Oil and gas examples](../../examples/multiphase_continuous.py) ·
[Equations, units, assumptions, and error codes](../../specs/multiphase-continuous.md)

Use a [production clock](production-clock.md) to select calendar or productive
ageing and supply a monthly availability or interruption schedule.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `ContinuousForecast` | Phase volumes and first-stop offset in calendar days from forecast start. | `gas_basis`, `rows`, `elapsed_days`, `causes` |
| `PhaseVolume` | Interval volume, mean calendar-day rate, and forecast cumulative volume. | `volume`, `average_rate`, `cumulative`, `volume_unit` |
