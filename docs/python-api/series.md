# `wellkit.series`

General tools for time series: calendar periods and date arithmetic, average daily rates from period volumes, scaling and unit conversion, reductions, comparisons, selection, piecewise interpolation and area, polynomial trend fits, R² and discounting.

```python
from datetime import date
from wellkit import series
```

## Shared rules

- Dates are `datetime.date` values in the proleptic Gregorian calendar. Periods are half-open, `[start, stop)`.
- Numbers are Python `int` or `float`. `bool`, NaN and infinities are rejected. `None` is a missing value. A measured zero is a value.
- Nothing is resampled or filled. A policy argument such as `missing`, `outside` or `null_policy` states what happens to a missing value. None of them has a default.
- Unit labels are strings the caller declares. They are compared literally and never parsed.
- Every rejection raises `wellkit.WellkitError`. `error.code` holds a stable reason, such as `invalid_period` or `duplicate_key`. The specs list each code.
- Results are frozen dataclasses or tuples. See [serialization](serialization.md) for JSON envelopes.

## Calendar

### `Period(start, stop)`

A positive half-open date interval. `days` is its length in calendar days. `stop <= start` raises `invalid_period`.

### `group_observations(observations, *, periods) -> tuple[PeriodGroup, ...]`

Puts `(date, value)` pairs into ordered, disjoint periods. Values are opaque and never summed. Empty periods stay empty. Repeated dates keep input order. `PeriodGroup(period, observations)`.

Rejections: `observation_outside_periods`, `unordered_or_overlapping_periods`, `date_required`.

```python
feb = series.Period(start=date(2024, 2, 1), stop=date(2024, 3, 1))
mar = series.Period(start=date(2024, 3, 1), stop=date(2024, 4, 1))
groups = series.group_observations([(date(2024, 2, 29), 0.0), (date(2024, 2, 1), 290.0)],
                                   periods=[feb, mar])
[g.observations for g in groups]
# [((datetime.date(2024, 2, 1), 290.0), (datetime.date(2024, 2, 29), 0.0)), ()]
```

### `shift_date(at, *, months=0, days=0, month_end) -> date`

Shifts whole months first, then days. `month_end` is required and decides what happens when the target month lacks the day: `"clip"` moves it to the month's last day, `"raise"` rejects it with `day_unavailable`. Other rejections: `date_out_of_range`, `integer_offset_required`, `invalid_month_end_policy`.

```python
series.shift_date(date(2024, 1, 31), months=1, month_end="clip")
# datetime.date(2024, 2, 29)
```

### `difference_dates(start, stop, *, month_end) -> CalendarDifference`

Directed whole months, then residual days, such that `shift_date(start, months=..., days=..., month_end=...)` returns `stop` exactly. `CalendarDifference(months, days)`.

```python
series.difference_dates(date(2024, 1, 31), date(2024, 3, 15), month_end="clip")
# CalendarDifference(months=1, days=15)
```

### `elapsed_time(start, stop) -> ElapsedTime`

Signed elapsed time with gaps kept. `ElapsedTime(days, months)`: `days` is the signed day count. `months` counts monthly anniversaries from the earlier date and adds the remaining days as a fraction of the month between the surrounding anniversaries.

```python
series.elapsed_time(date(2024, 1, 31), date(2024, 3, 15))
# ElapsedTime(days=44, months=1.4838709677419355)
```

Spec for this section: [series-calendar](../../specs/series-calendar.md).

## Rates from volumes

### `average_daily_rate(volume, *, period, volume_unit) -> AverageDailyRate`

The average daily rate over a period: a nonnegative measured volume divided by every calendar day in the period. It is an average over the period, not an instantaneous rate.

`AverageDailyRate(period, volume, volume_unit, calendar_days, average_rate, rate_unit)`. `rate_unit` is `volume_unit + "/day"`.

Rejections: `invalid_volume` (negative, non-finite, `bool`), `volume_unit_required`, `period_required`.

```python
rate = series.average_daily_rate(290.0, period=feb, volume_unit="bbl")
rate.average_rate, rate.rate_unit, rate.calendar_days
# (10.0, 'bbl/day', 29)
```

Spec: [series-calendar](../../specs/series-calendar.md).

## Scaling and units

### `scale_series(values, *, factor, unit) -> ScaledSeries`

Multiplies every value by a finite dimensionless `factor`, which may be zero or negative. `None` stays `None`. `ScaledSeries(values, unit)` carries the declared `unit`.

### `convert_series(values, *, source_unit, conversion) -> ScaledSeries`

Applies a declared `UnitConversion(source_unit, target_unit, factor)`, where `target = source * factor` and `factor > 0`. There is no unit registry and no offset conversion. `source_unit` must equal `conversion.source_unit` exactly.

Rejections: `source_unit_mismatch`, `invalid_conversion_factor`, `invalid_unit`, `invalid_number`, `result_out_of_range`.

```python
series.scale_series([3.0, None, 0.0], factor=0.5, unit="bbl")
# ScaledSeries(values=(1.5, None, 0.0), unit='bbl')
to_bbl = series.UnitConversion(source_unit="m3", target_unit="bbl", factor=6.289811)
series.convert_series([10.0, None], source_unit="m3", conversion=to_bbl)
# ScaledSeries(values=(62.89811, None), unit='bbl')
```

Spec: [series-scaling](../../specs/series-scaling.md).

## Reductions

Every reduction takes a spec record. Each one works on the valid (non-null) values, in input order.

| Spec | Result |
| --- | --- |
| `Sum()` | Sum. |
| `Mean()` | Arithmetic mean. |
| `Min()`, `Max()` | Smallest or largest value. |
| `First()`, `Last()` | First or last valid value. |
| `Variance(normalization)` | Squared deviations from the mean divided by n (`"population"`) or n − 1 (`"sample"`). |
| `StandardDeviation(normalization)` | Square root of that variance. |
| `AbsoluteDeviation(center)` | Mean absolute distance to the `"mean"` or the `"median"`, divided by n. |

The controls have no defaults. Two shared keywords are also required:

- `min_points`: positive integer. A result needs at least this many valid values, otherwise it is `None`. A `"sample"` variance also needs two.
- `null_policy`: `"omit"` drops nulls. `"propagate"` makes any null in the window give `None`.

Values are summed exactly before the final rounding to `float`.

### `reduce_values(values, reduction, *, min_points, null_policy) -> float | None`

```python
values = [0.0, None, 4.0, -2.0, 8.0]
series.reduce_values(values, series.Variance(normalization="sample"),
                     min_points=2, null_policy="omit")
# 19.666666666666668
```

### `moving_reduce(values, reduction, *, windows, min_points, null_policy) -> tuple[float | None, ...]`

`Sum()` or `Mean()` over caller-supplied half-open index windows `(start, stop)`. Both bounds must be nondecreasing from one window to the next. Windows may overlap or repeat. An empty window gives `None`. No window is added or padded.

```python
series.moving_reduce(values, series.Mean(), windows=[(0, 3), (1, 4), (2, 5)],
                     min_points=1, null_policy="omit")
# (2.0, 1.0, 3.3333333333333335)
```

### `reduce_periods(observations, reduction, *, periods, min_points, null_policy) -> tuple[PeriodReduction, ...]`

Reduces `(date, value)` pairs in nondecreasing date order inside each `Period`. Every observation must fall in a period. `PeriodReduction(period, count, value)`, where `count` is the number of non-null values.

```python
monthly = [series.Period(start=date(2024, m, 1), stop=date(2024, m + 1, 1)) for m in (1, 2, 3)]
rows = series.reduce_periods([(date(2024, 1, 1), 0.0), (date(2024, 1, 2), 4.0),
                              (date(2024, 3, 1), -2.0)],
                             series.Max(), periods=monthly, min_points=1, null_policy="omit")
[(r.count, r.value) for r in rows]
# [(2, 4.0), (0, None), (1, -2.0)]
```

**A day with no row is not a null day.** `null_policy` acts on rows whose value is `None`. A day that is absent from the data is not seen at all: a month with 20 daily rows gives the sum of those 20 days, with no warning, even with `null_policy="propagate"`. With one row per day, compare `count` with the days of the period before using a total:

```python
incomplete = [r.period.start for r in rows if r.count < (r.period.stop - r.period.start).days]
# [date(2024, 1, 1), date(2024, 2, 1), date(2024, 3, 1)]
```

`count` leaves out null values, so this finds absent days and null days alike. Two rows with the same date count twice and can hide an absent day.

### `cumulative_reduce(values, reduction, *, reset_before, min_points, null_policy) -> tuple[float | None, ...]`

Reduces each prefix since the latest reset. `reset_before` is a strictly increasing list of row indices. The accumulator restarts at each of those rows. A null does not reset it.

```python
series.cumulative_reduce(values, series.Sum(), reset_before=[3],
                         min_points=1, null_policy="omit")
# (0.0, 0.0, 4.0, -2.0, 6.0)
```

Rejections for this section: `invalid_operation` (not a reduction spec), `invalid_moving_operation` (`moving_reduce` with anything but `Sum` or `Mean`), `dispersion_convention_required`, `invalid_min_points`, `invalid_null_policy`, `invalid_window`, `unordered_windows`, `invalid_reset_indices`, `unordered_observations`, `invalid_value`, `result_out_of_range`.

Spec: [series-reductions](../../specs/series-reductions.md).

## Comparison and selection

### `pearson(left, right, *, min_pairs) -> PearsonResult`

Pearson correlation of two `(key, value)` series paired by key. Keys are unique `str`, `int` or `date` values. Pairs with a null side or no partner are left out. `min_pairs` is at least 2.

`PearsonResult(keys, coefficient, status)`. `keys` are the paired keys in `left` order and `count` is their number. `status` is `"ok"`, `"insufficient_pairs"`, `"constant_left"`, `"constant_right"` or `"constant_both"`. `coefficient` is `None` unless `status` is `"ok"`.

Rejections: `duplicate_key`, `invalid_key`, `invalid_value`, `invalid_min_pairs`.

```python
series.pearson([("a", 0), ("b", 2), ("c", 4)], [("c", 10), ("a", 2), ("b", 6)], min_pairs=2)
# PearsonResult(keys=('a', 'b', 'c'), coefficient=1.0, status='ok')
```

### `combine_columns(rows, reduction, *, columns, min_points, null_policy) -> tuple[float | None, ...]`

`Sum()` or `Mean()` of the named columns in each mapping row. Each named column must exist in every row, even if its value is `None`. Other keys are ignored.

Rejections: `missing_column`, `invalid_columns`, `mapping_required`, `invalid_operation`.

```python
series.combine_columns([{"oil": 10.0, "water": 6.0}, {"oil": None, "water": 4.0}],
                       series.Sum(), columns=["oil", "water"], min_points=1, null_policy="omit")
# (16.0, 4.0)
```

### `select_positions(observations, *, positions, missing) -> tuple`

Picks `(date, value)` rows by zero-based position, in the requested order, with repeats kept. The input must be in nondecreasing date order. `missing="null"` returns `None` for a position past the end, which differs from a row whose value is `None`. `missing="raise"` rejects it with `position_absent`.

### `select_dates(observations, *, dates, duplicates, missing) -> tuple[tuple, ...]`

One tuple of matching rows per requested date, in query order. `duplicates` is `"all"`, `"first"`, `"last"` or `"raise"`. `missing` is `"empty"` (returns `()`) or `"raise"` (`date_absent`). There is no nearest-date matching.

```python
rows = [(date(2024, 1, 1), 0.0), (date(2024, 1, 3), None), (date(2024, 1, 3), 4.0)]
series.select_positions(rows, positions=[2, 0, 5], missing="null")
# ((datetime.date(2024, 1, 3), 4.0), (datetime.date(2024, 1, 1), 0.0), None)
series.select_dates(rows, dates=[date(2024, 1, 3), date(2024, 1, 2)],
                    duplicates="last", missing="empty")
# (((datetime.date(2024, 1, 3), 4.0),), ())
```

### `observation_change(*, base, current) -> Change`

`Change(absolute, percentage, status)`: `current − base`, and `100 × (current − base) / base` with the signed base. A zero base gives `percentage=None` and `status="zero_base"`. A `None` operand gives `status="missing"`.

```python
series.observation_change(base=10.0, current=15.0)
# Change(absolute=5.0, percentage=50.0, status='ok')
```

Spec for this section: [series-comparison](../../specs/series-comparison.md).

## Interpolation and area

Both operations take `(x, y)` points with strictly increasing `x`. `y` may be `None`, which leaves the segments next to it unsupported. One spec picks the curve between knots:

| Spec | Between two knots | Area |
| --- | --- | --- |
| `Linear()` | Straight line. | Trapezoids. |
| `Hold(side="previous")` | The left knot's value. | Left rectangles. |
| `Hold(side="next")` | The right knot's value. | Right rectangles. |

An exact knot always returns its own value. There is no extrapolation.

### `interpolate(points, method, *, queries, outside, missing) -> tuple[float | None, ...]`

Values at each query, in query order. `outside` (`"raise"` or `"null"`) handles a query beyond the first or last knot. `missing` (`"raise"` or `"null"`) handles a query on an unsupported segment.

```python
points = [(0, -2.0), (2, 2.0), (5, 2.0)]
series.interpolate(points, series.Linear(), queries=[1, 3, 6], outside="null", missing="raise")
# (0.0, 2.0, None)
series.interpolate(points, series.Hold(side="previous"), queries=[1, 3],
                   outside="raise", missing="raise")
# (-2.0, 2.0)
```

### `integrate(points, method, *, start, stop, missing) -> AreaResult`

Signed area over `[start, stop]`, which must lie inside the knot range. The area is in x-unit times y-unit. `missing` is `"raise"`, `"propagate"` (area `None` if any segment is unsupported) or `"omit"` (partial area).

`AreaResult(area, complete, supported_segments, missing_segments)`. Segment indices name the left knot of each segment the interval touches. A wholly unsupported interval gives `area=None`.

```python
series.integrate(points, series.Linear(), start=0, stop=5, missing="raise")
# AreaResult(area=6.0, complete=True, supported_segments=(0, 1), missing_segments=())
```

Rejections for this section: `axis_not_strictly_increasing`, `empty_points`, `query_outside_domain`, `missing_support`, `interval_outside_domain`, `reversed_interval`, `invalid_method`, `invalid_outside_policy`, `invalid_missing_policy`.

Spec: [series-interpolation](../../specs/series-interpolation.md).

## Trend fit and goodness of fit

### `fit_polynomial(points, *, degree, missing, selected=None) -> PolynomialFit`

Unweighted least squares of `(x, y)` pairs for a straight line (`degree=1`) or a parabola (`degree=2`), solved in exact rational arithmetic. `missing` is `"omit"` or `"raise"` for selected pairs with a `None`. `selected` is `None` (all rows) or one `bool` per row.

`PolynomialFit` fields:

| Field | Meaning |
| --- | --- |
| `center`, `scale` | Float representations of the midpoint and half-range of fitted x. The fit uses `z = (x - center) / scale`. |
| `coefficients` | Float coefficients in ascending powers of `z`. |
| `count`, `excluded`, `omitted` | Rows fitted, rows deselected, selected rows dropped for a `None`. |
| `residual_sum_squares` | Float sum of squared residuals in y-unit squared. |
| `exact_center`, `exact_scale`, `exact_coefficients`, `exact_residual_sum_squares` | Exact values as `"numerator/denominator"` strings. `exact_coefficients` is a tuple of strings. |

`degree` is derived from the coefficients. `predict(xs)` evaluates the exact polynomial and rounds each result to a float. It accepts x values outside the fitted range.

Rejections: `unsupported_degree`, `insufficient_points`, `rank_deficient` (fewer than `degree + 1` distinct x), `incomplete_pair`, `invalid_selection`, `prediction_out_of_range`.

```python
fit = series.fit_polynomial([(0, 1.0), (1, 2.0), (2, 2.0)], degree=1, missing="raise")
fit.coefficients, fit.predict([0, 2])
# ((1.6666666666666667, 0.5), (1.1666666666666667, 2.166666666666667))
```

Spec: [series-polynomial-fit](../../specs/series-polynomial-fit.md).

### `r_squared(pairs, *, missing, min_pairs) -> R2Result`

Centered `1 − SSE/SST` for `(observed, predicted)` pairs. It fits nothing. `missing` is `"omit"`, `"propagate"` or `"raise"` for a pair with a `None`. `min_pairs` is at least 2.

`R2Result(count, omitted, score, status)`. `status` is `"ok"`, `"missing_pairs"`, `"insufficient_pairs"` or `"constant_observed"`. A constant observed sample has no score, even under a perfect prediction. A score can be negative.

```python
series.r_squared([(1.0, 2.0), (2.0, 2.0), (3.0, 2.0)], missing="raise", min_pairs=2)
# R2Result(count=3, omitted=0, score=0.0, status='ok')
```

Spec: [series-numerics](../../specs/series-numerics.md).

## Log-time diagnostics

`log_time_grid(start, stop, *, count)` returns equally log-spaced
times with exact positive endpoints and at least two points, in the units of
the supplied times. This function is stable in Python and
through [`wellkit.call`](serialization.md#call-with-json-values).

`bourdet_derivative(times, values, *, smoothing_decades)` returns
`dy/dln(t)` at strictly increasing positive sample times. Pass zero
to use adjacent samples. A positive window uses the nearest sample on
each side at least that many decades away, with the outermost sample
as the fallback on that side. Endpoints use one-sided secants. Values
can be signed and the derivative has the units of the input values.

`log_time_grid` and `bourdet_derivative` are stable and available through
`wellkit.call`. Both return tuples of floats. The smoothing length of SPE-12777
is in natural log units: divide it by `ln(10)` to get `smoothing_decades`. See the
[scientific contract](../../specs/log-time-derivative.md) for the
stencil, log convention, errors and limitations.

## Discounting

### `discount_flows(flows, *, effective_rate, period_unit, value_unit) -> DiscountedSeries`

Present value `amount × (1 + effective_rate) ^ (−time)` for each `CashFlow(time, amount)`. `time` is a nonnegative number of periods from time zero. `effective_rate` is a fraction per period, greater than −1. `period_unit` and `value_unit` are labels, for example `"year"` and `"USD"`. Signed amounts and zeros are kept and `None` propagates. Repeated times stay separate flows. No total is computed.

`DiscountedSeries(flows, effective_rate, period_unit, value_unit)`, where each flow is `DiscountedFlow(time, amount, present_value)`.

Rejections: `invalid_rate`, `invalid_time`, `invalid_amount`, `invalid_flow`, `invalid_period_unit`, `invalid_unit`, `result_out_of_range`.

```python
result = series.discount_flows(
    [series.CashFlow(time=0, amount=-100.0), series.CashFlow(time=1, amount=110.0),
     series.CashFlow(time=2, amount=121.0)],
    effective_rate=0.1, period_unit="year", value_unit="USD")
[round(f.present_value, 9) for f in result.flows]
# [-100.0, 100.0, 100.0]
```

Spec: [series-discount](../../specs/series-discount.md).
