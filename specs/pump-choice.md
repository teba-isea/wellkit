# Pump choice from your own list

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

Implemented in `wellkit.pump_choice`. For one rate and one pair of pressures it states, for each progressing cavity pump you list, the speed it needs, its margins to the limits you give, the limits it breaks and what could not be checked. It does not rank, recommend or forecast, holds no catalogue data or pump curve, and does not check rod stress, casing or tubing fit, or elastomer.

It calls `pcp.pump_load` for hydraulic torque and `rods.rod_torque` for rod drag. The discharge pressure is an input, for example from [`tubing.tubing_pressure`](tubing-flow.md) with the viscosity of [`viscosity.viscosity_at`](viscosity.md). Nothing here says what the pump already in a well does at another speed.

## Inputs

| Input | Unit and domain |
| --- | --- |
| `PumpOption.name` | non-empty, unique in the list |
| `displacement_bbl_day_per_rpm` | bbl/d per rpm, above 0 |
| `rated_differential_pressure_psi` | psi, above 0, or `None` when not known |
| `maximum_speed_rpm` | rpm, above 0, or `None` |
| `torque_limit_lbf_ft` | lbf ft, above 0, or `None`; torque of the pump |
| `intake_rate_with_diluent_bbl_day` | bbl/d at intake conditions, above 0: all that goes through the pump, free gas and diluent included |
| `intake_pressure_psia`, `discharge_pressure_psia` | psia, at least 0; discharge not below intake |
| `efficiency_range` | low and high, above 0 and at most 1, from your own tests |
| `friction_share_of_rated_torque` | at least 0; pump friction over hydraulic torque at the rated pressure |
| `rod_sections` | optional `rods.RodSection` list, surface to pump |
| `surface_torque_limit_lbf_ft` | optional, above 0; needs `rod_sections` |

No limit, efficiency or friction has a default.

## Rules

With rate q, displacement D, efficiency range (E1, E2), intake and discharge pressures, rated pressure R and friction share f:

```text
dp = discharge - intake
speed_low = q / (D * E2)
speed_high = q / (D * E1)
hydraulic = V * dp / (2 pi)          pcp.pump_load
friction = f * V * R / (2 pi)        f = 0 gives 0 whether or not R is known
pump_torque = hydraulic + friction
surface_torque = rods.rod_torque at speed_low and at speed_high
margin = limit - need
```

V is D in volume per turn. The speed is the definition of volumetric efficiency solved for speed. Friction as a share of the hydraulic torque at the rated pressure is the convention of the Petroleum Engineering Handbook design example; it is held constant with speed and pressure.

`violates` names a limit broken over the whole efficiency range: `rated_differential_pressure`, `maximum_speed`, `pump_torque_limit`, `surface_torque_limit`. `violates_in_part` names `maximum_speed` or `surface_torque_limit` when only the lower efficiencies break it. A need equal to its limit does not break it. `unknown` names what could not be checked: a limit given as `None`, a pump torque without a rated pressure, and the surface torque when there are no sections, no surface limit, no friction, or the rod drag is outside laminar flow at that speed. Pump friction and rod drag are never negative, so the known part of a torque is a floor for it: hydraulic torque plus friction when known, plus drag when the flow is laminar. A floor above a limit is a violation, not an unknown, although the torque and its margin stay `None` when a part is missing. With a surface limit, a floor already above it at `speed_low` is a violation over the whole range. A surface limit can be in both `violates_in_part` and `unknown`: broken at the lower efficiencies and not settled at the higher ones. A pump can break nothing and still have unknowns.

## Outputs

`PumpComparison`: the differential pressure, one `PumpFit` per option in the given order, and diagnostics. `PumpFit`: both speeds, pressure, speed, pump torque and surface torque margins (speed and surface margins at `speed_high`), hydraulic, friction, pump and surface torques, `violates`, `violates_in_part`, `unknown`. `None` means not known.

Diagnostics: `not_a_recommendation`, `efficiency_declared_not_predicted`, `friction_declared_not_predicted`, `free_gas_must_be_in_intake_rate`, `one_efficiency_range_for_all_pumps`, `casing_and_tubing_fit_not_checked`, `elastomer_not_checked`, and `pump_friction_declared_zero` when the share is 0.

## Uncertainty

No error band is given. The efficiency range is the only spread carried. Slip depends on the pump, its fit, the pressure and the viscosity, and no published equation for it was accepted ([pcp performance](pcp-performance.md)); one range for every listed pump is a simplification. Pump torque here has not been confirmed against measurements: see the same contract. No field case was checked.

## Rejections

`invalid_options`, `repeated_pump_name`, `invalid_name`, `invalid_displacement`, `invalid_rated_pressure`, `invalid_speed`, `invalid_torque_limit`, `invalid_rate`, `invalid_pressure`, `invalid_efficiency_range`, `invalid_friction_share`, `invalid_sections`, `incomplete_surface_torque_inputs`, `numeric_range`. A missing argument is a `TypeError` in Python and an error reply in `wellkit.call`.

## Cases and acceptance

[cases/pump-choice.json](cases/pump-choice.json) holds a synthetic case from 40-digit Decimal arithmetic (relative tolerance 1e-9) and the design example of the handbook: five pumps at 100 m3/d, 85 % efficiency, 13274 kPa of differential pressure and a 350 rpm limit. The source drops pumps A and B for speed, finds only C and D rated above the differential pressure and prints torques for C, D and E. `check_pumps` returns the same pumps as broken or not, and the printed friction, hydraulic and total torques within 0.6 %; the gap is the rounded constant 0.111 of the source. Rod drag, with the couplings given as a second section, agrees within 0.4 N m. The source computes this example by hand formulae; it is not a measurement.

[The tests](../tests/test_pump_choice.py) run both. [The evaluation](../evaluation/evaluate_pump_choice.py) recomputes the handbook tubing pressure with `tubing.tubing_pressure` from the printed well, and compares the installed package with its own arithmetic over a grid.

## Sources and decisions

- Petroleum Engineering Handbook, chapter Progressing Cavity Pumping Systems, design example and Eq. 15.8, as published by [PetroWiki](https://petrowiki.spe.org/PEH:Progressing_Cavity_Pumping_Systems), read in the Internet Archive copy of 2025-01-15.

Decisions of Wellkit: explicit `None` for an unknown limit, one efficiency range per comparison, the split into whole and partial violations, and no order of merit. Left out: the axial load and rod stress of the example, which need the uplift and pump load for each pump (`rods.rod_stress` takes your load).
