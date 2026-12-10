# Python API design for engineering clients

[Domain contracts](contracts.md) · [Evidence crosswalk](trace.md) · [Resumen en español](resumen.md)

**Decision proposed for review.** Give Flucto a Python library it can call to fit a model, project it under different assumptions, compare production, process a map, allocate reported volumes, or evaluate a physical scenario. An engineer chooses the model and controls. Python checks whether that combination can produce the requested observable. A saved result must explain which observations and assumptions produced it.

The signatures in this proposal are illustrative contracts for a future release. The linked specifications describe the existing numerical behavior at commit `39cf30efd7b5a6c53b7998ce99c5a0c8235da8a4`. Existing public import paths need not survive. The package must remain usable by a plain Python caller without Flucto, a running service or a web framework.

## Client and library responsibilities

| Boundary | Client supplies or decides | Python validates and returns |
| --- | --- | --- |
| Data identity | Source revision, reported subject, effective mapping to completion and model well, observations available at the decision time, cohort membership including target policy | Unique declared keys, mapping coverage, temporal support, excluded IDs and reason. Preserve source IDs through aggregation. The library cannot authenticate the origin of caller data. |
| Physical meaning | Observable, phase, basis, units, datum, absolute vs gauge pressure, standard conditions, sign convention and applicable engineering regime | Check compatible quantities and explicit conversions; report the basis on outputs. Separate surface, reservoir and stock-tank volumes. Reject missing state data for conversion. |
| Models | Choose tagged family and supported geometry, fixed/free parameters, constraints, objective, cutoffs, external fluid/transport data and provenance | Verify family-specific combinations and domains before evaluation. Expose convergence, active bounds and weak identification; never select a physical regime from the numerical solver used. |
| Spatial interpretation | CRS, axis order, datum, units, revision, projection/provider, expected precision, field meaning, identity-to-location mapping and cell footprint | Reject incompatible coordinate spaces or unsupported geometry; preserve absent geometry as a coverage issue. Keep display selection, temporal accounting and modeled hydraulic connectivity distinct. |
| Execution | The client pins the library version, captures immutable input/config snapshots, controls access, persistence and transport, and chooses what to display | Immutable returned records with effective options, algorithm/version, numerical status, source keys, counts and units. No network access or external data lookup inside calculations. |

## Common types and defaults

Use frozen keyword-oriented request records with specific variants. The [reference](contracts.md) abbreviates those records in call shapes. Collections have stable ordering and explicit IDs; reject duplicate keys where the operation requires uniqueness.

- **Observation.** Carry subject ID, quantity, value or explicit null, unit/basis, observation support (instant, full interval or cumulative since a named origin), revision and availability time. A missing row, reported zero, null, and incomplete interval have distinct meanings. Measurement time and when the client learned it are separate fields.
- **Dates and clocks.** Monthly history uses calendar-month starts and complete half-open intervals. The first forecast row is a month-end baseline, followed by complete future months. Instantaneous rate–time, cumulative-volume curves, elapsed SI seconds and dimensionless time each use different coordinate types. Carry origins and left/right boundary convention where relevant.
- **Values.** Use finite numbers with declared units, ordered bounds and typed model parameters such as fixed, estimated within bounds, or supplied externally. A blank factor is not unity. Track source and state for external constants, mappings and fluid transport. A conversion between two reference states needs more than matching dimensions.
- **Defaults.** Physical assumptions, amount basis, model family, cohort selection, data cutoff, objective, boundary side, CRS and missing/zero policy are required where they affect the result. No implicit smoothing, interpolation, normalization or regime selection. For a method with a verified numerical default, the catalog pins its value by contract version and the result records the resolved value. For example, instantaneous radial quadrature defaults to relative tolerance 1e-8 and 20,000 evaluations. Expose supported tolerances and work limits per method. Hard validity limits are not tuning knobs.
- **Results and errors.** Return domain records such as FitResult(model, objective, diagnostics), Projection(rows, basis), GroupSummary(rows, counts), Surface(values, validity, geometry), Allocation(assigned, residuals), FluidState(properties, derivative_basis) or Response(states, scales). Each carries provenance. Raise a typed input/domain error with code, field and offending context for invalid requests. Return an explicit unavailable/partial outcome for insufficient support where the existing contract permits one. Distinguish numerical failure, exhaustion, boundary solution and weak identification. Failed solves must not become unconstrained predictions or silent zeros.

## Workflows and proposed call examples

These sketches show the payload decisions at each call. Identifiers such as `history_at_cutoff` stand for the validated records described above. They are not installation examples for v0.1.0.

**Decline.** Fit once; a projection may be requested many times with different horizons. For the three synthetic February, April and May volumes in the [existing example](../../examples/arps_monthly.py), the following calls should reproduce q0=128 bbl/day, D=ln(2)/29 per day, June volume 152.008832372833 bbl and closing rate 3.465595916833 bbl/day. Duong, SEPD and PLE accept supplied parameters for projection only.

```python
fit = decline.fit(history_at_cutoff, Exponential(window=Feb_through_May, max_D=1.0))
june = decline.project(fit.model, MonthEnds(as_of=May31, months=1))
quarter = decline.project(fit.model, MonthEnds(as_of=May31, months=3))
```

**Cohorts and comparison.** Freeze a group revision and an explicit include/exclude-target choice. Map reported subjects to completions on the effective dates. At the cutoff, filter each input revision by availability *before* computing peaks, filling events or aligning months. Confirm the target and peers have the same observable, basis, normalization and age clock. Compare monthly volume to monthly volume. A forecast closing rate cannot be compared with a peer’s period-average rate.

```python
peers = cohort.align(peer_rows_at_cutoff, FirstValid(), Unscaled())
band = cohort.percentiles(peers, min_count=3)
scenario = cohort.compare(june, band, mode=Scenario(target_age, volume_basis))
score = cohort.compare(june, held_out_actuals, mode=Validation(frozen_fit_id, score_window))
```

Scenario returns position relative to the peer distribution, contributing counts and uncovered periods. For peers [10,20,30] the exceedance P10/P50/P90 are 28/20/12. This dispersion is not uncertainty on the target forecast. Validation compares the frozen projection with subsequently available actuals using explicit matching and metrics; return paired residuals, count and undefined score for absent coverage. Peer percentiles cannot act as held-out actuals. Persist both cutoff snapshot and later evaluation revision. Peak alignment with a future peak or interpolation using a future observation invalidates retrospective scoring.

**Spatial.** `spatial.integrate_cells(survey, edges, lease)` returns supported area and integral over fractional intersections. For one 2 m × 2 m cell of constant thickness 3 m overlapping a polygon by 1 m², expect 1 m² of coverage and 3 m³ of integral. Explicit edges and center consistency matter even for one cell. Reject treating a WGS84 point or a display pixel as a cell footprint. Use a declared projection before applying planar metrics. Translate GeoJSON longitude/latitude to the geodesic backend’s axis convention explicitly.

**Pattern accounting and sweep.** `patterns.allocate_volumes(rows, memberships, factors, losses)` uses effective memberships and measured volumes. For 100 units of injection with a sole share of 0.5 and loss 0.2 on the assigned share, the retained assigned amount is 40 units. Keep the original amount, factor and loss available for reconciliation. A map selection can supply candidate IDs. It cannot establish membership, allocation factors or reservoir connectivity.

For a separate scenario, resolve those completions to modeled sources and sinks, convert to signed rates on the same reservoir basis and time interval, and supply the field, metric capture rules and seed weights. `sweep.paths(wells, seeds, field, integration)` yields terminated paths; `sweep.fronts(timed_paths, times, medium)` yields identified particle positions. Timing needs positive thickness and connected porosity and compatible coordinates/clock. `sweep.allocate(arrivals, weights, convention)` reports conditional shares and unassigned weight. Losing a path to a boundary is an outcome. A path, particle front or share supplies neither saturation nor measured production credit.

**Series.** `series.daily_rate(290, February2024, "bbl")` returns a calendar average of 10 bbl/day. Use an explicit half-open period with 29 days. A rate observation at the final instant is a different input type. For rolling or group reductions, require minimum count and null treatment; persist actual counts.

**Fluids and reservoir physics.** `aquifer.respond([0, 1], PressureStep(), Sealed(radius_ratio=2), controls)` returns dimensionless cumulative influx starting at zero. Changing the inner condition to ConstantRate requests a pressure-drop series with a different result type. For dimensional forecasts, supply a supported geometry or externally established productivity and storage. For fluid properties, a request such as `fluids.water(row, Brine(inputs), properties)` at 225°F, p=1500 psia and Pb=2000 psia needs salinity, viscosity surrogate consent and a separately supplied dry-gas Bg at that exact state on the declared standard basis. Missing Bg must fail, rather than implicitly using an ideal gas. Properties at one state do not by themselves supply tank storage or geometry.

## Discoverability without a runtime framework

Propose a small immutable in-package catalog: `catalog.describe(operation_id, variant_id, *, contract_version)` returns required types, observables, basis, fixed/configurable controls, defaults, hard ranges, optional backend and tested outputs; `catalog.supports(request)` checks structural eligibility. Actual numerical validity and convergence still require evaluation. Distinguish registered capability, installed optional backend and eligibility of this input. Release the catalog with the wheel; pin stable IDs and contract versions independently of Python class names. Never advertise every combination formed by fields of different records. Emit resolved contract and library versions in results. Do not advertise proposed comparison routes until implemented and accepted.

## Public surface consolidation

| Existing entry points or overlap | Proposed replacement and retained behavior | Evidence and decision |
| --- | --- | --- |
| Top-level `decline.prepare/fit/forecast` aliases and monthly-module entry points | Canonical `decline.fit` by observable, `decline.project` by curve/calendar; explicit preparation remains reusable validation where needed | The package initializer re-exports the monthly symbols. Retire duplicate import routes from the new surface. Preserve monthly integral fit, schedule/anchor controls and model-only projection. |
| `forecast_p50` and callers repeating monthly percentile + exponential fit + projection | One documented `cohort.project_median` composition returning coverage and reusable fit | The existing implementation imports monthly percentiles and decline code. Keep its tested bases, synthetic calendar origin and fit-window checks. |
| `monthly_sum/monthly_average`, linear vs spherical kriging, and `early_physical_rate` versus full radial `physical_rate` | One pattern summary with tagged reducer, one kriging operation with tagged variogram, one physical instantaneous-rate operation | Consolidate names. Keep zero denominator behavior, each variogram and both radial kernels. Unified radial dispatch imports both evaluators; preserve interval mean’s narrower domain. |
| Grid-package aliases, per-method stencil/solver/clip helpers and scalar bisection utility | Canonical spatial operations and internal numerical modules | The grid initializer re-exports subtraction and resampling; kriging imports grid validation. Preserve tested root endpoint, stagnation and budget handling. Avoid promising an arbitrary public Python callback path to Flucto. |
| Geometry forecast methods and separate pressure-schedule kinds | One tagged geometry forecast and one schedule with step/ramp variants | Geometry classes compose the tank balance. Preserve separate resistance formulas, pressure-side conventions and independent expert balance access. |
| Similar-looking water/oil compressibilities, dilute/finite-density transport, late/radial decline, Wd/pD and isolated radial sweep helpers | Keep separate physical contracts or explicit variants | Inputs, observables, limits or existing consumers differ. Late Fetkovich also consumes decline math. Unsupported combinations must remain unrepresentable. |

Removal is a future **surface** decision. Before dropping an old route, map it to its replacement, inspect static imports and replay existing tests through both routes, including external-client acceptance. Retain its implementation if another route uses it or if it has independent engineering meaning. No numerical kernel currently qualifies for deletion. An absent Flucto call site alone cannot establish lack of practical use.

## Acceptance before exposing a route

1. Build the candidate wheel from an exact Git archive, record commit/tree/digest, install non-editably with `--no-deps` in clean environments and run from outside the checkout with isolated Python. Exercise Python 3.11 and 3.12 base plus the supported optional geodesic backend. Verify imports, package dependencies, and a clear unavailable-backend response.
2. For every row in the [crosswalk](trace.md), run success, boundary and rejection fixtures via the intended public route; compare values with the existing oracle and method-specific tolerance. For internal bisection test its numerical contract directly. Verify rejected states, missing results and partial support with the same care as successful values. Reproduce the June example through fit and repeated projections without refitting.
3. Replay the same revision twice. Inject a later revision, future peak and future event separately. All must leave the cutoff fit, cohort, forecast and scenario unchanged; held-out scoring may change only when the evaluation revision changes. With no paired actuals the score is unavailable. Reject target membership or mapping changes without a new revision.
4. Exercise every catalog route, required/forbidden option, tolerance bound and result type. Compare implementation to advertised capability, optional-backend availability and linked specification. Negative combinations include partial anisotropic horizontal wells, variable S/J plus pressure schedules, early radial means, unvalidated transport claims and pressure-only two-parameter identification.
5. Test basis mismatches across domains: rate versus interval volume, gauge versus absolute pressure, surface versus reservoir volume, salinity mass versus volume basis, incompatible standard p/T, longitude/latitude order and CRS, date versus instant, signed versus retained injection. For map-to-pattern joins include duplicate names, absent geometry, overlapping effective dates and unassigned weights. Test conservation of reported volumes, integrated coverage, PSS material balance and cutoff inside a calendar month.
6. Have the first client call installed operations using a synthetic versioned payload with explicit engineering inputs, then replay from saved provenance. Exercise unsupported requests and render diagnostics separately from values. Passing repository CI establishes regression evidence only; client integration, field validation and physical applicability need their own evidence.

The baseline source audits exercised 166 decline/cohort tests, 157 spatial/pattern tests with five optional skips, and 356 series/physical tests. These results describe existing behavior. The proposed signatures, catalog, comparison modes and client replay require implementation and independent acceptance.
