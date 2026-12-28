# Pumping wells: `wellkit.well`

Stable, in Python and through [`wellkit.call`](serialization.md#call-with-json-values). Stable means that the calculation is checked and will not change without notice. It does not mean that a pressure from a fluid level is accurate: read [how wrong it can still be](../../specs/well-inflow.md#how-wrong-can-the-pressure-still-be). The method, sources and rejections are in the [specification](../../specs/well-inflow.md); [`examples/well_inflow.py`](../../examples/well_inflow.py) goes from a fluid level to a maximum rate.

Units are in the names. Depths are true vertical below a datum you name. Pressures you pass are `gauge` or `absolute` as declared, with the atmosphere in psia; pressures returned are absolute.

## From a fluid level to a pressure

- `FluidLevel` holds one dated survey: level, datum, casing pressure and basis, atmosphere and, optionally, tubing pressure. Tubing pressure is reported back and enters no calculation.
- `AnnulusGas(gas_specific_gravity=, surface_temperature_f=, deep_temperature_f=, deep_temperature_tvd_ft=)` is the gas above the liquid. You supply all four. Without them the call is refused: no gravity or temperature is assumed. `co2_h2s_n2_mole_fraction=` is optional: the sum of CO2, H2S and nitrogen. It changes no number and opens the range for lean gas below.
- `annulus_pressure(level, gas=, depth_tvd_ft=, intake_tvd_ft=, oil_gradient_psi_per_ft=, effective_oil_fraction=, gradient_below_intake_psi_per_ft=None)` returns `AnnulusPressure`. `diagnostics` holds `level_below_intake` when the liquid level is deeper than the pump intake. The number does not change. A pump cannot hold the level below its own intake for long, so this often means that a measured depth was given as a vertical one: in a deviated well, convert both with the same survey, with [`survey.positions`](survey.md). If both are measured depths nothing is flagged. Gas rising through the annular liquid lightens it: you declare the fraction, and 1 means no gas. `gas_free_pressure_psia` shows what the same level would give without gas.
- `annulus_pressure_two_levels(first, second, gas=, depth_tvd_ft=, intake_tvd_ft=, gradient_below_intake_psi_per_ft=None)` measures the gaseous gradient from two stabilized levels and returns `TwoLevelPressure`, with the change of pressure per foot of each level. Prefer it when gas is significant and the two levels are far apart: close levels amplify survey error.

### The gas column

It integrates the weight of a real gas over depth, with Z from the same correlation as `fluids.gas_from_gravity`.

**A gas outside both of these ranges is refused** with `gas_outside_range`. The error names the range that applied in `tier`, `any_gas` or `lean_gas`, with the value reached and the limit:

| Range | The gas | Limit | Largest error found, percent of the gas column |
| --- | --- | --- | --- |
| Any gas | gravity 0.55 to 1.68 | 0.010 psi/ft anywhere in the column | 6 for casing gases, 10 for any gas tried |
| Lean gas | gravity up to 0.62, `co2_h2s_n2_mole_fraction` declared and up to 0.02, no temperature below 65 °F | reduced pressure of 15, about 10,100 psia, anywhere in the column | 5 |

In the range for any gas, 0.010 psi/ft is 10 psi for each 1,000 ft. The highest casing pressure depends on the gas and the temperatures. Rounded, for a gas that warms by 1.5 °F for each 100 ft over a column of 3,000 ft:

| Gas gravity | 80 degF at surface | 120 degF at surface |
| --- | --- | --- |
| 0.554 | 477 psig | 518 psig |
| 0.65 | 402 psig | 437 psig |
| 0.80 | 320 psig | 349 psig |
| 1.00 | 246 psig | 270 psig |
| 1.20 | too cold | 215 psig |

A longer column of heavy gas, or a colder one, allows less: for gravity 1.0 from 120 °F the limit is 261 psig over 10,000 ft.

Up to 0.010 psi/ft the column was within 6 % of an equation of state for casing gases of gravity 0.55 to 1.04, and within 10 % for every gas tried. The largest error is therefore 1 psi for each 1,000 ft. Largest error by gas and casing pressure, in percent of the column:

| Gas | Gravity | 0 psig | 100 psig | 200 psig | 300 psig | At the limit |
| --- | --- | --- | --- | --- | --- | --- |
| Methane | 0.554 | 0.0 | 0.2 | 0.3 | 0.3 | 1.2 |
| Lean | 0.61 | 0.1 | 0.3 | 0.6 | 0.8 | 1.4 |
| Medium | 0.69 | 0.1 | 0.6 | 1.2 | 1.6 | 2.6 |
| Rich | 0.80 | 0.1 | 1.1 | 2.2 | 2.4 | 4.0 |
| Heavy | 1.04 | 0.2 | 2.2 | 4.4 | refused | 6.0 |
| Ethane | 1.04 | 0.3 | 2.5 | 5.2 | refused | 7.0 |
| Propane | 1.52 | 0.5 | 4.9 | refused | refused | 8.8 |
| 10 % CO2 | 0.71 | 0.0 | 0.1 | 0.2 | 0.4 | 1.2 |
| 40 % CO2 | 0.99 | 0.1 | 0.9 | 1.8 | refused | 2.9 |
| CO2 | 1.52 | 0.3 | 2.3 | refused | refused | 4.0 |
| H2S | 1.18 | 0.2 | 1.6 | 3.3 | refused | 3.7 |
| 20 % N2 | 0.70 | 0.1 | 0.4 | 0.9 | 1.5 | 2.9 |
| Nitrogen | 0.97 | 0.4 | 3.1 | 6.1 | refused | 9.5 |

In the range for lean gas the error is a percentage of a larger column: 4.1 % at 2,000 psig over 10,000 ft is 30 psi. Largest error by gas and casing pressure, for columns up to 60,000 ft:

| Lean gas | Gravity | 300 psig | 800 psig | 1,250 psig | 1,500 psig | 2,000 psig | 6,000 psig |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Methane | 0.55 | 0.3 | 2.0 | 2.1 | 2.1 | 2.1 | 1.1 |
| Methane and ethane | 0.62 | 2.5 | 4.4 | 4.1 | 4.5 | 4.2 | 1.1 |
| Methane and butane | 0.62 | 1.1 | 1.0 | 1.4 | 1.5 | 1.3 | 0.6 |
| C1 to C5 | 0.62 | 2.2 | 3.7 | 3.4 | 3.8 | 3.6 | 0.8 |
| Methane, ethane, 2 % H2S | 0.62 | 1.8 | 3.8 | 3.7 | 4.0 | 4.1 | 1.6 |
| Methane, 2 % N2 | 0.56 | 1.1 | 4.2 | 4.0 | 3.6 | 3.0 | 1.3 |
| Methane, 2 % CO2 | 0.57 | 1.0 | 3.2 | 3.3 | 3.0 | 2.5 | 0.3 |

- The library does not correct for CO2, H2S or N2. The first error table shows what they cost at low pressure. At high pressure they cost more: 23 % of undeclared nitrogen at 1,500 psia and 35 °F is a 22 % error.
- **`co2_h2s_n2_mole_fraction` is trusted.** The function cannot check it, and a value that is too low opens the range for lean gas with no warning. Methane with 16 % nitrogen declared as 0.02 reads 15 % high: 68 psi at the bottom of a 10,000 ft column at 1,500 psig and a constant 65 °F. Leave it out unless a gas analysis gives it.
- The range for lean gas is for hydrocarbon gas. One rich in hydrogen can read about 13 % high there, also with no warning.
- A heavy gas must be warm: at least 2 °F for gravity 0.8, 52 °F for 1.0 and 95 °F for 1.2. A colder one is refused with `gas_outside_range`.
- `diagnostics` never names condensation in the range for lean gas, because it starts at 65 °F. That does not rule it out for a gas with a tail of pentane or heavier.
- `diagnostics` holds `gas_may_condense` when a usual casing gas of that gravity would drop liquid somewhere in the column. The pressure is then that of the gas without condensation. A gas with an unusual tail of pentane or heavier can condense earlier, without the code.
- The deep temperature must reach the liquid. Otherwise the call is refused with `gas_temperature_not_covered`.
- If you do not know the gravity, compute both ends of its range. With 60 psig of casing pressure, 0.1 of gravity moves the pressure by 0.8 psi for a level at 2,900 ft.
- A two-level test that pushes the level down by thousands of feet can need more casing pressure than the limit allows. Unless the gas is lean, stop at a lower pressure or use a downhole gauge.

## From tests to inflow

- `WellTest` is a dated test: liquid rate, water cut and flowing bottomhole pressure in psia.
- `calibrate_inflow(tests, reservoir_pressure_psia=, bubblepoint_pressure_psia=, reservoir_pressure_uncertainty_psi=, bottomhole_pressure_uncertainty_psi=, rate_uncertainty_fraction=)` returns `Inflow`, with the productivity index, the maximum liquid rate and both ends of their ranges. The range covers only the pressure and rate errors you declare, not the bubblepoint or disagreement between tests (`Inflow.tests`). A bubblepoint of 0 gives the straight line.
- `Inflow.diagnostics` names reasons to doubt the answer and changes no number: `single_test`, nothing checks the only test; `no_declared_uncertainty`, equal low, middle and high values because you declared no error; `tests_disagree`, no single index lies inside every test's range for the declared errors, a Wellkit rule; `water_cut_above_97_percent`, a test above that water cut with a bubblepoint above 0. An empty tuple does not say the tests are good: every test you pass is used, so leave out those you do not trust. See [doubtful data](../../specs/well-inflow.md#doubtful-data).
- `inflow_rate(inflow, bottomhole_pressure_psia=)` returns `InflowRate`: liquid, oil and water.

## What it does not tell you

- The effective oil fraction. Read it from your correlation or measure it with two levels. The widely used correlation of McCoy and coauthors was built on 32 to 43 degrees API, is reported to underestimate liquid by about 10 points below 15 degrees API, and can be far off in gassy wells.
- Whether the annulus is stabilized, or whether the level you read is the liquid top.
- Whether foam stands above the liquid, or water stands above the intake. Either can move the pressure by more than every other error here.
- Whether Vogel's curve holds with water. Vogel says it is not valid when oil, gas and water flow together. Later sources apply it to total liquid and report it up to a water cut of 97 %. Above that the result carries `water_cut_above_97_percent` and the number does not change. Wellkit has not checked that bound.
- A rate uncertainty `u` is relative to the reading: the range runs from `1 - u` to `1 + u` times each tested rate. If your meter's error `e` is relative to the true rate, the truth lies between `q/(1 + e)` and `q/(1 - e)` of a reading `q`, and `u = e` misses the upper end by `q e^2/(1 - e)`. Declare `u = e/(1 - e)` to cover it: 11.1 % for a 10 % meter.
- Inflow below the bubblepoint follows Vogel's curve, derived from simulations of 21 solution-gas drive conditions, with bubblepoints of 2130 and 3000 psi and oil of about 0.5 to 3 cP. Vogel expects errors up to about 20 %. Water drive, gas-cap drive, viscous heavy oil and damaged or stimulated wells are outside that derivation. Water is added to the curve as total liquid, a published extension, and the water cut is held at the tested value.
- What a pump delivers, its slip, or the flow in the tubing.

## Relation to `reservoir.productivity`

`wellkit.reservoir.productivity` predicts an index from drainage geometry and rock and fluid properties, in m3 of reservoir volume per second per Pa, for single-phase flow. `calibrate_inflow` measures one from tests, in stock-tank barrels of liquid per day per psi. To compare them, divide the geometric index by the formation volume factor and convert: 1 m3/(Pa s) is 3.747e9 barrels per day per psi.

## How field errors move the result

Two synthetic wells with reservoir pressure 1500 psia, bubblepoint 1100 psia, maximum 809 STB/d, intake at 3500 ft, casing 60 psig, oil gradient 0.42 psi/ft and effective oil fraction 0.7. The values are the change of the maximum rate, from [`evaluation/evaluate_well_inflow.py`](../../evaluation/evaluate_well_inflow.py).

| Error | Drawdown 1243 psi | Drawdown 630 psi |
| --- | --- | --- |
| Level 30 ft deeper / shallower | -0.3 % / +0.3 % | -1.2 % / +1.2 % |
| Level 100 ft deeper / shallower | -0.9 % / +1.0 % | -3.7 % / +4.1 % |
| Rate 10 % low / high | -10 % / +10 % | -10 % / +10 % |
| Oil fraction 0.1 low / high | -0.8 % / +0.9 % | -12.5 % / +19.1 % |
| Casing pressure 10 psi low / high | -0.4 % / +0.4 % | -1.3 % / +1.4 % |
| Gas gravity 0.1 low / high | below 0.1 % | below 0.1 % |

With the two-level method the spacing between the levels sets the error. Same well, levels measured at 800 ft and either 1600 ft (wide) or 950 ft (narrow), pressure error at the 3500 ft intake:

| Error in the second level | Wide spacing | Narrow spacing |
| --- | --- | --- |
| 30 ft shallower / deeper | +30 / -28 psi | +196 / -131 psi |

A rate error passes one to one. A pressure error matters more as the drawdown gets smaller, and the oil fraction matters most when the column of gaseous liquid is tall.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context` holding the value, unit and limit where they apply. The codes are listed in the [specification](../../specs/well-inflow.md#rejections).

## `static_gas_column`

Bottom pressure of a shut-in gas well, or of dry gas in an annulus without liquid, up to 5000 psia: `static_gas_column(surface_pressure_psia=2000, gas_specific_gravity=0.65, surface_temperature_degf=80, bottom_temperature_degf=180, depth_tvd_ft=8000)`. Dry sweet gas only. The largest error against a reference equation of state ran from 0.5 % (lean gas) to 2.9 % (gravity 0.81), and 7.5 % where `may_condense` ([spec](../../specs/static-gas-column.md)).

`calibrate_inflow` may be called without the three uncertainties (all or none): no range is given and `diagnostics` says so.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `StaticGasColumn` | Pressure under a column of dry sweet gas at rest. | `surface_pressure_psia`, `bottom_pressure_psia`, `gas_column_psi`, `depth_tvd_ft`, `surface_temperature_degf`, `bottom_temperature_degf`, `gas_specific_gravity`, `diagnostics` |
| `FittedTest` | One test against the fitted curve. | `date`, `productivity_index_stb_day_per_psi`, `fitted_liquid_rate_stb_day` |
