# Duong fit to measured monthly active rates

This page describes the legacy preview API. The library now supports bounded
Duong rate fits through `wellkit.decline.fit_rate_time` and
`wellkit.decline.fit_monthly_rate_window` with `DuongFitOptions`.
In the library comparison, pass those options through `DeclineRateCandidate`.
See the [stable fit specification](../../specs/non-arps-rate-fits.md).

## Status and scope

`wellkit_preview.decline.fit_monthly_rate_duong` (it takes `start`, `stop` and `weights` as the [rate fit](../../specs/historical-rate-window.md#public-form)) estimates the anchored parameters of the [Duong rate model](../../specs/duong.md) with zero additive rate. The fit uses measured rates and does not require cumulative production. The model can rise before its peak. The caller chooses the origin, anchor and fitting window.

## Inputs and sample

Supply monthly reports, first-of-month `history_start` and `cutoff`, and `DuongRateOptions`. Origin and anchor are calendar dates with origin strictly earlier than anchor. All three bound pairs are finite and strictly increasing. The lower bound for the instantaneous anchor rate is positive in bbl/d. The lower bounds for the daily-convention parameters `a` and `m` exceed zero and one respectively.

The public function takes `start`, `stop` and `weights`, and the reserved-month comparison fits through it. [Historical rate window selection and weighting](../../specs/historical-rate-window.md) also describes `last_n`, `half_life_months` and `base_weight` of the solver. The latest version released by the inclusive cutoff supplies each month. Monthly active rate is measured volume in bbl divided by active days. The sample excludes measured zeros and incomplete or unobserved months. At least four positive rates and at least `last_n` if supplied are needed. Retained ages and effective weights are recorded from the history start and normalized to sum to the sample size, respectively.

The model is evaluated at the calendar midpoint in fractional days from the declared origin, including positive ages before the anchor. A midpoint rate approximates the monthly mean. The discrepancy depends on the curve over the month and the distribution of producing days.

## Objective and convergence screen

For dimensionless age `u = age / (1 day)` and anchor age `u_A`, the model and loss are

```text
q(u) = q_A (u/u_A)^(-m) exp[a/(1-m) (u^(1-m) - u_A^(1-m))]
e_i = q(u_i) - observed_i
J = sum_i w_i L(e_i)
L(e) = e^2                                  ordinary
L(e) = 2 s^2 (sqrt(1 + (e/s)^2) - 1)          soft_l1
```

Supply a finite positive `loss_scale_bbl_day` only for `soft_l1`. The default `max_nfev` is 500. Start records accept TRF or dogbox and physical parameters in order `(q_anchor_bbl_day, a, m)`. Each start may override the evaluation budget. A start without initial parameters uses the lowest loss on a bounded profile grid of 17 log-spaced `a` values and nine values log-spaced in `m - 1`. Each shape profiles the anchor rate by bounded weighted least squares for ordinary loss or by bisecting the monotone loss derivative for soft-L1.

The solver tolerance is `tau = 1e-11`. After a finite solver success, check the profile grid and TRF solves of up to 100 evaluations from both the successful candidate and the grid point. Let `J0 = sum_i w_i L(observed_i)`. A finite reference rejects the candidate if its loss improves J by more than `sqrt(tau) J + 10 tau J0`. An unavailable check contributes no rejection. Each attempt records the objective, acceptance, solver information, contacts, reference objectives and margin. A reference never replaces a candidate. The first accepted result ends the request. Only caller-declared alternatives run after failure.

This finite screen can miss local solutions. A comparison with another primary start can expose a materially different answer. The daily parameters `a` and `m` are correlated. Bound contacts use the historical fit tolerance, with anchor rate scaled by the smaller of the largest measured rate and the rate upper bound. An empty contact list can occur when a solver stops inside a bound. Parameter uncertainty and forecast uncertainty are unquantified.

## Results and rejections

The frozen Python-only fit includes the model, window and exclusions, retained releases and observations, applied options, loss in (bbl/d)², weighted RMSE and weighted signed mean error in bbl/d. A positive signed error means overprediction.

`invalid_options` covers the bounds, dates, methods, scale and start controls. The history and weight inputs retain their existing error codes. `invalid_origin` identifies a retained midpoint at or before the origin. `insufficient_data` describes an undersized sample. Both errors report the window audit. `fit_failed` adds the attempts and effective weights. `nonpositive_rate` identifies a broken retained sample. `numeric_range` covers representability and `missing_dependency` covers runtime fitting dependencies.

## Sources and synthetic acceptance

Duong (2011), *Rate-Decline Analysis for Fracture-Dominated Shale Reservoirs*, SPE Reservoir Evaluation & Engineering 14(3), 377–387, equation 5 and appendix A (A-9). The [Duong model specification](../../specs/duong.md) derives the anchor normalization. The midpoint approximation, loss and finite screen are Wellkit choices. [Paper](https://doi.org/10.2118/137748-PA)

The [reference cases](../../specs/cases/duong-rate-fit.json) cover independent synthetic rates, late windows, bounds and failures. Build and install the wheel outside the checkout and run `python -I preview/evaluation/evaluate_duong_rate_fit.py` from the checkout. The evaluator checks curve values, parameters and rate errors with the tolerances declared for those cases. These tolerances apply to the synthetic cases.

`wellkit_preview.decline.compare_monthly_rate_curves` is the comparison on reserved months of
Wellkit with `DuongRateCandidate` beside `ArpsRateCandidate`; see the
[comparison specification](../../specs/rate-curve-comparison.md) and the
[example](../examples/duong_rate_fit.py).
