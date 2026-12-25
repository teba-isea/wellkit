# monthly-blended-decline

## Status and scope

Stable and implemented. `production.forecast_monthly_with_fallback` with `method="blended_decline"`, which
`method="recommended"`, the default, names today. It is the mean of the fitted decline curve and the recent
rate, which declines as similar leases did. It forecasts monthly surface oil of the wells that already
produce. It gives no range of error.

## Inputs

Those of the [forecast with fallback](monthly-assumed-decline.md#monthly-forecast-with-fallback): monthly
surface volumes in bbl dated on month starts, a month-end `as_of` and a count of months. The forecast reads
the last 60 calendar months up to `as_of`. Older months are validated and not used. The window of the lab test
starts in January four years before the cut-off, so the two agree at December cut-offs only.

## Rules

The order is part of the contract, because it fixes the volumes to the bit for one platform, NumPy and SciPy.

1. Validate every reported month through `as_of`, also those that step 2 drops, and sort them.
2. Keep the 60 calendar months that end with `as_of`, never before year 1. If none is left, raise
   `insufficient_data` and name the last reported month.
3. Fit the curve of `lease_scaled` to those months: Recipe P, then the second fit. If Recipe P refuses with
   `insufficient_data`, `fit_failed`, `numeric_range` or `missing_month`, there is no curve.
4. Compute the fallback of `lease_scaled` on the same months: the assumed decline or the last rate.
5. Let `rate` be volume over days of each reported month. If there is an earlier report and the last rate is
   under half the median of the six before it, let L be the median of the last six rates. With a last rate
   above zero, multiply the fallback by L over the last rate, at most 50. With zero, replace each month of
   the fallback by L times its days.
6. Multiply month k of the fallback, with k = 1 at the first month after `as_of`, by `exp(d * k / 12)`.
7. The volume is the mean of curve and fallback, or the fallback without a curve. A volume that is not
   finite raises `numeric_range`.

The yearly change `d` comes from the reported months of step 2:

| Row | History | `d`, per year | Fall |
|---|---|---:|---:|
| 0 | First report in the 5th month of the 60 or later, and fewer than 36 reported months | -0.4511554887171517 | 36 % |
| 1 | Same start, 36 to 47 reported months | -0.3096577932948017 | 27 % |
| 2 | Every other history | -0.08935584246798628 | 8.5 % |

The first months are the same for every horizon. After month 24 the same rule continues.

A missing month after the peak leaves no curve, and gaps are never filled. A missing month before the peak
does not stop the curve, and only reported months count for the row. A last report that is 0 or 1 month old
follows the same rule: no month is held back, and the fall counts from `as_of`.

## Outputs

The record of the forecast with fallback, with no new field. `method` is `blended_decline`, also without a
curve. `source` is `blend`, the mean of curve and fallback, or without a curve `assumed_decline`, now with
the yearly fall, or `declining_rate`, the last rate or recent level, declining. `curve_parameters` and
`parameters_at_bound` are those of the fitted curve inside the blend, and empty without one. They do not
reproduce the volumes when `source` is `blend`.

A code reports, it does not act. `recent_level_used` and `recent_start_assumed` name a choice that the
method made. After the five codes of `lease_scaled` come these, which never appear with that method:

| Code | Exact rule |
| --- | --- |
| `recent_level_used` | Step 5 applied |
| `short_history` | Fewer than 24 reported months among the 60 |
| `recent_start_assumed` | Row 0 or 1 |

`beyond_tested_horizon` appears when more than 24 months are requested.

## Rejections

A duplicate, partial or negative month is refused as by `lease_scaled`, also when it is older than the
60 months. A history whose reports are all older raises `insufficient_data` with `field="history"`.
`lease_scaled` still answers it.

## Cases and acceptance

[Cases](cases/monthly-blended-decline.json) hold invented histories with the volumes of the reference
implementation of the sealed test and the answers of `lease_scaled` before this method existed. They are equal
to the bit with the versions and platform named in the file.

Elsewhere the solver of the curve can stop at a slightly different point of the same minimum, because it
stops when a step lowers the loss very little. With NumPy 2.4.6 and SciPy 1.17.1 one history in the file
stops with a loss 2.1e-7 higher, in relative terms, and volumes 0.023 % away. A tight solve from either point
reaches one minimum. The loss rises with the square of the distance from its minimum, so volumes move with
the square root of the excess loss. The largest factor measured between them is 2.2. The test therefore
allows, elsewhere:

- a loss of the curve at most 1e-6 above that of the file, in relative terms, plus 1e-12, computed from
  `curve_parameters` with the equations of the curve. A lower loss is accepted;
- volumes within 2.2 times the square root of 1e-6, which is 0.0022, with a curve, and 2e-12 without.

The tests add cases worked by hand through the installed public API.

## Evidence and limits

One sealed test of Wellkit Lab, run on 24 December 2026 on Texas oil leases that no study had used, with
19,516, 19,859 and 19,771 leases scored:

| Months ahead | Median error of a lease | Total error | Total forecast | `lease_scaled`: median / total / bias |
|---:|---:|---:|---:|---:|
| 6 | 29.06 % | 28.65 % | 2.5 % too little | 31.61 / 30.89 / -6.15 % |
| 12 | 34.58 % | 34.05 % | 9.0 % too little | 36.86 / 36.02 / -12.42 % |
| 24 | 40.55 % | 36.36 % | 10.5 % too little | 42.77 / 37.59 / -12.79 % |

The published figures at 6 and 12 months used a table that falls up to 2.2 points a year faster. Wellkit
ships the table of the 24-month test.

It speaks for leases with 24 or more reported months that still reported near the cut-off. The leases
were new, the period was not. Not tested: beyond 24 months, shorter histories, cut-offs other than
December, gas, offshore. It gives no range of error and does not know if a well will stop.

- **It forecasts too little in total** at the three horizons.
- **The test stops at 24 months.** Beyond 24 months nothing is claimed. This rule failed its own
  confirmation at 60 months. Expect a low total. The declining rate fades, so far ahead the forecast tends
  to half of the fitted curve. Do not use it for reserves. The result has the code `beyond_tested_horizon`.
- **A file that is cut makes an old well look new.** If an old well arrives with only its last 30 months,
  Wellkit cannot know it and declines the recent rate 36 % a year instead of 8.5 %. Suppose the cut changes
  neither the curve nor the fallback, the fallback starts from a flat rate, and curve and fallback give the
  same volume in every month once the right row has declined the fallback. Then 24 months come out 15 % lower in total and month 24 comes out 26 % lower.
  Without a curve they come out 29 % and 51 % lower. Send at least the last
  60 months of each well. `recent_start_assumed` means: check that the well really started there. If the file
  is cut, send all 60 months or use `lease_scaled`.
- **A new well steps up.** When it reaches its 36th and 48th report its row changes. If the new report changes
  nothing else, month 24 of a well without a curve then rises 33 % and 55 %. With a curve it rises half as
  much, about 16 % and 28 %, where curve and fallback give the same volume in month 24 before the change.
  This is the tested rule.

## Sources and decisions

The curve and the fallback are those of
[monthly-assumed-decline](monthly-assumed-decline.md). The mean of the two, the 60 months, the change of
level under half the median and the limit of 50 are Wellkit decisions. The three values of the yearly change
were estimated by Wellkit Lab on other leases and fixed before the 24-month test. Production data of the
test come from the Railroad Commission of Texas. The lease data are private.
