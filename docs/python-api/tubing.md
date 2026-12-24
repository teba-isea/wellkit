# Tubing pressure and operating points: `wellkit.tubing`

Every function and record is stable, in Python and `wellkit.call`, except `gas_tubing_pressure` and its records, which are [experimental](#free-gas-experimental). The equations, sources and measured errors are in the [specification](../../specs/tubing-flow.md). [`examples/tubing_operating_point.py`](../../examples/tubing_operating_point.py) goes from a deviated heavy oil well with rods to its rate with a pump whose bench curves are read by [`wellkit.pcp`](pcp.md).

Units are in the names. Pressures are absolute. Depth along the hole (`md_ft`) sets friction and true vertical depth (`tvd_ft`) sets weight.

## Pressure along the tubing

- `Station` is a depth with its flowing temperature. You declare the temperature: the library calculates no heat loss.
- `TubingSection` is a length of one diameter and roughness, with an optional centred rod string.
- `FluidPoint` is the fluid at one temperature and pressure. Give one for every pair of the temperatures and pressures you choose, wide enough to cover the well.
- `tubing_pressure(stations, sections, fluid, *, liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi)` returns `TubingPressure`: the pressure at the lower end, its gravity and friction parts, the error of the step and a profile of `ProfilePoint`.

A blend of oil and diluent enters as the density and viscosity of the blend. An emulsion enters as its own viscosity. The library does not estimate it from the water cut, and that viscosity can be many times that of the oil.

Between Reynolds numbers of 2100 and 4000 friction has no established equation. `bottom_pressure_low_psia` then gives the laminar answer and `bottom_pressure_psia` the turbulent one.

`tubing_pressure` is for liquid without free gas, and cannot tell whether yours has any. Compare the pressures of `profile` with the bubblepoint. Below it, gas makes the column lighter and the flow faster, and this pressure is not that of the well.

## Operating points

- `OutflowPoint` is the pressure the tubing needs at one rate, with optional low and high ends. Build it from `tubing_pressure` or, for a well with free gas, from your own curve.
- `PumpPoint` is the rate that a pump delivers while it adds one pressure, with optional ends. The rate is in stock-tank barrels. See [the pump curve](#the-pump-curve).
- `inflow_corners` takes the arguments of `well.calibrate_inflow` and returns the inflow at each combination of the ends of your declared errors: always eight, equal where an error is 0. Each keeps the `diagnostics` of the declared calibration, so they do not say that you declared no error. It has the [limits of the inflow](well.md#what-it-does-not-tell-you), and the corners are not probabilities.
- `operating_points(inflow, outflow, *, inflow_to_node_psi, pressure_tolerance_psi, pump=None, inflow_alternatives=())` returns `OperatingPoints`: every `Crossing` with its stability, or the status that says why there is none, and an `OperatingRange` over your declared errors. `pressure_tolerance_psi` is the error of the outflow as calculated: pass the `step_tolerance_psi` you used. Curves that touch within it give one neutral crossing, with the rates between which they stay that close: two crossings nearer than that are merged. Both tolerances are at most 1 psi. Put a larger error of the outflow in its low and high ends.

`inflow_diagnostics` repeats the reasons that `well.calibrate_inflow` gave to doubt the inflow, such as `single_test`. They apply to every rate of the answer.

An unstable crossing is a balance the well does not hold: a small change of rate moves it away. When `cases_without_stable_crossing` is above 0, your declared errors include a well that does not settle inside the rates searched.

### The pump curve

You give the curve of one pump at one speed, in stock-tank barrels of liquid. A bench curve, such as `pcp.curve_rate` returns, is in barrels at pump conditions:

1. Assume an intake pressure.
2. Divide each rate by the volume that one stock-tank barrel of liquid takes there with its free gas.
3. Solve, and compare `node_pressure_psia` of the crossing with the pressure you assumed. If they differ, convert again at the new one.

The answer balances the curve as you gave it. It does not correct it for the intake pressure found, viscosity, speed or wear, and says so with `pump_curve_not_corrected`.

## Free gas, experimental

`gas_tubing_pressure` takes the arguments of `tubing_pressure`, with a `GasFluidPoint` for each `FluidPoint`, and returns `GasTubingPressure`, with a profile of `GasProfilePoint`. It works only in Python and may change in any minor release. It warns when first accessed, and `wellkit.call` refuses it.

The method is Beggs and Brill. It refuses with `outside_gas_evidence` whatever leaves these ranges:

- liquid viscosity up to 6.557 cP
- tubing of 1 to 11.7 in
- liquid up to 14.3 ft/s and gas up to 98 ft/s, each as if it flowed alone

**A heavy oil with free gas has no answer here.** No measurement was found that says how wrong it would be. If you have a pressure curve from another source, pass it to `operating_points` as `outflow`.

The ranges join separate sets of measurements, so a well inside them can still be far from any. Read `diagnostics`:

- `tubing_size_rests_on_one_well`: gas flows in tubing between 1.5 and 3.82 in, which holds the common sizes. One measured well supports the answer there.
- `slow_liquid_under_fast_gas` and `large_acceleration`: the measured error was largest here.

## Measured error

The rows with gas are those of the experimental function.

| Case | Error |
| --- | --- |
| Printed well of 350 psi, almost all weight | 0.15 psi |
| Printed turbulent friction of 756 psi | 0.3 psi |
| Smooth pipe friction, 18 measured surveys | 0.6 to 3.7 % low |
| Rough pipe friction, 5 measured runs | within 1.7 % |
| Vertical air and water in 3.82 in, 40 measured runs | 17 % mean absolute, 87 % largest |
| The same in 7.80 in, 28 runs | 11 % mean absolute, 28 % largest |
| The same in 11.7 in, 63 runs | 25 % mean absolute, 53 % largest |
| Three gassy light oil wells, pressure drop | 1.5 to 6.1 % high, with assumed fluid correlations |
| Oil well of 33 °API in 2.44 in, pressure drop | 2 to 5 % high, with assumed temperatures and fluid correlations |
| Oil well of 23 °API in 2.99 in, the same | 15 % low, or refused for its viscosity |
| Field wells of a published thesis, by its author | 24 % mean absolute |

With gas, expect errors of tens of percent. They are largest where little liquid flows slowly under fast gas, which is named and not refused. In the 3.82 in pipe, with liquid below 0.65 ft/s and gas above 3.3 ft/s, the calculated gradient was 32 % low on average. `step_error_psi` covers none of this. It is the error of the integration alone and also leaves out a fluid grid that is too coarse.

[The evaluation](../../evaluation/evaluate_tubing_flow.py) reproduces the table and runs the same cases through pyResToolbox and `fluids`.

## What it does not tell you

- The viscosity, gas content or temperature of your fluid. In a heavy oil well they decide the friction.
- The friction of couplings, centralizers, a rod against the wall or a turning rod. The rod string is a smooth cylinder at rest in the centre.
- Whether the well will slug, load up or start by itself. The answer is steady flow at today's inflow.
- Whether the pump can turn, fill or last at the rate, or what torque its rods need.
- Which tubing, pump or speed to choose.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context` holding the value, unit and limit where they apply. Those of stable and experimental functions are listed in the [specification](../../specs/tubing-flow.md#rejections).
