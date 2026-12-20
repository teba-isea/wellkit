# `wellkit.typewell`

Builds a type well from monthly well histories. It aligns each completion on an anchor month, computes P10/P50/P90 by relative month, fits sample distributions, reads event values on explicit dates and forecasts the P50 well with the monthly exponential decline.

```python
from wellkit import typewell
```

## Shared rules

- A completion is identified by a non-blank `completion_id` string.
- Calendar months are `datetime.date` values on day 1. Relative months are signed integers named `offset_months`.
- `None` is a missing value. A measured zero is a value and is never treated as missing.
- Nothing is imputed. A month without rows stays absent and a percentile without enough wells stays `None`.
- Every rejection raises `wellkit.WellkitError`. Rejections from this module carry a stable `code`, such as `duplicate_month` or `invalid_mode`, listed in each spec. The [stable code catalog](error-codes.md) includes errors propagated by `forecast_p50`.
- Results are frozen dataclasses. See [serialization](serialization.md) for JSON envelopes.

The usual pipeline is `align`, then `monthly_percentiles` or `forecast_p50` on the aligned rows.

## `align(observations, anchor, *, factors) -> tuple[AlignedObservation, ...]`

Gives every calendar month of each completion a signed offset from that completion's anchor month. It also divides each value by a fixed factor per completion. Null rows, zeros and calendar gaps are kept. Rows come back sorted by completion, then by month.

Input record `MonthlyValue(completion_id, month, value)`. `month` is a month start. `value` is a nonnegative finite number or `None`, in any unit the caller keeps consistent.

| Anchor spec | Offset zero is |
| --- | --- |
| `FirstValid()` | The earliest month with a non-null value. A measured zero counts. |
| `Peak()` | The earliest month holding the completion's maximum value. |
| `EventMonth(months={"A": date(2024, 2, 1), ...})` | The supplied month start for each completion. It may fall in a gap or outside the history. The keys must match the input completions exactly. |

`factors` is required. Pass `None` to leave values unscaled (factor 1.0), or a dict with one positive finite divisor per input completion, for example lateral length or proppant mass.

`AlignedObservation` fields:

| Field | Meaning |
| --- | --- |
| `completion_id`, `month` | The input row. |
| `anchor` | The completion's anchor month. |
| `offset_months` | Signed whole months from `anchor` to `month`. |
| `value` | The input value, unchanged. |
| `normalized_value` | `value / factor`, or `None`. |
| `factor` | The divisor used. |

Rejections: `duplicate_month`, `invalid_month`, `invalid_value`, `no_valid_observation` (an all-null completion under `FirstValid` or `Peak`), `event_keys`, `factor_keys`, `invalid_factor`, `invalid_mode` (an anchor that is not one of the three specs), `empty_input`.

```python
from datetime import date

history = [
    typewell.MonthlyValue("A", date(2024, 1, 1), 248.0),
    typewell.MonthlyValue("A", date(2024, 2, 1), 232.0),
    typewell.MonthlyValue("A", date(2024, 3, 1), 248.0),
    typewell.MonthlyValue("B", date(2024, 3, 1), 310.0),
    typewell.MonthlyValue("B", date(2024, 4, 1), 290.0),
    typewell.MonthlyValue("B", date(2024, 5, 1), 310.0),
    typewell.MonthlyValue("C", date(2024, 2, 1), 372.0),
    typewell.MonthlyValue("C", date(2024, 3, 1), 348.0),
    typewell.MonthlyValue("C", date(2024, 4, 1), 372.0),
]
aligned = typewell.align(history, typewell.FirstValid(), factors=None)
[(r.completion_id, r.month.isoformat(), r.offset_months) for r in aligned[3:6]]
# [('B', '2024-03-01', 0), ('B', '2024-04-01', 1), ('B', '2024-05-01', 2)]
```

Spec: [typewell-alignment](../../specs/typewell-alignment.md).

## `monthly_percentiles(observations, *, min_count) -> tuple[MonthlyPercentiles, ...]`

Exceedance P10, P50 and P90 for each relative month. P10 is the high case: it is the 90th percentile of the sample, with linear interpolation between order statistics. Null and non-finite values do not count. Zero counts.

Input record `OffsetValue(completion_id, offset_months, value)`, one per completion and relative month, all in one unit. Build it from `align` with `typewell.OffsetValue(r.completion_id, r.offset_months, r.normalized_value)`.

`min_count` is required: the minimum number of valid values a month needs before it gets percentiles.

`MonthlyPercentiles(offset_months, count, p10, p50, p90)`. `count` is the number of valid values. Below `min_count` the three percentiles are `None`. Values keep the input unit. Only months present in the input appear.

Rejections: `invalid_min_count`, `duplicate_month`, `invalid_value` (negative values, `bool`, non-numbers), `invalid_month`, `empty_input`.

```python
rows = [typewell.OffsetValue(r.completion_id, r.offset_months, r.normalized_value)
        for r in aligned]
typewell.monthly_percentiles(rows, min_count=3)[1]
# MonthlyPercentiles(offset_months=1, count=3, p10=336.40000000000003, p50=290.0, p90=243.60000000000002)
```

Spec: [typewell-statistics](../../specs/typewell-statistics.md).

## `empirical_cdf(values) -> EmpiricalCDF`

The right-continuous empirical distribution of a sample: `cdf(x)` is the share of values at or below `x`. Repeated values keep their weight. `None` and non-finite values are dropped.

`EmpiricalCDF(sample)` holds the sorted finite sample. Call `.cdf(x)` for a probability in [0, 1].

Rejections: `empty_sample` when no finite value remains, `invalid_value`, `invalid_query` (NaN or non-number `x`).

```python
typewell.empirical_cdf([30, 10, 20, 20, None]).cdf(20)
# 0.75
```

Spec: [typewell-statistics](../../specs/typewell-statistics.md).

## `fit_normal_cdf(values) -> NormalCDF`

Fits a normal distribution by maximum likelihood. `sigma` is the population standard deviation (divides by n). `None` and non-finite values are dropped.

`NormalCDF(count, mean, sigma)` in the sample's unit. Call `.cdf(x)` for a probability.

Rejections: `empty_sample`, `zero_variance` when every value is equal, `fit_domain` when the estimates overflow.

```python
normal = typewell.fit_normal_cdf([-1, 1, None])
normal, normal.cdf(1)
# (NormalCDF(count=2, mean=0.0, sigma=1.0), 0.8413447460685429)
```

Spec: [typewell-statistics](../../specs/typewell-statistics.md).

## `fill_events(events, method, *, queries, completion_ids) -> tuple[EventValue, ...]`

Reads a numeric event series, such as a choke setting, at midnight of each query date for each listed completion. It does not align or resample.

Input record `NumericEvent(completion_id, at, value)`. `at` is a naive `datetime` in a calendar the caller keeps common. `value` is finite or `None`. A null event is an unavailable candidate: it does not reset a carried value. `queries` are unique `datetime.date` values. `completion_ids` lists the cohort explicitly. A listed completion without events gets `None` everywhere.

| Method spec | Value at a query |
| --- | --- |
| `Exact()` | The event at that exact midnight, else `None`. |
| `Previous()` | The latest available event at or before the query. |
| `Next()` | The earliest available event at or after the query. |
| `NextThenPrevious()` | `Next()`, and `Previous()` only when nothing follows. |
| `Linear(fallback=...)` | Time-weighted interpolation between the two available events around the query. No extrapolation. `fallback` is required: `"none"`, `"next"`, `"previous"` or `"next_then_previous"`. It picks a neighbour when one side is missing, only inside the completion's observed time span. |

`EventValue(completion_id, date, value)`, sorted by completion and then date.

Rejections: `unknown_completion`, `duplicate_event`, `duplicate_query`, `duplicate_completion`, `invalid_time` (timezone-aware or not a `datetime`), `invalid_query`, `invalid_value`, `invalid_fallback`, `invalid_mode` (a method that is not one of the specs).

```python
from datetime import datetime

events = [typewell.NumericEvent("A", datetime(2024, 1, 2, 12), 0.0),
          typewell.NumericEvent("A", datetime(2024, 1, 4, 12), 16.0)]
queries = [date(2024, 1, 3), date(2024, 1, 4), date(2024, 1, 5)]
[v.value for v in typewell.fill_events(events, typewell.Linear(fallback="none"),
                                       queries=queries, completion_ids=["A"])]
# [4.0, 12.0, None]
[v.value for v in typewell.fill_events(events, typewell.Previous(),
                                       queries=queries, completion_ids=["A"])]
# [0.0, 0.0, 16.0]
```

Spec: [typewell-events](../../specs/typewell-events.md).

## `forecast_p50(observations, *, value_unit, base_month, min_count, fit_start, fit_stop, as_of, months, max_decline_per_day=1.0) -> P50Forecast`

Computes the monthly P50 series, places it on the calendar and fits the monthly exponential Arps decline to it. It then projects whole calendar months.

Arguments:

| Argument | Meaning |
| --- | --- |
| `observations` | `OffsetValue` rows holding full-month volumes. |
| `value_unit` | Must be `"bbl"`. It is the only unit the decline fit accepts. |
| `base_month` | The calendar month start that offset zero maps to. |
| `min_count` | As in `monthly_percentiles`. |
| `fit_start`, `fit_stop` | Month starts bounding the fit window `[fit_start, fit_stop)`. Months without a P50 are skipped, not filled. |
| `as_of` | A month end at or after the fit window and the last historical month. The projection starts the next day. |
| `months` | Number of whole months to project, zero or more. |
| `max_decline_per_day` | Upper bound of the decline search, 1/day. Default 1.0. A fit that reaches it fails. |

`P50Forecast` fields:

| Field | Meaning |
| --- | --- |
| `history` | `P50History(month, offset_months, count, volume_bbl)` for every relative month present. `volume_bbl` is `None` when coverage is below `min_count`. |
| `fit_data` | The months that entered the fit. |
| `fit_result` | A `decline.MonthlyFit`: an exponential `Arps` `model` (b = 0), `sse_bbl2`, `max_decline_per_day`, `at_zero_boundary` and `identification`. |
| `projection` | One row at `as_of` with zero volume and the rate at the start of the next day, then one row per projected month: `month_end`, `volume_bbl` (period volume), `cumulative_bbl`, `rate_bbl_day` (instantaneous rate at the end of the month). |

`projection` rows are `decline.ForecastRow` records. `fit_result` has the same shape as the result of `decline.fit_monthly` with `decline.Exponential()`. See [decline.md](decline.md).

Rejections: `unsupported_unit`, `invalid_month`, `invalid_window`, `invalid_as_of`, `invalid_months`, `projection_overlap`, `calendar_domain`, `invalid_decline_limit`, the percentile codes above, and the decline fit's own errors. A measured zero P50 inside the fit window, or fewer than three P50 months, makes the fit fail.

```python
result = typewell.forecast_p50(
    rows, value_unit="bbl", base_month=date(2024, 1, 1), min_count=3,
    fit_start=date(2024, 1, 1), fit_stop=date(2024, 4, 1),
    as_of=date(2024, 3, 31), months=2)
[r.volume_bbl for r in result.history]
# [310.0, 290.0, 310.0]
result.fit_result.model
# Arps(anchor=datetime.date(2024, 1, 1), q0_bbl_day=10.0, decline_per_day=0.0, b=0.0)
[(r.month_end.isoformat(), r.volume_bbl, r.cumulative_bbl) for r in result.projection]
# [('2024-03-31', 0.0, 0.0), ('2024-04-30', 300.0, 300.0), ('2024-05-31', 310.0, 610.0)]
```

The P50 volumes match a constant 10 bbl/day over 31, 29 and 31 days, so the fit returns that rate with zero decline.

Spec: [typewell-forecast](../../specs/typewell-forecast.md).

## Transfer a cohort to a common calendar

`cohort_volumes(observations, anchor, *, base_month, preserve) -> tuple[OffsetValue, ...]` accepts complete monthly volumes as `MonthlyValue`. Supply the same first-of-month `base_month` to `forecast_p50`. Set `preserve="volume"` to retain each source volume or `preserve="daily_rate"` to scale each volume by destination days divided by original calendar days. Zeros and missing values retain their meaning. Choose the cohort and remove observations beyond the historical cutoff before computing a peak anchor. The offset values have the original volume unit. Only bbl are accepted by the subsequent P50 forecast.

[Calendar example](../../examples/typewell_calendar.py) · [Derivation](../../specs/workflow-controls.md)
