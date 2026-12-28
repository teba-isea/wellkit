# Deviated and horizontal wells: `wellkit.survey`

Depths from a directional survey, and where the rods press on the tubing. Contract: [survey](../../specs/survey.md). Example: [examples/survey.py](../../examples/survey.py). Python and [`wellkit.call`](serialization.md#call-with-json-values).

`Survey(stations, max_spacing_ft, confirm_degrees=False)` holds `SurveyStation(md_ft, inclination_deg, azimuth_deg)` from 0 ft down.

- `positions(survey, depths_md_ft=)` returns `SurveyPositions`: `tvd_ft`, `north_ft`, `east_ft` and angles at each depth, by minimum curvature. No extrapolation.
- `doglegs(survey)` returns `DoglegProfile`: deg/100 ft of each interval and the `highest`.
- `pump_seat(survey, top_md_ft=, bottom_md_ft=, max_dogleg_deg_per_100ft=)` returns `PumpSeat`. The limit is yours.
- `rod_contact(survey, string, friction_coefficient=, axial_load_at_pump_lbf=, motion=)` returns `RodContact`. `string` is a tuple of `RodOnTubing(section, buoyed_weight_lbf_per_ft, contact_diameter_in, coupling_spacing_ft=None)` from the surface to the pump, with `section` a `rods.RodSection`. `motion` is `"rotating"`, `"pulling"` or `"lowering"`.

## Vertical depth

`tubing.Station(tvd_ft=)`, `well.FluidLevel(level_tvd_ft=)`, `AnnulusGas(deep_temperature_tvd_ft=)` and `annulus_pressure(depth_tvd_ft=, intake_tvd_ft=)` take true vertical depth. **They accept a measured depth without complaint**: if every depth is measured, nothing can notice, and the pressure reads high. Convert each with `positions` first. The example shows 307 psia instead of 195.

## Rods

**Experimental:** `rod_contact` is not validated against measurements of torque or side load. See [status](../status.md#experimental).

While the string turns, add `contact_torque_lbf_ft` to `rods.rod_torque(...).surface_torque_lbf_ft` before `rods.rod_stress` or `torque_margin`, and use `surface_axial_load_lbf` as the surface tension. Contact adds no axial load to a turning string. Buoyed weight is the weight in air times `1 - fluid density / metal density`.

## What it does not tell you

Wear life or the depth of a hole in the tubing: the side force says where rods press and how hard, not how fast anything wears. Nor stiffness, buckling, fatigue, centralizer standoff or liquid drag along the rod. A dogleg is an average between stations. You declare the friction coefficient; none is suggested.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `SurveyPoint` | The well at one measured depth. Depth and offsets are from the first station. | `md_ft`, `tvd_ft`, `north_ft`, `east_ft`, `inclination_deg`, `azimuth_deg` |
| `DoglegInterval` | The arc between two stations: constant curvature by construction. | `top_md_ft`, `bottom_md_ft`, `dogleg_deg_per_100ft`, `bottom_tvd_ft` |
| `ContactElement` | One element between survey stations or rod sections. | `top_md_ft`, `bottom_md_ft`, `inclination_deg`, `dogleg_deg_per_100ft`, `top_axial_load_lbf`, `side_force_lbf`, `side_force_lbf_per_ft`, `side_force_per_coupling_lbf`, `contact_torque_lbf_ft` |
