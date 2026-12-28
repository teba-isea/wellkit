# Monthly production ratio fits

Use `wellkit.ratio_fit` to fit one effective ratio from paired, full calendar-month realized volumes. Fit GOR and WOR for an oil well or CGR and WGR for a gas well. Gas records carry scf and the shared `GasStandard` specifies the pressure and temperature of those volumes. Supply an opening cumulative balance in STB for oil or scf for gas when the series starts after production began.

1. Call `derive_monthly_ratios(kind, primary, associated, gas_basis=...)`. Inspect the dated observations and the time and cumulative coordinates. Paired zero-primary and zero-associated months have an undefined ratio. Set `allow_missing_associated=True` to keep months with missing associated reports, or `allow_zero_primary=True` to keep months with positive associated volume and zero primary volume. Both produce an undefined observation with a dated reason in `history.exclusions`. Supply every primary month.
2. Call `fit_monthly_ratio(history, domain=..., method=...)`. Select `"time"` or `"cumulative"` and `"power"` or `"linear"` separately for each ratio. Set `start` and `stop` to first-of-month dates for an inclusive start and exclusive stop. Inspect `fit.exclusions` for dates and reasons. Power fits require positive ratios. Use `exclude_zero_ratios=True` to omit measured zeros explicitly. Linear fits accept zero inputs and can still fail if the fitted line predicts a negative ratio.
3. Call `project_monthly_ratios(fit, primary_forecast, gas_basis=..., extrapolate=True)` to explicitly permit evaluation beyond the fit window. The first forecast month must follow the last month in the supplied history. Projection uses the calendar origin and cumulative balance of that full history. Projection validates the selected method and axis, fit dates, coefficients, reference, coordinate bounds and closing balance.
4. Pass the returned `MonthlyRatios` directly to `multiphase.forecast_oil` or `multiphase.forecast_gas`. The other ratio argument may take an independent fitted schedule or a `ConstantRatio`.

Each coordinate locates an effective interval observation at its calendar or primary-volume midpoint. The fitted ratio applies to the entire month. Linear projections that become negative raise a typed error. Results describe deterministic scenarios conditional on the historical window, selected equations and primary forecast.

`derive_monthly_ratios` and its history records have a stable [JSON contract](serialization.md#call-with-json-values). `history.closing_primary_volume` is a `Fraction` to preserve the exact balance across JSON round trips. Use `float(history.closing_primary_volume)` to round it to a float in STB for oil or scf for gas.

`fit_monthly_ratio` and `project_monthly_ratios` are stable and available through `wellkit.call`, as is the [comparison on reserved months](#compare-fits-on-reserved-months). `RatioFit` names the units of its coordinates and ratios in `coordinate_unit` and `ratio_unit`. Projection returns `ProjectedMonthlyRatios`, which keeps its delivery checks through JSON. The `outside_window` and `zero_ratio` exclusion reasons belong to the fit.

## Delivery checks

- Projected GOR, CGR and WGR carry their declared gas pressure and temperature. Projection and delivery require the same numerical basis and raise `gas_basis_mismatch` when it differs. Callers supply gas volumes at the declared conditions. The library performs no conversion. WOR is a liquid-to-liquid ratio and can be projected and delivered under any valid gas basis.
- A cumulative-axis schedule carries the realized primary volume for each month. Delivery accepts an equivalent forecast by value, including a different container or row order, and raises `primary_mismatch` when a monthly volume differs. A time-axis schedule can be reused with different primary volumes for the same calendar months, subject to the gas basis check for gas-related ratios.
- The checks apply when passing the projected schedule to delivery. A manually constructed `MonthlyRatios` or `ConstantRatio` is a caller-supplied assumption under the [delivery contract](multiphase.md). Constructing a manual schedule from projected values supplies those values without their projection metadata.

[Oil and gas examples](../../examples/monthly_ratio_fit.py) · [Equations, units, assumptions and errors](../../specs/monthly-ratio-fit.md) · [Delivery API](multiphase.md)

## Compare fits on reserved months

Call `compare_monthly_ratio_fits` with one `production_clock.MonthlyReport` series per phase and labelled `RatioCandidate` records. Set `history_start`, `test_start` and `test_stop` to ordered first-of-month dates. Candidates are fitted on the months before `test_start`, as reported by then. Errors use the months in [`test_start`, `test_stop`), as reported by `test_stop`. `as_of`, on or after `test_stop`, replaces both release dates for [reports loaded in bulk](production-clock.md#reports-loaded-in-bulk). `test_weights` takes one (month, weight) pair per usable test month; `None` weighs every month 1. The function is stable, also through `wellkit.call`.

Each `RatioCurveOutcome` gives `label`, `domain`, `method`, `status`, `fit`, `fit_months`, `test_months`, `predictions` and `errors`. `errors` holds two `decline.ErrorMeasures`, for associated volume and for ratio, with `rmse`, `mae`, `mean_error`, `unit`, `months` and their `definition`. A candidate that fails has a `decline.ComparisonFailure` in `failure` and no errors. Inspect `history_rows` and `test_rows` for release dates and exclusions.

Volume errors are **conditional on primary**, since each test month's measured primary volume is used. Nothing is ranked. To order the candidates, sort the numbers:

```python
ordered = sorted((o for o in result.outcomes if o.errors), key=lambda o: o.errors[0].rmse)
```

One test period is one trial and does not guarantee future accuracy.

[Comparison example](../../examples/monthly_ratio_comparison.py) · [Comparison contract](../../specs/monthly-ratio-comparison.md)

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `RatioComparison` | Every declared candidate on the same months, in request order. | `kind`, `history_start`, `test_start`, `test_stop`, `history_rows`, `test_rows`, `test_weights`, `scored_months`, `outcomes`, `scoring_basis` |
| `RatioEvaluationMonth` | One month of a comparison and the coverage of its two phase reports. | `month`, `primary_available_on`, `associated_available_on`, `primary_volume`, `associated_volume`, `observed_ratio`, `exclusions`, `scored` |
| `RatioExclusion` | One month and the reason its ratio was excluded. | `month`, `reason` |
| `RatioHistory` | Derived observations on one reporting basis, in chronological order. | `kind`, `gas_basis`, `prior_primary_volume`, `observations`, `closing_primary_volume`, `exclusions` |
| `RatioObservation` | Effective ratio and the two coordinates of its historical interval. | `month`, `time_days`, `cumulative_primary`, `value` |
| `RatioPrediction` | Ratio in the ratio kind's unit and associated volume, in STB or scf, for one test month. | `month`, `ratio`, `associated_volume` |
