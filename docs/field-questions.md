# The field questions, one by one

[Back to the README](../README.md) · [Getting started](getting-started.md)

`wellkit.field` answers six questions about every well of a table. For each one, this page says what it needs, how to call it, how to read the answer and what to do next.

| Question | Function |
| --- | --- |
| [Which tests should I check?](#which-tests-should-i-check) | `suspect_tests` |
| [What does each well make today?](#what-does-each-well-make-today) | `rates_now` |
| [Which wells lost oil, and why?](#which-wells-lost-oil-and-why) | `rate_changes` |
| [How much oil in the next months?](#how-much-oil-in-the-next-months) | `forecast` |
| [How much diluent does each well need?](#how-much-diluent-does-each-well-need) | `diluent_need` |
| [What was measured after each job?](#what-was-measured-after-each-job) | `job_outcomes` |

All numbers are invented. The workbook is [field.xlsx](../examples/field.xlsx) and the whole script is [field_questions.py](../examples/field_questions.py). `field` is experimental: [what it was checked against](status.md).

## What every answer has in common

- **Every well has a row.** A well with no answer says why in `status` and `reason`. It is never dropped.
- **`ok` means that nothing was missing.** Any other `status` is a reason to read the row. [Every status and what to do](python-api/field.md#status-codes).
- **`print(answer)`** shows at most 20 rows, the reasons in words and the options used. `answer.rows` is the whole table and `answer.total` the total, when there is one.
- **Nothing is computed behind your back.** If your sheet has no oil column, pass `compute_missing_rates=True`. Without it, the wells answer `rate_computable_not_reported`. The column `computed` names what was computed.
- **Tables can come from Polars or pandas**, if they use the [standard column names](python-api/tables.md#standard-tables). [`tables`](python-api/tables.md) makes them from a workbook, as here:

```python
"""The six field questions on the invented workbook. Guide: docs/field-questions.md."""

# --- The tables ---
from datetime import date
from pathlib import Path

import polars as pl

from wellkit import field, tables

WORKBOOK = Path(__file__).with_name("field.xlsx")
TODAY = date(2025, 1, 10)
pl.Config.set_float_precision(1)  # print one decimal

tests = tables.clean(
    tables.read_raw(WORKBOOK, sheet="Tests", header_rows=3), "tests",
    columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},
    constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"}).rows
months = tables.clean(tables.read_raw(WORKBOOK, sheet="Months"), "monthly").rows
jobs = tables.clean(tables.read_raw(WORKBOOK, sheet="Jobs"), "jobs").rows
```

The examples below use this table as it is, before anyone has reviewed it.

## Which tests should I check?

**Needs:** tests with rates. To compare a test with the past it also needs earlier tests of the well and enough comparisons across wells.

```python
# --- suspect_tests ---
check = field.suspect_tests(tests, compute_missing_rates=True)
print(check.rows.filter(pl.col("status") != "ok").select("well", "date", "status").head(3))
```

```text
shape: (3, 3)
┌──────┬────────────┬─────────────────────────────────┐
│ well ┆ date       ┆ status                          │
│ ---  ┆ ---        ┆ ---                             │
│ str  ┆ date       ┆ str                             │
╞══════╪════════════╪═════════════════════════════════╡
│ X-05 ┆ 2024-12-31 ┆ oil_below_zero; outside_expect… │
│ X-03 ┆ 2024-08-31 ┆ outside_expected_range          │
│ X-03 ┆ 2024-10-30 ┆ outside_expected_range          │
└──────┴────────────┴─────────────────────────────────┘
```

**Read it.** The worst comes first. `tested` is what the test read, and `expected_low` to `expected_high` is what the earlier tests expected. `outside_expected_range` means that the well changed or the test is wrong; Wellkit cannot tell which.

**Then.** Look at the field sheet. Correct the value, or add a column `valid` with `False` for that test. Do this before the other questions.

## What does each well make today?

**Needs:** a recent test with the rate and the pump speed. For the range it also needs at least 30 past comparisons from 10 wells.

```python
# --- rates_now ---
now = field.rates_now(tests, as_of=TODAY, compute_missing_rates=True)
print(now.rows.select("well", "status", "oil_rate_stb_day", "low_oil_rate_stb_day", "high_oil_rate_stb_day").head(7))
```

```text
shape: (7, 5)
┌──────┬────────────────┬──────────────────┬──────────────────────┬───────────────────────┐
│ well ┆ status         ┆ oil_rate_stb_day ┆ low_oil_rate_stb_day ┆ high_oil_rate_stb_day │
│ ---  ┆ ---            ┆ ---              ┆ ---                  ┆ ---                   │
│ str  ┆ str            ┆ f64              ┆ f64                  ┆ f64                   │
╞══════╪════════════════╪══════════════════╪══════════════════════╪═══════════════════════╡
│ X-01 ┆ ok             ┆ 359.0            ┆ 346.0                ┆ 366.2                 │
│ X-02 ┆ ok             ┆ 381.4            ┆ 367.6                ┆ 389.0                 │
│ X-03 ┆ ok             ┆ 411.6            ┆ 396.7                ┆ 419.8                 │
│ X-04 ┆ ok             ┆ 500.2            ┆ 482.1                ┆ 510.2                 │
│ X-05 ┆ oil_below_zero ┆ null             ┆ null                 ┆ null                  │
│ X-06 ┆ ok             ┆ 509.4            ┆ 491.0                ┆ 519.5                 │
│ X-07 ┆ stopped_well   ┆ null             ┆ null                 ┆ null                  │
└──────┴────────────────┴──────────────────┴──────────────────────┴───────────────────────┘
```

**Read it.** The number is the last test brought to the current speed. The range is what a new test would read, 80 % of the time by default (`level`). X-05 has no number because its last test cannot be true, and X-07 because it is stopped.

**Then.** A row with `last_test_outside_expected_range` in `notes` needs a new test before you rely on it.

**Options.** `quantity` can be `"oil"`, `"liquid_with_diluent"`, `"liquid_without_diluent"` or `"intake_pressure"`. `readings` takes sensor speeds newer than the last test.

## Which wells lost oil, and why?

**Needs:** a recent test and one 150 to 240 days earlier, both with an oil rate. For the causes, both need speed, liquid with diluent, water, diluent and `diluent_injection`.

```python
# --- rate_changes ---
lost = field.rate_changes(tests, as_of=TODAY, monthly=months, compute_missing_rates=True)
print(lost.rows.select("well", "status", "change_stb_day", "error_stb_day", "main_cause").head(5))
```

```text
shape: (5, 5)
┌──────┬────────┬────────────────┬───────────────┬────────────┐
│ well ┆ status ┆ change_stb_day ┆ error_stb_day ┆ main_cause │
│ ---  ┆ ---    ┆ ---            ┆ ---           ┆ ---        │
│ str  ┆ str    ┆ f64            ┆ f64           ┆ str        │
╞══════╪════════╪════════════════╪═══════════════╪════════════╡
│ X-03 ┆ ok     ┆ -119.9         ┆ 17.8          ┆ efficiency │
│ X-12 ┆ ok     ┆ -114.7         ┆ 17.9          ┆ downtime   │
│ X-02 ┆ ok     ┆ -88.5          ┆ 16.2          ┆ efficiency │
│ X-01 ┆ ok     ┆ -72.3          ┆ 15.1          ┆ efficiency │
│ X-11 ┆ ok     ┆ -19.5          ┆ 19.1          ┆ efficiency │
└──────┴────────┴────────────────┴───────────────┴────────────┘
```

**Read it.** The largest loss comes first. `error_stb_day` is one standard deviation, learned from your own close tests. `main_cause` is the largest part of the change, and there is one column per cause.

**Then.** Start with the losses above twice their error. For `efficiency`, check the pump. For `downtime`, find out why the well was closed. For `water` or `diluent`, compare with the lines of both tests.

**Without `monthly`**, the change is per producing day and says `downtime_not_seen`: a well that was closed half the month looks fine.

## How much oil in the next months?

**Needs:** monthly oil volumes without diluent. At least three producing months, ending at the last month end. For the range, at least 10 wells and about two years of months across the field.

```python
# --- forecast ---
print(field.forecast(months, as_of=TODAY, months=6))
```

```text
forecast: oil in the months after 2024-12-31, surface bbl
12 wells, 12 rows: 11 ok, 1 stopped_well
low_stb to high_stb is the 80 % range; the total's range is not the sum of the wells'. past_coverage is the share of past forecasts that fell inside (0.8 is as intended).

total:
months  oil_stb  low_stb  high_stb  wells  wells_left_out  past_coverage  status  outside_percent  notes
6       891048   860598   912984    11     1               0.828          ok      -                -

well  status        months  oil_stb  low_stb  high_stb
X-01  ok            6       66505    62481    69915
X-02  ok            6       66635    62606    70049
X-03  ok            6       73624    69325    77267
X-04  ok            6       86266    81501    90305
X-05  ok            6       83964    79282    87932
X-06  ok            6       81203    76622    85086
X-07  stopped_well  6       -        -        -
X-08  ok            6       87620    82807    91700
X-09  ok            6       85117    80393    89120
X-10  ok            6       98991    93780    103407
X-11  ok            6       86408    81638    90451
X-12  ok            6       74714    70374    78392
(columns blank in these rows: outside_percent, computed, notes)

reasons:
- X-07: stopped: no oil in the month ending 2024-12-31; it has no forecast and is not in the total

used: as_of=2025-01-10; cutoff=2024-12-31; months=(6,); range=80 %; months_after_cutoff_ignored=0; past_forecasts=every month; centre_6_months=last_rate_mix
```

**Read it.** The range should hold 80 % of the time. `past_coverage` is how often it did on your own past: here 0.83, as intended. **Do not add the ranges of the wells**: use the one of the total.

**Then.** Give it as much history as you have. This workbook has eight years.

**When the number falls outside its own range**, the status is `centre_outside_range`. Past forecasts missed to one side, so the range moved and the number did not. Don't use the number alone: `outside_percent` says how far out it is. With only the last four years of this workbook, the 12-month forecast does this.

The range does not cover many wells stopping at once.

## How much diluent does each well need?

**Needs:** a recent test with oil and diluent, the gravity you want and the gravities of crude and diluent. If wells differ, give a `wells` table with `crude_api` and `diluent_api`.

```python
# --- diluent_need ---
print(field.diluent_need(tests, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                         compute_missing_rates=True))
```

```text
diluent_need: diluent for 16 API, stb/d, from tests up to 2025-01-10
12 wells, 12 rows: 10 ok, 1 oil_below_zero, 1 stopped_well
difference = injected - needed: negative means the well is short. excess and shortfall are summed apart. Gravities are predicted, not measured.

total:
wells  wells_left_out  crude_stb_day  needed_stb_day  injected_stb_day  difference_stb_day  excess_stb_day  shortfall_stb_day  pool_blend_api  notes
10     2               4746           1464            1056              -408                0               408                14.2            predicted_not_measured; shrinkage_ignored

well  status          test_date   crude_stb_day  needed_stb_day  injected_stb_day  difference_stb_day  blend_api  computed
X-10  ok              2025-01-05  557            172             109               -62.9               13.6       oil_rate_stb_day
X-08  ok              2025-01-03  523            161             107               -54.2               13.8       oil_rate_stb_day
X-06  ok              2025-01-01  509            157             105               -52.1               13.9       oil_rate_stb_day
X-04  ok              2024-12-30  500            154             103               -51.3               13.9       oil_rate_stb_day
X-12  ok              2025-01-07  517            159             111               -48.5               14.0       oil_rate_stb_day
X-11  ok              2025-01-06  500            154             110               -44.2               14.2       oil_rate_stb_day
X-09  ok              2025-01-04  488            151             108               -42.6               14.2       oil_rate_stb_day
X-03  ok              2024-12-29  412            127             102               -25.0               14.8       oil_rate_stb_day
X-02  ok              2024-12-28  381            118             101               -16.7               15.1       oil_rate_stb_day
X-01  ok              2024-12-27  359            111             100               -10.7               15.4       oil_rate_stb_day
X-05  oil_below_zero  2024-12-01  -              -               -                 -                   -          -
X-07  stopped_well    2024-11-03  -              -               -                 -                   -          -
(columns blank in these rows: notes)

reasons:
- X-05: contradiction in the test of 2024-12-31: its water and diluent are more than its liquid, so oil is below zero; correct it or set valid=False; last test with oil 2024-12-01 (463.4 stb/d)
- X-07: stopped: the latest sound test, 2025-01-02, reads zero speed; last producing test 2024-11-03

notes:
- predicted_not_measured: gravities are computed, not measured
- shrinkage_ignored: ideal volumes: slightly too little diluent is asked for

used: as_of=2025-01-10; target_api=16; crude_api=8.5; diluent_api=47; volume_method=ideal; maximum_test_age_days=90; compute_missing_rates=True; tests_after_as_of_ignored=0
```

**Read it.** `difference_stb_day` is injected minus needed: a negative value means that the well is short. `blend_api` is the gravity it reaches now.

**Then.** Measure the gravity of a real sample before you move diluent. These are predicted, and a small error in the crude gravity changes the need a lot. It does not say how much oil more diluent would bring.

## What was measured after each job?

**Needs:** a `jobs` table with `well` and `job_date`, and rates from `tests` or from `monthly`. At least 6 oil rates before the job over 30 days or more, and 2 tests or one full month after it. With 5 or more wells without a job, what the whole field did is removed.

```python
# --- job_outcomes ---
events = pl.DataFrame(schema={"well": pl.String, "date": pl.Date, "kind": pl.String})  # nothing else changed
after = field.job_outcomes(jobs, as_of=TODAY, review_days=120, monthly=months, events=events)
print(after.rows.select("well", "job_date", "status", "baseline_oil_rate_stb_day", "gain_oil_rate_stb_day"))
print(after.rows.select("measured_days", "measured_gain_oil_bbl", "other_events"))
```

```text
shape: (1, 5)
┌──────┬────────────┬─────────────────────┬───────────────────────────┬───────────────────────┐
│ well ┆ job_date   ┆ status              ┆ baseline_oil_rate_stb_day ┆ gain_oil_rate_stb_day │
│ ---  ┆ ---        ┆ ---                 ┆ ---                       ┆ ---                   │
│ str  ┆ date       ┆ str                 ┆ f64                       ┆ f64                   │
╞══════╪════════════╪═════════════════════╪═══════════════════════════╪═══════════════════════╡
│ X-10 ┆ 2024-08-20 ┆ value_without_range ┆ 443.5                     ┆ 115.3                 │
└──────┴────────────┴─────────────────────┴───────────────────────────┴───────────────────────┘
shape: (1, 3)
┌───────────────┬───────────────────────┬──────────────┐
│ measured_days ┆ measured_gain_oil_bbl ┆ other_events │
│ ---           ┆ ---                   ┆ ---          │
│ i64           ┆ f64                   ┆ str          │
╞═══════════════╪═══════════════════════╪══════════════╡
│ 91            ┆ 10496.4               ┆ none listed  │
└───────────────┴───────────────────────┴──────────────┘
```

**Read it.** The baseline is fixed at the job date, and the gain is the measured rate minus that baseline. `value_without_range` is the normal answer here: no range for a gain passed its test on public data, so none is given.

**Then.** Give `events`, the other changes of the wells, so that a gain is not credited to the wrong job. An empty table says that there were none.

**It does not say that the job worked.** That is for the engineer who signed it.

## Limits

The numbers are those of the one-well functions, and so are their limits: [`last_test`](python-api/last_test.md), [`changes`](python-api/changes.md), [`forecast_range`](python-api/forecast_range.md), [`diluent_plan`](python-api/diluent_plan.md), [`quality`](python-api/quality.md) and [`outcome`](python-api/outcome.md).
