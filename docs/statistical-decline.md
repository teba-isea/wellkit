# Fit a single well as of a release cutoff

Pass dated [5U monthly reports](../specs/production-clock.md) to `wellkit.statistical_decline.fit_monthly`.
Provide oil volume in bbl, active days, the exclusive coverage date, and the
date each report became available. The fit uses report versions released by
the cutoff.

Run the [synthetic example](../examples/statistical_decline.py) to fit an active
rate in bbl/day and simulate one quarter of production with a scheduled closure.

```sh
uv run python examples/statistical_decline.py
```

Choose `clock="calendar"` for decline through calendar time or
`clock="productive"` for decline through active time. Inspect `fit.history`,
`fit.exclusions`, and `fit.observations` to trace which releases, exposures,
and residual resets the model used. A missing exposure breaks the productive
clock for subsequent rows.

Check `fit.success` before using the forecast. Inspect `fit.message`,
`fit.bound_contacts`, and `fit.objective` for optimizer diagnostics. The
reported median is an instantaneous active rate at a caller-supplied age.
It carries the fitted trend without conditioning on the latest observed
residual. For realized volume, supply a future availability scenario and use
the integration rules for the selected clock.

Pass the fit to `forecast_paths` with an exclusive end date, a seed, and an
operating scenario. The matrices give monthly volumes and cumulative volumes
since cutoff, with one trajectory per row. Each forecast month also reports the
empirical mean and petroleum exceedance quantiles in bbl. Read P90 as low,
P50 as median, and P10 as high. To get a quantile of cumulative production,
use the cumulative distribution built from path totals.

By default the first producing month draws its own boundary residual.
Supply `previous_residual` to condition on a known as-of log-rate residual.
The paths propagate residual variation for a fixed fit and scenario. See
the [path specification](../specs/statistical-paths.md) for exposure, restart,
sampling and memory limits.

See the [statistical decline specification](../specs/statistical-decline.md)
for parameter limits, `FitOptions`, and the objective and prediction conventions.
