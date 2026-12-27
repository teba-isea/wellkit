# last-test-range

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

Contract 1, implemented as `wellkit.last_test`. It answers, for one pumped well: what is its liquid rate, net oil rate or pump intake pressure now, how wide is the doubt, when is the range wider than the user can accept, and how unusual is a new test. The central value is the last valid test. The range is learned from the user's own tests of many wells. It is a range for what a test would read, not for the true rate. It does not forecast a decline, does not reject data and does not say that a test should be run for economic reasons.

## Inputs

A test (`pumped_test.PumpedWellTest`) has a `date`, and optionally `speed_rpm`, `liquid_without_diluent_stb_day` and `oil_rate_stb_day` (stock-tank barrels per day; net oil excludes water and injected diluent) and `intake_pressure_psi` (gauge or absolute, the same in every test). Present numbers are finite and between 1e-9 and 1e9. `valid` (default true) is the user's acceptance of the test: a rejected one is not read, except as the new test to judge. Tests of one well are in date order; same-day tests keep the order given, and an exactly repeated row counts once. Speed is required to use a rate.

`learn_misses` takes a mapping from well name to its tests, the `quantity` (`liquid_without_diluent`, `oil` or `intake_pressure`) and `age_limits_days`: increasing whole days that the user chooses, with no default. The questions take the learned object, the `well` name, the date `as_of`, the current `speed_rpm` (required for rates) and the `level`, between 0 and 1.

## Rules

1. The expected value of a test is the earlier test brought to the new speed, `X_hat = X_j * N_i / N_j` for rates (displacement proportional to speed) and `X_hat = X_j` for intake pressure. Test `j` is the last valid one of an earlier date that has the quantity, and the speed for a rate.
2. The miss of a valid test `i` is `e_i = ln(X_i / X_hat)`. Its age is the days since test `j`. A test without a test `j`, or with an age above the last limit, gives no miss. A new test to judge (rule 6) may be valid or not.
3. Age classes: the first runs from 0 to the first limit, each next one from the previous limit plus one day to its own limit.
4. With the `n` misses of a class sorted, `k = floor((n + 1) * (1 - level) / 2)`. The range is from `X_hat * exp(e_(k))` to `X_hat * exp(e_(n+1-k))`, the k-th smallest and k-th largest miss.
5. A class gives a range only with `k >= 1`, at least 30 misses and at least 10 wells.
6. Surprise of a new test with miss `s`: `p = min(1, 2 * (min(#{e <= s}, #{e >= s}) + 1) / (n + 1))`. The test is outside the range exactly when `p <= 1 - level`.
7. Misses of the asked well dated after `as_of` are not used; when judging a new test, those dated on its day or later are not used either. So a test never judges itself, provided the well has the same name in both places.
8. The relative width of a class is `exp(e_(n+1-k)) - exp(e_(k))`. The range is too wide from the first day of the first class whose width is above `max_relative_width`, counted from the last valid test. If a class without range comes first, no day is given. If no day is given and the last valid test is older than the last age limit, the question is refused (`stale_test`).

## Classes, tables and readings without a ratio

A value or speed of 0 or below is left out and counted. Intake pressures must share one `pressure_basis`. A refusal for too few misses names the class, its count and the counts of the other classes.

`suggest_age_limits` collects the ages of rule 2 without an age limit and cuts them, in ascending order and only between different ages, into classes of at least max(30, ceil(n / `most_classes`)) misses from 10 wells; what is left joins the last class unless it suffices for one of its own. It reads no miss size, so choosing classes this way does not use the outcome.

[`field.rates_now`](field.md) applies `rate_now` to every well, with the speed of the latest reading or else of the test the value comes from; the latter assumes no change since.

## Outputs

Frozen records `PastMisses`, `RateNow`, `NextTest` and `NewTest` (see the [API reference](../docs/python-api/last_test.md)). Rates in STB/d, pressure in psi, widths as fractions, ages in days. `RateNow.valid_age_days` equals `age_days`, since the value and the age come from one valid test. Results are deterministic. Every answer carries the number of misses and wells behind it.

`PastMisses.tests_skipped_computable` counts tests left out only because the rate is not reported and could be computed. `NextTest.age_days` is the age of the last valid test, and `last_test_older_than_learned_range` marks one older than the last age class.

`rate_now` also compares the test behind the value with the range that the tests before it give for its date and speed, at `level`, with the rule of `compare_new_test`. `last_test_expected_low` and `last_test_expected_high` hold that range. Diagnostics: `last_test_outside_expected_range` (the well changed or the test is wrong; the value still follows the test) and `last_test_not_judged` (no comparison possible). The row `reason` of `field.rates_now` says either. A good test falls outside with a frequency near 1 - `level`, when past and future misses are exchangeable.

## Rejections

| Code | Condition |
| --- | --- |
| `invalid_test`, `invalid_wells`, `invalid_well` | Not a test, not a mapping of wells, or an empty name |
| `invalid_date`, `unordered_tests` | A date is not a date, or tests are out of order |
| `invalid_speed`, `invalid_rate`, `invalid_pressure` | A number that is not finite and positive, or a rate question without speed |
| `invalid_option`, `invalid_age_limits`, `invalid_level`, `invalid_width`, `invalid_misses` | A wrong argument |
| `no_test` | No valid test with the value, and the speed for a rate |
| `test_after_as_of` | A test is dated after the date asked, or not before the new test |
| `stale_test` | The last valid test is older than the last age limit (for `next_test_due`, only when no day would be given) |
| `too_few_misses` | Fewer misses or wells than rule 5 asks |

## Assumptions and uncertainty

The source proves coverage for a calibration set and a new case that are independent and identically distributed (exchangeable in the source's wider statement): for a score `s` and `q` the `ceil((n + 1) * (1 - alpha)) / n` quantile of the calibration scores, `P(s_new <= q) >= 1 - alpha` (Angelopoulos and Bates, Theorem 1), and, without ties, at most `1 - alpha + 1 / (n + 1)` (Appendix D). Nothing is fitted here, so every miss is a calibration case. Using the two ends at `alpha / 2` each, with the signed miss as score, is a Wellkit decision; the two bounds add to coverage of at least `level`.

Field tests are not exchangeable: tests of one well are related, wells differ, and operations drift. No guarantee is claimed for field data. Coverage is an average over all the questions, not a promise for one well or for a subgroup such as tests after a speed change. Under drift it can fall far below `level`; Barber and others bound the loss by the total variation between the calibration and the new cases. The [simulation](../evaluation/evaluate_last_test.py) shows the size of the loss in chosen scenarios. Learning again on recent tests is the user's remedy; this contract does not weight or window the misses.

## Cases and acceptance

[last-test-range.json](cases/last-test-range.json) holds a hand-counted history, ranks counted by hand and exponentials in 40-digit decimal arithmetic, compared with relative tolerance 1e-12. `tests/test_last_test.py` also checks refusals and the coverage on simulated independent errors.

## Sources and decisions

- A. N. Angelopoulos and S. Bates, "A Gentle Introduction to Conformal Prediction and Distribution-Free Uncertainty Quantification", [arXiv:2107.07511](https://arxiv.org/abs/2107.07511). Opened: Theorem 1 and its note on the upper bound. The theorem is credited there to Vovk, Gammerman and Saunders, not opened here.
- R. F. Barber, E. J. Candès, A. Ramdas and R. J. Tibshirani, "Conformal prediction beyond exchangeability", [arXiv:2202.13415](https://arxiv.org/abs/2202.13415). Opened: the introduction and its bound on the coverage gap.
- Wellkit decisions, not from a source: the proportional speed rule as predictor, no use of a rejected test (the user's acceptance is taken as final; whether a test can be true is judged in [quality](quality.md#verdict-on-one-test)), the minimum of 30 misses from 10 wells, the 10 % speed change that sets a diagnostic, and the user's age classes.
