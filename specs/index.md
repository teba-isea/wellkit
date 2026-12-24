# Scientific contracts by task

The [working catalog](catalog.toml) links each question to an example, public routes and active specs. Shared helpers are listed under `series`. The `superseded` section identifies historical specs excluded from evaluation. Git revision fixes the version of the set. Synthetic results verify calculations within their scope. Field validation requires additional evidence.

- [Associated-phase forecast and water cut](multiphase-monthly.md) and [example](../examples/multiphase_monthly.py).
- [Instantaneous surface-ratio forecast](multiphase-continuous.md) and [example](../examples/multiphase_continuous.py).
- [Production clocks and availability](production-clock.md) and [example](../examples/production_clock.py).
- [Monthly history preparation](monthly-history-preparation.md) (stable history, experimental interpolation) and [example](../examples/monthly_history.py).
- [Declared interval history](interval-history.md) and [interval Arps fitting](interval-rate-fit.md) (stable). See the [example](../examples/interval_rate.py).
- [Historical monthly rate fitting](historical-rate-window.md) (stable) and [example](../examples/historical_rate_window.py).
- [Transformed monthly Arps fitting](transformed-monthly-rate.md) (stable with a declared b) and [example](../examples/compare_rate_curves.py).
- [Anchored Duong rate fitting](duong-rate-fit.md) (experimental) and [example](../examples/compare_rate_curves.py).
- [Decline curve comparison](rate-curve-comparison.md) and [example](../examples/compare_rate_curves.py).
- [Statistical decline](statistical-decline.md) (stable objective), [fit example](../examples/statistical_decline.py) and [objective example](../examples/curve_objective.py).
- [Single-well statistical production paths](statistical-paths.md).
- [Statistical decline batches and group forecasts](statistical-batch.md).
- [Monthly effective ratio fits and windows](monthly-ratio-fit.md) and [example](../examples/monthly_ratio_fit.py).
- [Monthly ratio fit comparison on reserved months](monthly-ratio-comparison.md) and [example](../examples/monthly_ratio_comparison.py).
- [Oil forecast](../examples/production_forecast.py) and [cohort comparison](../examples/typewell_calendar.py).
- [Closed-tank depletion](../examples/closed_tank.py) and [gas properties](../examples/gas_state.py), and [gas volume factor from Z](../examples/gas_volume_factor.py), and [brine and gas correlations](../examples/water_and_gas.py).
- [Volume with partial coverage](../examples/mapped_volume.py), [pattern allocation](../examples/pattern_balance.py) and [transit time](../examples/radial_transit.py) and [sweep from trace to allocation](../examples/pattern_sweep.py).

## Evidence and method limits

| Capability | Status | Spec | Cases |
| --- | --- | --- | --- |
| Monthly oil comparison | Arps fit, rescaling and persistence. Optional reference to review rejected fits | [monthly-comparison](monthly-comparison.md) | [Analytic controls](cases/monthly-comparison.json) |
| Segmented THM and modular monthly fitting | Stable segmented curve and terminals; experimental fit with explicit objective, calendar window and fallback | [monthly-segmented-thm](monthly-segmented-thm.md) | [Published cases](cases/decline-promotion.json), [installed-API checks](../evaluation/evaluate_segmented_thm.py) |
| Smooth THM and log-time diagnostics | Stable log-time grid and Bourdet derivative, deprecated Gompertz decline | [smooth-thm-log-time](smooth-thm-log-time.md) | [Installed-API checks](../evaluation/evaluate_smooth_thm_log_time.py) |
| Fractional PLE, SEPD and Duong ages | Stable Python rate, cumulative, direct interval volume and parameter constructors | [decline-fractional-ages](decline-fractional-ages.md) | [Published cases](cases/decline-promotion.json), [installed-API checks](../evaluation/evaluate_fractional_decline.py) |
| Windowed Arps rate-time fits and EUR sensitivity | Stable rate fits with ordinary least squares and soft-L1, weights and windows, deprecated seeded RANSAC; stable EUR sensitivity with both losses and a common historical cutoff | [decline-rate-time-robust](decline-rate-time-robust.md) | [Installed-API checks](../evaluation/evaluate_robust_rate_time.py), [independent optima and NIST](../evaluation/evaluate_decline_fits.py) |
| Assumed decline after a recent jump | Experimental, deprecated Python fallback without a fit, with a flat base and an assumed first-year loss | [monthly-assumed-decline](monthly-assumed-decline.md) | [Synthetic cases](cases/monthly-assumed-decline.json) |
| Monthly forecast with fallback | Stable policy selecting a THM fit, assumed decline or last rate | [monthly-fallback-forecast](monthly-assumed-decline.md#monthly-forecast-with-fallback) | [Fallback](cases/monthly-fallback-forecast.json), [diagnostics](cases/monthly-fallback-diagnostics.json), [starting-rate range](cases/monthly-fallback-starting-rate.json), [acceptance](cases/monthly-fallback-promotion.json) |
| Explicit monthly production methods | Persistence, weighted Arps, availability scenarios and recent rates and interval by ranges | [monthly-forecast-methods](monthly-forecast-methods.md) | [Synthetic cases](cases/monthly-forecast-methods.json) |
| Monthly exponential Arps for oil | Implemented; initial port preserved | [arps-monthly](arps-monthly.md) | [Constant](cases/arps-monthly-constant.json), [fit](cases/arps-monthly-fit.json), [forecast](cases/arps-monthly-forecast.json), [measured zero](cases/arps-monthly-measured-zero.json), [rejections](cases/arps-monthly-rejections.json) |
| Cell-by-cell subtraction of aligned grids | Implemented; 1 item, PR #5 | [grid-subtract-aligned](grid-subtract-aligned.md) | [Synthetic JSON](cases/grid-subtract-aligned.json), [published and hand cases](../tests/test_spatial_published.py) |
| Monthly alignment by first valid observation, peak or event and fixed-factor normalization | Implemented; 4 items, PR #6 | [typewell-alignment](typewell-alignment.md) | [Synthetic JSON](cases/typewell-alignment.json) |
| Monthly assignment by validity and allocation of production and injection | Stable; 2 items, PR #7 | [pattern-allocation](pattern-allocation.md) | [Synthetic JSON](cases/pattern-allocation.json) |
| Grouping by periods, date shift and difference, elapsed time and volume-to-rate by calendar days | Implemented; 4 items, PR #8 | [series-calendar](series-calendar.md) | [Synthetic JSON](cases/series-calendar.json) |
| Conversion between nominal and effective decline with explicit interval | Implemented; 1 item, PR #9 | [decline-conventions](decline-conventions.md) | [Synthetic JSON](cases/decline-conventions.json) |
| Monthly exceedance percentiles P10/P50/P90, ECDF and normal fit | Implemented; 3 items, PR #10; explicit minimum coverage and MLE dispersion | [typewell-statistics](typewell-statistics.md) | [Synthetic JSON](cases/typewell-statistics.json) |
| Bilinear resampling to destination grid centers | Implemented; 1 item, PR #11; no extrapolation or reprojection | [grid-bilinear-resample](grid-bilinear-resample.md) | [Synthetic JSON](cases/grid-bilinear-resample.json), [published and hand cases](../tests/test_spatial_published.py) |
| Set combination and filtering, monthly sum and mean by pattern | Stable; 3 items, PR #13; explicit selection and mandatory zero policy for mean | [pattern-aggregation](pattern-aggregation.md) | [Synthetic JSON](cases/pattern-aggregation.json) |
| Inverse-distance interpolation (IDW) | Implemented; 1 item, PR #16; explicit neighborhood and radius in Cartesian coordinates | [grid-idw](grid-idw.md) | [Synthetic JSON](cases/grid-idw.json), [published and hand cases](../tests/test_spatial_published.py) |
| Moving windows, period reductions, cumulative with reset and dispersion | Implemented; 4 items, PR #19; explicit missing-value policies, minimum points and population/sample | [series-reductions](series-reductions.md) | [Synthetic JSON](cases/series-reductions.json) |
| Harmonic Arps | Complete in the integrated monthly scope; 1 item, PR #20 with projection from #14; b=1, q0/D fit | [arps-general-fit](arps-general-fit.md), [projection](arps-general.md) | [Fit](cases/arps-general-fit.json), [projection](cases/arps-general.json) |
| P50 series forecast | Implemented; 1 item, PR #17; complete monthly volumes in bbl and exponential Arps engine | [typewell-forecast](typewell-forecast.md) | [Synthetic JSON](cases/typewell-forecast.json) |
| Numeric event filling | Complete in the documented monthly scope; 1 item, PR #30 over #17; point queries and explicit linear fallback inside observed interval | [typewell-events](typewell-events.md) | [Synthetic JSON](cases/typewell-events.json) |
| Hyperbolic Arps | Complete in integrated monthly scope; 1 item, PR #27 over #14/#20; stable bounded q0/D/b fit with the 95 % profile interval of b and rejection of unidentified cases | [arps-free-b](arps-free-b.md), [projection](arps-general.md), [fixed b](arps-general-fit.md) | [free b](cases/arps-free-b.json), [projection](cases/arps-general.json), [fixed b](cases/arps-general-fit.json) |
| Thin-plate spline interpolation | Implemented; 1 item, PR #22; local exact Cartesian interpolation, neighbor selection and explicit numeric controls | [grid-thin-plate](grid-thin-plate.md) | [Synthetic JSON](cases/grid-thin-plate.json), [published and hand cases](../tests/test_spatial_published.py) |
| Correlation, sum/mean across series, selection and absolute/percentage change | Implemented; 4 items, PR #24; explicit pairs, columns, positions/dates and missing-value policies | [series-comparison](series-comparison.md) | [Synthetic JSON](cases/series-comparison.json) |
| Linear interpolation, step evaluation and area integration | Implemented; 3 items, PR #29; explicit XY pairs and missing support, no extrapolation | [series-interpolation](series-interpolation.md) | [Synthetic JSON](cases/series-interpolation.json) |
| Ordinary linear and spherical kriging, with its variance | Implemented; 2 items, PR #31; local Cartesian core with explicit model, neighborhood and numeric controls | [grid-ordinary-kriging](grid-ordinary-kriging.md) | [Synthetic JSON](cases/grid-ordinary-kriging.json), [variance JSON](cases/grid-kriging-variance.json), [published and hand cases](../tests/test_spatial_published.py) |
| Root search and R² calculation | Implemented; 2 items, PR #33; bisection with explicit function and interval and R² on pairs without session state | [series-numerics](series-numerics.md) | [Synthetic JSON](cases/series-numerics.json) |
| Scaling and unit conversion with explicit factors | Implemented; 1 item, PR #35; dimensionless scale or labeled multiplicative conversion, without affine conversions or dimensional inference | [series-scaling](series-scaling.md) | [Synthetic JSON](cases/series-scaling.json) |
| Flow discounting with explicit period and rate | Implemented; 1 item, PR #35; constant effective rate and supplied times, without implicit calendar | [series-discount](series-discount.md) | [Synthetic JSON](cases/series-discount.json) |
| Convex hull of sample locations | Implemented; exact predicates, within the vertex limit of a polygon ring; marks where a map extrapolates, not where it is good | [grid-convex-hull](grid-convex-hull.md) | [Hand-worked JSON](cases/grid-convex-hull.json), [published and hand cases](../tests/test_grid_convex_hull.py) |
| Polygon mask with holes and geometric area | Implemented; 2 items, PR #36; valid Cartesian polygons, center classification and exterior area minus holes; no fractional coverage or overlay | [grid-polygon-mask-area](grid-polygon-mask-area.md) | [Synthetic JSON](cases/grid-polygon-mask-area.json), [published and hand cases](../tests/test_spatial_published.py) |
| Duong forecast | Complete in declared domain; 1 item, PR #38; explicit parameters, q∞=0 and integrated monthly volumes; no fit | [duong](duong.md) | [Synthetic JSON](cases/duong.json) |
| SEPD forecast | Complete in declared domain; 1 item, PR #38; explicit parameters, monthly integral with numeric limits and rejection of non-convergence; no fit | [sepd](sepd.md) | [Synthetic JSON](cases/sepd.json) |
| Curve fitting on explicit data in compared families | Complete only for linear and quadratic families; 1 item, PR #40; least squares with explicit boolean selection; other degrees/families not certified | [series-polynomial-fit](series-polynomial-fit.md) | [Synthetic JSON](cases/series-polynomial-fit.json) |
| Contours with closure and no-data gaps | Implemented; 1 item, PR #42; Cartesian Marching Squares with explicit saddle policy, topological closure and absence without bridges | [grid-contours](grid-contours.md) | [Synthetic JSON](cases/grid-contours.json), [published and hand cases](../tests/test_spatial_published.py) |
| PLE forecast | Complete in declared domain; 1 item, PR #43; explicit parameters and monthly integral, coefficient C in day^(-n); no fit | [ple](ple.md) | [Synthetic JSON](cases/ple.json) |
| Valid coverage and integral with partial cells and gaps | Implemented; 2 items, PR #44; constant Cartesian surface per cell, explicit edges, zero with coverage and null without coverage | [grid-coverage-integral](grid-coverage-integral.md) | [Synthetic JSON](cases/grid-coverage-integral.json), [published and hand cases](../tests/test_spatial_published.py) |
| Polygon intersection, union, difference and symmetric difference | Implemented; 4 items, PR #49; parts and holes in tested planar domain, 36 combinations and public composition with #44; no repair or arbitrary topology | [grid-overlay](grid-overlay.md), [coverage](grid-coverage-integral.md) | [Overlay](cases/grid-overlay.json), [coverage](cases/grid-coverage-integral.json), [published and hand cases](../tests/test_spatial_published.py) |
| Anchoring and re-anchoring of a curve to history | Accepted in explicit Arps contract of #50; 1 item; forward translation and rescaling to declared instantaneous rate or positive monthly volume, without implicit selection or UI parity | [anchoring](anchoring.md) | [Synthetic JSON](cases/anchoring.json) |
| Arps profiles with segments | Stable period conversion and segmented profile with elapsed-day diagnostics, inversion, shut-ins, bounded growth and terminal decline | [Spec](arps-profiles.md) | [Installed evaluator](../evaluation/arps_profiles.py) |
| Classic single-stream production | Stable startup, terminal decline and inverse rate-limited target; stable bounded cumulative fit | [Spec](classic-production.md) | [Installed evaluator](../evaluation/classic_production.py) |
| Arps forecast by calendar segments | Implemented; 1 item, PR #53; contiguous finite segments with rate continuity or explicit reset, monthly integrals and cumulative; no automatic cuts | [arps-schedule](arps-schedule.md) | [Synthetic JSON](cases/arps-schedule.json) |
| Classic rate–time fit | Complete in explicit regions of #58 over #46/#52; Arps with q0/D/b bounds, common rate objective and local refinement with convergence status; no global certificate or statistical confidence | [refinement](decline-rate-time-refinement.md), [grid](decline-rate-time-free-b.md), [fixed b](decline-classic-rate-time.md) | [Refinement](cases/decline-rate-time-refinement.json), [grid](cases/decline-rate-time-free-b.json), [fixed b](cases/decline-classic-rate-time.json) |
| Classic rate–cumulative fit | Accepted in convex domain of #62, fixed b in [0,1], positive floor and declared active constraints; excludes non-convex joint q0/D box for b>0, free b and selector | [active constraints](decline-rate-cum-active.md), [fixed b](decline-rate-cum-bounds.md), [initial cases](decline-classic-rate-cumulative.md) | [Active](cases/decline-rate-cum-active.json), [fixed b](cases/decline-rate-cum-bounds.json), [initial](cases/decline-classic-rate-cumulative.json) |
| Producer–injector allocation factors from the sweep | Stable for explicit weights or seeds, #60 over #34/#48; rational fractions and balances, without physical weight inference under interference or renormalization of outcomes | [weighted](pattern-weighted-allocation.md), [equal-weight](pattern-sweep-allocation.md), [composition](pattern-multiwell-time.md) | [Weighted](cases/pattern-weighted-allocation.json), [equal-weight](cases/pattern-sweep-allocation.json), [composition](cases/pattern-multiwell-time.json) |
| Forecast cutoff by rate, date or cumulative | Implemented; 1 item, PR #64; definitive first continuous crossing in Arps Model and Schedule, with boundary sides and no reactivation by later reset | [forecast-limits](forecast-limits.md) | [Synthetic JSON](cases/forecast-limits.json) |
| Flowing-pressure schedules by steps and linear segments | Implemented; 2 items, PR #65; single-phase closed PSS tank with constant S/J, analytic propagation, absolute pressure and explicit sides; without generalization to variable PVT. Public through `reservoir.forecast` | [pvt-pressure-schedules](pvt-pressure-schedules.md) | [Synthetic JSON](cases/pvt-pressure-schedules.json) |
| Fetkovich in late regime | Accepted in declared BDF of #75/#85; evaluation, integration, comparison and fixed or bounded free-b fit with diagnostic; free b only in empirical_arps_bdf, without regime, transition or physical-property inference | [fixed b](fetkovich-late.md), [free b](fetkovich-late-free-b.md) | [fixed b](cases/fetkovich-late.json), [free b](cases/fetkovich-late-free-b.json) |
| Physical typecurve fitting with explicit parameters and geometry | Accepted on the closed tank of #76/#81/#87, explicit geometry and window, one objective per call: rate, mean pressure or cumulative from t=0; S with fixed J or J and S per signal identifiability, without inferred geometry/PVT. The public `reservoir.fit` is stable and takes every well model | [rate S](pvt-physical-typecurve-fit.md), [rate J/S](pvt-physical-typecurve-joint-fit.md), [pressure/cumulative](pvt-physical-typecurve-observables.md) | [Rate S](cases/pvt-physical-typecurve-fit.json), [rate J/S](cases/pvt-physical-typecurve-joint-fit.json), [pressure/cumulative](cases/pvt-physical-typecurve-observables.json) |
| Gas by composition and impurities | `fluids.gas_from_composition` is stable as the Peng–Robinson equation with a gas-root rule, measured density error −6.3 to +4.3 % on 8 methane binaries ([comparisons](pvt-gas-composition-evidence.md)). `fluids.binary_gas_viscosity` is stable for supplied transport data of any pair, checked only for CO2/N2 up to 670 mol/m3 ([measurements](pvt-first-density-gas-viscosity.md)). The narrower accuracy acceptance holds only in CO2/N2 CN10 profile at finite pressure of #113, with external transport and 10 point cases; limits and metrics in the spec. No continuous interval or validation of hydrocarbons, CH4/H2S or other mixtures; methane gap remains future extension | [first density: API, limits and metrics](pvt-first-density-gas-viscosity.md), [PR state](pvt-gas-composition-state.md), [previous profile](pvt-gas-composition-bounded-profile.md), [zero density](pvt-dilute-gas-mixture-viscosity.md) | [First density: synthetic](cases/pvt-first-density-gas-viscosity.json), [PR state](cases/pvt-gas-composition-state.json), [zero density](cases/pvt-dilute-gas-mixture-viscosity.json) |
| Vertical physical forecast | Accepted in centered PSS contracts of #63/#82/#93: circular annulus of finite radius and small linear-source rectangle, side ratio 1–4; full penetration, homogeneous/isotropic single-phase medium, constant properties; no displacement or transient diffusion. The disk and the rectangle are stable through `reservoir` | [coverage](pvt-vertical-coverage.md), [circular](pvt-vertical-pss.md), [rectangular](pvt-vertical-rectangle.md) | [Cross-coverage](cases/pvt-vertical-coverage.json), [circular](cases/pvt-vertical-pss.json), [rectangular](cases/pvt-vertical-rectangle.json) |
| Fractured physical forecast | Accepted in symmetric full-penetration PSS of #71/#86/#92: two slabs with ideal fracture and closed rectangle with finite conductivity, two faces/two wings and central well; without partial penetration, displacement, transient diffusion or other geometries. The two-slab fracture is stable through `reservoir`; the finite-conductivity rectangle is experimental | [contract](pvt-fracture-coverage-contract.md), [ideal](pvt-fractured-linear-pss.md), [finite](pvt-fractured-rectangle-pss.md) | [Ideal](cases/pvt-fractured-linear-pss.json), [finite](cases/pvt-fractured-rectangle-pss.json) |
| Horizontal physical forecast | Accepted in union of three centered PSS contracts of #69/#89/#95/#104: full isotropic, full transverse anisotropy and partial longitudinal isotropic Case 1; anisotropy and partial penetration are not combined | [coverage](pvt-horizontal-coverage-contract.md), [full](pvt-horizontal-pss.md), [anisotropic](pvt-horizontal-anisotropic-pss.md), [partial](pvt-horizontal-partial-pss.md) | [Cross-coverage](cases/pvt-horizontal-coverage.json), [full](cases/pvt-horizontal-pss.json), [anisotropic](cases/pvt-horizontal-anisotropic-pss.json), [partial](cases/pvt-horizontal-partial-pss.json) |
| Fetkovich in transient regime | Stable: instantaneous, surface and mean rate of a finite-radius well, infinite exterior and constant bottomhole pressure; t_D=0.01..1e6, method selection at 1; mean only with 1<=start<stop<=1e6 | [unified contract](fetkovich-radial.md), [early](fetkovich-early-radial.md), [from 1](fetkovich-transient.md) | [Early](cases/fetkovich-early-radial.json), [from 1](cases/fetkovich-transient.json) |
| Dimensionless aquifer response (Wd) | Stable `aquifer_response`: cumulative under fixed pressure, infinite exterior or sealed annulus 1.5<=R<=3; pD at fixed rate is separate pressure; printed rows of VEH Tables I-III are compared, some are not used; no expansion to R=5 | [coverage](pvt-aquifer-coverage-contract.md), [Wd infinite](wd-infinite-pressure.md), [pD infinite](pvt-aquifer-rate-pressure.md), [cross-check](pvt-aquifer-infinite-crosscheck.md), [sealed annulus](pvt-aquifer-finite-sealed.md) | [Wd infinite](cases/wd-infinite-pressure.json), [pD infinite](cases/pvt-aquifer-rate-pressure.json), [sealed annulus](cases/pvt-aquifer-finite-sealed.json) |
| Water influx from an infinite aquifer | Stable `reservoir.aquifer_influx`: superposition of the infinite Wd over boundary pressures held at interval means, SI, open fraction of a circle; one published solved case; finite aquifers go to `reservoir.forecast` | [aquifer influx](pvt-aquifer-influx.md) | [Published case and inversions](cases/pvt-aquifer-influx.json) |
| Oil material balance | Stable `reservoir.oil_material_balance`: straight line of Havlena and Odeh, SI, gas cap and influx given or fitted; limits from declared errors and fit statistics; a missing drive is not detected; three published cases | [oil material balance](oil-material-balance.md) | [Published cases](cases/oil-material-balance.json) |
| Crude with diluent | `wellkit.diluent`, stable: gravity with ideal volumes or the API shrinkage equation, dead viscosity by two named rules, diluent for a target, net crude with declared errors; published cases and measured blends | [diluent](diluent.md) | [Cases and measurements](cases/diluent.json) |
| Pumping well pressure and inflow | `wellkit.well`, stable: pressure from fluid levels with an integrated gas column and a declared gas fraction or two levels, Vogel and straight-line inflow from tests, field units; published cases, none of heavy oil | [well inflow](well-inflow.md) | [Published cases](cases/well-inflow.json), [gas column](cases/annulus-gas-column.json) |
| Progressing cavity pump performance | `wellkit.pcp`, stable except `operating_check`: single lobe displacement, surface and intake efficiency, rate and slip inside the caller's bench curve, hydraulic torque only, reading errors; field units; no field well | [pcp performance](pcp-performance.md) | [Published cases](cases/pcp-performance.json) |
| Tubing pressure and operating points | `wellkit.tubing`, `inflow_corners` stable, the rest experimental: liquid friction with a laminar rod annulus, Beggs and Brill with gas inside stated evidence, every crossing with inflow and pump, field units; no measured case of heavy oil with gas | [tubing flow](tubing-flow.md) | [Published cases](cases/tubing-flow.json) |
| Water-oil ratio diagnostic | Stable `diagnostics.chan_diagnostic`: WOR and dWOR/dt against calendar or producing time, declared gap rule and smoothing; no mechanism named | [Chan series](chan-water-oil-ratio.md) | [Cases](cases/chan-water-oil-ratio.json) |
| Hall plot | Stable `diagnostics.hall_plot` and `hall_slope`: cumulative pressure-time against cumulative injection, derivative in ln of volume, slope over a chosen window; no cause named | [Hall plot](hall-plot.md) | [Cases](cases/hall-plot.json) |
| Injector–producer connectivity | Experimental `connectivity.fit_connectivity`: producer-based capacitance-resistance model at constant bottomhole pressure; profile-likelihood limits; no value when the data do not support one, marked estimates without limits for slow responses; with an own simulator, a published homogeneous case reproduced and a streak case matched only approximately | [connectivity](connectivity-crm.md) | [Exact and published cases](cases/connectivity-crm.json) |
| Gas material balance | Stable `reservoir.gas_material_balance`: pressure over Z against cumulative gas for a volumetric reservoir, SI; limits from declared errors and fit statistics; neither influx nor abnormal pressure is detected or estimated | [gas-material-balance](gas-material-balance.md) | [Published cases](cases/gas-material-balance.json) |
| Linear waterflood | Stable `waterflood.linear_waterflood`: Buckley-Leverett front and Welge recovery from relative permeability rows, range over declared errors; an estimate only for a front stable by Hagoort's and the end-point ratio, otherwise an upper bound; no layers, gravity or fingering correction | [linear waterflood](linear-waterflood.md) | [Published cases](cases/linear-waterflood.json) |
| PSS_MB material balance | Complete in bounded contract of #77 together with #59/#65; closed single-phase tank, supplied positive S(p)/J(p), integral inventory and constant pwf, without table extension; #65 schedules still require constant S/J and are not automatically combined with #77 | [variable](pvt-pss-variable.md), [constant](pvt-pss-material-balance.md), [constant schedules](pvt-pressure-schedules.md) | [Variable](cases/pvt-pss-variable.json), [constant](cases/pvt-pss-material-balance.json), [schedules](cases/pvt-pressure-schedules.json) |
| Radial transit of an isolated injector | Stable, PR #41; mean pore velocity and analytic radial time with reservoir rate, thickness and porosity explicit | [pattern-travel-time](pattern-travel-time.md) | [Synthetic JSON](cases/pattern-travel-time.json) |
| Streamlines of a producer–injector sweep | Stable for the isotropic model, experimental for SPD anisotropy, #55 over #23; relative tensor and explicit metric step/capture controls, without physical circular capture or field validation | [SPD](pattern-anisotropy.md), [isotropic](pattern-streamlines.md) | [SPD](cases/pattern-anisotropy.json), [isotropic](cases/pattern-streamlines.json) |
| Advancing fronts at requested times | Stable for the isotropic model, experimental for SPD anisotropy; #66 over #28/#41/#48/#55; constant reservoir rates and h/phi, metric capture and positions interpolated in m/day/m3/day, without extrapolation or saturation front | [SPD](pattern-anisotropic-fronts.md), [interpolation](pattern-fronts.md), [times](pattern-multiwell-time.md) | [SPD](cases/pattern-anisotropic-fronts.json), [interpolation](cases/pattern-fronts.json), [times](cases/pattern-multiwell-time.json) |
| Gas properties from specific gravity | Complete in dry/sweet contract of #54; atomic state with pseudocriticals, Z/Bg, density, Lee viscosity and Cg derived from the same Kareem, inside the domain intersection (viscosity is omitted outside its own data); `fluids.gas_from_gravity`, `gas_pseudocritical_mccain` and `gas_z_kareem` are stable | [state](pvt-gas-state.md), [gravity/Bg](pvt-gas-gravity.md) (`fluids.gas_volume_factor_from_z` is stable), [Z](pvt-gas-explicit-z.md), [transport](pvt-gas-transport.md) | [State](cases/pvt-gas-state.json), [gravity/Bg](cases/pvt-gas-gravity.json), [Z](cases/pvt-gas-explicit-z.json), [transport](cases/pvt-gas-transport.json) |
| Pattern geometry: contours, areas and distances | Stable: projected planar core #18 and local WGS84 variant #72; latitudes between −80 and 80 degrees and local spans up to 2 degrees, injectable backend with optional lazy GeographicLib by default; without global geometry or SQL parity | [WGS84](pattern-geodesic.md), [planar](pattern-geometry.md) | [WGS84](cases/pattern-geodesic.json), [planar](cases/pattern-geometry.json) |
| Oil PVT | Stable, over #68/#73/#91/#96: Pb, Rs, Bo, density, co and dead, bubblepoint and live viscosity through `fluids.oil` and `oil_bubblepoint`; each correlation's data named in the result, `None` with a reason outside viscosity data; published example per correlation, no field calibration | [black-oil state](pvt-oil-checked-state.md), [equilibrium](pvt-oil-equilibrium.md), [transport](pvt-oil-transport.md), [comparison and limits](pvt-oil-reference-checks.md) | [State](cases/pvt-oil-checked-state.json), [equilibrium](cases/pvt-oil-equilibrium.json), [transport](cases/pvt-oil-transport.json), [synthetic references](cases/pvt-oil-reference-checks.json) |
| Heavy and extra-heavy oil | Experimental `fluids.heavy_oil`: De Ghetto sets chosen by name, 6–10 and above 10–22.3 °API, with Al-Shammasi Bo and Bergman–Sutton live viscosity; refusal or None outside the data; errors measured on independent oils | [heavy oil](pvt-heavy-oil.md) | [Published measurements](cases/pvt-heavy-oil.json) |
| Dead-oil viscosity | Stable `fluids.oil_dead_viscosity`: Beggs–Robinson, 70–295 °F and 16–58 °API, with a printed case and errors on 138 samples; evidence for the viscous-oil code of `fluids.oil` | [dead-oil viscosity](pvt-dead-oil-viscosity.md) | [Published case and measurements](cases/pvt-dead-oil-viscosity.json) |
| Gas with CO₂, H₂S or N₂ | Stable `fluids.sour_gas`: Wichert and Aziz on the hydrocarbon part, Kareem Z, density and compressibility; no viscosity; refusal outside the measurements, errors by range | [sour gas](pvt-sour-gas.md) | [Published measurements](cases/pvt-sour-gas.json) |
| Water PVT | Accepted in shared domain of #4/#15/#21/#79/#84/#88: Bw/rho/Rsw/Cw/mu in both branches, explicit Pb and external Bg compatible below Pb; NaCl viscosity without methane as declared approximation, without joint EOS/flash or other salts; `fluids.water` and the McCain Bw and Rsw functions are stable | [water](pvt-water.md), [equilibrium](pvt-water-equilibrium.md), [liquid component](pvt-water-state.md), [five properties](pvt-water-effective-state.md) | [Water](cases/pvt-water.json), [equilibrium](cases/pvt-water-equilibrium.json), [liquid](cases/pvt-water-state.json), [effective](cases/pvt-water-effective-state.json) |

Nominal/effective conversion does not by itself certify forecast families.
Hyperbolic Arps is accepted in the monthly projection scope and bounded q0/D/b fit;
its diagnostic is heuristic and does not certify a global minimum or statistical
identification. Event filling is accepted within documented queries and fallbacks:
it is not automatically connected to P50 nor does it convert point values into
monthly volumes.

The anchoring closure adopts the explicit Arps rate/volume contract accredited for
this catalog; the previous documentary reservation of its spec is not interpreted
as additional requirements or UI parity. It does not extend to other models or to
re-anchoring outside the domain. The four overlays are accepted for their 36 tested
part/hole combinations, with composition with coverage; topological and rounding
limits of the spec remain in force.

Coordinated acceptance of #55, #60 and #62 is limited to the contracts declared
here: isotropic/SPD lines with metric controls, allocation with explicit weights or
seeds and rate–cumulative with fixed b in a convex region. Broad reservations in
the specs do not add scope to those marks. Field, inferred weights, external parity,
non-convex box and selector are not certified. Rate–time refinement is local, with
diagnostic, without global-minimum certificate.

The closure of #66 and #72 is limited to the two contracts accepted here: sampled
homogeneous SPD fronts and local WGS84 geometry with explicit backend. GeographicLib
is optional and adds no mandatory dependency to the base package. #66 capture is
metric; its fronts are not continuous saturation surfaces or multiphase. #72
rejects poles and global/ambiguous scopes; it certifies no general reprojection or
SQL.

The PSS_MB closure accepts #77 with supplied positive effective S(p)/J(p) tables,
Pa/m3/s and a common reservoir-volume basis; N(p)=integral of S(p) between current
and initial pressure, with explicit inventory reference. Its domain is constant
flowing pressure, production/equilibrium and tables without extrapolation, with
explicit convergence/budget failures. #59 certifies the constant reduction and #65
keeps stepped/linear schedules **only with constant S/J**, reached through
`reservoir.forecast`, which with `reservoir.forecast_tabulated` and `reservoir.fit`
is stable. The #65 schedule is not
automatically composed with #77 variable coefficients, nor is PVT, stock-tank,
multiphase or general geometry inferred.

The late Fetkovich closure accepts #75/#85 in the BDF window declared by the caller:
evaluation, integral, comparison and bounded fixed or free-b fit. The single-phase
constant-pwf basis keeps b=0; free b uses empirical_arps_bdf with common rate error
and explicit convergence/identification criteria. It does not infer BDF onset,
transition, geometry or PVT. Transient Fetkovich is accepted separately in the
radial domain declared below and is not automatically connected to late.

The physical-fit closure #76/#81/#87 is limited to the linear single-phase tank at
constant pwf and a supplied PSS productivity, in Pa/m3/s. Each call
fits one independent objective: rate (S with fixed J or J and S), absolute mean
pressure (S with external fixed J) or reservoir cumulative from t=0 (S or J and S).
Pressure alone observes J/S and is not presented as identifying both parameters.
Historical selection, bounds, convergence and identification are explicit; signals
are not mixed nor geometry/PVT/origin inferred. Every well model supplies J by its
own contract; see [the public combinations](pvt-physical-typecurve-observables.md#public-contract-reservoirfit).
Variable schedules remain out of scope.

The water closure #4/#15/#21/#79/#84/#88 accepts the five properties Bw/rho/Rsw/Cw/mu
in the tested joint domain: T=200–250 F, p and Pb=1000–4000 psia and NaCl=0–15 wt%,
with documented saline bases. Below Pb the caller supplies Bg of the pertinent gas,
with matching p/T, RB/scf and dry reference 60 F/14.65 psia compatible with
Rsw/Bw; Z, gravity or composition is not inferred. At/above Pb leftover Bg is not
accepted. Viscosity keeps the methane_free_nacl_surrogate acknowledgement, a
declared approximation without dissolved methane effect. Effective Cw below Pb is
not confused with the total derivative of saturated Bw nor is a joint thermodynamic
EOS/flash or field validation claimed.

The vertical closure #63/#82/#93 keeps two independent centered PSS contracts,
homogeneous, isotropic, single-phase and full penetration: circular annulus with
finite cavity and rectangle with small linear source and
1≤long side/short side≤4 and rw/min(X,Y)≤1e−3. Circular average uses annulus rock
area; rectangular uses X·Y and a small-radius logarithmic cut. Equal area does not
make their resistances equivalent nor allow inferring S. Synthetic cross-evidence
compares both entry points with independent references. Well displacement, partial
penetration, anisotropy, other geometries and spatial transient are excluded. Both wells are
stable in the public API.

The fractured closure #71/#86/#92 keeps the symmetric full-penetration subcases:
ideal uniform-pressure fracture between two equal slabs and finite-conductivity
fracture in a closed rectangle, central well, two faces and two wings. For the
finite one, 1/4≤L/H≤4 and .01≤F/(kH)≤1e6 are the verified numerical window, with
explicit F=kf·w. The ideal limit, independent integration and matrix–fracture
discretization compare resistance and conservation. Smaller fracture height or
length, displacement, early bilinear flow, transient diffusion and foreign
geometries are not included. In the public API the two-slab fracture is stable and
the finite-conductivity rectangle is experimental.

Both closures compose public balance #59 with constant productivity derived from
geometry, supplied total storage S and constant pwf; absolute pressures in Pa, time
in s and reservoir rate/cumulative in m3/s and m3. Tank evolution keeps a PSS
spatial shape: it is not an exact transient PDE solution nor does it predict PSS
onset. PVT, surface volume or storage are not inferred from geometry, and typecurve
fitting is not extended to these new branches.

The next paragraph describes the internal contract of those four items only, the
kernels `oil_equilibrium`, `oil_transport` and their checks. The limits of the
public `fluids.oil` and `oil_bubblepoint` are those of the
[checked black-oil state](pvt-oil-checked-state.md).

The oil closure #68/#73/#91/#96 accepts a conditioned black-oil state, with
Pb/Rs/Bo/co and dead/live viscosities in both branches; phase and units explicitly
supplied. The joint window is operating, not a calibration range: T=100–175 F, p
and correlated Pb=130–5000 psia, 16.5≤API<45, gas gravity air=1 from .59 to .95 and
Rsb=20–1425 scf/STB, with positive co and K where applicable. The twelve compared
synthetic states and the Decimal oracle support algebraic consistency and numerical
precision; they do not certify every combination of the window nor accuracy for
real samples. Empirical reservations in the specs are not interpreted as field
calibration nor removed by this bounded mark.

Below Pb, #96 requires external Bg of the gas pertinent at the same p/T,
0<Bg≤1 RB/scf and the same dry reference 14.65 psia/60 F; it checks state metadata,
units and basis, without inferring Z, composition or physical provenance. Martin's
effective compressibility, co=(Bg·dRs/dp−dBo/dp)/Bo, is distinguished from
−dlogBo/dp. At Pb and above Bg is omitted; #73/#96 use co=K/p and integrate
Bo=Bob·(Pb/p)^K, with Rs=Rsb and right derivative at Pb. That branch is not replaced
by the supplied constant co of #68. Rs/Bo/viscosity are continuous at the algebraic
junction; co or derivative continuity is not forced. Volatile oil, extrapolation,
joint flash/EOS and empirical/field guarantee are excluded.

The horizontal closure #69/#89/#95/#104 is the union of three centered PSS contracts
in a sealed box: full isotropic, full diagonal transverse anisotropy and partial
longitudinal isotropic Case 1 with 0.5<=L/b<=1. Each domain keeps its context,
physical radius and representative-pressure convention. It is not the Cartesian
product of those variants: anisotropy is not combined with partial penetration, nor
are partial Case 2, eccentricity, rotated tensor or spatial transient included. The
forecast uses supplied storage S and closed balance in Pa/m3/s, without inferring
PVT or PSS onset.

The transient closure #83/#97/#103 accepts single-phase instantaneous radial rate at
constant bottomhole pressure, finite-radius well and infinite exterior for
0.01<=t_D<=1e6. The evaluator change at t_D=1 is numerical, not a physical regime
selector. `radial_surface_rate`, `radial_rate` and `radial_mean_rate` are stable; the mean is admitted only with
1<=start<stop<=1e6. Conservation test on [1,10] does not enable early means or means
crossing 1 from below. Times below 0.01, singular rate at zero, initial cumulative,
finite outer radius, transition to late and Wd influx are excluded.

The stable Wd closure accepts cumulative under a
fixed-inner-pressure step in infinite exterior (t_D=0 or [1e-8,1e6]) and sealed
annulus (1.5<=R<=3; t_D=0 or [.001,100]), with explicit controls and numeric
failures. Wd is dimensionless cumulative volume; pD is inner pressure under fixed
rate, in separate contracts, not a rate nor Wd. Convolution of infinite responses
does not make them pointwise equal. Tabular parity is not claimed; R=5 or t_D=300
are not added to the annulus, nor variable histories or other boundaries.

The approved gas-by-composition closure is limited to the CO2/N2 CN10 profile of
#113 and its ten point cases. The conditioned finite evaluation uses
`binary_first_density_viscosity`, with μ=μ0+μ1·ρm, two components and explicit
external transport (pure/pair viscosities, A*12, contact diameters and thermal
co-volumes). Molar density may come from PR state at the same composition/T, with
its assumptions and rejections; transport parameters are not inferred from Z, k_ij
or PR co-volume. The API requires 0<=ρm<=300 mol/m³ and declared units; that limit
does not validate every mixture satisfying it.

Finite comparison now exists at ten CO2/N2 CN10 points
(xCO2=0.89980, xN2=0.10020) from a later campaign of the same laboratory.
Compared marginal ranges are T=323.14–473.15 K and p=0.100–0.996 MPa; they do not
certify the whole rectangle nor a continuous composition interval. With PR density,
mean absolute deviation is 0.026148 %, extremes −0.021002/+0.052291 % and 10/10
within the 1 % engineering criterion. The [first-density spec](pvt-first-density-gas-viscosity.md)
keeps the protocol, limits, metrics against U(k=2) and comparison with μ0: both
options pass that engineering threshold, so it does not by itself demonstrate that
the correction is necessary. Later measurements did not enter previous fits, but
share laboratory/method/calibration; independence from systematic errors and field
validation are not claimed. The [linked fixture](cases/pvt-first-density-gas-viscosity.json)
is synthetic, without measured rows.

As a future extension outside TODO, viscosity validation at finite pressure for
methane-containing mixtures remains absent: 0/137 points in the density domain
<=300 mol/m³, broken down as 0/18 from Locke 2014 and 0/119 from Locke 2015.
These counts are not failed model trials: they indicate absence of admissible
points from those campaigns for that comparison. CN10 evidence is not presented
as a validated CH4 implementation nor does it close dense acid gas, CH4/H2S or all
mixtures. CN10 profile evidence is limited to the ten published points. Zero-density
transport remains a separate contract and the pending methane extension is not
replaced by an unvalidated fit.

Use the [spec template](template.md) to document scope, inputs, rules, rejections,
outputs and reproducible evidence. All data in this catalog are synthetic, created
from scratch; contracts do not depend on external files.

Opt-in THM extensions are specified in
[General Arps and terminal THM options](petbox-decline-options.md).
