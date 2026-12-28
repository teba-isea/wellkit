# `wellkit.reservoir`

Single-phase closed-tank physics. A well spec gives a pseudo-steady-state (PSS) productivity J. A tank with storage S and constant J turns a bottomhole pressure into average pressure, rate and cumulative volume. The module also covers pressure steps and ramps, tabulated S(p) and J(p), physical type-curve fits, the Fetkovich radial transient rate, dimensionless aquifer responses and water influx from an infinite aquifer.

Tank forecasts and fits use reservoir volumes. The radial transient route `radial_surface_rate` reports surface m³/s using the supplied formation volume factor B. Keep that basis with every stored rate. Choose the geometry and fluid inputs explicitly. Rejections raise `wellkit.WellkitError`, usually with a stable `error.code`. All results are frozen dataclasses, and `dataclasses.asdict` turns each one into JSON-ready data.

| Operation | Computes | Specification |
| --- | --- | --- |
| [`productivity`](#productivity) | J and geometry terms of a well spec | [vertical](../../specs/pvt-vertical-coverage.md), [horizontal](../../specs/pvt-horizontal-well.md), [fractured](../../specs/pvt-fracture-coverage-contract.md) |
| [`forecast`](#forecast) | Closed tank with constant J and S, at constant pwf or through steps and ramps | [pvt-pss-material-balance](../../specs/pvt-pss-material-balance.md) |
| [`forecast_tabulated`](#forecast_tabulated) | Closed tank with tabulated S(p) and J(p) | [pvt-pss-variable](../../specs/pvt-pss-variable.md) |
| [`fit`](#fit) | Bounded S or J,S fit to rate, pressure or cumulative data | [pvt-physical-typecurve-observables](../../specs/pvt-physical-typecurve-observables.md) |
| [`radial_rate`, `radial_surface_rate`, `radial_mean_rate`](#radial-transient) | Constant-pwf radial rate, infinite exterior | [fetkovich-radial](../../specs/fetkovich-radial.md) |
| [`aquifer_response`](#aquifer_response) | Dimensionless Wd or pD, infinite or sealed exterior | [pvt-aquifer-coverage-contract](../../specs/pvt-aquifer-coverage-contract.md) |
| [`aquifer_influx`](#aquifer_influx) | Water influx under a boundary pressure history, infinite radial aquifer | [pvt-aquifer-influx](../../specs/pvt-aquifer-influx.md) |
| [`oil_material_balance`](#oil_material_balance) | Oil originally in place and drive shares | [oil-material-balance](../../specs/oil-material-balance.md) |
| [`gas_material_balance`](#gas_material_balance) | Gas originally in place from p/z | [gas-material-balance](../../specs/gas-material-balance.md) |

Units are SI (Pa, m3, s, m2, Pa*s).

Every function and record is stable, with every well, in Python and through `wellkit.call`.
See [API stability](../stability.md).

## Well specs

A well spec is a frozen keyword-only record. `Well` is the union of the six specs. All lengths are positive. `side_*`, `box_*` and `well_length_m` are full dimensions; `well_x_m`, `well_y_m` and `well_z_m` place the midpoint of the well; `half_width_m` and `half_length_m` are measured from the well or fracture.

| Spec | Fields | Domain |
| --- | --- | --- |
| `VerticalDisk` | `permeability_m2, thickness_m, viscosity_pa_s, well_radius_m, drainage_radius_m, skin` | Centered well in a sealed disk; `drainage_radius_m > well_radius_m`; negative skin: `well_radius_m * exp(-skin)` ≤ 0.1 `drainage_radius_m` |
| `VerticalRectangle` | `permeability_m2, thickness_m, viscosity_pa_s, well_radius_m, side_x_m, side_y_m, skin` | Centered line source; long/short side ≤ 4; `well_radius_m / short side ≤ 1e-3`; negative skin: `well_radius_m * exp(-skin)` ≤ 0.1 equal-area radius |
| `HorizontalWell` | `permeability_x_m2, permeability_y_m2, permeability_z_m2, viscosity_pa_s, box_x_m, box_y_m, thickness_m, well_length_m, well_radius_m, well_x_m, well_y_m, well_z_m` | Babu-Odeh well parallel to y, anywhere in a sealed box; [accepted range](../../specs/pvt-horizontal-well.md#accepted-range) |
| `FracturedSlabs` | `permeability_m2, area_per_side_m2, half_width_m, viscosity_pa_s` | Infinite-conductivity fracture between two equal closed slabs; `half_width_m` runs from the fracture to each sealed end |
| `FracturedRectangle` | `permeability_m2, fracture_conductivity_m3, half_width_m, half_length_m, thickness_m, viscosity_pa_s` | Finite-conductivity fracture across the whole rectangle, well in the middle; 1/4 ≤ half_width/half_length ≤ 4; 0.01 ≤ kf·w/(k·H) ≤ 1e6. Checked by a [published formula](../../specs/pvt-fractured-rectangle-pss.md#published-comparison) in a square for proppant numbers 10 to 100, and numerically over the whole range |
| `ConstantProductivity` | `productivity_m3_per_pa_s` | A J you already have, finite and ≥ 0 |

`HorizontalWell` takes equal inflow along the well and the pressure of its midpoint. A well at one pressure along its length delivers more: 5 % and 10 % more in the two published examples, and up to 60 % more in the least favourable boxes measured. [The specification](../../specs/pvt-horizontal-well.md#how-far-to-trust-it) gives the errors measured. It replaces `HorizontalIsotropic`, `HorizontalAnisotropic` and `HorizontalPartial`: give the same permeability on the three axes where there was one, and half of each side for a centred well.

## `productivity`

```python
productivity(well: Well) -> Productivity
```

Returns `Productivity(well, productivity_m3_per_pa_s, terms)`. `terms` maps the geometry quantities behind J to their values, for example `total_resistance` and `dietz_shape_factor` for `VerticalRectangle`, `total_resistance` and `restricted_entry_skin` for `HorizontalWell`, or `resistance_pa_s_per_m3` for the fractured specs. `terms` is empty for `ConstantProductivity`.

`productivity` gives J in reservoir m³/(Pa·s). Its input and result records can be serialized
with the [envelope API](serialization.md).
See the [rectangle](../../specs/pvt-vertical-rectangle.md),
[disk](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk),
[horizontal](../../specs/pvt-horizontal-well.md),
[two-slab](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs) and
[fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) contracts, the
[rectangle example](../../examples/vertical_rectangle_productivity.py) and the
[disk and slab example](../../examples/disk_and_slab_wells.py).

| Well | `terms` keys | Unit |
| --- | --- | --- |
| `VerticalDisk` | `geometric_resistance`, `total_resistance` | Dimensionless; J = 2πkh/(μ·total) |
| `HorizontalWell` | `penetration_ratio`, `log_shape_factor`, `restricted_entry_skin`, `total_resistance` | Dimensionless; J = 2π·`effective_permeability_m2`·b/(μ·total) |
| `HorizontalWell` | `effective_permeability_m2` | m² |
| `FracturedSlabs` | `resistance_per_side_pa_s_per_m3`, `resistance_pa_s_per_m3` | Pa·s/m³ |
| `FracturedRectangle` | `aspect_ratio`, `dimensionless_conductivity`, `dimensionless_resistance` | Dimensionless; J = kh/(μ·`dimensionless_resistance`) |
| `FracturedRectangle` | `resistance_pa_s_per_m3` | Pa·s/m³ |

For the disk and the two fractured wells, `forecast` and `fit` use the pseudo-steady J at constant
bottomhole pressure, so the forecast declines faster than the true late decline:
by 0.1% to 22% for a disk without skin, as `well_radius_m / drainage_radius_m`
goes from 1e-6 to 1, by 21.6% for the two slabs, and by 0.5% to 22% for the fractured rectangle. For `HorizontalWell` the tank
declined at 0.87 to 1.57 times the true late rate in 800 boxes drawn over the accepted range,
and the extremes known are 0.79 and 1.62.
See the measured errors in the contracts.

For `VerticalRectangle`, `Productivity.terms` contains these entries.

| Key | Unit | Meaning |
| --- | --- | --- |
| `area_m2` | m² | Product of the drainage rectangle sides |
| `aspect_ratio` | Dimensionless | Longer side divided by shorter side |
| `equal_area_radius_m` | m | Radius of a circle with the same drainage area |
| `dietz_shape_factor` | Dimensionless | Centered rectangular drainage shape factor |
| `geometric_resistance` | Dimensionless | PSS flow resistance from the geometry |
| `total_resistance` | Dimensionless | Geometric resistance plus skin |

Main rejections: a domain bound above is violated (`aspect_domain`, `unsupported_aspect_ratio`, `penetration_domain`, `conductivity_domain`, and similar), a skin below its limit (`skin_domain`), or J that cannot be represented. Each carries `field` and, where there is one, the value, unit and limit in `context`. An unknown spec type raises `unsupported_well`.

`VerticalDisk` and `VerticalRectangle` add skin to the resistance of the real
well radius, which drifts from a well of radius `well_radius_m * exp(-skin)` as
that radius grows. A negative skin is therefore accepted only while that radius
is at most 0.1 of the drainage (disk) or equal-area (rectangle) radius; a lower
skin raises `skin_domain` with the lowest accepted value. At the limit J is 2.4%
to 2.7% above the wider well's, and at constant bottomhole pressure the decline
is faster by 5.9% for the disk and by 7% (square) to 18% (4:1) for the
rectangle. See the [disk](../../specs/pvt-vertical-pss.md#skin-limit) and
[rectangle](../../specs/pvt-vertical-rectangle.md#skin-limit) measurements.

## `forecast`

```python
forecast(well, times_s, *, initial_pressure_pa, bottomhole_pressure_pa, storage_m3_per_pa,
         allow_injection=False, at_steps="after") -> Forecast
```

Solves `S dp/dt = -J (p - pwf)` analytically. `times_s` is elapsed seconds, each ≥ 0. `bottomhole_pressure_pa` is either one constant pressure or a sequence of `PressureInterval(start_s, stop_s, pressure_start_pa, pressure_stop_pa)`. Equal pressures make a step; different pressures make a linear ramp. Intervals are contiguous, the first starts at 0 s, adjacent ones may jump, and every time must lie inside them.

Returns `Forecast(productivity, states)`. Each `ForecastState` has `time_s`, `average_pressure_pa`, `rate_m3_per_s`, `cumulative_m3` and `bottomhole_pressure_pa`. Pressure and cumulative are continuous. At a time where the bottomhole pressure jumps, the rate and bottomhole pressure are those just `"after"` it, or just `"before"` it with `at_steps="before"`. The last time of a schedule only has a before side.

A bottomhole pressure above the tank pressure is rejected. With `allow_injection=True` it is allowed and the rate is negative. This is a lumped PSS closure. It is not a transient solution and does not say when PSS starts.

```python
from wellkit import reservoir

well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=2)
result = reservoir.forecast(well, [5], initial_pressure_pa=200, storage_m3_per_pa=10,
                            bottomhole_pressure_pa=[
                                reservoir.PressureInterval(0, 5, 100, 100),
                                reservoir.PressureInterval(5, 10, 50, 50)])
result.states[0].rate_m3_per_s   # 173.57588823428847, after the step
```

To convert field units: 1 psi = 6894.757293168 Pa, 1 bbl = 0.158987294928 m³ and 1 day = 86400 s. So J in bbl/(day·psi) is multiplied by 0.158987294928/86400/6894.757293168, and S in bbl/psi by 0.158987294928/6894.757293168.

The [published case](../../specs/pvt-pss-material-balance.md#published-case) reproduces a Fetkovich finite-aquifer tutorial. For water influx from a finite aquifer, take the aquifer as the tank: `ConstantProductivity` holds its J, `storage_m3_per_pa` is its water volume times total compressibility, `bottomhole_pressure_pa` is the pressure at the reservoir boundary and `cumulative_m3` is the influx. For an infinite aquifer use [`aquifer_influx`](#aquifer_influx).

## `forecast_tabulated`

```python
forecast_tabulated(times_s, *, table, initial_pressure_pa, bottomhole_pressure_pa,
                   inventory_reference_pressure_pa, options=TabulatedOptions()) -> VariablePSSResult
```

Solves `S(p) p' = -J(p) (p - pwf)` with piecewise-linear S and J between `ConstitutivePoint(pressure_pa, storage_m3_per_pa, productivity_m3_per_pa_s)` rows. Rows must be in strictly increasing pressure, with at least two of them. Inventory is the integral of S from `inventory_reference_pressure_pa` to p. The table is never extrapolated.

The result has `states`, `method`, `evaluations`, `iterations` and `inventory_reference_pressure_pa`. `states` holds one `VariablePSSState(time_s, average_pressure_pa, rate_m3_per_s, cumulative_m3, inventory_m3, estimated_time_error_s)` per time, in the order requested. There are no partial results: if any time cannot be solved the call raises.

`TabulatedOptions` holds the numerical settings.

| Field | Default | Meaning |
| --- | --- | --- |
| `time_atol_s` | `1e-10` | Time tolerance, s: `time_atol_s + time_rtol * t` |
| `time_rtol` | `1e-11` | Relative part of the time tolerance |
| `pressure_atol_pa` | `1e-8` | Pressure tolerance, Pa: `pressure_atol_pa + pressure_rtol * p_initial` |
| `pressure_rtol` | `1e-11` | Relative part of the pressure tolerance |
| `max_evaluations` | `30000` | S/J evaluations, shared by all the times of a call |
| `max_depth` | `20` | Quadrature subdivisions per segment, 1 to 40 |
| `max_iter` | `100` | Inversion steps per time |

With the defaults, a published logistic case takes 861 evaluations at t = 33, and 200 daily times on a three-row field table take about 3,000.

```python
table = [reservoir.ConstitutivePoint(5e6, 8e-4, 2e-9),
         reservoir.ConstitutivePoint(1.5e7, 1e-3, 3e-9),
         reservoir.ConstitutivePoint(3e7, 1.2e-3, 4e-9)]
r = reservoir.forecast_tabulated([86400], table=table, initial_pressure_pa=2.5e7,
                                 bottomhole_pressure_pa=1e7, inventory_reference_pressure_pa=5e6)
r.states[0].average_pressure_pa  # 21381970.32...
r.states[0].cumulative_m3    # 4013.166...
```

## `fit`

```python
fit(observations, *, well, parameters, initial_pressure_pa, bottomhole_pressure_pa,
    fit_start_s, fit_stop_s) -> PhysicalFit
```

This is a bounded least-squares fit of the closed-tank model with fixed pressures. The type of the observation records sets the observable. `parameters` sets what is fitted: `FitStorage(storage_bounds_m3_per_pa)` fits S with J from the well; `FitProductivityAndStorage(productivity_bounds_m3_per_pa_s, storage_bounds_m3_per_pa)` fits both.

| Observations | S | J and S | Residual |
| --- | --- | --- | --- |
| `RateObservation(time_s, rate_m3_per_s, selected=True)` | yes | yes | m3/s |
| `PressureObservation(time_s, average_pressure_pa, selected=True)` | yes | no | Pa |
| `CumulativeObservation(time_s, cumulative_m3, selected=True)` | yes | yes | m3 |

Every well model works. Average pressure observes only J/S, so it cannot give both. Cumulative volume is counted from model time zero. Times must be positive and unique. Rows that are not selected, have a `None` value, or fall outside `[fit_start_s, fit_stop_s)` are excluded and counted.

A J fit returns the well with its permeability scaled (the three of a `HorizontalWell` together; permeability and fracture conductivity together for `FracturedRectangle`), or with the fitted constant J. For `ConstantProductivity` the value you pass is not used when fitting J.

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

`informative` and `weak_identification` come from a fixed sensitivity threshold. The threshold only labels the result: it changes no fitted value, and it is not an uncertainty estimate. The search is deterministic. It is not a certificate of uniqueness.

```python
j = 9.437374126156848e-10
obs = [reservoir.RateObservation(time_s=734.4703847639167*i, rate_m3_per_s=j*1e7/2**i) for i in range(1, 5)]
f = reservoir.fit(obs, well=reservoir.ConstantProductivity(productivity_m3_per_pa_s=j),
                  parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=(2.5e-7, 4e-6)),
                  initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, fit_start_s=400, fit_stop_s=5000)
f.storage_m3_per_pa, f.status   # (1.0000000..e-06, 'interior')
```

The [published case](../../specs/pvt-physical-typecurve-observables.md#published-case-and-measured-error) recovers the certified NIST Misra1a parameters; those are not well data.

## Rejections

`forecast`, `forecast_tabulated` and `fit` raise `wellkit.WellkitError` with a [code](error-codes.md), the offending `field` and, where there is one, the value, unit and limit in `context` or the message.

- `forecast`: a negative time, storage ≤ 0, a bottomhole pressure above the tank pressure without `allow_injection`, intervals that are not contiguous from 0 s, a time beyond the last interval, or an interval longer than 10000 S/J.
- `forecast_tabulated`: an unordered table, a pressure outside it, or a solver limit. `evaluation_limit`, `quadrature_limit` and `root_limit` name the option to raise. `outside_table` gives the lowest table pressure. `time_domain_limit` means the drawdown would fall below e^−60 of its initial value.
- `fit`: `unsupported_fit` for pressure with J and S, too few selected rows (3, or 4 for J and S), duplicate or nonpositive times, bounds that are not `0 < low < high`, or `numerical_domain` beyond the limit J·t/S ≤ 1e6.

## Radial transient

A well at constant bottomhole pressure in an infinite homogeneous reservoir,
finite radius, no skin or storage (the Fetkovich transient stem). Three functions
of one solution, each for its own question:

```python
radial_surface_rate(elapsed_s, *, scales, relative_tolerance=1e-8, max_evaluations=20000) -> RadialSurfaceRate
radial_rate(time_d, *, relative_tolerance=1e-8, max_evaluations=20000) -> RadialRate
radial_mean_rate(start_time_d, stop_time_d, *, relative_tolerance=1e-8, max_evaluations=20000) -> RadialMeanRate
```

Start with `radial_surface_rate`: SI inputs, surface m³/s out, and the
dimensionless values in `radial`. It accepts t_D = `elapsed_s / time_scale_s` from
0.01 to 1e6. `radial_rate` gives q_D for a type curve, in the same range.
`radial_mean_rate` starts later than `radial_rate`: it needs dimensionless time 1
or more, while `radial_rate` starts at 0.01.
It gives the mean q_D over an interval with both ends in [1, 1e6];
times `surface_rate_scale_m3_s` and the duration in seconds it is the surface
volume.

`RadialScales` is keyword-only:
- `permeability_m2`, `thickness_m`, `viscosity_pa_s`
- `porosity` (≤ 1), `total_compressibility_per_pa`
- `well_radius_m`
- `initial_pressure_pa` > `bottomhole_pressure_pa`
- `formation_volume_factor_m3_m3`

It requires c_t·Δp ≤ 0.1. Its properties are `time_scale_s` = φμc_t·rw²/k and
`surface_rate_scale_m3_s` = 2πkhΔp/(μB).

```python
scales = reservoir.RadialScales(permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001,
    porosity=0.2, total_compressibility_per_pa=1e-9, well_radius_m=0.1,
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)
reservoir.radial_surface_rate(3600, scales=scales).surface_rate_m3_s   # 0.008023385293806331
reservoir.radial_rate(0.01).rate_d                    # 6.1289117849523365
reservoir.radial_mean_rate(1, 2).mean_rate_d          # 0.8771069595673919
```

Evidence and measured error are in the
[radial contract](../../specs/fetkovich-radial.md#published-evidence). Rejections:
`invalid_number`, `invalid_domain`, `invalid_interval`, `invalid_tolerance`,
`invalid_budget`, `invalid_scales`, `numeric_range`, `quadrature_not_converged`.

## `aquifer_response`

```python
aquifer_response(times_d, *, inner_boundary, exterior) -> AquiferResponse
```

This is radial diffusion outside a unit inner radius. `inner_boundary="pressure_step"` returns the cumulative influx Wd for a unit pressure drop. `"constant_rate"` returns the inner pressure drop pD for a unit rate.

| Exterior | Controls (defaults) | Times |
| --- | --- | --- |
| `InfiniteAquifer()` | `relative_tolerance=1e-4`, `max_cells=2048` (pressure step only) | Wd: 0 or [1e-8, 1e6]. pD: 0 or [1e-4, 1e3] |
| `SealedAquifer(radius_ratio)` | `absolute_tolerance=3e-5, relative_tolerance=1e-5, max_cells=1024, max_modes=128` | 0 or [0.001, 100]; 1.5 ≤ R ≤ 3 |

`AquiferResponse` has `inner_boundary`, `exterior`, `quantity` (`cumulative_influx_d` or `pressure_drop_d`), `samples` (`AquiferSample(time_d, response_d)`) and `mesh_change_d`. `mesh_change_d` is the largest change between the last two meshes. It is `None` for the infinite constant-rate route, which uses a fixed spectral grid. These are dimensionless responses. Physical influx is 2π·φ·c_t·h·r²·Δp·Wd. A sealed call uses one mesh for all its times, so a time can differ by up to 1.5e-5 between batches. Measured errors and the published tables are in the [aquifer contract](../../specs/pvt-aquifer-coverage-contract.md#public-contract-stable).

Rejections:
- An unknown `inner_boundary` (`unsupported_inner_boundary`) or exterior (`unsupported_exterior`).
- A time outside the window (`invalid_domain`), or one that is not a finite number (`invalid_number`).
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

The runnable [example](../../examples/radial_aquifer.py) uses both groups.

## `aquifer_influx`

```python
aquifer_influx(times_s, boundary_pressures_pa, *, initial_pressure_pa, aquifer) -> AquiferInflux
```

Cumulative water that enters a circular reservoir from an infinite radial aquifer while the pressure at their boundary changes. It superposes the `pressure_step` response of `aquifer_response`, as van Everdingen and Hurst did in 1949.

| Input | Meaning |
| --- | --- |
| `times_s` | Elapsed seconds, increasing, the first exactly 0 |
| `boundary_pressures_pa` | Absolute pressure at the reservoir-aquifer boundary at each time |
| `initial_pressure_pa` | Pressure of the whole aquifer before 0 s. A first boundary pressure below it is a sudden step at 0 s |
| `aquifer` | `InfiniteRadialAquifer(permeability_m2, porosity, viscosity_pa_s, total_compressibility_per_pa, thickness_m, inner_radius_m, circle_fraction)` |

`total_compressibility_per_pa` is water plus rock. `inner_radius_m` is the reservoir radius. `circle_fraction` is the angle open to the aquifer divided by 360°, above 0 and at most 1.

`AquiferInflux` has `aquifer`, `initial_pressure_pa`, `influx_constant_m3_per_pa` (2π·φ·c_t·h·r²·fraction) and `samples`. Each `AquiferInfluxSample` has `time_s`, `time_d`, `boundary_pressure_pa` and `cumulative_influx_m3`, at reservoir conditions. Water that returns to the aquifer lowers the cumulative, which can become negative.

```python
aquifer = reservoir.InfiniteRadialAquifer(
    permeability_m2=1e-13, porosity=0.2, viscosity_pa_s=8e-4, total_compressibility_per_pa=1e-9,
    thickness_m=10, inner_radius_m=1000, circle_fraction=0.5)
month = 30.4375 * 86400
result = reservoir.aquifer_influx([0, month, 2 * month, 3 * month], [2e7, 1.98e7, 1.95e7, 1.93e7],
                                  initial_pressure_pa=2e7, aquifer=aquifer)
result.samples[-1].cumulative_influx_m3   # about 11547.6
```

**Check the time step.** Between two times the pressure is held at the mean of its two ends. In a steady decline that gives too little water: up to 25 % at the end of the first interval, and under 0.3 % after 24 equal intervals. To test your history, interpolate the pressures to shorter intervals and call again. The [specification](../../specs/pvt-aquifer-influx.md#time-step) has the measured table.

**Numerical error.** Up to 4e-5 of the sum of the absolute contributions of the steps. Ten years of monthly pressures take about 1 s of processor time on the first call. Cost grows with the square of the number of times.

**What the result does not say.**

- Whether the aquifer is infinite. Once a sealed outer limit is felt, the influx is too high. A sealed aquifer with an outer radius 5 to 20 times the inner one has taken in 1 % less from t_D = 0.22 to 0.35 times that ratio squared.
- What a finite aquifer gives. Use [`forecast`](#forecast) with `ConstantProductivity`. `SealedAquifer` is not accepted here.
- Influx from below the reservoir or from a linear aquifer.
- The boundary pressure. An average reservoir pressure is not the pressure at the original boundary.
- How uncertain the aquifer properties are. Influx is proportional to `influx_constant_m3_per_pa`, and permeability also moves it.

Rejections:
- An `aquifer` of any other type (`unsupported_aquifer`), or a property that is not above 0, or a fraction or porosity above 1 (`invalid_aquifer`).
- Times that do not start at 0 or do not increase (`invalid_time`).
- A negative pressure, or a number of pressures different from the number of times (`invalid_pressure`).
- An interval under t_D = 1e-8, a time over t_D = 1e6, or a pressure change with c_t·Δp above 0.1 (`invalid_domain`).
- An aquifer or influx outside floating-point range (`model_range`).

The runnable [example](../../examples/aquifer_influx.py) repeats a published case and then uses a time step ten times shorter.

## `oil_material_balance`

```python
oil_material_balance(points, *, water_volume_factor_m3_m3, connate_water_saturation,
                     water_compressibility_per_pa, rock_compressibility_per_pa,
                     gas_cap_ratio, influx, pressure_error_pa, initial_pressure_error_pa,
                     production_relative_error) -> OilMaterialBalance
```

Oil originally in place from the straight line of Havlena and Odeh, fitted by least squares. Stable in Python and JSON.

Each `MaterialBalancePoint` has the average reservoir pressure, the cumulative volumes and the fluid properties at that pressure. The first point is the initial state, with every cumulative at 0. The properties can come from the laboratory or from [`fluids`](fluids.md), and the volumes are in standard m³.

| From field units | To the field of the point |
| --- | --- |
| Bo in RB/STB, Bg in rcf/scf | the same number |
| Bg in RB/scf | times 5.614583 |
| Rs in scf/STB | times 0.178108 |
| Total factor Bt | `oil_volume_factor_m3_m3`, with `solution_gas_ratio_m3_m3` held at its initial value |

| Declare | How |
| --- | --- |
| Gas cap | `gas_cap_ratio`: 0 for none, a number if you know it, None to fit it |
| Aquifer | `influx`: None for none, `KnownInflux(cumulative_m3, relative_error)`, or `ScaledInflux(cumulative_shape)` to fit a multiplier. Both take the volumes of [`aquifer_influx`](#aquifer_influx), one per point |
| Injection | subtract it in `cumulative_net_gas_m3` and `cumulative_net_water_m3` |
| Errors | standard deviations. The intervals are only as good as these |

| Result | Meaning |
| --- | --- |
| `oil_in_place_m3`, `gas_cap_ratio`, `influx_multiplier` | The fitted line, or the gas cap ratio you gave |
| `oil_in_place_interval_m3` and the other intervals | 95 % limits from the errors you declared, widened when the scatter is larger. **They do not cover a missing drive** |
| `r_squared` | Share of F − We that the line explains, measured from the initial point |
| `error_probability` | Chance of a scatter this large from the errors you declared. Near 0: the errors are larger than you said, or the line is wrong |
| `trend_probability` | Chance of a bend this large, with production, about a true line. Near 0: look for an aquifer, a gas cap or another form of the influx |
| `diagnostics` | `undeclared_drives_not_excluded` on every result. `unphysical_estimate` when N is not above the oil produced, or a fitted ratio or multiplier is negative |

**Compare N with a volumetric estimate before you use it.** Wellkit gives the line and does not judge it. In simulated histories with an aquifer nobody declared, N was typically twice the true one, the limits missed it in more than nine of ten, and R² was usually above 0.99. A low `trend_probability` is a warning, but a high one proves nothing: more than half of the histories with an aquifer in equilibrium showed no bend. With the right drives declared, the limits held N in 97 to 100 % of the histories.

Give the gas cap ratio or the influx from another source when you can. Fitting both at once failed even on histories made with both: N came out negative in almost all of them, with `unphysical_estimate`.

`rows` has F, the expansions of oil, gas cap, and rock and water, the influx, the residual and the share of each drive.

**What the result does not say.**

- Whether a drive is missing, or how much lower N would be with it.
- How errors in the fluid properties, in the compressibilities, in a given gas cap ratio or in the form of the influx change N. Repeat the call with other values to see it.
- How much oil can be recovered, or what the reservoir will produce.
- Anything about volatile oil, or about compartments at different pressures.

Rejections:
- A point with a wrong type, a number outside its domain, gas fields in some points only, a cumulative that does not start at 0 or that falls for oil, or no oil production (`invalid_observation`).
- Too few points for the unknowns (`insufficient_observations`), or over 1024 (`history_limit`).
- A negative gas cap ratio, or a gas cap without gas properties (`invalid_gas_cap`).
- Water or rock properties outside their domain (`invalid_rock_water`), an influx without one value per point or not starting at 0 (`invalid_influx`), or an error that is negative, or 0 for `pressure_error_pa` (`invalid_error`).
- Points that cannot tell the free terms apart, such as a flat history (`dependent_terms`).
- A balance outside floating-point range (`model_range`).

The runnable [example](../../examples/oil_material_balance.py) solves a published case, then a synthetic reservoir with properties from `fluids` and an aquifer from `aquifer_influx`. The [specification](../../specs/oil-material-balance.md) has the equations, the cases and the measured error rates.

## `gas_material_balance`

```python
gas_material_balance(points, *, pressure_error_pa, initial_pressure_error_pa,
                     production_relative_error, z_relative_error) -> GasMaterialBalance
```

Gas originally in place from the line of p/z against cumulative gas, for a volumetric reservoir of dry gas. The line passes through the initial point. Stable in Python and JSON.

**The pressure is the average pressure of the reservoir.** It comes from shut-ins long enough to reach it, taken to the reservoir datum, or from a simulation of the well. A flowing or wellhead pressure is not it, and gives a wrong G that nothing here can detect.

Each `GasMaterialBalancePoint` has `pressure_pa`, `z_factor` and `cumulative_gas_m3`. The first is the initial state, with no gas produced. Z is yours: measured, or from [`gas_from_gravity`](fluids.md#gas_from_gravity) or [`sour_gas`](fluids.md#sour_gas). Bscf times 28 316 846.592 gives m³.

The errors are standard deviations. `z_relative_error` is only the part of the error of Z that changes with pressure, because a constant one cancels. It matters most early: 1 % moves G by about 10 % when 10 % of the gas is out.

| Result | Meaning |
| --- | --- |
| `gas_in_place_m3` | G, where the line reaches zero |
| `gas_in_place_interval_m3` | 95 % limits from the errors you declared, widened when the scatter is larger, for a volumetric reservoir. The upper one is None when p/z has not fallen enough to set it |
| `r_squared` | Share of the falls of p/z that the line explains, measured from the initial point |
| `error_probability` | Chance of a scatter this large from the errors you declared. None with one point after the first |
| `trend_probability` | Chance of a bend this large about a true line. Near 0: look for an aquifer, abnormal pressure or bad pressures. None with fewer than three points after the first |

`diagnostics` says on every result what nothing in the points can settle:

| Code | Meaning |
| --- | --- |
| `undeclared_drives_not_excluded` | Water influx, or the expansion of rock and water in an abnormally pressured reservoir, makes G too high and can leave the line straight |
| `pressures_not_verified_as_reservoir_average` | If short shut-ins make every fall of p/z read half as much again as the true one, the line stays perfectly straight and G is 33 % too low. Check the buildup of each test |
| `unphysical_estimate` | Only when G is not above the gas already produced |

**Compare G with a volumetric estimate before you use it.** The limits cover neither of the first two.

**A straight line is not proof.** In simulated reservoirs with an aquifer, G was typically half too high, and in more than three of four the limits missed the true G with R² of 0.99 or more. In a published abnormally pressured field the line looked straight until a third of the gas was out, with G 34 % too high. Of the simulated volumetric reservoirs with good pressures, 96 % had the true G inside the limits.

**What the result does not say.**

- How much water entered, or G with influx or abnormal pressure. No published case that could be read supports either.
- Whether the shut-ins were too short. That makes G too low: in simulations by 8 % typically, with the true G outside the limits in four of five.
- How much gas can be recovered.
- Anything about condensate, or about compartments at different pressures.

Rejections: `invalid_observation`, `insufficient_observations` (fewer than two points), `history_limit` (over 1024), `invalid_error`, `no_depletion` (p/z does not fall along the line, so it never reaches zero) and `model_range`, each with the field.

The runnable [example](../../examples/gas_in_place.py) goes from a sour gas to its gas in place. The [specification](../../specs/gas-material-balance.md) has the cases and the measured error rates.

Late-time Fetkovich decline (boundary-dominated q_Dd) is not part of this module.

## Volumetrics and the plain material balance

`volumetric_oil_in_place` and `volumetric_gas_in_place` give the volume in place from area, net thickness, porosity, water saturation and volume factor, each a number or `(low, best, high)`. The low and high volumes are bounds, not P90 and P10. A gas volume factor under 0.005 rcf/scf is accepted with `gas_volume_factor_may_be_rb_scf` in `diagnostics`: it may be in RB/scf, so check its unit. See the [example](../../examples/volumetrics.py) and [spec](../../specs/volumetric-in-place.md).

`oil_material_balance_by_point` is the hand calculation: the oil in place from each pressure point by itself, with no uncertainties asked and no range given. Use `oil_material_balance` when you have five or more points and can state errors.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `PSSState` | The state of the tank at one time. | `time_s`, `average_pressure_pa`, `rate_m3_per_s`, `cumulative_m3` |
| `MaterialBalanceRow` | Balance terms of one point after the first. | `pressure_pa`, `withdrawal_m3`, `oil_expansion_m3_m3`, `gas_cap_expansion_m3_m3`, `rock_water_expansion_m3_m3`, `influx_m3`, `residual_m3`, `oil_share`, `gas_cap_share`, `rock_water_share`, `influx_share` |
| `VolumetricInPlace` | Volume in place at standard conditions, in `volume_unit`. | `volume`, `low_volume`, `high_volume`, `volume_unit`, `sensitivity`, `diagnostics` |
| `InPlaceSensitivity` | The volume with one input at each of its ends and the others at their best values. | `input`, `low_input_volume`, `high_input_volume` |
| `PointOilInPlace` | The balance of one point: oil in place = (withdrawal - influx) / expansion. | `pressure_pa`, `oil_in_place_m3`, `withdrawal_m3`, `influx_m3`, `expansion_m3_m3` |
| `PointMaterialBalance` | Oil in place from each point by itself. No range: none was declared. | `points`, `gas_cap_ratio`, `diagnostics` |
| `GasMaterialBalanceRow` | One point on the plot of p/z, the line there and the point less the line. | `cumulative_gas_m3`, `p_over_z_pa`, `line_p_over_z_pa`, `residual_pa` |
