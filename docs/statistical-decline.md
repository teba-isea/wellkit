# Fit a single well as of a release cutoff

Pass dated [5U monthly reports](../specs/production-clock.md) to `wellkit.statistical_decline.fit_monthly`.
Provide oil volume in bbl, active days, the exclusive coverage date, and the
date each report became available. The fit uses report versions released by
the cutoff.

Run the [synthetic example](../examples/statistical_decline.py) to fit an active
rate in bbl/day. It advances the productive clock over 20 future active days
and integrates the central curve over that age interval.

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

See the [statistical decline specification](../specs/statistical-decline.md)
for parameter limits, `FitOptions`, and the objective and prediction conventions.
