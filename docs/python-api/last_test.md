# wellkit.last_test

**Experimental, in the next release.** [What that means and how to install it](../status.md).

The rate or intake pressure of a pumped well now, with a range learned from how past tests missed the next one. Contract: [last-test-range](../../specs/last-test-range.md). Example: [last_test_range.py](../../examples/last_test_range.py).

**For a whole table of tests, use [`field.rates_now`](field.md) instead**: it calls this module for every well and leaves out the tests that cannot be true.

The central value is the last usable test, that is the latest one you have not marked `valid=False`, with rates scaled by `speed_now / speed_then`. It is not a model of the well and not more accurate than the test. The range is what another test could read.

## Records

Tests are [`pumped_test.PumpedWellTest`](pumped_test.md) records; `pumped_test.by_well` makes the mapping of wells. A rate or speed of 0 or below has no ratio: it is counted in `PastMisses.values_not_positive` and left out. A rejected test (`valid=False`) is not read: it gives no central value, predicts no other test and is not scored. Only `compare_new_test` takes one, as the `new_test` to judge. `last_test` does not judge whether a test can be true: mark an impossible one `valid=False` yourself, or ask [`field.rates_now`](field.md), which leaves it out.

## Functions

- `learn_misses(wells, *, quantity, age_limits_days)` → `PastMisses`. `wells` maps names to tests. `quantity` is `"liquid_without_diluent"`, `"liquid_with_diluent"`, `"oil"` or `"intake_pressure"`. Save the result with `wellkit.dumps`.
- `suggest_age_limits(wells, quantity=, most_classes=)` → limits that give each class 30 past misses from 10 wells, read from the ages only.
- `rate_now(tests, *, misses, well, as_of, speed_rpm, level)` → `RateNow`: `value`, `low`, `high`, `test_date`, `age_days`, `test_value`, `past_misses`, `past_wells`, `own_well_misses`, `diagnostics`. `speed_rpm` may be `None` only for intake pressure.
- `next_test_due(tests, *, misses, well, as_of, max_relative_width, level)` → `NextTest`: `after_days` and `due_date` counted from `valid_test_date`, and one `AgeRange` per class. `max_relative_width=0.4` is a range of 40 % of the value from end to end at unchanged speed. The answer moves in steps at your age limits. A last usable test older than the last limit is refused (`stale_test`) unless a day can still be given.
- `compare_new_test(tests, new_test, *, misses, well, level)` → `NewTest`: `observed`, `p_value`, `outside_range` and `expected` (a `RateNow`). An unusual test is a reason to test again, not to discard it.

`well` must be the name used when learning: the well's own misses from the date asked onwards are then left out.

## Diagnostics of `RateNow`

`later_test_skipped`, `speed_changed` (10 % or more), `own_well_in_range`, `own_misses_left_out`, `last_test_outside_expected_range`, `last_test_not_judged`.

The test behind the number is also compared with what the tests before it expected (`last_test_expected_low`, `last_test_expected_high`, at your `level`). Outside means that the well changed or the test is wrong. The value still follows the test, and the row's `reason` says so: test again before relying on it. Good tests fall outside too, about `1 - level` of the time: 1 in 5 at level 0.8. `last_test_not_judged` means no comparison was possible; it does not mean the test is good.

In `next_test_due`, `age_days` and `last_test_older_than_learned_range` mark a well silent for long. `learn_misses(...).tests_skipped_computable` counts tests left out only because their rate is blank and computable.

## Refusals

A range needs 30 past misses from 10 wells in the age class (and more for levels near 1), otherwise `too_few_misses`. The other codes are in the [contract](../../specs/last-test-range.md#rejections).

## How far to trust the range

Coverage of `level` holds on average when past and future misses are exchangeable. Field data are not: wells differ, so quiet wells get a range that is too wide and noisy wells one that is too narrow; and after a drift (noisier tests, a decline that starts, a speed change where rate is not proportional to speed) the range can miss far more often than `1 - level`. [evaluate_last_test.py](../../evaluation/evaluate_last_test.py) simulates these cases. Count how often your own new tests fall outside, and learn again from recent tests.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `PastMiss` | How one test differed from the one before it: `log_miss = ln(read / expected)`. | `well`, `date`, `age_days`, `log_miss` |
