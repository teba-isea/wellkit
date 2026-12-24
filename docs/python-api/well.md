# Pumping wells: `wellkit.well`

Experimental. It may change in any minor release: the methods have published cases but no check against field gauges, and no heavy oil case. The method, sources and rejections are in the [specification](../../specs/well-inflow.md); [`examples/well_inflow.py`](../../examples/well_inflow.py) goes from a fluid level to a maximum rate.

Units are in the names. Depths are true vertical below a datum you name. Pressures you pass are `gauge` or `absolute` as declared, with the atmosphere in psia; pressures returned are absolute.

## From a fluid level to a pressure

- `FluidLevel` holds one dated survey: level, datum, casing pressure and basis, atmosphere and, optionally, tubing pressure. Tubing pressure is reported back and enters no calculation.
- `annulus_pressure(level, depth_tvd_ft=, intake_tvd_ft=, oil_gradient_psi_per_ft=, effective_oil_fraction=, gradient_below_intake_psi_per_ft=None)` returns `AnnulusPressure`. Gas rising through the annular liquid lightens it: you declare the fraction, and 1 means no gas. `gas_free_pressure_psia` shows what the same level would give without gas.
- `annulus_pressure_two_levels(first, second, depth_tvd_ft=, intake_tvd_ft=, gradient_below_intake_psi_per_ft=None)` measures the gaseous gradient from two stabilized levels and returns `TwoLevelPressure`, with the change of pressure per foot of each level. Prefer it when gas is significant and the two levels are far apart: close levels amplify survey error.

## From tests to inflow

- `WellTest` is a dated test: liquid rate, water cut and flowing bottomhole pressure in psia.
- `calibrate_inflow(tests, reservoir_pressure_psia=, bubblepoint_pressure_psia=, reservoir_pressure_uncertainty_psi=, bottomhole_pressure_uncertainty_psi=, rate_uncertainty_fraction=)` returns `Inflow`, with the productivity index, the maximum liquid rate and both ends of their ranges. The range covers only the pressure and rate errors you declare, not the bubblepoint or disagreement between tests (`Inflow.tests`). A bubblepoint of 0 gives the straight line.
- `Inflow.diagnostics` names reasons to doubt the answer and changes no number: `single_test`, nothing checks the only test; `no_declared_uncertainty`, equal low, middle and high values because you declared no error; `tests_disagree`, no single index lies inside every test's range for the declared errors, a Wellkit rule. An empty tuple does not say the tests are good: every test you pass is used, so leave out those you do not trust. See [doubtful data](../../specs/well-inflow.md#doubtful-data).
- `inflow_rate(inflow, bottomhole_pressure_psia=)` returns `InflowRate`: liquid, oil and water.

## What it does not tell you

- The effective oil fraction. Read it from your correlation or measure it with two levels. The widely used correlation of McCoy and coauthors was built on 32 to 43 degrees API, is reported to underestimate liquid by about 10 points below 15 degrees API, and can be far off in gassy wells.
- Whether the annulus is stabilized, or whether the level you read is the liquid top.
- The gas column is a field approximation with no stated range.
- Water is applied to Vogel's curve as total liquid up to any water cut you give. The sources that state the substitution report it valid up to a water cut of 97 %; Wellkit has not checked that bound and does not enforce it.
- A rate uncertainty `u` is relative to the reading: the range runs from `1 - u` to `1 + u` times each tested rate. If your meter's error `e` is relative to the true rate, the truth lies between `q/(1 + e)` and `q/(1 - e)` of a reading `q`, and `u = e` misses the upper end by `q e^2/(1 - e)`. Declare `u = e/(1 - e)` to cover it: 11.1 % for a 10 % meter.
- Inflow below the bubblepoint follows Vogel's curve, derived for solution-gas drive. Water drive, gas-cap drive, viscous heavy oil and damaged or stimulated wells are outside that derivation. Water is added to the curve as total liquid, a published extension, and the water cut is held at the tested value.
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

With the two-level method the spacing between the levels sets the error. Same well, levels measured at 800 ft and either 2400 ft (wide) or 950 ft (narrow), pressure error at the 3500 ft intake:

| Error in the second level | Wide spacing | Narrow spacing |
| --- | --- | --- |
| 30 ft shallower / deeper | +14 / -14 psi | +196 / -131 psi |

A rate error passes one to one. A pressure error matters more as the drawdown gets smaller, and the oil fraction matters most when the column of gaseous liquid is tall.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context` holding the value, unit and limit where they apply. The codes are listed in the [specification](../../specs/well-inflow.md#rejections).
