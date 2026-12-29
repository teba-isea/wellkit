# Contract field

## Purpose

**Experimental** (see [status](../docs/status.md#experimental)): not validated against measurements.

`wellkit.field` answers six questions about a whole field from tables with the standard columns of
`wellkit._table_columns`. Every function takes Polars or pandas tables and returns
`FieldAnswer(rows, total, used)`.

## Equations and sources

The module adds no method. Each number is that of a one-well function, whose contract holds its
equations, domain, source and uncertainty:

| function | numbers computed by | contracts |
|---|---|---|
| `rates_now` | `last_test.suggest_age_limits`, `learn_misses`, `rate_now` | [workflow-controls](workflow-controls.md) |
| `rate_changes` | `quality.repeatability`, `changes.rate_state`, `explain_change` | [workflow-controls](workflow-controls.md) |
| `forecast` | `production.back_forecast_horizons`, `forecast_monthly_with_activity`, `forecast_range.monthly_forecast_ranges` | [forecast-limits](forecast-limits.md) |
| `diluent_need` | `diluent_plan.diluent_balance` | [diluent](diluent.md) |
| `suspect_tests` | `quality.check_tests`, `last_test.compare_new_test` | [workflow-controls](workflow-controls.md) |

The one exception is the uptime of `rate_changes` when a test has none and `monthly` is given:
`uptime = producing_days / days of the month`, of the month of the test when it is complete and has
ended by `as_of`, else of the month before. It is dimensionless, in (0, 1], and is named in
`computed`. It takes the running time of that month as that of the test, so a stop inside an
incomplete month is seen a month late.

## Rules of the layer

- Units are those of the columns: stock-tank barrels per day, surface barrels, psi, rpm, degrees API.
- Tests, readings and months dated after `as_of` are not read. `suspect_tests` has no `as_of`.
- Every well of the table has a row in every answer (`suspect_tests`: every test). `status` is `ok`
  or the code of the refusal and `reason` its sentence. A problem of the call raises `WellkitError`.
- A well is stopped when its latest sound test that says anything of production reads a zero speed, or
  zero in every rate it reports, or a reading not older than that test gives speed 0 (an older one says nothing); `forecast` uses
  the last month with no oil. The first five questions then say `stopped_well` with no rate, range or
  forecast, name the last producing test, and leave the well out of totals.
- A well has no oil when the latest sound test that measured oil (or reports water cut 1) read zero while
  water or liquid was above zero. Questions that need oil say `no_oil` with no rate and out of totals,
  and name the last test with oil; liquid questions answer and carry the note `no_oil`. A stopped well
  is reported as stopped.
- A test whose water and diluent are more than its liquid gives oil below zero: a contradiction. The
  questions that need oil say `oil_below_zero`, as with no oil, until it is corrected or `valid=False`.
- An impossible test takes no part in this. When one newer than the stop, or than the test without oil,
  shows production, the refusal stays and its reason names that test: the well may have restarted, so
  correct it or test again.
- One rule chooses the test in every question (`_kernels/chosen_test.py`): the newest sound one with what
  the question needs. A rejected or impossible test gives no value, speed or last producing test. Records of one date conflict only when they differ in what it reads; then the row
  says `conflicting_tests` and shows neither, also when that date is only the last producing test or the
  last test with oil: the reason then names the date and no rate. The order of the rows of a table
  never matters. A newer test that could not serve is said in the row.
- The state of a well is settled before the question (`_kernels/field/state.py`), and refuses in one
  order: a row that cannot be read, stopped, no oil or oil below zero where oil is asked, an impossible
  latest measurement. `forecast` has its own states, of months; `job_outcomes` asks of a past date and
  refuses only for a row that cannot be read.
- A reading gives the speed only when it is not older than the test used, and a later sound test that
  reports only a speed wins over it. When the records of the date that would give the speed disagree
  about it, none does: a rate is refused with `conflicting_tests`, or `conflicting_readings` for two
  readings of one time, and shows the last test as measured; the intake pressure needs no speed and
  leaves it blank. A reading after a stop does not lift it; the reason says the well
  may have restarted.
- `suspect_tests` chooses per well the rate compared: liquid with diluent when its valid and possible
  tests report it at least as often as oil, else oil. Tests not compared are counted with the reason.
- Codes of the layer itself: `stopped_well`, `centre_outside_range`, and `no_test`, `no_recent_test` and `missing_gravity` when the
  record route would not have been reached.
- A value the data allow is given even when its range or comparison is not: status
  `value_without_range` (`other_interval`, `need_only`), blank range, `range_reason` in words, never
  counted as `ok`. No range is borrowed. What each question needs is `_kernels/field/needs.py`.
  - `rates_now` without enough past comparisons: the last sound test, if at most 90 days old, times
    current speed / test speed (intake pressure: unchanged). Assumes rate proportional to speed; same
    units as the test.
  - `rate_changes` without close pairs: the change and causes with no error. Without what the causes
    need: the change of oil. With no test in the window: the nearest sound test outside it.
  - `forecast` without enough past forecasts: `production.forecast_monthly_with_activity` per well
    and their sum. The reason names everything the [range](forecast-range.md#inputs) lacks: wells, past
    forecasts, or periods that do not overlap. With a missing month: from the six or more contiguous
    months after it.
  - `diluent_need` without the diluent injected: the need of `diluent_plan.diluent_balance` alone.
- One verdict on each test serves all questions, that of [quality](quality.md#verdict-on-one-test). An
  impossible test feeds no value and teaches no range, and when it is the latest measurement of a well
  the row is refused (`negative_value`, `water_cut_above_one`, `unbalanced_test`). Of a doubtful one the
  value is given and the row names the doubt in `notes` and `reason` (`efficiency_above_one`,
  `gas_ratio_mismatch`, `pressure_order`, `negative_value`). No main cause is named for a zero change,
  for zero effects or when the efficiency of either test is doubtful.
- `suspect_tests` that cannot compare a test with its past still makes every check that needs none,
  lists in `checks` those its values allowed, and says `not_compared`.
- Defaults, all in `used`: `rate_changes` compares with a test 150 to 240 days earlier, the latest at
  most 90 days old; its errors come from pairs up to 45 days apart, with 1 % (speed), 3 % (pump
  constant) and 2 % (uptime) declared. They are not from a study. Age classes are at most 3. Gauge pressure is
  made absolute with 14.7 psi.
- A `forecast` range comes from past forecasts and can leave the forecast outside it. The number is
  not changed; the status of the well and of the total says `centre_outside_range`, and
  `coverage_not_checked` when there was too little history to check the range. These wells stay in the
  total.

**Job outcomes.** `job_outcomes` reads a `jobs` table (`well`, `job_date`; optionally `job_end_date`), the rates from `tests` or from `monthly`, never both, and an optional `events` table (`well`, `date`, `kind`, `end_date`). One row per job; the numbers are those of [job outcome](job-outcome.md), with the wells without jobs or events in the dates as cohort. A known gain is `value_without_range`, data that do not allow one are `not_known_yet`.

## Uncertainty

Ranges, errors and coverage are those of the functions named above. The layer adds none.

## Verification

`tests/test_field_questions.py` compares every number with the one-well functions with `==` on an
invented field of 36 wells, pandas input with Polars input, and the behaviour without Polars.
