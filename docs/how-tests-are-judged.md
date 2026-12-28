# How tests and wells are judged

[Back to the README](../README.md) · [The field questions](field-questions.md)

Before `wellkit.field` answers anything, it decides which tests can be used and whether the well is producing. The rules are the same for every question. This page explains them, so that you can tell why a well has no number.

The words in bold are defined in the [glossary](../GLOSSARY.md).

## Four kinds of test

| Kind | What it is | What happens to it |
| --- | --- | --- |
| **Rejected** | You marked it `valid=False` | Never used |
| **Impossible** | Its own numbers cannot all be true | Never used. If it is the well's latest measurement, the well gets no value |
| **Doubtful** | Its numbers are suspicious but possible | Used, and `notes` names the doubt |
| **Sound** | Neither rejected nor impossible | Used. A doubtful test is sound too |

### What makes a test impossible

| Status | The test has |
| --- | --- |
| `negative_value` | A rate below zero, or a water cut below 0 |
| `water_cut_above_one` | A water cut above 1. Often it was typed as a percent |
| `unbalanced_test` | Liquid that is not the sum of oil, water and diluent, or a water cut that does not match them, by more than `balance_tolerance` (5 %) |

### What makes a test doubtful

| Note | The test has |
| --- | --- |
| `efficiency_above_one` | A pump that lifts more than its constant times its speed: above 1.05 when computed, or above 1 when you report the efficiency |
| `pressure_order` | A pressure above one that it cannot exceed, such as the intake above the discharge |
| `gas_ratio_mismatch` | Gas, oil and gas-oil ratio that do not agree |
| `negative_value` | A value below zero that is not a rate or a water cut. Gauge pressure in a vacuum is one |

The limits are choices of Wellkit. They have not been validated on field data. The [quality contract](../specs/quality.md#verdict-on-one-test) has the exact rules.

## Is the well producing?

Only **sound** tests answer this, the newest first.

| Status | When | What you get |
| --- | --- | --- |
| `stopped_well` | The latest test that says anything about production reads zero, or a newer sensor reading gives zero speed | No value from any question, and out of the totals |
| `no_oil` | The latest test that measured oil read none, while the well gave water or liquid | No oil answer. Questions about liquid still answer |
| `oil_below_zero` | The water and diluent of the test are more than its liquid | No oil answer until you correct or reject the test |

`rates_now` still shows the last producing test in `last_test_stb_day`, so that you know what the well used to make.

### An impossible test does not restart a well

Say that a well reads zero on 1 March, and a test on 10 March shows 300 bbl/d with a water cut of 1.4. The well stays `stopped_well`, and the reason names the test of 10 March: it may have restarted, so correct that test or test again.

Wellkit cannot know which number of that test is wrong, so it does not take the 300 either. [Why we chose this](adr/0001-impossible-tests-never-supply-a-value.md).

A sensor reading above zero does not restart a well either. The reason says that it may have restarted.

## Two records that disagree

Wellkit never picks one by its place in the table.

| Status | When | What to do |
| --- | --- | --- |
| `conflicting_tests` | Two tests of one date disagree in something the question reads | Keep one, or mark the other `valid=False` |
| `conflicting_readings` | Two sensor readings of one instant disagree about the speed | Keep one |

They only conflict in what the question needs. Two tests with different speeds conflict in `rates_now` but not in `diluent_need`, which does not use the speed.

## Which speed is the speed now

`rates_now` brings the last test to the current speed:

- **With `readings`**, the current speed is the latest reading that is not older than the test used. If a later sound test has a speed, that one is taken instead.
- **Without `readings`**, it is the speed of the test used. A later test that has only a speed is not used, and `notes` says `later_test_skipped`.

`speed_from` and `speed_date` say which one it was.

## What to do with a flagged test

1. Look at the field sheet.
2. If it was typed wrong, correct it in your workbook.
3. If you cannot correct it, add a column `valid` with `False` for that row. The test stays on record.
4. If the test is right, leave it. The well changed, and the answer should follow it.
