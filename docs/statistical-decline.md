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

## Score a curve against data

`objective(theta, observations, *, loss, weights)` is stable, in Python and
through [`wellkit.call`](python-api/serialization.md#call-with-json-values).
It returns a `Loss` with the data term, the effective weights and the analytic
gradient. Lower is better for the same observations, loss and weights.

```python
from math import log

from wellkit.statistical_decline import Observation, PowerLoss, Weights, objective

rows = [Observation(age=0, rate=110, availability=1),
        Observation(age=100, rate=20, availability=0.5)]
# q0 = 100, b = 0.5 and D = 0.02 per unit of age.
result = objective(
    (log(10000), log(100), 0), rows, loss=PowerLoss(power=2, scale="rate"),
    weights=Weights(half_life=None, availability_power=1),
)
assert round(result.data, 6) == 112.5
```

Choose `PowerLoss(power, scale)` for weighted absolute residuals, or
`Noise(sigma, phi, p)` for the AR(1) log-rate negative log likelihood. Both
fields of `Weights` are required. `half_life` uses the unit of age. A
`prior=Prior(...)` penalty is experimental and warns, and
`wellkit.call` refuses it with `experimental_operation`. Rejections raise
`invalid_statistical_input` or `numeric_range`. The
[specification](../specs/statistical-decline.md#loss-and-noise) defines every
term, and the [example](../examples/curve_objective.py) compares two curves.

## Forecast explicit groups

Use `wellkit.statistical_batch.forecast_batch` to fit wells at a shared issue
date and summarize the petroleum exceedance quantiles of their group volumes.
Build one `WellInput` per ID and assign every ID to one explicit `Group`.
Supply each well's forecast availability using the same inputs as
`forecast_paths`. The default assumes full availability. A known closure
contributes zero and counts toward coverage.

Check `group.included_ids` alongside `group.wells` before using the totals.
For a well that fails to fit or simulate, its record gives the reason and
the history or fit diagnostics that are available. A group with no usable
paths has no forecast rows. A partially covered group summarizes the
contributing wells.

Pass `MedianPrior` to a group to refit its eligible wells around the coordinate
median of their pilot fits. Well-specific parameter bounds still apply.
Group forecasts assume independent well residuals and fixed operating
scenarios. Monthly and cumulative quantiles describe the corresponding
sums of paths.

Run the [synthetic batch example](../examples/statistical_batch.py) with
`uv run python examples/statistical_batch.py`. See the
[batch specification](../specs/statistical-batch.md) for input limits, units,
and pooling details.
