# quality

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

Flags for one well's tests and dated series, a separation between wrong values and events of the well, and a robust straight line. Public route: `wellkit.quality`.

No function deletes, fills or edits a value. A flag is a reason to look, not a verdict: agreement with an engineer's judgement of whether a test is valid is not validated.

## Inputs

`pumped_test.PumpedWellTest` holds one test. Every member is optional: `date`; `well` (a name, so that one call can take the tests of many wells); stock-tank rates `oil_rate_stb_day`, `water_rate_stb_day`, `liquid_without_diluent_stb_day` (formation liquid), `diluent_rate_stb_day`, `liquid_with_diluent_stb_day` (gross plus diluent), bbl/d; `water_cut` (fraction of gross); `gas_rate_mscf_day` (10^3 scf/d); `gor_scf_stb` (scf per bbl of oil); `speed_rpm`; `volumetric_efficiency` (fraction); `displacement_bbl_day_per_rpm`; pressures `intake_pressure_psi`, `pump_discharge_pressure_psi`, `reservoir_pressure_psi`, `casing_pressure_psi`, `wellhead_pressure_psi`, all on one basis (all gauge or all absolute).

A dated series is `(date, value or None)` pairs in any order. Dates may be irregular and may repeat. Numbers are finite reals. Flags name the position of the row in the input.

## Rules

### Point checks (`check_tests`)

Identities, checked when all terms are present, with relative difference `|a-b| > balance_tolerance * max(|a|,|b|)`:

| Code | Identity |
| --- | --- |
| `liquid_balance` | liquid without diluent = oil + water |
| `diluent_balance` | liquid with diluent = liquid without diluent + diluent |
| `water_cut_mismatch` | water cut = water / liquid without diluent (oil + water when that is absent) |
| `gas_ratio_mismatch` | GOR = 1000 gas / oil |
| `efficiency_mismatch` | efficiency = rate / (displacement x speed), with `efficiency_rate` and `efficiency_tolerance` |

Volumetric efficiency of a positive displacement pump is delivered rate over swept rate (Gamboa, Olivet and Espin, 2003, doi:10.2118/80936-MS; paper not opened). Which rate goes through the pump depends on where diluent is injected, so `efficiency_rate` has no default.

Other rules: `negative_value`; `water_cut_above_one`; `efficiency_above_maximum` (`max_efficiency`, default 1, for a reported efficiency: a pump cannot deliver more than it displaces, although free flow and a wrong pump constant produce such readings); `efficiency_above_one` when the one computed from the pump constant is above 1.05, whether or not one is reported; `pressure_order` for casing <= intake <= discharge, wellhead <= discharge and intake <= reservoir; `rate_without_speed`; `below_limit` and `above_limit` for ranges given in `limits`. A balance whose two sides differ by a power of ten says so in its reason. Rows of one well and date with every value equal are `duplicate_row` (all but the first); different rows of one well and date are `conflicting_rows`, unless only one of them is neither rejected nor impossible: that one stands.

`casing <= intake` assumes a static gas column between casing head and intake; `wellhead <= discharge` assumes the tubing rises from the pump. Do not give pressures for which this does not hold.

`efficiency_far_below_own_past` (severity `suspect`): the efficiency of a test is below `low_efficiency_share` (default 0.5, None turns it off) times the median efficiency of the earlier tests of the same well with the same pump constant that are neither rejected nor impossible, at least 3 of them. The efficiency is the `efficiency_rate` over constant times speed when given and possible, else the reported one. The 0.5 and the 3 are conventions of Wellkit. `efficiency_not_judged` holds the latest test of each well that had no comparison.

### Verdict on one test

The rules above that need nothing but the test are one list (`_own_checks` in `_kernels/quality.py`), which `check_tests` flags and the questions of [field](field.md) and [changes](changes.md) read as a verdict:

| Verdict | Finding | Consequence |
| --- | --- | --- |
| Impossible | A negative oil, water, diluent or liquid rate; a water cut below 0 or above 1; `liquid_balance`, `diluent_balance` or `water_cut_mismatch` | No value comes from the test |
| Doubtful | `gas_ratio_mismatch`; any of the four pairs of `pressure_order`; an efficiency above its limit; any other negative value | The value is given and the doubt named |

The efficiency limit is 1 for a reported one and 1.05 for one computed as liquid pumped / (pump constant x speed), in `changes.explain_change` too. Both are checked: a reported efficiency below its limit does not excuse a constant, speed and rate that give more than the pump displaces, because the split by cause uses those three. The computed limit is higher because the computed one carries the errors of the constant, the speed and the rates. The liquid pumped is that without diluent, plus the diluent when it enters below the pump; a place not recorded counts as above, the lower efficiency. The 1.05, the two severities and what falls in each are decisions of Wellkit, not from a source and not validated on field data. A gauge pressure may truly be below zero in a vacuum: it is a doubt, not an impossibility. The verdict also names the kinds of check that the values of the test allowed, so that a check not made is never claimed.

### Definition mismatch and rank

Columns of one source that are defined differently (net or corrected volumes, diluent measured or corrected, water cut as percent or fraction, another liquid base) break a rule in almost every row. With `mismatch_share` (at least 0.5, below 1), a rule that fails in more than that share of at least `mismatch_min_rows` checkable rows is reported once as a `DefinitionMismatch` with the rows, the count checked and the median of value / expected; its row flags are left out. This covers the identities, `water_cut_above_one`, `efficiency_above_maximum`, `efficiency_above_one` and `pressure_order`. The share is counted over one call, so pass one source at a time. A rule can also fail in most rows because the data are bad: the record says what to check, not which side is right.

Every flag has a `rank`, fixed by its code and not fitted to any data: 1 outside a physical bound or a caller's limit, 2 `duplicate_row`, 3 a contradiction between reported values, 4 statistical. `FlagReport.ranked` lists the most decisive first.

### Series checks (`check_series`)

`below_limit`, `above_limit`, `duplicate_row`, `conflicting_rows`; `stale_value` for the repeats of a nonzero value once it appears `stale_count` times in a row; `unit_slip` when `log10(value / median of neighbours)` is within `slip_tolerance_decades` (below 0.5) of 1, 2, 3, -1, -2 or -3. Neighbours are the other positive values within `slip_window_days`, at least `min_neighbors`.

### Outliers (`find_outliers`)

For each value y0, the other values within `half_window_days` (the 30 nearest) give a prediction and a scale s = 1.4826 median(|r - median r|):

- `trend="level"`: prediction = median; r = y - prediction. This is the Hampel identifier with the centre left out (Hampel, 1974, doi:10.1080/01621459.1974.10482962; Davies and Gather, 1993, doi:10.1080/01621459.1993.10476339).
- `trend="line"`: prediction from the Theil-Sen line of the neighbours; r are its residuals.

The value is flagged when `|y0 - prediction| > k s`. `k` is not a constant: it is the `1 - false_alarm_rate` quantile of the same statistic for independent standard Gaussian noise at the times of that window (at least 4000 seeded draws). The statistic does not change with offset, scale or, for `line`, a straight trend, so the rate applies to them. It does not apply to other noise, to curved trends, to correlated errors or to a level step inside the window. `scale="log"` judges log values; values of zero or less are not judged. A window does not cross a date of `breaks`. `min_scale` puts a floor on s and can only lower the alarm rate. A window with no spread and no floor is left unjudged.

`latest_unjudged` is the position of the latest observation when it is among `unjudged`, else None.

### Stops and level shifts

`find_stops`: a stop is a value at or below `stopped_at_or_below`, a restart the next running value, a gap a silence longer than `max_gap_days`.

`find_level_shifts`: binary segmentation (Scott and Knott, 1974, doi:10.2307/2529204; review by Truong, Oudre and Vayatis, 2020, doi:10.1016/j.sigpro.2019.107299) with cost `sum |y - median|`, which a single wrong value moves little. A segment of n values is split at the largest fall of cost when the fall divided by `sigma = 1.4826 / sqrt(2) * MAD(successive differences)` exceeds the `1 - false_alarm_rate` quantile of the same statistic for Gaussian noise at those times (at least 4000 seeded draws, 20000 for short segments); each half is searched again. The declared rate is for the first split of a series with no shift. `trend="line"` first subtracts the median slope of pairs at most n/4 rows (and 20) apart in that segment. Binary segmentation can miss a short excursion that returns to the old level. At least `2 * min_segment` values are needed and at most 500 are taken.

Repeated values. Rounded data make most successive differences zero, so `sigma` collapses and any fall of cost would pass. A segment with a repeated value is therefore also tested by reordering: it is split only if at most `false_alarm_rate` of at least 999 seeded reorderings of its values (of its residuals with `trend="line"`) reach the same fall of cost. For independent, identically distributed values this holds however coarse the rounding, and it needs no noise estimate. With `trend="line"` two successive values of the segment must also differ by more than the resolution, taken as the smallest difference between distinct values of the series, because a rounded trend is a staircase that climbs one step at a time. Consequences: with `line`, a step of one resolution cannot be told from rounding and is not reported; a rounded segment of fewer than about ten values can rarely reach 0.01; a rounded segment that needs every reordering costs seconds at 500 values. Segments with no repeated value are judged by the simulated threshold alone.

Share of clean series split, rounded to whole units, 300 series of 60, declared 0.01 (before this rule in brackets):

| noise / resolution | 0.05 | 0.3 | 0.4 | 1 | 10 |
| --- | --- | --- | --- | --- | --- |
| `level` | 0.010 (0.56) | 0.010 (0.47) | 0.007 (0.28) | 0.007 (0.05) | 0.003 (0.01) |

On rounded clean trends with `line` it falls from as much as 1.00 to at most 0.06 in the cases tried (slopes of 0.02 to 0.3 units per row). A step of two units or more in noise up to 0.4 units is found in 0.88 to 0.99 of series. A step of one unit at noise 0.4 is found less often (`level` 0.55 before, 0.34 now).

A shift is dated at the first value of the new level. A declared event explains it when the event date lies between `match_days` before the last old value and `match_days` after the first new one. An explained shift keeps its event; nothing is hidden.

PELT (Killick, Fearnhead and Eckley, 2012, doi:10.1080/01621459.2012.737745) gives the exact penalised segmentation. It was not used: its penalty does not state a false-alarm rate. That article was not opened.

### Summary (`review_series`)

Runs stops; `check_series`; shifts on the running values without duplicates, slips and repeats; outliers within each level. A value below `lowest` (default 0; None for a signed series) is `below_limit`: an impossible value, neither a stop nor a level. A row is used unless it is missing, below the limit, stopped, `duplicate_row`, `unit_slip`, `stale_value` or `outlier`, or, with `keep="last_level"`, older than the last shift. `conflicting_rows` is reported and used. `used` gives `(date, value)` pairs in date order.

### Straight line (`fit_line`)

`theil_sen`: median of the slopes of all pairs with different x, then median of y - slope x (Theil, 1950; Sen, 1968, doi:10.1080/01621459.1968.10480934; above 2 000 000 pairs an evenly spaced subset). `ransac` (Fischler and Bolles, 1981, doi:10.1145/358669.358692): lines through two points, ranked by points within `inlier_threshold` and then by their summed distance; least squares on the best set. Default threshold: 2.5 robust standard deviations of the Theil-Sen residuals (the 2.5 cutoff of Rousseeuw and Leroy, 1987; book not opened). All pairs are tried up to `trials`; above that they are drawn with `seed`. Points are sorted by (x, y) first, so input order has no effect.

### Repeatability

A pair is two consecutive tests of a well, neither rejected, 1 to `max_days` apart, whose speeds differ by at most `max_speed_change_fraction`. For each quantity with a positive reading in both, the estimate over the pairs is σ = 1.4826 median|ln(b/a)| / √2: 1.4826 makes the median absolute deviation, here about zero, consistent with the standard deviation of a normal law, and √2 takes the difference of two independent readings to one. With fewer than 10 pairs it is None. It includes real changes between the tests, so it tends to overstate the meter. The minimum of 10 pairs is a Wellkit choice. The hand case in `tests/test_quality.py` alternates two rates by a factor 1.1.

## Cost

Thresholds are simulated once per distinct set of time offsets and kept for the process. Regular series reuse them; an irregular series pays for each window, so long ones are slow with `trend="line"`.

## Outputs

Frozen records `FlagReport`, `OutlierReport`, `EventReport`, `SeriesReview` and `LineFit`. A flag carries row, date, code, field, value, limit, reason and severity (`error` or `suspect`). Events (`stop`, `restart`, `gap`, `level_shift`) are never flags.

A whole number beyond floating-point range is rejected like a non-finite one.

## Rejections

`invalid_tests`, `invalid_series`, `invalid_line`, `invalid_limit`, `invalid_tolerance`, `invalid_window`, `invalid_count`, `invalid_false_alarm_rate` (outside 0.001 to 0.2), `invalid_trend`, `invalid_scale`, `invalid_method`, `invalid_keep`, `invalid_efficiency_rate`, `series_too_long`, `undetermined_line`, `numeric_range`. A rejected request returns nothing.

## Cases and acceptance

[cases/quality.json](cases/quality.json) holds hand-computed identity cases, rejections and three published series. `tests/test_quality.py` checks them: the 1899 change of the Nile flow (Cobb, 1978); Anscombe's third set, against exact least squares without the wrong point; the Belgian telephone calls, where a third of the years mix units.

`uv run python evaluation/evaluate_quality.py` measures on synthetic data.

Outlier false alarms per value, 20 irregular series of 60, half window 150 days:

| Noise and trend | declared | `level` | `line` |
| --- | --- | --- | --- |
| Gaussian, flat | 0.01 | 0.011 | 0.011 |
| Gaussian, sloped | 0.01 | 0.003 | 0.011 |
| Student t, 3 degrees of freedom | 0.01 | 0.040 | 0.041 |
| Gaussian, flat | 0.05 | 0.050 | 0.048 |

With a slope, `level` found a planted 8-sigma error in 38 % of series and `line` in 95 %. Heavy-tailed noise multiplies the rate by about four at 0.01.

Level shifts. Share of clean segments split at all, 40 000 Gaussian draws independent of the threshold's: 0.049 (n=40, declared 0.05), 0.010 (n=40, declared 0.01), 0.054 (n=15, 0.05), 0.050 (n=120, 0.05). Power on 100 irregular series of 40 with a step at row 20, declared 0.05:

| Case | `level` | `line` |
| --- | --- | --- |
| step of 2 sigma found | 0.98 | 0.38 |
| step of 4 sigma found | 1.00 | 0.98 |
| no step, slope 0.02 sigma per day, any shift | 1.00 | 0.02 |

`level` reads a steady trend as steps: use `line` on a declining series, and expect to miss small steps. The script also prints the clean rate on its 100 series, which varies by a few hundredths from sampling.

Line estimators (median absolute slope error; true slope 2, noise 0.1, x in 0 to 1, 150 draws per cell). Least squares, Huber (1964) and SciPy's soft-L1 were compared with the two methods shipped:

| Case, n = 20 | least squares | Theil-Sen | Huber | soft-L1 | RANSAC |
| --- | --- | --- | --- | --- | --- |
| clean | 0.054 | 0.062 | 0.056 | 0.056 | 0.057 |
| 40 % wrong, both signs | 1.097 | 0.177 | 0.254 | 0.212 | 0.080 |
| 30 % wrong, one side | 0.829 | 0.129 | 0.183 | 0.190 | 0.072 |
| 20 % wrong, high leverage | 2.909 | 0.446 | 2.915 | 3.003 | 0.079 |

Theil-Sen and RANSAC ship. Huber and soft-L1 were close to Theil-Sen or worse and add nothing. At 40 % of high-leverage wrong points every method fails.

## Sources and decisions

Sources are cited at their rules. Where none fixes a choice, this contract does: the 30-neighbour cap, the order of the summary, the simulated thresholds and the slope removal before segmentation. No parameter was fitted to field data.
