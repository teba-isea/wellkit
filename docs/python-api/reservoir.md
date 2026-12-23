# `wellkit.reservoir`

Single-phase closed-tank physics. A well spec gives a pseudo-steady-state (PSS) productivity J. A tank with storage S and constant J turns a bottomhole pressure into average pressure, rate and cumulative volume. The module also covers pressure schedules, tabulated S(p) and J(p), physical type-curve fits, the Fetkovich radial transient rate and dimensionless aquifer responses.

Tank forecasts, schedules and fits use reservoir volumes. The radial transient route `radial_surface_rate` reports surface m³/s using the supplied formation volume factor B. Keep that basis with every stored rate. Choose the geometry and fluid inputs explicitly. Rejections raise `wellkit.WellkitError`, usually with a stable `error.code`. All results are frozen dataclasses, and `dataclasses.asdict` turns each one into JSON-ready data.

| Operation | Computes | Specification |
| --- | --- | --- |
| [`productivity`](#productivity) | J and geometry terms of a well spec | [vertical](../../specs/pvt-vertical-coverage.md), [horizontal](../../specs/pvt-horizontal-coverage-contract.md), [fractured](../../specs/pvt-fracture-coverage-contract.md) |
| [`forecast`](#forecast) | Closed tank at constant pwf with constant J and S | [pvt-pss-material-balance](../../specs/pvt-pss-material-balance.md) |
| [`forecast_tabulated`](#forecast_tabulated) | Closed tank with tabulated S(p) and J(p) | [pvt-pss-variable](../../specs/pvt-pss-variable.md) |
| [`schedule`](#schedule) | Closed tank under step or ramp pwf intervals | [pvt-pressure-schedules](../../specs/pvt-pressure-schedules.md) |
| [`fit`](#fit) | Bounded S or J,S fit to rate, pressure or cumulative data | [pvt-physical-typecurve-observables](../../specs/pvt-physical-typecurve-observables.md) |
| [`radial_rate`, `radial_surface_rate`, `radial_mean_rate`](#radial-transient) | Constant-pwf radial rate, infinite exterior | [fetkovich-radial](../../specs/fetkovich-radial.md) |
| [`aquifer_response`](#aquifer_response) | Dimensionless Wd or pD, infinite or sealed exterior | [pvt-aquifer-coverage-contract](../../specs/pvt-aquifer-coverage-contract.md) |

Units are SI (Pa, m3, s, m2, Pa*s) everywhere except `schedule`, which takes declared units.

## Well specs

A well spec is a frozen keyword-only record. `Well` is the union of the eight specs. All lengths are positive.

| Spec | Fields | Domain |
| --- | --- | --- |
| `VerticalDisk` | `permeability_m2, thickness_m, viscosity_pa_s, well_radius_m, drainage_radius_m, skin` | Centered well in a sealed disk; `drainage_radius_m > well_radius_m`; total resistance > 0 |
| `VerticalRectangle` | `permeability_m2, thickness_m, viscosity_pa_s, well_radius_m, side_x_m, side_y_m, skin` | Centered line source; long/short side ≤ 4; `well_radius_m / short side ≤ 1e-3` |
| `HorizontalIsotropic` | `permeability_m2, viscosity_pa_s, box_x_m, box_y_m, thickness_m, well_length_m, well_radius_m` | Babu-Odeh full penetration: `well_length_m == box_y_m`; 5 ≤ a/h ≤ 20; b/h ≥ 10; 1e-6 ≤ rw/h ≤ 1e-3 |
| `HorizontalAnisotropic` | `permeability_x_m2, permeability_z_m2`, then as `HorizontalIsotropic` without `permeability_m2` | Full penetration; 1 ≤ kx/kz ≤ 100; scaled aspect, length and radius in the isotropic window. pwf is the mean of the perimeter extrema |
| `HorizontalPartial` | as `HorizontalIsotropic` | Babu-Odeh Case 1: 0.5 ≤ L/b ≤ 1; a ≥ 0.75 b. pwf is at the well midpoint |
| `FracturedSlabs` | `permeability_m2, area_per_side_m2, half_spacing_m, viscosity_pa_s` | Infinite-conductivity fracture between two equal closed slabs |
| `FracturedRectangle` | `permeability_m2, fracture_conductivity_m3, half_width_m, half_length_m, thickness_m, viscosity_pa_s` | Full-span finite-conductivity fracture; 1/4 ≤ half_width/half_length ≤ 4; 0.01 ≤ kf·w/(k·H) ≤ 1e6 |
| `ConstantProductivity` | `productivity_m3_per_pa_s` | A J you already have, finite and ≥ 0 |

The three horizontal specs stay separate because each defines the representative bottomhole pressure differently. Anisotropy with partial penetration is not supported.

## `productivity`

```python
productivity(well: Well) -> Productivity
```

Returns `Productivity(well, productivity_m3_per_pa_s, terms)`. `terms` maps the geometry quantities behind J to their values, for example `total_resistance` and `dietz_shape_factor` for `VerticalRectangle`, `restricted_entry_skin` for `HorizontalPartial`, or `resistance_pa_s_per_m3` for the fractured specs. `terms` is empty for `ConstantProductivity`.

The constant-property `VerticalRectangle` mode is stable in Python and JSON.
It gives J in reservoir m³/(Pa·s). Its input and result records can be serialized
with the [envelope API](serialization.md). Other well modes warn when called.
See the [rectangle contract](../../specs/pvt-vertical-rectangle.md) and
[installed API example](../../examples/vertical_rectangle_productivity.py).

For `VerticalRectangle`, `Productivity.terms` contains these entries.

| Key | Unit | Meaning |
| --- | --- | --- |
| `area_m2` | m² | Product of the drainage rectangle sides |
| `aspect_ratio` | Dimensionless | Longer side divided by shorter side |
| `equal_area_radius_m` | m | Radius of a circle with the same drainage area |
| `dietz_shape_factor` | Dimensionless | Centered rectangular drainage shape factor |
| `geometric_resistance` | Dimensionless | PSS flow resistance from the geometry |
| `total_resistance` | Dimensionless | Geometric resistance plus skin |

Main rejections: a domain bound above is violated (`aspect_domain`, `unsupported_aspect_ratio`, `penetration_domain`, `conductivity_window`, and similar), a nonpositive total resistance, or J that cannot be represented. An unknown spec type raises `unsupported_well`.

## `forecast`

```python
forecast(well, times_s, *, initial_pressure_pa, bottomhole_pressure_pa, storage_m3_per_pa) -> Forecast
```

Solves `S dp/dt = -J (p - pwf)` analytically. `times_s` is elapsed seconds, each ≥ 0. Returns `Forecast(productivity, states)`. Each `PSSState` has `time_s`, `average_pressure_pa`, `rate_m3_per_s` and `cumulative_m3`. This is a lumped PSS closure. It is not a transient solution and does not say when PSS starts.

Rejections: `0 ≤ pwf ≤ initial pressure` fails (`invalid_pressure`), `storage_m3_per_pa ≤ 0`, a negative time, or any invalid well spec.

```python
from wellkit import reservoir

well = reservoir.VerticalDisk(permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001,
                              well_radius_m=1, drainage_radius_m=10, skin=1)
result = reservoir.forecast(well, [0, 286.19596755531995], initial_pressure_pa=3e7,
                            bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-5)
result.productivity.productivity_m3_per_pa_s   # 2.4219320295837645e-08
result.states[1]   # PSSState(time_s=286.19..., average_pressure_pa=20000000.0,
                   #          rate_m3_per_s=0.2421932029583765, cumulative_m3=100.0)
```

## `forecast_tabulated`

```python
forecast_tabulated(times_s, *, table, initial_pressure_pa, bottomhole_pressure_pa,
                   inventory_reference_pressure_pa, time_atol_s=1e-10, time_rtol=1e-11,
                   pressure_atol_pa=1e-8, pressure_rtol=1e-11, max_evaluations=30000,
                   max_depth=20, max_iter=100) -> VariablePSSResult
```

Solves `S(p) p' = -J(p) (p - pwf)` with piecewise-linear S and J between `ConstitutivePoint(pressure_pa, storage_m3_per_pa, productivity_m3_per_pa_s)` rows. Rows must be in strictly increasing pressure, with at least two of them. Inventory is the integral of S from `inventory_reference_pressure_pa` to p. The table is never extrapolated.

The result has `status`, `states`, `method`, `evaluations`, `iterations` and `inventory_reference_pressure_pa`. When `status == "converged"`, `states` holds one `VariablePSSState(time_s, pressure_pa, rate_m3_per_s, cumulative_m3, inventory_m3, estimated_time_error_s)` per time. Otherwise `states` is `None` and `status` names the cause: `outside_table`, `time_domain_limit` (J t/S > 60), `evaluation_limit`, `quadrature_limit`, `root_limit` or `precision_limit`. No partial results are returned.

The default controls are the spec's values. They were run on the spec fixture and on the field-scale case below, which converged in about 2 s.

Exceptions: `initial_pressure_pa` or the reference outside the table (`pressure_outside_table`), an unordered table, nonpositive S or J, invalid tolerances, or budgets.

```python
table = [reservoir.ConstitutivePoint(5e6, 8e-4, 2e-9),
         reservoir.ConstitutivePoint(1.5e7, 1e-3, 3e-9),
         reservoir.ConstitutivePoint(3e7, 1.2e-3, 4e-9)]
r = reservoir.forecast_tabulated([86400], table=table, initial_pressure_pa=2.5e7,
                                 bottomhole_pressure_pa=1e7, inventory_reference_pressure_pa=5e6)
r.status                     # 'converged'
r.states[0].pressure_pa      # 21381970.321792673
r.states[0].cumulative_m3    # 4013.166043619044
```

## `schedule`

```python
schedule(queries, *, intervals, initial_pressure, storage, productivity, flow_mode, units) -> ScheduleEvaluation
```

Constant J and S under contiguous `PressureInterval(start, stop, pressure_start, pressure_stop)` intervals of absolute bottomhole pressure. A step interval has `pressure_start == pressure_stop`. A ramp interval varies linearly between them. Adjacent intervals may jump. `queries` are `(time, side)` pairs with `side` either `"left"` or `"right"` of that time. `flow_mode="production_only"` rejects any negative drawdown anywhere in the schedule. `"signed"` allows injection.

`units = ScheduleUnits(volume, time, pressure)` declares the units of every argument and result. `pressure` must be `"Pa"` (then volume `"m3"` and time `"s"`) or `"psia"`, with any consistent volume and time labels.

Each `PressureState` has `time, side, flowing_pressure, reservoir_pressure, rate, cumulative, pressure_drop`. Pressure and cumulative are continuous at jumps. Rate may jump.

Rejections: non-contiguous intervals, an empty schedule, a query outside the schedule or on an undefined endpoint side, a negative differential under `production_only`, or a scaled duration J·Δt/S > 10000.

```python
units = reservoir.ScheduleUnits(volume="m3", time="s", pressure="Pa")
s = reservoir.schedule([(5, "left"), (5, "right")],
    intervals=[reservoir.PressureInterval(0, 5, 100, 100), reservoir.PressureInterval(5, 10, 50, 50)],
    initial_pressure=200, storage=10, productivity=2, flow_mode="production_only", units=units)
[st.rate for st in s.states]   # [73.57588823428847, 173.57588823428847]
```

## `fit`

```python
fit(observations, *, well, parameters, initial_pressure_pa, bottomhole_pressure_pa,
    fit_start_s, fit_stop_s) -> PhysicalFit
```

This is a bounded least-squares fit of the closed-tank model with fixed pressures. The type of the observation records sets the observable. `parameters` sets what is fitted.

| Observations | `parameters` | Wells | Residual |
| --- | --- | --- | --- |
| `RateObservation(time_s, rate_m3_per_s, selected=True)` | `FitStorage(storage_bounds_m3_per_pa)` | `VerticalDisk`, `HorizontalIsotropic` | m3/s |
| `RateObservation` | `FitProductivityAndStorage(productivity_bounds_m3_per_pa_s, storage_bounds_m3_per_pa)` | `VerticalDisk` | m3/s |
| `PressureObservation(time_s, average_pressure_pa, selected=True)` | `FitStorage` | `VerticalDisk` | Pa |
| `CumulativeObservation(time_s, cumulative_m3, selected=True)` | `FitProductivityAndStorage` | `VerticalDisk` | m3 |

Average pressure observes only J/S, so pressure fits keep J fixed. Cumulative volume is counted from model time zero. Rows that are not selected, have a `None` value, or fall outside `[fit_start_s, fit_stop_s)` are excluded and counted. A J fit changes only the well's permeability.

`PhysicalFit` fields:
- `observable` and `fitted_parameters`.
- `well`, the fitted spec, which you can pass back to `forecast`.
- `productivity_m3_per_pa_s`, `storage_m3_per_pa` and `decay_per_s`.
- `observations` (the selected rows) and `excluded_count`.
- `modeled_states`, `residuals`, `residual_unit`, `sse` and `rmse`.
- `active_bounds` (any of `J_lower`, `J_upper`, `S_lower`, `S_upper`).
- `relative_sensitivity_min` and `relative_sensitivity_max`.
- `informative` and `status`: `interior`, `active_bounds` or `weak_identification`.
- `evaluations`.

The search is deterministic. It is not a certificate of uniqueness.

Rejections:
- `unsupported_fit` for an empty list, pressure with J and S, or cumulative with S only.
- `unsupported_geometry` for a well outside the table above. `ConstantProductivity` raises `unsupported_well`.
- Fewer than 3 selected rows (4 for J and S fits).
- Duplicate or nonpositive times.
- Bounds that are not `0 < low < high`.
- J·t/S above 100 at the bounds (`numerical_domain`).

```python
j = 9.437374126156848e-10
obs = [reservoir.RateObservation(time_s=734.4703847639167*i, rate_m3_per_s=j*1e7/2**i) for i in range(1, 5)]
f = reservoir.fit(obs, well=reservoir.VerticalDisk(permeability_m2=1e-13, thickness_m=20,
                  viscosity_pa_s=0.002, well_radius_m=0.2, drainage_radius_m=200, skin=0.5),
                  parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=(2.5e-7, 4e-6)),
                  initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, fit_start_s=400, fit_stop_s=5000)
f.storage_m3_per_pa, f.status   # (1.0000000000000004e-06, 'interior')
```

## Radial transient

```python
radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000) -> RadialRate
radial_surface_rate(elapsed_s, *, scales, relative_tolerance=1e-8, max_evaluations=20000) -> PhysicalRate
radial_mean_rate(start_t_d, stop_t_d, *, relative_tolerance=1e-8, max_evaluations=20000) -> IntervalMean
```

This is the instantaneous dimensionless rate q_D of a finite-radius well at constant pwf in an infinite homogeneous reservoir. It is the Fetkovich transient stem. `radial_rate` accepts 0.01 ≤ t_D ≤ 1e6. Below t_D = 1 it uses a high-precision early-time evaluator of the same solution. `RadialRate` has `t_d`, `q_d`, `quadrature_error_estimate` (quadrature only) and `evaluations`.

`RadialScales` is keyword-only, with these fields:
- `permeability_m2`, `thickness_m`, `viscosity_pa_s`
- `porosity` (≤ 1), `total_compressibility_per_pa`
- `well_radius_m`
- `initial_pressure_pa` > `flowing_pressure_pa`
- `formation_volume_factor`

It requires c_t·Δp ≤ 0.1. Its properties are `time_scale_s` = φμc_t·rw²/k and `surface_rate_scale_m3_s` = 2πkhΔp/(μB). `radial_surface_rate` returns `PhysicalRate(elapsed_s, radial, surface_rate_m3_s)`. It is the only route here that returns a surface rate.

`radial_mean_rate` returns `IntervalMean(start_t_d, stop_t_d, mean_q_d, ...)`, the mean q_D over the interval. Both ends must be in [1, 1e6].

Rejections: t_D outside its window (`outside_time_domain`), t = 0, tolerances outside [1e-10, 1e-4], budgets outside [64, 100000], or an unconverged quadrature.

```python
reservoir.radial_rate(0.01).q_d        # 6.1289117849523365
reservoir.radial_mean_rate(1, 2).mean_q_d   # 0.8771069595673919
scales = reservoir.RadialScales(permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001,
    porosity=0.2, total_compressibility_per_pa=1e-9, well_radius_m=0.1,
    initial_pressure_pa=2e7, flowing_pressure_pa=1e7, formation_volume_factor=1.2)
reservoir.radial_surface_rate(3600, scales=scales).surface_rate_m3_s   # 0.008023385293806331
```

## `aquifer_response`

```python
aquifer_response(times_d, *, inner_boundary, exterior) -> AquiferResponse
```

This is radial diffusion outside a unit inner radius. `inner_boundary="pressure_step"` returns the cumulative influx Wd for a unit pressure drop. `"constant_rate"` returns the inner pressure drop pD for a unit rate.

| Exterior | Controls (defaults) | Times |
| --- | --- | --- |
| `InfiniteAquifer()` | `relative_tolerance=1e-4`, `max_cells=2048` (pressure step only) | Wd: 0 or [1e-8, 1e6]. pD: 0 or [1e-4, 1e3] |
| `SealedAquifer(radius_ratio)` | `atol=3e-5, rtol=1e-5, max_cells=1024, max_modes=128` | 0 or [0.001, 100]; 1.5 ≤ R ≤ 3 |

`AquiferResponse` has `inner_boundary`, `exterior`, `quantity` (`cumulative_influx_d` or `pressure_drop_d`), `samples` (`AquiferSample(time_d, response_d)`) and `mesh_change_d`. `mesh_change_d` is the largest change between the last two meshes. It is `None` for the infinite constant-rate route, which uses a fixed spectral grid. These are dimensionless responses. Physical influx is 2π·φ·c_t·h·r²·Δp·Wd.

Rejections:
- An unknown `inner_boundary` (`unsupported_inner_boundary`) or exterior (`unsupported_exterior`).
- A time outside the window.
- R outside [1.5, 3].
- Non-default `InfiniteAquifer` controls with `constant_rate`, because that route does not use them (`controls_not_used`).
- An exhausted mesh or spectral budget.

```python
reservoir.aquifer_response([0, 1e-5], inner_boundary="pressure_step",
                           exterior=reservoir.InfiniteAquifer()).samples[1].response_d
# 0.003573194130601441
reservoir.aquifer_response([0.1, 1], inner_boundary="constant_rate",
                           exterior=reservoir.SealedAquifer(radius_ratio=2)).samples[1].response_d
# 0.982260189461778
```

Late-time Fetkovich decline (boundary-dominated q_Dd) is not part of this module.
