# Methods for monthly production forecasts

[Methods by task](methods.md)

Start with surface oil totals per calendar month. Set the cutoff and retain
the data available at the forecast cutoff. Track missing reports, measured zeros and
partial reporting periods separately. Run the [synthetic example](../examples/production_methods.py)
to try multiple methods on a shared history.

| Question | Wellkit method | What to check |
| --- | --- | --- |
| What happens if the last average daily rate continues? | `production.persist_monthly` | Data age, interruptions and zeros. |
| How does a chosen decline curve project? | `production.forecast_monthly` with exponential, hyperbolic, harmonic or FreeB | Fit domain, window and diagnostics. `decline.forecast` also projects Duong, SEPD and PLE with known parameters. |
| How does emphasizing recent history change the forecast? | `decline.WeightedExponential` | Declare a half-life in months and evaluate on reserved data. |
| How does matching the last volume change the forecast? | `production.compare_monthly` | Keep the fitted, rescaled and persistence projections. Check the last month's residual. |
| How can I fit after a documented restart? | Set `start` in `production.forecast_monthly` | Use operating evidence available at the cutoff. A single zero or jump has an unknown cause. |
| What if production jumped recently and the fit is refused? | `production.forecast_monthly_assumed_decline` (experimental) | It assumes a decline and fits nothing. Read [when to use it](python-api/production.md#forecast-after-a-recent-jump-when-the-fit-is-refused). |
| How do I forecast with a fallback when Recipe P is refused? | `production.forecast_monthly_with_fallback` (experimental) | Read `source` before using the volumes. |
| What volume does a declared uptime imply? | `production.forecast_monthly_with_availability` | Fit equivalent volumes, declare future availability and check the quality of the hours. |
| How can I apply coefficients learned on comparable wells? | `production.project_monthly_from_recent_rates` | Declare a triple per month. Record the origin, well age and horizon of the coefficients. |
| How can I estimate variation using past errors? | `production.volume_prediction_interval` | Use comparable expired forecasts and check coverage on a separate sample. Calibrate totals directly. |

To compare windows, use the same fit with each preselected `start`. To average
forecasts, check that dates match and apply explicit weights to the volumes.
Evaluate the combination as a separate method. If a fit is rejected,
`production.compare_monthly_or_persistence` can retain the baseline together
with its review code.

## Compare forecasts

In Wellkit Lab's final comparison on Texas oil leases, the fallback policy
forecast 12 % below reported production at 6 months and 14 % below at
12 months. Recipe P fit coverage was 82 %. These figures were measured before
the `"auto"` [starting-rate default](python-api/production.md#monthly-forecast-with-fallback), which can change
forecasts for wells that have reported more than 10,000 bbl/d. The policy does not forecast
added wells. These are aggregate results from one field comparison, and its
inputs and runner are not in this repository. See the [policy and result fields](python-api/production.md#monthly-forecast-with-fallback).

Use the same forecast cutoffs, inputs available at each cutoff and observed
volumes for each method. Compare predictions of reported production with
later reports. An operating-hours scenario describes volume for the future
availability you supplied.

## Starting-rate range for small oil leases

Use `starting_rate_range="lease_scaled"` to try the lease-scaled fit on a
small oil lease. The study defined small as under 10 bbl/d on average across
the last three reported months. For wells at or under 10,000 bbl/d the choice is
opt-in, and the study gives no reason to prefer it on large leases. Above
10,000 bbl/d the default already uses this range, because the fixed one cannot
start a curve higher. That default does not come from this study.

A six-month test drew 5,000 Texas oil leases, scored 4,469, and dropped
531 because a month was missing. Among the scored leases with production,
median error per lease fell from 37.1 % to 32.6 %. Total
absolute error divided by observed oil for the small leases fell from
62.1 % to 59.1 %. Overall total error was practically equal, at 32.43 %
and 32.29 %. Forecasts for the small leases still came out 21 % low in total.

A rehearsal on earlier leases failed the total-bias condition because two
very large leases moved the total further below reported production. The
test covered six months of Texas oil leases, with simulated reporting delays.
[Starting-rate options and result fields](python-api/production.md#monthly-forecast-with-fallback).

[Python reference](python-api/production.md) · [Contract and synthetic cases](../specs/monthly-forecast-methods.md)
