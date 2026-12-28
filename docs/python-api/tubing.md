# Tubing pressure and operating points: `wellkit.tubing`

Every function and record is stable, in Python and `wellkit.call`. The equations, sources and measured errors are in the [specification](../../specs/tubing-flow.md). [`examples/tubing_operating_point.py`](../../examples/tubing_operating_point.py) goes from a deviated heavy oil well with rods to its rate with a pump whose bench curves are read by [`wellkit.pcp`](pcp.md).

Units are in the names. Pressures are absolute. Depth along the hole (`md_ft`) sets friction and true vertical depth (`tvd_ft`) sets weight. In a deviated well get `tvd_ft` from [`survey.positions`](survey.md).

## Pressure along the tubing

- `Station` is a depth with its flowing temperature. You declare the temperature: the library calculates no heat loss.
- `TubingSection` is a length of one diameter and roughness, with an optional centred rod string.
- `FluidPoint` is the fluid at one temperature and pressure. Give one for every pair of the temperatures and pressures you choose, wide enough to cover the well.
- `tubing_pressure(stations, sections, fluid, *, liquid_rate_stb_day, wellhead_pressure_psia, step_tolerance_psi)` returns `TubingPressure`: the pressure at the lower end, its gravity and friction parts, the error of the step and a profile of `ProfilePoint`.

A blend of oil and diluent enters as the density and viscosity of the blend. An emulsion enters as its own viscosity. The library does not estimate it from the water cut, and that viscosity can be many times that of the oil.

Between Reynolds numbers of 2100 and 4000 friction has no established equation. `bottom_pressure_low_psia` then gives the laminar answer and `bottom_pressure_psia` the turbulent one.

`tubing_pressure` is for liquid without free gas (see [gas and liquid](#gas-and-liquid)), and cannot tell whether yours has any. Compare the pressures of `profile` with the bubblepoint. Below it, gas makes the column lighter and the flow faster, and this pressure is not that of the well.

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

## Gas and liquid

`gas_liquid_pressure(stations, sections, fluid, *, liquid_rate_stb_day, gas_liquid_ratio_scf_stb, gas_specific_gravity, wellhead_pressure_psia, step_tolerance_psi)` returns `GasLiquidPressure`: the pressure at the lower end of the tubing with free gas, by Beggs and Brill (1973), for flow upward. `fluid` is a grid of `GasLiquidPoint` from your laboratory or PVT model, and `profile` holds `GasLiquidProfilePoint`. The equations, range, sources and measured error are in the [specification](../../specs/gas-liquid-tubing.md), and [`examples/gas_liquid_tubing.py`](../../examples/gas_liquid_tubing.py) runs it.

Where the table dissolves more gas than `gas_liquid_ratio_scf_stb`, as after venting gas, the liquid is read at its bubblepoint and `diagnostics` holds `dissolved_gas_capped_at_ratio`.

On 37 published flowing wells that took no part in choosing the method, the mean error of the pressure drop was 10.4 % (95 % interval 7.0 to 14.1), median 6.7 %. It is not an error bar of your well: your fluid table, temperature and rates have their own errors.

For a well with a progressing cavity pump:

1. Give the depth of the pump discharge as the last station and the gas that goes through the pump as `gas_liquid_ratio_scf_stb`. Gas vented up the casing is not part of it.
2. `bottom_pressure_psia` is the discharge pressure. The pressure the pump must add is that minus the intake pressure, from [`well`](well.md) or a gauge.
3. With a rod string in the tubing this function refuses: no measured well behind it has one. If the pressures stay above the bubblepoint there is no free gas, and `tubing_pressure` takes the rods.

It also refuses rates, diameters, depths and pressures outside those of the measured wells, and liquid above 50 cP where gas fills more than a quarter of the pipe. Extra-heavy oil with much free gas in the tubing has no measured support here.

### The fluid table from correlations

`gas_liquid_fluid` builds the `fluid` table from the gravity of the oil, its gas and the temperatures, so that nobody types nine columns. You name every method.

```python
from wellkit.tubing import Station, TubingSection, gas_liquid_fluid, gas_liquid_pressure

table = gas_liquid_fluid(
    oil_model="black_oil", stock_tank_api=32, gas_specific_gravity=0.75,
    gas_oil_ratio_scf_stb=400, water_fraction=0, temperatures_degf=[100, 175],
    pressures_psia=[150, *range(300, 2801, 200)], surface_tension_dyn_cm=25,
    volume_factor_correlation="standing_1947", dead_oil_correlation="ng_egbogah_1983")
pressure = gas_liquid_pressure(
    [Station(0, 0, 100), Station(5000, 5000, 175)], [TubingSection(5000, 2.441, 0.0006)],
    table.points, liquid_rate_stb_day=500,
    gas_liquid_ratio_scf_stb=table.produced_gas_liquid_ratio_scf_stb,
    gas_specific_gravity=table.gas_specific_gravity, wellhead_pressure_psia=150,
    step_tolerance_psi=1)
print(round(pressure.bottom_pressure_psia), table.correlations)
```

`table.spread` says how far the other correlations lie from yours over the table. In this case the two dead oil correlations differ by 100 % in viscosity and move the bottom pressure by 3 psi; the three volume factors move it by up to 8 psi. Surface tension, which you supply, matters more: 5 instead of 25 dyn/cm lowers it by 37 psi, and 40 raises it by 11. These are sensitivities of one synthetic case, not errors against a well, and [the measured error](#measured-error) used laboratory or published fluids, not this table.

Heavy oil uses `oil_model="heavy_oil"`, a measured dead oil viscosity per temperature and either `bubblepoint_pressures_psia` or `solubility_correlation`. It has no water. The traverse still refuses viscous oil with much free gas.

## Measured error

These rows are for `tubing_pressure` and for the [preview gas function](../../preview/docs/gas-tubing.md), not for `gas_liquid_pressure`.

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

## Choke and liquid loading

```python
from wellkit.tubing import critical_flow_choke, minimum_unloading_rate

choke = critical_flow_choke(correlation="gilbert_1954", choke_size_64ths=32,
                            gas_liquid_ratio_scf_stb=500, wellhead_pressure_psia=800,
                            downstream_pressure_psia=200)
gas = minimum_unloading_rate(model="turner_1969", pressure_psia=500, temperature_degf=100,
                             gas_specific_gravity=0.65, inner_diameter_in=2.441,
                             liquid_density_lb_per_ft3=67, surface_tension_dyn_cm=60)
```

Give the choke a wellhead pressure or a liquid rate. It returns the other, the other three correlations in `alternatives` and the error of the named one on 485 published tests, about 20-23 % on average (none is given under 1000 STB/d). The tests were compiled by Dabiri and others (2024) from eight earlier papers and were not used to fit these four correlations. It is for critical flow: give `downstream_pressure_psia` to have that checked. `minimum_unloading_rate` returns the Turner or Coleman rate and the other one; no error was measured. [Spec](../../specs/choke-and-unloading.md).

## What it does not tell you

- The viscosity, gas content or temperature of your fluid. In a heavy oil well they decide the friction.
- The friction of couplings, centralizers, a rod against the wall or a turning rod. The rod string is a smooth cylinder at rest in the centre.
- Whether the well will slug, load up or start by itself. The answer is steady flow at today's inflow.
- Whether the pump can turn, fill or last at the rate, or what torque its rods need.
- Which tubing, pump or speed to choose.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context` holding the value, unit and limit where they apply. They are listed in the [specification](../../specs/tubing-flow.md#rejections).

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `GasLiquidFluid` | The fluid table of `gas_liquid_pressure`, built from named correlations. | `points`, `produced_gas_liquid_ratio_scf_stb`, `gas_specific_gravity`, `temperatures_degf`, `bubblepoint_pressures_psia`, `correlations`, `spread`, `diagnostics` |
| `CorrelationSpread` | How far another published correlation lies from the one used, over the table. | `quantity`, `other_correlation`, `relative_difference`, `temperature_degf`, `pressure_psia` |
| `ChokeFlow` | Critical gas and liquid flow through a wellhead choke. | `liquid_rate_stb_day`, `wellhead_pressure_psia`, `choke_size_64ths`, `gas_liquid_ratio_scf_stb`, `correlation`, `mean_absolute_error_fraction`, `nine_in_ten_error_fraction`, `median_error_fraction`, `alternatives`, `diagnostics` |
| `ChokeAlternative` | The same choke by another correlation. | `correlation`, `liquid_rate_stb_day`, `wellhead_pressure_psia` |
| `UnloadingRate` | Least gas rate that carries drops of liquid up, at the conditions given. | `gas_rate_mscf_day`, `critical_velocity_ft_per_s`, `model`, `other_model`, `other_gas_rate_mscf_day`, `pressure_psia`, `temperature_degf`, `z_factor`, `gas_density_lb_per_ft3` |
