# Statistical decline batches and group forecasts

5X provides an experimental in-memory Python API in
`wellkit.statistical_batch`. Its input records are `WellInput(well_id, start,
reports)` and `Group(name, well_ids, pooling=None)`. A well supplies its own
5V `FitOptions` and can supply the 5W delivery and residual inputs
`availability`, `monthly`, `interruptions`, `previous_residual`, and
`restart_months`. Call `forecast_batch(wells, groups, *, cutoff, horizon,
clock, time_unit, seed, simulations=1000)`.

## Input and coverage

- Well IDs and group names are nonblank strings, unique within their own
  collections. Explicit groups partition the requested wells exactly once.
  A group can be empty. At least one group is required.
- Every well declares `phase="oil"`, `volume_unit="bbl"`, and
  `calendar="gregorian"`. These are the supported values and defaults.
  The batch declares a shared calendar or productive clock, day or month
  age unit, issue date, and exclusive horizon. Start dates can differ.
- Apply the [5U issue selection](production-clock.md) to each well before
  preparing fitting rows or estimating any group prior. The well's start
  is the age origin. The cutoff is common across every well. Only reports
  released by cutoff and covering dates before cutoff enter fitting.
- Structural errors such as duplicate IDs or missing membership reject
  the request with `invalid_batch`. Unsupported phase, volume unit or
  calendar rejects it with `incompatible_batch`. The forecast uses the
  5W horizon, seed and path limits.
- Return groups ordered by name and well diagnostics ordered by ID. Each
  well diagnostic gives the selected history when available, pilot and final
  fit when available, seed, and any error code and message. Fit exclusions,
  bound contacts and solver status are available on the fit records.
  `GroupResult.included_ids` records forecast coverage explicitly.
  Forecast rows summarize only wells with successful paths. If none
  contribute, return no forecast rows. An empty group stays in the result.
  A well with a valid fully closed scenario contributes zero throughout.

## Optional median prior

`MedianPrior(strength, theta_sd=(1, 1, 1), min_wells=2)` requests a
two-stage fit within one group. Use each well's 5V options for the pilot.
Eligible pilots converged and have known issue age. Each eligible well
refits with the Gaussian curve prior centered on the median. The
prior adds a penalty to the 5V objective.

```text
m[k] = median over eligible wells w of pilot_theta[w, k]
penalty = strength * sum over k of ((theta[w, k] - m[k])^2 / (2*s[k]^2)
                                    + log(s[k] * sqrt(2*pi)))
```

The strength and the three scales `s[k]` must be finite and positive.
The minimum count is an explicit
integer of at least two wells. The initial point, six fitted parameter
bounds, observation weights, gap policy, and noise priors remain those of
the well. If a pilot had no noise priors, the refit uses none. The center
is an unweighted coordinate median, including the midpoint for an even
sample. It lies within the corresponding pilot coordinate extrema.
The round uses only this group's eligible pilot fits. A group below the
minimum reports `insufficient_pool` on the group, produces no group
forecast, and reports the same code for otherwise eligible wells. The
result exposes the center as `median_theta` when computed.

## Group volumes and uncertainty

For simulation draw `j` and common forecast month `m`, reuse the
[5W path equations](statistical-paths.md) for each well's volume
`V[w, j, m]` in surface bbl. Sum those volumes for each draw, starting
the month index at one.

```text
G[j, m] = sum over included wells w of V[w, j, m]
C[j, m] = sum over months a = 1 through m of G[j, a]
```

Each row covers the same Gregorian interval for all wells, including
partial first and last months. Calculate mean and linear empirical
quantiles across draws for each of `G[j, m]` and `C[j, m]`.
Petroleum P90, P50, and P10 correspond to CDF probabilities 0.1, 0.5,
and 0.9. Cumulative starts at issue and excludes historical volume.
Quantiles summarize the sum distribution and cannot in general be added.
Well residual processes are independent conditional on plug-in fits and
fixed availability. Shared shocks, parameter uncertainty, and the
sampling uncertainty of the pooled center are outside this model.

Distinct 64-bit seeds are assigned in sorted well ID order from the
batch seed. Reordering wells, reports, and groups preserves the result
for the same inputs in the same numerical environment. The seed
assignment depends on the set of requested IDs. Retain one group's
path accumulator and one well's paths at a time. Path working memory is
linear in simulations times forecast months and independent of well
count. The 5W limits of 100,000 simulations and 2,000,000 path-months
apply. Results retain diagnostics and summary rows.

## Source and scope

Pinned Equinor ADCA [well fitting][well-fit], [residual paths][paths],
and [WellGroup aggregation][sum] motivate the decomposition and
sum-before-quantile equation. Its [well tests][well-tests] check fit
clocks and simulated group accumulation. Its [batch processor][batch]
estimates an exposure-weighted median from pilots and can tune and
refit through a file job. The [batch tests][batch-tests] exercise CLI
configuration and artifacts. Wellkit uses one as-of cutoff and the
bounded 5V fit, an optional unweighted curve prior, and 5W monthly
volume paths in an in-memory API. The read-only Lab inventory at
`a71c58a`, with its [issue-date study][lab-study] and
`research/5k-contracts.csv`, separates
the native Equinor library from the Lab adapter. The adapter passes
calendar-average daily rates and rescales midpoint point predictions
to monthly bbl. 5X aggregates the 5W integrated delivery volumes
directly. The Python-only scope includes explicit inputs and results.
File jobs, automatic tuning, and stable JSON integration are outside it.

Run the independent synthetic acceptance against an installed wheel
with `python -I /path/to/evaluation/evaluate_statistical_batch.py`.

[well-fit]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L408
[paths]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L324-L377
[sum]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L2099-L2275
[well-tests]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/adca/test_well.py#L382-L519
[batch]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/adca.py#L432-L449
[batch-tests]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/adca/test_adca.py#L83-L140
[lab-study]: https://github.com/teba-isea/wellkit-lab/blob/a71c58ab207070c4b2ee0914b8d2e277baa70112/research/5i.es.md
