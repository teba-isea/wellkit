# Linear waterflood: `wellkit.waterflood`

Stable, in Python and through [`wellkit.call`](serialization.md#call-with-json-values). No measured flood above an oil to water viscosity ratio of 30 has checked it, and none whose front is known to be stable. The equations, sources and cases are in the [specification](../../specs/linear-waterflood.md). [`examples/linear_waterflood.py`](../../examples/linear_waterflood.py) compares a 1 cP oil with a 300 cP oil in the same rock.

`linear_waterflood` applies Buckley-Leverett theory with Welge's tangent to one homogeneous, horizontal, linear path. A field recovers less: the result leaves out layers, the well pattern, gravity and capillary pressure.

## Inputs

- `RelativePermeabilityPoint(water_saturation, water, oil)` is one row of your curves. Include the row where water is still and the row where oil stops.
- `relative_permeability_source` is `"measured"` for tests on rock of this reservoir, and `"estimated"` for a correlation, an analogue or a history match. Wellkit assumes none; for Corey or LET rows see [relative permeability](relative_permeability.md).
- The three relative errors are fractions, such as 0.2 for 20 %. Pass 0 only when you mean no error. The third is the error of the ratio of water to oil relative permeability.
- `free_gas_saturation` must be 0. Fill-up of gas is not modelled.

Put rows close together where water starts to move. With heavy oil the front falls there.

## Recovery and how to read it

Each `FloodPoint` gives the recovery, average saturation and water cut after the pore volumes you choose. Read `recovery_reading` first:

- `"estimate"`: the recovery of an ideal linear flood. The front is stable by both criteria [below](#is-the-front-stable), and the rows of your table resolve it.
- `"upper_bound"`: the most that the flood could give. Quote the `high` end, not the `value`.

It is `"upper_bound"` for every other front. With heavy oil the front is usually unstable, because water fingers ahead of it. Eleven floods of sand packs in one Stanford report show how far the theory can be:

| Flood | Oil to water viscosity ratio | Water arrived after, pore volumes | Theory | Theory / measured |
| --- | --- | --- | --- | --- |
| 4/1 | 30.45 | 0.248 | 0.434 | 1.75 |
| 3/1 | 30.45 | 0.257 | 0.445 | 1.73 |
| 2/5 | 30.45 | 0.346 | 0.482 | 1.39 |
| 2/2 | 30.45 | 0.440 | 0.474 | 1.08 |
| All eleven | 8.83 to 30.45 | 0.248 to 0.548 | 0.434 to 0.589 | 1.05 to 1.75 |

Until water arrives, the oil recovered equals the water injected, so the theory was almost twice too optimistic about the oil recovered at breakthrough. Four floods at the same viscosity ratio differ this much, so Wellkit gives no correction.

The `low` and `high` ends cover only the errors you declare. The real recovery of an unstable flood can be below `low`.

## Is the front stable?

Published work does not agree on when a front is stable. `stability` therefore compares two ratios of mobility, each with a limit of 1. `front_mobility_ratio` is Hagoort's: water and oil at the front, over oil ahead of it. `end_point_mobility_ratio` is water at residual oil, over the same oil.

| Value | Meaning |
| --- | --- |
| `"unstable"` | `front_mobility_ratio` is above 1, Hagoort's limit |
| `"disputed"` | It is 1 or less, but `end_point_mobility_ratio` is above 1 or unknown. Unstable floods have been published in this range |
| `"stable"` | Both are 1 or less. Only this front can read `"estimate"` |

With declared errors it is the worst case. `"stable"` is no proof: both criteria are disputed, and they are for homogeneous rock. A streak of high permeability can channel water behind a stable front.

## Warnings

| Code | Meaning |
| --- | --- |
| `recovery_overstated_by_unstable_front` | Real recovery is lower and water arrives earlier, by an amount that is not known |
| `front_stability_disputed` | Published criteria disagree about this front, so its recovery is an upper bound |
| `front_not_resolved_by_table` | The front falls at or below the first row where water moves. Breakthrough can be much earlier. Add rows between the two in `front_between_rows` |
| `several_fronts` | The curves give more than one jump, listed in `later_fronts`. Check the rows between them for errors of measurement |
| `relative_permeability_not_measured` | You declared the curves as estimated |
| `viscosity_ratio_beyond_comparison` | The oil to water viscosity ratio is above 30.45, the highest of the measured floods |
| `reservoir_sweep_not_included` | Always present: layers and the well pattern are not in the result |

## Rejections

`not_monotonic`, `saturation_not_covered`, `mobile_initial_water`, `free_gas`, `invalid_relative_permeability`, `invalid_relative_permeability_source` and `invalid_flood` are errors, with the field, value, unit and limit where they apply. Nothing is extrapolated beyond your last row.

## Coarse tables

Rows every 0.05 of saturation gave the recovery of a printed case within 0.005 pore volumes, and the water cut within about 0.01 of its smooth curve. Between rows the water cut moves in short steps.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `FloodEstimate` | A result with the inputs as given, and its lowest and highest value over the errors. | `value`, `low`, `high` |
| `LinearWaterflood` | The front, breakthrough and recovery of a linear flood. | `relative_permeability_source`, `viscosity_ratio`, `recovery_reading`, `stability`, `front_mobility_ratio`, `end_point_mobility_ratio`, `breakthrough_pore_volumes`, `front_water_saturation`, `front_between_rows`, `front_water_cut`, `front_surface_water_cut`, `later_fronts`, `points`, `warnings` |
