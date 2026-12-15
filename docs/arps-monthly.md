# Forecast monthly oil production with your own data

**English** · [Español](arps-monthly.es.md) · [Back to the README](../README.md) · [Methods by task](methods.md)

Use the same environment as the [first forecast](../README.md) and replace the contents of your `forecast.py` with the example below.

1. **Prepare calendar-month totals.** Enter one surface oil volume in barrels per reported month, dated on the first day of that month. A partial-month total stays partial even if you relabel its date. Mark it `complete=False`. The fit rejects partial months in its window. Keep unreported months absent and keep reported zeros as rows. A missing month still takes up calendar time.
2. **Check operating conditions.** A complete monthly report can include downtime. This model has no input for producing days. It can attribute lower production during a shutdown to decline. Review operating logs for interruptions and changes in operating conditions before choosing a window.
3. **Record the fit window before fitting or looking at the held-out results.** Use a month start for the inclusive `start` and a month end for `as_of`. Mid-month dates are invalid for either argument. In this synthetic history, January reports zero. A separate operations log, available at the cutoff, confirms the well restarted at the start of February 1. That record supports starting the fit on February 1. A zero alone cannot establish an operational event. An exponential fit needs at least three complete positive observations and rejects a reported zero inside its window. Keep January in the history and check that the window excludes it.
4. **Run `python forecast.py`.** The April 30 cutoff holds out May's measured 275 bbl. The two projected months are May and June. Keep May out of model selection as well as fitting so you can compare its measured total with the projection.

```python
import json
from datetime import date

from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2024, 1, 1), 0),
    decline.MonthlyVolume(date(2024, 2, 1), 290),
    decline.MonthlyVolume(date(2024, 3, 1), 310),
    decline.MonthlyVolume(date(2024, 4, 1), 300),
    decline.MonthlyVolume(date(2024, 5, 1), 275),
]
result = production.forecast_monthly(
    history,
    decline.Exponential(),
    start=date(2024, 2, 1),
    as_of=date(2024, 4, 30),
    months=2,
)
print("Used months", *(month.isoformat() for month in result.used_months))
print("Excluded months", *(month.isoformat() for month in result.excluded_months))
assert isinstance(result.fit, decline.MonthlyFit)
print("Identification", result.fit.identification)

rows = [
    {
        "month_end": row.month_end.isoformat(),
        "volume_bbl": row.volume_bbl,
        "cumulative_bbl": row.cumulative_bbl,
        "rate_bbl_day": row.rate_bbl_day,
    }
    for row in result.forecast[1:]
]
print(json.dumps(rows, allow_nan=False))
```

Check the used dates against every calendar month in the fit window. Unreported months appear in neither date list, so a gap can be easy to miss. Count the full calendar months between the last used observation and the cutoff. If the readings end early, the fit extrapolates across those months before the first projected month.

The used months are February through April. January and May are excluded. The three fitted totals correspond to 10 bbl/d over 29, 31, and 30 days. `zero_boundary` means the fit chose a daily decline of zero, the lower bound of the model. A growing history can also produce this diagnostic because the model disallows negative decline. The diagnostic describes the fit. The output provides point projections without calibrated uncertainty.

The last output line is a JSON list of projected rows. `result.forecast[1:]` skips the cutoff row at index 0. Each row gives the full month's volume, cumulative barrels since cutoff, and the instantaneous rate at month end in bbl/d. Compare May's projected 310 bbl with the held-out 275 bbl. One comparison gives one forecast error.

## Check how much the last observation matters

To see three projections from the same fit, replace `result = production.forecast_monthly(` with `comparison = production.compare_monthly(`. After the call, set `result = comparison.fitted` to keep the rest of the script and its JSON output unchanged.

Inspect `comparison.last_residual_bbl` (observed minus fitted) and `comparison.scale_factor` (observed divided by fitted). April's 300 bbl match the fitted total, so the factor is 1. With zero decline, all three values in `comparison.rows[0]` give 310 bbl for May. The May measurement of 275 bbl still leaves a forecast error of +35 bbl.

The [worked comparison](python-api/production.md#how-much-does-the-last-reported-volume-change-the-projection) shows what changes when the fitted curve misses the last total. Check whether downtime affected that month before relying on either alternative. These scenarios have no assigned probabilities.

## Keep a reference for a rejected fit

If the window starts in January, the recorded zero prevents this fit. Keep
that observation. Call [`compare_monthly_or_persistence`](python-api/production.md#keep-a-reference-when-the-fit-fails)
with the original window. A `PersistenceOnly` result flags the well for
review and carries April's 10 bbl/d into May and June. Check the last
observation date and the reason for rejection before using the reference.
If the latest month was zero, the reference stays zero even if the well
can return to production.

[Runnable workflow example](../examples/production_forecast.py) · [Production API](python-api/production.md) · [Workflow contract](../specs/workflow-controls.md#producción-por-fecha-de-corte) · [Exponential Arps spec (Spanish)](../specs/arps-monthly.md) · [Wellkit Lab](../research/README.md)
