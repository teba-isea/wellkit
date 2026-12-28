# `wellkit.field`: questions about a whole field

**Experimental, in the next release.** [What that means and how to install it](../status.md).

This is the reference: arguments, columns and codes. To learn how to use the answers, read [the field questions, one by one](../field-questions.md). The rules that decide which tests are used are in [how tests and wells are judged](../how-tests-are-judged.md). Contract: [field](../../specs/field.md). Example: [field_questions.py](../../examples/field_questions.py).

## Functions

| Function | Question |
| --- | --- |
| `suspect_tests(tests, *, balance_tolerance=0.05, level=0.95, quantity=None, pumps=None, compute_missing_rates=False)` | Which tests should I check? |
| `rates_now(tests, *, as_of, quantity="oil", readings=None, level=0.8, compute_missing_rates=False)` | What does each well make today? |
| `rate_changes(tests, *, as_of, pumps=None, monthly=None, min_days=150, max_days=240, maximum_test_age_days=90, balance_tolerance=0.05, relative_errors=None, compute_missing_rates=False)` | Which wells lost oil, and why? |
| `forecast(monthly, *, as_of, months=(6, 12))` | How much oil in the next months? |
| `diluent_need(tests, *, as_of, target_api, crude_api=None, diluent_api=None, wells=None, volume_method="ideal", maximum_test_age_days=90, compute_missing_rates=False)` | How much diluent does each well need? |
| `job_outcomes(jobs, *, as_of, review_days, tests=None, monthly=None, events=None, rate_basis="producing_day", compute_missing_rates=False)` | What was measured after each job? |

`tests`, `monthly`, `readings`, `pumps`, `wells`, `jobs` and `events` are Polars or pandas tables with the [standard columns](tables.md#standard-tables). A blank means not reported. Rows dated after `as_of` are not read, and `used` counts them.

### Options that change the answer

| Option | Meaning |
| --- | --- |
| `compute_missing_rates` | Computes a blank rate when the other rates give it. Off by default. The column `computed` names what was computed |
| `level` | Share of new tests that the range should hold (`rates_now`), or that should fit the past (`suspect_tests`) |
| `quantity` | `"oil"`, `"liquid_with_diluent"`, `"liquid_without_diluent"` or `"intake_pressure"`. In `suspect_tests`, blank takes the rate that each well reports most often |
| `balance_tolerance` | Relative difference allowed between liquid and the sum of its parts |
| `min_days`, `max_days` | How much older the earlier test of `rate_changes` is |
| `relative_errors` | Your own errors of a test, instead of those learned from tests up to 45 days apart |
| `pumps` | The pump constant from each installation date, for tests that do not have it |
| `volume_method` | How crude and diluent volumes add: see [`diluent`](diluent.md) |
| `rate_basis` | `"producing_day"` or `"calendar_day"`: see [`outcome`](outcome.md) |

## The answer

Every function returns `FieldAnswer(rows, total, used)`.

- **`rows`**: a Polars table. `.to_pandas()` converts it. One row per well; per test in `suspect_tests`, per well and horizon in `forecast`, and per job in `job_outcomes`.
- **`total`**: one line per horizon (`forecast`) or for the field (`diluent_need`), else `None`.
- **`used`**: every option, default and learned value.

These columns are in all of them:

| Column | Content |
| --- | --- |
| `well`, `status`, `reason` | The well, `ok` or a code, and the code in words |
| `computed` | Inputs that were computed instead of reported |
| `notes` | Codes of what to know about a value that was given |
| `range_reason` | Why a value has no range. Not in `diluent_need` and `suspect_tests` |

The rest depend on the question:

| Function | Columns |
| --- | --- |
| `suspect_tests` | `date`, `quantity`, `tested`, `expected_low`, `expected_high`, `checks` |
| `rates_now` | `oil_rate_stb_day`, `low_oil_rate_stb_day`, `high_oil_rate_stb_day` (or the names of the `quantity` asked), `last_test_stb_day` (`last_test_psi` for a pressure), `test_date`, `age_days`, `speed_rpm`, `speed_from`, `speed_date` |
| `rate_changes` | `before_date`, `after_date`, `before_stb_day`, `after_stb_day`, `change_stb_day`, `error_stb_day`, `main_cause`, `rate_basis`, and one column per cause: `pump_displacement_stb_day`, `speed_stb_day`, `efficiency_stb_day`, `rate_per_revolution_stb_day` (pump and efficiency together, when the pump constant is not known), `water_stb_day`, `diluent_stb_day`, `downtime_stb_day` |
| `forecast` | `months`, `oil_stb`, `low_stb`, `high_stb`, `outside_percent`. The total adds `wells`, `wells_left_out`, `past_coverage` |
| `diluent_need` | `test_date`, `crude_stb_day`, `needed_stb_day`, `injected_stb_day`, `difference_stb_day`, `blend_api`. The total adds `excess_stb_day`, `shortfall_stb_day`, `pool_blend_api`, `wells`, `wells_left_out` |
| `job_outcomes` | `job_date`, `field_ratio`, `baseline_oil_rate_stb_day`, `actual_oil_rate_stb_day`, `gain_oil_rate_stb_day`, `uptime_before`, `uptime_after`, `measured_gain_oil_bbl`, `measured_gain_from_rate_bbl`, `measured_gain_from_uptime_bbl`, `measured_days`, `unmeasured_days`, `records_without_hours_before`, `records_without_hours_after`, `other_events`, `missing` |

`suspect_tests` puts the worst first, `rate_changes` the largest loss and `diluent_need` the largest shortfall.

## What each question needs

Without part of it, the question still gives what it can. That row is never `ok`: its range is blank and `range_reason` says why.

| Question | Needs | Without | Gives | `status` |
| --- | --- | --- | --- | --- |
| `rates_now` | a recent test with the rate asked and the pump speed; for the range: past tests of several wells, at least 30 comparisons from 10 wells | enough past comparisons for a range | the last test, rates brought to the current speed and intake pressure as measured, for tests up to 90 days old | `value_without_range` |
| `rates_now` |  | a pump speed on the well's tests | the last test as measured, with no range | `value_without_range` |
| `rate_changes` | a recent test and one 150 to 240 days earlier, both with an oil rate; for the causes: speed, liquid with diluent, water, diluent and diluent_injection on both; for the error: 10 pairs of close tests, or relative_errors | close pairs for the error | the change and its causes, not tested against past noise | `value_without_range` |
| `rate_changes` |  | water, diluent, speed or total liquid on one test | the change of oil, without causes | `value_without_range` |
| `rate_changes` |  | a test inside the window | the change from the nearest earlier test, its days said | `other_interval` |
| `forecast` | at least three producing months of oil_stb ending at the last month end; for the range: 30 past forecasts of different wells or quarters, so about two years of months across the field | enough past forecasts for a range | the forecast of each well and their sum | `value_without_range` |
| `forecast` |  | a month in the middle of the history | the forecast from the six or more months after the gap | `value_without_range` |
| `diluent_need` | a recent test with oil and the diluent injected, target_api, crude_api and diluent_api | the diluent injected | the diluent needed, not compared | `need_only` |
| `suspect_tests` | tests with rates; for the comparison with the past: earlier tests of the well and enough comparisons across wells | an earlier test or enough comparisons | the checks that need no past, listed in column checks | `not_compared` |

A well stopped, without oil where oil is asked, or without a recent test gets no value.

## Status codes

### A value was given, with less than usual

| `status` | Meaning | What to do |
| --- | --- | --- |
| `value_without_range` | The value has no range, or the change has no causes or was not tested against past noise | Read `range_reason`. It is the normal status of a known gain in `job_outcomes` |
| `other_interval` | No test between `min_days` and `max_days` earlier: the change is from the nearest one | Check the dates, or change `min_days` and `max_days` |
| `need_only` | The test does not say how much diluent was injected | Add the diluent rate to compare it. The well is out of the total |
| `centre_outside_range` | The forecast lies outside its own range: past forecasts missed to one side | Use the range, not the number alone. More months of history can help |
| `coverage_not_checked` | Too little history to check that the forecast range holds | Take the range as unproven |
| `not_compared` | `suspect_tests` had no past to compare the test with | Read `checks` to see what was checked |

### The well or its last test gives no value

| `status` | Meaning | What to do |
| --- | --- | --- |
| `stopped_well` | Its latest sound test or a newer reading shows no production. In `forecast`, the last month had no oil | If it is running, test it |
| `no_oil` | It gives water or liquid, and its latest sound test that measured oil read none | Ask for a liquid `quantity`, or test it again |
| `oil_below_zero` | The water and diluent of the test are more than its liquid | Correct the test or set `valid=False` |
| `unbalanced_test`, `negative_value`, `water_cut_above_one` | Its latest measurement [cannot be true](../how-tests-are-judged.md#what-makes-a-test-impossible) | Correct the test or set `valid=False` |
| `conflicting_tests` | Two tests of one date disagree in what the question reads | Keep one, or set `valid=False` on the other |
| `conflicting_readings` | Two readings of one instant disagree about the speed | Keep one |

### Something is missing

| `status` | Meaning | What to do |
| --- | --- | --- |
| `rate_computable_not_reported` | The rate is blank, and the other rates would give it | Pass `compute_missing_rates=True` |
| `unknown_water_cut_basis` | The water cut does not say if its liquid includes the diluent | Fill `water_cut_basis` |
| `no_test`, `no_recent_test`, `stale_test` | There is no test, or it is too old to say what the well makes now | Test the well |
| `no_earlier_test` | There is no earlier test to compare with | Wait for the next one, or widen `min_days` and `max_days` |
| `too_few_misses` | Too few past tests to learn a range, and no value without one | Give more history or more wells |
| `mixed_pressure_basis` | Some pressures are gauge and others absolute | Convert them to one basis. The reason lists the wells of the rarer one |
| `missing_gravity` | No gravity for the crude or the diluent of the well | Give `crude_api` and `diluent_api`, or the `wells` table |
| `insufficient_data`, `missing_month` | Too few months for a forecast, or a gap in them | Fill the months |
| `invalid_rate` | In `rate_changes`, the earlier test fell on a day when the well was stopped | Change `min_days` or `max_days` so that it compares with a producing test |
| `no_rates` | The job's well has no rates up to `as_of` | Check the name of the well |
| `not_known_yet` | The gain is not known: `missing` says what is lacking | Wait, or add what is missing |

### `suspect_tests` only

| `status` | Meaning |
| --- | --- |
| `outside_expected_range` | The test does not fit the earlier ones: the well changed or the test is wrong |
| `efficiency_far_below_own_past` | The pump efficiency is under half of what it was in the well's earlier tests |
| `duplicate_row` | The same values as another record of that date |
| `conflicting_rows` | Another record of that date has different values |

It also gives the codes that make a test impossible or [doubtful](../how-tests-are-judged.md#what-makes-a-test-doubtful). A test can have several, separated by `; `.

A value that cannot be read, such as a negative speed, gives its well a row with the [error code](error-codes.md) and the row of the table. Any other code is that of the one-well function behind the question, and `reason` says it in words.

## Notes

A note comes with a value. `print(answer)` explains each one. An `ok` row with a note marked ⚠ is counted as "ok with a warning".

| Note | Meaning |
| --- | --- |
| `gas_ratio_mismatch` ⚠ | Gas, oil and GOR of the test used do not agree |
| `negative_value` ⚠ | A value of the test used, not a rate or its water cut, is below zero |
| `pressure_order` ⚠ | A pressure of the test used is above one it cannot exceed |
| `impossible_test_left_out` ⚠ | An impossible test was left out; suspect_tests says why |
| `last_test_outside_expected_range` ⚠ | The test used does not fit the earlier ones: test again |
| `last_test_not_judged` ⚠ | The test used could not be compared with earlier ones |
| `later_test_skipped` ⚠ | A newer test has no usable value or speed (blank, or 0 or below) |
| `newer_test_left_out` ⚠ | A newer test could not serve: the answer starts from an older one |
| `no_oil` ⚠ | The latest test that measured oil read none: see the reason |
| `oil_below_zero` ⚠ | The latest test that measured oil gives less than zero: correct it |
| `coverage_not_checked` | Too little history to check that the range holds |
| `speed_changed` | The speed changed 10 % or more since the test |
| `own_well_in_range` | The range includes earlier misses of this well |
| `own_misses_left_out` | Misses of this well from the date asked on were left out |
| `within_reading_error` ⚠ | The change is at most twice its error: it may be noise |
| `oil_below_zero_left_out` ⚠ | A test whose oil is below zero was left out: correct it |
| `efficiency_above_one` ⚠ | A test lifted more than pump constant x speed: check the constant |
| `no_pump_constant` | No pump constant: pump and efficiency are one cause, rate_per_revolution |
| `diluent_injection_changed` | The two tests place the diluent differently |
| `diluent_injection_not_recorded` | Set diluent_injection to get the causes |
| `downtime_not_seen` | No uptime on either test: lost running time is not in the change |
| `uptime_in_one_test_only` | Uptime on one test only: lost running time is not in the change |
| `centre_outside_range` | The forecast lies outside its own range: past forecasts missed to one side |
| `past_coverage_outside_70_90` | The 80 % range did not hold on past forecasts |
| `past_coverage_one_phase` | The past forecasts were all issued in one phase of the quarter |
| `fewer_than_four_periods` | The range rests on fewer than four separate past periods |
| `wells_without_past` | Some wells have no past forecast of their own |
| `predicted_not_measured` | Gravities are computed, not measured |
| `shrinkage_ignored` | Ideal volumes: slightly too little diluent is asked for |
| `already_above_target` | The crude is already lighter than the target |
| `limit_depends_on_inflow` | Straight and curved inflow fall on two sides of the limit |
| `not_compared_with_past` | Not compared with the well's earlier tests |
| `no_verdict_no_range_passed_its_test` | No yes or no: no range of the gain passed its test |
| `window_has_unmeasured_days` | Volumes cover the measured days only: see unmeasured_days |
| `too_few_field_wells` | Fewer than 5 other wells: baseline not corrected by the field |
| `liquid_gain_not_known` | A liquid rate is blank: no liquid gain |
| `downtime_not_separated` | Calendar-day rates: downtime is inside them |

## Errors of the whole call

A call raises `WellkitError` for a missing column (`missing_columns`), a wrong column type (`column_type`), a bad option, or `optional_backend_missing` when Polars is not installed. A bad value of one well never stops the others.

`used["names_matching_no_well"]` lists the wells of the other tables that are not in `tests`, and `used["impossible_tests_left_out"]` the older impossible tests.
