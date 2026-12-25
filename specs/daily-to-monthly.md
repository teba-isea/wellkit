# Daily production to monthly volumes

## Status and scope

Stable. `production.monthly_volumes_from_daily` sums daily volumes by calendar month and gives the monthly forecast only the months in which every day is known. It reports every other month with the reason and the day counts. One call is one well or lease and one phase. It never estimates a day and never scales a volume. Wellkit defines the method. It reads no files, converts no units, allocates no lease volume to wells and handles no release dates.

## Inputs

- `days`: an iterable of `(date, volume)` pairs in any order. A day is a `datetime.date` without time. A volume is a finite nonnegative number or `None`, in any one unit.
- `through`: required `datetime.date`, the last day whose report should have arrived. With the last row in its place, a late report and an open month would look the same.
- `absent_day`: `"unknown"` (default) or `"closed"`.

## Rules

1. Rows dated after `through` are ignored, but a bad date in them is still refused.
2. A repeated day is refused, also when both values are equal: two equal rows can be one report loaded twice or two readings to add.
3. There is one row for each calendar month from the month of the first row to the month of `through`, with no gaps. In the month of `through` only the days up to `through` count.
4. A reported zero is a measurement: it counts as reported and adds 0.
5. A `None` is always unknown, whatever `absent_day` says.
6. An absent day is unknown by default. With `absent_day="closed"` it adds 0, but only between the first and the last row read, and only in a month that has at least one row. Days before the first row and after the last one stay unknown. It is still counted in `absent_days`.
7. `exclusion` is the first that applies: `in_progress`, when `through` is before the month end; `no_reports`, when the month has no row; `missing_days`, when an unknown day remains; otherwise `None`.
8. `reported_volume` is `math.fsum` of the reported values, so the order of the rows does not change it. Excluded months keep it for audit.

## Outputs

`MonthlyTotals` holds `through`, `absent_day` and `months`. Each `MonthlyTotal` holds `month` (its first day), `reported_days`, `zero_days`, `null_days`, `absent_days`, `reported_volume` and `exclusion`. `reported_days + null_days + absent_days` is the number of days of the month up to `through`.

`history` is the tuple of `decline.MonthlyVolume` of the months whose `exclusion` is `None`, for a surface volume in bbl. For gas, use `reported_volume` of those months. `as_of` is the last month end on or before `through`. Both are Python properties and are not in the JSON envelope.

If every month is excluded, `history` is empty and the forecast refuses it with `insufficient_data`.

## Rejections

A refusal about a row names its position, as `days[3]`, and its value.

| Code | Field | Condition |
| --- | --- | --- |
| `invalid_observation` | `days` | Not an iterable, or a row that is not a pair |
| `date_required` | `days`, `through` | Not a `date` without time |
| `duplicate_date` | `days` | Repeated day on or before `through` |
| `invalid_volume` | `days` | Negative, NaN, infinite, boolean or not a number. A pandas NaN must become `None` first |
| `invalid_options` | `absent_day` | Another value |
| `insufficient_data` | `days` | No row on or before `through` |
| `numeric_range` | `days` | A month's sum is outside the floating-point range |
| `calendar_domain` | `through` | `through` is in December 9999. Reading `as_of` when no month end exists, in January of year 1 |

A negative volume stops the call because only the caller can place a correction to an earlier month.

## Limits and uncertainty

The sum of the reported values has no more uncertainty than the values themselves, which Wellkit does not check. The function cannot tell whether an absent day was a closed well or a lost report, so the caller declares it. A well that started in the middle of a month loses that month unless the caller sends zeros for the earlier days.

A month left out after the peak matters to `production.forecast_monthly_with_fallback`: its curve fails with `missing_month` and it uses the recent rate. The caller can declare `"closed"` when that is true, or add a row for the day with their own estimate, which is then their data.

Completing a nearly complete month is not done. The evidence for a completion rule is not enough.

## Cases and acceptance

[The cases](cases/daily-to-monthly.json) hold a worked example and the limit cases, with expected values worked by hand. [The independent check](../evaluation/evaluate_daily_to_monthly.py) compares synthetic inputs with an oracle that walks each day with `calendar.monthrange`.

## Sources and decisions

Wellkit defines the method: a calendar sum with a declared treatment of absent days. No external formula is used. Nothing is estimated, so the field-data requirement of the [stability policy](../docs/stability.md#promotion-to-stable) does not apply.
