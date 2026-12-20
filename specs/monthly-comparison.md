# Comparison of monthly oil forecasts

## Scope

`production.compare_monthly(history, model, *, as_of, months, start=None)`
allows separating two questions. How much does the forecast change when matching
the last measured volume? How much does it change when extending the average
rate of that month without decline? The operation is explicit. The user chooses
the model and keeps the three results. The contract covers calculation and
calendar. The convenience of each scenario requires out-of-sample validation.

## Data and calendar

The same windows and rejections as in
[monthly forecasting](../docs/python-api/production.md) apply. Each
`decline.MonthlyVolume` carries the first day of a month and its total surface
oil in bbl. The history may arrive unordered. The fit uses positive complete
months from `start`, if given, through the close `as_of`, inclusive. Gaps keep
their calendar days. A record close after the last datum leaves an interval
without observations.

[Exponential](arps-monthly.md),
[WeightedExponential](monthly-forecast-methods.md#arps-exponencial-ponderado-por-recencia),
[Hyperbolic](arps-general-fit.md) or [experimental FreeB](arps-free-b.md) is
specified. The least-squares fit on volumes is performed once.
The last month used M is the latest date within the window, even when the
history includes measurements after the cutoff. The user must check which data
and revisions were known at that time.

## Calculation and outputs

The immutable record `MonthlyComparison` keeps the original `MonthlyForecast`
in `fitted`, including the cutoff row and its diagnostics.
Let V be the volume of `last_observed`, L the calendar days of M and F the
integral of the fitted curve over M. The three diagnostic quantities are:

```text
last_fitted_bbl   = F
last_residual_bbl = V − F
scale_factor      = V / F
```

A positive residual indicates that the fit stayed below the measured volume.
It is a residual on the sample used for fitting. The factor is dimensionless.

For each future month j with Lⱼ days, integration runs from the start of the
month to the start of the next, with upper endpoint excluded. The `rows` tuple
contains `months` `MonthlyComparisonRow` records with `month_end`
and three incremental surface volumes in bbl. If `months=0`, diagnostics are kept
and the tuple is empty.

```text
fitted_bbl      = Fⱼ = ∫ⱼ q(t) dt
rescaled_bbl    = (V / F) Fⱼ
persistence_bbl = (V / L) Lⱼ
```

The second equality follows from linearity in Arps amplitude.
[Rescaling by monthly integral](anchoring.md) is used to obtain a curve that
integrates to 1 bbl in M. Its future integral is multiplied by V at the end to
avoid rounding a very small measurement to a null daily rate. For b > 0 the
translation to the start of M keeps the local decline D₀/(1 + b D₀ t), with t in
days. In persistence, an average calendar daily rate in bbl/d is extended.
An instantaneous closing rate may differ. If D = 0, rescaling coincides
algebraically with persistence, even when the fit underestimates a growing
history.

A month with downtime or operational changes may dominate the two alternatives.
Reviewing the datum and its age is advisable. The three trajectories have no
assigned probabilities. Their separation does not quantify predictive
uncertainty.

## Rejections

In `compare_monthly`, errors are reported through `wellkit.WellkitError` and
affect the whole comparison. The [fit and calendar codes](../docs/python-api/decline.md#monthly-rejection-codes)
are kept, including `measured_zero` and `partial_month` inside the window.
The fitted volume F, the factor and the three volumes of each row must be finite
and strictly positive. Otherwise `numeric_range` is returned.
Normalization is also validated with zero horizon. The original forecast may
remain computable separately.

## Persistence when the fit is rejected

`production.compare_monthly_or_persistence` accepts the same arguments.
If the fit and the three projections are valid it returns the same
`MonthlyComparison`. If the fitter rejects a valid window with at least one
observation, it returns `PersistenceOnly` for review. It does not try another
model or change the window. This distinction keeps a reference while processing
several wells without attributing to the fit a volume computed by another method.

`fit_error_code` preserves the [fit reason](../docs/python-api/decline.md#monthly-rejection-codes),
for example `measured_zero`, `insufficient_data`, a search limit, insufficient
identification or `numeric_range` from the fit.
`review_required` is always true. `last_observed` is the latest complete record
within the window and `as_of` is the requested close.
`months_since_last_observation` counts calendar months between M and the cutoff,
even across a year change. It is zero if M is the cutoff month.

Each `PersistenceRow` in `rows` contains only `month_end` and
`persistence_bbl`. The previous equation is kept, with `volume_unit="bbl"` and
`volume_basis="surface"`. Rows begin the month after the cutoff.
Gaps are not filled. A measured zero in M gives exactly zero in all months. It
may reflect a temporary interruption. The reference requires reviewing operations
before use. With zero horizon, reason and date are kept, with empty `rows`.

A window without observations, invalid inputs or parameters and calendar errors
still produce `WellkitError`. The same happens if projection or rescaling of an
already fitted curve fails, or if persistence exceeds numeric range. Error
provenance matters, even if two stages use the same code. These return rules are
Wellkit decisions. Persistence does not estimate flow regime or its uncertainty.

## Analytic controls

[JSON cases](cases/monthly-comparison.json) · [Public tests](../tests/test_monthly_comparison.py)

In `persistence_cases`, the [partial-result controls](../tests/test_monthly_persistence.py)
use exact day ratios. December with 310 bbl gives 10 bbl/d.
After a January without data, leap February gives 290 bbl and March 310 bbl.
A last measured month with zero keeps that zero. Relative tolerance 10⁻¹² is
applied to volumes, with zero absolute tolerance.

In `cases`, each expected row gives close, fit, rescaled and persistence, in that
order.

1. August, October and December 2023 last 31 days and their starts are 61 days
   apart. For an exponential the predicted integrals are C(1,r,r²)
   with r = exp(−61D). For observations (405,180,120) bbl, C is eliminated by
   projection. Minimizing squared error is equivalent to maximizing
   (405 + 180r + 120r²)² / (1 + r² + r⁴). The sign of the derivative is that of
   180 − 165r − 690r³ − 180r⁴. The polynomial decreases for r ≥ 0 and vanishes
   at 1/2. Thus D = ln(2)/61 day⁻¹, C = 400 bbl, F = 100 bbl and V/F = 1,2.
   From 1 December, for an interval starting at a days and lasting n days,
   Fⱼ = 100 × 2^(−a/61) × (1 − 2^(−n/61))/(1 − 2^(−31/61)).
   February, March and April 2024 use (62,29), (91,31) and (122,30).
   Reference values were computed with 55 decimal digits.
2. For (310,620,930) bbl in the same months, the closest admissible projection
   is constant, with 620 bbl per 31-day month. Every decreasing sequence has
   non-positive covariance with those growing data.
   The 10 bbl/d case checks zero horizon.
3. In the underflow case the first totals come from
   q(t) = 100 exp(−0,5t) on days [0,31) and [31,60). In January 2026 the
   synthetic measured value is 10⁻²⁰⁰ bbl. The fit gives an integral rounded to
   zero there. Division rejection is checked even without future rows.
4. If F remains representable but V is one or twelve multiples of the smallest
   positive binary64, the result after rounding V is compared with the exact
   ratio of exponential integrals for April or May and March. This arithmetic
   control does not represent physical field volumes.
5. For q(t) = 10¹⁰⁰ exp(−0,5t) from January 2024, by the start of April 2028
   1552 days have elapsed. The fitted curve integral is representable by
   combining amplitude with decay before rounding. The curve rescaled to 1 bbl
   in the last fit month loses its April integral through underflow. The
   comparison preserves the case rejection by requiring a positive unit integral.

The relative tolerance 10⁻⁷ in the first case covers the resolution of the
minimum with nonzero residual. Near the optimum the change in sum of squares is
second order, and subtracting V − F amplifies the relative error in F by a
factor of five. 10⁻¹² is used for constant controls and persistence, and
2 × 10⁻¹⁰ for analytic integrals without noise of the other models. Absolute
tolerance is zero in the JSON. Dates, codes, row count and original values are
compared exactly. These tolerances describe only arithmetic in the test cases.

## Sources and decisions

- J. J. Arps (1945), [Analysis of Decline Curves](https://doi.org/10.2118/945228-G),
  [p. 234, eqs. 2–4](https://blasingame.engr.tamu.edu/z_WPA/z_WPA_%28Generic%29/WPA_Various_Tech_Papers_%28Prod_Data_Anl%29/SPE_00000_Arps_Decline_Curve_Analysis.pdf#page=7)
  and [p. 239, eqs. 10–15](https://blasingame.engr.tamu.edu/z_WPA/z_WPA_%28Generic%29/WPA_Various_Tech_Papers_%28Prod_Data_Anl%29/SPE_00000_Arps_Decline_Curve_Analysis.pdf#page=12).
  Here D is nominal per day, equivalent to 1/a₀ in the rate expression.
- R. J. Hyndman and G. Athanasopoulos (2021), *Forecasting: Principles and
  Practice*, 3rd ed., [3.1, calendar](https://otexts.com/fpptr/transformations.html)
  and [5.2, naive method](https://otexts.com/fpptr/simple-methods.html).
  Wellkit applies persistence to the average calendar daily rate. Choosing M,
  rescaling and joint presentation are project decisions.
