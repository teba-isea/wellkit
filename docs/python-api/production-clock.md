# Production clocks

`wellkit.production_clock` is experimental. See the [contract](../../specs/production-clock.md)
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
