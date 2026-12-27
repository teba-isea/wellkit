# wellkit.rods

**Experimental:** not validated against measurements. Names, rules and defaults may change in any release. See [API stability](../stability.md#experimental).

Rod string of a progressing cavity pump. Field units. Contract: [rods](../../specs/rods.md). Example: [examples/rods.py](../../examples/rods.py).

```python
from wellkit import pcp, rods

load = pcp.pump_load(displacement_bbl_day_per_rpm=3.0, intake_pressure_psia=300,
                     discharge_pressure_psia=1500)
string = [rods.RodSection(length_ft=3500, rod_diameter_in=1.25, tubing_inner_diameter_in=3.958,
                          viscosity_cp=1200, fluid_specific_gravity=0.97)]
torque = rods.rod_torque(string, hydraulic_torque_lbf_ft=load.hydraulic_torque_not_shaft_lbf_ft,
                         pump_friction_torque_lbf_ft=150, speed_rpm=200)
```

- `rod_torque(sections, *, hydraulic_torque_lbf_ft, pump_friction_torque_lbf_ft, speed_rpm)` returns `RodTorque`: `surface_torque_lbf_ft`, its three parts, `sections` of `RodSectionTorque` (`drag_torque_lbf_ft`, `top_torque_lbf_ft`, `taylor_number`), `diagnostics`. Sections run from the surface to the pump.
- `rod_stress(*, rod_diameter_in, torque_lbf_ft, axial_load_lbf, yield_strength_psi)` returns `RodStress`: `axial_stress_psi`, `torsional_shear_stress_psi`, `von_mises_stress_psi`, `yield_share`, `diagnostics`.
- `torque_margin(*, torque_lbf_ft, torque_limit_lbf_ft)` returns `TorqueMargin`: `share_of_limit`, `margin_lbf_ft`, `diagnostics`.

## What you must supply

- Pump friction torque, from a bench test or your supplier. It has no default. 0 is accepted, raises `pump_friction_declared_zero`, and gives a lower bound for a real pump.
- Viscosity along the rods at their temperature and water content.
- The axial load for `rod_stress`. It is not computed from the pump geometry.
- The torque limit, with its service factor.

## Refusals

- `rod_drag_not_laminar`: a section's Taylor number reaches 1708, a thin liquid or a high speed for the gap. Check `viscosity_cp` (of the liquid in the tubing at its temperature, diluent included) and `speed_rpm`. If both are right, this method has no drag for that section: take it from another method or your vendor.
- `invalid_sections`, `invalid_length`, `invalid_rod_diameter`, `invalid_tubing_diameter`, `invalid_viscosity`, `invalid_specific_gravity`, `rod_not_inside_tubing`, `invalid_torque`, `invalid_speed`, `invalid_axial_load`, `invalid_yield_strength`, `invalid_torque_limit`, `numeric_range`: the [contract](../../specs/rods.md#rejections) says when.

## What it does not tell you

Fatigue, couplings, buckling, bending, contact with the tubing, centralizer drag, gas, or a non-Newtonian liquid. A yield share below 1 does not show that a rod is safe. No measured torque has been reproduced with this method; the calculated values of a published design example have ([contract](../../specs/rods.md#cases-and-acceptance)).
