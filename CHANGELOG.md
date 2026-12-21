# Changelog

## Unreleased

- Add experimental Arps profiles with fractional-day diagnostics and rate inversion, explicit decline transitions and bounded hyperbolic growth.
- Add signed nominal, secant and tangent conversions across fixed periods with explicit units.

- Add experimental staged Arps production curves with an explicit ramp, plateau and nominal terminal switch, direct fractional-day integration and calendar forecasts.
- Add experimental cumulative-time Arps fitting and inverse rate-limited volume targets with explicit historical volume.
- Add experimental windowed Arps rate-time fits with ordinary least squares, soft-L1 and seeded RANSAC, plus EUR sensitivity across explicit b scenarios and a common historical cutoff.
- Add experimental fractional-age rate, cumulative and direct interval calculations for PLE, SEPD and Duong, with explicit constructors for loss-ratio, power-coefficient and day-one parameters.
- Add the experimental smooth THM curve with nominal decline diagnostics and direct interval integration, plus a log-time grid and Bourdet derivative for irregular samples.
- Add experimental segmented THM on fractional days and a modular calendar-month forecast with exponential and THM fitting, explicit objectives and windows, and opt-in persistence.
- Add NumPy and SciPy as runtime dependencies for bounded cumulative-time and modular fitting. Wellkit loads them on demand.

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
