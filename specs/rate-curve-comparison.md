# Decline curve comparison on reserved months

## Status and scope

The experimental `compare_monthly_rate_curves` route compares caller-declared decline curves on reserved monthly active rates. The comparison returns one outcome per label in input order and records families absent from the request. One holdout is a single trial. It does not estimate general forecast skill or parameter uncertainty.

## Inputs and release boundaries

Supply first-of-month dates `history_start < holdout_start < cutoff`, monthly reports, at least two candidates with unique nonempty labels and a boolean `include_refit`. The three candidate records select a [raw Arps fit](historical-rate-window.md), a [transformed Arps fit](transformed-monthly-rate.md) or a [Duong rate fit](duong-rate-fit.md), each with its own options. Requested fixed `b = 0` denotes exponential, fixed `b = 1` harmonic, other Arps requests hyperbolic, and Duong requests duong.

The ranked fits share `history_start`, `window_start`, `last_n`, `start_rule`, `weights`, `half_life_months` and `base_weight`. They retain identical measured months, releases, ages, active rates and effective weights. The training sample uses only months before `holdout_start` and report versions available by that date, inclusively. The reserved sample uses months from `holdout_start` up to `cutoff` and versions available by `cutoff`, inclusively. A complete report released 30 days after month-end leaves the last month at each boundary missing if it is still unreleased. Later versions and months at or beyond the final cutoff cannot change the comparison. The caller must choose bounds, origin, scales and grid without consulting the holdout. The API cannot detect choices informed by later observations.

If `include_refit` is true, the same fitting recipe also runs at the final cutoff for every candidate, including failed ranked fits. These refits are unscored. When ranked weights are explicit, refitting requires an explicit separate `refit_weights` map. A refit map requires `include_refit=True` and may be supplied with implicit ranked weights. An unchanged start recipe can settle at different local solutions when refit. A parameter change alone does not establish a change in decline behavior. Compare refit objectives for the same rate loss and sample.

## Scoring and ranking

Predict instantaneous rate at the calendar midpoint in fractional days. Every curve uses the same reserved months, with equal weights. Score complete measured rates, including zero volume with positive exposure. List but exclude closures, missing or partial reports, months without volume or exposure, and zeros without exposure. A partial zero is listed as incomplete coverage. Each scored month remains visible along with its observed rate, release and age in days from `history_start`.

For predicted minus observed active rate `d` in bbl/d,

```text
RMSE = sqrt(mean(d^2))
MAE = mean(abs(d))
Mean error = mean(d)
```

Return monthly predictions even below three scored months, with aggregate metrics and ranks absent and order status `insufficient_evaluation_months`. With three or more months but fewer than two scored curves, return available metrics and no ranks, with status `insufficient_curves`. Three months is a minimum by convention. Use six to twelve when available. Under independent normal errors the approximate relative standard error of RMSE is 41% at three, 29% at six and 20% at twelve. Serially dependent rates need not have that precision.

Only RMSE orders curves. Against a group's lowest RMSE, a difference at most `0.01 * RMSE_leader + 1e-4 * R` counts as a tie, where R is the unweighted RMS training rate in bbl/d. The next curve outside the margin starts a new group. Shared ranks are 1, 1, 3. Outcomes preserve input order and tied candidates share the same preference. The absolute floor can tie very small holdout rates even when their relative error differences are large. For example, with R of 596.6 bbl/d, RMSE values of 0.0005 and 0.0231 bbl/d tie. Inspect the reported metrics as well as the order.

## Training diagnostics and failures

The ranked fit accompanies its weighted training rate errors, rate objective and, for transformed fits, transform objective. A transformed fit passes its convex objective certificate. Raw Arps and Duong fits pass a finite reference screen and can return local solutions. For free-b soft-L1, compare with a separate candidate with a different primary start. Alternatives are attempted only after a failed start. Agreement between starts cannot certify a global optimum.

Every fitted outcome reports `warnings` from the ranked fit's training
months and effective weights. The `far_from_training_rates` mark uses the
[shared transformed-fit smoothing and factor-of-two rule](transformed-monthly-rate.md).
It includes months outside the band totaling strictly more than half the
weighted smoothed rates. Only the ranked training predictions enter the
diagnostic. Failed outcomes carry an empty tuple. Warnings leave scores
and order as calculated. A marked curve can still forecast well,
and an unmarked curve can forecast poorly.

A raw or Duong outcome lists other fitted labels in input order if they use the same rate loss and scale, are feasible under its request, and improve its training objective beyond the last attempt's margin. For fixed Arps b the feasibility tolerance is `1e-10`; free b uses the declared bounds. Duong also requires identical origin and anchor. A feasible transformed fit can be a witness. The diagnostic leaves fits, refits, statuses, metrics and ranks as computed. An empty list only describes the requested candidates.

Bad requests and missing dependencies raise. An individual `insufficient_data`, `fit_failed`, `numeric_range` or `invalid_origin` fit remains visible with its failure stage, code, message and canonical JSON context. A successful fit stays visible when prediction fails. Any rejected, negative or nonfinite scored prediction gives `prediction_out_of_range` with the affected months and removes the entire evaluation and rank for that curve. Finite underflow to zero is a prediction. Refit failures are reported separately. A successful candidate using a different training sample or weights indicates a programming error. The frozen records are experimental and Python-only.

## Sources and synthetic acceptance

Arps (1945), *Analysis of Decline Curves*, Transactions of the AIME 160, 228–247, describes the rate-time model and its exponential, hyperbolic and harmonic forms. Duong's rate equation and the anchor adjustment are described in the [Duong model specification](duong.md). The release split, RMSE order and tie margin are Wellkit conventions. [Arps paper](https://doi.org/10.2118/945228-G)

Build and install the wheel outside the checkout and run `python -I evaluation/evaluate_rate_curves.py comparison` with the evaluator and [synthetic cases](cases/rate-curve-comparison.json) alongside it. Cases include order reversals relative to training, exposure and closure, strict release dates, prediction failure, refit isolation and an accepted local Arps solution. Run the evaluator with `all` after the public routes are assembled to cover the checks requiring both kernels.
