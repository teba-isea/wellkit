# `wellkit.well_allocation`

Well tests against monthly volumes. Rates are in stb/d, volumes in stb. The [spec](../../specs/well-allocation.md) has the rules, sources, limits and rejection codes. Runnable [example](../../examples/well_allocation.py).

Neither the test-implied nor the booked volume is the truth. If the booked volumes were allocated from the tests, their agreement proves nothing.


## Rows and test records

`theoretical_volumes` returns a row per well and month with a `status` and `reason`; one stale well does not refuse the others. `test_rates(tests, quantity=, relative_error=)` makes the rates from [`pumped_test.PumpedWellTest`](pumped_test.md) records.
## `theoretical_volumes(tests, times, *, between_tests, maximum_test_age_days)`

`tests` are `TestRate(well, date, rate_stb_day, relative_error)`; `times` are `ProducingTime(well, month, days)`, with `month` its first day. `between_tests` is `"previous"` or `"linear"`. Returns a tuple of `TheoreticalVolume`: `well`, `month`, `days`, `volume_stb`, `uncertainty_stb` (test errors only, so a lower bound; `None` without them), `tests_used`, `maximum_age_days`.

## `allocate_total(volumes, *, total_stb, method)`

Shares the measured total of one month. `method` is `"proportional"` or `"by_uncertainty"`. Returns `Allocation`: `month`, `method`, `total_stb`, `theoretical_total_stb`, `imbalance_stb`, `factor` (`None` when every volume is zero) and `shares` of `AllocatedShare(well, theoretical_stb, allocated_stb, share)`. A negative allocated volume is refused.

## `compare_with_reported(volumes, reported, *, coverage_factor)`

`reported` are `ReportedVolume(well, month, volume_stb)`. Returns one `VolumeComparison` per theoretical volume: `theoretical_stb`, `reported_stb`, `difference_stb`, `ratio` (reported over theoretical) and `within_error`.

To look by eye for volumes shared out from a total, divide each well's monthly volume by that of the month before: identical ratios in different wells are the pattern to look for, though they prove nothing by themselves.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `TestRateRow` | One test record as `TestRate`, or why it cannot be one. | `well`, `date`, `status`, `reason`, `rate`, `computed_rates` |
