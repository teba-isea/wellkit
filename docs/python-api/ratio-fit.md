# Monthly production ratio fits

Use `wellkit.ratio_fit` to fit one effective ratio from paired, full calendar-month realized volumes. Fit GOR and WOR for an oil well or CGR and WGR for a gas well. Gas records carry scf and the shared `GasStandard` specifies the pressure and temperature of those volumes. Supply an opening cumulative balance in STB for oil or scf for gas when the series starts after production began.

1. Call `derive_monthly_ratios(kind, primary, associated, gas_basis=...)`. Inspect the dated observations and the time and cumulative coordinates. Paired zero-primary and zero-associated months have an undefined ratio. Positive associated volume with zero primary produces an error.
2. Call `fit_monthly_ratio(history, domain=..., method=...)`. Select `"time"` or `"cumulative"` and `"power"` or `"linear"` separately for each ratio. Inspect the support, skipped months, residuals, RMSE and conditioning. Use linear when the associated history has valid zero ratios.
3. Call `project_monthly_ratios(fit, primary_forecast, gas_basis=..., extrapolate=True)` to explicitly permit evaluation beyond the fit window. The first forecast month must follow the last historical month. Projection validates the selected method and axis, fit dates, coefficients, reference, coordinate bounds and closing balance.
4. Pass the returned `MonthlyRatios` directly to `multiphase.forecast_oil` or `multiphase.forecast_gas`. The other ratio argument may take an independent fitted schedule or a `ConstantRatio`.

Each coordinate locates an effective interval observation at its calendar or primary-volume midpoint. The fitted ratio applies to the entire month. Linear projections that become negative raise a typed error. Results describe deterministic scenarios conditional on the historical window, selected equations and primary forecast. The API is experimental and the records are outside the stable JSON registry.

## Delivery checks

- Projected GOR, CGR and WGR carry their declared gas pressure and temperature. Projection and delivery require the same numerical basis and raise `gas_basis_mismatch` when it differs. Callers supply gas volumes at the declared conditions. The library performs no conversion. WOR is a liquid-to-liquid ratio and can be projected and delivered under any valid gas basis.
- A cumulative-axis schedule carries the realized primary volume for each month. Delivery accepts an equivalent forecast by value, including a different container or row order, and raises `primary_mismatch` when a monthly volume differs. A time-axis schedule can be reused with different primary volumes for the same calendar months, subject to the gas basis check for gas-related ratios.
- The checks apply when passing the projected schedule to delivery. A manually constructed `MonthlyRatios` or `ConstantRatio` is a caller-supplied assumption under the [delivery contract](multiphase.md). Constructing a manual schedule from projected values supplies those values without their projection metadata.

[Oil and gas examples](../../examples/monthly_ratio_fit.py) · [Equations, units, assumptions and errors](../../specs/monthly-ratio-fit.md) · [Delivery API](multiphase.md)
