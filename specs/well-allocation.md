# Well tests against monthly volumes

## Status and scope

Stable. `wellkit.well_allocation` answers three questions for wells that are tested one at a time and whose oil is booked by month: what volume the tests imply, how that compares with the booked volume, and how a measured total of a month would be shared. Neither the test-implied nor the booked volume is taken as the truth.

**If the booked volumes were themselves allocated from the tests, their agreement with the tests proves nothing.**

Units: rates in stb/d, volumes in stb, producing time in days. `patterns.allocate_monthly` is something else: it splits a completion volume between flood patterns by declared fractions.

## Test-implied volume

Inputs: `TestRate(well, date, rate_stb_day, relative_error)` and `ProducingTime(well, month, days)`. A month is given as its first day. `relative_error` is one relative standard error of the test rate as a fraction from 0 to 1 (5 % is 0.05), or `None`.

Each calendar day of the month gets a rate from the tests of the well:

- `between_tests="previous"`: the last test on or before the day.
- `between_tests="linear"`: a straight line in time between the tests on either side; the last test is held after it.

No default exists for `between_tests` or `maximum_test_age_days`. A day needs a test on or before it. Its age is the number of days to the nearest test that sets its rate, and it must not exceed `maximum_test_age_days`.

```text
V = t / N * sum over days d of q_d            t producing days, N calendar days
U = t / N * sqrt( sum over tests k of (w_k q_k e_k)^2 )
```

`w_k` is the number of days, or fractions of days, that rest on test `k`, and `e_k` its relative standard error. `U` is `None` when a used test has no error. It takes the test errors as independent and contains nothing for the change of rate between tests or for the uncertainty of the producing days. It is therefore a lower bound of the uncertainty of the monthly volume. Which days of the month the well was off is unknown, so `t / N` assumes they are spread evenly. Producing days are declared and never inferred.

## Sharing a total

Sadri (2.4.3, Eqs. 2.1 to 2.5) gives both rules. The second is taken there from Energy Institute (2012), HM 96, which was not opened. API MPMS 20.1 was not opened.

```text
proportional:     Q_k = Q * B_k / sum(B)
by_uncertainty:   I = Q - sum(B),  Q_k = B_k + U_k^2 / sum(U^2) * I
```

`B_k` is the theoretical volume, `U_k` its absolute uncertainty, `Q` the measured total of one month. The second rule is the weighted least squares solution with the one constraint `sum(Q_k) = Q`. Equal relative errors do not reduce it to the first: with `B = (100, 300)`, `U = (10, 30)` and `Q = 440` the rules give `(110, 330)` and `(104, 336)`.

The shares are computed in exact rational arithmetic and rounded once on output. A negative allocated volume, which the second rule can give, is refused and never clipped. With all uncertainties zero the second rule accepts only a zero imbalance. `factor` is `Q / sum(B)` for both methods; `share` is `Q_k / Q`.

## Comparison

`compare_with_reported` gives one row for each theoretical volume: `difference_stb` is reported less theoretical, `ratio` is reported over theoretical, and `within_error` is `|difference| <= coverage_factor * U`. All are `None` without a reported volume; `ratio` is `None` at a theoretical zero and `within_error` without `U`. Reported rows with no theoretical volume are not listed. Because `U` is a lower bound, `within_error=False` alone does not show that either number is wrong.

## Rejections

`theoretical_volumes` returns one `TheoreticalVolume` per well and month asked. A well or month it cannot answer has `volume_stb` None, a `status` and a `reason`: `no_prior_test` (a day of the month before the first test), `stale_test` (a day beyond `maximum_test_age_days`) or `conflicting_tests` (two different tests of the well on one date; an exactly repeated one counts once). `compare_with_reported` carries the status on. `allocate_total` refuses a month with such a row, `incomplete_volumes`: sharing the total among the others would give them the production of the well left out.

`test_rates` makes the rates from `pumped_test.PumpedWellTest` records, one `TestRateRow` each: `ok`, `test_not_valid`, `missing_value` or `invalid_value`. `quantity` (`oil`, `liquid_without_diluent`, `liquid_with_diluent`) is what the monthly volumes count.

| Code | Field | Condition |
| --- | --- | --- |
| `invalid_observation` | the input | Not an iterable of the record, or an empty well name |
| `insufficient_data` | the input | Empty input |
| `date_required` | the input | Not a `date` without time |
| `invalid_month` | the input | A month that is not its first day |
| `duplicate_month` | the input | A well and month repeated |
| `invalid_value` | the value | Negative, not finite, boolean or not a number; `coverage_factor` must be positive |
| `invalid_option` | the option | Unknown `between_tests` or `method`; bad age |
| `days_above_calendar` | `times` | More days than the month has |
| `month_mismatch` | `volumes` | A total shared over two months |
| `missing_uncertainty` | `volumes` | `by_uncertainty` without `uncertainty_stb` |
| `zero_uncertainty` | `volumes` | All uncertainties zero and an imbalance |
| `zero_theoretical_total` | `volumes` | `proportional` with every volume zero |
| `negative_allocation` | `total_stb` | An allocated volume below zero |
| `numeric_range` | the result | Outside the floating-point range |

## Cases and acceptance

[The cases](cases/well_allocation.json) are worked by hand. [The independent check](../evaluation/evaluate_well_allocation.py) compares volumes with a day by day sum and the sharing with the Lagrange solution on synthetic inputs. No measured case is used. Nothing is fitted.

## Sources

- M. Sadri, *Improving the economic recovery of oil and gas through data analysis and optimal flow measurement* (PhD thesis, Coventry University, 2020), section 2.4.3, [PDF](https://pure.coventry.ac.uk/ws/portalfiles/portal/37752675/Sadri_PhD.pdf). Opened.
