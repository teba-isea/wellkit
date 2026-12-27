# Water influx from a finite aquifer: `wellkit.finite_aquifer`

How much water has a sealed aquifer given your reservoir, when you know the pressure at their boundary over time? Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The method, errors and sources are in the [specification](../../specs/finite-aquifer.md); [`examples/finite_aquifer.py`](../../examples/finite_aquifer.py) runs it.

## Records and functions

- `FiniteRadialAquifer(permeability_m2=, porosity=, viscosity_pa_s=, total_compressibility_per_pa=, thickness_m=, inner_radius_m=, outer_radius_m=, circle_fraction=)`: SI units, no defaults.
- `fetkovich_influx(times_s, boundary_pressures_pa, initial_pressure_pa=, aquifer=)` returns `FetkovichInflux`: `capacity_m3_per_pa`, `productivity_index_m3_s_pa`, `time_constant_s` and one `FetkovichSample` per time.
- `carter_tracy_influx(...)`, same arguments, returns `CarterTracyInflux`: `capacity_m3_per_pa`, `influx_constant_m3_per_pa` and one `CarterTracySample` per time.

Times start at 0 s. Each sample has `cumulative_influx_m3` at reservoir conditions and `time_over_outer_time`.

## Which to use, and how wrong can it be

Both are approximations. One outer time is `r_o^2 phi mu c_t / k`, and `time_over_outer_time` counts how many have passed. Below about 0.3 use `reservoir.aquifer_influx`, the infinite aquifer.

The length of each interval matters as much as the time passed. With intervals of 0.05 to 1 outer time and more than one outer time passed, the median error on a steady decline was 3 % or less for both methods, and the worst 38 %, on the first one or two intervals.

With an interval longer than one outer time, `FetkovichInflux.diagnostics` holds `long_interval`, however large `time_over_outer_time` is:

| Boundary pressure over the long interval | Use | Fetkovich | Carter-Tracy |
| --- | --- | --- | --- |
| changes steadily | `carter_tracy_influx` | 22 to 50 % low after one interval, 4 to 12 % low after four | up to 19 % high after one interval of 2 outer times, 5 % of 5; 0.3 % after four |
| drops at once, then holds | `fetkovich_influx` | within 2 % at 2 outer times and more | 1 to 23 % low after one interval |

Intervals of at most one outer time, from pressures you can defend, avoid the choice. The [error table](../../specs/finite-aquifer.md#errors-against-the-exact-solution) has the other cases.

`outer_radius_m / inner_radius_m` must be from 2.5 to 20 for Fetkovich and from 2.5 to 100 for Carter-Tracy.

## Rejections

| `code` | When |
| --- | --- |
| `unsupported_aquifer`, `invalid_aquifer` | not a `FiniteRadialAquifer`, or a property outside its domain |
| `invalid_time`, `invalid_pressure` | times that do not start at 0 and increase, or pressures that do not match them |
| `invalid_domain` | radius ratio, dimensionless time or compressibility times pressure change out of range |
| `model_range` | a scale or the influx outside floating-point range |
