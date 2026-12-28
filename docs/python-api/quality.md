# `wellkit.quality`

**Experimental, in the next release.** [What that means and how to install it](../status.md).

Flags for wrong or odd values of one well, events of the well kept apart from them, and a robust straight line. Nothing is deleted or edited. Rules, sources and measured rates are in the [contract](../../specs/quality.md); [an example](../../examples/data_quality.py) runs the whole path.

**For a whole table of tests, start with [`field.suspect_tests`](field.md)**, which runs `check_tests` and also compares each test with the well's past. [How tests are judged](../how-tests-are-judged.md) explains impossible and doubtful tests.

| Function | What it answers |
| --- | --- |
| `check_tests(tests, *, balance_tolerance, efficiency_rate=None, efficiency_tolerance=None, max_efficiency=1.0, limits=None, mismatch_share=None, mismatch_min_rows=10, low_efficiency_share=0.5)` | Which `PumpedWellTest` values are impossible, inconsistent or duplicated |
| `check_series(observations, *, field="value", lowest=None, highest=None, stale_count=None, slip_window_days=None, slip_tolerance_decades=None, min_neighbors=4)` | Range, duplicates, repeats and power-of-ten slips of a dated series |
| `find_outliers(observations, *, half_window_days, trend, scale, false_alarm_rate, min_neighbors=5, min_scale=0.0, breaks=(), field="value")` | Which values are far from what their neighbours in time predict |
| `find_stops(observations, *, stopped_at_or_below, max_gap_days=None)` | Stops, restarts and silences |
| `find_level_shifts(observations, *, trend, scale, false_alarm_rate, min_segment=4, min_scale=0.0, declared=(), match_days=0)` | Where the level changes, and which declared event explains it |
| `review_series(observations, *, stopped_at_or_below, half_window_days, trend, scale, false_alarm_rate, declared=(), match_days=0, stale_count=None, slip_tolerance_decades=None, keep="all_levels", field="value", lowest=0.0)` | Which rows to use and why the others are not |
| `fit_line(x, y, *, method, inlier_threshold=None, trials=500, seed=0)` | A line that a few wrong points do not set |

## Tests

Call `check_tests` once per source and give `mismatch_share` (for example 0.5): a rule that fails in most rows comes back once in `report.mismatches`, which usually means a column is defined or scaled differently. `report.ranked` puts the most decisive flags first.

A reported efficiency is flagged above `max_efficiency` (`efficiency_above_maximum`). Reported or not, the liquid over pump constant times speed is flagged above 1.05 (`efficiency_above_one`); diluent counts when `diluent_injection` is `"below_pump"`.

`efficiency_far_below_own_past` marks a test whose efficiency is below `low_efficiency_share` times the median of at least 3 earlier tests of the well, neither rejected nor impossible, with the same pump constant: a failing pump, or a wrong rate or unit. Give `efficiency_rate` to compute it from the readings. `report.efficiency_not_judged` lists the latest test of each well that had no such comparison. In the same way `find_outliers(...).latest_unjudged` is the position of the latest value when its window was too thin to judge it: no flag there means nothing. A wider `half_window_days` may judge it.

## Series of one well

`observations` are `(date, value or None)` pairs in any order. For production rates use `scale="log"`, and `trend="line"` while the well declines.

```python
review = quality.review_series(series, stopped_at_or_below=0, half_window_days=90,
                               trend="line", scale="log", false_alarm_rate=0.01,
                               declared=[(date(2025, 3, 31), "speed change")])
review.used      # (date, value) pairs for a decline or ratio fit
review.rows      # every input row, with use and reasons
review.events    # stops, restarts and level shifts
```

Rounded data are safe to pass as they are: where values repeat, a level shift must also beat random reorderings of the segment. With `trend="line"` a step no larger than the rounding is not reported.

A flag is a reason to look. It is not a validation of a well test.

## Repeatability

`repeatability(wells, max_days=, max_speed_change_fraction=)` estimates one standard deviation of a single test from your own close tests, per quantity, for the `relative_errors` and `relative_error` arguments elsewhere.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `DefinitionMismatch` | A rule that fails in most rows: the columns probably differ in definition or unit. | `code`, `field`, `against`, `rows_checked`, `indices`, `median_ratio`, `reason` |
| `Event` | Something that happened to the well, which is not an error in the data. | `date`, `kind`, `before`, `after`, `explained_by` |
| `EventReport` | The stops, restarts, gaps and level shifts found. | `rows`, `events` |
| `Flag` | One finding about one input row. `index` is its position in the input. | `index`, `date`, `code`, `field`, `value`, `limit`, `reason`, `severity`, `rank` |
| `FlagReport` | What `check_tests` and `check_series` return. `ranked` puts the most decisive flags first. | `rows`, `flags`, `mismatches`, `efficiency_not_judged` |
| `LineFit` | The line fitted. `inliers` are input positions; Theil-Sen keeps every point. | `method`, `slope`, `intercept`, `residual_scale`, `inlier_threshold`, `inliers` |
| `OutlierReport` | What `find_outliers` returns. `unjudged` holds the positions with too few neighbours or no usable value. | `rows`, `flags`, `unjudged`, `latest_unjudged` |
| `ReviewedRow` | One input row, with whether to use it and why not. | `index`, `date`, `value`, `use`, `reasons` |
| `SeriesReview` | Every input row, with whether to use it and why not. No row is removed or edited. | `rows`, `flags`, `events` |
