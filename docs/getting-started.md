# Getting started: from a workbook to today's oil

[Back to the README](../README.md)

For a production engineer with pumped wells, a workbook of well tests and basic Python. In five steps you clean the workbook, find the tests to check, and see what each well makes today and which wells lost oil.

All numbers are invented. The workbook is [field.xlsx](../examples/field.xlsx) and the whole script is [getting_started.py](../examples/getting_started.py). Save both in one folder and run the script, or run the blocks below in order.

Install Wellkit with what it needs to read spreadsheets:

```sh
python -m pip install "wellkit[tables]"
```

`field` and `tables` are experimental: [what they were checked against](status.md).

## Before you start

- **Rates** are stock-tank barrels per day and **pressures** are psi.
- **Water cut** is a fraction of something: of the whole stream with diluent, or of oil plus water. You say which. It changes the oil.
- **You don't need an oil column.** With `compute_missing_rates=True`, Wellkit computes oil from liquid, water cut and diluent.
- **A blank means not reported.** Never write 0 for a blank: 0 means that the well made nothing.

## 1. Open the workbook

`read_raw` reads the sheet without changing anything. `match_columns` shows how each header was understood.

```python
"""From a workbook of well tests to today's oil and the wells that lost it. Guide: docs/getting-started.md."""

# --- Step 1: open the workbook ---
from datetime import date
from pathlib import Path

import polars as pl

from wellkit import field, tables

WORKBOOK = Path(__file__).with_name("field.xlsx")  # beside this script; put the path of yours here
TODAY = date(2025, 1, 10)

raw = tables.read_raw(WORKBOOK, sheet="Tests", header_rows=3)  # the headers are in row 3
print(tables.match_columns(raw, "tests").select("header", "column", "status"))
```

```text
shape: (9, 3)
┌──────────────────────────┬──────────────────────────────┬───────────┐
│ header                   ┆ column                       ┆ status    │
│ ---                      ┆ ---                          ┆ ---       │
│ str                      ┆ str                          ┆ str       │
╞══════════════════════════╪══════════════════════════════╪═══════════╡
│ Well                     ┆ well                         ┆ ok        │
│ Date                     ┆ date                         ┆ ok        │
│ RPM                      ┆ speed_rpm                    ┆ ok        │
│ Gross (BPD)              ┆ null                         ┆ ambiguous │
│ Water cut %              ┆ water_cut                    ┆ ok        │
│ Diluent (BPD)            ┆ diluent_rate_stb_day         ┆ ok        │
│ PIP (psig)               ┆ intake_pressure_psi          ┆ ok        │
│ Displacement (bbl/d/rpm) ┆ displacement_bbl_day_per_rpm ┆ ok        │
│ Remarks                  ┆ null                         ┆ not_used  │
└──────────────────────────┴──────────────────────────────┴───────────┘
```

Two headers need a look. `Remarks` is not a standard column, so it is left out. `Gross (BPD)` is **ambiguous**: it can include the diluent or not, and Wellkit does not guess.

## 2. Clean it

Settle the doubt with `columns`, and say with `constants` what the sheet does not.

```python
# --- Step 2: clean it ---
cleaned = tables.clean(
    raw, "tests",
    columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},  # measured at surface, diluent included
    constants={"water_cut_basis": "with_diluent",  # the cut is of that whole stream
               "diluent_injection": "below_pump"})
print(cleaned)
print(cleaned.set_aside.select("source_row", "reason", "Well"))
tests = cleaned.rows
```

```text
170 rows read: 167 accepted, 3 set aside
  set aside: 1 repeated_row, 1 speed_rpm:not_a_number, 1 total_row
  cells changed: 183 (167 basis_from_unit, 334 constant, 17 date_dmy, 1 missing_marker, 165 unit % / 100)
  CHECK row 81 could not be read (X-06 | 2024-06-05 | 155/160 | 693.2 | 10.6 | 105 | 358 | 5); 91 accepted row(s) follow it: check that they belong to the same table
  headers not used: 'Remarks'
shape: (3, 3)
┌────────────┬────────────────────────┬───────┐
│ source_row ┆ reason                 ┆ Well  │
│ ---        ┆ ---                    ┆ ---   │
│ i64        ┆ str                    ┆ str   │
╞════════════╪════════════════════════╪═══════╡
│ 34         ┆ repeated_row           ┆ X-03  │
│ 81         ┆ speed_rpm:not_a_number ┆ X-06  │
│ 173        ┆ total_row              ┆ TOTAL │
└────────────┴────────────────────────┴───────┘
```

No row disappears in silence. The sheet has 170 rows: 167 were accepted and 3 were set aside, each with its reason: a row printed twice, a speed typed as `155/160`, and the total at the end. `CHECK` asks you to confirm that the rows after an unreadable one belong to the same table. Here they do.

If something cannot be settled, such as a date that may be day/month or month/day, `clean` stops and names the argument that settles it. [All the options of `tables`](python-api/tables.md).

## 3. Which tests should I check?

```python
# --- Step 3: which tests should I check? ---
print(field.suspect_tests(tests, compute_missing_rates=True))

# You looked at the field sheets. The last test of X-05 was typed in m3/d: reject it.
# The others are right, so they stay.
typed_wrong = (pl.col("well") == "X-05") & (pl.col("date") == date(2024, 12, 31))
tests = tests.with_columns(valid=~typed_wrong)
```

```text
suspect_tests: 7 of 167 tests to check, 14 not compared
12 wells, 167 tests: 147 ok, 13 not_compared, 6 outside_expected_range, 1 oil_below_zero, 1 stopped_well
153 of 167 tests compared with the earlier ones; 14 not compared: 12 first of its well, 2 without the value or speed compared.
Nothing was changed. Correct a value, drop the row or set valid=False, and ask again. A test outside expected_low to expected_high may be a real change of the well.

well  date        status                                  notes                   quantity             tested  expected_low  expected_high  checks
X-05  2024-12-31  oil_below_zero; outside_expected_range  -                       liquid_with_diluent  105     631           698            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-03  2024-08-31  outside_expected_range                  -                       liquid_with_diluent  675     693           757            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-03  2024-10-30  outside_expected_range                  -                       liquid_with_diluent  621     623           688            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-12  2024-09-09  outside_expected_range                  -                       liquid_with_diluent  774     686           756            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-12  2024-04-12  outside_expected_range                  -                       liquid_with_diluent  763     686           754            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-07  2024-04-07  outside_expected_range                  -                       liquid_with_diluent  704     636           701            repeats; negative_values; water_cut_limit; efficiency_limit; past_range
X-07  2025-01-02  stopped_well                            not_compared_with_past  liquid_with_diluent  -       -             -              repeats; negative_values
(7 of 167 rows shown; .rows holds all)
(columns blank in these rows: computed)

reasons:
- X-05: contradiction in the test of 2024-12-31: its water and diluent are more than its liquid, so oil is below zero; correct it or set valid=False; last test with oil 2024-12-01 (463.4 stb/d); does not fit the earlier tests of its well: the well changed or the test is wrong; test again
- X-03, X-12, X-07: does not fit the earlier tests of its well: the well changed or the test is wrong; test again
- X-07: stopped: the latest sound test, 2025-01-02, reads zero speed; last producing test 2024-11-03

notes:
- not_compared_with_past: not compared with the well's earlier tests

used: balance_tolerance=0.05; level=0.95; quantity=per well (column quantity); compute_missing_rates=True; age_limits_days=(60,)
```

The worst comes first. **A flag means "look", not "wrong".** Here:

- **X-05** is a typing error. The test gives less liquid than water plus diluent, which cannot be. It was typed in m3/d.
- **X-03** is real. Its pump is wearing out, so its tests fall below what the earlier ones expected.
- **X-12** and the first **X-07** test are ordinary scatter. At level 0.95, about 1 good test in 20 is flagged.
- **X-07** then stopped. It is listed so that you can confirm it.

A test marked `valid=False` stays in your table, and no question takes a value from it. [How tests and wells are judged](how-tests-are-judged.md).

## 4. What does each well make today?

```python
# --- Step 4: what does each well make today? ---
print(field.rates_now(tests, as_of=TODAY, compute_missing_rates=True))
```

```text
rates_now: oil on 2025-01-10, stb/d
12 wells, 12 rows: 7 ok, 4 ok with a warning (see notes), 1 stopped_well
oil_rate_stb_day is the last test brought to the current speed; low_ to high_ is the 80% range of what a test taken on 2025-01-10 would read, not of a true rate.

well  status        notes                                                oil_rate_stb_day  low_oil_rate_stb_day  high_oil_rate_stb_day  last_test_stb_day  test_date   age_days  speed_rpm  speed_from  speed_date
X-01  ok            own_well_in_range; last_test_outside_expected_range  359               346                   366                    359                2024-12-27  14        150        last_test   2024-12-27
X-02  ok            own_well_in_range; last_test_outside_expected_range  381               368                   389                    381                2024-12-28  13        155        last_test   2024-12-28
X-03  ok            own_well_in_range                                    412               397                   420                    412                2024-12-29  12        160        last_test   2024-12-29
X-04  ok            own_well_in_range                                    500               482                   510                    500                2024-12-30  11        150        last_test   2024-12-30
X-05  ok            own_well_in_range                                    463               447                   473                    463                2024-12-01  40        155        last_test   2024-12-01
X-06  ok            own_well_in_range; last_test_outside_expected_range  509               491                   520                    509                2025-01-01  9         160        last_test   2025-01-01
X-07  stopped_well  -                                                    -                 -                     -                      489                2024-11-03  68        -          -           -
X-08  ok            own_well_in_range                                    523               504                   533                    523                2025-01-03  7         155        last_test   2025-01-03
X-09  ok            own_well_in_range; last_test_outside_expected_range  488               470                   498                    488                2025-01-04  6         160        last_test   2025-01-04
X-10  ok            own_well_in_range                                    557               537                   568                    557                2025-01-05  5         180        last_test   2025-01-05
X-11  ok            own_well_in_range                                    500               482                   510                    500                2025-01-06  4         155        last_test   2025-01-06
X-12  ok            own_well_in_range                                    517               498                   527                    517                2025-01-07  3         160        last_test   2025-01-07
(same in all rows shown: computed=oil_rate_stb_day)

reasons:
- X-01: the test of 2024-12-27 reads 359, outside 365.5 to 386.8 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it
- X-02: the test of 2024-12-28 reads 381.4, outside 390.4 to 413 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it
- X-06: the test of 2025-01-01 reads 509.4, outside 473.8 to 501.2 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it
- X-07: stopped: the latest sound test, 2025-01-02, reads zero speed; last producing test 2024-11-03
- X-09: the test of 2025-01-04 reads 488.1, outside 459 to 485.5 expected from the tests before it at level 0.8: either the well changed or the test is wrong. The value given follows this test; test again before relying on it

notes:
- own_well_in_range: the range includes earlier misses of this well
- last_test_outside_expected_range: the test used does not fit the earlier ones: test again

used: as_of=2025-01-10; quantity=oil; level=0.8; compute_missing_rates=True; tests_after_as_of_ignored=0; age_limits_days=(60,); past_misses=152
```

How to read a row:

- `oil_rate_stb_day` is the last test brought to the current speed. X-05 uses its test of 1 December, because you rejected the later one.
- `low_` to `high_` is what **a new test** would read 80 % of the time. It is not a range of the true rate, and it does not say that the pump is well.
- `last_test_outside_expected_range` means that the last test does not fit the earlier ones. For X-01 and X-02 that is pump wear. For X-06 and X-09 it is scatter: at level 0.8, about 1 good test in 5 is named. Test again before you act on the number.
- X-07 has no rate because it is stopped. `last_test_stb_day` shows what it last made.

## 5. Which wells lost oil, and why?

A test is taken while the well runs, so it does not see the days the well was closed. The `Months` sheet has the producing days, and with them downtime becomes one of the causes.

```python
# --- Step 5: which wells lost oil, and why? ---
months = tables.clean(tables.read_raw(WORKBOOK, sheet="Months"), "monthly").rows  # oil and days on
print(field.rate_changes(tests, as_of=TODAY, monthly=months, compute_missing_rates=True))
```

```text
rate_changes: net oil up to 2025-01-10, stb/d, largest loss first
12 wells, 12 rows: 6 ok with a warning (see notes), 5 ok, 1 stopped_well
change = after - before; error is one standard deviation; the cause columns add to the change. This is arithmetic, not proof of why. calendar_day counts downtime; producing_day does not.

well  status        notes                 before_date  after_date  before_stb_day  after_stb_day  change_stb_day  error_stb_day  main_cause  speed_stb_day  efficiency_stb_day  water_stb_day  diluent_stb_day  downtime_stb_day  rate_basis    computed
X-03  ok            -                     2024-08-01   2024-12-29  532             412            -120            17.8           efficiency  0              -95.7               -2.7           -21.5            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-12  ok            -                     2024-08-10   2025-01-07  532             417            -115            17.9           downtime    0              -8.17               -2.68          -2.3             -102              calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-02  ok            -                     2024-07-31   2024-12-28  470             381            -88.5           16.1           efficiency  0              -69.0               -2.41          -17.1            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-01  ok            -                     2024-07-30   2024-12-27  431             359            -72.3           15.1           efficiency  0              -55.5               -2.22          -14.7            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-11  ok            within_reading_error  2024-08-09   2025-01-06  519             500            -19.5           19.1           efficiency  0              -13.2               -2.86          -3.46            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-04  ok            within_reading_error  2024-08-02   2024-12-30  516             500            -16.2           19.0           efficiency  0              -10.5               -2.96          -2.73            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-09  ok            within_reading_error  2024-08-07   2025-01-04  502             488            -14.3           18.6           efficiency  0              -8.89               -2.88          -2.57            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-08  ok            within_reading_error  2024-08-06   2025-01-03  530             523            -7.12           19.6           water       0              -2.89               -3.03          -1.2             0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-05  ok            within_reading_error  2024-07-04   2024-12-01  469             463            -5.31           17.5           water       0              -1.6                -2.74          -0.968           0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-06  ok            within_reading_error  2024-08-04   2025-01-01  506             509            3.32            19.0           efficiency  0              5.6                 -2.85          0.568            0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-10  ok            -                     2024-08-08   2025-01-05  469             557            88.5            19.3           speed       93.3           -17.3               -3.01          15.6             0                 calendar_day  oil_rate_stb_day; water_rate_stb_day; uptime_fraction
X-07  stopped_well  -                     -            -           -               -              -               -              -           -              -                   -              -                -                 -             -
(zero in these rows: pump_displacement_stb_day)
(columns blank in these rows: rate_per_revolution_stb_day)

reasons:
- X-07: stopped: the latest sound test, 2025-01-02, reads zero speed; last producing test 2024-11-03

notes:
- within_reading_error: the change is at most twice its error: it may be noise

used: as_of=2025-01-10; min_days=150; max_days=240; maximum_test_age_days=90; balance_tolerance=0.05; relative_errors={displacement_bbl_day_per_rpm: 0.03, speed_rpm: 0.01, liquid_with_diluent_stb_day: 0.01425, water_fraction: 0.008628, diluent_rate_stb_day: 0, uptime_fraction: 0.02}; relative_errors_from=your close tests (rates, water), 1 % speed, 3 % pump constant, 2 % uptime; compute_missing_rates=True; tests_after_as_of_ignored=0
```

Each row compares the last test with one 150 to 240 days earlier. The cause columns add up to the change.

- **X-03, X-02 and X-01** lost oil because their pumps deliver less at the same speed.
- **X-12** lost as much as X-03, but its pump is fine: it was closed 6 days in each month.
- **X-10** gained, because its speed went up in August.
- `within_reading_error` marks changes too small to tell from the scatter of the tests. Don't chase them.

**The causes are arithmetic, not proof.** `efficiency` says that the pump delivered less than its constant times its speed. It does not say if that is wear, gas or a leak.

## Use your own workbook

1. Change `WORKBOOK`, `sheet` and `header_rows`.
2. Run step 1 and settle every header that is not `ok`.
3. Check the `constants`: they must be true for every row of your sheet.
4. Start with `suspect_tests`. The other answers are only as good as the tests.

## Where to go next

- [Forecast, diluent need and results of a job](field-questions.md): the other questions, one by one.
- [Rod torque and pump choice](pump-design.md) for one well.
- [Every module](python-api/README.md), and [what is released, experimental or measured](status.md).
