# Changelog

## Unreleased

- Stabilize `decline.ArpsProfile` with `ArpsSegment` and `ArpsDiagnostics`, and `decline.ProductionCurve` with `Ramp` and `Plateau`. `decline.forecast` accepts them without a warning, also through `wellkit.call`, and the records can be stored as JSON.
- `ArpsProfile` now covers `GeneralArpsProfile`, which is removed, as are `ArpsTransition`, `ArpsParameter` and `parameter_descriptors()`. Pass `segments=(ArpsSegment(at_days, b=b),)` where you passed `transitions=(ArpsTransition(at_days, b),)`, and replace `GeneralArpsProfile(` with `ArpsProfile(`. Values are unchanged.
- A segment may now raise `b` or reset the decline, `b=0` allows exponential growth and a positive `b` is accepted on a flat segment. A last segment that grows needs `end_days`. `time_at_rate` answers whenever exactly one day has the rate, so `nonmonotone_rate` is gone; it raises `flat_rate` or `ambiguous_rate` otherwise, and a zero rate is now `unreachable_rate` or `flat_rate` instead of `invalid_rate`.
- `PLE.from_loss_ratio`, `SEPD.from_power_coefficient` and `Duong.from_day_one` are stable. `from_day_one` names `q1_bbl_day` when it rejects the rate. The fractional-age methods stay experimental.
- Rejections of these curves and constructors name the field, the value and the limit.
- Rename the experimental multiphase result records to `PhaseForecast` and `PhaseForecastRow`.
- Stabilize `multiphase.water_cut`, `multiphase.forecast_oil` and `multiphase.forecast_gas` for monthly volumes. They can now be called through `wellkit.call` and their records can be stored as JSON. Use a list or tuple for `MonthlyRatios.values` in the JSON contract.
- Stabilize `ratio_fit.derive_monthly_ratios` and its JSON contract. The resulting `RatioHistory.closing_primary_volume` exposes the exact closing balance as a fraction in STB for oil or scf for gas.
- Stabilize `production_clock.prepare_interval_history` and `series.log_time_grid`, with versioned JSON operations for both.
- Stabilize `reservoir.productivity` and its JSON contract for a centered `VerticalRectangle` with constant properties. Other well models still warn.
- Add offending values and bounds to domain errors on the promoted operations, with lowercase error codes.
- New since 0.6.0 and stable, with `wellkit.call` operations: `decline.convert_decline` (every convention, unit and `b` is a required argument), `decline.solve_target_eur`, `decline.eur_sensitivity` with `method="ordinary"` and `series.bourdet_derivative`.
- Stabilize `production_clock.prepare_monthly_history` with `MonthlyReport` and `MonthlyHistoryRow` (formerly `HistoryRow`), also through `wellkit.call` and as JSON. Rows now carry `restart`, `calendar_age_days`, `productive_age_days` and `exclusion`, and the new `as_of` argument reads later releases. Numbers are unchanged.
- A bad `start` or report month in monthly history now raises `invalid_history` instead of `invalid_month` or a date error, also through the experimental functions that prepare that history (`fit_monthly`, `forecast_batch`, the monthly rate fits and `compare_monthly_ratio_fits`).
- Remove the experimental `production_clock.prepare_monthly_windows`, `PreparedHistory`, `HistoryWindow` and `PreparedHistoryRow`. Call `prepare_monthly_history(reports, start=start, cutoff=cutoff)` for the old `training.rows`, and `prepare_monthly_history(reports, start=cutoff, cutoff=validation_end, as_of=validation_as_of)` for the old `validation.rows`. Read `row.volume` where you read `row.observed.volume`.
- Gap filling is now the experimental `production_clock.interpolate_monthly_history(rows, interpolation=HistoryInterpolation(...))`, which returns `InterpolatedHistoryRow(observed, estimate, interpolation_exclusion)`.
- Stabilize `statistical_decline.objective` with `Observation`, `Noise`, `Weights`, `Loss` and the new `PowerLoss`, also through `wellkit.call` and as JSON. It replaces the experimental `curve_loss`, and its arguments changed: `objective(theta, noise, rows)` is now `objective(theta, rows, loss=noise, weights=weights)`, and `curve_loss(theta, rows, power=2, scale="log")` is now `objective(theta, rows, loss=PowerLoss(2, "log"), weights=weights)`.
- `Weights` no longer has defaults. Pass `Weights(half_life=None, availability_power=2)` for the values used before. `FitOptions` still uses them.
- Standardize rejection codes in `fluids`, `spatial` and `reservoir.aquifer_response`
  on lowercase snake case, and report the rejected field, value, units and applicable
  limits. All of these codes belong to experimental functions or to Kestin. This
  change leaves the codes of already stable functions as they were. Update handlers
  as follows:
  - Uppercase codes are now the same name in lowercase (`CRS_MISMATCH` is now
    `crs_mismatch`), except the ones below.
  - `OUTSIDE_DOMAIN` is now `invalid_domain`.
  - `NON_FINITE_INPUT` is now `invalid_number`.
  - `NON_FINITE_RESULT`, `NONFINITE_RESULT`, `UNREPRESENTABLE_RESULT`,
    `UNREPRESENTABLE_AREA` and `OUTPUT_AREA_RANGE` are now `numeric_range`.
  - `INCOMPATIBLE_STANDARD_BASE` is now `standard_condition_mismatch`, and
    `NON_POSITIVE_COMPRESSIBILITY` is now `nonpositive_compressibility`.
  - `fraction_sum` is now `sum_not_one`, and `viscosity_range` is now `numeric_range`.
  - `density_outside_domain`, `radius_window`, `time_window` and, in
    `aquifer_response`, `outside_time_domain` are now `invalid_domain`.
  - The `binary_gas_viscosity` codes `invalid_temperature`, `invalid_viscosity`,
    `invalid_interaction_viscosity`, `invalid_cross_section_ratio`,
    `invalid_molar_mass`, `invalid_fraction`, `invalid_molar_density`,
    `invalid_co_volumes` and `invalid_contact_diameters` are now `invalid_number`,
    `invalid_domain` or, for a wrong number of values, `invalid_shape`.
  - In `aquifer_response`, `invalid_time`, `invalid_tolerance` and
    `invalid_radius_ratio` for a value that is not a finite number are now
    `invalid_number`.
  - In `spatial`, a coordinate, value, level or numeric parameter that is not a
    finite number, including a boolean, is now `invalid_number`. An object that is
    not a `Grid` is now `invalid_grid` in every operation.
- Library errors can be pickled, so a rejected job in a process pool returns its own
  error instead of breaking the pool.

- `fluids.water_viscosity_kestin` is stable and no longer emits `ExperimentalWarning`.
  Its results match 0.6.0. It is new in `wellkit.call`, which 0.6.0 did not offer
  for this function.

- The experimental `water_viscosity_mccain` was removed. At 10,000 psia its published
  pressure factor (McCain 1991, eq. 65) exceeds the NIST pure-water factor by 63–69%.
  Use `water_viscosity_kestin` with `temperature_c = (temperature_f - 32) * 5 / 9`,
  `pressure_mpa = pressure_psia * 0.006894757293168` and
  `nacl_molality = 1000 * w / (58.44277 * (1 - w))`, where `w` is NaCl weight percent
  divided by 100. Use it for methane-free NaCl solutions. The replacement leaves
  pressures below about 145 psia or above 4351 psia and salinity above about 24 wt% uncovered.

- Move `ExperimentalWarning` from module import to first access to an experimental export in each experimental module. The fractional-age methods and alternate constructors on `PLE`, `SEPD` and `Duong` also warn on first call. The stability policy now qualifies individual functions, methods and options with their public types.
- Add an opt-in lease-scaled starting-rate range to the experimental `production.forecast_monthly_with_fallback`.
- Add experimental `production.forecast_monthly_with_fallback` to try Recipe P and report whether the volumes came from a fit, an assumed decline, or the last rate.
- Add the experimental `production.forecast_monthly_assumed_decline` fallback for a rate that jumped recently and left too few months to fit.
- Add an opt-in monthly decision audit to `wellkit.call("decline.fit_monthly", request)`.

- Add experimental certified transformed monthly Arps fits with declared b-grid selection.
- Add experimental anchored Duong rate fits and comparisons of declared decline curves on reserved months.

- Add experimental history for declared reporting periods and midpoint Arps fitting with uniform or active-day weights.
- Add experimental monthly history windows with separate training and validation releases, measured clock diagnostics, and bounded opt-in interpolation with provenance.
- Add experimental general fractional Arps profiles with rate resets, shut-ins, parameter descriptors and inverse diagnostics for flats and multiple crossings.
- Add optional initial exponents, annual secant constructors and terminal phases for segmented and smooth THM. Allow modular THM fits to skip missing months while retaining calendar midpoint distances.

- Add experimental Arps profiles with fractional-day diagnostics and rate inversion, explicit decline transitions and bounded hyperbolic growth.
- Add signed nominal, secant and tangent conversions across fixed periods with explicit units.

- Add experimental staged Arps production curves with an explicit ramp, plateau and nominal terminal switch, direct fractional-day integration and calendar forecasts.
- Add experimental cumulative-time Arps fitting and inverse rate-limited volume targets with explicit historical volume.
- Add experimental windowed Arps rate-time fits with ordinary least squares, soft-L1 and seeded RANSAC, plus EUR sensitivity across explicit b scenarios and a common historical cutoff.
- Add experimental fractional-age rate, cumulative and direct interval calculations for PLE, SEPD and Duong, with explicit constructors for loss-ratio, power-coefficient and day-one parameters.
- Add the experimental smooth THM curve with nominal decline diagnostics and direct interval integration. Add a log-time grid and Bourdet derivative for irregular samples.
- Add experimental segmented THM on fractional days and a modular calendar-month forecast with exponential and THM fitting, explicit objectives and windows, and opt-in persistence.
- Add NumPy and SciPy as runtime dependencies for numerical fitting. Wellkit loads them on demand.
- Add experimental in-memory statistical decline batches with per-well coverage, optional group median priors, and monthly and cumulative volume distributions from summed paths.

- Add experimental single-well oil production paths from statistical Arps fits. Forecast monthly and cumulative volumes with seeded residuals, scheduled availability, and petroleum P90/P50/P10 summaries.

- Add experimental single-well statistical Arps fits with explicit release cutoffs, production clocks, generalized-normal log-rate noise, configurable priors, and convergence diagnostics.

- Add experimental as-of monthly exposure history and calendar or productive ageing for continuous multiphase forecasts. Supply monthly availability or dated interruptions.

- Add experimental oil- and gas-primary forecasts that integrate instantaneous surface ratios over calendar months, with one availability factor and a continuous capacity cutoff.

- Add experimental `wellkit.multiphase` forecasts for calendar-month associated gas and water from oil, or condensate and water from gas, using explicit surface ratios.
- Add experimental `wellkit.ratio_fit` to derive and fit effective monthly ratios independently and project them for associated-phase forecasts.
- Add experimental monthly ratio fit windows, dated exclusions, and water cut from liquid volumes.
- Add experimental comparisons of declared monthly ratio fits on reserved months, ranked by associated-volume error conditional on actual primary volumes.
- Validate gas reporting conditions and realized primary volumes when delivering fitted ratio schedules. Time-axis schedules remain portable across forecasts for the same months.
- Correct the experimental `fluids.water_viscosity_mccain` to use the published coefficient 0.9994, which raised its results by 0.32% to 0.54%. The function is removed in this same release (see above).

## [0.6.0] - 2026-12-19

- Add `wellkit.call` for the 47 stable operations, with per-operation contract versions and structured responses.
- Add deterministic JSON envelopes for public stable records and structured error serialization.
- Give all stable rejections a lowercase code. The rate-cumulative fit changes these codes:

  - `DEGENERATE_FIT` → `degenerate_fit`
  - `INFEASIBLE_CONSTRAINTS` → `infeasible_constraints`
  - `INVALID_CONSTRAINTS` → `invalid_constraints`
  - `INVALID_CUMULATIVE_ORDER` → `invalid_cumulative_order`
  - `INVALID_DOMAIN` → `invalid_domain`
  - `INVALID_INPUT` → `invalid_input`
  - `INVALID_ORIGIN` → `invalid_origin`
  - `INVALID_PAIRS` → `invalid_pairs`
  - `NON_DECLINING_FIT` → `non_declining_fit`
  - `NON_FINITE_INPUT` → `non_finite_input`
  - `NON_FINITE_RESULT` → `non_finite_result`
  - `NON_POSITIVE_FIT` → `non_positive_fit`
  - `UNIT_MISMATCH` → `unit_mismatch`
  - `UNRELIABLE_CONSTRAINT_SOLUTION` → `unreliable_constraint_solution`
  - `UNREPRESENTABLE_RESULT` → `unrepresentable_result`
  - `UNSUPPORTED_B` → `unsupported_b`
  - `UNSUPPORTED_CONSTRAINTS` → `unsupported_constraints`

## [0.5.0] - 2026-12-19

- Classify `production`, `decline`, `typewell` and `series` as stable and `fluids`, `reservoir`, `spatial`, `sweep` and `patterns` as experimental. Each module declares its tier in `__stability__`.
- Document the experimental free-b API in `decline` and `production`.
- Emit `wellkit.ExperimentalWarning` once per experimental module per process and document the [API stability policy](docs/stability.md).

## [0.4.0] - 2026-12-19

Wellkit covers decline analysis, monthly production forecasts, type wells, fluid properties, reservoir response, spatial calculations, pattern allocation, sweep and time series. The repository includes a workflow catalog, scientific contracts, synthetic cases, nine runnable examples and an installed-package evaluator. The optional `geodesy` extra supports WGS84 geometry.

- Compare fitted and rescaled monthly oil forecasts with calendar-rate persistence. Inspect the last observed total, fitted volume, residual and scale factor. `production.compare_monthly_or_persistence` preserves the persistence reference, observation age and fit error when fitting is rejected.
- Project monthly volumes using explicit cutoffs, recency-weighted exponential fits, operating-hours scenarios or recent rates with supplied coefficients. Build prediction intervals from forecasts with later observations.
- Align cohorts on a common calendar and reconcile gross pattern allocations. The contracts describe the limits of calendar-based P50 comparisons and the surface basis of radial transient rates.
- Preserve structured `WellkitError` rejection codes for invalid monthly volumes, Arps parameters, calendar horizons and nonfinite projections. Preserve representable exponential integrals at long horizons and handle large integer decline rates consistently with floating-point rates.
