# Python domain contracts

[Design decisions](design.md) · [Resumen en español](resumen.md) · [Evidence trace](trace.md)

Each row specifies a proposed Python call shape and the behavior its adapter must preserve. Arguments are required unless a default is stated. Names in parentheses stand for typed records or enums, not JSON dictionaries. The evidence column links to the existing implementation contract; additional result metadata and consolidated names are design requirements. Case numbers are stable review references for this baseline.

## Decline

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 5 | `decline.fit(history, Exponential(window, max_D))` | Monthly oil totals, first-of-month dates, complete months, bbl. Fit q0 and nominal D/day by volume SSE; at least three positive months. Reject measured zero inside the window. Gaps retain elapsed days. Default upper D=1/day for this variant. | [Contract](../../specs/arps-monthly.md) |
| 6 | `decline.fit(history, Hyperbolic(window, b, D_bounds))` | Fixed 0<b<1 or Estimate(bounds strictly inside (0,1)); fixed b needs three positive complete months, free b five. Return parameter/profile diagnostics; boundary or flat profiles cannot establish b. A supplied model can go directly to project. | [Contract](../../specs/arps-free-b.md) |
| 7 | `decline.fit(history, Harmonic(window, max_D))` | b=1, estimate q0 and D from positive complete months or project a supplied model. Preserve near-constant limits, calendar integrals and upper-bound diagnostics. | [Contract](../../specs/arps-general-fit.md) |
| 8 | `decline.project(Duong(origin, anchor, rate, a, m), calendar)` | Daily convention, positive anchor age/rate, a>0, m>1, additive rate zero. Return integrated volumes and closing rates. Initial singularity and overflow constrain valid queries; production can increase before the peak. | [Contract](../../specs/duong.md) |
| 9 | `decline.project(SEPD(anchor, q0, tau_days, n), calendar)` | Positive q0 and tau, 0<n≤1. Integrate calendar days. Reject unsupported integration range even if an endpoint rate is finite; n=1 is exponential. | [Contract](../../specs/sepd.md) |
| 10 | `decline.project(PLE(anchor, q0, C, D_inf, n), calendar)` | C≥0 in day⁻ⁿ, D_inf≥0 in day⁻¹, 0<n≤1. Return monthly integrals. D_inf=0 gives stretched exponential; n=1 combines exponential coefficients. Preserve numerical-domain errors. | [Contract](../../specs/ple.md) |
| 11 | `decline.fit(points, RateTime(origin, basis, objective, bounds, controls))` | Instantaneous rates versus time. Fixed-b transformed regression and common-rate-error refinement are separate objectives. Fixed transformed b=0 or [1e-6,1], positive rates and ≥2 distinct times; free-b refinement allows zero and needs ≥3 distinct times. Return objective units, reference rate, residuals, starts, active bounds and identification. | [Contract](../../specs/decline-rate-time-refinement.md) |
| 12 | `decline.fit(points, RateCumulative(N0, b, objective, bounds))` | Positive instantaneous rate versus increasing cumulative bbl; fixed b in [0,1]. Return cumulative-coordinate fit and diagnostics. Choose unconstrained or active constraints with positive prediction floor. For b>0 require fixed q0 for the supported additional nominal-D bound. Never fit monthly averages implicitly. | [Contract](../../specs/decline-rate-cum-active.md) |
| 13 | `decline.convert_decline(value, interval, b, convention, direction, representation)` | Nominal/effective, tangent/secant and fraction/percent are explicit. Return value with output unit. Reject nonpositive duration, complete effective loss and unrepresentable results. | [Contract](../../specs/decline-conventions.md) |
| 14 | `decline.reanchor(model, anchor, action)` | Translate forward preserving point rates and integrals, or rescale to an explicit positive instantaneous rate or full-month volume. Rescaling changes the forecast. Reject mismatched observable or date. | [Contract](../../specs/anchoring.md) |
| 15 | `decline.schedule(segments)` | Adjacent finite half-open calendar intervals with D,b. First segment has an explicit initial rate; later transitions continue rate or reset it. Return queryable schedule; reject holes/overlaps. At a reset report the appropriate side. | [Contract](../../specs/arps-schedule.md) |
| 16 | `decline.stop(curve, horizon, limits, cumulative_basis)` | Select rate/time/volume limits; provide historical baseline when applicable. First continuous crossing is definitive. Return partial integrated volume, crossing instant, tied causes and side rates. No monthly proration or later reactivation. | [Contract](../../specs/forecast-limits.md) |

## Cohorts

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 20 | `cohort.align(rows, FirstValid(), factors)` | Explicit completion IDs and monthly history. First non-null, including measured zero, defines offset zero. Return anchor and signed offsets; all-null member has no anchor. | [Contract](../../specs/typewell-alignment.md) |
| 21 | `cohort.align(rows, Peak(), factors)` | Earliest maximum wins ties; freeze eligible rows at the cutoff first. Reject duplicate completion/month or absent anchor. | [Contract](../../specs/typewell-alignment.md) |
| 22 | `cohort.align(rows, Event(months_by_id), factors)` | One supplied month-start per selected member. Negative offsets allowed; reject missing or extra IDs. | [Contract](../../specs/typewell-alignment.md) |
| 23 | `cohort.align(rows, anchor, FixedFactors(by_id, basis))` | Positive divisor per completion or explicit Unscaled. Return raw value, normalized value, factor and units. Preserve nulls and zeros; reject key mismatch. | [Contract](../../specs/typewell-alignment.md) |
| 24 | `cohort.percentiles(aligned, min_count)` | One value per completion/relative month in the same unit. Return valid count and exceedance P10/P50/P90. [10,20,30] gives [28,20,12]; insufficient coverage returns absent percentiles, not zero. | [Contract](../../specs/typewell-statistics.md) |
| 25 | `cohort.distribution(sample, Empirical())` | Finite same-unit sample, repeated values retain weight. Return right-continuous P(X≤x) for query x. Empty usable sample fails. | [Contract](../../specs/typewell-statistics.md) |
| 26 | `cohort.distribution(sample, NormalMLE())` | Explicit normal model; return count, mean, population sigma and CDF diagnostics. Constant sample reports zero variance. | [Contract](../../specs/typewell-statistics.md) |
| 27 | `cohort.event_values(events, queries, members, mode, linear_fallback)` | Numeric events per completion, explicit dated queries, method and fallback. Return value with provenance of filling. Freeze event availability before interpolation. No implicit cross-member fill. | [Contract](../../specs/typewell-events.md) |
| 28 | `cohort.project_median(group, calendar, fit_spec)` | Covered P50 monthly volumes in bbl, supplied base month, minimum count, fit window, cutoff and horizon. Compose the verified monthly exponential fit; return coverage, fit and forecast. Reject incompatible units and insufficient history. | [Contract](../../specs/typewell-forecast.md) |

## Spatial analysis

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 32 | `spatial.subtract(left, right)` | Matching centers, shape, CRS, axis and value units. Return ordered cellwise differences and no-data mask. Reject mismatches. | [Contract](../../specs/grid-subtract-aligned.md) |
| 33 | `spatial.resample(surface, target_geometry, Bilinear())` | Compatible CRS and units, explicit centers. Return values/support on target; no implicit projection, extrapolation or fabricated neighbor values. | [Contract](../../specs/grid-bilinear-resample.md) |
| 34 | `spatial.estimate(samples, target, IDW(power, neighbors))` | Distinct finite XY, positive power, optional inclusive radius, min/max neighbors. Return surface with unsupported cells flagged and exact sample hits retained. | [Contract](../../specs/grid-idw.md) |
| 35 | `spatial.estimate(samples, target, ThinPlate(neighbors))` | At most 256 samples, 3–12 selected neighbors, noncollinear support. Return interpolated surface with insufficient/singular support distinguished. | [Contract](../../specs/grid-thin-plate.md) |
| 36 | `spatial.estimate(samples, target, Kriging(Linear(nugget,slope),neighbors))` | Nonnegative coefficients, not both zero; slope in value²/length; 2–12 neighbors, at most 256 samples. Report invalid model or unsupported solve. | [Contract](../../specs/grid-ordinary-kriging.md) |
| 37 | `spatial.estimate(samples, target, Kriging(Spherical(nugget,sill,range),neighbors))` | Partial sill and nugget in value², positive correlation range in coordinate units. Search radius is independent. Return ordinary-kriging estimate and support diagnostics. | [Contract](../../specs/grid-ordinary-kriging.md) |
| 38 | `spatial.mask_centers(surface, polygon)` | Planar exterior and disjoint holes with matching CRS/unit. Return center-selected surface; center inclusion is a different operation from fractional cell coverage. | [Contract](../../specs/grid-polygon-mask-area.md) |
| 39 | `spatial.contours(surface, levels, saddle)` | Rectilinear centers, ≥2 on each axis, unique levels, explicit high/low saddle choice. Return open/closed isolines with breaks at missing support. | [Contract](../../specs/grid-contours.md) |
| 40 | `spatial.overlay(a,b,intersection)` | Valid planar polygons with optional holes, matching CRS/units. Return shared polygonal components, possibly empty; reject invalid topology. | [Contract](../../specs/grid-overlay.md) |
| 41 | `spatial.overlay(a,b,union)` | Same contract. Return combined polygonal components with holes retained. | [Contract](../../specs/grid-overlay.md) |
| 42 | `spatial.overlay(a,b,difference)` | Operand order required. Return parts of a outside b, including newly formed holes. | [Contract](../../specs/grid-overlay.md) |
| 43 | `spatial.overlay(a,b,symmetric_difference)` | Return regions exclusive to either valid operand. Preserve disconnected components and empty output. | [Contract](../../specs/grid-overlay.md) |
| 44 | `spatial.area(polygon)` | Projected coordinates and linear unit. Return exterior area minus holes in squared unit; invalid rings fail. | [Contract](../../specs/grid-polygon-mask-area.md) |
| 45 | `spatial.integrate_cells(surface, edges, region).covered_area` | Explicit monotone edges including singleton axes, matching midpoints, ≤1024 cells. Return supported overlapping area; distinguish geometric area and masked cells. | [Contract](../../specs/grid-coverage-integral.md) |
| 46 | `spatial.integrate_cells(surface, edges, region).integral` | Declare cell-constant values and basis. Return sum of value times actual supported overlap, units and coverage; partial cells and holes contribute only their overlap. | [Contract](../../specs/grid-coverage-integral.md) |

## Pattern accounting and sweep

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 50 | `patterns.members_at_month(memberships, months)` | Stable set/pattern/completion IDs, half-open effective intervals, optional open end, unique month starts. Return active memberships; reject ambiguous preconditions. | [Contract](../../specs/pattern-allocation.md) |
| 51 | `patterns.allocate_volumes(records, memberships, factors, losses)` | One nonnegative production/injection record per completion/month on a common volume basis. Factors/losses in [0,1]. Return assigned volumes and retained injection; report residual/unassigned separately. | [Contract](../../specs/pattern-allocation.md) |
| 52 | `patterns.select(groups, operation, completion_filter)` | Qualified (set,pattern,completion) IDs, union/intersection or explicit filter, ≤5 nonempty patterns. Return membership selection without double counting; never join display names. | [Contract](../../specs/pattern-aggregation.md) |
| 53 | `patterns.summarize_monthly(records, selection, Sum())` | Unique source record IDs and consistent units. Return monthly group sum and participation. Reject duplicate contributions or incompatible records. | [Contract](../../specs/pattern-aggregation.md) |
| 54 | `patterns.summarize_monthly(records, selection, Mean(zero_policy))` | Choose include/exclude measured zero. Return average and denominator/coverage; empty eligible population is undefined. | [Contract](../../specs/pattern-aggregation.md) |
| 55 | `patterns.geometry(members, metric)` | Choose projected planar x/y with matching units or declared WGS84 geodesic contract and optional supported backend. Return outline, areas and distances with metric; reject unsupported extent/backend or degenerate geometry per variant. | [Contract](../../specs/pattern-geodesic.md) |
| 56 | `sweep.paths(wells, seeds, field, integration)` | Signed reservoir rates, explicit roles, model coordinates, capture radii, stop/budget controls; isotropic or homogeneous SPD tensor. Return identified numerical paths with terminal causes. Retain direct radial field, particle velocity, isolated radial time and multiwell path timing as expert operations. | [Contract](../../specs/pattern-anisotropy.md) |
| 57 | `sweep.fronts(timed_paths, times, medium)` | Require compatible path clock, connected porosity, thickness, physical units and common homogeneous field. Return sampled particle positions at times plus arrival/support status. These are not saturation contours. | [Contract](../../specs/pattern-anisotropic-fronts.md) |
| 58 | `sweep.allocate(arrivals, seed_weights, convention)` | Choose supplied tube/seed weights or explicit equal-weight convention; retain isolated radial partition. Return conditional shares by destination plus uncaptured share. Interference precludes inferring physical tube shares from seed counts. | [Contract](../../specs/pattern-weighted-allocation.md) |

## Series

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 62 | `series.group(rows, periods)` | Explicit disjoint half-open date periods. Preserve empty periods, equal-date rows and opaque values. Reject uncovered observations. | [Contract](../../specs/series-calendar.md) |
| 63 | `series.shift(date, offset, month_end) / series.difference(a,b,month_end)` | Whole months before days; clip or raise for nonexistent target day. Return date or directed months plus residual days; reject overflow. | [Contract](../../specs/series-calendar.md) |
| 64 | `series.elapsed(start, stop)` | Return signed actual days and fractional months measured by monthly anniversaries. Preserve gaps. | [Contract](../../specs/series-calendar.md) |
| 65 | `series.daily_rate(volume, period, volume_unit)` | Nonnegative measured volume and actual calendar days → period-average daily rate. Reject missing volume or empty duration. | [Contract](../../specs/series-calendar.md) |
| 66 | `series.scale(values,factor,unit) / series.convert(values,conversion)` | Explicit normalization or multiplicative unit conversion. Preserve null and unit metadata; reject incompatible conversion or overflow. Labels alone cannot establish physical compatibility. | [Contract](../../specs/series-scaling.md) |
| 67 | `series.rolling(values,windows,reduction)` | Sum/mean over caller-supplied advancing index windows; min_points and omit/propagate null policy. Return nullable values; malformed windows fail. | [Contract](../../specs/series-reductions.md) |
| 68 | `series.by_period(rows,periods,reduction)` | Sum, mean, min/max, first/last in observation order. Return counts and nullable values. Reject uncovered/invalid ordering. | [Contract](../../specs/series-reductions.md) |
| 69 | `series.accumulate(values,resets,reduction)` | Reset before explicit increasing row indices; return prefix results. Missing does not reset. | [Contract](../../specs/series-reductions.md) |
| 70 | `series.dispersion(values,statistic,normalization,center,min_points,null_policy)` | Variance/std sample or population; absolute deviation uses mean distance to mean or median. Return null for insufficient count; reject incompatible convention. | [Contract](../../specs/series-reductions.md) |
| 71 | `series.correlate(left,right,min_pairs)` | Pair by unique keys; return Pearson coefficient, contributing keys or constant/insufficient status. Reject duplicate keys. | [Contract](../../specs/series-comparison.md) |
| 72 | `series.combine(rows,columns,operation,min_points,null_policy)` | Sum/mean named comparable columns per row. Missing column differs from supplied null. Return nullable row values. | [Contract](../../specs/series-comparison.md) |
| 73 | `series.select(rows,selection,absence,duplicates)` | Select by zero-based positions or dates. Preserve query order/repeats. Explicit duplicate/absence rules distinguish absent row and null measurement. | [Contract](../../specs/series-comparison.md) |
| 74 | `series.change(base,current)` | Return signed difference and percent using signed base. Zero base leaves percent undefined; null operand yields missing status. | [Contract](../../specs/series-comparison.md) |
| 75 | `series.sample(points,queries,Linear(),outside,missing)` | Strictly increasing XY, explicit null support, outside raise/null. Return values in query order; reject duplicate knots. | [Contract](../../specs/series-interpolation.md) |
| 76 | `series.sample(points,queries,Hold(side),outside,missing)` | Previous/next between knots; exact knot takes its own value. Unsupported queries follow declared policy. | [Contract](../../specs/series-interpolation.md) |
| 77 | `series.integrate(points,start,stop,method,missing)` | Trapezoid for linear, rectangles for holds. Return signed area, complete flag and missing segments. Optional omission means partial integral. | [Contract](../../specs/series-interpolation.md) |
| 78 | `_internal.bisect(function,bracket,tolerances,budget)` | Retain bracketed solver, endpoint checks, residual, stagnation and budget outcomes. No general callback endpoint in proposed client API. | [Contract](../../specs/series-numerics.md) |
| 79 | `series.fit_trend(points,degree,selection,missing)` | Linear/quadratic least squares; return coefficients on centered/scaled axis, transform, residuals and counts. Reject rank deficiency or unsupported degree. | [Contract](../../specs/series-polynomial-fit.md) |
| 80 | `series.score_r2(pairs,min_pairs,missing)` | Observed/predicted aligned pairs. Return R² and counts; undefined for constant observations or insufficient support. | [Contract](../../specs/series-numerics.md) |
| 81 | `series.discount(flows,effective_rate,period,unit)` | Explicit times in named periods, signed amounts, effective fractional rate >−1. Return present values per flow preserving nulls; no economic cutoff assumed. | [Contract](../../specs/series-discount.md) |

## Fluids and reservoir physics

| Case | Proposed operation | Inputs, controls, results and limits | Evidence |
| --- | --- | --- | --- |
| 85 | `fluids.oil(state, BlackOil(inputs), properties)` | API gravity, gas gravity, Rsb, p/T and standard basis. Return Pb, Rs, Bo, co, sided derivatives, dead/live viscosities. Checked state needs compatible dry-gas Bg below Pb only; upper integrated co=K/p and constant-co expert family remain distinct. | [Contract](../../specs/pvt-oil-checked-state.md) |
| 86 | `fluids.water(state, Brine(inputs), properties)` | NaCl basis, Pb, external Bg below Pb, explicit methane-free viscosity surrogate consent. Joint 200–250°F, p/Pb 1000–4000 psia, 0–15 wt%. Return Bw, density, Rsw, Cw and viscosity; effective Cw below Pb differs from liquid derivative. Checked oil/water Bg matches row p/T, RB/scf, dry 60°F/14.65 psia. | [Contract](../../specs/pvt-water-effective-state.md) |
| 87 | `fluids.gas(state, GravityGas(inputs), properties)` | Caller declares dry sweet gas, air molar mass, gravity, absolute p/T, reference p/T and Zsc. Return McCain pseudocriticals, Kareem Z/derivative, Bg, density, Lee viscosity and Cg on domain intersection. Preserve supplied-Z and supplied-derivative expert routes. | [Contract](../../specs/pvt-gas-state.md) |
| 88 | `fluids.gas(state, Composition(inputs), properties) / fluids.transport(state,transport)` | Separate Kay fraction policy, unique gas-root Peng–Robinson state and binary transport. Supply component fractions/constants/masses, pair interactions and reference state. Dilute viscosity and finite first-density viscosity use explicit external pure/pair transport. Reject multiple/ill-conditioned PR roots. First-density ≤300 mol/m³, finite evidence only ten CO₂/N₂ CN10 states, xCO₂=0.89980. No verified finite methane transport (0/137 cited points in density domain); no flash or continuous validity claim. | [Contract](../../specs/pvt-first-density-gas-viscosity.md) |
| 89 | `reservoir.forecast(Vertical(geometry),tank,times)` | Centered sealed finite-radius disk or centered rectangular small-source case (aspect 1–4). Supply k, viscosity, dimensions, supported skin, initial pressure, fixed pwf and storage. Return resistance/J, average pressure, reservoir rate and cumulative. Reject unsupported shape or resistance. | [Contract](../../specs/pvt-vertical-coverage.md) |
| 90 | `reservoir.forecast(Fractured(geometry),tank,times)` | Fully penetrating ideal fracture between equal closed slabs (area per side), or finite conductivity in full rectangle (aspect ¼–4, F/(kH) .01–1e6). Return J and reservoir states. Reject partial height/length and out-of-domain ratios. | [Contract](../../specs/pvt-fracture-coverage-contract.md) |
| 91 | `reservoir.forecast(Horizontal(geometry),tank,times)` | Centered closed box. Choose full isotropic, full diagonal transverse anisotropy or longitudinal partial isotropic Case 1 (L/b=.5–1). Return resistance, J and tank response. Reject anisotropy plus partial penetration. | [Contract](../../specs/pvt-horizontal-coverage-contract.md) |
| 92 | `reservoir.schedule(tank,Step(intervals),queries,flow_mode)` | Constant J,S, initial pressure, contiguous absolute-pwf intervals, query time and left/right side. Pressure and cumulative continuous at jumps; rate may jump. Reject unavailable side or reverse flow under production-only policy. | [Contract](../../specs/pvt-pressure-schedules.md) |
| 93 | `reservoir.schedule(tank,Ramp(intervals),queries,flow_mode)` | Independent endpoint pressures per interval allow ramps and explicit jumps. Return pressure/rate/cumulative; validate production-only over complete schedule or accept explicit signed flow. | [Contract](../../specs/pvt-pressure-schedules.md) |
| 94 | `reservoir.balance(tank,pwf,times,controls)` | Constant J,S or positive tabulated J(p),S(p), explicit reservoir volume/inventory reference, Pa/m³/s conventions. Return mean pressure, reservoir rate, cumulative and numerical diagnostics. No table extrapolation or variable-coefficient pressure schedule. | [Contract](../../specs/pvt-pss-variable.md) |
| 95 | `reservoir.fit(observations,geometry,objective,bounds,window)` | Rate→S with fixed J supports vertical disk and full centered isotropic horizontal. Joint rate→J,S, pressure→S with J fixed, cumulative since t=0→J,S require vertical disk. Return parameters, predictions, residuals, active bounds and identification. Pressure alone observes J/S. Reject incompatible geometry, observable or basis. | [Contract](../../specs/pvt-physical-typecurve-observables.md) |
| 96 | `reservoir.late(history_or_match, LateBDF(basis,origin,window,b,controls))` | Caller declares boundary-dominated regime. Match point or fit dated rates, fixed b or bounded free b for empirical branch; single-phase constant pwf requires b=0. Return model with rate/volume and objective diagnostics; no regime detection. | [Contract](../../specs/fetkovich-late-free-b.md) |
| 97 | `reservoir.radial(times,scales,observable,controls)` | Finite well, constant pwf, infinite exterior. Instantaneous dimensionless/physical surface rate for .01≤tD≤1e6. Means require both endpoints in [1,1e6]. Supply permeability, thickness, viscosity, porosity, compressibility, radius, pressure drawdown and volume factor for scaling. Reject initial accumulation or unsupported time. | [Contract](../../specs/fetkovich-radial.md) |
| 98 | `aquifer.respond(times,inner_boundary,exterior,controls)` | Fixed-pressure step gives cumulative Wd; fixed rate gives inner pressure pD. Infinite Wd at 0 or [1e-8,1e6], pD at 0 or [1e-4,1e3]. Sealed R=1.5–3 at 0 or [.001,100] for both. Return discriminated dimensionless response. Reject unsupported geometry/time or exhausted numerical budget. | [Contract](../../specs/pvt-aquifer-coverage-contract.md) |

## Proposed callable types and return contracts

The compact forms above name the common arguments. The following type sketch fixes the boundaries between adapters. Each Request or Spec is an immutable discriminated record whose required fields and range checks depend on its case above. Metadata travels on the inputs and results. The client may serialize those records independently of the Python implementation.

```python
decline.fit(history: MonthlyVolumes | RateTimes | RateCumulatives, spec: FitSpec) -> FitResult
decline.project(curve: DeclineCurve | ArpsSchedule, calendar: MonthEnds) -> Projection
cohort.align(rows: CompletionMonths, anchor: AnchorRule, factors: FactorRule) -> AlignedGroup
cohort.compare(target: Projection, reference: GroupSummary | ActualSeries,
               *, mode: Scenario | Validation) -> ScenarioComparison | ValidationScore
spatial.estimate(samples: PointSampleSet, target: GridGeometry, method: Estimator) -> Surface
patterns.allocate_volumes(records: CompletionVolumes, memberships: EffectiveMemberships,
                          factors: AllocationFactors, losses: InjectionLosses) -> AllocatedVolumes
sweep.paths(wells: ModelWells, seeds: Seeds, field: FlowField, integration: TraceControls) -> Paths
series.sample(points: XYSeries, queries: Positions, method: Linear | Hold,
              outside: OutsidePolicy, missing: MissingPolicy) -> SampledSeries
fluids.gas(state: GasConditions, model: GravityGas | Composition,
           properties: PropertySelection) -> GasState
reservoir.fit(observations: PhysicalMeasurements, geometry: FitGeometry, objective: PhysicalObjective,
              bounds: ParameterBounds, window: TimeWindow) -> PhysicalFitResult
aquifer.respond(times: DimensionlessTimes, inner_boundary: PressureStep | ConstantRate,
                exterior: Infinite | Sealed, controls: SolverControls) -> WdSeries | PressureDropSeries
```

**Additional expert variants.** Keep independent property or physical subproblems accessible when their domains or external inputs differ. The proposal includes these operations alongside the state and workflow routes.

| Proposed call | Inputs, result and boundary | Verified reference |
| --- | --- | --- |
| `fluids.oil_equilibrium(state, Standing(constant_co))` | Supply constant liquid compressibility over the interval above Pb. Return equilibrium volumetrics without forcing the narrower transport intersection. | [Oil equilibrium](../../specs/pvt-oil-equilibrium.md) |
| `fluids.water_property(state, family)` | Request McCain solution gas/volumetrics/viscosity, Osif liquid compressibility or Kestin NaCl viscosity with its own salinity basis and pressure/temperature window. The state wrapper must not widen a correlation’s domain. | [Water](../../specs/pvt-water.md), [liquid state](../../specs/pvt-water-state.md) |
| `fluids.gas_property(state, supplied_z_or_derivative, property)` | Density, Bg or Cg from supplied Z and any required derivative or reference Zsc; pseudo-reduced coordinates, Kareem Z and Lee viscosity retain individual contracts. | [Gas gravity](../../specs/pvt-gas-gravity.md), [Z](../../specs/pvt-gas-explicit-z.md), [transport](../../specs/pvt-gas-transport.md) |
| `fluids.mix(components, Kay(fraction_policy))` | Caller-supplied properties and explicit strict or normalize policy; return molar mass and uncorrected pseudocriticals. | [Kay](../../specs/pvt-gas-composition.md) |
| `fluids.transport(state, BinaryDilute(inputs) or FirstDensity(inputs))` | For dilute viscosity supply composition, pure and interaction viscosities and interaction parameter. Finite first-density additionally requires molar density at the same state, diameters and thermal co-volumes. Preserve reference evidence separately from input eligibility. | [Dilute](../../specs/pvt-dilute-gas-mixture-viscosity.md), [finite density](../../specs/pvt-first-density-gas-viscosity.md) |
| `sweep.velocity(location, field, medium)`, `sweep.time_path(path, field, medium, controls)` | Return physical velocity or elapsed times on a supplied compatible path. For an isolated constant-rate injector retain analytic radial travel time and weighted radial partition. Expose invalid metrics, stagnation and incomplete paths. | [Isolated radial](../../specs/pattern-travel-time.md), [multiwell timing](../../specs/pattern-multiwell-time.md), [weights](../../specs/pattern-weighted-allocation.md) |

**Fit and state diagnostics.** Return the actual regression objective, units of residuals, selection/exclusion counts, convergence status, active constraints, condition or sensitivity measures available for that family and resolved solver options. Never manufacture uncertainty bands for a method that returns none. For PVT record branch relative to Pb, side of each derivative, external property source and reference conditions. For reservoir models report reservoir versus surface rate and the time/pressure/volume scales. For geometry record the source CRS and transform identity; for geographic patterns retain the verified local WGS84 window (absolute latitude ≤80°, unwrapped spans ≤2°) and explicit backend.

**Event filling.** Choose none, forward, backward, next-then-previous or linear explicitly. For linear queries the existing default fallback is none. Validate availability at the decision time even when a retrospective event date lies in the eligible window. A scenario built using future events must identify them as assumptions.
