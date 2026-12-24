# Monthly effective production ratio fits

Every function of `wellkit.ratio_fit` is stable in Python and `wellkit.call`: derivation, fitting,
projection and the [comparison on reserved months](monthly-ratio-comparison.md).

## Sources and scope

The read-only 5K inventory identifies a ratio fit in pyResToolbox and phase yield calculation in Petbox. [Contract table](https://github.com/teba-isea/wellkit-lab/blob/a71c58ab207070c4b2ee0914b8d2e277baa70112/research/5k-contracts.csv) · [Research notes](https://github.com/teba-isea/wellkit-lab/blob/a71c58ab207070c4b2ee0914b8d2e277baa70112/research/5k.es.md)

* pyResToolbox DCA 3.10.3 fits caller-supplied pairs on time or cumulative production. Its linear model uses RANSAC in ratio space and its power law uses RANSAC in log-log space. It also offers exponential, logistic and automatic selection by ratio-space R². Delivery samples the ratio at forecast endpoints, multiplies it by primary rate, and estimates associated cumulative volume with mean endpoint ratios and analytic primary volume increments. Its frozen tests include exact synthetic curves, outliers, time and cumulative forecasts, concurrent ratios and exact cumulative proportionality for a constant. Wellkit uses the explicit coordinate and the two equations as references. Wellkit selects the coordinate from monthly records and uses deterministic least squares with equal month weights. [Fit source](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L1440-L1608) · [Delivery source](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L1671-L1704) · [Synthetic tests](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L664-L787) · [Outlier test](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L963-L975) · [Constant ratio test](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L1047-L1053)
* Petbox DCA 2.3.1 PLYield calculates the instantaneous yield with the anchored power law `c(t/t0)^m`, with two slopes and optional caps. It multiplies the primary rate by yield and integrates the product. The pinned tests exercise gas/oil and water attachment, caps and continuous closed-form checks. Its README also demonstrates fitting with an external optimizer. Wellkit uses a single anchored power-law segment as a model for an effective monthly ratio. Converting that ratio to volume requires only the primary interval volume. [Yield source](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/associated.py#L268-L449) · [Fulford 2018](https://doi.org/10.15530/urtec-2018-2903036) · [Yield tests](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L875-L946) · [Closed form tests](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L1150-L1210) · [README fit example](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/README.rst#L415-L502)

The implementation uses the published equations and Wellkit's own calendar, unit and fitting conventions. Runtime dependencies are NumPy and SciPy.

## Derive

Wellkit defines the pairing, midpoint coordinates and reporting conventions
for these effective ratios. The result inherits measurement uncertainty from
both volumes and the shared gas basis. Ratios are particularly sensitive to
small positive primary volumes. The method supplies no uncertainty interval.

`wellkit.ratio_fit.derive_monthly_ratios(kind, primary, associated, *, gas_basis, prior_primary_volume=0, allow_missing_associated=False, allow_zero_primary=False)` returns an immutable `RatioHistory` for one ratio. Use the same gas reporting conditions across all inputs and later delivery. `GasStandard` declares a single shared basis, as in [5N](multiphase-monthly.md). Gas volumes are always scf; no pressure or temperature conversion is performed. Oil and associated liquid inputs use complete `decline.MonthlyVolume`. Gas uses `multiphase.GasMonthlyVolume`. The records identify month and volume while the ratio kind declares the associated phase.

| Kind | Primary | Associated | Effective ratio |
| --- | --- | --- | --- |
| GOR | Oil, STB | Gas, scf | gas / oil in scf/STB |
| WOR | Oil, STB | Water, bbl | water / oil in bbl/bbl |
| CGR | Gas, scf | Condensate, bbl | 10⁶ × condensate / gas in bbl/MMscf |
| WGR | Gas, scf | Water, bbl | 10⁶ × water / gas in bbl/MMscf |

The primary series must cover consecutive first-of-month dates. By default, the associated series must cover those same dates. Unsorted records are accepted. Duplicate, partial and extra records are rejected. Set `allow_missing_associated=True` to accept absent associated reports within the primary history, including an empty associated series. Each immutable `RatioObservation` in `history.observations` has `month`, `time_days`, `cumulative_primary` and `value`. Define the time origin as the first day of the first historical month. For month `m`, let `d_m` be its Gregorian day count and `V_m` its realized primary volume:

```text
time_days_m = (month_start_m - origin).days + d_m / 2
cumulative_primary_m = prior_primary_volume + sum(V_j for j < m) + V_m / 2
```

The cumulative origin is the caller's opening balance in primary volume units, default zero. Half the interval volume locates the effective observation in primary-volume space and assumes no intra-month production profile. Calendar time still advances during shut-ins. A 0/0 month is retained with `value=None` and excluded from fitting. Positive associated volume at zero primary volume raises an error by default. Set `allow_zero_primary=True` to retain the interval with `value=None`. An absent associated report also gives `value=None`. The full primary history still determines the time origin and cumulative coordinates. `history.exclusions` contains one immutable `RatioExclusion(month, reason)` for each undefined observation, in calendar order. Reasons are `missing_associated` for absent reports, `no_production` for paired zeros, and `zero_primary` for a positive associated volume at zero primary. A zero numerator with positive primary volume produces an exact zero ratio. Supply realized volumes with any availability already applied.

`closing_primary_volume` adds the opening balance and every primary interval
volume in STB for oil or scf for gas. It is a `Fraction` to preserve the exact
balance of the supplied values across JSON round trips. Use
`float(history.closing_primary_volume)` for a rounded floating-point value.
The `outside_window` and `zero_ratio` exclusion reasons belong to the fit.

## Fit

`fit_monthly_ratio(history, *, domain, method, start=None, stop=None, exclude_zero_ratios=False)` returns an immutable `RatioFit`. Select `domain="time"` (days) or `"cumulative"` (STB or scf) and `method="power"` or `"linear"` for each ratio. The reference `x_ref` is the largest fitted coordinate, in the same units as `x`.

| Method | Equation | Equal-weight least-squares objective |
| --- | --- | --- |
| Power | `R = exp(intercept + slope × log(x / x_ref))` | sum of squared log-ratio residuals |
| Linear | `R = intercept + slope × (x / x_ref - 1)` | sum of squared ratio residuals |

Use `start` and `stop` to select a first-of-month window. The start is inclusive and the stop is exclusive. Omitted bounds leave that side open. The window changes the regression sample. The calendar origin and closing cumulative balance come from the full supplied history.

Power requires positive coordinates and strictly positive observed ratios. A linear fit accepts zero ratios as input and can still fail if its fitted ratios are negative. Set `exclude_zero_ratios=True` to omit measured zeros inside the window. Require at least three usable months and effective rank two with relative singular-value cutoff 10⁻¹² on the intercept and transformed coordinate columns. A flat response is valid for an identifiable design. A tiny negative linear prediction caused by cancellation, within 32 binary64 epsilons times the larger absolute term, is set to zero. Other negative predictions, fit or projection, are outside the physical domain. Ratios have no assumed upper cap. Exceeding binary64 range or losing a positive derived or projected ratio to underflow is an error.

`RatioFit` records `kind`, `gas_basis`, `domain`, `method`, `origin`, `through`, `reference`, `intercept`, `slope` and `closing_primary_volume`, the `Fraction` of the history it came from. `coordinate_unit` (`days`, `STB` or `scf`) is the unit of `reference`, `coordinate_min` and `coordinate_max`, and `ratio_unit` (`scf/STB`, `bbl/bbl` or `bbl/MMscf`) that of the ratios. Diagnostics include `fit_months`, `skipped_months`, `coordinate_min`, `coordinate_max`, `rank`, `condition_number`, `residuals` (observed minus fitted in ratio units, aligned with fit months), and `rmse` in ratio units. `fit.exclusions` lists all skipped months in calendar order. Undefined observations keep their derivation reason, including outside the window. Defined observations outside the window have reason `outside_window`. In-window zeros omitted on request have reason `zero_ratio`. Linear intercept and slope are in ratio units. The power intercept is the natural log of the numerical ratio at the reference in the declared units, and its exponent is dimensionless.

A history built by hand must look like a derived one: consecutive months, a
valid gas basis and finite nonnegative coordinates and ratios.

## Project

`project_monthly_ratios(fit, primary, *, gas_basis, extrapolate=False)` returns `ProjectedMonthlyRatios`, a `MonthlyRatios` schedule that also records `gas_basis` (`None` for WOR), `primary_volumes` as (month, volume) pairs for a cumulative fit (`None` for a time fit) and their `primary_volume_unit`. Use contiguous realized primary volume forecasts beginning the month immediately after the fitted history, including any trailing historical shut-in or month outside the fit window. Oil accepts the same primary inputs as `forecast_oil`; gas accepts `GasMonthlyVolume` records. The future cumulative axis starts from the closing historical balance (including the opening balance) and advances in the same units over the supplied future volumes. The calendar clock retains the historical origin. A zero-primary forecast month still has a ratio on its coordinate; 5N returns zero associated volumes for that month.

Projection beyond either endpoint of the fitted coordinate domain requires `extrapolate=True`. On authorization, evaluate the selected equation with its physical and numerical domain checks. Each returned schedule goes directly to its kind's 5N forecast argument and can be paired with a constant or another fitted schedule. Reuse the same primary forecast and gas basis for projection and delivery. Results are conditional scenarios with no confidence or prediction intervals. Monthly aggregation, choice of fitting window and equation, nonstationarity, measurement errors, future primary volumes and extrapolation all contribute uncertainty. Changing future volumes cannot change a fit obtained from the same historical input.

All domain and data errors are `WellkitError`. In addition to the date, primary and numeric codes of 5N, per-ratio data and controls use `invalid_associated`, `ratio_coverage`, `invalid_kind`, `zero_primary`, `invalid_history`, `invalid_domain`, `invalid_method`, `invalid_window` for equal or reversed bounds, `invalid_exclusion` for non-boolean options, `insufficient_history`, `invalid_fit`, `degenerate_fit`, `fit_failed`, `ratio_domain`, `gas_basis_mismatch`, `forecast_boundary`, `invalid_extrapolation`, and `extrapolation_required`. Invalid opening balances use `invalid_primary`.

## Evidence

Equal-weight least squares of $\ln R$ on $\ln x$, or of $R$ on $x$, is a
standard method. Anscombe's first data set (F. J. Anscombe, "Graphs in
statistical analysis", The American Statistician 27, 1973) checks it. The 1973
paper was **not opened**. The data and the line y = 3.00 + 0.500x are printed
in [Wikipedia](https://en.wikipedia.org/wiki/Anscombe%27s_quartet), and two
reprints give the same eleven pairs: the
[R datasets source](https://github.com/wch/r-source/blob/trunk/src/library/datasets/data/anscombe.R)
(whose documentation cites Tufte) and the
[seaborn-data file](https://github.com/mwaskom/seaborn-data/blob/master/anscombe.csv).
These are not production data. The tests use them as the ratio against
cumulative volume, linearly, and as $\ln R$ against $\ln N$ for the power law,
and compare with the printed 3.00 and 0.500 within their rounding.

Projection evaluates the fitted line, checked by hand. History of three months
from January 2023 has calendar midpoints at 15.5, 45 and 74.5 days. Water
ratios of 0.155, 0.450 and 0.745 lie on R = t/100. April has its midpoint at
31 + 28 + 31 + 15 = 105 days, so R = 1.05. For oil of 200 STB per month the
cumulative midpoints are 100, 300 and 500 STB; gas-oil ratios 200,000/N give a
power fit with slope -1, and April at 700 STB has R = 200,000/700 =
285.714 scf/STB.

Independent expectations run from [evaluation/evaluate_ratio_fit.py](../evaluation/evaluate_ratio_fit.py) against the installed wheel. The [window cases](cases/monthly-ratio-window.json) include a change of regime, a power-law interval after water-free months, and a noisy interval. Fit slopes use relative tolerance 10⁻¹⁰ and absolute tolerance 10⁻¹² in these cases.
