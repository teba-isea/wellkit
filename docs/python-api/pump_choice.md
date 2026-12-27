# wellkit.pump_choice

**Experimental:** not validated against measurements. Names, rules and defaults may change in any release. See [API stability](../stability.md#experimental).

Which of your progressing cavity pumps can lift a rate, and what stops the others. Field units. Contract: [pump choice](../../specs/pump-choice.md). Example: [examples/pump_choice.py](../../examples/pump_choice.py).

```python
from wellkit import pump_choice

options = [pump_choice.PumpOption("medium", displacement_bbl_day_per_rpm=3.5,
                                  rated_differential_pressure_psi=1800,
                                  maximum_speed_rpm=300, torque_limit_lbf_ft=None)]
result = pump_choice.check_pumps(options, intake_rate_with_diluent_bbl_day=520, intake_pressure_psia=300,
                                 discharge_pressure_psia=1700, efficiency_range=(0.6, 0.85),
                                 friction_share_of_rated_torque=0.2)
```

- `PumpOption(name, displacement_bbl_day_per_rpm, rated_differential_pressure_psi, maximum_speed_rpm, torque_limit_lbf_ft)`. Every field is required; a limit you do not know is `None`.
- `check_pumps(options, *, intake_rate_with_diluent_bbl_day, intake_pressure_psia, discharge_pressure_psia, efficiency_range, friction_share_of_rated_torque, rod_sections=None, surface_torque_limit_lbf_ft=None)` returns `PumpComparison`: `differential_pressure_psi`, `pumps`, `diagnostics`.
- `PumpFit`: `name`, `speed_low_rpm`, `speed_high_rpm`, `pressure_margin_psi`, `speed_margin_rpm`, `hydraulic_torque_lbf_ft`, `pump_friction_torque_lbf_ft`, `pump_torque_lbf_ft`, `pump_torque_margin_lbf_ft`, `surface_torque_low_lbf_ft`, `surface_torque_high_lbf_ft`, `surface_torque_margin_lbf_ft`, `violates`, `violates_in_part`, `unknown`.

## Rejections

`invalid_options`, `repeated_pump_name`, `invalid_name`, `invalid_displacement`, `invalid_rated_pressure`, `invalid_speed`, `invalid_torque_limit`, `invalid_rate`, `invalid_pressure`, `invalid_efficiency_range`, `invalid_friction_share`, `invalid_sections`, `incomplete_surface_torque_inputs`, `numeric_range`.

## What you must supply

The intake rate with any free gas, both pressures (`tubing.tubing_pressure` gives a discharge pressure for liquid), a volumetric efficiency range from your tests, the friction share from your bench test or supplier, and each pump's constant and limits from its maker's sheet.

## What it does not tell you

Which pump to install, a rate at a new speed for the installed pump, slip, rod stress, fit in casing or tubing, or elastomer compatibility.
