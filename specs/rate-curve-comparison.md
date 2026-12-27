# Decline curve comparison on reserved months

## Status and scope

`wellkit.decline.compare_monthly_rate_curves` fits declared decline curves on earlier months and reports each one's errors on later months. It is stable in Python and through `wellkit.call` with `ArpsRateCandidate` and `DeclineRateCandidate`. It returns errors and does not rank curves or choose one. One test period is a single trial. It does not estimate general forecast skill or parameter uncertainty.

## Inputs and release boundaries

Supply first-of-month dates `history_start < test_start < test_stop`, monthly reports and at least one candidate with a unique nonempty label. An `ArpsRateCandidate` takes `RateTimeOptions` on rates or [`TransformedRateOptions`](transformed-monthly-rate.md) on transformed rates, with `b` or `b_bounds` as in [`fit_monthly_rate_window`](historical-rate-window.md#public-form). Requested fixed `b = 0` denotes exponential, fixed `b = 1` harmonic, and other Arps requests hyperbolic. A `DeclineRateCandidate` takes [Duong, SEPD or PLE fit options](non-arps-rate-fits.md) and its family is `duong`, `sepd` or `ple`. The list of unrequested families reflects all six supported names.

Every candidate is fitted with `cutoff = test_start` and the same `start` and `weights`, so all see the same history months, releases, ages, active rates and weights. `weights` are (month, weight) pairs, one per usable month from `start`, and apply to the fits. The fits use only months before `test_start` and report versions available by that date, inclusively. The test months run from `test_start` up to but excluding `test_stop` and use versions available by `test_stop`, inclusively. No test value reaches a fit. A complete report released 30 days after month-end leaves the last month at each boundary missing if it is still unreleased. Later versions and months at or beyond `test_stop` cannot change the comparison. An optional `as_of`, on or after `test_stop`, replaces both release limits. Then the fits can use versions released after `test_start`, and the errors are not those of a forecast made on that date. The caller must choose bounds, origin, scales and grid without consulting the test months. The API cannot detect choices informed by later observations.

## Errors

Predict instantaneous rate at the calendar midpoint in fractional days. Score complete measured rates, including zero volume with positive exposure. List but exclude closures, missing or partial reports, months without volume or exposure, and zeros without exposure. A partial zero is listed as incomplete coverage. Every curve uses the same usable test months. `test_rows` lists each month with its observed rate, release, age in days from `history_start` and exclusion, and `history_rows` does the same for the history.

For predicted minus observed active rates $d_i$ in bbl/d and test weights $w_i$,

```text
rmse = sqrt(sum(w*d^2)/sum(w))
mae = sum(w*abs(d))/sum(w)
mean_error = sum(w*d)/sum(w)
```

Wellkit defines `rmse`, `mae` and `mean_error` by these formulas, the usual root mean square error, mean absolute error and mean error. `test_weights` are (month, weight) pairs with finite weights of 0 or more, exactly one for each usable test month and at least one above 0; `None` gives every usable test month weight 1. A zero weight keeps the month's prediction and leaves it out of the errors and of `test_months`.

Zero rates need no special rule, since nothing is divided by an observed value. With one test month, `rmse` and `mae` equal its absolute difference and `mean_error` equals the difference. With no usable test month `errors` is empty. One month says little about a curve, so read `months` with every value. Use six to twelve when available. Under independent normal errors the approximate relative standard error of RMSE is $1/\sqrt{2n}$ for $n$ months: 41% at three, 29% at six and 20% at twelve. Serially dependent rates need not have that precision.

A hand-worked case checks the measures. A constant 100 bbl/d history with the decline held near zero predicts 100 bbl/d. Observed test rates of 90, 110 and 100 bbl/d give differences of 10, −10 and 0, so `rmse` is $\sqrt{200/3}$, `mae` 20/3 and `mean_error` 0 bbl/d. With weights 3, 1 and 0 they are 10, 10 and 5 bbl/d.

## Failures

Outcomes keep the request order, and a failed candidate gets no predictions or errors. An individual `insufficient_data`, `fit_failed`, `numeric_range` or `invalid_origin` fit remains visible with its stage, code, message and canonical JSON context. A free-b fit that rests on a bound or cannot be identified has no model: the outcome keeps the fit and its failure code is the fit status, `bound_limited` or `b_unidentified`. Any rejected, negative or nonfinite test prediction gives `prediction_out_of_range` with the affected months. Bad requests and missing dependencies raise for the whole call. A successful candidate using a different history sample or weights indicates a programming error.

A declared `b` on transformed rates can give a curve far below the history rates; the fit reports it in `diagnostics`, as described in the [transformed fit contract](transformed-monthly-rate.md). Read the fits beside the errors.

Duong, SEPD and PLE return their fitted curve even when the parameter estimate
has a warning. The comparison keeps the warning in the fit and evaluates the
curve on the same test months.

## Sources and synthetic acceptance

Arps (1945), *Analysis of Decline Curves*, Transactions of the AIME 160, 228–247, describes the rate-time model and its exponential, hyperbolic and harmonic forms. Duong's rate equation and the anchor adjustment are described in the [Duong model specification](duong.md). The release split and the weighting are Wellkit conventions. [Arps paper](https://doi.org/10.2118/945228-G)

Build and install the wheel outside the checkout and run `python -I evaluation/evaluate_rate_curves.py comparison` with the evaluator and [synthetic cases](cases/rate-curve-comparison.json) alongside it. Cases include exposure and closure, strict release dates, prediction failure, isolation of the fits from the test months and an accepted local Arps solution. Run the evaluator with `all` after the public routes are assembled to cover the checks requiring both kernels.
