# Production clocks

`wellkit.production_clock` offers stable monthly and declared interval history,
with `prepare_monthly_history`, `MonthlyReport` and `MonthlyHistoryRow` in
Python and through [`wellkit.call`](serialization.md#call-with-json-values).
`ForecastClock` with `MonthlyAvailability` and `Interruption` is stable, also in the continuous
forecasts. Gap filling is experimental. See the
[history contract](../../specs/monthly-history-preparation.md), the
[clock contract](../../specs/production-clock.md) and the
[runnable example](../../examples/production_clock.py).

## Monthly history

Pass a series of `MonthlyReport(month, through, available_on, volume, active_days)`
versions to `prepare_monthly_history(reports, start=..., cutoff=...)`. Use dates
without times, exclusive coverage ends and one consistent volume unit. Use
`None` for unreported volume or active days. A release on the cutoff date is
available. There is one `MonthlyHistoryRow` for each month of the window. A
missing report or an uncovered tail stays unknown, and nothing is filled in.
Rates are in your volume unit per day. A measured zero volume and an observed
closure are separate flags. Use `calendar_age_days`, `productive_age_days`,
`exclusion` and `restart` for positive-rate analysis.

```python
from datetime import date

from wellkit.production_clock import MonthlyReport, prepare_monthly_history

january = MonthlyReport(date(2024, 1, 1), date(2024, 2, 1), date(2024, 2, 1), 620, 20)
rows = prepare_monthly_history([january], start=date(2024, 1, 1), cutoff=date(2024, 3, 1))
assert rows[0].active_rate == 31 and rows[1].exclusion == "missing_report"
```

For a chronological holdout, call it again with `start=cutoff`, the end of the
later months as `cutoff` and their release date as `as_of`.

### Reports loaded in bulk

`available_on` is the date on which a value became known. Reports released after
`cutoff` are left out, so that a forecast tested on past data sees only what was
known on that date. A database often holds one load date for years of
history, or none. If `available_on` is the load date, every month before the load
counts as `missing_report`. Pass the load date as `as_of`, the last release date to use:

```python
loaded = date(2025, 6, 30)
bulk = [MonthlyReport(date(2024, 1, 1), date(2024, 2, 1), loaded, 620, 20)]
window = {"start": date(2024, 1, 1), "cutoff": date(2024, 2, 1)}
assert prepare_monthly_history(bulk, **window)[0].exclusion == "missing_report"
assert prepare_monthly_history(bulk, **window, as_of=loaded)[0].active_rate == 31
```

`prepare_interval_history`, the rate fits of `decline` and the comparisons
`compare_monthly_rate_curves` and `compare_monthly_ratio_fits` take the same
`as_of`. In a comparison it is on or after `test_stop` and applies to the
fits and the test months. With `as_of` the values can include corrections made after `cutoff`,
so the errors of a backtest can look better than those of a forecast made on that date.
Wellkit cannot tell. If you know when each value was published, give those dates
and leave `as_of` out.

Rejections raise `invalid_history`, `conflicting_history`, `numeric_range` or
`calendar_domain`.

## Fill short gaps (experimental)

`interpolate_monthly_history(rows, interpolation=HistoryInterpolation(max_gap_months=1))`
estimates interior gaps between two measured positive months. Missing volume
requires measured positive active days. Set `estimate_exposure=True` to
estimate missing active days when positive volume is measured. Each
`InterpolatedHistoryRow` keeps the measured row in `observed` and adds either
`estimate` or, for a failed attempt, `interpolation_exclusion`. Estimates stay
outside measured totals and productive ages.

To fit 5V at issue, pass the original reports and training dates to
`statistical_decline.fit_monthly`. The [monthly history example](../../examples/monthly_history.py)
fits measured history, forecasts under availability chosen at issue, and
compares the forecast with a later measured closure.

## Set the forecast clock

Pass `clock=ForecastClock("calendar", ...)` or
`clock=ForecastClock("productive", ...)` to
`multiphase.forecast_oil_continuous` or `multiphase.forecast_gas_continuous`.
With the productive clock, pass `primary_active_days` from the capacity anchor
(or schedule start) to forecast start. Supply `hydrocarbon_active_days` and
`water_active_days` for the corresponding power ratios, measured from each
ratio's origin. For instance, a power ratio with a calendar origin 31 days
before forecast start can have an active age of 20 days. Both models advance
with the selected clock. Keep the same on-stream rate normalization when
comparing the modes.

Use one availability input per forecast. The existing scalar applies uniformly
throughout the forecast. The `monthly` argument takes one
`MonthlyAvailability(month, fraction)` for each forecast month. The
`interruptions` argument takes `Interruption(start, stop)` records covering whole
calendar days, with full operation outside them. After a temporary outage,
the curve resumes at the age reached on its chosen clock. A threshold is
compared to capacity and ends the forecast permanently. The returned rows
report calendar-month totals, calendar-day average rates and forecast
cumulative volumes.

The clock keeps `monthly` and `interruptions` as tuples, so one clock can be reused and
serialized. Through `wellkit.call`, pass it as the `clock` envelope that `wellkit.to_dict`
returns. `hydrocarbon_active_days` and `water_active_days` are ages of a `PowerRatio`:
with constant ratios leave them out. The forecast result does not record the clock,
so keep it with the result. It is a scenario you declare: it does not predict downtime or model
what happens at a restart.

## Declared interval history

`prepare_interval_history` and the interval records are stable in Python and
through [`wellkit.call`](serialization.md#call-with-json-values).

`prepare_interval_history(reports, *, periods, start, cutoff, as_of=None)` takes
ordered `series.Period` values covering every day from `start` through
`cutoff` exclusive. Use `IntervalReport(start, stop, available_on, volume,
active_days)` for a release matching one whole period. The cutoff is
inclusive for releases, and a later `as_of` replaces it for
[reports loaded in bulk](#reports-loaded-in-bulk). Keep a period in the grid when its report is missing.

Each `IntervalHistoryRow` gives the original period, selected release,
observed values, normalized rates, midpoint ages in days and any exclusion.
Rates use the supplied volume unit per day. Invalid periods or report data
raise `invalid_history`, conflicting exposures or duplicate release dates
raise `conflicting_history`, and unrepresentable values raise `numeric_range`.
See the [interval history contract](../../specs/interval-history.md).
