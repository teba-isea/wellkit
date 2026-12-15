# Methods for monthly production forecasts

**English** · [Español](production-methods.es.md) · [Methods by task](methods.md)

Start with surface oil totals per calendar month. Set the cutoff and retain
the data available at issuance. Track missing reports, measured zeros and
partial reporting periods separately. Run the [synthetic example](../examples/production_methods.py)
to try multiple methods on a shared history.

| Question | Wellkit method | What to check |
| --- | --- | --- |
| What happens if the last average daily rate continues? | `production.persist_monthly` | Data age, interruptions and zeros. |
| How does a chosen decline curve project? | `production.forecast_monthly` with exponential, hyperbolic, harmonic or FreeB | Fit domain, window and diagnostics. `decline.forecast` also projects Duong, SEPD and PLE with known parameters. |
| How does emphasizing recent history change the forecast? | `decline.WeightedExponential` | Declare a half-life in months and evaluate on reserved data. |
| How does matching the last volume change the forecast? | `production.compare_monthly` | Keep the fitted, rescaled and persistence projections. Check the last month's residual. |
| How can I fit after a documented restart? | Set `start` in `production.forecast_monthly` | Use operating evidence available at the cutoff. A single zero or jump has an unknown cause. |
| What volume does a declared uptime imply? | `production.forecast_monthly_with_availability` | Fit equivalent volumes, declare future availability and check the quality of the hours. |
| How can I apply coefficients learned on comparable wells? | `production.project_monthly_from_recent_rates` | Declare a triple per month. Record the origin, well age and horizon of the coefficients. |
| How can I estimate variation using past errors? | `production.volume_prediction_interval` | Use comparable expired forecasts and check coverage on a separate sample. Calibrate totals directly. |

To compare windows, use the same fit with each preselected `start`. To average
forecasts, check that dates match and apply explicit weights to the volumes.
Evaluate the combination as a separate method. If a fit is rejected,
`production.compare_monthly_or_persistence` can retain the baseline together
with its review code.

## What is available from the studies

The library exposes calculations from DCA-001 through DCA-023 whose inputs
and analytical expectations can be specified. Availability as a method is
independent of its retrospective performance. Recency weighting, uptime and
interval calibration behaved differently across study populations. The recent-rate
calculation takes your own coefficients. Study coefficients, automatic selectors,
change detection, boosted trees and foundation model runs remain in the lab
with their evaluations. For a comparison on your own data, use the study
environment and protocol with matched cutoffs, outcomes and available inputs.
The evaluation framework distinguishes realized production, operating scenarios
and production potential.

[Python reference](python-api/production.md) · [Contract and synthetic cases](../specs/monthly-forecast-methods.md) · [Design a comparison](../research/production-forecasting.md)
