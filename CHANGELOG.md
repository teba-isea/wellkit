# Changelog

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
