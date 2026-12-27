# `wellkit.field`: questions about a whole field

**Experimental:** not validated against measurements. Names, rules and defaults may change in any release. See [API stability](../stability.md#experimental).

`wellkit[tables]` is **not on PyPI yet**: the released 0.9.0 has no `tables` or `field`. Install from a copy of this repository:

```sh
git clone https://github.com/teba-isea/wellkit
cd wellkit
pip install ".[tables]"
```

Tables in, one row per well out. `tests`, `monthly`, `readings`, `pumps` and `wells` are Polars or
pandas tables with the standard column names (see [tables](tables.md)); only `well` and the date are
required, and a blank says not reported.

```python
from datetime import date
import polars as pl
from wellkit import field

tests = pl.read_parquet("tests.parquet")
answer = field.rates_now(tests, as_of=date(2025, 1, 10))
print(answer)            # statuses, rows, reasons and what was used
answer.rows              # a Polars table; .to_pandas() is yours
```

| Question | Function | Main inputs besides `tests` and `as_of` |
| --- | --- | --- |
| What does each well make today, with a range? | `rates_now` | `quantity`, `readings`, `level` |
| Which wells lost oil, and why? | `rate_changes` | `pumps`, `monthly`, `min_days`, `max_days` |
| How much oil in 6 and 12 months? | `forecast(monthly, as_of=...)` | `months` |
| How much diluent does each well need? | `diluent_need` | `target_api`, `crude_api`, `diluent_api` |
| Which tests should I check? | `suspect_tests(tests)` | `balance_tolerance`, `level` |
| What was measured after each job? | `job_outcomes(jobs, as_of=, review_days=, tests=)` or `monthly=` | `events`, `rate_basis`, `compute_missing_rates` |

Each answer is `FieldAnswer(rows, total, used)`:

- `rows`: every well of the table (`suspect_tests`: every test; `forecast`: each well and horizon).
  `status` is `ok` or a code and `reason` says why; `print` counts apart the `ok` rows whose notes warn. `computed` names the inputs that
  were computed rather than reported, and `notes` holds diagnostic codes, explained by `print`.
- `total`: one line per horizon (`forecast`) or for the field (`diluent_need`), else None.
- `used`: every option, default and learned value.

`print(answer)` shows at most 20 rows (for `suspect_tests`, the flagged ones when there are any). The order puts first the largest loss (`rate_changes`), the
largest diluent shortfall (`diluent_need`) and the worst misfit (`suspect_tests`).

## What each question needs

A well stopped, without oil where oil is asked, or without a recent test gets no value. A value given with less than usual is never `ok`: its range is
blank and `range_reason` says why. The same table is `wellkit._kernels.field.needs.NEEDS`.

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

## Job outcomes

`jobs` has `well`, `job_date` and optionally `job_end_date`; `events` has `well`, `date`, `kind` and optionally `end_date` (an empty table says there were none). One row per job, with the gain over the baseline fixed at the job date, the field ratio from the wells without jobs, `measured_days`, `unmeasured_days`, the volume of the measured days and its downtime part, `other_events` (with `other changes not known` when no `events` table is given) and `missing`, and no verdict. A blank oil rate that a test's other rates would give is `rate_computable_not_reported` when the gain needs it, and is named in `reason` when it does not. Records of one date that state a different rate or uptime are `conflicting_tests`, on the dates the job reads; one that only lacks them is no conflict. A test with oil below zero is left out and named (`oil_below_zero_left_out`), and doubtful tests that were read are named as in the other questions. A job after `as_of` gets no row: [outcome](outcome.md). Example: [examples/job_outcome.py](../../examples/job_outcome.py).

## What the numbers are

They are those of the one-well functions: [last_test](last_test.md), [changes](changes.md),
[production](production.md), [forecast_range](forecast_range.md), [pcp](pcp.md),
[diluent_plan](diluent_plan.md) and [quality](quality.md). Their limits apply. In particular a range
is not a guarantee, a split of a change is arithmetic and not cause, and a predicted blend gravity is
not a measurement. The [field contract](../../specs/field.md) lists the defaults.

Blank rates that other rates would give are computed only with `compute_missing_rates=True`; without
it the row says `rate_computable_not_reported`.

## Codes of this module

| `status` | Meaning |
| --- | --- |
| `stopped_well` | The latest valid test (or a newer reading) reads a zero rate or speed, or, in `forecast`, the last month had no oil: no rate, range or forecast, and out of the total |
| `no_oil` | The latest valid test that measured oil read none while the well gave water or liquid (or water cut 1): no oil rate, change or diluent need, out of totals. Liquid questions answer, with the note `no_oil`. `forecast` says it for a last month with water and no oil |
| `oil_below_zero` | That test's water and diluent are more than its liquid: a contradiction, with no oil rate until it is corrected or marked `valid=False` |
| `conflicting_tests`, `conflicting_readings` | Two records of one date, or two speed readings of one time, disagree in what the question needs, the speed included: neither is used. Keep one, or mark a test you reject `valid=False` |
| `centre_outside_range` | `forecast`: past forecasts missed to one side, so the range does not hold the number; it stays in the total |
| `value_without_range` | A value with no range, or `rate_changes` not tested against past noise or without causes; `range_reason` says which. A `forecast` total with no range has it too |
| `other_interval` | `rate_changes`: no test inside `min_days` to `max_days`, so the change is from the nearest one outside, its days said |
| `need_only` | `diluent_need`: the test does not say the diluent injected; the need is given and left out of the total |
| `not_compared` | `suspect_tests`: the test was not compared with the past; column `checks` lists what was checked |
| `unbalanced_test`, `negative_value`, `water_cut_above_one` | The latest measurement of the well cannot be true: no question gives a value from it. Older tests like it are left out, named in `used["impossible_tests_left_out"]`. After a stop or a test without oil the row still says `stopped_well` or `no_oil`, and that a later test that cannot be true shows production: correct it or test again |

A test is impossible with a negative rate, a water cut below 0 or above 1, or liquid balances that do not close. It is only doubtful, so its value is given and `notes` names the doubt, with an efficiency above 1 as reported, or above 1.05 from the pump constant even when a lower one is reported (`efficiency_above_one`), a pressure above one it cannot exceed (`pressure_order`), a gas-oil ratio that does not agree (`gas_ratio_mismatch`) or another negative value (`negative_value`). The [quality contract](../../specs/quality.md#verdict-on-one-test) has the rules.

`suspect_tests` compares each well by the rate it reports most often (column `quantity`) and counts the tests it did not compare, with why.

A rate_changes well restarted after a stop can answer `invalid_rate` when its earlier test falls on the stopped one; an earlier producing test is not tried.

A bad value of one well (in `tests`, `wells` or `pumps`) gives that well a row with the reason. Names that match no well of `tests` are listed in `used["names_matching_no_well"]`.

A call raises `WellkitError` for a missing column, a wrong column type, a bad option, or
`optional_backend_missing` without Polars.
