# Production clocks

`wellkit.production_clock` offers stable declared interval history and experimental
monthly history and forecast clocks. See the [contract](../../specs/production-clock.md)
and [runnable example](../../examples/production_clock.py).

Pass a series of `MonthlyReport(month, through, available_on, volume, active_days)`
versions to `prepare_monthly_history(reports, start=..., cutoff=...)`. Use dates
without times, exclusive coverage ends and one consistent volume unit. Use
`None` for unreported volume or active days. A release on the cutoff date is
available. A missing report or an uncovered tail stays unknown. Each row shows
the calendar window, the selected report support, both daily rates and the
observed availability. The active-day rate is undefined at zero exposure.
A measured zero volume and an observed closure are separate flags.
`cumulative_active_days` is available while exposure is known continuously
from `start`.

## Prepare training and validation windows

Use `prepare_monthly_windows(reports, start=..., cutoff=...)` to inspect
midpoint ages in calendar days and measured active days. Each row's
`observed` field contains the 5U observations. Use `exclusion` to inspect
eligibility for positive-rate analysis and `restart` to identify a break
after an exclusion.

For a chronological holdout, supply `validation_end` and `validation_as_of`.
Use first-of-month dates for the training cutoff and validation end, and
choose a validation release date on or after the validation end. Training
uses only releases available at cutoff. Validation uses only its own months
and releases. Read target totals from `validation.rows` and keep measured
zero volumes when comparing forecasts. The two windows report ages from their
respective starts.

For a training scenario, pass `interpolation=HistoryInterpolation(max_gap_months=1)`.
For each eligible interior gap, the two adjacent measured positive rates
determine an estimate on the calendar midpoint axis. Missing volume requires
measured positive active days. Set `estimate_exposure=True` to estimate
missing active days when positive volume is measured. Read the inferred
quantity and the two anchor months from `estimate`. Read an unsuccessful
attempt's reason from `interpolation_exclusion`. Validation keeps its
measurements. Estimates stay outside measured totals and productive ages.

To fit 5V at issue, pass the original reports and training dates to
`statistical_decline.fit_monthly`. The [monthly history example](../../examples/monthly_history.py)
fits measured history, forecasts under availability chosen at issue, and
compares the forecast with a later measured closure.
See the [preparation contract](../../specs/monthly-history-preparation.md) for
the interpolation equations, eligibility and Equinor differences.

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

## Declared interval history

`prepare_interval_history` and the interval records are stable in Python and
through [`wellkit.call`](serialization.md#call-with-json-values).

`prepare_interval_history(reports, *, periods, start, cutoff)` takes
ordered `series.Period` values covering every day from `start` through
`cutoff` exclusive. Use `IntervalReport(start, stop, available_on, volume,
active_days)` for a release matching one whole period. The cutoff is
inclusive for releases. Keep a period in the grid when its report is missing.

Each `IntervalHistoryRow` gives the original period, selected release,
observed values, normalized rates, midpoint ages in days and any exclusion.
Rates use the supplied volume unit per day. Invalid periods or report data
raise `invalid_history`, conflicting exposures or duplicate release dates
raise `conflicting_history`, and unrepresentable values raise `numeric_range`.
See the [interval history contract](../../specs/interval-history.md).
