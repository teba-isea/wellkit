# Monthly ratio fit comparison on reserved months

## Scope and inputs

`wellkit.ratio_fit.compare_monthly_ratio_fits` compares declared monthly ratio candidates. The Python API is experimental. Supply the ratio kind, one `MonthlyReport` series per phase, their common gas reporting basis, and the opening primary balance when needed. Report liquid volumes in STB and gas volumes in scf. The [monthly ratio fit specification](monthly-ratio-fit.md) defines the source and units of each ratio, its calendar and primary-volume midpoint coordinates, and the linear and power equations.

Supply ordered first-of-month dates `history_start`, `holdout_start` and `cutoff`. Training months precede `holdout_start` and use the latest reports released by `holdout_start`, inclusively. Reserved months start at `holdout_start`, end before `cutoff`, and use the latest reports released by `cutoff`, inclusively. Each phase selects releases independently. Reports outside these month and release boundaries contribute no volume. Declare at least two `RatioCandidate` records with distinct nonempty labels, a domain and a method. Choose these without consulting reserved observations.

## Common observations

The comparison lists all months in both periods, with selected release dates, usable full-month volumes, observed ratios and exclusions. Missing active days do not exclude a report. Each phase needs a complete volume. A missing or partial associated report excludes its ratio. A zero primary volume makes the ratio undefined, even when the associated volume is missing. A zero associated volume with positive primary is a valid ratio. A power fit fails if its common training sample includes a zero ratio.

An unknown training primary volume raises `ratio_coverage`. The opening and training primary volumes set the cumulative origin for reserved predictions. In the reserved period, a missing or partial primary month excludes the month and leaves later cumulative coordinates unknown. If any declared candidate uses the cumulative axis, the comparison excludes those later months for every candidate. Time-only comparisons can still score complete later pairs.

## Scoring and order

Apply each fit at the midpoint of each scored month. Associated volume is predicted **conditional on primary**. Use the measured primary volume in each reserved month, including for the cumulative coordinate. Multiply the predicted ratio by the observed primary volume for GOR and WOR. Divide that product by one million for CGR and WGR because their ratios are in STB per MMscf. The [monthly multiphase specification](multiphase-monthly.md) gives the volume identities.

The root mean square error (RMSE) is the square root of the mean of squared predicted-minus-observed differences. Compute it separately for the ratio and associated volume, with equal weight per scored month. Volume RMSE uses the associated phase's input unit. Ratio RMSE uses the ratio kind's unit. Only volume RMSE determines rank. Apply the [decline curve comparison convention](rate-curve-comparison.md) for shared ranks, with training RMS associated volume in place of training RMS rate.

Return all candidates in input order. Fit or prediction failures retain the stage, code, and message. A prediction failure retains the fit and drops the candidate's entire evaluation. With fewer than three scored months, return available predictions with no RMSE or ranks. With fewer than two successful evaluations, return available RMSE values with no ranks. The comparison reports rank and leaves the choice to the caller.

One reserved period is one trial and does not guarantee future accuracy. Actual primary volumes mean the comparison does not measure errors in a primary-volume forecast. The ranking gives no estimate of parameter uncertainty.

## Synthetic acceptance

The [synthetic case](cases/monthly-ratio-comparison.json) computes WOR from a closed-form affine function of cumulative oil. Fit twenty-four months and score six. The cumulative linear candidate ranks first with associated-volume RMSE below `1e-9` STB. Two reserved months give no rank. Later report versions leave the comparison unchanged, and a revision available at the training cutoff changes the fitted model. Run `evaluation/evaluate_ratio_comparison.py` with the installed wheel outside the checkout.
