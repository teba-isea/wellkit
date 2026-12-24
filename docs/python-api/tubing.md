# Tubing pressure and operating points: `wellkit.tubing`

`inflow_corners` is stable. The rest is experimental and may change in any minor release: no measurement of heavy oil with gas has checked it, and the way a pump curve enters may change. The equations, sources and measured errors are in the [specification](../../specs/tubing-flow.md). [`examples/tubing_operating_point.py`](../../examples/tubing_operating_point.py) goes from a deviated heavy oil well with rods to its rate with a pump whose bench curves are read by [`wellkit.pcp`](pcp.md).

Units are in the names. Pressures are absolute. Depth along the hole (`md_ft`) sets friction and true vertical depth (`tvd_ft`) sets weight.

## Pressure along the tubing

- `Station` is a depth with its flowing temperature. You declare the temperature: the library calculates no heat loss.
- `TubingSection` is a length of one diameter and roughness, with an optional centred rod string.
- `FluidPoint` is the fluid at one temperature and pressure. Give one for every pair of the temperatures and pressures you choose, wide enough to cover the well.
- `tubing_pressure(stations, sections, fluid, *, liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi, outside_gas_evidence=None)` returns `TubingPressure`: the pressure at the lower end, its gravity, friction and acceleration parts, the error of the step and a profile of `ProfilePoint`.

A blend of oil and diluent enters as the density and viscosity of the blend. An emulsion enters as its own viscosity. The library does not estimate it from the water cut, and that viscosity can be many times that of the oil.

Between Reynolds numbers of 2100 and 4000 friction has no established equation. `bottom_pressure_low_psia` then gives the laminar answer and `bottom_pressure_psia` the turbulent one.

With free gas the method is Beggs and Brill, and you must choose what happens outside the ranges where it has been compared with measurements:

- `outside_gas_evidence="reject"` refuses the well.
- `outside_gas_evidence="report"` calculates it and names each range that it leaves in `diagnostics`.

Those ranges end at 6.6 cP. A heavy oil with gas is outside them, and the error of that number is unknown.

## Operating points

- `OutflowPoint` is the pressure the tubing needs at one rate, with optional low and high ends. Build it from `tubing_pressure` or from your own curve.
- `PumpPoint` is the rate that a pump delivers while it adds one pressure, with optional ends. The rate is in stock-tank barrels. Divide a curve in barrels at pump conditions, such as `pcp.curve_rate` returns, by the volume of fluid at the intake per stock-tank barrel, free gas included.
- `inflow_corners` takes the arguments of `well.calibrate_inflow` and returns the inflow at each combination of the ends of your declared errors: always eight, equal where an error is 0. Each keeps the `diagnostics` of the declared calibration, so they do not say that you declared no error. It has the [limits of the inflow](well.md#what-it-does-not-tell-you), and the corners are not probabilities.
- `operating_points(inflow, outflow, *, inflow_to_node_psi, pressure_tolerance_psi, pump=None, inflow_alternatives=())` returns `OperatingPoints`: every `Crossing` with its stability, or the status that says why there is none, and an `OperatingRange` over your declared errors. `pressure_tolerance_psi` is the error of the outflow as calculated: pass the `step_tolerance_psi` you used. Curves that touch within it give one neutral crossing, with the rates between which they stay that close: two crossings nearer than that are merged. Both tolerances are at most 1 psi. Put a larger error of the outflow in its low and high ends.

`inflow_diagnostics` repeats the reasons that `well.calibrate_inflow` gave to doubt the inflow, such as `single_test`. They apply to every rate of the answer.

An unstable crossing is a balance the well does not hold: a small change of rate moves it away. When `cases_without_stable_crossing` is above 0, your declared errors include a well that does not settle inside the rates searched.

## Measured error

| Case | Error |
| --- | --- |
| Smooth pipe friction, 18 measured surveys | 0.6 to 3.7 % low |
| Rough pipe friction, 5 measured runs | within 1.7 % |
| Vertical air and water in 3.82 in, 40 measured runs | 17 % mean absolute, 87 % largest |
| The same in 7.80 in, 28 runs | 11 % mean absolute, 28 % largest |
| The same in 11.7 in, 63 runs | 25 % mean absolute, 53 % largest |
| Three gassy light oil wells, pressure drop | 1.5 to 6.1 % high, with assumed fluid correlations |
| Field wells of a published thesis, by its author | 24 % mean absolute |

With gas, expect errors of tens of percent. They are largest where little liquid flows slowly under fast gas, which `"reject"` does not refuse. In the 3.82 in pipe, with liquid below 0.65 ft/s and gas above 3.3 ft/s, the calculated gradient was 32 % low on average. `step_error_psi` covers none of this. It is the error of the integration alone and also leaves out a fluid grid that is too coarse.

[The evaluation](../../evaluation/evaluate_tubing_flow.py) reproduces the table and runs the same measurements through pyResToolbox.

## What it does not tell you

- The viscosity, gas content or temperature of your fluid. In a heavy oil well they decide the friction.
- The friction of couplings, centralizers, a rod against the wall or a turning rod. The rod string is a smooth cylinder at rest in the centre.
- Whether the well will slug, load up or start by itself. The answer is steady flow at today's inflow.
- Whether the pump can turn, fill or last at the rate, or what torque its rods need.
- Which tubing, pump or speed to choose.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context` holding the value, unit and limit where they apply. The codes are listed in the [specification](../../specs/tubing-flow.md#rejections).
