# `wellkit.sweep`

Streamlines, pore travel times, particle fronts and injector-producer allocation in a planar field of radial wells. The field is a superposition of signed point sources in a homogeneous layer: positive rate injects, negative produces, zero is inactive. Rates are net volume rates at reservoir conditions (`rate_basis="reservoir"`). Every rejection raises `wellkit.WellkitError` with a stable `error.code`, `error.field` and a message that names the value and its limit.

The module is stable, with `wellkit.call` operations `sweep.trace`, `sweep.fronts`, `sweep.radial_travel_time`, `sweep.allocate` and `sweep.isolated_radial_partition`. Anisotropic permeability is in the preview package,
[anisotropic sweep](../../preview/docs/anisotropic-streamlines.md).

## Shared records

- `RadialWell(well_id, x, y, rate)`: projected coordinates and signed rate.
- `WellField(wells, coordinate_space, length_unit, rate_unit, rate_basis)`, keyword-only: what `trace` and `fronts` share. `coordinate_space="projected"`, `length_unit` in `m`, `km`, `ft`, `rate_unit` in `m3/day`, `bbl/day`. `trace` and `fronts` check the wells and units: an item of `wells` that is not a `RadialWell` is rejected there with `invalid_well`, not when the record is built.
- `permeability`, required, one of:
  - `Isotropic()`: uniform permeability.
- `TraceControls(metric_bounds, seed_count, metric_seed_radius, metric_step, metric_stop_radius, max_steps, cancellation_tolerance)`: fixed-step Euler controls, all required. Lengths are metric-frame lengths; for `Isotropic` they are physical lengths. `seed_count` is 1 to 1024, `max_steps` 1 to 100000, seeds times steps at most 1000000, `metric_seed_radius > metric_stop_radius > 0`, `0 <= cancellation_tolerance < 1`.
- `TimingControls(max_panel_length, max_panels, exclusion_radius, minimum_speed, stagnation_tolerance, minimum_forward_cosine)`: Simpson-panel transit controls, all required, metric-frame lengths.

The specs set no verified default for any control, so none has one. The spec cases use `cancellation_tolerance=1e-12`, `stagnation_tolerance=1e-12`, `minimum_speed=0` and `minimum_forward_cosine=0.9`.

## Streamlines

`trace(well_field, *, permeability, controls, cancel=None) -> StreamlineTrace`

Seeds `seed_count` points uniformly on a circle around every positive-rate well, starting on +x, and follows the normalized field direction. Lines carry geometry only, not time.

- Accuracy: fixed-step Euler. See the [measured error](../../specs/pattern-streamlines.md#stability-and-evidence).
- `cancel`: optional callable returning `bool`, polled every step. A `True` stops tracing and sets `metric_result.cancelled`.
- `StreamlineTrace(metric_result, physical_lines, tensor, origin)`. `physical_lines` are `Streamline(source_id, seed_index, points, termination, target_id, steps)`. `termination` is one of `producer_reached`, `source_encounter`, `boundary`, `outside_bounds`, `max_steps`, `stagnation`, `no_progress`, `cancelled`.
- Rejections: `invalid_field`, `invalid_controls`, `invalid_rate_basis`, `invalid_unit`, `invalid_bounds`, `invalid_limit`, `invalid_setting`, `duplicate_well`, `not_spd`.

```python
from wellkit import sweep

wells = [sweep.RadialWell("I", 0, 0, 31.41592653589793), sweep.RadialWell("P", 10, 0, -31.41592653589793)]
well_field = sweep.WellField(wells=wells, coordinate_space="projected", length_unit="m",
                             rate_unit="m3/day", rate_basis="reservoir")
controls = sweep.TraceControls(metric_bounds=(-5, -5, 15, 5), seed_count=4, metric_seed_radius=1,
                               metric_step=0.5, metric_stop_radius=0.5, max_steps=200,
                               cancellation_tolerance=1e-12)
traced = sweep.trace(well_field, permeability=sweep.Isotropic(), controls=controls)
# seed 0 -> producer_reached "P"; seeds 1, 2, 3 -> boundary
```

Specs: [pattern-streamlines.md](../../specs/pattern-streamlines.md).

## Travel times and fronts

`fronts(well_field, times, *, permeability, thickness, porosity, time_unit, controls, timing_controls, cancel=None) -> SweepFronts`

Traces the field, times every line by pore transit `dt = ds / |v|` with `v = sum q_i (p - p_i) / (2 pi h phi |p - p_i|^2)`, and samples each line at the requested elapsed times. All seeds start at time zero. Fronts are particle positions, not saturation contours.

- `thickness` in `length_unit`, `porosity` a fraction in (0, 1]. The pipeline accepts only `length_unit="m"`, `time_unit="day"`, `rate_unit="m3/day"`; convert bbl/day first.
- `times`: strictly increasing, nonnegative. An empty sequence returns the per-line timing alone.
- `SweepFronts(trace, metric_model, timed_lines, fronts)`.
  - `timed_lines`: `TimedLine(source_id, seed_index, metric_timing, physical_path)`. `metric_timing.elapsed_time` is the line's transit time in days, its breakthrough time when `physical_path.end_kind == "arrived"`. `physical_path` is a `TimedPath(path_id, samples, end_kind, target_id)` of `TimedPoint(time, x, y)`.
  - `fronts`: `FrontResult(fronts, time_unit, length_unit)`, one `Front(time, positions)` per requested time. Each `FrontPosition(path_id, point, status, target_id)` has status `start`, `sample`, `interpolated`, `arrived`, `terminated`, `last_sample`, `not_started`, `after_arrival`, `after_termination`, `beyond_data`, `missing_position` or `missing_path`. No position is extrapolated: outside a line's timed interval `point` is `None`.
- Rejections: `incompatible_pipeline_units`, `no_injector`, `invalid_controls`, `nonincreasing_time`, `exclusion_crossing`, `stagnation`, `misaligned_path`, `uncertified_panel`, `budget_exceeded`. A timing failure on any line rejects the run; refine the controls.

```python
timing = sweep.TimingControls(max_panel_length=0.1, max_panels=100000, exclusion_radius=0.25,
                              minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=0.9)
result = sweep.fronts(well_field, [0, 4, 8], permeability=sweep.Isotropic(), thickness=10,
                      porosity=0.25, time_unit="day", controls=controls, timing_controls=timing)
# seed 0 arrives at P after 8.0396 day; at t=4 its position is (5.053, 0.0)
```

Specs: [pattern-multiwell-time.md](../../specs/pattern-multiwell-time.md), [pattern-fronts.md](../../specs/pattern-fronts.md).

## Isolated radial injector

`radial_travel_time(model, *, start_radius, end_radius) -> RadialTravel`

Exact transit `t = pi h phi (r2^2 - r1^2) / q` for one isolated constant-rate injector, with no other wells.

- `RadialInjector(reservoir_rate, thickness, porosity, length_unit, time_unit, rate_unit, rate_basis)`, keyword-only. `length_unit` in `m`, `ft`; `time_unit` in `s`, `h`, `day`; `rate_unit` must be `length_unit` cubed per `time_unit`.
- `RadialTravel(start_radius, end_radius, distance, elapsed_time, start_pore_speed, end_pore_speed, length_unit, time_unit)` with `velocity_unit`. Equal radii give zero time and the pore speed at that radius.
- Rejections: `inward_interval`, `invalid_radius`, `incompatible_units`, `invalid_rate_basis`, `unrepresentable_result`.

```python
model = sweep.RadialInjector(reservoir_rate=31.41592653589793, thickness=10, porosity=0.25,
                             length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
travel = sweep.radial_travel_time(model, start_radius=1, end_radius=3)
# travel.elapsed_time == 1.9999999999999998 day, start_pore_speed == 2.0, end_pore_speed == 0.6667 m/day
```

Spec: [pattern-travel-time.md](../../specs/pattern-travel-time.md).

## Allocation

`allocate(injectors, producers, outcomes, *, weighting, rate_unit, rate_basis) -> WeightedAllocation`

`outcomes` holds traced lines (`trace(...).physical_lines`), `SeedTermination` rows, or both. A line that reached a producer counts as `arrived`; `cancelled`, `max_steps`, `stagnation` and `no_progress` count as `incomplete`; `boundary`, `outside_bounds` and `source_encounter` as `terminated`. Unknown terminations raise `invalid_line`.

Assigns `q_i * (sum of shares of seeds that arrived at producer j)` to each pair. Missing, incomplete and terminated seeds stay unassigned; nothing is renormalized.

| Weighting | Share per seed | Controls |
| --- | --- | --- |
| `EqualSeeds()` | `1/seed_count` for every declared seed | none; at most 1000000 declared seeds |
| `ExplicitWeights(weights=...)` | the given `SeedWeight(injector_id, seed_index, numerator, denominator)` | every reported outcome needs a weight; shares per injector must not exceed 1 |

Equal seed shares are a convention. Under interference, seed counts are not physical stream-tube shares.

- `Injector(injector_id, net_rate, seed_count)` with `net_rate >= 0`; `Producer(producer_id, net_rate)` with `net_rate <= 0` or `None`; `SeedTermination(injector_id, seed_index, status, producer_id=None)`.
- `rate_unit` in `m3/day`, `bbl/day`; `rate_basis="reservoir"`.
- `WeightedAllocation(pairs, injectors, producers, rate_unit, rate_basis)`:
  - `WeightedPair(injector_id, producer_id, arrivals, flow_fraction, assigned_rate, producer_factor, exact_fraction)` for every injector and producer pair. `flow_fraction` is a float and `exact_fraction` is a `"numerator/denominator"` string.
  - `WeightedInjectorBalance(balance, weighted_seeds, unweighted_seeds, declared_fraction, assigned_fraction, terminated_fraction, incomplete_fraction, missing_outcome_fraction, unrepresented_fraction, exact)`. The six fraction fields are floats. `exact` (`ExactInjectorShares`) has the same fraction fields as `"numerator/denominator"` strings. `balance` is an `InjectorBalance` with seed counts per status and assigned and unassigned rates.
  - `ProducerBalance(producer_id, net_rate, assigned_rate, producer_factor)`. `producer_factor` is assigned rate over produced rate, `None` for zero or unknown production, and is not clamped at 1.
- Rejections: `invalid_weighting`, `missing_weight`, `overallocated_weights`, `duplicate_seed`, `unknown_injector`, `unknown_producer`, `ambiguous_role`, `invalid_limit`, `invalid_rate_basis`.

```python
allocation = sweep.allocate([sweep.Injector("I", 31.41592653589793, 4)],
                            [sweep.Producer("P", -31.41592653589793)],
                            traced.physical_lines, weighting=sweep.EqualSeeds(),
                            rate_unit="m3/day", rate_basis="reservoir")
# pair: arrivals 1, flow_fraction 0.25, assigned_rate 7.854; unassigned_rate 23.562
```

`isolated_radial_partition(injector, boundaries_in_turns, *, rate_unit, rate_basis) -> IsolatedRadialPartition`

Exact arc shares of one isolated isotropic radial source. Supply strictly increasing `int` or `Fraction` boundaries from 0 to 1, one more than `seed_count`. The result stores float `boundaries_in_turns` and `exact_boundaries_in_turns` as `"numerator/denominator"` strings. Its `weights` feed `ExplicitWeights`. Rejections include `invalid_partition` and `invalid_isolated_source`.

```python
from fractions import Fraction
partition = sweep.isolated_radial_partition(sweep.Injector("I", 120, 3), (0, Fraction(1, 4), Fraction(3, 4), 1),
                                            rate_unit="m3/day", rate_basis="reservoir")
# partition.arc_rates == (30.0, 60.0, 30.0)
```

Specs: [pattern-sweep-allocation.md](../../specs/pattern-sweep-allocation.md), [pattern-weighted-allocation.md](../../specs/pattern-weighted-allocation.md).

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `PermeabilityTensor` | Permeability in two directions and their cross term. | `xx`, `xy`, `yy`, `tensor_unit`, `_affine` |
| `StreamlineResult` | The streamlines traced and their units. | `lines`, `cancelled`, `length_unit`, `rate_unit` |
| `MultiwellModel` | Several wells in one uniform layer. | `wells`, `thickness`, `porosity`, `coordinate_space`, `length_unit`, `time_unit`, `rate_unit`, `rate_basis` |
| `PathTiming` | The times along one path. | `samples`, `distance`, `elapsed_time`, `panels`, `length_unit`, `time_unit` |
