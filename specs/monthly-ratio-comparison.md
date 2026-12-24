# Monthly ratio fit comparison on reserved months

## Scope and inputs

`wellkit.ratio_fit.compare_monthly_ratio_fits` fits declared monthly ratio candidates on earlier months and reports each one's errors on later months. It is stable in Python and through `wellkit.call`. It returns errors and does not rank candidates or choose one.

Supply the ratio kind, one `MonthlyReport` series per phase, their common gas reporting basis, and the opening primary balance when needed. Report liquid volumes in STB and gas volumes in scf. The [monthly ratio fit specification](monthly-ratio-fit.md) defines the source and units of each ratio, its calendar and primary-volume midpoint coordinates, and the linear and power equations. Each candidate is fitted by `fit_monthly_ratio` on the whole history, with zero ratios included.

Supply first-of-month dates `history_start < test_start < test_stop`. History months run from `history_start` up to but excluding `test_start` and use the latest reports released by `test_start`, inclusively. Test months run from `test_start` up to but excluding `test_stop` and use the latest reports released by `test_stop`, inclusively. An optional `as_of`, on or after `test_stop`, replaces both release limits. Then the fits can use versions released after `test_start`. Each phase selects releases independently. Reports outside these month and release boundaries contribute no volume, so no test volume reaches a fit. Declare at least one `RatioCandidate` with a unique nonempty label, a domain and a method. Choose candidates without consulting test observations.

## Months

The result lists every month of both periods in `history_rows` and `test_rows`, with release dates, usable full-month volumes, observed ratios and exclusions. Missing active days do not exclude a report. Each phase needs a complete volume. A missing or partial associated report excludes the month's ratio. A zero primary volume makes the ratio undefined, even when the associated volume is missing, and the month is not tested. A zero associated volume with positive primary volume is a valid ratio and is tested. A power fit fails if its history includes a zero ratio.

An unknown history primary volume raises `ratio_coverage`. The opening and history primary volumes set the cumulative origin for test predictions. A missing or partial primary month in the test period excludes the month and leaves later cumulative coordinates unknown. If any candidate uses the cumulative axis, those later months are excluded for every candidate. All candidates therefore share the same test months.

## Errors

Apply each fit at the midpoint of each test month. Associated volume is predicted **conditional on primary**: the measured primary volume of the test month enters both the cumulative coordinate and the predicted volume. Multiply the predicted ratio by the primary volume for GOR and WOR, and divide that product by one million for CGR and WGR, whose ratios are in STB per MMscf. The [monthly multiphase specification](multiphase-monthly.md) gives the volume identities. The errors therefore exclude the error of a primary-volume forecast.

For predicted minus observed values $d_i$ and test weights $w_i$,

```text
rmse = sqrt(sum(w*d^2)/sum(w))
mae = sum(w*abs(d))/sum(w)
mean_error = sum(w*d)/sum(w)
```

A positive `mean_error` means the candidate predicts more than was observed. `test_weights` are (month, weight) pairs with finite weights of 0 or more, exactly one for each usable test month and at least one above 0. `None` gives every usable test month weight 1. A zero weight keeps the month's prediction and leaves it out of the errors and of the candidate's `test_months`. The weights apply to errors only, never to the fits.

Each fitted candidate has two `ErrorMeasures`: `associated_volume`, in scf for GOR and STB otherwise, and `ratio`, in the ratio kind's unit. With one test month, `rmse` and `mae` equal its absolute difference and `mean_error` equals the difference. One month says little about a model, so read `months` with every value. Under independent normal errors the approximate relative standard error of RMSE is $1/\sqrt{2n}$ for $n$ months: 41% at three, 29% at six and 20% at twelve. The measures involve no division by an observed value, so zero volumes need no special rule. With no usable test month the candidates keep `errors` empty and the rows show why.

## Failures

Outcomes keep the request order. A fit that fails has no fit, predictions or errors. A fit that cannot predict every usable test month keeps the fit and has no predictions or errors; its `ComparisonFailure` lists the months. A failed candidate never receives a number and does not affect the others. The whole call raises for a bad request or bad history.

One test period is one trial and does not guarantee future accuracy. The errors give no estimate of parameter uncertainty.

## Evidence

Wellkit defines the split, the conditional prediction and the weighting. Wellkit defines `rmse`, `mae` and `mean_error` by the formulas above, the usual root mean square error, mean absolute error and mean error, and checks them by the following hand-worked case. A history with water at 0.2 times oil in every month gives the linear fit a constant WOR of 0.2. Three test months with oil of 100, 200 and 400 STB and water of 10, 50 and 80 STB give predicted water of 20, 40 and 80 STB, so the volume differences are 10, −10 and 0 STB and the ratio differences 0.1, −0.05 and 0. The volume `rmse` is $\sqrt{200/3}$ STB, `mae` 20/3 STB and `mean_error` 0 STB. With weights 1, 1 and 2 they are $\sqrt{50}$, 5 and 0 STB.

The [synthetic case](cases/monthly-ratio-comparison.json) computes WOR from a closed-form affine function of cumulative oil. Fit twenty-four months and test six. The cumulative linear candidate has associated-volume RMSE below `1e-9` STB, below that of the calendar candidate. Later report versions leave the comparison unchanged, and a revision available at `test_start` changes the fitted model. Run `evaluation/evaluate_ratio_comparison.py` with the installed wheel outside the checkout.
