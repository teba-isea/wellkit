# Forecast monthly oil production with your own data

**English** · [Español](arps-monthly.es.md) · [Back to the README](../README.md) · [Methods by task](methods.md)

Start with the [installation and example](../README.md). Keep the virtual environment active and edit the copy of `arps_monthly.py` in your project.

1. **Replace the observations.** For each reported month, supply one first-of-month date and the total barrels of oil produced over that whole calendar month. For example, `decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164)` represents the total for all 29 days of February. Keep an unreported month as a gap by leaving it without a row. The calendar still advances across the gap.
2. **Choose the period to fit.** The example fits every observation. To restrict the fit, pass month starts as `start` and `stop` to `decline.fit_monthly`. The start is included and the stop is excluded. The fit needs at least three distinct complete months with positive volumes inside its window. Keep a measured zero in your records: `decline.fit_monthly` rejects a window containing it, even with three other positive months. If the zero records a shutdown, this exponential model cannot describe that shutdown.
3. **Set the forecast dates.** In the call to `decline.forecast`, set `as_of` to the last calendar day before the first month you want to forecast. Set `months` to the number of full months ahead. Run the copy from your project with `python -I arps_monthly.py`.

The first output row is the starting point, with zero forecast volume. Each later row gives that month’s barrels, barrels accumulated since the starting point, and the rate at month-end in barrels per day. To assess a forecast, compare its monthly volumes with measured totals from months you left out of the fit.

The [decline API reference](python-api/decline.md) covers the other curves and fits. The [exponential Arps reference (Spanish)](../specs/arps-monthly.md) gives the formula, fit bounds and errors. Three monthly measurements let you attempt a fit; they do not establish its accuracy.
