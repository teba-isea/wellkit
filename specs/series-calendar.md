# Series: explicit calendar

## Status and scope

Python >=3.11 contract and implementation for the four capabilities listed
below, with standard library and synthetic data. It does not claim parity with
another product or alter Arps. The spec does not modify TODO inventory status.

- Grouping observations by calendar periods.
- Shifting and taking the difference between calendar dates.
- Elapsed time in days and months, without compressing gaps.
- Normalizing volume to rate by calendar days.

## Inputs and API

Records and calendar operations are imported from `wellkit.series`.
All Python dates must be exactly `datetime.date`: `datetime`, strings and null
values are rejected; no hour or local zone is inferred. Proleptic Gregorian
calendar, years 1..9999. In JSON dates are ISO `YYYY-MM-DD` and the consumer
converts them through `date.fromisoformat`.

`Period(start, stop)` is a positive half-open interval `[start, stop)`.
`days` returns its integer duration in calendar days. It can represent a month,
a year or an explicit window of arbitrary duration; frequency or coverage is not
inferred from rows.

`group_observations(observations, *, periods)` receives iterables of
`(date, value)` pairs and of `Period`. Periods must be ordered and non-overlapping;
they may leave gaps. Every observation must belong to a period; rows outside
coverage are not silently filtered. A tuple of `PeriodGroup(period, observations)`
is returned in period order; each set is a tuple ordered by date with stable input
order for repeated dates. Opaque values: zeros, `None`, metadata and duplicates
are preserved without interpreting, copying or reducing them. Empty periods
produce empty tuples, never invented rows. With no periods and no observations it
returns `()`.

`shift_date(at, *, months=0, days=0, month_end=...)` requires integer offsets
(not booleans) and an explicit `"clip"` or `"raise"` policy. It shifts months
directly from the original date, then days. `clip` adjusts to the last day of the
target month only when the original day does not exist; `raise` rejects that
case. Month-end does not persist: 2024-02-29 + one month = 2024-03-29.
2024-01-31 + two months = 2024-03-31; two one-month calls may differ.

`difference_dates(start, stop, *, month_end=...)` returns
`CalendarDifference(months, days)`. It starts from the index difference
`12*año + mes`, shifts directly from `start` and reduces one month in the
forward direction if that candidate overshoots the destination. Remaining days
are the date subtraction. It always reconstructs the destination exactly with
`shift_date(start, months=resultado.months, days=resultado.days,
month_end=política)`. With `raise`, a candidate with a non-existent day is
rejected, even if another decomposition could be constructed. The difference is
directed, not necessarily antisymmetric: 31 January → 29 February 2024 = (1, 0),
the reverse = (0, -29). It is not a count of constant-length months.

`elapsed_time(start, stop)` returns signed `ElapsedTime(days, months)`.
Days are exact date subtraction, without consulting observations. For months,
dates are oriented from smaller to larger, direct monthly anniversaries are
counted from the first with `clip` adjustment, and
`días residuales / días entre aniversarios adyacentes` is added. The sign is
inverted if `stop < start`; this measure is antisymmetric. Example: 2024-01-31 →
2024-03-15 = 44 days and `1 + 15/31` months. Neither 30, 30.4375 nor a 365-day
year is used as a fixed denominator; no absent month compresses the time axis.

`average_daily_rate(volume, *, period, volume_unit)` receives a non-negative
measured volume finite `int` or `float` (not boolean) and a non-empty volume unit
label. It returns `AverageDailyRate(period, volume, volume_unit,
calendar_days, average_rate, rate_unit)`, with `average_rate = volume / period.days`
and label `volume_unit + "/day"`. Units such as `bbl` and `m3` are declared by
the caller; the label is not dimensionally validated and units are not converted.
The volume must cover the complete declared interval. Operating days,
measurement exposure or completeness are not inferred from observations. Measured
zero produces zero rate; an absent volume is rejected. Multi-month windows include
all their days, even if no historical rows exist in interior months.

## Rejections and precision

Total failures through `SeriesError`, without partial results or session state.
The following messages are stable codes for documented-shape inputs:

| Code | Condition |
| --- | --- |
| `date_required` | Date not exactly `date` |
| `invalid_period` | Empty or inverted interval |
| `period_required` | Incompatible period object |
| `unordered_or_overlapping_periods` | Unordered or overlapping periods |
| `observation_outside_periods` | Date in a gap or outside intervals |
| `integer_offset_required` | Non-integer or boolean offset |
| `invalid_month_end_policy` | Policy other than clip/raise |
| `day_unavailable` | Non-existent day under raise policy |
| `date_out_of_range` | Shift outside 1..9999 |
| `invalid_volume` | Unaccepted type, negative, non-finite or non-representable |
| `volume_unit_required` | Non-textual, empty or whitespace-only label |

Omitting required arguments raises Python `TypeError`. Malformed iterables or
pairs keep normal Python errors. Grouping periods are validated first, then all
dates, then coverage. Rate validates period, label and volume in that order.
Dates and days are exact; fractional months and rates use Python `float` with its
rounding and possible underflow. Decimal precision or uncertainty propagation is
not promised. Grouped values keep their original references.

## Synthetic cases and acceptance

Interoperable fixture: [cases/series-calendar.json](cases/series-calendar.json),
declared version, unique identifiers, ISO dates, finite JSON numbers and literal
expected results. It includes leap February of 29 days, normal February of 28,
the 2100 secular exception, measured zero, absent March, half-open boundary,
negative shift, month-end, fractions and explicit rejection.
Example results are obtained by counting calendar days and dividing synthetic
volumes, without vendor software or data. Exact comparison for dates/days/groupings;
absolute tolerance `1e-12` for fractional examples. Tests add difference
reconstruction, invalid coverage, ordering, overlap, stable duplicates, units,
non-finite values, overflow and `date.min`/`date.max` limits.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m unittest discover -s tests -p test_series_calendar.py -v
```

The installed validation runs in a clean venv from outside the checkout, with
`python -I`, confirms that the module comes from `site-packages`, and loads the
suite and fixture by absolute path. Command and result evidence is kept in the
Cloud environment. Windows, macOS and other Python versions were not verified;
hosted GitHub Actions remain subject to the billing block.

## Sources and decisions

- [Python: datetime.date and date arithmetic](https://docs.python.org/3/library/datetime.html#date-objects):
  basis of Gregorian dates without time component, comparison and subtraction.
- [Python: calendar.monthrange](https://docs.python.org/3/library/calendar.html#calendar.monthrange):
  month length and leap-year handling.

Method defined by Wellkit: half-open intervals, clip/raise policy, directed
decomposition and fractional months by anniversaries are explicit Wellkit
contract decisions, not attributed as universal conventions to the sources.
There is no import or modification of the Arps implementation. The empty
`__init__.py` of `series` allows including the new module with existing
`namespaces=false`.
