# `petro_methods.sweep`

Streamlines, pore travel times, particle fronts and injector-producer allocation in a planar field of radial wells. The field is a superposition of signed point sources in a homogeneous layer: positive rate injects, negative produces, zero is inactive. Rates are net volume rates at reservoir conditions (`rate_basis="reservoir"`). Every rejection raises `petro_methods.PetroMethodsError` with a stable `error.code`.

## Shared records

- `RadialWell(well_id, x, y, rate)`: projected coordinates and signed rate.
- Field spec, one of:
  - `Isotropic()`: uniform permeability.
  - `Anisotropic(tensor, origin)`: `tensor` is `PermeabilityTensor(xx, xy, yy, tensor_unit="relative")`, symmetric positive definite; `origin` is the (x, y) origin of the affine metric frame. Tracing runs in the metric frame and maps back to physical x/y; metric circles become physical ellipses.
- `TraceControls(metric_bounds, seed_count, metric_seed_radius, metric_step, metric_stop_radius, max_steps, cancellation_tolerance)`: fixed-step Euler controls, all required. Lengths are metric-frame lengths; for `Isotropic` they are physical lengths. `seed_count` is 1 to 1024, `max_steps` 1 to 100000, seeds times steps at most 1000000, `metric_seed_radius > metric_stop_radius > 0`, `0 <= cancellation_tolerance < 1`.
- `TimingControls(max_panel_length, max_panels, exclusion_radius, minimum_speed, stagnation_tolerance, minimum_forward_cosine)`: Simpson-panel transit controls, all required, metric-frame lengths.

The specs set no verified default for any control, so none has one. The spec cases use `cancellation_tolerance=1e-12`, `stagnation_tolerance=1e-12`, `minimum_speed=0` and `minimum_forward_cosine=0.9`.

## Streamlines

`trace(wells, field, *, coordinate_space, length_unit, rate_unit, rate_basis, controls, cancel=None) -> StreamlineTrace`

Seeds `seed_count` points uniformly on a circle around every positive-rate well, starting on +x, and follows the normalized field direction. Lines carry geometry only, not time.

- `coordinate_space="projected"`, `length_unit` in `m`, `km`, `ft`, `rate_unit` in `m3/day`, `bbl/day`.
- `cancel`: optional callable returning `bool`, polled every step. A `True` stops tracing and sets `metric_result.cancelled`.
- `StreamlineTrace(metric_result, physical_lines, tensor, origin)`. `physical_lines` are `Streamline(source_id, seed_index, points, termination, target_id, steps)`. `termination` is one of `producer_reached`, `source_encounter`, `boundary`, `outside_bounds`, `max_steps`, `stagnation`, `no_progress`, `cancelled`.
- Rejections: `invalid_field`, `invalid_controls`, `invalid_rate_basis`, `invalid_unit`, `invalid_bounds`, `invalid_limit`, `invalid_setting`, `duplicate_well`, `not_spd`.

```python
from petro_methods import sweep

wells = [sweep.RadialWell("I", 0, 0, 31.41592653589793), sweep.RadialWell("P", 10, 0, -31.41592653589793)]
controls = sweep.TraceControls(metric_bounds=(-5, -5, 15, 5), seed_count=4, metric_seed_radius=1,
                               metric_step=0.5, metric_stop_radius=0.5, max_steps=200,
                               cancellation_tolerance=1e-12)
traced = sweep.trace(wells, sweep.Isotropic(), coordinate_space="projected", length_unit="m",
                     rate_unit="m3/day", rate_basis="reservoir", controls=controls)
# seed 0 -> producer_reached "P"; seeds 1, 2, 3 -> boundary
aniso = sweep.Anisotropic(tensor=sweep.PermeabilityTensor(4, 0, 1, tensor_unit="relative"), origin=(0, 0))
spd = sweep.trace(wells, aniso, coordinate_space="projected", length_unit="m",
                  rate_unit="m3/day", rate_basis="reservoir", controls=controls)
# spd.physical_lines[0].points[0] == (1.414213562373095, 0.0)
```

Specs: [pattern-streamlines.md](../../specs/pattern-streamlines.md), [pattern-anisotropy.md](../../specs/pattern-anisotropy.md).

## Travel times and fronts

`fronts(wells, times, field, *, thickness, porosity, coordinate_space, length_unit, time_unit, rate_unit, rate_basis, trace_controls, timing_controls, cancel=None) -> SweepFronts`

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
result = sweep.fronts(wells, [0, 4, 8], sweep.Isotropic(), thickness=10, porosity=0.25,
                      coordinate_space="projected", length_unit="m", time_unit="day",
                      rate_unit="m3/day", rate_basis="reservoir",
                      trace_controls=controls, timing_controls=timing)
# seed 0 arrives at P after 8.0396 day; at t=4 its position is (5.053, 0.0)
```

Specs: [pattern-multiwell-time.md](../../specs/pattern-multiwell-time.md), [pattern-fronts.md](../../specs/pattern-fronts.md), [pattern-anisotropic-fronts.md](../../specs/pattern-anisotropic-fronts.md).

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

`seed_outcomes(lines) -> tuple[SeedTermination, ...]`

Maps traced lines to outcomes: `producer_reached` becomes `arrived`; `cancelled`, `max_steps`, `stagnation` and `no_progress` become `incomplete`; `boundary`, `outside_bounds` and `source_encounter` become `terminated`. Rejects unknown terminations with `invalid_line`.

`allocate(injectors, producers, terminations, weighting, *, rate_unit, rate_basis) -> WeightedAllocation`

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
  - `WeightedInjectorBalance(balance, weighted_seeds, unweighted_seeds, declared_fraction, assigned_fraction, terminated_fraction, incomplete_fraction, missing_outcome_fraction, unrepresented_fraction, exact)`. The six fraction fields are floats. `exact` has the same fraction fields as `"numerator/denominator"` strings. `balance` is an `InjectorBalance` with seed counts per status and assigned and unassigned rates.
  - `ProducerBalance(producer_id, net_rate, assigned_rate, producer_factor)`. `producer_factor` is assigned rate over produced rate, `None` for zero or unknown production, and is not clamped at 1.
- Rejections: `invalid_weighting`, `missing_weight`, `overallocated_weights`, `duplicate_seed`, `unknown_injector`, `unknown_producer`, `ambiguous_role`, `invalid_limit`, `invalid_rate_basis`.

```python
outcomes = sweep.seed_outcomes(traced.physical_lines)
allocation = sweep.allocate([sweep.Injector("I", 31.41592653589793, 4)],
                            [sweep.Producer("P", -31.41592653589793)],
                            outcomes, sweep.EqualSeeds(), rate_unit="m3/day", rate_basis="reservoir")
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
